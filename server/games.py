"""Serve game pages from a few GitHub repos as real web pages.

jsDelivr sends .html files as plain text, so the Zynthra proxy would show their code.
Only the repos below are allowed, so this is not an open proxy.
"""
import html
import re
import urllib.parse
import urllib.request

ALLOWED = ("https://cdn.jsdelivr.net/gh/bestsabplayerox/html@",
           "https://cdn.jsdelivr.net/gh/NoahsAmazingTutoringHelp/",
           "https://cdn.jsdelivr.net/gh/gmshelf/seraph@main/",
           "https://cdn.jsdelivr.net/gh/gmshelf/truffled@main/",
           "https://raw.githubusercontent.com/gn-math/html/main/",
           "https://brainworxedu.github.io/games/")
LIMIT = 30 * 1024 * 1024


def allowed(url):
    path = urllib.parse.unquote(urllib.parse.urlparse(url).path)
    return url.startswith(ALLOWED) and ".." not in path and path.lower().endswith(".html")


def with_base(page, url):
    """Relative links in the game must keep pointing at jsDelivr, not at this server."""
    if re.search(rb"<base\s[^>]*href", page[:20000], re.I):
        return page
    tag = b'<base href="' + html.escape(url.rsplit("/", 1)[0] + "/").encode() + b'">'
    m = re.search(rb"<head[^>]*>", page, re.I) or re.search(rb"<html[^>]*>", page, re.I)
    at = m.end() if m else 0
    if not m and page.lstrip()[:9].lower() == b"<!doctype":
        at = page.index(b">") + 1
    return page[:at] + tag + page[at:]


def without_ads(page):
    """The bestsabplayerox games carry the same two ad side panels and an obfuscated script that fills them."""
    at = page.find(b'id="sidebarad1">')
    if at < 0:
        return page
    def keep(m):
        return b"" if m.start() > at and len(re.findall(rb"_0x[0-9a-f]{4}", m[0])) > 20 else m[0]
    page = re.sub(rb"<script[^>]*>.*?</script>", keep, page, flags=re.S | re.I)
    return page + b"<style>#sidebarad1,#sidebarad2{display:none!important}</style>"


def without_loader(page):
    """The gn-math games start with an obfuscated ad loader in <script data-r> tags, and a few add AdSense."""
    def keep(m):
        tag, body = m[1], m[2]
        loader = b"data-r=" in tag and (len(re.findall(rb"_0x[0-9a-f]{4}", body)) > 20
                                        or re.match(rb'\s*window\["x[0-9a-f]+"\]\("', body))
        return b"" if loader or b"pagead2.googlesyndication.com" in tag else m[0]
    return re.sub(rb"<script\b([^>]*)>(.*?)</script>", keep, page, flags=re.S | re.I)


# Many games have a fixed size and sit in the corner of a white page. This stretches such a game to the
# window, keeping its shape. A game that already fills most of the window is left alone.
FIT = b"""<script>(()=>{
let el,ratio,tries=0;
const put=()=>{if(!el||!el.isConnected)return;
  const w=Math.min(innerWidth,innerHeight*ratio),h=w/ratio;
  const set=(k,v)=>el.style.setProperty(k,v,'important');
  for(let p=el.parentElement;p;p=p.parentElement){p.style.setProperty('transform','none','important')}
  set('position','fixed');set('left',(innerWidth-w)/2+'px');set('top',(innerHeight-h)/2+'px');
  set('width',w+'px');set('height',h+'px');set('max-width','none');set('max-height','none');
  set('margin','0');set('padding','0');set('border','0');set('z-index','1000');
  document.documentElement.style.background=document.body.style.background='#000';};
const find=()=>{
  const all=[...document.querySelectorAll('canvas,ruffle-player,ruffle-embed,embed,object')];
  const best=all.map(e=>[e,e.getBoundingClientRect()]).filter(x=>x[1].width>=300&&x[1].height>=200)
    .sort((a,b)=>b[1].width*b[1].height-a[1].width*a[1].height)[0];
  if(best){const r=best[1];if(r.width<innerWidth*.9&&r.height<innerHeight*.9){el=best[0];ratio=r.width/r.height;put()}}
  if(!el&&++tries<120)setTimeout(find,1000);};
addEventListener('resize',()=>{el?put():find()});
setTimeout(find,1500);
})()</script>"""


def sources(url):
    """The address, then the same GitHub file through the other host, for when one refuses or is down."""
    m = re.match(r"https://cdn\.jsdelivr\.net/gh/([^/]+)/([^/@]+)(?:@([^/]+))?/(.+)", url)
    if m:
        other = "https://raw.githubusercontent.com/%s/%s/%s/%s" % (m[1], m[2], m[3] or "HEAD", m[4])
    else:
        m = re.match(r"https://raw\.githubusercontent\.com/([^/]+)/([^/]+)/([^/]+)/(.+)", url)
        other = m and "https://cdn.jsdelivr.net/gh/%s/%s@%s/%s" % m.groups()
    return [u for u in (url, other) if u]


def fetch(url):
    """(page, "") or (None, why it failed)"""
    why = []
    for source in sources(url):
        try:
            # some game file names have spaces, which urllib refuses
            safe = urllib.parse.quote(source, safe=":/?&=@%+,;!'()*$~#[]-._")
            req = urllib.request.Request(safe, headers={"User-Agent": "Zynthra"})
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.read(LIMIT + 1), ""
        except Exception as e:
            code = getattr(e, "code", None)
            why.append("%s: %s" % (urllib.parse.urlparse(source).netloc, "HTTP %d" % code if code else type(e).__name__))
            print("game error", source, type(e).__name__, e)
    return None, ", ".join(why)


def serve(query):
    """(status, body, content type) for /game?u=..."""
    url = dict(urllib.parse.parse_qsl(query)).get("u", "")
    if not allowed(url):
        return 403, b"that game address is not allowed", "text/plain"
    page, why = fetch(url)
    if page is None:
        return 502, ("could not load that game (%s)" % why).encode(), "text/plain"
    if len(page) > LIMIT:
        return 502, b"that game is too big", "text/plain"
    page = without_loader(page) if "/gn-math/" in url or "//brainworxedu." in url else without_ads(page)
    return 200, with_base(page, url) + FIT, "text/html; charset=utf-8"
