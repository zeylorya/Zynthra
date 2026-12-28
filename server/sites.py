"""The Poki and Playgama libraries, read from the game sitemaps each site publishes.

The browser cannot read those sites directly, so this server does, and keeps each list for a day.
Only fixed addresses on the two sites are ever fetched.
"""
import concurrent.futures
import html
import re
import threading
import time
import urllib.request

KEEP = 24 * 3600
POKI_LIST = "https://poki.com/en/sitemaps/games.xml"
POKI_LINK = re.compile(r"<loc>\s*https://poki\.com/en/g/([a-z0-9-]+)\s*</loc>")
POKI_IMAGES = "https://img.poki-cdn.com/"
PG_INDEX = "https://playgama.com/sitemaps/v1/sitemap-index.xml"
PG_FILE = re.compile(r"<loc>\s*(https://playgama\.com/sitemaps/v1/sitemap-games-\d+\.xml)\s*</loc>")
PG_ENTRY = re.compile(r"<url>(.*?)</url>", re.S)
PG_LINK = re.compile(r"<loc>\s*https://playgama\.com/game/([a-z0-9-]+)\s*</loc>")
PG_IMAGE = re.compile(r"<image:loc>\s*(https://static\.playgama\.com/[^<\s]+)\s*</image:loc>")
_locks = {"poki": threading.Lock(), "playgama": threading.Lock()}
_cache = {}  # name -> (until, games)


def fetch(url):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; Zynthra)"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read(10 * 1024 * 1024).decode("utf-8", "replace")
    except Exception as e:
        print("sites error", url, type(e).__name__, e)
        return ""


def title(slug):
    words = [w.upper() if w in ("2d", "3d", "io", "fps") else w.capitalize() for w in slug.split("-") if w]
    if len(words) > 1 and words[-1] == "IO":
        words[-2:] = [words[-2] + ".io"]
    return " ".join(words)


def parse_poki(page):
    return [[title(slug), slug] for slug in dict.fromkeys(POKI_LINK.findall(page))]


def parse_playgama(page):
    out = []
    for entry in PG_ENTRY.findall(page):
        link, image = PG_LINK.search(entry), PG_IMAGE.search(entry)
        if link:
            out.append([title(link[1]), link[1], html.unescape(image[1]) if image else ""])
    return out


def read_poki():
    found = parse_poki(fetch(POKI_LIST))
    return found, bool(found)


def read_playgama():
    files = PG_FILE.findall(fetch(PG_INDEX)) or [
        f"https://playgama.com/sitemaps/v1/sitemap-games-{n}.xml" for n in range(1, 5)]
    found, complete = {}, True
    with concurrent.futures.ThreadPoolExecutor(2) as pool:  # large files, so few at once
        for games in pool.map(lambda u: parse_playgama(fetch(u)), files[:12]):
            complete = complete and bool(games)
            for g in games:
                found.setdefault(g[1], g)
    return list(found.values()), complete and bool(found)


def games(name):
    """Sorted game list of "poki" or "playgama", empty if the site could not be read."""
    with _locks[name]:
        until, old = _cache.get(name, (0, []))
        if time.time() < until:
            return old
        found, complete = read_poki() if name == "poki" else read_playgama()
        if len(found) < len(old):
            found = old
        found = sorted(found, key=lambda g: g[0].lower())
        # a partial or failed read is tried again soon
        _cache[name] = (time.time() + (KEEP if complete else 300), found)
        return found


# Poki's list has no pictures: each game page names its own (og:image), looked up as tiles come into view.
META = re.compile(r'<meta\b[^>]*?property="og:image"[^>]*>')
CONTENT = re.compile(r'\bcontent="([^"]+)"')
_covers = {}
_slots = threading.BoundedSemaphore(4)


def parse_cover(page):
    tag = META.search(page)
    m = CONTENT.search(tag[0]) if tag else None
    url = html.unescape(m[1]) if m else ""
    if not url.startswith(POKI_IMAGES) or any(c in url for c in "\r\n "):
        return ""
    # a small square, the shape of a tile
    return re.sub(r"width=\d+,height=\d+", "width=300,height=300", url)


def cover(slug):
    """Address of a listed Poki game's cover image, or an empty string."""
    if slug in _covers:
        return _covers[slug]
    if slug not in {g[1] for g in games("poki")}:
        return ""
    with _slots:
        url = parse_cover(fetch("https://poki.com/en/g/" + slug))
    if url:
        _covers[slug] = url
    return url
