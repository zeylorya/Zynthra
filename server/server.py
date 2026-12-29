#!/usr/bin/env python3
"""Zynthra server: AI relay, lyrics, the Haven chat and TikTok. Standard library only.

Locally:   python server.py   (listens on http://127.0.0.1:8787)
On Render: see ../render.yaml

Environment variables (all optional):
    PORT           default 8787 (Render sets this for you)
    ALLOW_ORIGINS  comma-separated sites allowed to use this server, default
                   https://zeylorya.github.io (pages opened from a local file
                   are always allowed)
    KEY_CRAX       Crax API key kept on the server. When set, the page's own key is ignored.
    KEY_HMS        100milionseek API key kept on the server, same rule.
    RATE_PER_MIN   AI requests allowed per visitor per minute, default 40
"""
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from collections import defaultdict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

import chat
import sites
import games
import music
import tglsc
import tiktok

UPSTREAMS = {
    "crax": os.environ.get("UP_CRAX", "https://gpt.crax.lol").rstrip("/"),
    "hms": os.environ.get("UP_HMS", "https://100milionseek.top").rstrip("/"),
}
SERVER_KEYS = {"crax": os.environ.get("KEY_CRAX", "").strip(), "hms": os.environ.get("KEY_HMS", "").strip()}
PORT = int(os.environ.get("PORT", "8787"))
HOST = "0.0.0.0" if (os.environ.get("RENDER") or os.environ.get("HOST_ALL")) else "127.0.0.1"
ALLOW = {o.strip().rstrip("/") for o in os.environ.get("ALLOW_ORIGINS", "https://zeylorya.github.io").split(",") if o.strip()}
# "null" is what a browser sends when the page is opened straight from a file, so a downloaded zynthra.html works too.
ALLOW.add("null")
RATE = int(os.environ.get("RATE_PER_MIN", "40"))
ROUTE = re.compile(r"^/p/(crax|hms)(/v1/(?:chat/completions|models))$")
LRC = re.compile(r"^/lrc(/api/(?:get|search))$")
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
MOVIE_FEED = re.compile(r"^/movies/feed/(new|add)(?:/([1-9][0-9]{0,2}))?$")
MOVIE_CACHE = {}
MOVIE_CACHE_LOCK = threading.Lock()

_hits = defaultdict(deque)
_lock = threading.Lock()


def too_many(ip):
    now = time.time()
    with _lock:
        q = _hits[ip]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= RATE:
            return True
        q.append(now)
        if len(_hits) > 5000:
            for k in [k for k, v in _hits.items() if not v or now - v[-1] > 60]:
                _hits.pop(k, None)
    return False


class Handler(BaseHTTPRequestHandler):
    server_version = "ZynthraServer"

    def log_message(self, fmt, *args):
        print("%s  %s" % (self.command, self.path[:120]))

    def _origin_ok(self):
        """True when there is no Origin header, it is this server itself, or it is on the allow list."""
        o = (self.headers.get("Origin") or "").rstrip("/")
        if not o:
            return True
        if o in ALLOW:
            return True
        host = (self.headers.get("X-Forwarded-Host") or self.headers.get("Host") or "").split(",")[0].strip()
        return urlparse(o).netloc == host

    def _cors(self):
        o = (self.headers.get("Origin") or "").rstrip("/")
        if o and self._origin_ok():
            self.send_header("Access-Control-Allow-Origin", o)
            self.send_header("Vary", "Origin")

    def _ip(self):
        xf = self.headers.get("X-Forwarded-For", "")
        return xf.split(",")[0].strip() if xf else self.client_address[0]

    def _send(self, status, body=b"", ctype="text/plain; charset=utf-8"):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        if not self._origin_ok():
            return self._send(403, b"origin not allowed")
        self.send_response(204)
        self._cors()
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Access-Control-Max-Age", "86400")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        path = self.path.split("?")[0]
        movie = MOVIE_FEED.match(path)
        if movie:
            if not self._origin_ok():
                return self._send(403, b"origin not allowed")
            if too_many("movies:" + self._ip()):
                return self._send(429, b'{"error":"too many movie requests"}', "application/json")
            kind, page = movie.group(1), movie.group(2)
            key = (kind, page or "")
            now = time.time()
            with MOVIE_CACHE_LOCK:
                cached = MOVIE_CACHE.get(key)
            if cached and now - cached[0] < 300:
                return self._send(200, cached[1], "application/json; charset=utf-8")
            upstream = "https://vidsrc.mov/vapi/movie/" + kind + ("/" + page if page else "")
            request = urllib.request.Request(upstream, headers={"User-Agent": UA, "Accept": "application/json"})
            try:
                with urllib.request.urlopen(request, timeout=25) as response:
                    body = response.read(4 * 1024 * 1024 + 1)
                    status = response.status
            except urllib.error.HTTPError as error:
                return self._send(error.code, error.read(1024 * 1024), "application/json")
            except Exception as error:
                print("Movie feed error:", type(error).__name__)
                return self._send(502, b'{"error":"movie catalog upstream is unavailable"}', "application/json")
            if len(body) > 4 * 1024 * 1024:
                return self._send(502, b'{"error":"movie catalog response was too large"}', "application/json")
            try:
                payload = json.loads(body)
                if not isinstance(payload, dict) or not isinstance(payload.get("result"), list):
                    raise ValueError("unexpected response shape")
            except Exception:
                return self._send(502, b'{"error":"movie catalog returned an unexpected response"}', "application/json")
            with MOVIE_CACHE_LOCK:
                MOVIE_CACHE[key] = (now, body)
            return self._send(status, body, "application/json; charset=utf-8")
        if path == "/healthz":
            return self._send(200, b"ok")
        if path == "/":
            return self._send(200, b"Zynthra server is running.")
        if path == "/chat":
            if not self._origin_ok():
                return self._send(403, b"origin not allowed")
            return chat.serve(self, self._ip())
        l = LRC.match(path)
        if l:
            if not self._origin_ok():
                return self._send(403, b"origin not allowed")
            return self._lyrics(l.group(1))
        if path == "/nlyr":
            if not self._origin_ok():
                return self._send(403, b"origin not allowed")
            # counted apart from AI requests, so playing music cannot use those up
            if too_many("lyrics:" + self._ip()):
                return self._send(429, b'{"error":"too many requests"}', "application/json")
            status, data = music.serve(self.path.partition("?")[2])
            return self._send(status, json.dumps(data).encode(), "application/json")
        if path in ("/poki", "/playgama"):
            if not self._origin_ok():
                return self._send(403, b"origin not allowed")
            name = path[1:]
            if too_many(name + ":" + self._ip()):
                return self._send(429, b'{"error":"too many requests"}', "application/json")
            found = sites.games(name)
            return self._send(200 if found else 502, json.dumps({"games": found}).encode(), "application/json")
        if path == "/tglsc":
            if not self._origin_ok():
                return self._send(403, b"origin not allowed")
            if too_many("tglsc:" + self._ip()):
                return self._send(429, b'{"error":"too many requests"}', "application/json")
            found = tglsc.games()
            return self._send(200 if found else 502, json.dumps({"games": found}).encode(), "application/json")
        # an <img> sends no origin; only games on the Poki list are looked up
        if path == "/pkcover":
            url = sites.cover(self.path.partition("?")[2].split("&")[0].removeprefix("s="))
            if not url:
                return self._send(404, b"no cover")
            self.send_response(302)
            self.send_header("Location", url)
            self.send_header("Cache-Control", "public, max-age=86400")
            self.send_header("Content-Length", "0")
            return self.end_headers()
        # loaded by the proxy, which does not send the site's origin; games.py only allows its own repos
        if path == "/game":
            if too_many("game:" + self._ip()):
                return self._send(429, b"too many requests, wait a minute")
            return self._send(*games.serve(self.path.partition("?")[2]))
        if path.startswith("/tt/"):
            if not self._origin_ok():
                return self._send(403, b"origin not allowed")
            query = self.path.partition("?")[2]
            if path == "/tt/media":
                return tiktok.media(self, query)
            if too_many("tiktok:" + self._ip()):
                return self._send(429, b'{"error":"too many requests, wait a minute"}', "application/json")
            status, data = tiktok.serve(path, query)
            return self._send(status, json.dumps(data).encode(), "application/json")
        m = ROUTE.match(path)
        if m:
            self._proxy(m, None)
        else:
            self._send(404, b"not found")

    def do_POST(self):
        m = ROUTE.match(self.path.split("?")[0])
        if not m:
            return self._send(404, b"not found")
        n = int(self.headers.get("Content-Length") or 0)
        if n > 25 * 1024 * 1024:
            return self._send(413, b'{"error":{"message":"request too large"}}', "application/json")
        self._proxy(m, self.rfile.read(n))

    def _lyrics(self, p):
        q = self.path.split("?", 1)[1] if "?" in self.path else ""
        req = urllib.request.Request("https://lrclib.net" + p + "?" + q,
                                     headers={"User-Agent": "ZynthraMusic/1 (start page)"})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                self._send(r.status, r.read(), "application/json")
        except urllib.error.HTTPError as e:
            self._send(e.code, e.read(), "application/json")
        except Exception:
            self._send(502, b"{}", "application/json")

    def _proxy(self, m, body):
        if not self._origin_ok():
            return self._send(403, b'{"error":{"message":"this site is not allowed to use the relay"}}', "application/json")
        if too_many(self._ip()):
            return self._send(429, b'{"error":{"message":"too many requests, wait a minute"}}', "application/json")
        name = m.group(1)
        url = UPSTREAMS[name] + m.group(2)
        headers = {"Content-Type": "application/json", "User-Agent": UA}
        if SERVER_KEYS[name]:
            headers["Authorization"] = "Bearer " + SERVER_KEYS[name]
        else:
            auth = self.headers.get("Authorization", "")
            if auth:
                headers["Authorization"] = auth
        req = urllib.request.Request(url, data=body, headers=headers, method=self.command)
        try:
            resp = urllib.request.urlopen(req, timeout=120)
        except urllib.error.HTTPError as e:
            return self._send(e.code, e.read(), e.headers.get("Content-Type", "application/json"))
        except Exception as e:  # network trouble
            msg = json.dumps({"error": {"message": "relay could not reach the AI service: %s" % type(e).__name__}}).encode()
            return self._send(502, msg, "application/json")
        self.send_response(resp.status)
        self.send_header("Content-Type", resp.headers.get("Content-Type", "application/json"))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("Connection", "close")
        self._cors()
        self.end_headers()
        self.close_connection = True
        try:
            while True:
                chunk = resp.read1(65536)
                if not chunk:
                    break
                self.wfile.write(chunk)
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            resp.close()


if __name__ == "__main__":
    shown = "127.0.0.1" if HOST == "127.0.0.1" else "0.0.0.0"
    print("The Zynthra server is running at http://%s:%d  (Ctrl+C to stop)" % (shown, PORT))
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
