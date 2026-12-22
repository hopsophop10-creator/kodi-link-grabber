# Speed checks for Link Grabber's page cache (lgcache.py).   Run from the tests folder:
#     python kt/speed.py
# It serves tests/mocksite itself (on a free port, with a 0.3 s delay per request like a real website,
# counting every request). No real website is needed.
import functools, http.cookiejar, http.server, os, shutil, socket, sys, threading, time, urllib.error
sys.path.insert(0, "kt"); from fake import *          # noqa: E402,F403  (fake Kodi)
import xbmc                                            # noqa: E402

# fake.py has no player yet; the Back button code asks whether a video is playing.
if not hasattr(xbmc, "Player"):
    class _Player:
        def __getattr__(s, n): return lambda *a, **k: False
    xbmc.Player = _Player
if not hasattr(xbmc, "getInfoLabel"):
    xbmc.getInfoLabel = lambda k: ""
if not hasattr(xbmc, "getCondVisibility"):
    xbmc.getCondVisibility = lambda c: False

import lgcache                                         # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
lgcache.FOLDER = os.path.join(HERE, "profile", "speedcache")   # its own folder, so other tests aren't disturbed
lgcache.clear()
FAILS = []


def check(ok, what):
    print("   %s  %s" % ("PASS" if ok else "FAIL", what))
    if not ok:
        FAILS.append(what)


def ms(seconds):
    return "%.0f ms" % (seconds * 1000)


def click(url):
    """One click, like Kodi does it: a brand-new add-on run (nothing left in memory, only the disk cache)."""
    lgcache._memory.clear()
    start = time.perf_counter()
    rows = run(url)
    return rows, time.perf_counter() - start


def items(rows):
    return [r for r in rows if r[0] == "ITEM"]


def lg():
    return sys.modules["default"]


# ---------- the pretend website ----------
SITE = os.path.join(os.path.dirname(HERE), "mocksite")
HITS = []
DROPPED = set()


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        HITS.append(self.path)
        time.sleep(0.3)                                # a real website takes a moment to answer
        if self.path == "/empty/":
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.path == "/broken/":
            self.send_error(500)
            return
        if self.path == "/drop/" and "/drop/" not in DROPPED:   # hangs up the first time only
            DROPPED.add("/drop/")
            self.close_connection = True
            self.connection.shutdown(socket.SHUT_RDWR)
            return
        if self.path == "/drop/":
            body = b"<html><title>Second try</title><a href='/movie/plan-9/'>Plan 9</a></html>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=SITE))
threading.Thread(target=server.serve_forever, daemon=True).start()
BASE = "http://127.0.0.1:%d" % server.server_address[1]
B = "plugin://plugin.video.linkgrabber/?"
q = urllib.parse.urlencode

print("\n== 0. Ground rules")
check(not lgcache.cacheable(BASE + "/"), "pages on this computer / home network are never cached (%s)" % BASE)
check(lgcache.cacheable("https://www.example.com/watch/x"), "normal websites are cached")
check(lgcache.PAGE_SECONDS == 600, "pages are reused for 10 minutes")
check(lgcache.PLAY_SECONDS == 120, "...but for only 2 when finding the video to play")
check(not [n for n in dir(lgcache) if "LONG" in n or "lifetime" in n],
      "every page gets the same 10 minutes (no longer-lived lists any more)")
run(B + "mode=menu")
check(lg().TIMEOUT == 12, "network timeout for pages is 12 s")
# For the rest of the test, treat the pretend website like a real one so its pages are cached.
_real_cacheable = lgcache.cacheable
lgcache.cacheable = lambda url: url.startswith(BASE) or _real_cacheable(url)

print("\n== 1. Pretend website (each download takes 0.3 s)")
show_page = BASE + "/show/space-patrol/"
before = len(HITS)
first, t1 = click(B + q({"mode": "browse", "url": show_page}))
after_first = len(HITS)
second, t2 = click(B + q({"mode": "browse", "url": show_page}))
print("   open a show's page: first time %s (%d download), again %s (%d downloads)"
      % (ms(t1), after_first - before, ms(t2), len(HITS) - after_first))
check(after_first - before == 1 and len(HITS) == after_first, "opening the same page again doesn't download it")
check(items(first) == items(second) and len(items(first)) > 3, "the list is identical (%d items)" % len(items(first)))
check(t2 < t1 / 3, "second open is much faster (%.0fx)" % (t1 / max(t2, 1e-6)))

lgcache.clear()
before = len(HITS)
rows, t1 = click(B + q({"mode": "auto", "url": show_page, "title": "Space Patrol"}))
goto = [r for r in rows if r[0] == "BUILTIN" and "Container.Update" in r[1]]
check(bool(goto) and "mode=episodes" in goto[-1][1], "clicking a show opens its episode list")
target = goto[-1][1].split("Container.Update(")[1][:-1]
seasons, t2 = click(target)
season1 = [r for r in items(seasons) if "Season 1" in plain(r[1])]
eps, t3 = click(season1[0][3]) if season1 else ([], 0)
print("   click show -> its seasons -> Season 1: %s + %s + %s, %d download(s) in total"
      % (ms(t1), ms(t2), ms(t3), len(HITS) - before))
check(len(HITS) - before == 1, "the show's page is downloaded once, not three times")
check(any("1x01" in plain(r[1]) for r in items(eps)), "episode list is complete")

before = len(HITS)
ep1 = [r for r in items(eps) if "1x01" in plain(r[1])][0][3]
rows, t1 = click(ep1)
mid = len(HITS)
check(any(r[0] == "PLAYS" for r in rows), "episode 1x01 plays (video found inside its player page)")
rows, t2 = click(ep1)
print("   play 1x01: first %s (%d downloads), again within 2 min %s (%d downloads)"
      % (ms(t1), mid - before, ms(t2), len(HITS) - mid))
check(any(r[0] == "PLAYS" for r in rows) and len(HITS) == mid, "replaying straight away needs no downloads")

lgcache.clear()
before = len(HITS)
text, final = lg().fetch(BASE + "/show/space-patrol")           # no slash: the site redirects
check(final == show_page, "redirect followed (ended at %s)" % final.replace(BASE, ""))
text2, final2 = lg().fetch(show_page)
check(len(HITS) - before == 2 and text2 == text, "the page is also saved under the address it redirected to")
text3, final3 = lg().fetch(BASE + "/show/space-patrol")
check(final3 == show_page and len(HITS) - before == 2, "a saved copy still remembers where it redirected to")

print("\n== 2. Failures are never saved")
for path, what in (("/nope/", "missing page (404)"), ("/broken/", "website error (500)"),
                   ("/empty/", "empty answer")):
    before = len(HITS)
    for attempt in range(2):
        try:
            lg().fetch(BASE + path)
        except Exception:
            pass
    check(len(HITS) - before == 2 and not os.path.exists(lgcache._path("page:" + BASE + path)),
          "%s: asked the website again the second time" % what)
try:
    lg().fetch("https://no-such-website.invalid/")
except Exception as err:
    check(not os.path.exists(lgcache._path("page:https://no-such-website.invalid/")),
          "unreachable website (%s): nothing saved" % type(err).__name__)
blank = "https://www.example.com/blank/"
lgcache.save_page(blank, "  \n\t  ", blank)
check(lgcache.page(blank, 600) is None, "a page of nothing but spaces isn't saved")
lgcache.save_page(blank, "<html>Hello</html>", blank)
check(lgcache.page(blank, 600) is not None, "...but a real page is")
before = len(HITS)
text, _ = lg().fetch(BASE + "/drop/")
check("Second try" in text and len(HITS) - before == 2, "a website that hangs up half-way is tried once more")

print("\n== 3. Saved list of links (pretend website)")
film = BASE + "/movie/plan-9/"
lgcache.clear()
first, t1 = click(B + q({"mode": "browse", "url": film}))
before = len(HITS)
second, t2 = click(B + q({"mode": "browse", "url": film}))
print("   a film's page: first %s, again %s" % (ms(t1), ms(t2)))
check(items(first) == items(second) and items(first) and len(HITS) == before,
      "a film's page: same %d items from the saved copy, nothing downloaded" % len(items(first)))
# What the saved list of links adds on top of the saved page (no reading the page again).
lgcache._memory.clear()
start = time.perf_counter(); lg().get_links(film); t_links = time.perf_counter() - start
os.remove(lgcache._path(lg().links_key(film))); lgcache._memory.clear()
start = time.perf_counter(); lg().get_links(film); t_page = time.perf_counter() - start
print("   film page from saved links: %s, from saved page (read again): %s" % (ms(t_links), ms(t_page)))
check(len(HITS) == before, "...and from the saved page, still nothing downloaded")

print("\n== 4. ResolveURL is asked once per website, not once per link")
made, asked = [], []


class FakeResolveURL:
    class HostedMediaFile:
        def __init__(self, url):
            made.append(url); self.url = url

        def valid_url(self):
            return "streamhost.com/v/" in self.url

        def __top_domain(self, url):
            return urllib.parse.urlparse(url).netloc.split(":")[0].replace("www.", "")

    @staticmethod
    def relevant_resolvers(domain, **k):
        asked.append(domain)
        return ["streamhost"] if domain == "streamhost.com" else []


page = "<html><title>Lots of links</title>" + "".join('<a href="/film/%d/">Film %d</a>' % (i, i) for i in range(300)) + \
       "".join('<a href="https://streamhost.com/v/%d">Mirror %d</a>' % (i, i) for i in range(3)) + "</html>"
d = lg()
d.fetch = lambda url, ref="", max_age=None: (page, "https://ex.com/films/")
d.resolver = lambda: FakeResolveURL
result = d.get_links("https://ex.com/films/", max_age=0)
check(len(result[2]) == 3 and len(result[4]) == 300, "links sorted the same way (3 video-host links, 300 pages)")
print("   303 links: ResolveURL looked at %d of them, asked about %d website(s)" % (len(made), len(asked)))
check(len(made) == 3 and len(asked) == 2, "only the video-host links needed a full check (was 303)")
del FakeResolveURL.HostedMediaFile._HostedMediaFile__top_domain       # an older/newer ResolveURL
d._no_resolver.clear(); d._has_resolver.clear(); made.clear()
result2 = d.get_links("https://ex.com/films/", max_age=0)
check(result2[2] == result[2] and len(made) == 303, "falls back to checking every link if ResolveURL changes")

print("\n== 5. The cache folder stays small")
real_folder = lgcache.FOLDER
lgcache.FOLDER = os.path.join(HERE, "profile", "speedcache-bound")
shutil.rmtree(lgcache.FOLDER, ignore_errors=True)
for i in range(260):
    lgcache.put("page:https://example.com/%d" % i, ["<html>%s</html>" % ("x" * 3000), "https://example.com/%d" % i])
old = os.path.join(lgcache.FOLDER, "0" * 40 + ".lgc")
open(old, "wb").write(b"x"); os.utime(old, (time.time() - 11 * 60,) * 2)
junk = os.path.join(lgcache.FOLDER, "half-written.lgc.1.2.tmp")
open(junk, "wb").write(b"x"); os.utime(junk, (time.time() - 7200,) * 2)
older_version = os.path.join(lgcache.FOLDER, "1" * 40 + ".lgk")     # kind of copy older versions kept
open(older_version, "wb").write(b"x")
lgcache.tidy()
names = os.listdir(lgcache.FOLDER)
size = sum(os.path.getsize(os.path.join(lgcache.FOLDER, n)) for n in names)
print("   after saving 260 pages: %d copies, %.0f KB on disk" % (len(names), size / 1024))
check(len(names) <= lgcache.MAX_FILES and all(n.endswith(".lgc") for n in names), "never more than 200 files")
check(not os.path.exists(old) and not os.path.exists(junk),
      "copies too old to be used (over 10 minutes) and left-over temporary files are deleted")
check(not os.path.exists(older_version), "files left by older versions of the add-on are deleted too")


def forget_memory():
    with lgcache._lock:
        lgcache._memory.clear()


forget_memory()
check(lgcache.page("https://example.com/259", 600) is not None, "the newest copies are the ones kept")
check(lgcache.page("https://example.com/0", 600) is None, "the oldest went first")

errors = []


def hammer(n):
    try:
        for i in range(30):
            lgcache.put("page:https://example.com/shared%d" % (i % 3), ["<html>%d %d</html>" % (n, i), ""])
            forget_memory()
            lgcache.page("https://example.com/shared%d" % (i % 3), 600)
    except Exception as err:
        errors.append(err)


threads = [threading.Thread(target=hammer, args=(n,)) for n in range(8)]
[t.start() for t in threads]; [t.join() for t in threads]
forget_memory()
check(not errors and all(lgcache.page("https://example.com/shared%d" % i, 600) for i in range(3)),
      "8 threads saving and reading the same pages at once: no errors, no broken files")
real_cap = lgcache.MAX_TOTAL_BYTES
lgcache.MAX_TOTAL_BYTES = 300 * 1024                   # pretend the limit is 300 KB
for i in range(40):                                    # 40 hard-to-compress pages of ~20 KB each
    lgcache.put("page:https://example.com/big%d" % i, [os.urandom(15000).hex(), ""])
lgcache.tidy()
total = sum(os.path.getsize(os.path.join(lgcache.FOLDER, n)) for n in os.listdir(lgcache.FOLDER))
print("   40 big pages with a 300 KB limit: folder holds %.0f KB" % (total / 1024))
check(total <= lgcache.MAX_TOTAL_BYTES, "the folder's total size is capped too (real limit: %d MB)" % (real_cap // 2 ** 20))
lgcache.MAX_TOTAL_BYTES = real_cap
shutil.rmtree(lgcache.FOLDER, ignore_errors=True)
lgcache.FOLDER = real_folder

print("\n== 6. Cookies are only written when a website changes them")
run(B + "mode=menu")
d = lg()
d.opener()
cookie_file = os.path.join(HERE, "profile", "speed-cookies.txt")
d._cookies.filename = cookie_file
d._cookies_written = None
d.save_cookies()
stamp = os.stat(cookie_file).st_mtime_ns
time.sleep(0.05); d.save_cookies(); d.save_cookies()
check(os.stat(cookie_file).st_mtime_ns == stamp, "unchanged cookies: file not rewritten")
d._cookies.set_cookie(http.cookiejar.Cookie(0, "test", "1", None, False, "example.com", True, False, "/", True,
                                            False, None, False, None, None, {}))
time.sleep(0.05); d.save_cookies()
check(os.stat(cookie_file).st_mtime_ns != stamp and "test=" in open(cookie_file).read(), "a new cookie is saved")
os.remove(cookie_file)

print("\n== 7. Home screen opens without waiting for the internet")
g = sys.modules["xbmcgui"]
LI_before = g.ListItem


class Ctl:
    def __init__(s, i): s.i = i; s.items = []; s.sel = 0
    def reset(s): s.items = []
    def addItems(s, l): s.items += l
    def size(s): return len(s.items)
    def getSelectedItem(s): return s.items[s.sel] if s.items else None


class LI2:
    def __init__(s, label=""): s.label = label; s.p = {}; s.art = {}
    def getLabel(s): return s.label
    def setArt(s, a): s.art.update(a)
    def getArt(s, k): return s.art.get(k, "")
    def setProperty(s, k, v): s.p[k] = v
    def getProperty(s, k): return s.p.get(k, "")


class WX:
    def __init__(s, *a, **k): s.ctl = {}; s.props = {}; s.focus = 302
    def getControl(s, i): return s.ctl.setdefault(i, Ctl(i))
    def setProperty(s, k, v): s.props[k] = v
    def getProperty(s, k): return s.props.get(k, "")
    def getFocusId(s): return s.focus
    def setFocusId(s, i): s.focus = i
    def close(s): pass


g.ListItem, g.WindowXML = LI2, WX
g.getCurrentWindowId = lambda: 13000
sys.argv = ["C:/Users/hopso/kodi-link-grabber/plugin.video.linkgrabber/home.py"]
sys.modules.pop("default", None)
import importlib.util                                  # noqa: E402
spec = importlib.util.spec_from_file_location("home", "C:/Users/hopso/kodi-link-grabber/plugin.video.linkgrabber/home.py")
home = importlib.util.module_from_spec(spec); spec.loader.exec_module(home)
downloads = []
real_download = home.lg.download


def no_internet(url, referer=""):
    downloads.append(url)
    raise urllib.error.URLError("no internet")


home.lg.download = no_internet                         # any download at all would show up (and fail)
lgcache.clear()
w = home.Home()
start = time.perf_counter()
w.onInit()
took = time.perf_counter() - start
print("   home screen filled in %s" % ms(took))
check(not downloads, "nothing downloaded, even with an empty cache and no internet")
check(took < 0.5, "both rows filled straight away")
sites = w.getControl(302).items
check(sites and sites[-1].label == "Open a website", "Your websites row is there, ending with 'Open a website'")
check(w.getProperty("hero.title") != "", "the big picture shows something (%s)" % w.getProperty("hero.title"))
check(not w.getProperty("status"), "no 'Loading...' or 'Couldn't reach' message")
home.lg.download = real_download
g.ListItem = LI_before

server.shutdown()
shutil.rmtree(lgcache.FOLDER, ignore_errors=True)
print("\n%s" % ("ALL PASSED" if not FAILS else "FAILED: %d\n - %s" % (len(FAILS), "\n - ".join(FAILS))))
sys.exit(1 if FAILS else 0)
