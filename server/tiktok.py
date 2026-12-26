"""TikTok relay for Zynthra's own player.

Video lists come from tikwm.com (unofficial, can change or rate-limit at any time).
Videos and pictures are streamed through this server so the visitor's device only talks to it.
Only links this server handed out itself (signed) are streamed, so it is not an open proxy.
"""
import hashlib
import hmac
import json
import os
import re
import threading
import time
import urllib.parse
import urllib.request

API = os.environ.get("UP_TIKWM", "https://www.tikwm.com").rstrip("/")
HOSTS = ("tikwm.com", "tiktokcdn.com", "tiktokcdn-us.com", "tiktokcdn-eu.com", "tiktokv.com",
         "tiktokv.us", "tiktok.com", "muscdn.com", "byteoversea.com", "ibytedtos.com")
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
KEY = os.urandom(32)  # links stop working after a restart; the page just reloads the list
TTL = 90
GAP = 1.1  # tikwm allows about one request a second

_cache = {}
_lock = threading.Lock()
_last = 0.0


def allowed(url):
    u = urllib.parse.urlparse(url)
    host = (u.hostname or "").lower()
    return u.scheme == "https" and any(host == h or host.endswith("." + h) for h in HOSTS)


def sign(url):
    return hmac.new(KEY, url.encode(), hashlib.sha256).hexdigest()[:32]


def link(url):
    """A signed /tt/media path for an upstream file, or ''."""
    if not url:
        return ""
    if url.startswith("/"):
        url = API + url
    if url.startswith("http://"):
        url = "https://" + url[7:]
    if not allowed(url):
        return ""
    return "/tt/media?" + urllib.parse.urlencode({"u": url, "s": sign(url)})


def fetch(path, params):
    """tikwm's "data" for one request, cached briefly and spaced out."""
    global _last
    url = API + path + "?" + urllib.parse.urlencode(params)
    with _lock:
        hit = _cache.get(url)
        if hit and time.time() - hit[0] < TTL:
            return hit[1]
        wait = max(0.0, _last + GAP - time.time())
        _last = time.time() + wait
    time.sleep(wait)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        got = json.loads(r.read().decode("utf-8", "replace"))
    if got.get("code") != 0:
        raise ValueError(str(got.get("msg") or "no answer")[:120])
    data = got.get("data")
    with _lock:
        if len(_cache) > 200:
            _cache.clear()
        _cache[url] = (time.time(), data)
    return data


def item(v):
    author, music = v.get("author") or {}, v.get("music_info") or {}
    out = {
        "id": str(v.get("video_id") or v.get("id") or v.get("aweme_id") or ""),
        "author": str(author.get("unique_id") or ""),
        "name": str(author.get("nickname") or ""),
        "avatar": link(author.get("avatar")),
        "title": str(v.get("title") or ""),
        "sound": str(music.get("title") or ""),
        "likes": v.get("digg_count") or 0,
        "comments": v.get("comment_count") or 0,
        "shares": v.get("share_count") or 0,
        "video": link(v.get("play")),
        "cover": link(v.get("origin_cover") or v.get("cover")),
    }
    return out if re.fullmatch(r"\d{5,25}", out["id"]) and out["video"] else None


def serve(path, query):
    """(status, object) for /tt/feed, /tt/search and /tt/video."""
    q = dict(urllib.parse.parse_qsl(query))
    region = re.sub(r"[^A-Z]", "", q.get("region", "US").upper())[:2] or "US"
    try:
        cursor = max(0, int(q.get("cursor") or 0))
    except ValueError:
        cursor = 0
    try:
        next_cursor, more = 0, True
        if path == "/tt/feed":
            # "page" keeps each step past the 90 s cache, so scrolling asks for a fresh list
            raw = fetch("/api/feed/list", {"region": region, "count": 12, "page": cursor})
            next_cursor = cursor + 1
        elif path == "/tt/search":
            words = q.get("q", "").strip()[:100]
            if not words:
                return 400, {"error": "nothing to search for"}
            data = fetch("/api/feed/search", {"keywords": words, "count": 12, "cursor": cursor}) or {}
            raw, next_cursor, more = data.get("videos"), data.get("cursor") or 0, bool(data.get("hasMore"))
        elif path == "/tt/video":
            url = q.get("url", "").strip()[:300]
            if not allowed(url):
                return 400, {"error": "that is not a TikTok link"}
            raw, more = [fetch("/api/", {"url": url}) or {}], False
        else:
            return 404, {"error": "not found"}
        items = [x for x in (item(v) for v in raw or []) if x]
        return 200, {"items": items, "cursor": next_cursor, "more": more}
    except ValueError as e:
        return 502, {"error": "TikTok list service said: %s" % e}
    except Exception as e:
        print("tiktok error", type(e).__name__, e)
        # show the cause on the page, so it can be fixed without digging through server logs
        why = "HTTP %s" % e.code if hasattr(e, "code") else type(getattr(e, "reason", e)).__name__
        return 502, {"error": "the TikTok list service did not answer (%s)" % why}


class _Checked(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed(newurl) and not newurl.startswith(API + "/"):
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = urllib.request.build_opener(_Checked)


def media(handler, query):
    """Stream one signed file, passing Range through so videos can seek."""
    q = dict(urllib.parse.parse_qsl(query))
    url = q.get("u", "")
    if not hmac.compare_digest(q.get("s", "").encode(), sign(url).encode()):
        return handler._send(403, b"link expired")
    headers = {"User-Agent": UA}
    rng = handler.headers.get("Range", "")
    if re.fullmatch(r"bytes=\d*-\d*", rng):
        headers["Range"] = rng
    try:
        resp = _opener.open(urllib.request.Request(url, headers=headers), timeout=30)
    except Exception as e:
        print("tiktok media error", type(e).__name__)
        return handler._send(502, b"could not get that file")
    with resp:
        ctype = resp.headers.get("Content-Type", "")
        if not ctype.startswith(("video/", "image/", "audio/", "application/octet-stream")):
            return handler._send(502, b"not a media file")
        handler.send_response(resp.status)
        handler.send_header("Content-Type", ctype)
        for name in ("Content-Length", "Content-Range"):
            if resp.headers.get(name):
                handler.send_header(name, resp.headers[name])
        handler.send_header("Accept-Ranges", "bytes")
        handler.send_header("Cache-Control", "private, max-age=600")
        handler.send_header("X-Content-Type-Options", "nosniff")
        handler.send_header("Connection", "close")
        handler._cors()
        handler.end_headers()
        handler.close_connection = True
        try:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                handler.wfile.write(chunk)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            pass
