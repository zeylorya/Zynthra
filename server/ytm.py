"""YouTube Music catalog for Zynthra Music, through ytmusicapi (no Google sign-in).

Catalog data only: search, albums, artists, playlists and lyrics. No audio passes
through this server; the page plays songs with YouTube's own embedded player.
Answers are already in the song shape the page uses for every other source.
"""
import re
import threading
import time
import urllib.parse
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from functools import partial

TYPES = ("songs", "videos", "artists", "albums", "playlists")
PAGE, MAX_OFFSET, TTL, KEEP = 20, 80, 600, 300
ID = re.compile(r"^[A-Za-z0-9_-]{2,100}$")
VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")

_cache = OrderedDict()
_busy = {}
_lock = threading.Lock()
_pool = ThreadPoolExecutor(max_workers=8)
_client = _lyric_client = None
_lyric_lock = threading.Lock()


def _new_client():
    import requests  # both come with ytmusicapi; imported late so the server runs without it
    from ytmusicapi import YTMusic
    session = requests.Session()
    session.request = partial(session.request, timeout=10)
    return YTMusic(requests_session=session)


def client():
    global _client
    with _lock:
        if _client is None:
            _client = _new_client()
        return _client


def cached(key, make):
    """make() once per key every TTL seconds, even when several visitors ask at once."""
    with _lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < TTL:
            _cache.move_to_end(key)
            return hit[1]
        gate = _busy.setdefault(key, threading.Lock())
    with gate:
        with _lock:
            hit = _cache.get(key)
        if hit and time.time() - hit[0] < TTL:
            return hit[1]
        try:
            value = make()  # a failure is not cached
            with _lock:
                _cache[key] = (time.time(), value)
                while len(_cache) > KEEP:
                    _cache.popitem(last=False)
            return value
        finally:
            with _lock:
                _busy.pop(key, None)


# ---- normalizers ----
def image(*sources):
    for thumbs in sources:
        if thumbs:
            url = max(thumbs, key=lambda t: t.get("width") or 0).get("url") or ""
            return re.sub(r"=w\d+-h\d+", "=w544-h544", url)
    return ""


def people(value, fallback=None):
    if isinstance(value, str):
        value = [{"name": value}]
    elif isinstance(value, dict):
        value = [value]
    out = [{"id": a.get("id") or "", "name": a.get("name") or ""} for a in value or [] if a.get("name")]
    return out or (fallback or [])


def seconds(item):
    if item.get("duration_seconds"):
        return int(item["duration_seconds"])
    total = 0
    for part in str(item.get("duration") or "").split(":"):
        if not part.isdigit():
            return 0
        total = total * 60 + int(part)
    return total


def track(item, album=None, artists=None, img="", video=False):
    vid = item.get("videoId")
    if not vid or not item.get("title"):
        return None
    own = item.get("album")
    if isinstance(own, str):
        own = {"name": own}
    own = own or album or {}
    return {"id": vid, "src": "yt", "name": item["title"], "artists": people(item.get("artists"), artists),
            "album": {"id": own.get("id") or (album or {}).get("id") or "", "name": own.get("name") or ""},
            "img": image(item.get("thumbnails")) or img, "dur": seconds(item) * 1000,
            "play": item.get("isAvailable") is not False, "video": video}


def tracks(items, **kw):
    return [t for t in (track(i, **kw) for i in items or []) if t]


def card(kind, item):
    """One artist, album or playlist tile, or None when it cannot be opened."""
    ident = item.get("browseId") or item.get("playlistId")
    name = item.get("title") or item.get("artist") or item.get("name")
    if not ident or not name:
        return None
    if kind == "artists":
        sub = "Artist"
    elif kind == "albums":
        sub = ", ".join(a["name"] for a in people(item.get("artists"))) or item.get("year") or "Album"
    else:
        sub = "By " + (", ".join(a["name"] for a in people(item.get("author"))) or "YouTube Music")
    return {"id": ident, "name": name, "img": image(item.get("thumbnails")), "sub": sub + " · YouTube Music"}


# ---- requests ----
def _search_one(q, kind, offset):
    want = offset + PAGE + 1  # one extra tells whether there is another page

    def make():
        found = client().search(q, filter=kind, limit=want)
        if kind in ("songs", "videos"):
            return tracks(found, video=kind == "videos")
        return [c for c in (card(kind, i) for i in found) if c]

    items = cached(("search", kind, q.lower(), want), make)
    return {"items": items[offset:offset + PAGE],
            "more": len(items) > offset + PAGE and offset + PAGE <= MAX_OFFSET}


def search(q, kinds, offset):
    jobs = {k: _pool.submit(_search_one, q, k, offset) for k in kinds}
    out, failed = {}, []
    for kind, job in jobs.items():
        try:
            out[kind] = job.result()
        except Exception as e:
            print("youtube music", kind, type(e).__name__)
            failed.append(kind)
    if len(failed) == len(kinds):
        raise RuntimeError("every search failed")
    out["failed"] = failed
    return out


def album(ident):
    a = client().get_album(ident)
    img, by = image(a.get("thumbnails")), people(a.get("artists"))
    return {"title": a.get("title") or "Album", "img": img, "year": a.get("year") or "",
            "by": ", ".join(x["name"] for x in by),
            "tracks": tracks(a.get("tracks"), album={"id": ident, "name": a.get("title")}, artists=by, img=img)}


def playlist(ident):
    p = client().get_playlist(ident, limit=100)
    return {"title": p.get("title") or "Playlist", "img": image(p.get("thumbnails")),
            "by": ", ".join(x["name"] for x in people(p.get("author"))), "tracks": tracks(p.get("tracks"))}


def artist(ident):
    a = client().get_artist(ident)
    name = a.get("name") or "Artist"
    me = [{"id": ident, "name": name}]
    songs = a.get("songs") or {}
    listed = songs.get("results")
    if songs.get("browseId"):  # the full list carries lengths and albums
        try:
            listed = client().get_playlist(songs["browseId"], limit=30).get("tracks") or listed
        except Exception as e:
            print("youtube music artist songs", type(e).__name__)
    releases = ((a.get("albums") or {}).get("results") or []) + ((a.get("singles") or {}).get("results") or [])
    albums = [card("albums", dict(r, artists=r.get("artists") or me)) for r in releases]
    return {"name": name, "img": image(a.get("thumbnails")), "subscribers": a.get("subscribers") or "",
            "tracks": tracks(listed, artists=me)[:30], "albums": [c for c in albums if c]}


def lyrics(ident):
    """{'lines': [{t, s}]} when timed, {'plain': text} when not, {} when there are none."""
    global _lyric_client
    browse = client().get_watch_playlist(ident, limit=1).get("lyrics")
    if not browse:
        return {}
    # get_lyrics(timestamps=True) switches the client to mobile mode while it runs, so it has its own
    with _lyric_lock:
        if _lyric_client is None:
            _lyric_client = _new_client()
        got = _lyric_client.get_lyrics(browse, timestamps=True)
    if not got or not got.get("lyrics"):
        return {}
    source = got.get("source") or ""
    if got.get("hasTimestamps"):
        return {"lines": [{"t": x.start_time, "s": x.text} for x in got["lyrics"]], "source": source}
    return {"plain": got["lyrics"], "source": source}


def serve(path, query):
    """(status, object) for a /yt/... request."""
    q = dict(urllib.parse.parse_qsl(query))
    what = path[len("/yt/"):]
    try:
        if what == "search":
            text = q.get("q", "").strip()[:150]
            kinds = [k for k in q.get("types", "songs").split(",") if k in TYPES]
            try:
                offset = max(0, min(int(q.get("offset") or 0), MAX_OFFSET))
            except ValueError:
                offset = 0
            if not text or not kinds:
                return 400, {"error": "nothing to search for"}
            return 200, search(text, list(dict.fromkeys(kinds)), offset)
        make = {"album": album, "playlist": playlist, "artist": artist, "lyrics": lyrics}.get(what)
        if not make:
            return 404, {"error": "not found"}
        ident = q.get("id", "")
        if not (VIDEO_ID if what == "lyrics" else ID).match(ident):
            return 400, {"error": "bad id"}
        return 200, cached((what, ident), lambda: make(ident))
    except ImportError:
        return 503, {"error": "YouTube Music is not installed on this server"}
    except Exception as e:  # upstream changed, blocked or unreachable
        print("youtube music", what, type(e).__name__)
        return 502, {"error": "YouTube Music did not answer"}
