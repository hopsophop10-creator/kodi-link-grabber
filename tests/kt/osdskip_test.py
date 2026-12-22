"""The player menu's back / pause / forward buttons, with a pretend Kodi:  python tests/kt/osdskip_test.py"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fake            # noqa: F401
import xbmcgui
import osdskip
failures = []


def check(what, ok, detail=""):
    print("%s  %s%s" % ("PASS" if ok else "FAIL", what, "" if ok else "  -> %s" % (detail,)))
    if not ok:
        failures.append(what)


class Control:
    def __init__(self, *a, **k): self.on, self.at, self.size, self.look = False, a[:2], a[2:4], k
    def getId(self): return id(self)
    def isSelected(self): os._exit(3)    # crashes real Kodi if it has rebuilt its menu: must never be used
    def setPosition(self, x, y): self.at = (x, y)
    def setRadioDimension(self, *a): pass
    def setVisibleCondition(self, *a): pass


class Menu:
    inside, broken = [], False
    def __init__(self, wid): self.wid = wid
    def addControls(self, controls):
        if Menu.broken:
            raise RuntimeError("no")
        Menu.inside += controls
    def removeControls(self, controls): [Menu.inside.remove(c) for c in controls]
    def removeControl(self, control): Menu.inside.remove(control)


class Player:
    def __init__(self): self.now, self.total, self.pauses, self.stopped = 50.0, 1000.0, 0, False
    def getTime(self):
        if self.stopped:
            raise RuntimeError("Kodi is not playing any media file")
        return self.now
    def getTotalTime(self): return self.total
    def pause(self): self.pauses += 1


IOS = [False]
TOUCH = [False]          # the skin's touch mode is on
PANEL = [False]          # another panel (subtitles, sound...) is open on top


def label(name):
    number = int(name[len("Control.GetLabel("):-1])
    return "".join("10 (*)" if c.on else "10 ( )" for c in Menu.inside if c.getId() == number and not PANEL[0])


sys.modules["xbmc"].getInfoLabel = label
sys.modules["xbmc"].getCondVisibility = lambda condition: (IOS[0] if "IOS" in condition else TOUCH[0]
                                                      if "touchmode" in condition else not PANEL[0])
SENT = []
sys.modules["xbmc"].executebuiltin = lambda command, *a: SENT.append(command)


def settle():
    """Kodi gets round to the skips it was asked for, one at a time, until there are none left."""
    count = 0
    time.sleep(osdskip.TOGETHER)
    skip.poll()
    while SENT:
        command, = SENT                  # more than one at once wouldn't add up
        SENT.clear()
        player.now += int(command[5:-1])
        count += 1
        time.sleep(osdskip.TOGETHER)
        skip.poll()
    return count


xbmcgui.ControlRadioButton = xbmcgui.ControlImage = Control
xbmcgui.Window = Menu
SCREEN = [1600, 720]
xbmcgui.getScreenWidth, xbmcgui.getScreenHeight = (lambda: SCREEN[0]), (lambda: SCREEN[1])
osdskip.layout_size = lambda screen: (2338, 1080) if screen[0] > screen[1] * 2 else (1920, 1440)
player = Player()
skip = osdskip.SkipButtons(player, "C:/addon", 10)


def tap(i, times=1):
    for _ in range(times):
        skip.buttons[i][0].on = not skip.buttons[i][0].on
        skip.poll()
        time.sleep(0.03)


def later():
    time.sleep(osdskip.TOGETHER)
    skip.poll()


skip.poll()
check("polling before the menu has opened does nothing", not SENT and not Menu.inside)
check("buttons go into Kodi's menu", skip.attach() and len(Menu.inside) == 6, Menu.inside)
back, play, forward = [c.at[0] + 100 for c, _ in skip.buttons[:3]]
check("pause is dead centre, the others the same distance away", play == 1169 and play - back == forward - play, (back, play, forward))
tap(2, 5)
check("five quick taps on +10 are +50, in one skip", settle() == 1 and player.now == 100.0, player.now)
tap(0); settle()
check("-10 straight afterwards starts from the new place", player.now == 90.0, player.now)
tap(1)
check("the middle one pauses", player.pauses == 1)
player.now, skip.sent = 3.0, None
tap(0); settle()
check("never before the start", player.now == 0.0, player.now)
player.now, skip.sent = 995.0, None
tap(2); settle()
check("never past the end", player.now == 998.0, player.now)
player.now, skip.sent = 100.0, None
tap(2); later()
SENT.clear()
player.now = 117.0                               # a stream can only start at certain places: this one landed 7 s off
tap(2); later()
check("a skip that lands a little off doesn't hold up the next one", SENT == ["Seek(10)"], SENT)
SENT.clear()


player.now, skip.sent = 500.0, None
tap(2); later()
tap(0); later()
check("taps while a skip is under way wait for it", SENT == ["Seek(10)"], SENT)
skip.sent = (time.time() - 6,) + skip.sent[1:]
skip.poll()
check("...but not for ever", SENT == ["Seek(10)", "Seek(-10)"], SENT)
SENT.clear()
player.stopped = True
try:
    tap(2); later()
    check("a tap just as the video stops is reported to service.py", False)
except RuntimeError:
    check("a tap just as the video stops is reported to service.py", True)
skip.forget()
Menu.inside.remove(skip.pictures[0])             # Kodi has already lost one of them
skip.detach()
check("taking them away leaves nothing behind", not Menu.inside and not skip.buttons, Menu.inside)
player.stopped, player.now = False, 100.0
SCREEN[:] = [1024, 768]
skip.attach()
check("they fit a tablet's screen too", skip.buttons[1][0].at[0] + 133 == 960, skip.buttons[1][0].at)
SENT.clear()
player.now, skip.sent = 997.0, None
tap(2); later()
SENT.clear()
player.now = 998.0                               # paused near the end: +10 could only go 1 second
tap(0); later()
check("a very short skip doesn't hold up the next one", SENT == ["Seek(-10)"], SENT)
SENT.clear()
player.now, skip.sent = 100.0, None
shape = lambda: (skip.buttons[1][0].size[0] * 1.973 / (2338 / 1080.0) / skip.buttons[1][0].size[1],
                 skip.buttons[1][0].at[0] + skip.buttons[1][0].size[0] / 2.0)
skip.detach()
SCREEN[:], IOS[0] = [2556, 1179], True           # an iPhone with a notch: Kodi squeezes its layout in beside it
skip.attach()
check("they come out round and in the middle on an iPhone", abs(shape()[0] - 1) < 0.02 and abs(shape()[1] - 1169) <= 1, shape())
skip.detach()
SCREEN[:], IOS[0] = [1024, 768], False
skip.attach()
SENT.clear()
skip.buttons[2][0].on = True                     # tapped, and the menu closes straight away
skip.poll()
skip.detach()
later()
check("a tap just before the menu closes still counts", SENT == ["Seek(10)"], SENT)
real_add = Menu.addControls
Menu.addControls = lambda self, controls: (real_add(self, controls), setattr(controls[-2], "on", True))
SENT.clear(); skip.forget()
skip.attach(); skip.poll(); later()
check("a tap in the instant they appear counts", SENT == ["Seek(10)"], SENT)
skip.detach()
Menu.addControls = lambda self, controls: (Menu.inside.extend(controls[:2]), 1 / 0)
check("if adding them stops half-way, the ones added are taken away", skip.attach() is False and not Menu.inside, Menu.inside)
Menu.addControls = real_add
SENT.clear(); skip.forget()
TOUCH[0] = False
skip.attach()
plain_arrow = skip.buttons[3][0]
skip.detach()
TOUCH[0] = True
skip.attach()
arrow = skip.buttons[3][0]
check("only one arrow is seen: Kodi's own in the skin's touch mode, otherwise ours",
      "lg_blank" in arrow.look["focusTexture"] and "lg_leave" in plain_arrow.look["focusTexture"])
check("the arrow is right in the top left corner", arrow.at[0] <= 0 and arrow.at[1] <= 0 and arrow.at[0] + arrow.size[0] < 130
      and arrow.at[1] + arrow.size[1] < skip.buttons[0][0].at[1], (arrow.at, arrow.size))
tap(2)                                           # +10, and then out before it was sent
tap(3); later()
check("the arrow stops the video, and a skip still waiting is dropped", SENT == ["PlayerControl(Stop)"] and skip.left, SENT)
skip.detach(); skip.left = False
SENT.clear()
skip.attach()
PANEL[0] = True
skip.answered -= 60
skip.poll()
check("a panel open on top is not mistaken for buttons that are gone", skip.buttons and not SENT[1:], SENT)
PANEL[0] = False
skip.poll()
Menu.inside.clear()                              # Kodi reloads its skin
skip.answered -= 60
skip.poll()
check("a menu Kodi has rebuilt gets new buttons, the old ones are left alone", not skip.buttons and skip.attach()
      and len(Menu.inside) == 6, Menu.inside)
skip.detach()
Menu.broken = True
check("a Kodi that refuses the buttons is no problem", skip.attach() is False and not skip.buttons)
print("\n%s" % ("ALL PASSED" if not failures else "%d FAILED" % len(failures)))
sys.exit(1 if failures else 0)
