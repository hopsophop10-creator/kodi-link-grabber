# Link Grabber - a Kodi add-on that finds and plays the videos on any web page you give it.
import http.client
import http.cookiejar
import os
import re
import ssl
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from html.parser import HTMLParser

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin

import lghistory
import lgcache
import lgscreen
import himovies
import lgsubtitles

ADDON = xbmcaddon.Addon("plugin.video.linkgrabber")
BASE_URL = sys.argv[0]
HANDLE = int(sys.argv[1])
CLICKED = BASE_URL + (sys.argv[2] if len(sys.argv) > 2 else "")   # exactly what was clicked

ADDON_PATH = ADDON.getAddonInfo("path")
ICON = os.path.join(ADDON_PATH, "resources", "icon.png")
FANART = os.path.join(ADDON_PATH, "resources", "fanart.jpg")


def key_of(plugin_url):
    """Progress is remembered per video page/file, whichever list it was clicked from."""
    query = urllib.parse.urlparse(plugin_url).query
    return dict(urllib.parse.parse_qsl(query)).get("url", plugin_url)


CURRENT = key_of(CLICKED)
PARAMS = dict(urllib.parse.parse_qsl(sys.argv[2][1:] if len(sys.argv) > 2 else ""))
USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

VIDEO_EXT = ("mp4", "mkv", "webm", "avi", "mov", "m4v", "m3u8", "mpd", "ts", "flv", "wmv", "mpg", "mpeg")
AUDIO_EXT = ("mp3", "m4a", "aac", "flac", "ogg", "opus", "wav", "wma")
MEDIA_EXT = VIDEO_EXT + AUDIO_EXT
SKIP_EXT = ("jpg", "jpeg", "png", "gif", "webp", "svg", "ico", "css", "js", "pdf", "zip", "rar", "exe",
            "xml", "json", "woff", "woff2", "ttf", "txt", "srt", "vtt", "avif")

# Video/audio addresses written anywhere in the page, including inside scripts.
RAW_MEDIA_RE = re.compile(
    r"""(?:https?:)?//[^\s"'<>\\]{1,2000}?\.(?:%s)(?:\?[^\s"'<>\\]*)?(?=[\s"'<>\\]|$)""" % "|".join(MEDIA_EXT),
    re.IGNORECASE)
# Pictures written into the page itself: megabytes of random letters that the searches above crawl through.
INLINE_DATA_RE = re.compile(r"""data:[^,\s"'<>]{1,200};base64,[A-Za-z0-9+/=]+""", re.IGNORECASE)
# Player settings like  file: "/video/abc.m3u8"  or  "src":"..."
PLAYER_FIELD_RE = re.compile(
    r"""["']?(?:file|src|source|url|hls|video_url|videoUrl|stream)["']?\s*[:=]\s*["']([^"']+\.(?:%s)[^"']*)["']"""
    % "|".join(MEDIA_EXT), re.IGNORECASE)
# Video players named in the page's hidden description for search engines.
EMBED_FIELD_RE = re.compile(r'"(?:embedUrl|embed_url|contentUrl)"\s*:\s*"([^"]+)"', re.IGNORECASE)
BACKGROUND_RE = re.compile(r"""background(?:-image)?\s*:[^;]*url\(\s*['"]?([^'")]+)""", re.IGNORECASE)

DATA_ATTRS = ("data-src", "data-video", "data-file", "data-url", "data-stream", "data-embed", "data-link")
LAZY_IMG_ATTRS = ("data-src", "data-original", "data-lazy-src", "data-lazy", "data-echo", "src")
SEARCH_NAMES = ("s", "q", "query", "search", "keyword", "keywords", "k", "term", "searchword", "search_query", "story")
Q_MARK = "__LGQUERY__"
# Link text that says nothing about the video, e.g. "download 1 file" - use the file name instead.
GENERIC_LABEL_RE = re.compile(r"^(download|play|watch|stream|link|here|click here|mirror|server|open|view)\b"
                              r"[\w\s]{0,15}$", re.IGNORECASE)
NEXT_LABEL_RE = re.compile(r"^(next|next page|next ?[›»>→]|older|older posts|older entries|[›»→]|>>?|load more)$",
                           re.IGNORECASE)
# Menu links that are never what you're looking for.
NAV_LABELS = {"home", "login", "log in", "sign in", "signin", "sign up", "signup", "register", "contact",
              "contact us", "privacy", "privacy policy", "terms", "terms of service", "terms of use", "dmca",
              "faq", "about", "about us", "profile", "account", "my account", "logout", "log out",
              "forgot password", "cart", "donate", "skip to content", "back to top", "rss", "previous",
              "prev", "newer posts", "«", "‹"}
NAV_PATH_RE = re.compile(r"/(login|signin|sign-in|signup|sign-up|register|profile|user|users|account|contact|"
                         r"privacy|terms|dmca|faq|about|logout|wp-login\.php|wp-admin|cart|checkout|feed)"
                         r"(/|$|\.|\?)", re.IGNORECASE)
# Tracking, advert and social-media frames that are never videos.
JUNK_HOSTS = ("googletagmanager.com", "doubleclick.net", "google-analytics.com", "googlesyndication.com",
              "facebook.com", "facebook.net", "twitter.com", "x.com", "disqus.com", "recaptcha.net",
              "addthis.com", "sharethis.com", "hotjar.com", "amazon-adsystem.com", "gstatic.com")

# Episode names: "S02E11", "S2 E11", "2x11", "Season 2 Episode 11", "Episode 11", "Ep 11".
SE_RE = re.compile(r"(?<![a-z0-9])s(?:eason)?[\s._-]*(\d{1,2})[\s._/-]*e(?:p(?:isode)?)?[\s._-]*(\d{1,3})(?!\d)",
                   re.IGNORECASE)
X_RE = re.compile(r"(?<![\d])(\d{1,2})x(\d{2,3})(?![\d])", re.IGNORECASE)
SEASON_RE = re.compile(r"season[\s._-]*(\d{1,2})", re.IGNORECASE)
EPISODE_RE = re.compile(r"(?:episode|ep)[\s._-]*(\d{1,3})(?!\d)", re.IGNORECASE)

get_links_cache = {}

# Filled in while a page is read.
THUMBS = {}                                       # link address -> picture address
PAGE = {"image": "", "description": "", "next": ""}


class LinkParser(HTMLParser):
    """Collects (address, label, kind, picture). kind is 'page', 'embed' or 'media'."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.title = ""
        self.image = ""
        self.description = ""
        self.next_url = ""
        self.search_forms = []   # (action, field_name, hidden_fields)
        self._href = None
        self._href_title = ""
        self._href_next = False
        self._text = []
        self._thumb = ""
        self._in_title = False
        self._form = None

    @staticmethod
    def _picture(a):
        for attr in LAZY_IMG_ATTRS:
            v = a.get(attr, "").strip()
            if v and not v.startswith("data:"):
                return v
        srcset = a.get("data-srcset") or a.get("srcset") or ""
        return srcset.split(",")[0].strip().split(" ")[0] if srcset else ""

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag == "form":
            if a.get("method", "get").lower() == "get":
                self._form = {"action": a.get("action", ""), "field": None, "hidden": []}
        elif tag == "input" and self._form is not None and a.get("name"):
            kind = a.get("type", "text").lower()
            name = a["name"]
            if kind == "hidden":
                self._form["hidden"].append((name, a.get("value", "")))
            elif kind in ("search", "text", "") and self._form["field"] is None:
                if kind == "search" or name.lower() in SEARCH_NAMES or "search" in name.lower():
                    self._form["field"] = name

        if tag == "a" and a.get("href"):
            self._href = a["href"]
            self._href_title = a.get("title", "")
            self._href_next = "next" in a.get("rel", "").lower().split()
            self._text = []
            self._thumb = ""
        elif tag == "link" and "next" in a.get("rel", "").lower().split() and a.get("href"):
            self.next_url = a["href"]
        elif tag in ("video", "audio", "source") and a.get("src"):
            self.links.append((a["src"], a.get("title", ""), "media", a.get("poster", "")))
        elif tag in ("iframe", "embed", "object"):
            src = a.get("src") or a.get("data-src") or a.get("data-lazy-src") or a.get("data")
            if src and not src.startswith("about:"):
                self.links.append((src, a.get("title", ""), "embed", ""))
        elif tag == "meta":
            prop = (a.get("property") or a.get("name") or "").lower()
            content = a.get("content", "")
            if prop.startswith("og:video") and content and prop in ("og:video", "og:video:url", "og:video:secure_url"):
                self.links.append((content, "", "embed", ""))
            elif prop in ("og:image", "twitter:image") and content and not self.image:
                self.image = content
            elif prop in ("og:description", "description") and content and not self.description:
                self.description = content
        elif tag == "img" and self._href is not None:
            if a.get("alt"):
                self._text.append(a["alt"])
            if not self._thumb:
                self._thumb = self._picture(a)
        elif tag == "title":
            self._in_title = True

        if self._href is not None and not self._thumb and "background" in a.get("style", ""):
            m = BACKGROUND_RE.search(a["style"])
            if m:
                self._thumb = m.group(1)
        for attr in DATA_ATTRS:
            if a.get(attr) and tag not in ("iframe", "embed", "img", "source"):
                self.links.append((a[attr], a.get("title", ""), "embed", ""))

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)
        if self._in_title:
            self.title += data

    def handle_endtag(self, tag):
        if tag == "form" and self._form is not None:
            if self._form["field"]:
                self.search_forms.append((self._form["action"], self._form["field"], self._form["hidden"]))
            self._form = None
        if tag == "a" and self._href is not None:
            label = " ".join(" ".join(self._text).split()) or self._href_title
            if self._href_next and not self.next_url:
                self.next_url = self._href
            self.links.append((self._href, label, "page", self._thumb))
            self._href = None
        elif tag == "title":
            self._in_title = False


# ---------- ResolveURL (optional helper that unlocks video-hosting sites) ----------
_resolver = None


def resolver():
    global _resolver
    if _resolver is None:
        try:
            import resolveurl
            _resolver = resolveurl
        except Exception as err:
            xbmc.log("[Link Grabber] ResolveURL not available: %s" % err, xbmc.LOGINFO)
            _resolver = False
    return _resolver


_no_resolver = set()     # websites ResolveURL has nothing for
_has_resolver = set()


def is_hosted_video(url):
    r = resolver()
    if not r:
        return False
    # Asking ResolveURL about one link reads hundreds of its settings, and a page has hundreds of links
    # (mostly to the same website). So first ask once per website whether it can handle that site at all.
    try:
        domain = r.HostedMediaFile._HostedMediaFile__top_domain(None, url)   # exactly as ResolveURL works it out
        if domain in _no_resolver:
            return False
        if domain not in _has_resolver:
            if r.relevant_resolvers(domain, include_external=True):
                _has_resolver.add(domain)
            else:
                _no_resolver.add(domain)
                return False
    except Exception:
        pass                 # another ResolveURL version: just ask about every link, as before
    try:
        return bool(r.HostedMediaFile(url=url).valid_url())
    except Exception:
        return False


# ---------- helpers ----------
def is_junk(url):
    host = urllib.parse.urlparse(url).netloc.lower().split(":")[0]
    return any(host == j or host.endswith("." + j) for j in JUNK_HOSTS) or "/recaptcha/" in url


def setting_on(name, default=True):
    try:
        return ADDON.getSettingBool(name)
    except Exception:
        return default


def build_url(**query):
    return BASE_URL + "?" + urllib.parse.urlencode(query)


def extension_of(url):
    path = urllib.parse.urlparse(url).path.lower()
    if "." in path.rsplit("/", 1)[-1]:
        return path.rsplit(".", 1)[-1]
    return ""


def host_of(url):
    host = urllib.parse.urlparse(url).netloc.lower()
    return host[4:] if host.startswith("www.") else host


def plain(label):
    """Label without colours or the small grey notes (file type, website, ...)."""
    label = re.sub(r"\s*\[COLOR grey\].*?\[/COLOR\]", "", label)
    return re.sub(r"\[/?(COLOR|B|I)[^\]]*\]", "", label).strip()


def grey(text):
    return "[COLOR grey]%s[/COLOR]" % text


def pretty_name(url):
    """'.../his_girl_friday_512kb.mp4' -> 'His Girl Friday 512kb'"""
    name = urllib.parse.unquote(urllib.parse.urlparse(url).path.rstrip("/").rsplit("/", 1)[-1])
    name = re.sub(r"\.[A-Za-z0-9]{2,5}$", "", name)
    name = " ".join(re.sub(r"[_.+]+|(?<=[a-z])-(?=[a-z])", " ", name).split())
    if name and name == name.lower():
        name = name.title()
    return name or host_of(url)


def short_name(title):
    """'His Girl Friday : Free Download, Borrow...' -> 'His Girl Friday'"""
    title = " ".join(title.split())
    for sep in (" | ", " : ", " - ", " – ", " — "):
        first = title.split(sep)[0].strip()
        if len(first) >= 3:
            title = first
    return title[:60]


# ---------- episodes ----------
def season_episode(label, url):
    """Returns (season, episode) if the link looks like a TV episode, else None."""
    path = urllib.parse.unquote(urllib.parse.urlparse(url).path)
    for text in (label, path):
        m = SE_RE.search(text) or X_RE.search(text)
        if m:
            return int(m.group(1)), int(m.group(2))
    for text in (label, path):
        e = EPISODE_RE.search(text)
        if e:
            s = SEASON_RE.search(label) or SEASON_RE.search(path)
            return (int(s.group(1)) if s else 1), int(e.group(1))
    return None


def episodes_in(pages):
    """The links on a page that are episodes: {(season, episode): (url, label)}, first one wins."""
    found = {}
    for url, label in pages:
        se = season_episode(label, url)
        if se and se not in found:
            found[se] = (url, label)
    return found


def episode_name(label, se):
    """'The Walking Dead S02E11 Judge, Jury, Executioner' -> 'Judge, Jury, Executioner' (if there's a name)."""
    rest = SE_RE.sub(" ", label)
    rest = X_RE.sub(" ", rest)
    rest = SEASON_RE.sub(" ", rest)
    rest = EPISODE_RE.sub(" ", rest)
    rest = re.sub(r"^[\s:|·,.\-–—]+|[\s:|·,.\-–—]+$", "", " ".join(rest.split()))
    if rest and " " not in rest:      # 'TheLoneRangerFightsOn' -> 'The Lone Ranger Fights On'
        rest = re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", rest)
    rest = rest.replace("_", " ")
    return rest


# ---------- reading web pages ----------
MAX_PAGE_BYTES = 6 * 1024 * 1024     # far more than any real page; stops a phone running out of memory
MAX_PAGE_SECONDS = 30                # a page that trickles in for longer than this is given up on
NOT_PAGES = ("video/", "audio/", "image/", "font/", "application/octet-stream", "application/zip",
             "application/pdf", "application/x-rar", "application/x-7z", "application/vnd.android",
             "application/x-msdownload", "application/x-bittorrent")
TIMEOUT = 12                 # seconds to wait for a website before saying it isn't answering
_cookies = None
_opener = None
_cookies_written = None      # what cookies.txt last held, so it's only rewritten when a website changes it
_cookie_lock = threading.Lock()
_stop_reading = threading.Event()    # set when a search is cancelled


class SmallRedirects(urllib.request.HTTPRedirectHandler):
    """Python reads all of a redirect's own page before moving on, however big it is. Nobody needs it."""

    def http_error_302(self, req, fp, code, msg, headers):
        fp.read = lambda *a: b""
        return super().http_error_302(req, fp, code, msg, headers)

    http_error_301 = http_error_303 = http_error_307 = http_error_308 = http_error_302


def opener():
    """A web reader that keeps each website's cookies between visits, like a browser does.
    It's made once per click and shared (several pages can be read with it at the same time)."""
    global _cookies, _opener, _cookies_written
    with _cookie_lock:
        if _opener is None:
            _cookies = http.cookiejar.LWPCookieJar(os.path.join(lghistory.FOLDER, "cookies.txt"))
            try:
                _cookies.load(ignore_discard=True)
            except Exception:
                pass
            _cookies_written = cookie_state()
            _opener = urllib.request.build_opener(SmallRedirects, urllib.request.HTTPCookieProcessor(_cookies))
        return _opener


def cookie_state():
    try:
        return sorted((c.domain, c.path, c.name, c.value or "", c.expires or 0) for c in list(_cookies))
    except Exception:        # being changed by another page at this very moment: count it as changed
        return None


def save_cookies():
    """Writes the cookies to disk - only when a website changed them, and never half-written
    (searching a website reads several pages at once)."""
    global _cookies_written
    if _cookies is None:
        return
    with _cookie_lock:
        state = cookie_state()
        if state is not None and state == _cookies_written:
            return
        tmp = "%s.%d.tmp" % (_cookies.filename, threading.get_ident())
        try:
            os.makedirs(lghistory.FOLDER, exist_ok=True)
            _cookies.save(tmp, ignore_discard=True)
            os.replace(tmp, _cookies.filename)
            _cookies_written = state
        except Exception:
            try:
                os.remove(tmp)
            except OSError:
                pass


def dropped(err):
    """True when the website hung up half-way through (worth one more go) - not when it refused,
    the page is missing, or it simply didn't answer in time."""
    if isinstance(err, urllib.error.HTTPError):
        return False
    reason = getattr(err, "reason", err)       # the real problem, inside urllib's wrapper
    return isinstance(reason, (ConnectionResetError, ConnectionAbortedError, http.client.IncompleteRead,
                               ssl.SSLEOFError, EOFError))


def read_page(resp):
    """The page's bytes, unpacked - never more than MAX_PAGE_BYTES. A link in a page can turn out to be a
    whole film or a zip; reading one of those into memory makes a phone close Kodi."""
    kind = (resp.headers.get("Content-Type") or "").strip().lower()
    if kind.startswith(NOT_PAGES):
        raise ValueError("This link is a file (%s), not a web page." % kind.split(";")[0])
    deadline = time.monotonic() + MAX_PAGE_SECONDS
    body, size = bytearray(), 0
    while size < MAX_PAGE_BYTES:
        if _stop_reading.is_set():
            raise InterruptedError("search cancelled")
        chunk = resp.read1(min(65536, MAX_PAGE_BYTES - size))    # whatever has arrived, so the clock is checked
        if not chunk:
            break
        body += chunk
        size += len(chunk)
        if time.monotonic() > deadline:
            raise TimeoutError("timed out")
    body = bytes(body)
    promised = resp.headers.get("Content-Length") or ""
    if promised.isdigit() and size < min(int(promised), MAX_PAGE_BYTES):
        raise http.client.IncompleteRead(body, int(promised) - size)     # cut off: download() tries again
    return unpack(body, (resp.headers.get("Content-Encoding") or "").lower())


def unpack(body, encoding):
    """Undoes gzip/deflate, stopping at MAX_PAGE_BYTES. A packed page that was cut off counts as a dropped
    connection, so download() tries again instead of showing half a page."""
    if encoding not in ("gzip", "deflate") or not body:
        return body
    whole = len(body) < MAX_PAGE_BYTES          # otherwise it's us who cut it short
    wbits = 16 + zlib.MAX_WBITS if encoding == "gzip" else zlib.MAX_WBITS
    out, size = [], 0
    while body and size < MAX_PAGE_BYTES:       # gzip may come as several packed pieces, one after the other
        unpacker = zlib.decompressobj(wbits)
        try:
            piece = unpacker.decompress(body, MAX_PAGE_BYTES - size)
        except zlib.error:
            if out and not body.startswith(b"\x1f\x8b"):
                break                           # stray bytes after the last piece
            if encoding == "gzip" or wbits < 0:
                raise
            wbits = -zlib.MAX_WBITS             # some websites send deflate without its header
            continue
        out.append(piece)
        size += len(piece)
        if not unpacker.eof:
            if whole and size < MAX_PAGE_BYTES:
                raise http.client.IncompleteRead(b"")
            break
        body = unpacker.unused_data.lstrip(b"\0") if encoding == "gzip" else b""     # (zeros are padding)
    return b"".join(out)


def download(url, referer=""):
    """Reads a page from the internet. Returns (text, final address after any redirects)."""
    xbmc.log("[Link Grabber] opening %s" % url, xbmc.LOGINFO)
    parts = urllib.parse.urlparse(url)
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "en-GB,en;q=0.9",
        "Accept-Encoding": "gzip, deflate",
        "Referer": referer or "%s://%s/" % (parts.scheme, parts.netloc),
        "Upgrade-Insecure-Requests": "1",
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
    }
    for attempt in (1, 2):
        if _stop_reading.is_set():
            raise InterruptedError("search cancelled")
        try:
            with opener().open(urllib.request.Request(url, headers=headers), timeout=TIMEOUT) as resp:
                body = read_page(resp)
                charset = resp.headers.get_content_charset()
                if not charset:
                    m = re.search(rb"""<meta[^>]+charset=["']?([\w-]+)""", body[:3000], re.IGNORECASE)
                    charset = m.group(1).decode() if m else "utf-8"
                final = resp.geturl()
            break
        except Exception as err:
            if attempt == 2 or not dropped(err):
                raise
            xbmc.log("[Link Grabber] connection dropped (%s), trying again" % type(err).__name__, xbmc.LOGINFO)
    save_cookies()
    try:
        return body.decode(charset, errors="replace"), final
    except LookupError:
        return body.decode("utf-8", errors="replace"), final


def fetch(url, referer="", max_age=None):
    """Reads a web page. Returns (text, final address).
    A page read in the last few minutes is taken from the cache instead, so going Back, or opening
    the same page again, is instant. max_age: how old (in seconds) that copy may be; 0 = always fresh."""
    if max_age is None:
        max_age = lgcache.PAGE_SECONDS
    if max_age > 0 and lgcache.cacheable(url):
        saved = lgcache.page(url, max_age)
        if saved:
            xbmc.log("[Link Grabber] opening %s (saved copy)" % url, xbmc.LOGINFO)
            return saved
    text, final = download(url, referer)
    lgcache.save_page(url, text, final)
    return text, final


LINKS_FORMAT = 4           # keep distinct HiMovies streams, full catalogue labels and the catalogue's order


def script_text(html_text):
    """The page's text made ready for finding video addresses inside its scripts."""
    clean = html_text.replace("\\/", "/").replace("\\u002F", "/").replace("&amp;", "&")
    return INLINE_DATA_RE.sub("", clean)


def links_key(page_url):
    return "links:%d:%d:%s" % (LINKS_FORMAT, setting_on("same_site"), page_url)


def get_links(page_url, referer="", player_page=None, max_age=None):
    """Reads a page. Returns (title, media, hosted, embeds, pages, final_url, search_template).
    Each list holds (address, label). Pictures go in THUMBS, page details in PAGE.
    max_age works as in fetch(). A page sorted out in the last few minutes isn't read again:
    what was found on it is saved too, which also skips loading ResolveURL."""
    if max_age is None:
        max_age = lgcache.PAGE_SECONDS
    if player_page is None and max_age > 0 and lgcache.cacheable(page_url):
        saved = lgcache.get(links_key(page_url), max_age)
        try:
            result = (saved["title"], [tuple(x) for x in saved["media"]], [tuple(x) for x in saved["hosted"]],
                      [tuple(x) for x in saved["embeds"]], [tuple(x) for x in saved["pages"]],
                      saved["final"], saved["search"])
            if not _stop_reading.is_set():
                THUMBS.update(saved["thumbs"])
                PAGE.update(saved["page"])
            xbmc.log("[Link Grabber] reading %s (saved copy)" % page_url, xbmc.LOGINFO)
            return result
        except Exception:    # nothing saved (or something unreadable): read the page itself
            pass
    html_text, final_url = fetch(page_url, referer, max_age)
    if player_page is not None:
        player_page.update(markup=html_text, origin=final_url)
    parser = LinkParser()
    try:
        parser.feed(html_text)
    except Exception as err:
        xbmc.log("[Link Grabber] page partly unreadable: %s" % err, xbmc.LOGINFO)

    found = list(parser.links)
    page = {}     # this page's details; shared in PAGE at the end (pages read side by side don't mix)
    clean = script_text(html_text)
    found += [(m, "", "media", "") for m in RAW_MEDIA_RE.findall(clean)]
    found += [(m, "", "media", "") for m in PLAYER_FIELD_RE.findall(clean)]
    found += [(m, "", "embed", "") for m in EMBED_FIELD_RE.findall(clean)]

    page["image"] = urllib.parse.urljoin(final_url, parser.image) if parser.image else ""
    page["description"] = " ".join(parser.description.split())
    page["next"] = urllib.parse.urljoin(final_url, parser.next_url) if parser.next_url else ""

    # Merge repeats of the same address (a poster link and a text link to the same film, say).
    merged = {}
    order = []
    for raw, label, kind, thumb in found:
        raw = raw.strip()
        if not raw or raw.startswith(("#", "javascript:", "mailto:", "tel:", "data:", "about:", "blob:")):
            continue
        full = urllib.parse.urljoin(final_url, raw).split("#")[0]
        if not full.startswith(("http://", "https://")) or full == final_url.split("#")[0]:
            continue
        label = " ".join(label.split())
        if GENERIC_LABEL_RE.match(label):
            label = ""
        thumb = urllib.parse.urljoin(final_url, thumb) if thumb else ""
        if full not in merged:
            merged[full] = {"label": label, "kind": kind, "thumb": thumb}
            order.append(full)
        else:
            entry = merged[full]
            if label and (not entry["label"] or len(label) > len(entry["label"]) and len(label) < 120):
                entry["label"] = label
            entry["thumb"] = entry["thumb"] or thumb
            if kind != "page":
                entry["kind"] = kind

    home = host_of(final_url)
    hi_catalogue = himovies.is_site(final_url)
    same_site = setting_on("same_site")
    media, hosted, embeds, pages = [], [], [], []
    media_names = set()
    thumbs = {}

    for full in order:
        entry = merged[full]
        label, kind, thumb = entry["label"], entry["kind"], entry["thumb"]
        ext = extension_of(full)
        if ext in SKIP_EXT or is_junk(full):
            continue
        if not label or (ext in MEDIA_EXT and re.search(r"\bdownload\b", label, re.IGNORECASE)):
            label = pretty_name(full)
        if hi_catalogue and himovies.is_site(full) and himovies.TITLE.fullmatch(urllib.parse.urlsplit(full).path):
            # (the label as the page has it: a made-up one would repeat the year and "Watch Online")
            label = himovies.catalogue_title(urllib.parse.urlsplit(full).path.strip("/").split("/")[-1],
                                             entry["label"])
        elif len(label) > 90:
            label = label[:87].rstrip() + "..."
        if thumb:
            thumbs[full] = thumb

        if ext in MEDIA_EXT:
            if player_page is None and label in media_names:
                continue          # same file offered twice
            media_names.add(label)
            media.append((full, label))
        elif hi_catalogue and himovies.is_card(full):
            pages.append((full, label))      # never a player, even if its card has a data-url
        elif is_hosted_video(full):
            hosted.append((full, label))
        elif kind == "embed":
            embeds.append((full, label))
        elif not same_site or host_of(full) == home:
            path = urllib.parse.urlparse(full).path
            if NEXT_LABEL_RE.match(label) or full == page["next"]:
                page["next"] = page["next"] or full
                continue
            if label.lower() in NAV_LABELS or NAV_PATH_RE.search(path) or path in ("", "/"):
                continue
            pages.append((full, label))

    if not _stop_reading.is_set():            # (a page that comes in after Cancel mustn't change the list shown)
        THUMBS.update(thumbs)
        PAGE.update(page)
    result = (parser.title.strip(), media, hosted, embeds, pages, final_url, search_template(parser, final_url))
    if lgcache.worth_keeping(html_text):
        record = {"title": result[0], "media": list(media), "hosted": list(hosted), "embeds": list(embeds),
                  "pages": list(pages), "final": final_url, "search": result[6], "thumbs": thumbs, "page": dict(page)}
        for address in {page_url, final_url}:
            if lgcache.cacheable(address):
                lgcache.put(links_key(address), record)
    return result


def search_template(parser, page_url):
    """Works out the address of the website's search results, with Q_MARK where the words go."""
    for action, field, hidden in parser.search_forms:
        target = urllib.parse.urljoin(page_url, action or page_url).split("#")[0].split("?")[0]
        if not target.startswith(("http://", "https://")):
            continue
        query = urllib.parse.urlencode(hidden + [(field, Q_MARK)])
        return target + "?" + query
    return "scan:"      # no search box: Link Grabber scans the site's pages itself


def saved_sites():
    sites = []
    for i in range(1, 6):
        url = ADDON.getSetting("site%d_url" % i).strip()
        if url:
            if not url.startswith(("http://", "https://")):
                url = "https://" + url
            name = ADDON.getSetting("site%d_name" % i).strip() or url
            sites.append((name, url))
    return sites


# ---------- building the lists you see ----------
def progress_note(entry):
    if not entry:
        return ""
    if lghistory.is_finished(entry):
        return "  " + grey("watched")
    if entry.get("pos", 0) > 30:
        return "  [COLOR orange]► %s[/COLOR]" % lghistory.clock(entry["pos"])
    return ""


_history = None


def history():
    global _history
    if _history is None:
        _history = lghistory.load()
    return _history


def make_item(label, icon, thumb="", plot="", fanart=""):
    item = xbmcgui.ListItem(label)
    art = {"icon": icon, "thumb": thumb or icon, "fanart": fanart or PAGE["image"] or FANART}
    if thumb:
        art["poster"] = thumb
    item.setArt(art)
    info = {"title": plain(label)}
    if plot:
        info["plot"] = plot
    item.setInfo("video", info)
    return item


def add_folder(label, url, icon="DefaultFolder.png", thumb="", plot="", menu=None):
    item = make_item(label, icon, thumb, plot)
    if menu:
        item.addContextMenuItems(menu)
    xbmcplugin.addDirectoryItem(HANDLE, url, item, isFolder=True)


def add_action(label, url, icon, plot=""):
    """A button that does something (asks a question, opens settings) rather than opening a list."""
    xbmcplugin.addDirectoryItem(HANDLE, url, make_item(label, icon, plot=plot), isFolder=False)


def add_playable(label, url, icon, menu=None, thumb="", plot=""):
    key = key_of(url)
    entry = history().get(key)
    label += progress_note(entry)
    if himovies.is_site(key) and entry and entry.get("pos", 0) >= 30 and not lghistory.is_finished(entry):
        menu = list(menu or []) + [("Play from beginning", "PlayMedia(%s&restart=1)" % url)]
    item = make_item(label, icon, thumb, plot)
    item.setProperty("IsPlayable", "true")
    if menu:
        item.addContextMenuItems(menu)
    xbmcplugin.addDirectoryItem(HANDLE, url, item, isFolder=False)


def add_page(label, url, referer, icon="DefaultFolder.png", thumb="", plot=""):
    """A link to another page. With auto-play on, clicking it finds the video there and plays it;
    if the page has no video (or lots of them), its links are shown instead."""
    thumb = thumb or THUMBS.get(url, "")
    list_url = build_url(mode="browse", url=url, ref=referer)
    if himovies.is_site(url):
        # A catalogue can list dozens of episodes from different shows. It is never a player.
        path = urllib.parse.urlsplit(url).path
        title = himovies.TITLE.fullmatch(path)
        episode = himovies.EP.fullmatch(path)
        if title and title[1] == "series":
            add_folder(label, build_url(mode="episodes", url=url, ref=referer, show=label),
                       "DefaultTVShows.png", thumb=thumb)
        elif title or episode:
            if episode:
                label = himovies.episode_title(url, label)
            icon = "DefaultTVShows.png" if episode else "DefaultMovies.png"
            if setting_on("autoplay"):
                add_playable(label, build_url(mode="auto", url=url, ref=referer, here="1", title=label, poster=thumb),
                             icon, thumb=thumb)
            else:                # its own list has the Play item: it needs the name and picture too
                add_folder(label, build_url(mode="browse", url=url, ref=referer, title=label, poster=thumb),
                           icon, thumb=thumb)
        else:
            add_folder(label, list_url, icon, thumb=thumb, plot=plot)
        return
    if setting_on("autoplay"):
        add_playable(label, build_url(mode="auto", url=url, ref=referer, title=plain(label)), icon,
                     menu=[("Show links on this page", "Container.Update(%s)" % list_url)], thumb=thumb, plot=plot)
    else:
        add_folder(label, list_url, icon, thumb, plot)


def add_back():
    """Visible Back and Home buttons at the top of every list (for touch screens, mice and touchpads,
    where there's no Back key). Home jumps straight to the home screen from however deep you are."""
    item = make_item("[B]‹  Back[/B]", "DefaultFolderBack.png")
    xbmcplugin.addDirectoryItem(HANDLE, build_url(mode="back"), item, isFolder=False)
    if setting_on("netflix_home"):
        add_action("[B]Home screen[/B]", build_url(mode="home"), ICON,
                   plot="Back to Link Grabber's home screen with the rows of posters.")


def finish_list(content="videos"):
    xbmcplugin.setContent(HANDLE, content)
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)


def show_as_grid(links):
    """Lists with pictures look like a streaming app's wall of posters instead of rows of text.
    (500 is the wall in Kodi's own skin, Estuary; other skins keep whatever they normally use.)"""
    pictures = sum(1 for url, _ in links if THUMBS.get(url))
    if pictures < 3 or pictures * 2 < len(links) or not setting_on("picture_grid") or xbmc.getSkinDir() != "skin.estuary":
        return
    for _ in range(20):                       # Kodi needs a moment to put the new list on screen
        if xbmc.getInfoLabel("Container.FolderPath") == CLICKED:
            break
        xbmc.sleep(50)
    else:
        return                                # it's gone somewhere else meanwhile
    if xbmc.getInfoLabel("Container.Viewmode") != "Wall":
        xbmc.executebuiltin("Container.SetViewMode(500)")


def go_to(plugin_url):
    xbmc.executebuiltin("Container.Update(%s)" % plugin_url)


# ---------- screens ----------
def main_menu():
    xbmcplugin.setPluginCategory(HANDLE, "Link Grabber")
    add_back()
    add_action("[B]Search HiMovies[/B]", build_url(mode="hi_search"), "DefaultAddonsSearch.png")
    unfinished = [e for e in lghistory.load().values() if not lghistory.is_finished(e) and e.get("pos", 0) > 30]
    if unfinished:
        add_folder("[COLOR orange][B]Continue watching[/B][/COLOR]  " + grey("%d" % len(unfinished)),
                   build_url(mode="continue"), "DefaultInProgressShows.png",
                   plot="Pick up where you left off.")

    add_action("[B]Open a website…[/B]", build_url(mode="type"), "DefaultAddSource.png",
               plot="Type in any web address. Link Grabber finds the videos on it, and saves the address here.")

    settings_urls = set()
    for name, url in saved_sites():
        settings_urls.add(url)
        add_folder(name, build_url(mode="browse", url=url), "DefaultNetwork.png", plot=url)
    for site in lghistory.load_sites():
        if site["url"] in settings_urls:
            continue
        add_folder(site.get("name") or host_of(site["url"]), build_url(mode="browse", url=site["url"], mine="1"),
                   "DefaultNetwork.png", thumb=site.get("image", ""), plot=site["url"],
                   menu=[("Remove this website", "RunPlugin(%s)" % build_url(mode="forget_site", url=site["url"]))])

    add_action(grey("Settings"), build_url(mode="settings"), "DefaultAddonProgram.png",
               plot="Save up to 5 websites, and switch auto-play on or off.")
    finish_list("files")


def continue_watching():
    xbmcplugin.setPluginCategory(HANDLE, "Continue watching")
    add_back()
    entries = sorted(lghistory.load().items(), key=lambda kv: kv[1].get("updated", 0), reverse=True)
    for key, e in entries:
        if lghistory.is_finished(e) or e.get("pos", 0) <= 30:
            continue
        title = e.get("title") or "Video"
        label = "%s  [COLOR orange]%s / %s[/COLOR]" % (title, lghistory.clock(e["pos"]), lghistory.clock(e.get("total")))
        item = make_item(label, "DefaultVideo.png", e.get("image", ""),
                         plot="Stopped at %s of %s.\n%s" % (lghistory.clock(e["pos"]), lghistory.clock(e.get("total")),
                                                            e.get("page", "")))
        item.setProperty("IsPlayable", "true")
        item.addContextMenuItems([("Remove from Continue watching",
                                   "RunPlugin(%s)" % build_url(mode="forget", key=key))])
        xbmcplugin.addDirectoryItem(HANDLE, e.get("replay") or key, item, isFolder=False)
    finish_list()


def matches(words, label, url):
    text = (label + " " + urllib.parse.unquote(url)).lower()
    return all(w in text for w in words.lower().split())


def hi_prompt():
    """Keep the query in the directory URL so Back and refresh don't reopen the keyboard."""
    words = xbmcgui.Dialog().input("Search HiMovies · Movie or series").strip()
    if words:
        go_to(build_url(mode="hi_search", q=words))


def hi_search(words):
    match = SE_RE.search(words) or X_RE.search(words)
    requested = (int(match[1]), int(match[2])) if match else None
    title = words[:match.start()].strip() if match and match.start() else words
    term, year = himovies.query_parts(title)
    root = himovies.ROOT
    # A bare number can be part of the title (Blade Runner 2049) or a release year.
    terms = [title, term] if year and not title.endswith(")") else [term]
    rows, final = [], root
    for search in terms:
        try:
            source, final = fetch(root + "livesearch?q=" + urllib.parse.quote(search), root)
        except Exception as err:
            if rows:
                break                         # the first search did find something: show that
            xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
            show_error(root, err)
            return
        known = {row[3] for row in rows}
        rows = himovies.rank(rows + [row for row in himovies.ranked(source, final, title) if row[3] not in known], title)
        if rows and himovies.normalize(rows[0][0]) == himovies.normalize(title):
            break
    xbmcplugin.setPluginCategory(HANDLE, "HiMovies · " + words)
    add_back()
    count = 0
    for name, release, kind, url, poster in rows:
        series = kind == "series"
        if requested and not series:
            continue
        full = name + (" (%s)" % release if release and not name.endswith("(%s)" % release) else "")
        label = full + "  " + grey("Series" if series else "Movie")
        if series:
            extra = dict(season=requested[0], number=requested[1]) if requested else {}
            add_folder(label, build_url(mode="episodes", url=url, ref=final, show=full, **extra),
                       "DefaultTVShows.png", thumb=poster)
        else:
            add_playable(label, build_url(mode="auto", url=url, ref=final, here="1", title=full, poster=poster),
                         "DefaultMovies.png", thumb=poster)
        count += 1
    if not count:
        xbmcgui.Dialog().notification("HiMovies", "No matching titles found", ICON)
    xbmc.log("[Link Grabber] HiMovies directory: %d titles, handle %d" % (count, HANDLE), xbmc.LOGINFO)
    finish_list()


def browse(page_url, referer="", highlight="", mine=False, name="", poster=""):
    if himovies.is_site(page_url):
        path = urllib.parse.urlsplit(page_url).path
        if mine:
            lghistory.remember_site(page_url, "HiMovies" if path == "/" else pretty_name(page_url))
        if highlight:
            hi_search(highlight)
            return
        movie = himovies.TITLE.fullmatch(path)
        episode = himovies.EP.fullmatch(path)
        if movie and movie[1] == "series":
            show_episodes(page_url, referer, name)
            return
        if movie or episode:
            label = name or (himovies.catalogue_title(movie[2]) if movie else himovies.episode_title(page_url, ""))
            xbmcplugin.setPluginCategory(HANDLE, label)
            add_back()
            add_playable(label, build_url(mode="auto", url=page_url, ref=referer, here="1", title=label, poster=poster),
                         "DefaultTVShows.png" if episode else "DefaultMovies.png", thumb=poster)
            finish_list()
            return
    try:
        title, media, hosted, embeds, pages, final_url, search_tmpl = get_links(page_url, referer)
    except Exception as err:
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)   # first, so Kodi isn't left waiting
        show_error(page_url, err)
        return
    if mine:
        lghistory.remember_site(page_url, short_name(title) if title else host_of(final_url), PAGE["image"])

    xbmcplugin.setPluginCategory(HANDLE, ("Search: " + highlight) if highlight else
                                 (short_name(title) if title else host_of(final_url)))
    add_back()

    if himovies.is_site(final_url):
        # Only movie and episode pages have a player. Whatever looks like one here is a card or an advert.
        pages = pages + [(u, l) for u, l in hosted + embeds if himovies.is_site(u)]
        media, hosted, embeds = [], [], []
        add_action("[B]Search HiMovies[/B]", build_url(mode="hi_search"), "DefaultAddonsSearch.png",
                   plot="Search for a movie or series by title.")
    else:
        add_action("[B]Search this website[/B]", build_url(mode="search", tmpl=search_tmpl, ref=final_url),
                   "DefaultAddonsSearch.png", plot="Search %s for a film, show or episode." % host_of(final_url))

    # On a search results page, show only the results; everything else goes in one folder.
    hidden = 0
    if highlight:
        keep = lambda items: [(u, l) for u, l in items if matches(highlight, l, u)]
        found = keep(media) + keep(hosted) + keep(embeds) + keep(pages)
        if found:
            hidden = len(media) + len(hosted) + len(embeds) + len(pages) - len(found)
            media, hosted, embeds, pages = keep(media), keep(hosted), keep(embeds), keep(pages)

    if (media or hosted or embeds) and not highlight:
        add_playable("[COLOR lime][B]►  Play video on this page[/B][/COLOR]",
                     build_url(mode="auto", url=final_url, ref=referer, here="1", title=short_name(title or "")),
                     "DefaultVideo.png", thumb=PAGE["image"], plot=PAGE["description"])

    for url, label in media:
        is_audio = extension_of(url) in AUDIO_EXT
        add_playable("%s  %s" % (label, grey(extension_of(url).upper())),
                     build_url(mode="play", url=url, ref=final_url, title=label),
                     "DefaultAudio.png" if is_audio else "DefaultVideo.png", thumb=THUMBS.get(url, PAGE["image"]))

    for url, label in hosted:
        add_playable("%s  %s" % (label, grey(host_of(url))),
                     build_url(mode="resolve", url=url, ref=final_url, title=label), "DefaultVideo.png",
                     thumb=THUMBS.get(url, PAGE["image"]))

    for url, label in embeds:
        add_page("%s  %s" % (label, grey("player · " + host_of(url))), url, final_url,
                 "DefaultVideoPlaylists.png", thumb=THUMBS.get(url, PAGE["image"]))

    shown = pages
    if not setting_on("show_pages"):         # (a HiMovies list's titles are its videos, not just links)
        shown = [(u, l) for u, l in pages if himovies.is_site(final_url) and himovies.is_card(u)]
    for url, label in shown:
        add_page(label, url, final_url)

    if hidden:
        add_folder(grey("More links on this page (%d)" % hidden), build_url(mode="browse", url=final_url, ref=referer))
    if PAGE["next"] and not highlight:
        add_folder("[B]Next page  »[/B]", build_url(mode="browse", url=PAGE["next"], ref=final_url),
                   "DefaultFolder.png", plot=PAGE["next"])

    if not (media or hosted or embeds or pages):
        xbmcgui.Dialog().notification("Link Grabber", "No links found on this page", ICON)

    finish_list()
    show_as_grid(media + hosted + embeds + shown)


def show_episodes(page_url, referer, show, season=None, number=None):
    """A show's page: seasons first (if there are several), then its episodes in order."""
    if himovies.is_site(page_url):
        series = himovies.TITLE.fullmatch(urllib.parse.urlsplit(page_url).path)
        if not series or series[1] != "series":
            browse(page_url, referer)         # an old link that took a catalogue page for a show
            return
    try:
        title, media, _, _, pages, final_url, search_tmpl = get_links(page_url, referer)
        get_links_cache["media"] = media
    except Exception as err:
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)   # first, so Kodi isn't left waiting
        show_error(page_url, err)
        return
    is_hi = himovies.is_site(final_url)
    show = (himovies.clean(title) if is_hi else show or short_name(title or "")) or show or host_of(final_url)
    _, media = None, get_links_cache.get("media", [])
    eps = himovies.episodes(final_url, pages) if is_hi else episodes_in(pages + media)
    if is_hi and not eps:
        xbmcgui.Dialog().notification("HiMovies", "No episodes available for this series", ICON)
    seasons = sorted({s for s, _ in eps})
    art = PAGE["image"]
    about = PAGE["description"]

    in_order = sorted(eps.items())
    keys = [k for k, _ in in_order]
    position = {k: i for i, k in enumerate(keys)}
    plugin_urls = {}
    for (s, e), (url, label) in in_order:
        name = label if is_hi else episode_name(label, (s, e))
        if not name or name.lower() == show.lower():
            name = ""
        plugin_urls[(s, e)] = (url, name, "%s S%02dE%02d%s" % (show, s, e, (" · " + name) if name else ""))

    def episode_link(se, nxt=None):
        url, _, full_title = plugin_urls[se]
        query = {"mode": "auto", "url": url, "ref": final_url, "title": full_title, "ep": "1",
                 "showpage": page_url, "show": show, "se": "%d,%d" % se}
        if is_hi and art:
            query["poster"] = art
        if nxt:
            query["next_title"] = plugin_urls[nxt][2]
        return build_url(**query)

    def after(se):
        """The episode after this one (None after the last one)."""
        i = position[se] + 1
        return keys[i] if i < len(keys) else None

    if season is None and len(seasons) > 1:
        xbmcplugin.setPluginCategory(HANDLE, show)
        add_back()
        add_up_next(keys, plugin_urls, episode_link, after, art, about)
        for s in seasons:
            count = sum(1 for k in eps if k[0] == s)
            add_folder("[B]Season %d[/B]  %s" % (s, grey("%d episodes" % count)),
                       build_url(mode="episodes", url=page_url, ref=referer, show=show, season=s),
                       "DefaultTVShows.png", thumb=art, plot=about)
        if not is_hi:
            add_folder(grey("All links on this page"), build_url(mode="browse", url=final_url, ref=referer))
        finish_list("tvshows")
        return

    wanted = int(season) if season is not None else (seasons[0] if seasons else 1)
    xbmcplugin.setPluginCategory(HANDLE, "%s · Season %d" % (show, wanted) if len(seasons) > 1 else show)
    add_back()
    if number is None:
        add_up_next(keys, plugin_urls, episode_link, after, art, about)
    for i, ((s, e), (url, label)) in enumerate(in_order):
        if s != wanted or (number is not None and e != int(number)):
            continue
        name = plugin_urls[(s, e)][1]
        shown = "[B]%dx%02d[/B]  %s" % (s, e, name or "Episode %d" % e)
        if is_hi:
            shown = "Episode %d" % e + (" · " + name if name else "")
        nxt = keys[i + 1] if i + 1 < len(keys) else None
        prev = keys[i - 1] if i > 0 else None
        menu = episode_menu((s, e), prev, nxt, plugin_urls, episode_link, after)
        if not is_hi:
            menu.append(("Show links on this page", "Container.Update(%s)" % build_url(mode="browse", url=url,
                                                                                    ref=final_url)))
        add_playable(shown, episode_link((s, e), nxt),
                     "DefaultTVShows.png", thumb=THUMBS.get(url, art), plot=about, menu=menu)
    if number is not None and (wanted, int(number)) not in eps:
        xbmcgui.Dialog().notification("HiMovies", "Episode not found in this series", ICON)
    if season is None and not is_hi:
        add_folder(grey("All links on this page"), build_url(mode="browse", url=final_url, ref=referer))
    finish_list("episodes")


def up_next_choice(keys, plugin_urls):
    """What to watch next in this show, going by the last episode you watched:
    (episode, its history entry, carry on where you stopped?) - or None."""
    hist = history()
    seen = [(hist[plugin_urls[se][0]].get("updated", 0), i, se)
            for i, se in enumerate(keys) if plugin_urls[se][0] in hist]
    if not seen:
        return None
    _, i, se = max(seen)
    entry = hist[plugin_urls[se][0]]
    if lghistory.is_finished(entry):
        if i + 1 >= len(keys):
            return None                       # that was the last episode
        se = keys[i + 1]
        entry = hist.get(plugin_urls[se][0])
    if entry and not lghistory.is_finished(entry) and entry.get("pos", 0) > 30:
        return se, entry, True
    return se, entry, False


def add_up_next(keys, plugin_urls, episode_link, after, art, plot):
    """At the top of a show's list: '► Continue: S01E04 · name' or '► Play next: S01E05 · name'."""
    choice = up_next_choice(keys, plugin_urls)
    if not choice:
        return
    se, entry, resume = choice
    url, name, _ = plugin_urls[se]
    what = "S%02dE%02d%s" % (se[0], se[1], (" · " + name) if name else "")
    link = episode_link(se, after(se))
    if resume:
        label = "[COLOR orange][B]►  Continue: %s[/B][/COLOR]  %s" % (what, grey("from " + lghistory.clock(entry["pos"])))
        target = link + "&resume=1"
        menu = [("Play from beginning", "PlayMedia(%s&restart=1)" % link)]
    else:
        label = "[COLOR lime][B]►  Play next: %s[/B][/COLOR]" % what
        target = link
        menu = []
    item = make_item(label, "DefaultTVShows.png", THUMBS.get(url, art), plot)
    item.setProperty("IsPlayable", "true")
    if menu:
        item.addContextMenuItems(menu)
    xbmcplugin.addDirectoryItem(HANDLE, target, item, isFolder=False)


def episode_menu(se, prev, nxt, plugin_urls, episode_link, after):
    """The long-press / right-click options on an episode."""
    menu = []
    if nxt:
        menu.append(("Play next episode", "PlayMedia(%s)" % episode_link(nxt, after(nxt))))
    if prev:
        menu.append(("Play previous episode", "PlayMedia(%s)" % episode_link(prev, se)))
    # Kodi adds its own "Mark as watched" (its tick) to this menu, so these say whose they are:
    # they're the ones that move "Play next" on.
    url, _, full_title = plugin_urls[se]
    entry = history().get(url)
    if not entry or not lghistory.is_finished(entry):
        menu.append(("Mark as watched (Link Grabber)", "RunPlugin(%s)" % build_url(
            mode="mark", key=url, watched="1", title=full_title, replay=episode_link(se, nxt))))
    if entry:
        menu.append(("Mark as unwatched (Link Grabber)", "RunPlugin(%s)" % build_url(mode="mark", key=url, watched="0")))
    return menu


def mark_watched(key, watched, title="", replay=""):
    """'Mark as watched' (shows a tick, and Play next moves on) or 'Mark as unwatched' (forgets it)."""
    if watched:
        entry = lghistory.load().get(key, {})
        lghistory.update(key, title=entry.get("title") or title, page=entry.get("page", ""),
                         replay=entry.get("replay") or replay, image=entry.get("image", ""),
                         pos=0, total=entry.get("total", 0), done=True)
    else:
        lghistory.forget(key)
    xbmc.executebuiltin("Container.Refresh")


def show_error(page_url, err):
    xbmc.log("[Link Grabber] failed %s: %s" % (page_url, err), xbmc.LOGWARNING)
    code = getattr(err, "code", None)
    headers = getattr(err, "headers", None) or {}
    server = (headers.get("Server") or "").lower() if hasattr(headers, "get") else ""
    if code in (403, 503) and ("cloudflare" in server or headers.get("cf-mitigated")):
        msg = ("This website is protected by Cloudflare, which only lets real web browsers in.\n"
               "Link Grabber can't read it.")
    elif code == 403:
        msg = "The website refused to let Link Grabber in (error 403)."
    elif code == 404:
        msg = "That page doesn't exist (error 404). Check the address."
    elif code:
        msg = "The website gave an error (%s)." % code
    elif isinstance(err, urllib.error.URLError) and "getaddrinfo" in str(err.reason):
        msg = "Couldn't find that website. Check the address is typed correctly."
    elif "timed out" in str(err).lower():
        msg = "The website took too long to answer. Try again in a moment."
    else:
        msg = str(err)
    xbmcgui.Dialog().ok("Link Grabber", "[B]%s[/B]\n\n%s" % (host_of(page_url) or page_url, msg))


# ---------- auto-play: find the best video on a page ----------
def media_rank(url):
    ext = extension_of(url)
    order = {"m3u8": 0, "mpd": 1, "mp4": 2, "mkv": 3, "webm": 4, "m4v": 5}
    rank = order.get(ext, 8 if ext in AUDIO_EXT else 6)
    if "512kb" in url or "preview" in url.lower() or "trailer" in url.lower():
        rank += 0.5
    return rank


def distinct_videos(media):
    """Counts different videos, treating the same video in several formats as one."""
    names = set()
    for url, _ in media:
        name = urllib.parse.unquote(urllib.parse.urlparse(url).path.rsplit("/", 1)[-1]).lower()
        name = re.sub(r"\.[a-z0-9]+$", "", name)
        name = re.sub(r"[._-]?(512kb|720p|1080p|480p|360p|hd|sd|ia|h264|x264|mpeg4)$", "", name)
        names.add(name)
    return len(names)


def pick_stream(links, progress, depth=0):
    """Returns (stream address, page it came from) or None."""
    _, media, hosted, embeds, _, final_url, _ = links
    not_trailer = lambda items: [(u, l) for u, l in items if "trailer" not in (u + " " + l).lower()]
    media, hosted, embeds = not_trailer(media) or media, not_trailer(hosted), not_trailer(embeds)
    if media:
        return sorted(media, key=lambda m: media_rank(m[0]))[0][0], final_url
    r = resolver()
    if r:
        for url, _ in hosted[:5]:
            if progress.iscanceled():
                return None
            progress.update(50, "Getting the video from %s…" % host_of(url))
            try:
                stream = r.resolve(url)
            except Exception as err:
                xbmc.log("[Link Grabber] ResolveURL failed on %s: %s" % (url, err), xbmc.LOGINFO)
                stream = None
            if stream:
                return stream, final_url
    if depth < 1:
        for url, _ in embeds[:4]:
            if progress.iscanceled():
                return None
            progress.update(70, "Looking inside the player from %s…" % host_of(url))
            try:
                found = pick_stream(get_links(url, final_url, max_age=lgcache.PLAY_SECONDS), progress, depth + 1)
            except Exception:
                found = None
            if found:
                return found
    return None


def subtitle_for(markup, origin):
    try:
        language = ADDON.getSetting("caption_language").strip().title() or "English"
        return lgsubtitles.prepare(markup, origin, language,
                                   os.path.join(lghistory.FOLDER, "subtitles"), opener(), USER_AGENT)
    except Exception as err:
        xbmc.log("[Link Grabber] Subtitle unavailable: %s" % type(err).__name__, xbmc.LOGINFO)
        return ""


HI_SECONDS = 60              # no new player or stream is tried after this long
HI_STREAMS = 6               # how many streams of one player are tried


def stream_works(stream, origin):
    """Reads the first few bytes, with the headers Kodi will send, to see whether this is really a video."""
    address, _, options = with_headers(stream, origin).partition("|")
    if not address.startswith(("http://", "https://")) or "verifypeer" in options.lower():
        return True              # something only Kodi itself can open
    headers = dict(urllib.parse.parse_qsl(options))
    ext = extension_of(address)
    if ext not in ("m3u8", "mpd"):
        headers["Range"] = "bytes=0-1023"
    try:
        with opener().open(urllib.request.Request(address, headers=headers), timeout=6) as result:
            start = result.read(1024).lstrip(b"\xef\xbb\xbf \t\r\n")
    except Exception as err:
        xbmc.log("[Link Grabber] Stream on %s unavailable (%s)" % (host_of(address), type(err).__name__), xbmc.LOGINFO)
        return False
    if ext == "m3u8":
        return start.startswith(b"#EXTM3U")
    if ext == "mpd":
        return b"<?xml" in start or b"<MPD" in start
    return bool(start) and start[:1] not in (b"<", b"{")      # (a web page or an error message)


def hi_details(source, final):
    """Fills in what the link that was clicked didn't say: picture, series and next episode."""
    try:
        parser = LinkParser()
        parser.feed(source)
        found = himovies.details(final, parser.title, parser.image, [link[0] for link in parser.links])
    except Exception as err:
        xbmc.log("[Link Grabber] No details on this page (%s)" % type(err).__name__, xbmc.LOGINFO)
        return
    for name in ("title", "poster") if PARAMS.get("showpage") else tuple(found):
        if found.get(name) and not PARAMS.get(name):
            PARAMS[name] = found[name]


def hi_stream(page_url, referer, progress):
    """Follow the selected title's own player list, never the recommendation links."""
    source, final = fetch(page_url, referer, 0)      # always fresh: the player list needs today's token
    if progress.iscanceled():
        return None
    hi_details(source, final)
    page_path = urllib.parse.urlsplit(final).path
    servers = [s for s in himovies.servers(final, source, opener(), USER_AGENT)
               if not himovies.is_trailer(s, page=page_path)]
    deadline = time.monotonic() + HI_SECONDS
    stop = lambda: progress.iscanceled() or time.monotonic() > deadline
    for index, server in enumerate(servers[:5]):
        if stop():
            return None
        progress.update(25 + index * 12, "Opening player %d…" % (index + 1))
        player_page = {}
        candidates = [(server, final)]
        if extension_of(server) not in VIDEO_EXT:
            try:
                links = get_links(server, final, player_page, max_age=0)
                candidates = [(u, links[5]) for u, label in sorted(links[1], key=lambda m: media_rank(m[0]))
                              if extension_of(u) in VIDEO_EXT and not himovies.is_trailer(u, label, page_path)]
            except Exception as err:
                candidates = []
                xbmc.log("[Link Grabber] Player %s unavailable (%s)" %
                         (host_of(server), type(err).__name__), xbmc.LOGINFO)
        for stream, origin in candidates[:HI_STREAMS]:
            if stop():
                return None
            if stream_works(stream, origin):
                return stream, origin, player_page
        if stop():
            return None
        try:
            resolved = resolver().resolve(server) if is_hosted_video(server) else None
        except Exception as err:
            resolved = None
            xbmc.log("[Link Grabber] ResolveURL failed on %s (%s)" %
                     (host_of(server), type(err).__name__), xbmc.LOGINFO)
        if resolved and not stop() and stream_works(resolved, final):
            return resolved, final, player_page
    return None


def auto_play(page_url, referer, here=False, wanted_title="", episode=False):
    if extension_of(page_url) in MEDIA_EXT:      # already a video file: just play it
        play(page_url, referer, wanted_title)
        return
    list_url = build_url(mode="browse", url=page_url, ref=referer)
    on_hi = himovies.is_site(page_url)
    if on_hi and not urllib.parse.urlsplit(page_url).path.startswith(("/episode/", "/watch-movie/")):
        give_up(list_url, None)                  # an old link to a catalogue page or a show: neither has a player
        return
    progress = xbmcgui.DialogProgress()
    progress.create("Link Grabber", "Finding the video on %s…" % host_of(page_url))
    if on_hi:
        try:
            found = hi_stream(page_url, referer, progress)
            captions = ""
            if found and found[2] and setting_on("auto_captions") and not progress.iscanceled():
                progress.update(90, "Checking subtitles…")
                captions = subtitle_for(**found[2])
            canceled = progress.iscanceled()
        except Exception as err:
            progress.close()
            xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
            show_error(page_url, err)
            return
        progress.close()
        if found and not canceled:
            play(found[0], found[1], wanted_title or PARAMS.get("title", ""), PARAMS.get("poster", ""), captions)
        else:
            xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
            if not canceled:
                xbmcgui.Dialog().notification("HiMovies", "No working player for this title. Try again later.", ICON)
        return
    try:
        # Usually this page was opened a moment ago (its list, or the show it's in): reuse that, but
        # only if it's recent, as the video addresses inside a page can stop working after a while.
        links = get_links(page_url, referer, max_age=lgcache.PLAY_SECONDS)
        title, media = links[0], links[1]
        # A show's page (it lists episodes, and isn't itself an episode): open the episode list.
        if not here and not episode and not season_episode("", page_url):
            if len(episodes_in(links[4] + links[1])) >= 2:
                progress.close()
                xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
                xbmc.sleep(200)
                go_to(build_url(mode="episodes", url=page_url, ref=referer,
                                show=wanted_title or short_name(title or "")))
                return
        # A page with lots of different videos (like a list of episodes) is shown as a list.
        if not here and distinct_videos(media) > 3:
            progress.close()
            give_up(list_url, None)
            return
        found = pick_stream(links, progress)
    except Exception as err:
        progress.close()
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
        show_error(page_url, err)
        return
    canceled = progress.iscanceled()
    progress.close()
    if found and not canceled:
        play(found[0], found[1], wanted_title or short_name(title or ""), PAGE["image"])
    elif canceled:
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
    elif episode or here:
        # Stay where you are and say why, instead of jumping to a page of links.
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
        xbmcgui.Dialog().ok("Link Grabber", "[B]No playable video found[/B]\n\n"
                            "This page doesn't contain a video Link Grabber can reach. The website probably "
                            "loads its player with code that only runs in a web browser.")
    else:
        give_up(list_url, "No video on this page – showing its links")


def give_up(list_url, message):
    """Couldn't (or shouldn't) auto-play: open the page as a list instead."""
    xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
    if message:
        xbmcgui.Dialog().notification("Link Grabber", message, ICON, 3000)
    xbmc.sleep(200)
    go_to(list_url)


def with_headers(media_url, referer):
    if "|" in media_url:
        return media_url
    parts = urllib.parse.urlparse(referer or media_url)
    headers = {"User-Agent": USER_AGENT, "Referer": referer or media_url,
               "Origin": "%s://%s" % (parts.scheme, parts.netloc)}
    return media_url + "|" + urllib.parse.urlencode(headers)


def ask_resume():
    """If this video was stopped part-way, asks whether to carry on. Returns seconds to start at,
    or None if the person backed out."""
    entry = lghistory.load().get(CURRENT)
    if PARAMS.get("restart") == "1" or not entry or lghistory.is_finished(entry) or entry.get("pos", 0) < 30:
        return 0
    if himovies.is_site(CURRENT):
        return entry["pos"]
    choice = xbmcgui.Dialog().contextmenu(["Resume from %s" % lghistory.clock(entry["pos"]),
                                           "Play from the start"])
    if choice == -1:
        return None
    return entry["pos"] if choice == 0 else 0


ROOM_FOR_ARROW = "\u00a0" * 8              # (spaces that Kodi doesn't trim)


def play(media_url, referer, title="", image="", captions=""):
    entry = lghistory.load().get(CURRENT)
    if PARAMS.get("resume") == "1" and entry and not lghistory.is_finished(entry) and entry.get("pos", 0) > 0:
        offset = entry["pos"]                 # "Continue: ..." was clicked, so there's no need to ask
    else:
        offset = ask_resume()
    if offset is None:
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
        for _ in range(30):                   # Kodi calls that a failure and says so; it was only a change of mind
            if (xbmc.getCondVisibility("Window.IsActive(okdialog)")       # that message, not some other one
                    and xbmc.getInfoLabel("Control.GetLabel(1)") == xbmc.getLocalizedString(16026)):
                xbmc.executebuiltin("Dialog.Close(okdialog,true)")
                break
            xbmc.sleep(50)
        return
    title = plain(title) or pretty_name(media_url.split("|")[0])
    replay = CLICKED.replace("&restart=1", "").replace("&resume=1", "")
    # "sent" lets the helper tell this video from one still playing
    lghistory.tell_helper({"key": CURRENT, "replay": replay, "title": title, "page": referer,
                           "offset": offset, "image": image, "captions": bool(captions),
                           "next": next_episode_url(), "next_title": PARAMS.get("next_title", ""),
                           "sent": time.time()})
    item = xbmcgui.ListItem(label=title, path=with_headers(media_url, referer))
    if captions:
        item.setSubtitles([captions])
        xbmc.log("[Link Grabber] Attached subtitle track", xbmc.LOGINFO)
    # Kodi writes this title in the top left corner of the player: moved over, there's room for the back arrow
    # (unless Kodi's skin has moved it already, for an arrow of its own)
    room = "" if (not setting_on("skip_buttons") or lgscreen.on_a_tv()
                  or xbmc.getCondVisibility("Skin.HasSetting(touchmode)")) else ROOM_FOR_ARROW
    item.setInfo("video", {"title": room + title})
    if image:
        item.setArt({"thumb": image, "poster": image, "fanart": image})
    if extension_of(media_url.split("|")[0]) == "m3u8":
        item.setMimeType("application/vnd.apple.mpegurl")
        item.setContentLookup(False)
    xbmcplugin.setResolvedUrl(HANDLE, True, item)


def next_episode_url():
    """For an episode with one after it: the address that plays that next episode."""
    if not (PARAMS.get("showpage") and PARAMS.get("se") and PARAMS.get("next_title")):
        return ""
    query = {"mode": "nextep", "showpage": PARAMS["showpage"], "show": PARAMS.get("show", ""),
             "se": PARAMS["se"], "ref": PARAMS.get("ref", "")}
    if PARAMS.get("poster"):
        query["poster"] = PARAMS["poster"]
    return build_url(**query)


def play_next_episode(show_page, show, after, referer):
    """Called when an episode finishes: finds the episode after it on the show's page and plays it."""
    global CLICKED, CURRENT, PARAMS
    try:
        _, media, _, _, pages, final_url, _ = get_links(show_page, referer)
        pages = pages + media
    except Exception as err:
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
        show_error(show_page, err)
        return
    is_hi = himovies.is_site(final_url)       # (its names come ready to use: cleaning them again breaks "McGregor")
    eps = sorted((himovies.episodes(final_url, pages) if is_hi else episodes_in(pages)).items())
    s, e = (int(x) for x in after.split(","))
    later = [(k, v) for k, v in eps if k > (s, e)]
    if not later:
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
        xbmcgui.Dialog().notification("Link Grabber", "That was the last episode", ICON)
        return
    (ns, ne), (url, label) = later[0]
    name = label if is_hi else episode_name(label, (ns, ne))
    title = "%s S%02dE%02d%s" % (show, ns, ne, (" · " + name) if name and name.lower() != show.lower() else "")
    # Behave exactly as if this episode had been clicked in the list (so progress and the next one work).
    poster = PARAMS.get("poster", "")
    PARAMS = {"mode": "auto", "url": url, "ref": final_url, "title": title, "ep": "1",
              "showpage": show_page, "show": show, "se": "%d,%d" % (ns, ne)}
    if poster:
        PARAMS["poster"] = poster
    if len(later) > 1:
        (s2, e2), (_, label2) = later[1]
        name2 = label2 if is_hi else episode_name(label2, (s2, e2))
        PARAMS["next_title"] = "%s S%02dE%02d%s" % (show, s2, e2, (" · " + name2) if name2 and name2.lower() != show.lower()
                                                    else "")
    CLICKED = build_url(**PARAMS)
    CURRENT = url
    auto_play(url, final_url, False, title, True)


def play_hosted(page_url, referer, title=""):
    r = resolver()
    stream = None
    if r:
        try:
            stream = r.resolve(page_url)
        except Exception as err:
            xbmc.log("[Link Grabber] ResolveURL failed on %s: %s" % (page_url, err), xbmc.LOGWARNING)
    if not stream:
        xbmcgui.Dialog().notification("Link Grabber", "Couldn't get the video from this player", ICON)
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
        return
    play(stream, referer, title)


def type_address():
    url = xbmcgui.Dialog().input("Web address (for example www.example.com)").strip()
    if not url:
        return
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    lghistory.remember_site(url)
    go_to(build_url(mode="browse", url=url, mine="1"))


def ask_search(tmpl, referer):
    words = xbmcgui.Dialog().input("Search %s for…" % (host_of(referer) or "this website")).strip()
    if not words:
        return
    if tmpl.startswith("scan:"):
        go_to(build_url(mode="scan", url=referer, q=words))
    else:
        go_to(build_url(mode="browse", url=tmpl.replace(Q_MARK, urllib.parse.quote_plus(words)),
                        ref=referer, hl=words))


def scan_site(start_url, words, max_pages=40):
    """For sites with no search box: read this page and the pages it links to, keep what matches."""
    from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
    progress = xbmcgui.DialogProgress()
    progress.create("Link Grabber", "Searching %s for \"%s\"…" % (host_of(start_url), words))
    found = {"media": [], "hosted": [], "embeds": [], "pages": []}
    seen = set()
    _stop_reading.clear()

    def collect(result):
        _, media, hosted, embeds, pages, _, _ = result
        for key, items in (("media", media), ("hosted", hosted), ("embeds", embeds), ("pages", pages)):
            for url, label in items:
                if url not in seen and matches(words, label, url):
                    seen.add(url)
                    found[key].append((url, label))
        return pages

    pool = ThreadPoolExecutor(max_workers=3)              # gentle on a phone's memory
    waiting, done, total = set(), 0, 1
    try:
        first = pool.submit(get_links, start_url)
        waiting = {first}
        while waiting and not progress.iscanceled():
            finished, waiting = wait(waiting, timeout=0.3, return_when=FIRST_COMPLETED)
            if progress.iscanceled():
                break
            for job in finished:              # (finished pages aren't kept: they'd all stay in memory)
                done += 1
                if job is first:
                    to_read = [u for u, _ in collect(job.result())][:max_pages]      # an error here is shown
                    if progress.iscanceled():
                        break
                    waiting = {pool.submit(get_links, u, start_url) for u in to_read}
                    total += len(to_read)
                    first = None
                    continue
                try:
                    collect(job.result())
                except Exception:
                    pass                      # one page that won't open doesn't spoil the search
            if finished:
                progress.update(int(100 * done / total), "Searching %s for \"%s\"…\nRead %d of %d pages"
                                % (host_of(start_url), words, done, total))
        if progress.iscanceled():
            _stop_reading.set()
    finally:
        for job in waiting:                   # Cancel means now, not after 40 pages
            job.cancel()                      # (shutdown's cancel_futures needs Python 3.9; Kodi on Windows has 3.8)
        pool.shutdown(wait=False)
        progress.close()
    return found


def saved_scan(start_url, words):
    """Kodi asks for this list again whenever a video from it stops: the results of the last few minutes are
    reused then, instead of searching the whole website again. (A cancelled search isn't kept.)"""
    key = "scan:%d:%d:%s:%s" % (LINKS_FORMAT, setting_on("same_site"), words.lower(), start_url)
    saved = lgcache.get(key, lgcache.PAGE_SECONDS)
    try:
        found = {kind: [tuple(x) for x in saved["found"][kind]] for kind in ("media", "hosted", "embeds", "pages")}
        THUMBS.update(saved["thumbs"])
        return found
    except Exception:            # nothing saved (or something unreadable): search the website
        pass
    found = scan_site(start_url, words)
    if any(found.values()) and not _stop_reading.is_set() and lgcache.cacheable(start_url):
        shown = {url for items in found.values() for url, _ in items}
        lgcache.put(key, {"found": found, "thumbs": {u: t for u, t in THUMBS.items() if u in shown}})
    return found


def scan_results(start_url, words):
    try:
        found = saved_scan(start_url, words)
    except Exception as err:
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)   # first, so Kodi isn't left waiting
        show_error(start_url, err)
        return
    if _stop_reading.is_set() and not any(found.values()):
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)   # cancelled: stay on the list it was started from
        return
    PAGE["image"] = ""
    xbmcplugin.setPluginCategory(HANDLE, "Search: " + words)
    add_back()
    for url, label in found["media"]:
        add_playable("%s  %s" % (label, grey(extension_of(url).upper())),
                     build_url(mode="play", url=url, ref=start_url, title=label),
                     "DefaultAudio.png" if extension_of(url) in AUDIO_EXT else "DefaultVideo.png",
                     thumb=THUMBS.get(url, ""))
    for url, label in found["hosted"]:
        add_playable("%s  %s" % (label, grey(host_of(url))), build_url(mode="resolve", url=url, ref=start_url,
                                                                       title=label), "DefaultVideo.png", thumb=THUMBS.get(url, ""))
    for url, label in found["embeds"]:
        add_page("%s  %s" % (label, grey("player · " + host_of(url))), url, start_url, "DefaultVideoPlaylists.png")
    for url, label in found["pages"]:
        add_page(label, url, start_url)
    if not any(found.values()):
        xbmcgui.Dialog().notification("Link Grabber", "Nothing found for \"%s\"" % words, ICON)
    finish_list()
    show_as_grid([link for links in found.values() for link in links])


def router(query):
    params = dict(urllib.parse.parse_qsl(query))
    mode = params.get("mode")
    if mode == "hi_find":        # older links open this as a list: end it, then go to one with the words in it
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        hi_prompt()
    elif mode == "hi_search":
        if params.get("q"):
            hi_search(params["q"])
        else:
            hi_prompt()
    elif mode == "browse":
        browse(params["url"], params.get("ref", ""), params.get("hl", ""), params.get("mine") == "1",
               params.get("title", ""), params.get("poster", ""))
    elif mode == "forget_site":
        lghistory.forget_site(params["url"])
        xbmc.executebuiltin("Container.Refresh")
    elif mode == "play":
        play(params["url"], params.get("ref", ""), params.get("title", ""))
    elif mode == "resolve":
        play_hosted(params["url"], params.get("ref", ""), params.get("title", ""))
    elif mode == "auto":
        auto_play(params["url"], params.get("ref", ""), params.get("here") == "1", params.get("title", ""),
                  params.get("ep") == "1")
    elif mode == "nextep":
        play_next_episode(params["showpage"], params.get("show", ""), params["se"], params.get("ref", ""))
    elif mode == "mark":
        mark_watched(params["key"], params.get("watched") == "1", params.get("title", ""), params.get("replay", ""))
    elif mode == "episodes":
        show_episodes(params["url"], params.get("ref", ""), params.get("show", ""), params.get("season"), params.get("number"))
    elif mode == "continue":
        continue_watching()
    elif mode == "forget":
        lghistory.forget(params["key"])
        xbmc.executebuiltin("Container.Refresh")
    elif mode == "type":
        type_address()
    elif mode == "search":
        ask_search(params["tmpl"], params.get("ref", ""))
    elif mode == "scan":
        scan_results(params["url"], params["q"])
    elif mode == "clear_cache":
        lgcache.clear()
        xbmcgui.Dialog().notification("Link Grabber", "Saved pages cleared - everything will load fresh", ICON)
    elif mode == "settings":
        ADDON.openSettings()
    elif mode == "back":
        xbmc.executebuiltin("Action(Back)")
    elif mode == "home":
        # the "Home screen" item in the lists: home.py brings the open home screen to the front
        # (or opens a new one if it was closed)
        xbmc.executebuiltin('RunScript("%s")' % os.path.join(ADDON_PATH, "home.py"))
    elif mode == "menu" or not setting_on("netflix_home"):
        main_menu()
    else:
        # Opening Link Grabber shows the Netflix-style home screen on top of the normal menu,
        # so if the home screen ever fails, the menu (with "Open a website") is still there.
        main_menu()
        xbmc.executebuiltin('RunScript("%s")' % os.path.join(ADDON_PATH, "home.py"))


if __name__ == "__main__":
    router(sys.argv[2][1:])
