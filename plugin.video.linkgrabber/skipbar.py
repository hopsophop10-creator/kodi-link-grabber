# Link Grabber's -10 / +10 bar: big buttons along the top of the screen while a video plays.
# The background helper (service.py) opens it with show() when Kodi's player menu appears,
# and closes it again when the menu goes away or playback stops.
import time

import xbmc
import xbmcgui

XML = "linkgrabber-skip.xml"
BACK_BUTTON = 4001
FORWARD_BUTTON = 4002
NEXT_BUTTON = 4003
HIDE_BUTTON = 4004
BACK_ACTIONS = (9, 10, 92)      # parent folder, previous menu, back
make_player = xbmc.Player       # (the tests swap in a pretend player here)


def jump(seconds):
    """Moves the video forwards (or backwards, if negative) by this many seconds."""
    player = make_player()
    try:
        now, total = player.getTime(), player.getTotalTime()
    except RuntimeError:
        return
    target = max(0.0, now + seconds)
    if total > 0:
        target = min(target, max(0.0, total - 2))
    try:
        player.seekTime(target)
    except RuntimeError:
        pass


class SkipBar(xbmcgui.WindowXMLDialog):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.step = 10
        self.choice = None          # "next" once Next episode is pressed
        self.closed = False
        self.last_press = time.time()

    def setup(self, step=10, has_next=False):
        self.step = step
        self.setProperty("skip.back", "-%d" % step)
        self.setProperty("skip.forward", "+%d" % step)
        self.setProperty("skip.hasnext", "1" if has_next else "")

    def onInit(self):
        try:
            self.setFocusId(FORWARD_BUTTON)
        except Exception:
            pass

    def onClick(self, control_id):
        self.last_press = time.time()
        if control_id == BACK_BUTTON:
            jump(-self.step)
        elif control_id == FORWARD_BUTTON:
            jump(self.step)
        elif control_id == NEXT_BUTTON:
            self.choice = "next"
            self.shut()
        elif control_id == HIDE_BUTTON:
            self.choice = "hide"
            self.shut()

    def onAction(self, action):
        self.last_press = time.time()
        if action.getId() in BACK_ACTIONS:
            self.choice = "hide"
            self.shut()

    def shut(self):
        if not self.closed:
            self.closed = True
            self.close()
