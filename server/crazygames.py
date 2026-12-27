"""The CrazyGames library: titles and page names read from crazygames.com/sitemap/games.

The browser cannot read that site directly, so this server does, and keeps the list for a day.
Only the fixed address below is ever fetched.
"""
import concurrent.futures
import html
import re
import threading
import time
import urllib.request

LIST = "https://www.crazygames.com/sitemap/games"
LINK = re.compile(r'<a\b[^>]*?href="(?:https://www\.crazygames\.com)?/game/([a-z0-9-]+)"[^>]*>(.*?)</a>', re.S)
MAX_PAGES = 80
KEEP = 24 * 3600
_lock = threading.Lock()
_cache, _until = [], 0


def parse(page):
    out = []
    for slug, inner in LINK.findall(page):
        title = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", inner)).split())
        if title:
            out.append((slug, title))
    return out


def fetch(n):
    url = LIST if n == 1 else f"{LIST}/{n}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; Zynthra)"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.read(5 * 1024 * 1024).decode("utf-8", "replace")
    except Exception as e:
        print("crazygames error", n, type(e).__name__, e)
        return ""


def games():
    """[[title, slug], ...], empty if the site could not be read."""
    global _cache, _until
    with _lock:
        if time.time() < _until:
            return _cache
        first = fetch(1)
        last = max([int(n) for n in re.findall(r"/sitemap/games/(\d+)", first)] or [1])
        with concurrent.futures.ThreadPoolExecutor(6) as pool:
            rest = list(pool.map(fetch, range(2, min(last, MAX_PAGES) + 1)))
        found = {}
        for page in [first, *rest]:
            for slug, title in parse(page):
                found.setdefault(slug, title)
        complete = bool(found) and all(rest)
        if len(found) >= len(_cache):
            _cache = sorted(([t, s] for s, t in found.items()), key=lambda g: g[0].lower())
        # a partial or failed read is tried again soon
        _until = time.time() + (KEEP if complete else 300)
        return _cache


# Covers: each game page names its own image (og:image). Looked up one game at a time, as tiles come into view.
OG = re.compile(r'<meta\b[^>]*?property="og:image"[^>]*?content="([^"]+)"')
IMAGES = "https://imgs.crazygames.com/"
_covers = {}
_slots = threading.BoundedSemaphore(4)


def parse_cover(page):
    m = OG.search(page)
    url = html.unescape(m[1]) if m else ""
    if not url.startswith(IMAGES) or any(c in url for c in "\r\n "):
        return ""
    # ask their image server for a small square, the shape of a tile
    return url.split("?")[0] + "?metadata=none&quality=75&width=300&height=300&fit=crop"


def cover(slug):
    """Address of a listed game's cover image, or an empty string."""
    if slug in _covers:
        return _covers[slug]
    if slug not in {g[1] for g in games()}:
        return ""
    url = ""
    for attempt in range(3):
        if attempt:
            time.sleep(2 * attempt)  # outside the slot, so other covers carry on
        with _slots:
            try:
                req = urllib.request.Request("https://www.crazygames.com/game/" + slug,
                                             headers={"User-Agent": "Mozilla/5.0 (compatible; Zynthra)"})
                with urllib.request.urlopen(req, timeout=20) as r:
                    url = parse_cover(r.read(5 * 1024 * 1024).decode("utf-8", "replace"))
                break
            except Exception as e:
                print("crazygames cover error", slug, type(e).__name__, e)
    if url:
        _covers[slug] = url
    return url
