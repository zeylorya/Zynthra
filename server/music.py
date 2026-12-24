"""NetEase lyrics for Zynthra Music, used when LRCLIB has no synced lines.

Lyrics only; no audio passes through this server.
"""
import json
import re
import threading
import time
import urllib.parse
import urllib.request

_cache = {}
_lock = threading.Lock()
TTL = 600


def cached(key, make):
    now = time.time()
    with _lock:
        hit = _cache.get(key)
    if hit and now - hit[0] < TTL:
        return hit[1]
    value = make()
    with _lock:
        if len(_cache) > 500:
            _cache.clear()
        _cache[key] = (now, value)
    return value


# ---- NetEase lyrics ----
def _get_json(url):
    req = urllib.request.Request(url, headers={"Referer": "https://music.163.com/", "User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def _norm(s):
    return re.sub(r"[\W_]+", "", re.sub(r"[\(\[（【].*?[\)\]）】]", "", s or "").lower())


def netease_lyrics(track, artist, dur):
    """The LRC text for the song that matches title, artist and length, or ''."""
    def make():
        found = _get_json("https://music.163.com/api/search/get?" + urllib.parse.urlencode(
            {"s": (track + " " + artist).strip(), "type": 1, "limit": 8}))
        want, who = _norm(track), _norm(artist)
        for s in (found.get("result") or {}).get("songs") or []:
            names = [_norm(a.get("name")) for a in s.get("artists") or []]
            if not want or _norm(s.get("name")) != want:
                continue
            if who and not any(n and (n in who or who in n) for n in names):
                continue
            if dur and abs((s.get("duration") or 0) / 1000 - dur) > 8:
                continue
            got = _get_json("https://music.163.com/api/song/lyric?" + urllib.parse.urlencode(
                {"id": s["id"], "lv": 1, "tv": -1}))
            return (got.get("lrc") or {}).get("lyric") or ""
        return ""
    return cached(("ly", track.lower(), artist.lower(), dur), make)


def serve(query):
    """(status, object) for an /nlyr request."""
    q = dict(urllib.parse.parse_qsl(query))
    try:
        dur = int(float(q.get("dur") or 0))
    except (ValueError, OverflowError):
        dur = 0
    try:
        return 200, {"lrc": netease_lyrics(q.get("track", "")[:150], q.get("artist", "")[:100], dur)}
    except Exception as e:  # upstream changed or unreachable
        print("lyrics error", type(e).__name__)
        return 502, {"error": "the lyrics service did not answer"}
