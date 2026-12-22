# Tests for the Next-episode features: the "Continue / Play next" item and context menus in the
# episode list, the corner box during playback (service.py + nextup.py), and the settings.
# Run from the tests folder with the pretend TV site served on port 8765:
#     cd tests/mocksite && python -m http.server 8765      (in another window)
#     cd tests && python kt/nextup_test.py
import glob
import json
import os
import py_compile
import sys
import time
import types
import urllib.parse
import xml.etree.ElementTree as ET

sys.path.insert(0, "kt")
from fake import *          # noqa: F401,F403  (fake Kodi)
import fake                 # noqa: E402

ADDON_DIR = "C:/Users/hopso/kodi-link-grabber/plugin.video.linkgrabber"
HIST = "C:/Users/hopso/kodi-link-grabber/tests/kt/profile/history.json"
B = "plugin://plugin.video.linkgrabber/"
SITE = "http://127.0.0.1:8765"
SHOW = SITE + "/show/space-patrol/"
EP = lambda s, e: SITE + "/episode/space-patrol/s%02d-e%02d/" % (s, e)   # noqa: E731

xbmc = sys.modules["xbmc"]
xbmcgui = sys.modules["xbmcgui"]
xbmcplugin = sys.modules["xbmcplugin"]
xbmcaddon = sys.modules["xbmcaddon"]

failures = []


def check(what, ok, detail=""):
    print(("  PASS  " if ok else "  FAIL  ") + what + ("" if ok else "   -> %s" % (detail,)))
    if not ok:
        failures.append(what)


# ======================================================================================
# 1. Every file compiles / parses, and the box's XML follows Kodi's rules
# ======================================================================================
print("\n== 1. Files compile and the skin XML is sound")
for path in glob.glob(ADDON_DIR + "/*.py"):
    try:
        py_compile.compile(path, doraise=True)
        check("compiles: " + os.path.basename(path), True)
    except py_compile.PyCompileError as err:
        check("compiles: " + os.path.basename(path), False, err)
for path in glob.glob(ADDON_DIR + "/**/*.xml", recursive=True):
    try:
        ET.parse(path)
        check("XML parses: " + os.path.relpath(path, ADDON_DIR), True)
    except ET.ParseError as err:
        check("XML parses: " + os.path.relpath(path, ADDON_DIR), False, err)

box_xml = ET.parse(ADDON_DIR + "/resources/skins/Default/1080i/linkgrabber-nextup.xml").getroot()
check("box: root is <window>", box_xml.tag == "window")
check("box: focus starts on the Next button (defaultcontrol 3001)", box_xml.findtext("defaultcontrol") == "3001")
check("box: has <zorder> and <coordinates>", box_xml.find("zorder") is not None and box_xml.find("coordinates/left") is not None)
left, top = int(box_xml.findtext("coordinates/left")), int(box_xml.findtext("coordinates/top"))
controls = {c.get("id"): c for c in box_xml.iter("control") if c.get("id")}
check("box: has controls 3001 (Next), 3002 (Dismiss), 3003 (bar)", {"3001", "3002", "3003"} <= set(controls))
for cid in ("3001", "3002"):
    c = controls[cid]
    check("box: button %s is a button" % cid, c.get("type") == "button")
    check("box: button %s is at least 90px tall (touch)" % cid, int(c.findtext("height")) >= 90, c.findtext("height"))
    check("box: button %s has onleft/onright/onup/ondown" % cid,
          all(c.find(t) is not None for t in ("onleft", "onright", "onup", "ondown")))
    right = left + int(c.findtext("left")) + int(c.findtext("width"))
    bottom = top + int(c.findtext("top")) + int(c.findtext("height"))
    check("box: button %s fits on a 1920x1080 screen" % cid, right <= 1920 and bottom <= 1080, (right, bottom))
check("box: the bar is a progress control", controls["3003"].get("type") == "progress")
known = {"control", "left", "top", "width", "height", "texture", "font", "textcolor", "focusedcolor", "align",
         "aligny", "label", "onleft", "onright", "onup", "ondown", "texturefocus", "texturenofocus", "texturebg",
         "midtexture", "visible", "animation", "effect", "aspectratio", "fadetime", "scroll", "pulseonselect"}
used = {el.tag for c in box_xml.iter("control") for el in c.iter()}
check("box: only standard Kodi control tags are used", used <= known, used - known)
media = {os.path.basename(p) for p in glob.glob(ADDON_DIR + "/resources/skins/Default/media/*")}
textures = {el.text for el in box_xml.iter() if el.tag.startswith("texture") or el.tag.endswith("texture")}
textures |= {el.get("fallback") for el in box_xml.iter() if el.get("fallback")}
missing = {t for t in textures if t and not t.startswith("$") and t not in media}
check("box: every picture it uses exists in resources/skins/Default/media", not missing, missing)
ESTUARY = "C:/Program Files/WindowsApps/XBMCFoundation.Kodi_21.2.500.0_x64__4n2hpmxwrvr6p/addons/skin.estuary"
fonts = {el.text for el in box_xml.iter("font")}
try:
    estuary_fonts = {f.findtext("name") for f in ET.parse(ESTUARY + "/xml/Font.xml").getroot().iter("font")}
    check("box: every font exists in Kodi's Estuary skin", fonts <= estuary_fonts, fonts - estuary_fonts)
except OSError:
    print("  (skipped the font check: Estuary's Font.xml isn't readable here)")


def glyphs(font_path):
    """The characters a TrueType font can draw (from its cmap table)."""
    import struct
    data = open(font_path, "rb").read()
    tables = {}
    for i in range(struct.unpack(">H", data[4:6])[0]):
        tag, _, off, ln = struct.unpack(">4sIII", data[12 + 16 * i:28 + 16 * i])
        tables[tag.decode()] = (off, ln)
    off, ln = tables["cmap"]
    cm, cps = data[off:off + ln], set()
    for i in range(struct.unpack(">H", cm[2:4])[0]):
        _, _, so = struct.unpack(">HHI", cm[4 + 8 * i:12 + 8 * i])
        fmt = struct.unpack(">H", cm[so:so + 2])[0]
        if fmt == 4:
            seg2 = struct.unpack(">H", cm[so + 6:so + 8])[0]
            ends = struct.unpack(">%dH" % (seg2 // 2), cm[so + 14:so + 14 + seg2])
            starts = struct.unpack(">%dH" % (seg2 // 2), cm[so + 16 + seg2:so + 16 + 2 * seg2])
            for s, e in zip(starts, ends):
                cps.update(range(s, e + 1))
        elif fmt == 12:
            for j in range(struct.unpack(">I", cm[so + 12:so + 16])[0]):
                s, e, _ = struct.unpack(">III", cm[so + 16 + 12 * j:so + 28 + 12 * j])
                cps.update(range(s, e + 1))
    return cps


try:
    drawable = glyphs(ESTUARY + "/fonts/NotoSans-Regular.ttf")
    import nextup as _nu
    words = "".join(v for v in vars(_nu).values() if isinstance(v, str))
    words += open(ADDON_DIR + "/nextup.py", encoding="utf-8").read()
    odd = {ch for ch in words if ord(ch) > 127 and ord(ch) not in drawable}
    check("box: every symbol in its text exists in Estuary's font", not odd, odd)
except OSError:
    print("  (skipped the symbol check: Estuary's font isn't readable here)")

sx = ET.parse(ADDON_DIR + "/resources/settings.xml").getroot()
opts = {s.get("id"): s for s in sx.iter("setting") if s.get("id")}
check("settings: nextup_button (on), nextup_seconds (40), autoplay_next (on), countdown_seconds (10)",
      opts.get("nextup_button") is not None and opts["nextup_button"].get("default") == "true"
      and opts["nextup_seconds"].get("default") == "40" and opts["autoplay_next"].get("default") == "true"
      and opts["countdown_seconds"].get("default") == "10")
check("settings: they are in the Options category",
      all(n in {s.get("id") for s in sx.find("category[@label='Options']").iter("setting")}
          for n in ("nextup_button", "nextup_seconds", "autoplay_next", "countdown_seconds")))


# ======================================================================================
# 2. The episode list: "Continue / Play next" at the top, and the long-press menu
# ======================================================================================
print("\n== 2. Episode list")


class MenuItem(fake.LI):
    def __init__(s, label="", path=""):
        super().__init__(label, path)
        s.menu, s.props = [], {}

    def addContextMenuItems(s, items):
        s.menu = list(items)

    def setProperty(s, k, v):
        s.props[k] = v


xbmcgui.ListItem = MenuItem
xbmcplugin.addDirectoryItem = lambda h, u, i, isFolder: fake.out.append(
    ("ITEM", i.label, "folder" if isFolder else "play", u, i.menu))
q = lambda u: dict(urllib.parse.parse_qsl(urllib.parse.urlparse(u).query))   # noqa: E731
items = lambda r: [x for x in r if x[0] == "ITEM"]                           # noqa: E731
season1 = B + "?" + urllib.parse.urlencode({"mode": "episodes", "url": SHOW, "show": "Space Patrol", "season": 1})
seasons = B + "?" + urllib.parse.urlencode({"mode": "episodes", "url": SHOW, "show": "Space Patrol"})


def write_history(entries):
    with open(HIST, "w", encoding="utf-8") as f:
        json.dump(entries, f)


def shortcut(rows):
    """The '► Continue / ► Play next' item, if there is one (it comes right after the top buttons)."""
    found = [x for x in items(rows) if "Continue:" in plain(x[1]) or "Play next:" in plain(x[1])]
    return found[0] if found else None


def episode(rows, tag):
    return [x for x in items(rows) if plain(x[1]).startswith(tag)][0]


saved_history = open(HIST, encoding="utf-8").read() if os.path.exists(HIST) else None
try:
    now = time.time()
    write_history({})
    r = fake.run(season1)
    check("nothing watched yet: no Continue/Play next item", shortcut(r) is None, [plain(x[1]) for x in items(r)])

    write_history({EP(1, 1): {"title": "Space Patrol S01E01", "pos": 0, "total": 1500, "done": True, "updated": now - 300},
                   EP(1, 2): {"title": "Space Patrol S01E02", "pos": 0, "total": 1500, "done": True, "updated": now - 100}})
    r = fake.run(season1)
    sc = shortcut(r)
    check("after finishing S01E02: '► Play next: S01E03' is shown", sc and "Play next: S01E03" in plain(sc[1]), sc)
    labels = [plain(x[1]) for x in items(r)]
    check("...and it comes before the episodes", sc and labels.index(plain(sc[1])) < labels.index(
        [l for l in labels if l.startswith("1x01")][0]), labels)
    check("...and it plays episode 3 (playable, not a folder)", sc and sc[2] == "play" and q(sc[3])["url"] == EP(1, 3), sc)
    check("...and the episode after that is known (for its own Next button)",
          sc and q(sc[3]).get("next_title", "").startswith("Space Patrol S02E01"), sc and q(sc[3]))

    r = fake.run(seasons)
    sc = shortcut(r)
    check("the season chooser shows the Play next item too", sc and "Play next: S01E03" in plain(sc[1]),
          [plain(x[1]) for x in items(r)])

    hist = json.load(open(HIST, encoding="utf-8"))
    hist[EP(1, 3)] = {"title": "Space Patrol S01E03", "pos": 754, "total": 1500, "done": False, "updated": now}
    write_history(hist)
    r = fake.run(season1)
    sc = shortcut(r)
    check("S01E03 half watched: '► Continue: S01E03 ... from 12:34'",
          sc and "Continue: S01E03" in plain(sc[1]) and "12:34" in plain(sc[1]), sc and plain(sc[1]))
    check("...with 'Play from beginning' in its menu", sc and any(m[0] == "Play from beginning" for m in sc[4]), sc)

    ep1, ep2, ep3 = episode(r, "1x01"), episode(r, "1x02"), episode(r, "1x03")
    menu = lambda row: {m[0]: m[1] for m in row[4]}                          # noqa: E731
    check("1x01 menu: Play next episode -> S01E02", "PlayMedia(" in menu(ep1).get("Play next episode", "")
          and q(menu(ep1)["Play next episode"][10:-1])["url"] == EP(1, 2), menu(ep1))
    check("1x01 menu: no 'Play previous episode' (it's the first)", "Play previous episode" not in menu(ep1))
    check("1x03 menu: Play previous episode -> S01E02",
          q(menu(ep3).get("Play previous episode", "PlayMedia(x)")[10:-1]).get("url") == EP(1, 2), menu(ep3))
    check("1x03 menu: Play next episode -> S02E01 (across the season)",
          q(menu(ep3).get("Play next episode", "PlayMedia(x)")[10:-1]).get("url") == EP(2, 1), menu(ep3))
    check("1x02 (finished) menu: 'Mark as unwatched' but not 'Mark as watched'",
          "Mark as unwatched (Link Grabber)" in menu(ep2) and "Mark as watched (Link Grabber)" not in menu(ep2), menu(ep2))
    check("1x03 (half watched) menu: both 'Mark as watched' and 'Mark as unwatched'",
          "Mark as watched (Link Grabber)" in menu(ep3) and "Mark as unwatched (Link Grabber)" in menu(ep3), menu(ep3))
    check("episode menus keep 'Show links on this page'", "Show links on this page" in menu(ep1), menu(ep1))

    # Continue skips the "Resume from / Play from the start" question and starts at 12:34.
    fake.STATE["props"].clear()
    r = fake.run(sc[3])
    msg = json.loads(fake.STATE["props"].get("LinkGrabber.now", "{}"))
    check("clicking Continue plays S01E03 without asking", any(x[0] == "PLAYS" for x in r) and not any(x[0] == "ASK" for x in r), r)
    check("...starting at 12:34", msg.get("offset") == 754, msg.get("offset"))
    check("...and the helper is told the next episode", msg.get("next_title", "").startswith("Space Patrol S02E01")
          and "mode=nextep" in msg.get("next", ""), msg)
    check("...and 'resume=1' isn't kept in the address saved for Continue watching", "resume=1" not in msg.get("replay", "x"), msg.get("replay"))
    fake.STATE["props"].clear()

    # Mark as watched / unwatched
    r = fake.run(menu(ep3)["Mark as watched (Link Grabber)"][10:-1])
    entry = json.load(open(HIST, encoding="utf-8")).get(EP(1, 3), {})
    check("Mark as watched: S01E03 is now finished", entry.get("done") is True and entry.get("pos") == 0, entry)
    check("...and the list refreshes", ("BUILTIN", "Container.Refresh") in r, r)
    r = fake.run(season1)
    sc = shortcut(r)
    check("...so the top item moves on to '► Play next: S02E01'", sc and "Play next: S02E01" in plain(sc[1]), sc and plain(sc[1]))
    r = fake.run(menu(ep3)["Mark as unwatched (Link Grabber)"][10:-1])
    check("Mark as unwatched: S01E03 is forgotten", EP(1, 3) not in json.load(open(HIST, encoding="utf-8")))

    hist = json.load(open(HIST, encoding="utf-8"))
    hist[EP(2, 2)] = {"title": "Space Patrol S02E02", "pos": 0, "total": 1500, "done": True, "updated": now + 50}
    write_history(hist)
    r = fake.run(season1)
    check("the last episode was finished: no Play next item", shortcut(r) is None, shortcut(r))

    # The next episode of the next episode keeps its name (shown on the box).
    fake.STATE["props"].clear()
    r = fake.run(B + "?" + urllib.parse.urlencode({"mode": "nextep", "showpage": SHOW, "show": "Space Patrol",
                                                   "se": "1,1", "ref": SHOW}))
    msg = json.loads(fake.STATE["props"].get("LinkGrabber.now", "{}"))
    check("mode=nextep after S01E01 plays S01E02", msg.get("key") == EP(1, 2), msg.get("key"))
    check("...and its 'up next' title is S01E03", msg.get("next_title", "").startswith("Space Patrol S01E03"), msg.get("next_title"))

finally:
    if saved_history is None:
        if os.path.exists(HIST):
            os.remove(HIST)
    else:
        with open(HIST, "w", encoding="utf-8") as f:
            f.write(saved_history)
    fake.STATE["props"].clear()


# ======================================================================================
# 3. The background helper during playback (a pretend player whose clock moves on)
# ======================================================================================
print("\n== 3. The Next-episode box during playback")


class Sim:
    clock = 1.7e9         # seconds, like time.time()
    events = []           # (when, what) - when(player) -> bool
    fullscreen = True
    osd = False           # Kodi's player menu is on screen
    paused = False
    modal = False         # a question / settings window is on screen
    fading = 0.0          # until when the countdown window is still closing
    fade = 0.7            # how long that takes
    settings = {}


class SimPlayer:
    def __init__(s, *a, **k):
        s.file, s.pos, s.total, s.played = None, 0.0, 0.0, []

    def start(s, total, pos, notice=True):
        s.file, s.total, s.pos, s.played = "http://x/video.mp4", float(total), float(pos), []
        if notice:
            s.onAVStarted()                 # Kodi tells the helper a video has started

    def isPlaying(s):
        return s.file is not None

    def isPlayingVideo(s):
        return s.file is not None

    def getTime(s):
        return s.pos

    def getTotalTime(s):
        return s.total

    def getPlayingFile(s):
        if s.file is None:
            raise RuntimeError("nothing playing")
        return s.file

    def play(s, url, item=None):
        raise AssertionError("player.play() of an add-on link froze Kodi on an iPhone: use PlayMedia")

    def stop(s):
        s.file = None
        if hasattr(s, "onPlayBackStopped"):
            s.onPlayBackStopped()

    def seekTime(s, t):
        s.pos = t

    def showSubtitles(s, on):
        pass


class SimMonitor:
    def abortRequested(s):
        return False

    def waitForAbort(s, t=0):
        Sim.clock += t
        if Sim.clock > 1.7e9 + 50000:
            raise RuntimeError("the helper never finished")
        p = service.player
        if p.file is not None:
            p.pos = min(p.total, p.pos + (0 if Sim.paused else t))
            if p.pos >= p.total:            # the video reached its end by itself
                p.file = None
                p.onPlayBackEnded()
        for event in list(Sim.events):
            when, what = event
            if when(p):
                Sim.events.remove(event)
                what(p)
        return False


class SimAddon:
    def getSetting(s, k):
        return str(Sim.settings.get(k, ""))

    def getSettingBool(s, k):
        if k not in Sim.settings:
            raise RuntimeError("unknown setting")
        return bool(Sim.settings[k])

    def getAddonInfo(s, k):
        return ADDON_DIR


xbmc.Player, xbmc.Monitor = SimPlayer, SimMonitor


def condition(cond):
    if cond.startswith("System.Platform."):
        return False
    if cond == "Window.IsVisible(videoosd)":
        return Sim.osd
    if cond.startswith("Player.Paused"):
        return Sim.paused
    if cond == "System.HasActiveModalDialog":
        return Sim.modal
    if cond == "Window.IsVisible(progressdialog)":
        return Sim.clock < Sim.fading
    return Sim.fullscreen and not Sim.osd


def play_media(command, *a):
    """Kodi's PlayMedia(link,noresume): the current video makes way for the next one."""
    fake.out.append(("BUILTIN", command))
    if command.startswith("PlayMedia("):
        if condition("Window.IsVisible(progressdialog)"):
            raise AssertionError("a video started while the countdown window was closing: that freezes an iPhone")
        link, how = command[len("PlayMedia("):-1].rsplit(",", 1)
        service.player.played.append((link, how))
        service.player.file = None


xbmc.getCondVisibility = condition
xbmc.executebuiltin = play_media
xbmcaddon.Addon = lambda *a, **k: SimAddon()
xbmcgui.ListItem = fake.LI

BOXES, TEXTS = [], []
real_set = fake.WindowXMLDialog.setProperty


def logging_set(self, k, v):
    if k == "nextup.countdown":
        TEXTS.append(v)
    real_set(self, k, v)


fake.WindowXMLDialog.setProperty = logging_set
real_show = fake.WindowXMLDialog.show
fake.WindowXMLDialog.show = lambda self: (BOXES.append(self), real_show(self))[1]

import service              # noqa: E402  (after the pretend player is in place)
service.time = types.SimpleNamespace(time=lambda: Sim.clock)
NEXT = B + "?mode=nextep&showpage=x&se=1,3"
INFO = {"key": "test-episode", "title": "Space Patrol S01E03", "next": NEXT, "next_title": "Space Patrol S02E01 · Return",
        "replay": "", "page": "", "image": "", "offset": 0}


def playback(total=600, start=500, settings=None, events=(), info=None, fullscreen=True):
    """Plays a pretend episode from `start` seconds and lets the helper follow it to the end."""
    Sim.settings = dict({"nextup_button": True, "nextup_seconds": 40, "autoplay_next": True,
                         "countdown_seconds": 10, "skip_buttons": False}, **(settings or {}))
    Sim.events, Sim.fullscreen, Sim.osd = list(events), fullscreen, False
    BOXES.clear(), TEXTS.clear(), fake.out.clear()
    fake.STATE["props"].clear()
    sent = Sim.clock                        # the add-on asks for the video...
    Sim.clock += 0.3
    service.player.start(total, start)      # ...and it has already started when the helper looks
    service.follow(dict(info or INFO, sent=sent))
    entry = json.load(open(HIST, encoding="utf-8")).get("test-episode", {}) if os.path.exists(HIST) else {}
    return service.player.played, entry


def at(seconds):
    return lambda p: p.pos >= seconds


def after_end(seconds):
    t0 = {}
    return lambda p: p.file is None and (t0.setdefault("t", Sim.clock) + seconds <= Sim.clock)


def box(n=-1):
    return BOXES[n] if BOXES else None


saved_history = open(HIST, encoding="utf-8").read() if os.path.exists(HIST) else None
try:
    # a) appears at the right moment, counts down, then starts the next episode by itself
    shown_at = {}
    played, entry = playback(events=[(lambda p: BOXES and "t" not in shown_at,
                                      lambda p: shown_at.setdefault("t", p.pos))])
    check("box appears 40 s before the end (at 9:20 of 10:00)", 559 <= shown_at.get("t", 0) <= 561, shown_at)
    check("...shown with show() - the video keeps playing (never doModal)",
          ("WINDOW", "show", "linkgrabber-nextup.xml") in fake.out and not any(x[:2] == ("WINDOW", "modal") for x in fake.out))
    check("...its button says 'Next episode' and names the episode",
          box() and box().props.get("nextup.button") == "Next episode"
          and box().props.get("nextup.title") == "Space Patrol S02E01 · Return", box() and box().props)
    check("...it counts down 'Starts in 40 seconds' ... 'Starts in 1 second'",
          "Starts in 40 seconds" in TEXTS and "Starts in 1 second" in TEXTS, TEXTS[:3] + TEXTS[-3:])
    check("...the bar fills up", box() and box().percent.get(3003, 0) > 95, box() and box().percent)
    check("...then the next episode starts by itself", played == [(NEXT, "noresume")], played)
    check("...the box is closed", box() and not box().visible)
    check("...and the episode is saved as finished", entry.get("done") is True and entry.get("pos") == 0, entry)

    # b) pressing Next episode
    played, entry = playback(events=[(at(570), lambda p: box().onClick(3001))])
    check("pressing Next episode (at 9:30) plays the next one straight away", played == [(NEXT, "noresume")]
          and service.player.pos < 572, (played, service.player.pos))
    check("...and the episode is saved as finished", entry.get("done") is True, entry)

    # Next pressed when the box shows early (long lead setting, 85% of the way through) still counts as finished
    played, entry = playback(total=1200, start=990, settings={"nextup_seconds": 180},
                             events=[(at(1025), lambda p: box().onClick(3001))])
    check("Next pressed at 85% still marks the episode finished", entry.get("done") is True and played, entry)

    # c) Dismiss
    played, entry = playback(events=[(at(565), lambda p: box().onClick(3002))])
    check("Dismiss closes the box", len(BOXES) == 1 and not box().visible)
    check("...and nothing starts by itself at the end", played == [], played)
    check("...the episode still counts as finished", entry.get("done") is True, entry)

    # d) Back on the remote = Dismiss; Skip-next on the remote = Next
    played, entry = playback(events=[(at(565), lambda p: box().onAction(xbmcgui.Action(92)))])
    check("Back closes the box and nothing autoplays", not box().visible and played == [], played)
    played, entry = playback(events=[(at(565), lambda p: box().onAction(xbmcgui.Action(14)))])
    check("the remote's Skip-next button plays the next episode while the box is up", played and played[0][0] == NEXT, played)

    # e) Stop pressed from a phone remote app while the box is up: closes, no autoplay
    played, entry = playback(events=[(at(570), lambda p: p.stop())])
    check("playback stopped while the box is up: box closes, nothing starts", not box().visible and played == [], played)

    # f) rewinding hides the box; it comes back near the end again
    played, entry = playback(events=[(at(565), lambda p: p.seekTime(300))], start=500)
    check("going back to earlier in the episode hides the box, and it returns near the end",
          len(BOXES) == 2 and not BOXES[0].visible, len(BOXES))

    # g) "Show Next episode button" off -> no box while playing; a countdown after the end instead
    played, entry = playback(settings={"nextup_button": False})
    shown_while_playing = [b for b in BOXES if b.props.get("nextup.button") == "Next episode"]
    check("button setting off: no box during the episode", not shown_while_playing, len(BOXES))
    check("...a countdown box after the end ('Play now' / 'Cancel', from 10 s)",
          box() and box().props.get("nextup.button") == "Play now" and box().props.get("nextup.dismiss") == "Cancel"
          and "Starts in 10 seconds" in TEXTS, (box() and box().props, TEXTS[:2]))
    check("...then the next episode plays", played == [(NEXT, "noresume")], played)

    # h) countdown seconds setting is used
    played, entry = playback(settings={"nextup_button": False, "countdown_seconds": 5})
    check("countdown setting 5: counts from 5", "Starts in 5 seconds" in TEXTS and "Starts in 10 seconds" not in TEXTS, TEXTS[:2])

    # i) Cancel on the countdown
    played, entry = playback(settings={"nextup_button": False}, events=[(after_end(3), lambda p: box().onClick(3002))])
    check("Cancel on the end countdown: nothing plays", played == [] and not box().visible, played)

    # j) autoplay off: box still offers the button, but nothing starts by itself
    played, entry = playback(settings={"autoplay_next": False})
    check("autoplay off: the box still appears", len(BOXES) == 1)
    check("...without a countdown ('This episode ends in ...', no bar)",
          any(t.startswith("This episode ends in") for t in TEXTS) and not box().props.get("nextup.timer"), TEXTS[:2])
    check("...and nothing starts at the end", played == [], played)

    played, entry = playback(settings={"autoplay_next": False, "nextup_button": False})
    check("both off: no box at all, nothing plays", BOXES == [] and played == [], (len(BOXES), played))

    # k) not in full-screen (browsing the menus while it plays): no box; countdown after the end
    played, entry = playback(fullscreen=False)
    check("not full-screen: no box during the episode",
          not [b for b in BOXES if b.props.get("nextup.button") == "Next episode"], len(BOXES))
    check("...the countdown after the end still starts the next one", played == [(NEXT, "noresume")], played)

    # l) stopped at 95% before the box appeared (credits): the countdown offers the next one
    played, entry = playback(total=2000, start=1880, events=[(at(1900), lambda p: p.stop())])
    check("stopped during the credits (95%) before the box: countdown, then next", BOXES and
          box().props.get("nextup.button") == "Play now" and played and played[0][0] == NEXT, played)

    # m) stopped half way: nothing
    played, entry = playback(total=2000, start=900, events=[(at(1000), lambda p: p.stop())])
    check("stopped half way: no box, nothing plays, place saved", BOXES == [] and played == []
          and abs(entry.get("pos", 0) - 1000) < 2 and not entry.get("done"), entry)

    # n) last episode (no next): no box
    played, entry = playback(info=dict(INFO, next="", next_title=""))
    check("last episode: no box, nothing plays", BOXES == [] and played == [], (len(BOXES), played))

    # o) the remembered spot is still saved every 10 seconds while the box is up
    played, entry = playback(total=600, start=500, events=[(at(585), lambda p: p.stop())],
                             settings={"autoplay_next": False})
    check("progress is saved normally (finished at 97%)", entry.get("done") is True, entry)

    # q) after "Next episode", Kodi keeps the old video going while the add-on looks for the new one:
    #    the helper must wait for the new video instead of taking the old one for it
    Sim.settings = {"nextup_button": True, "nextup_seconds": 40, "autoplay_next": True, "countdown_seconds": 10}
    BOXES.clear()
    p = service.player
    p.start(600, 570)
    p.file = "http://x/old-episode.mp4"
    Sim.clock += 600                        # (the old episode started long ago)
    t0 = Sim.clock

    def switch(p):
        p.file, p.pos, p.total = "http://x/new-episode.mp4", 0.0, 1500.0
        p.onAVStarted()

    Sim.events = [(lambda p: Sim.clock >= t0 + 3, switch),
                  (lambda p: p.file == "http://x/new-episode.mp4" and p.pos >= 100, lambda p: p.stop())]
    service.follow(dict(INFO, key="new-episode", title="Space Patrol S02E01", sent=t0))
    saved = json.load(open(HIST, encoding="utf-8")).get("new-episode", {})
    check("after Next, the helper follows the NEW video (not the old one still playing)",
          abs(saved.get("pos", 0) - 100) < 2 and saved.get("total") == 1500 and not saved.get("done"), saved)

    # r) Kodi's "video started" notice is late: a video that has only just begun still counts as the new one
    BOXES.clear()
    t0 = Sim.clock
    Sim.clock += 0.5
    p.start(1500, 0, notice=False)
    Sim.events = [(lambda p: p.pos >= 50, lambda p: p.stop())]
    service.follow(dict(INFO, key="late-notice", title="Space Patrol S02E02", sent=t0))
    saved = json.load(open(HIST, encoding="utf-8")).get("late-notice", {})
    check("a just-started video is followed even if Kodi's start notice is late", abs(saved.get("pos", 0) - 50) < 2, saved)

    # t) a tap beside the box opens Kodi's menu; the box makes way for it and then comes back
    real_builtin, asked = xbmc.executebuiltin, []

    def builtin(command, *a):
        asked.append(command)
        if command == "ActivateWindow(videoosd)":
            Sim.osd = True
        else:
            real_builtin(command)

    xbmc.executebuiltin = builtin
    seen = {}
    played, entry = playback(events=[
        (at(565), lambda p: box().onClick(3000)),
        (at(570), lambda p: seen.update(menu=Sim.osd, up=any(b.visible for b in BOXES), shown=len(BOXES))),
        (at(575), lambda p: setattr(Sim, "osd", False)),
        (at(580), lambda p: seen.update(back=len(BOXES) == 2 and BOXES[1].visible))])
    xbmc.executebuiltin = real_builtin
    check("a tap beside the box opens the player's menu, with the box out of the way",
          seen.get("menu") and not seen.get("up") and seen.get("shown") == 1, (seen, asked))
    check("...and it comes back when the menu closes", seen.get("back") and len(played) == 1, (seen, played))

    # t1) the episode ends while the menu is open: Kodi's own countdown window is used. Starting the next video
    # before that window had finished closing froze Kodi on a real iPhone (play_media above checks for it).
    class Countdown(fake.DP):
        def close(s):
            Sim.fading = Sim.clock + Sim.fade

    real_dp, xbmcgui.DialogProgress = xbmcgui.DialogProgress, Countdown
    for label, fade, expected in (("waits for the countdown window to close, then plays", 0.7, [(NEXT, "noresume")]),
                                  ("...a slow one too", 3.0, [(NEXT, "noresume")]),
                                  ("...and starts nothing if it never closes", 1e6, [])):
        Sim.modal, Sim.fade = True, fade
        played, entry = playback(settings={"nextup_button": False})
        check("menu open at the end: " + label, played == expected and BOXES == [], (played, len(BOXES)))
        Sim.modal, Sim.fading = False, 0.0
    xbmcgui.DialogProgress = real_dp

    # t1b) out with the back arrow during the credits: the person has had enough, so nothing is offered
    class Arrow:
        buttons, owed, failed, left = [], 0, False, False
        def attach(s): return True
        def poll(s): pass
        def detach(s): pass
        def forget(s): pass

    def press(p):
        arrow.left = True
        p.stop()

    real_add_buttons = service.add_skip_buttons
    for pressed in (False, True):
        arrow = Arrow()
        service.add_skip_buttons = lambda step: arrow
        played, entry = playback(total=2000, start=1880, settings={"skip_buttons": True},
                                 events=[(at(1900), press if pressed else (lambda p: p.stop()))])
        check("the arrow during the credits: nothing else is offered" if pressed else "Stop there still offers the next one",
              (played == [] and BOXES == []) if pressed else len(played) == 1, (played, len(BOXES)))
    service.add_skip_buttons = real_add_buttons

    # t2) Dismiss is final, even if the menu opens right after it, or the episode ends that very moment
    played, entry = playback(events=[(at(565), lambda p: (box().onClick(3002), setattr(Sim, "osd", True))),
                                     (at(575), lambda p: setattr(Sim, "osd", False))])
    check("Dismiss holds even if the menu opens straight after it", len(BOXES) == 1 and not played, (len(BOXES), played))
    played, entry = playback(events=[(at(590), lambda p: (box().onClick(3002), setattr(p, "file", None), p.onPlayBackEnded()))])
    check("Dismiss just as the video ends still means no", not played, played)

    # u) the old video is paused while the new one is found: it mustn't be mistaken for the new one
    t0 = Sim.clock
    p.start(1500, 0)
    p.pos, p.started_at, Sim.paused = 2.0, t0 - 5, True
    Sim.events = [(lambda p: Sim.clock >= t0 + 6, lambda p: (setattr(Sim, "paused", False),
                   setattr(p, "file", "http://x/third.mp4"), setattr(p, "pos", 0.0), setattr(p, "total", 800.0), p.onAVStarted())),
                  (lambda p: p.file == "http://x/third.mp4" and p.pos >= 40, lambda p: p.stop())]
    service.follow(dict(INFO, key="third", title="Third", sent=t0))
    saved = json.load(open(HIST, encoding="utf-8")).get("third", {})
    check("a paused video isn't mistaken for the new one", saved.get("total") == 800, saved)
    t0 = Sim.clock                          # the same, but it carries on for a moment first
    p.start(1500, 0)
    p.pos, p.started_at, Sim.paused = 2.0, t0 - 5, True
    Sim.events = [(lambda p: Sim.clock >= t0 + 3, lambda p: setattr(Sim, "paused", False)),
                  (lambda p: Sim.clock >= t0 + 6, lambda p: (setattr(p, "file", "http://x/fourth.mp4"), setattr(p, "pos", 0.0),
                                                             setattr(p, "total", 700.0), p.onAVStarted())),
                  (lambda p: p.file == "http://x/fourth.mp4" and p.pos >= 40, lambda p: p.stop())]
    service.follow(dict(INFO, key="fourth", title="Fourth", sent=t0))
    saved = json.load(open(HIST, encoding="utf-8")).get("fourth", {})
    check("...nor when it carries on for a moment first", saved.get("total") == 700, saved)

    # s) another video is chosen one second into this one: the helper must wait for the new one
    t0 = Sim.clock + 1.0
    p.start(1500, 0)
    p.pos, Sim.clock = 1.0, t0 + 0.3
    Sim.events = [(lambda p: Sim.clock >= t0 + 4, lambda p: (setattr(p, "file", "http://x/second.mp4"), setattr(p, "pos", 0.0),
                                                             setattr(p, "total", 900.0), p.onAVStarted())),
                  (lambda p: p.file == "http://x/second.mp4" and p.pos >= 40, lambda p: p.stop())]
    service.follow(dict(INFO, key="second", title="Second", sent=t0))
    saved = json.load(open(HIST, encoding="utf-8")).get("second", {})
    check("a video chosen one second into another isn't mistaken for it", saved.get("total") == 900, saved)

    # p) the history file is busy for a moment (Windows): the helper tries again instead of crashing
    real_update, calls = service.lghistory.update, {"n": 0}

    def busy_twice(*a, **k):
        calls["n"] += 1
        if calls["n"] <= 2:
            raise PermissionError("[WinError 5] Access is denied")
        return real_update(*a, **k)

    service.lghistory.update = busy_twice
    try:
        played, entry = playback()
        check("history file busy for a moment: saved anyway, next episode still plays",
              entry.get("done") is True and played and played[0][0] == NEXT, (entry, played))
        service.lghistory.update = lambda *a, **k: (_ for _ in ()).throw(PermissionError("always busy"))
        played, entry = playback()
        check("history file never free: the helper carries on (box closed, next episode plays)",
              played and played[0][0] == NEXT and all(not b.visible for b in BOXES), played)
    finally:
        service.lghistory.update = real_update
    # s) Kodi's own player menu is left alone
    played, entry = playback(total=1500, start=100, events=[
        (at(110), lambda p: setattr(Sim, "osd", True)), (at(130), lambda p: p.stop())])
    check("opening the player menu during playback opens no Link Grabber window",
          Sim.osd and not BOXES and not any(x[0] == "WINDOW" for x in fake.out), (BOXES, fake.out))
finally:
    if saved_history is None:
        if os.path.exists(HIST):
            os.remove(HIST)
    else:
        with open(HIST, "w", encoding="utf-8") as f:
            f.write(saved_history)

print("\n%s" % ("ALL PASSED" if not failures else "%d FAILED: %s" % (len(failures), failures)))
sys.exit(1 if failures else 0)
