"""Tests the phone/touch parts of the home screen and the Back/Home items in the lists, with a pretend Kodi.
Run from the tests folder:  python kt/phone_t.py"""
import sys
import types
sys.path.insert(0, "kt")
from fake import *          # noqa: F401,F403  (pretend xbmc, xbmcgui, ...)

xb, g, xa = sys.modules["xbmc"], sys.modules["xbmcgui"], sys.modules["xbmcaddon"]
FAILS = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else "   -> %s" % (detail,)))
    if not ok:
        FAILS.append(name)


# ---------- a richer pretend Kodi ----------
KODI = {"platform": set(), "w": "1920", "h": "1080", "layout": "0", "active": 13000}
xb.getCondVisibility = lambda c: c.replace("System.Platform.", "") in KODI["platform"]
xb.getInfoLabel = lambda k: {"System.ScreenWidth": KODI["w"], "System.ScreenHeight": KODI["h"]}.get(k, "")
WINDOWS = {10000: {}}                       # window id -> its properties


class Win:
    def __init__(self, wid):
        if wid not in WINDOWS:
            raise RuntimeError("Window id does not exist")
        self.p = WINDOWS[wid]

    def setProperty(self, k, v): self.p[k] = v
    def getProperty(self, k): return self.p.get(k, "")
    def clearProperty(self, k): self.p.pop(k, None)


g.Window = Win
g.getCurrentWindowId = lambda: KODI["active"]
real_addon = xa.Addon


class Settings:
    def getSetting(self, k): return KODI["layout"] if k == "screen_layout" else ""
    def getAddonInfo(self, k): return "C:/addon"
    def openSettings(self): out.append(("SETTINGS",))
    def getSettingBool(self, k): return True


class Ctl:
    def __init__(self, i): self.i = i; self.items = []; self.sel = 0
    def reset(self): self.items = []
    def addItems(self, l): self.items += l
    def size(self): return len(self.items)
    def getSelectedItem(self): return self.items[self.sel] if self.items else None


class LI2:
    def __init__(self, label=""): self.label = label; self.p = {}; self.art = {}
    def getLabel(self): return self.label
    def setArt(self, a): self.art.update(a)
    def getArt(self, k): return self.art.get(k, "")
    def setProperty(self, k, v): self.p[k] = v
    def getProperty(self, k): return self.p.get(k, "")


CREATED = []


class WX:
    def __init__(self, *a, **k):
        self.xml = a[0] if a else ""
        self.ctl = {}; self.props = {}; self.focus = 301; self.sets = 0
        self.wid = 13000 + len(CREATED)
        WINDOWS[self.wid] = self.props
        CREATED.append(self)

    def getControl(self, i): return self.ctl.setdefault(i, Ctl(i))
    def setProperty(self, k, v): self.props[k] = v; self.sets += 1
    def getProperty(self, k): return self.props.get(k, "")
    def getFocusId(self): return self.focus
    def setFocusId(self, i): self.focus = i; out.append(("FOCUS", i))
    def close(self): out.append(("CLOSED",))

    def doModal(self):
        KODI["active"] = self.wid
        self.onInit()
        if self.xml.endswith("phone.xml") and KODI.get("switch_once"):
            KODI["switch_once"] = False
            KODI["layout"] = "1"             # pretend the person picked "TV" in the settings
            self.onClick(105)
        WINDOWS.pop(self.wid, None)          # the window is gone after it closes


real_list_item = g.ListItem
g.ListItem = LI2
g.WindowXML = WX
sys.argv = ["C:/Users/hopso/kodi-link-grabber/plugin.video.linkgrabber/home.py"]
if "default" in sys.modules:
    del sys.modules["default"]
import importlib.util
spec = importlib.util.spec_from_file_location("home", "C:/Users/hopso/kodi-link-grabber/plugin.video.linkgrabber/home.py")
home = importlib.util.module_from_spec(spec)
spec.loader.exec_module(home)
xa.Addon = lambda *a: Settings()            # from now on, settings come from KODI["layout"]
home.ADDON = Settings()


# ---------- which layout? ----------
def layout(platforms, w="1920", h="1080", choice="0"):
    KODI.update(platform=set(platforms), w=w, h=h, layout=choice)
    return home.phone_layout()


check("Windows PC -> TV", layout([]) is False)
check("Android phone 2400x1080 -> phone", layout(["Android"], "2400", "1080") is True)
check("Android phone reported portrait 1080x2340 -> phone", layout(["Android"], "1080", "2340") is True)
check("Android tablet 16:10 -> phone", layout(["Android"], "1920", "1200") is True)
check("Android TV box 1920x1080 -> TV", layout(["Android"], "1920", "1080") is False)
check("Android TV box 3840x2160 -> TV", layout(["Android"], "3840", "2160") is False)
check("Android TV box 1280x720 -> TV", layout(["Android"], "1280", "720") is False)
check("Android, screen size unknown -> phone", layout(["Android"], "", "") is True)
check("iPhone -> phone", layout(["IOS"], "2532", "1170") is True)
check("iPad 4:3 -> phone", layout(["IOS"], "2048", "1536") is True)
check("Apple TV -> TV", layout(["TVOS", "IOS"]) is False)
check("setting TV wins on a phone", layout(["Android"], "2400", "1080", "1") is False)
check("setting Phone wins on a PC", layout([], choice="2") is True)


# ---------- the window ----------
def new_window(phone=False, half_watched=3):
    """Opens the home screen, then puts half_watched pretend videos in Continue watching."""
    out.clear()
    w = home.Home(home.XML_PHONE if phone else home.XML_TV, "", "Default", "1080i")
    w.phone = phone
    KODI["active"] = w.wid
    w.onInit()
    cont = w.getControl(home.CONTINUE_ROW)
    cont.reset()
    cont.addItems([home.make_tile("Film %d" % i, info="Stopped at 1:00", action="replay", url="plugin://x/?v=%d" % i)
                   for i in range(half_watched)])
    return w


check("only two rows: Continue watching, Your websites", home.POSTER_ROWS == (301, 302), home.POSTER_ROWS)
check("nothing left of the removed Internet Archive rows",
      not [n for n in dir(home) if "archive" in n.lower() or n in ("ROW_NAMES", "NOT_ON_HOME")],
      [n for n in dir(home) if "archive" in n.lower()])
DOWNLOADS = []
real_download = home.lg.download
home.lg.download = lambda url, referer="": DOWNLOADS.append(url) or real_download(url, referer)
w = new_window(phone=True)
check("opening the home screen reads nothing from the internet", not DOWNLOADS, DOWNLOADS)
home.lg.download = real_download
sites = w.getControl(home.SITES_ROW).items
check("Your websites row ends with 'Open a website'", sites and sites[-1].label == "Open a website",
      [i.label for i in sites])
check("layout property says phone", w.getProperty("layout") == "phone", w.props.get("layout"))
check("home screen's window id saved for the Home item", WINDOWS[10000].get(home.HOME_PROP) == str(w.wid))
check("window marks itself as ours", w.getProperty(home.HOME_PROP) == "1")


class Act:
    def __init__(self, i): self.i = i
    def getId(self): return self.i


# the big title: on a phone it stays on the video last watched, as nothing is 'highlighted' by touch
w.latest, w.hero_key = w.getControl(301).items[0], None
w.focus, w.getControl(301).sel = 301, 2
w.onAction(Act(2))
check("phone: the big title is the video last watched", w.getProperty("hero.title") == "Film 0", w.props)
check("...with a Resume button", w.getProperty("hero.button") == "Resume" and w.getProperty("hero.resume") == "1", w.props)
out.clear()
w.onClick(110)
check("Resume plays it", ("BUILTIN", "PlayMedia(plugin://x/?v=0&resume=1)") in out, out)
w.getControl(301).sel, w.hero_key, w.phone = 0, None, False

# with a remote or mouse: only redrawn when the highlighted poster changes
w.focus = 301
w.onAction(Act(2))                                   # right arrow
check("hero follows the highlighted poster", w.getProperty("hero.title") == "Film 0", w.getProperty("hero.title"))
check("...with its line underneath", w.getProperty("hero.info") == "Stopped at 1:00", w.getProperty("hero.info"))
before = w.sets
w.onAction(Act(2))
w.onAction(Act(107))                                 # mouse move, same poster
check("no redraw when the same poster stays highlighted", w.sets == before, (before, w.sets))
w.getControl(301).sel = 1
w.onAction(Act(2))
check("hero updates when the poster changes", w.getProperty("hero.title") == "Film 1")
before = w.sets
w.getControl(301).sel = 2
w.onAction(Act(7))                                   # select: not a move, hero untouched here
check("non-navigation actions don't touch the hero", w.sets == before)
w.onAction(Act(599))                                 # end of a touch swipe
check("end of a swipe updates the hero", w.getProperty("hero.title") == "Film 2")
w.focus = 302
w.getControl(302).sel = len(w.getControl(302).items) - 1
w.onAction(Act(2))
w.focus, w.getControl(301).sel = 301, 1
w.onAction(Act(2))
w.focus = 110
w.onAction(Act(2))
out.clear()
w.onClick(110)
check("remote: Resume plays the one that was highlighted", ("BUILTIN", "PlayMedia(plugin://x/?v=1&resume=1)") in out, out)
w.focus = 302
w.onAction(Act(2))
check("on 'Open a website' the big title goes back to the video last watched", w.getProperty("hero.title") == "Film 0",
      w.getProperty("hero.title"))
w.phone = True

w_new = new_window(phone=True, half_watched=0)
w_new.latest, w_new.hero_key = None, None
w_new.update_hero()
check("nothing watched yet: an invitation, and no Resume button", w_new.getProperty("hero.resume") == ""
      and w_new.getProperty("hero.title") == "Find something to watch", w_new.props)
for size, name in (((2400, 1080), home.XML_PHONE), ((1080, 2340), home.XML_PHONE), ((2048, 1536), home.XML_TABLET),
                   ((1334, 750), home.XML_TV)):
    g.getScreenWidth, g.getScreenHeight = (lambda v=size[0]: v), (lambda v=size[1]: v)
    check("%dx%d screen gets %s" % (size + (name,)), home.layout_file(True) == name, home.layout_file(True))
g.getScreenWidth, g.getScreenHeight = (lambda: 2556), (lambda: 1179)
KODI["platform"] = {"IOS"}
check("iPhone with a notch gets its own", home.layout_file(True) == home.XML_IPHONE, home.layout_file(True))
KODI["platform"] = set()
g.getScreenWidth, g.getScreenHeight = (lambda: 1600), (lambda: 720)

# swipes up/down between the two rows
out.clear()
w.focus = 301
w.onAction(Act(531))                                 # flick up: next row
check("flick up from Continue watching -> Your websites", w.focus == 302, w.focus)
w.onAction(Act(531))
check("flick up at the last row stays put", w.focus == 302, w.focus)
w.onAction(Act(541))                                 # flick down: the row above
check("flick down goes to the row above", w.focus == 301, w.focus)
w.onAction(Act(541))
check("flick down at the first row stays put", w.focus == 301, w.focus)
w_empty = new_window(phone=True, half_watched=0)     # nothing half-watched: Continue watching is hidden
w_empty.focus = 302
w_empty.onAction(Act(541))
check("flick down skips an empty Continue watching row", w_empty.focus == 302, w_empty.focus)
w.focus = 101
w.onAction(Act(532))                                 # two-finger flick up from the top buttons
check("flick up from the buttons goes into the rows", w.focus == 301, w.focus)
w.focus = 101
w.onAction(Act(541))
check("flick down on the buttons does nothing", w.focus == 101, w.focus)

# clicks on the posters
w.focus = 301
w.getControl(301).sel = 1
out.clear()
w.onClick(301)
check("clicking a Continue watching poster plays it", ("BUILTIN", "PlayMedia(plugin://x/?v=1&resume=1)") in out, out)
w.getControl(302).sel = len(w.getControl(302).items) - 1
STATE["input"] = "www.example.com"
remembered = []
real_remember = home.lghistory.remember_site
home.lghistory.remember_site = lambda url, *a, **k: remembered.append(url)   # don't change the test profile
out.clear()
w.onClick(302)
home.lghistory.remember_site = real_remember
opened = [o for o in out if o[0] == "BUILTIN" and o[1].startswith("ActivateWindow(Videos,")]
check("'Open a website' asks for an address, saves it and opens it", opened and "mode=browse" in opened[0][1]
      and "www.example.com" in urllib.parse.unquote(opened[0][1]) and remembered == ["https://www.example.com"],
      (out, remembered))
out.clear()
for _ in range(3):
    home.open_list("plugin://x/?mode=menu")
check("opening the same list again gives Kodi a new address each time, or it would go back to an old page",
      len(out) == 3 and out[0] != out[1] != out[2] and all("mode=menu" in o[1] for o in out), out)
if len(w.getControl(302).items) > 1:
    w.getControl(302).sel = 0
    out.clear()
    w.onClick(302)
    check("clicking a website opens it", out and "mode=browse" in out[-1][1], out)
out.clear()
w.onClick(103)
check("the old Internet Archive button id does nothing now", not out, out)

# back / close
for act in (9, 10, 92):
    out.clear()
    w.onAction(Act(act))
    check("action %d closes the home screen" % act, ("CLOSED",) in out, out)
out.clear()
w.onClick(106)
check("the on-screen Back button closes it", ("CLOSED",) in out, out)

# settings: changing the layout reopens the window
out.clear()
KODI.update(platform=set(), layout="0")
w.onClick(105)
check("settings with the layout changed -> reopen", w.relaunch and ("CLOSED",) in out, (w.relaunch, out))
w2 = new_window(phone=False)
out.clear()
w2.onClick(105)
check("settings without a layout change -> stays open", not w2.relaunch and ("CLOSED",) not in out, out)

# ---------- main(): one home screen at a time ----------
CREATED.clear()
WINDOWS.clear(); WINDOWS[10000] = {}
WINDOWS[13500] = {home.HOME_PROP: "1"}
WINDOWS[10000][home.HOME_PROP] = "13500"
out.clear()
home.main()
check("already open -> brought to the front, no second window",
      ("BUILTIN", "ActivateWindow(13500)") in out and not CREATED, (out, CREATED))

WINDOWS.pop(13500)                                   # that window has since closed
out.clear()
KODI.update(platform={"Android"}, w="2400", h="1080", layout="0", switch_once=True)
home.main()
names = [c.xml for c in CREATED]
check("stale id -> a new home screen opens", bool(CREATED), out)
check("Kodi's trail starts afresh, so Back from a list comes home", ("BUILTIN", "ActivateWindow(Home)") in out, out)
check("phone first, then reopened as TV after the setting changed",
      names == [home.XML_PHONE, home.XML_TV], names)
check("window id forgotten when the home screen closes", home.HOME_PROP not in WINDOWS[10000], WINDOWS[10000])

# ---------- the lists: Back first, then Home ----------
xa.Addon = real_addon
g.ListItem = real_list_item
run("plugin://plugin.video.linkgrabber/?mode=continue")
items = [r for r in out if r[0] == "ITEM"]
labels = [plain(r[1]) for r in items]
check("lists start with Back", labels[:1] == ["‹  Back"], labels[:3])
check("then Home screen", labels[1:2] == ["Home screen"], labels[:3])
check("Home item goes to mode=home", "mode=home" in items[1][3], items[1][3])
rows = run("plugin://plugin.video.linkgrabber/?mode=home")
check("mode=home runs home.py", any(r[0] == "BUILTIN" and r[1].startswith("RunScript(") and r[1].rstrip(")\"").endswith("home.py")
                                    for r in rows), rows)
rows = run("plugin://plugin.video.linkgrabber/?mode=back")
check("mode=back still goes back", ("BUILTIN", "Action(Back)") in rows, rows)
rows = run("plugin://plugin.video.linkgrabber/?mode=menu")
labels = [plain(r[1]) for r in rows if r[0] == "ITEM"]
check("the list menu has no Internet Archive entry", labels and not [l for l in labels if "archive" in l.lower()], labels)
d = sys.modules["default"]
check("no Internet Archive code left in default.py", not [n for n in dir(d) if "archive" in n.lower()],
      [n for n in dir(d) if "archive" in n.lower()])

print()
print("ALL PASSED" if not FAILS else "%d FAILED: %s" % (len(FAILS), ", ".join(FAILS)))
sys.exit(1 if FAILS else 0)
