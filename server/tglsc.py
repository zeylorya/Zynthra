"""The TGLSC library, from the public list its owners offer to other game sites."""
import json
import threading
import time
import urllib.parse
import urllib.request

API = "https://glseries.net/api/cdn"
SITE = "https://glseries.net/"
_lock = threading.Lock()
_cache, _until = [], 0


def parse(data):
    """[[title, game address, cover address], ...], keeping only addresses on their own site."""
    out = []
    for g in data.get("data", []):
        title = str(g.get("title") or "").strip()
        url = urllib.parse.urljoin(SITE, str(g.get("embed_url") or ""))
        cover = urllib.parse.urljoin(SITE, str(g.get("thumbnail") or ""))
        if title and url.startswith(SITE) and url != SITE:
            out.append([title, url, cover if cover.startswith(SITE) else ""])
    return sorted(out, key=lambda g: g[0].lower())


def games():
    global _cache, _until
    with _lock:
        if time.time() >= _until:
            try:
                req = urllib.request.Request(API, headers={"User-Agent": "Mozilla/5.0 (compatible; Zynthra)"})
                with urllib.request.urlopen(req, timeout=30) as r:
                    _cache = parse(json.loads(r.read(5 * 1024 * 1024)))
                _until = time.time() + 24 * 3600
            except Exception as e:
                print("tglsc error", type(e).__name__, e)
                _until = time.time() + 60
        return _cache
