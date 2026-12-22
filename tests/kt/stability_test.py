"""Searching a website must not run the phone out of memory, hang, or show questions mid-list."""
import base64, gzip, http.server, os, sys, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fake
sys.argv = ["plugin://plugin.video.linkgrabber/", "1", ""]
import default as lg
lg.save_cookies = lambda: None
lg.resolver = lambda: False
lg.lgcache.save_page = lg.lgcache.put = lambda *a: None
lg.lgcache.page = lg.lgcache.get = lambda *a: None
failures = []


def check(what, ok, detail=""):
    print("%s  %s%s" % ("PASS" if ok else "FAIL", what, "" if ok else "  -> %s" % (detail,)))
    if not ok:
        failures.append(what)


MB = 1 << 20
LINK = b'<a href="/watch/lecture">Lecture one</a>'
hits, redirect_sent = [], []


class Site(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def do_GET(self):
        hits.append(self.path)
        kind, body, length = "text/html", LINK, None
        if self.path == "/file":
            kind, body = "application/octet-stream", b"x" * (60 * MB)
        elif self.path == "/video":
            kind, body = "video/mp4", b"x" * (60 * MB)
        elif self.path == "/hugepage":
            body = LINK + b"x" * (60 * MB)
        elif self.path == "/bomb":
            body = gzip.compress(LINK + b"x" * (60 * MB))
        elif self.path == "/cut":
            length = 5000 if hits.count("/cut") == 1 else None
        elif self.path == "/cutzip":
            body = gzip.compress(LINK + os.urandom(3000))
            body = body[:1500] if hits.count("/cutzip") == 1 else body
        elif self.path == "/twozips":
            body = gzip.compress(b"<title>T</title>") + gzip.compress(LINK)
        elif self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "/ok")
            self.end_headers()
            try:
                for _ in range(60):
                    self.wfile.write(b"x" * MB)
                    redirect_sent.append(1)
            except OSError:
                pass
            return
        elif self.path == "/trickle":
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            try:
                for _ in range(60):
                    self.wfile.write(b"x")
                    time.sleep(0.05)
            except OSError:
                pass
            return
        elif self.path == "/index":
            body = b"".join(b'<a href="/slow?%d">Page %d</a>' % (i, i) for i in range(40))
        elif self.path.startswith("/slow?"):
            time.sleep(0.4)
        self.send_response(200)
        self.send_header("Content-Type", kind)
        if self.path in ("/bomb", "/cutzip", "/twozips"):
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(length or len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except OSError:
            pass


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
threading.Thread(target=server.serve_forever, daemon=True).start()
ROOT = "http://127.0.0.1:%d" % server.server_port


def read(path):
    try:
        return lg.download(ROOT + path)[0], None
    except Exception as err:
        return None, err


for path in ("/file", "/video"):
    text, err = read(path)
    check("%s is refused instead of being loaded into memory" % path, text is None and err is not None,
          text and len(text))
for path in ("/hugepage", "/bomb"):
    text, err = read(path)
    check("%s: only a sensible amount is kept, with its links" % path,
          text is not None and len(text) <= 8 * MB and "Lecture one" in text, err or len(text))
text, err = read("/cut")
check("a page cut off half-way is fetched again", text and "Lecture one" in text and hits.count("/cut") == 2,
      (err, hits.count("/cut")))

text, err = read("/cutzip")
check("a packed page cut off half-way is fetched again", text and "Lecture one" in text and hits.count("/cutzip") == 2, err)
text, err = read("/twozips")
check("a page packed in two pieces is read whole", text and "<title>T" in text and "Lecture one" in text, err or text)
text, err = read("/redirect")
check("a redirect's own page isn't loaded", text and "Lecture one" in text and len(redirect_sent) < 20,
      (err, len(redirect_sent)))
lg.MAX_PAGE_SECONDS, start = 0.3, time.time()
text, err = read("/trickle")
check("a page that trickles in is given up on in time", text is None and time.time() - start < 1, (err, time.time() - start))
lg.MAX_PAGE_SECONDS = 30
check("inline pictures with a charset or capitals are skipped too",
      lg.script_text("a data:image/svg+xml;charset=utf-8;BASE64,////AA== b") == "a  b")
long_url = "https://a.example/v.mp4?t=" + "a" * 9000
check("a video address with a very long query is found", lg.RAW_MEDIA_RE.findall('"%s"' % long_url) == [long_url])

big = '<img src="data:image/png;base64,%s"><a href="https://a.example/v/one.mp4">x</a>' % (
    base64.b64encode(b"\xff" * 768 * 1024).decode())
start = time.time()
found = lg.RAW_MEDIA_RE.findall(lg.script_text(big))
check("a big inline picture doesn't freeze the page reader", time.time() - start < 2, time.time() - start)
check("...and the video after it is still found", found == ["https://a.example/v/one.mp4"], found)


class Cancelled:
    def create(self, *a): pass
    def update(self, *a): pass
    def close(self): pass
    def iscanceled(self): return True


lg.xbmcgui.DialogProgress = Cancelled
hits.clear()
lg.scan_site(ROOT + "/index", "lecture")
check("cancelling a search stops it (doesn't read the other pages first)", len(hits) < 15, len(hits))

check("...and says so to the pages still being read", lg._stop_reading.is_set())
lg._stop_reading.clear()


def locked(*a, **k):
    raise PermissionError("locked")


real_load, lg.lghistory.load_sites = lg.lghistory.load_sites, locked
try:
    lg.lghistory.remember_site(ROOT)
    check("a locked file doesn't stop a website opening", True)
except OSError as err:
    check("a locked file doesn't stop a website opening", False, err)
lg.lghistory.load_sites = real_load

kept, scans = {}, []
real_get, real_put, real_scan = lg.lgcache.get, lg.lgcache.put, lg.scan_site
lg.lgcache.get, lg.lgcache.put = (lambda k, age: kept.get(k)), kept.__setitem__


def one_scan(*a):
    scans.append(a)
    return {"media": [], "hosted": [], "embeds": [], "pages": [("https://a.example/1", "One")]}


lg.scan_site = one_scan
real_cacheable, lg.lgcache.cacheable = lg.lgcache.cacheable, lambda url: True      # (this test's website is on this PC)
first, second = lg.saved_scan(ROOT, "one"), lg.saved_scan(ROOT, "one")
check("coming back to search results doesn't search again", len(scans) == 1 and first == second, scans)
lg._stop_reading.set()
lg.saved_scan(ROOT, "two"), lg.saved_scan(ROOT, "two")
check("...but a cancelled search isn't kept", len(scans) == 3, scans)
lg._stop_reading.clear()
lg.lgcache.cacheable = real_cacheable
lg.saved_scan(ROOT, "three"), lg.saved_scan(ROOT, "three")
check("...nor is a search of the home network", len(scans) == 5, scans)
lg.lgcache.get, lg.lgcache.put, lg.scan_site = real_get, real_put, real_scan

one, two = gzip.compress(b"one"), gzip.compress(b"two")
check("gzip: zeros after the end are only padding", lg.unpack(one + b"\0", "gzip") == b"one")
try:
    lg.unpack(one + two[:-8] + b"\1" * 8, "gzip")
    check("gzip: a damaged second piece is an error, not half a page", False)
except Exception:
    check("gzip: a damaged second piece is an error, not half a page", True)

# Cancel pressed while the very first page is still loading
slow = threading.Event()
real_links = lg.get_links
lg.get_links = lambda *a, **k: slow.wait(8)
lg.xbmcgui.DialogProgress = lambda: type("P", (), {"create": lambda s, *a: None, "update": lambda s, *a: None,
                                                   "close": lambda s: None, "iscanceled": lambda s: True})()
began = time.time()
lg.scan_site(ROOT + "/index", "lecture")
check("Cancel works while the first page is loading", time.time() - began < 2, time.time() - began)
slow.set()
lg._stop_reading.clear()

# finished pages must not all stay in memory until the search ends
import gc, weakref
class Label(str):
    pass
alive, most = weakref.WeakSet(), [0]
def page(url, referer=""):
    gc.collect()
    most[0] = max(most[0], len(alive))
    if url == ROOT:
        return "", [], [], [], [(ROOT + "/%d" % n, "page") for n in range(30)], url, ""
    big = Label("nothing here")
    alive.add(big)
    return big, [], [], [], [], url, ""
lg.get_links = page
lg.xbmcgui.DialogProgress = lambda: type("P", (), {"create": lambda s, *a: None, "update": lambda s, *a: None,
                                                   "close": lambda s: None, "iscanceled": lambda s: False})()
lg.scan_site(ROOT, "lecture")
check("a search lets go of each page once it's looked through", 0 < most[0] < 15, most[0])
lg.get_links = real_links

order = []
lg.xbmcplugin.endOfDirectory = lambda *a, **k: order.append("list closed")
lg.xbmcgui.Dialog = lambda: type("D", (), {"ok": lambda s, *a: order.append("message"),
                                           "notification": lambda s, *a: order.append("message")})()


def broken(*a, **k):
    raise OSError("no answer")


lg.get_links = broken
lg.browse(ROOT + "/gone")
check("browse error: the list is closed before the message shows", order == ["list closed", "message"], order)
order.clear()
lg.scan_results(ROOT + "/gone", "x")
check("search error: the list is closed before the message shows", order == ["list closed", "message"], order)

print("\n%s" % ("ALL PASSED" if not failures else "%d FAILED" % len(failures)))
sys.exit(1 if failures else 0)
