"""Web results for Zynthra's own search page, read from DuckDuckGo's plain HTML page.

This is not an official API: DuckDuckGo can change the page or refuse a hosting
provider's address at any time.
"""
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

URL = "https://html.duckduckgo.com/html/?"
UA = "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0"


def real_link(href):
    """DuckDuckGo wraps links as //duckduckgo.com/l/?uddg=<address>. Ads and odd schemes give None."""
    u = urllib.parse.urlparse("https:" + href if href.startswith("//") else href)
    if (u.hostname or "").endswith("duckduckgo.com"):
        if u.path != "/l/":
            return None
        u = urllib.parse.urlparse(urllib.parse.parse_qs(u.query).get("uddg", [""])[0])
    if u.scheme not in ("http", "https") or (u.hostname or "").endswith("duckduckgo.com"):
        return None
    return u.geturl()


class Results(HTMLParser):
    def __init__(self):
        super().__init__()
        self.items = []
        self.part = None  # "title" or "text" while inside that link

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        a = dict(attrs)
        classes = (a.get("class") or "").split()
        if "result__a" in classes:
            url = real_link(a.get("href") or "")
            self.items.append({"url": url, "title": "", "text": ""})
            self.part = "title"
        elif "result__snippet" in classes and self.items:
            self.part = "text"

    def handle_endtag(self, tag):
        if tag == "a":
            self.part = None

    def handle_data(self, data):
        if self.part:
            self.items[-1][self.part] += data


def parse(page):
    p = Results()
    p.feed(page)
    return [r for r in p.items if r["url"] and r["title"].strip()][:20]


def serve(query):
    """Takes the raw query string of /search and returns (status, data)."""
    q = urllib.parse.parse_qs(query).get("q", [""])[0].strip()
    if not q or len(q) > 300:
        return 400, {"error": "Type something to search for."}
    req = urllib.request.Request(URL + urllib.parse.urlencode({"q": q}),
                                 headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.8"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            status, page = r.status, r.read(2_000_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        print("search: DuckDuckGo answered", e.code, flush=True)
        return 502, {"error": "DuckDuckGo refused the server's request (HTTP %d)." % e.code}
    except Exception as e:
        why = getattr(e, "reason", e)
        print("search: request failed:", repr(why), flush=True)
        return 502, {"error": "The server could not reach DuckDuckGo (%s)." % type(why).__name__}
    items = parse(page)
    # a bot check comes back as status 202 or a page with a challenge and no results
    if status != 200 or (not items and ("anomaly" in page or "challenge" in page)):
        return 502, {"error": "DuckDuckGo showed the server a bot check (HTTP %d)." % status}
    return 200, {"results": items}
