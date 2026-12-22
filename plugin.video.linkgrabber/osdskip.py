# Link Grabber's big buttons in the middle of the screen: back 10 seconds, play / pause, on 10 seconds -
# and an arrow in the top left corner that leaves the video.
# They are put INSIDE Kodi's own player menu (not in a pop-up on top of it), so they come and go with the
# menu and everything else in it - play, seek bar, subtitles, settings - can still be tapped.
import os
import time
import xml.etree.ElementTree as ET

import xbmc
import xbmcgui
import xbmcvfs

PLAYER_MENU = 12901              # Kodi's number for the player menu (VideoOSD)
SIZE = 200                       # of a screen 1080 high
FROM_CENTRE = 390                # middle of the screen to the middle of a button
ARROW = (-8, -22, 130)           # the arrow, in the very corner: from the left, from the top, size (the picture has
                                 # room round it). default.py moves the video's title over to make room for it.
TOUCH_MODE = "Skin.HasSetting(touchmode)"
LEAVE = "leave"                  # what the arrow does, where the other buttons have a number of seconds
CENTRED = 0x2 | 0x4              # label in the middle, both ways
# hidden while anything else (subtitles, sound, a list to choose from...) is open on top of the menu
NOTHING_OPEN = "Window.IsModalDialogTopmost(videoosd)"
IPHONE = 1.973                   # shape of the part of a notched iPhone's screen that Kodi draws in
TOGETHER = 0.4                   # seconds to wait for another tap, so that a few quick ones become one skip
REBUILDING = 3                   # seconds without a sign of the buttons before new ones are added
GIVE_UP = 5                      # seconds to wait for one skip to arrive before sending the next


def screen_size():
    return xbmcgui.getScreenWidth(), xbmcgui.getScreenHeight()


def layout_size(screen):
    """The size the skin's layout is drawn in. It isn't always 1920x1080: Kodi's own skin has wider layouts for
    phone-shaped screens, and Kodi uses the one closest in shape to the screen."""
    try:
        shape = screen[0] / float(screen[1])
        with open(xbmcvfs.translatePath("special://skin/addon.xml"), encoding="utf-8") as f:
            sizes = [(int(r.get("width")), int(r.get("height"))) for r in ET.parse(f).iter("res")]
        return min(sizes, key=lambda size: abs(size[0] / float(size[1]) - shape))
    except Exception:
        return 1920, 1080


def places(screen, notch=False):
    """(left of back, left of play, left of forward, top, width, height) for this screen.
    On an iPhone with a notch Kodi picks the layout for the whole screen and then squeezes it in beside the notch:
    the buttons are made that much wider, so that they come out round."""
    width, height = layout_size(screen)
    scale = height / 1080.0
    wider = scale * max(1.0, width / float(height) / IPHONE) if notch else scale
    across, size, away = int(SIZE * wider), int(SIZE * scale), int(FROM_CENTRE * wider)
    left = width // 2 - across // 2
    return left - away, left, left + away, (height - size) // 2, across, size


def corner(screen, notch=False):
    """(left, top, width, height) of the arrow that leaves the video."""
    width, height = layout_size(screen)
    scale = min(1.0, height / 1080.0)            # Kodi's skin keeps its title this size on taller screens too
    wider = scale * max(1.0, width / float(height) / IPHONE) if notch else scale
    left, top, size = ARROW
    return int(left * wider), int(top * scale), int(size * wider), int(size * scale)


def has_notch(screen):
    return screen[0] > 2 * screen[1] and xbmc.getCondVisibility("System.Platform.IOS")


class SkipButtons:
    def __init__(self, player, addon_path, step=10):
        self.player, self.step = player, step
        self.media = os.path.join(addon_path, "resources", "skins", "Default", "media")
        self.window = None
        self.answered = 0.0      # when Kodi last said how a button was
        self.failed = False      # this Kodi won't have them: don't keep trying
        self.left = False        # the arrow was pressed: the person wants out of this video
        self.buttons = []        # [(control, seconds)] - 0 seconds is play / pause, LEAVE is the arrow
        self.pictures = []       # the play and pause signs (one shows at a time)
        self.seen = []           # each button's on/off state when last looked at
        self.owed = 0            # seconds tapped for that Kodi hasn't been asked for yet
        self.tapped_at = 0.0
        self.sent = None         # the skip under way: (when, from where, how far)

    def make(self, left, top, width, height, label, picture):
        """A radio button, because it flips on every press: Kodi doesn't tell add-ons about presses in
        its own windows, but the flip can be seen. Its on/off mark is made invisible."""
        picture, blank = os.path.join(self.media, picture), os.path.join(self.media, "lg_blank.png")
        return xbmcgui.ControlRadioButton(
            left, top, width, height, label, focusTexture=picture, noFocusTexture=picture, textOffsetX=0,
            _alignment=CENTRED, font="font45_title", textColor="0xFFFFFFFF", focusedColor="0xFFFFFFFF",
            shadowColor="0x99000000",
            focusOnTexture=blank, noFocusOnTexture=blank, focusOffTexture=blank, noFocusOffTexture=blank)

    def attach(self):
        """Adds the buttons to the player menu. Only call this while the menu is open: Kodi builds the menu
        the first time it opens, and buttons added before that end up underneath it, where taps don't reach.
        And detach() when it closes: if Kodi reloads its skin, buttons still held here would no longer exist.
        False if this Kodi won't have them."""
        try:
            self.window = xbmcgui.Window(PLAYER_MENU)
            screen = screen_size()
            notch = has_notch(screen)
            back, middle, forward, top, width, height = places(screen, notch)
            # in its touch mode Kodi's skin draws an arrow there itself (one that leaves the video playing): ours goes
            # on top of it, unseen
            arrow = "lg_blank.png" if xbmc.getCondVisibility(TOUCH_MODE) else "lg_leave.png"
            pictures = [xbmcgui.ControlImage(middle, top, width, height, os.path.join(self.media, name))
                        for name in ("lg_pause.png", "lg_play_big.png")]
            buttons = [(self.make(back, top, width, height, str(self.step), "lg_skip_back.png"), -self.step),
                       (self.make(middle, top, width, height, "", "lg_blank.png"), 0),
                       (self.make(forward, top, width, height, str(self.step), "lg_skip_forward.png"), self.step),
                       (self.make(*corner(screen, notch), "", arrow), LEAVE)]
            # noted first, so that detach() can tidy up if adding them stops half-way; and as they start switched
            # off, a tap in the instant they appear isn't missed
            self.buttons, self.pictures, self.seen = buttons, pictures, [False] * len(buttons)
            self.answered = time.time()
            self.window.addControls(pictures + [control for control, _ in buttons])
            for control, _ in buttons:
                control.setVisibleCondition(NOTHING_OPEN, False)
            pictures[0].setVisibleCondition("!Player.Paused + " + NOTHING_OPEN, False)
            pictures[1].setVisibleCondition("Player.Paused + " + NOTHING_OPEN, False)
            return True
        except Exception as err:
            xbmc.log("[Link Grabber helper] no skip buttons: %s" % err, xbmc.LOGINFO)
            self.detach()
            return False

    def poll(self):
        """Call often while a video plays: skips if a button was pressed since last time."""
        for i, (control, seconds) in enumerate(self.buttons):
            state = self.is_on(control)
            if state is None:                       # another panel is open on top, or the button is gone
                continue
            self.answered = time.time()
            if state != self.seen[i]:
                self.seen[i] = state
                if seconds == LEAVE:
                    self.left = True
                    self.forget()
                    # stops it for real: Kodi's own Back only hides the video, which then plays on behind the list
                    xbmc.executebuiltin("PlayerControl(Stop)")
                    return
                if seconds:
                    self.owed, self.tapped_at = self.owed + seconds, time.time()
                else:
                    self.player.pause()             # pauses, or carries on if already paused
        if self.buttons and time.time() - self.answered > 0.5:
            if not xbmc.getCondVisibility(NOTHING_OPEN):
                self.answered = time.time() - 0.5   # covered up, so no answer is expected
            elif time.time() - self.answered > REBUILDING:
                self.detach()                       # Kodi has rebuilt its menu without them: service.py adds new ones
        if self.owed and time.time() - self.tapped_at >= TOGETHER:
            self.skip()

    @staticmethod
    def is_on(control):
        """Whether the button is switched on, or None if it isn't on screen. Asks Kodi for the button's text, which
        ends in (*) or ( ), rather than asking the button: if Kodi has rebuilt its menu (it does when its skin
        reloads) the button held here no longer exists, and control.isSelected() then crashes Kodi."""
        text = xbmc.getInfoLabel("Control.GetLabel(%d)" % control.getId())
        return True if text.endswith("(*)") else False if text.endswith("( )") else None

    def skip(self):
        """Asks Kodi to skip by everything tapped so far. In one go, once the tapping stops: Kodi stalls while it
        skips, and two taps in that time would cancel out unseen. And one skip at a time, as skips sent on top
        of each other don't add up. (Player.seekTime() is no good here: it freezes the add-on as well.)"""
        now, total = self.player.getTime(), self.player.getTotalTime()
        if self.sent:
            when, start, distance = self.sent
            passed = time.time() - when
            arrived = now >= start + distance - 0.5 if distance > 0 else now <= start + distance + 0.5
            if start - 1 <= now <= start + passed + 1 and not arrived and passed < GIVE_UP:
                return                          # still where plain playing would have got to: it hasn't skipped yet
        distance = max(-now, self.owed)
        if total > 0 and distance > 0:
            distance = max(0, min(distance, total - 2 - now))
        distance, self.owed, self.sent = int(distance), 0, None
        if distance:
            self.sent = (time.time(), now, distance)
            xbmc.executebuiltin("Seek(%d)" % distance)

    def detach(self):
        """Takes the buttons away. Taps already made still count: call poll() until owed is 0."""
        controls = self.pictures + [control for control, _ in self.buttons]
        window, self.buttons, self.pictures, self.window = self.window, [], [], None
        if window is None or not controls:
            return
        try:
            window.removeControls(controls)
        except Exception:                    # one of them is missing: take away the others one by one
            for control in controls:
                try:
                    window.removeControl(control)
                except Exception:
                    pass

    def forget(self):
        """The video is over: a skip meant for it mustn't reach the next one."""
        self.owed, self.sent = 0, None
