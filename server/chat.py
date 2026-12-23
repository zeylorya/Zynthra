"""Zynthra Haven: live chat over WebSocket. Standard library only, no database.

Nothing is written to disk. The last 100 messages of each Haven channel are kept
in memory. Direct messages are passed along and never stored; each browser keeps
its own friends and history, and resends anything the other side has not received.
"""
import base64
import hashlib
import json
import re
import socket
import struct
import threading
import time
from collections import deque

CHANNELS = ("general", "games", "off-topic")
MAX_FRAME = 16 * 1024
MAX_TEXT = 2000
MAX_TOTAL = 200
MAX_PER_IP = 8
IDLE = 75  # seconds without anything from the browser (it pings every 25)
KINDS = ("req", "accept", "decline", "remove", "dm", "ack")

_lock = threading.RLock()
_clients = set()
_history = {c: deque(maxlen=100) for c in CHANNELS}
_ids = re.compile(r"^[0-9a-f]{12}$")
_secret = re.compile(r"^[0-9a-f]{64}$")
_mid = re.compile(r"^[0-9a-z-]{6,40}$")


def user_id(secret):
    """The public id comes from the private key, so nobody can pose as someone else."""
    return hashlib.sha256(secret.encode()).hexdigest()[:12]


def clean_name(s):
    s = "".join(ch for ch in str(s or "") if ch.isprintable()).strip()
    return s[:24] or "Guest"


def clean_color(s):
    return s if isinstance(s, str) and re.match(r"^#[0-9a-fA-F]{6}$", s) else "#8aa2ff"


class Client:
    def __init__(self, sock, ip):
        self.sock, self.ip = sock, ip
        self.id = None
        self.name, self.color = "Guest", "#8aa2ff"
        self.watch = set()
        self.recent = deque()  # times of chat messages
        self.frames = deque()  # times of everything
        self.wlock = threading.Lock()
        self.dead = False

    def send(self, obj):
        self.frame(0x1, json.dumps(obj, separators=(",", ":")).encode())

    def frame(self, op, data):
        n = len(data)
        if n < 126:
            head = struct.pack("!BB", 0x80 | op, n)
        elif n < 65536:
            head = struct.pack("!BBH", 0x80 | op, 126, n)
        else:
            head = struct.pack("!BBQ", 0x80 | op, 127, n)
        try:
            with self.wlock:
                if not self.dead:
                    self.sock.sendall(head + data)
        except OSError:
            self.dead = True
            try:
                self.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def _exact(rfile, n):
    data = rfile.read(n)
    if data is None or len(data) < n:
        raise ConnectionError("closed")
    return data


def read_message(rfile, client):
    """Returns the next text message, or None when the browser closes."""
    buf, started = b"", False
    while True:
        b1, b2 = _exact(rfile, 2)
        fin, op, masked, n = b1 & 0x80, b1 & 0x0F, b2 & 0x80, b2 & 0x7F
        if n == 126:
            n = struct.unpack("!H", _exact(rfile, 2))[0]
        elif n == 127:
            n = struct.unpack("!Q", _exact(rfile, 8))[0]
        if not masked or n + len(buf) > MAX_FRAME:
            return None
        mask = _exact(rfile, 4)
        data = bytes(b ^ mask[i & 3] for i, b in enumerate(_exact(rfile, n)))
        if op == 0x8:
            return None
        if op == 0x9:
            client.frame(0xA, data[:125])
            continue
        if op == 0xA:
            continue
        if op == 0x1 and not started:
            started = True
        elif not (op == 0x0 and started):
            return None
        buf += data
        if fin:
            return buf.decode("utf-8", "replace")


def _online(uid):
    return [c for c in _clients if c.id == uid]


def _members():
    seen = {}
    for c in _clients:
        if c.id:
            seen[c.id] = {"id": c.id, "name": c.name, "color": c.color}
    return sorted(seen.values(), key=lambda m: m["name"].lower())


def _broadcast(obj):
    with _lock:
        targets = [c for c in _clients if c.id]
    for c in targets:
        c.send(obj)


def _presence(uid, on):
    with _lock:
        watchers = [c for c in _clients if uid in c.watch and c.id != uid]
    for c in watchers:
        c.send({"t": "presence", "on": on, "ids": [uid]})


def _rate(q, limit, window):
    now = time.time()
    while q and now - q[0] > window:
        q.popleft()
    if len(q) >= limit:
        return False
    q.append(now)
    return True


def _set_watch(c, ids):
    if not isinstance(ids, list):
        return
    c.watch = {i for i in ids[:500] if isinstance(i, str) and _ids.match(i)}
    with _lock:
        here = [i for i in c.watch if _online(i)]
    c.send({"t": "presence", "on": True, "ids": here})


def handle(c, m):
    t = m.get("t")
    if t == "ping":
        return c.send({"t": "pong"})
    if t == "hello":
        secret = m.get("secret")
        if c.id or not isinstance(secret, str) or not _secret.match(secret):
            return
        uid = user_id(secret)
        with _lock:
            first = not _online(uid)
            c.id, c.name, c.color = uid, clean_name(m.get("name")), clean_color(m.get("color"))
            history = {k: list(v) for k, v in _history.items()}
            members = _members()
        c.send({"t": "welcome", "id": uid, "channels": list(CHANNELS), "history": history, "members": members})
        _set_watch(c, m.get("watch"))
        _broadcast({"t": "members", "members": members})
        if first:
            _presence(uid, True)
        return
    if not c.id:
        return
    if t == "watch":
        return _set_watch(c, m.get("ids"))
    if t == "profile":
        if not _rate(c.recent, 8, 5):
            return
        with _lock:
            c.name, c.color = clean_name(m.get("name")), clean_color(m.get("color"))
            members = _members()
        return _broadcast({"t": "members", "members": members})
    if t == "say":
        ch, text = m.get("ch"), m.get("text")
        if ch not in CHANNELS or not isinstance(text, str) or not text.strip():
            return
        if not _rate(c.recent, 8, 5):
            return c.send({"t": "slow"})
        msg = {"mid": "%x-%s" % (time.time_ns(), c.id[:4]), "id": c.id, "name": c.name, "color": c.color,
               "text": text.strip()[:MAX_TEXT], "ts": int(time.time() * 1000)}
        with _lock:
            _history[ch].append(msg)
        return _broadcast({"t": "msg", "ch": ch, "m": msg})
    if t == "to":
        to, kind, mid = m.get("to"), m.get("kind"), m.get("mid")
        if not (isinstance(to, str) and _ids.match(to) and to != c.id and kind in KINDS
                and isinstance(mid, str) and _mid.match(mid)):
            return
        if kind in ("dm", "req") and not _rate(c.recent, 8, 5):
            return c.send({"t": "slow"})
        with _lock:
            targets = _online(to)
        out = {"t": "from", "id": c.id, "name": c.name, "color": c.color, "kind": kind, "mid": mid,
               "ts": int(time.time() * 1000)}
        if kind == "dm":
            text = m.get("text")
            if not isinstance(text, str) or not text.strip():
                return
            out["text"] = text.strip()[:MAX_TEXT]
        for x in targets:
            x.send(out)


def serve(handler, ip):
    """Turns one HTTP request into a chat connection and stays until it closes."""
    key = handler.headers.get("Sec-WebSocket-Key")
    if handler.headers.get("Upgrade", "").lower() != "websocket" or not key:
        return handler._send(426, b"this address is for the chat")
    sock = handler.connection
    c = Client(sock, ip)
    with _lock:
        if len(_clients) >= MAX_TOTAL or sum(x.ip == ip for x in _clients) >= MAX_PER_IP:
            return handler._send(503, b"chat is full")
        _clients.add(c)
    handler.close_connection = True
    try:
        accept = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
        sock.sendall(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                      "Sec-WebSocket-Accept: %s\r\n\r\n" % accept).encode())
        sock.settimeout(IDLE)
        while not c.dead:
            raw = read_message(handler.rfile, c)
            if raw is None or not _rate(c.frames, 120, 10):
                break
            try:
                m = json.loads(raw)
            except (ValueError, RecursionError):
                break
            if isinstance(m, dict):
                handle(c, m)
    except (OSError, ConnectionError):
        pass
    finally:
        with _lock:
            _clients.discard(c)
            gone = c.id and not _online(c.id)
            members = _members()
        c.dead = True
        if c.id:
            _broadcast({"t": "members", "members": members})
        if gone:
            _presence(c.id, False)
