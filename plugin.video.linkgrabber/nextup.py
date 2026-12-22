# Link Grabber's "Next episode" box: a small card in the bottom-right corner near the end of an
# episode, with a big "Next episode" button (easy to tap on a phone) and a "Dismiss" button.
# The background helper (service.py) opens it with show(), so the video keeps playing underneath,
# and closes it again when playback stops or changes.
import math

import xbmcgui

XML = "linkgrabber-nextup.xml"
NEXT_BUTTON = 3001
BESIDE = 3000                   # everything around the card (only while the episode is still playing)
DISMISS_BUTTON = 3002
TIMER_BAR = 3003
BACK_ACTIONS = (9, 10, 92)      # parent folder, previous menu, back
MENU_ACTION = 163               # the remote's button for the player's menu
STOP_ACTION = 13                # the remote's Stop button
NEXT_ACTION = 14                # the remote's "skip to next" button


class NextUp(xbmcgui.WindowXMLDialog):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.choice = None      # "next", "dismiss", "stop" or "menu", once something has been pressed
        self.closed = False

    # ---------- what the box says ----------
    def setup(self, title, image="", mode="playing"):
        """mode "playing": shown during the last seconds of an episode.
        mode "countdown": the episode has ended and the next one starts in a few seconds."""
        self.setProperty("nextup.title", title)
        self.setProperty("nextup.thumb", image or "")
        self.setProperty("nextup.mode", mode)
        if mode == "countdown":
            self.setProperty("nextup.button", "Play now")
            self.setProperty("nextup.dismiss", "Cancel")
        else:
            self.setProperty("nextup.button", "Next episode")
            self.setProperty("nextup.dismiss", "Dismiss")

    def count(self, left, out_of, autoplay=True):
        """Updates the line under the title, and the bar that fills up until the next episode starts."""
        seconds = max(0, int(math.ceil(left - 0.05)))
        unit = "second" if seconds == 1 else "seconds"
        if autoplay:
            self.setProperty("nextup.countdown", "Starts in %d %s" % (seconds, unit))
            self.setProperty("nextup.timer", "1")
            try:
                done = 1.0 - (left / float(out_of)) if out_of else 1.0
                self.getControl(TIMER_BAR).setPercent(max(0.0, min(100.0, 100.0 * done)))
            except Exception:
                pass
        else:
            self.setProperty("nextup.countdown", "This episode ends in %d %s" % (seconds, unit))
            self.setProperty("nextup.timer", "")

    # ---------- presses ----------
    def onInit(self):
        try:
            self.setFocusId(NEXT_BUTTON)
        except Exception:
            pass

    def onClick(self, control_id):
        if control_id == NEXT_BUTTON:
            self.pick("next")
        elif control_id == DISMISS_BUTTON:
            self.pick("dismiss")
        elif control_id == BESIDE:
            self.pick("menu")

    def onAction(self, action):
        action_id = action.getId()
        if action_id in BACK_ACTIONS:
            self.pick("dismiss")
        elif action_id == NEXT_ACTION:
            self.pick("next")
        elif action_id == STOP_ACTION:
            self.pick("stop")
        elif action_id == MENU_ACTION and self.getProperty("nextup.mode") == "playing":
            self.pick("menu")

    def pick(self, choice):
        if self.choice is None:
            self.choice = choice
        self.shut()

    def shut(self):
        if not self.closed:
            self.closed = True
            self.close()
