# Link Grabber background helper: while a Link Grabber video plays, it notes the minute you're at
# every 10 seconds, and jumps to the right spot when you choose "Resume".
# Near the end of an episode it shows a "Next episode" box in the corner (nextup.py); when the
# episode is over it starts the next one by itself (both can be switched off in the settings).
import json
import time

import xbmc
import xbmcaddon
import xbmcgui

import lghistory
import lgscreen

ADDON_ID = "plugin.video.linkgrabber"     # spelled out: a background helper must name its add-on
ADDON_PATH = xbmcaddon.Addon(ADDON_ID).getAddonInfo("path")

monitor = xbmc.Monitor()
home = xbmcgui.Window(10000)


class Watcher(xbmc.Player):
    """Kodi's player, plus a note of how the last video finished."""

    def __init__(self):
        super().__init__()
        self.ended = False      # it reached its end by itself
        self.stopped = False    # someone pressed Stop
        self.started_at = 0.0   # when the latest video started

    def reset(self):
        self.ended = self.stopped = False

    def onAVStarted(self):
        self.started_at = time.time()

    def onPlayBackEnded(self):
        self.ended = True

    def onPlayBackStopped(self):
        self.stopped = True


player = Watcher()


def log(msg):
    xbmc.log("[Link Grabber helper] %s" % msg, xbmc.LOGINFO)


def options():
    """The Next-episode settings, read fresh each time (they can be changed while Kodi is running)."""
    addon = xbmcaddon.Addon(ADDON_ID)

    def switch(name, default=True):
        try:
            return addon.getSettingBool(name)
        except Exception:
            return default

    def seconds(name, default, low, high):
        try:
            return max(low, min(high, int(float(addon.getSetting(name)))))
        except Exception:
            return default

    return {"button": switch("nextup_button"), "lead": seconds("nextup_seconds", 40, 10, 600),
            "autoplay": switch("autoplay_next"), "countdown": seconds("countdown_seconds", 10, 3, 120),
            "skip": switch("skip_buttons") and not lgscreen.on_a_tv(), "step": seconds("skip_seconds", 10, 5, 60)}


def add_skip_buttons(step):
    """The -10 / +10 buttons in the middle of Kodi's player menu (osdskip.py). None if they can't be added."""
    try:
        import osdskip
        return osdskip.SkipButtons(player, ADDON_PATH, step)
    except Exception as err:
        log("couldn't add the skip buttons: %s" % err)
        return None


def menu_open():
    return xbmc.getCondVisibility("Window.IsVisible(videoosd)")


def wait_for_start(sent=0.0, timeout=60):
    """Waits until the video has actually started. Returns its file, or None.
    Kodi keeps the old video going while the add-on finds the new one (e.g. after "Next episode"),
    so a video only counts if it started after the add-on asked for it (`sent`: Kodi says when a video
    starts, and how far in it is), or is a different file from the one that was playing when the request arrived.
    None too if yet another video has been asked for meanwhile."""
    was_playing, old_file = player.isPlaying(), ""
    if was_playing:
        try:
            old_file = player.getPlayingFile()
        except RuntimeError:
            was_playing = False
    end = time.time() + timeout
    stood_still = False     # the old video was paused or loading for a while: its position says nothing then
    while time.time() < end and not monitor.abortRequested() and not home.getProperty(lghistory.NOW_PLAYING):
        if player.isPlaying():
            try:
                playing = player.getPlayingFile()
                stood_still = stood_still or xbmc.getCondVisibility("Player.Paused | Player.Caching")
                fresh = (not was_playing or playing != old_file
                         # (Kodi can be late saying so: then it must have played for less time than has gone by)
                         or (sent and (player.started_at >= sent
                                       or not stood_still
                                       and player.getTime() < 0.5 + max(0.0, time.time() - sent))))
                if fresh and (player.getTotalTime() > 0 or player.getTime() > 0):
                    return playing
            except RuntimeError:
                pass
        if monitor.waitForAbort(0.5):
            return None
    return None


def remember(key, info, pos, total, done):
    """Saves how far you got. On Windows the file can be busy for a moment (the add-on reading it
    to draw a list), so it tries a few times instead of giving up on following the video."""
    for attempt in range(3):
        try:
            lghistory.update(key, title=info.get("title", ""), page=info.get("page", ""),
                             replay=info.get("replay", ""), image=info.get("image", ""),
                             pos=pos, total=total, done=done)
            return True
        except OSError as err:
            if attempt == 2:
                log("couldn't save progress: %s" % err)
                return False
            xbmc.sleep(200)


# ---------- the Next-episode box ----------
def can_show_box():
    """Only over the full-screen video: never on top of the player's menu, a list or a question."""
    return xbmc.getCondVisibility("[Window.IsActive(fullscreenvideo) | Window.IsActive(visualisation)]"
                                  " + !Window.IsVisible(videoosd) + !Window.IsVisible(musicosd)"
                                  " + !System.HasActiveModalDialog")


def open_box(info, mode):
    """Shows the box in the corner without pausing anything. None if it couldn't be shown."""
    try:
        import nextup
        box = nextup.NextUp(nextup.XML, ADDON_PATH, "Default", "1080i")
        box.setup(info.get("next_title") or "Next episode", info.get("image", ""), mode)
        box.show()
        return box
    except Exception as err:
        log("couldn't show the Next episode box: %s" % err)
        return None


def close_box(box):
    if box is not None:
        try:
            box.shut()
        except Exception:
            pass


def start_next(info):
    """Through Kodi's own PlayMedia, like Resume on the home screen. noresume: Link Grabber looks after
    where you got to, so Kodi needn't ask."""
    log("playing next episode: %s" % (info.get("next_title") or "Next episode"))
    xbmc.executebuiltin("PlayMedia(%s,noresume)" % info["next"])


def watch_skip(skip, wait, playing_file):
    """Waits like waitForAbort, but looks at the skip buttons all the while (often when the menu is open).
    True when Kodi is closing."""
    end = time.time() + wait
    while True:
        menu = menu_open()
        try:
            if player.getPlayingFile() != playing_file or home.getProperty(lghistory.NOW_PLAYING):
                skip.forget()               # another video: a skip meant for this one mustn't reach it
                return False
            if menu and not skip.buttons and not skip.failed:
                skip.failed = not skip.attach()
            skip.poll()
            if skip.buttons and not menu:
                skip.detach()
        except RuntimeError:
            skip.forget()
            return False                    # the video just stopped: the main loop notices
        left = end - time.time()
        if left <= 0:
            return False
        if monitor.waitForAbort(min(left, 0.05 if menu or skip.owed else 0.15)):
            return True


# ---------- following a video ----------
WATCHED = 60             # seconds played in one go, after skipping somewhere else, that count as watching from there
SETTLE = 2               # seconds after a seek in which a jump is the seek landing badly, not the person skipping


class Resume:
    """The jump to where you left off. Slow streams sometimes ignore it: then it's tried once more, and until the
    video really gets there `done` stays False, so that the saved position isn't replaced by the first minute.
    Or until the person skips to another place and keeps watching there: that's where they are now."""

    def __init__(self, target):
        self.target = float(target)
        self.done = self.target <= 0
        self.tries = 2
        self.near = None         # where it was when it first seemed to have arrived
        self.moved = False       # the person skipped somewhere by themselves
        self.played = 0.0        # seconds played since their last skip
        self.sent = self.start = self.last = self.looked = 0.0
        if not self.done:
            self.seek()

    def seek(self):
        self.tries -= 1
        self.sent = time.time()
        try:
            self.start = player.getTime()
            self.last, self.looked = self.start, self.sent
            player.seekTime(self.target)
            log("resuming at %s" % lghistory.clock(self.target))
        except RuntimeError:
            pass

    def look(self, pos):
        """Call with every new position."""
        if self.done:
            return
        now = time.time()
        step, gap = pos - self.last, max(0.0, now - self.looked)
        self.last, self.looked = pos, now
        passed = now - self.sent
        if pos >= self.target - 10:
            if self.near is None:
                self.near = pos
            elif pos >= self.near + 1:       # it plays on from there (Kodi can name the new time before it jumps)
                self.done = True
            return
        just_played = self.start - 1 <= pos <= self.start + passed + 3    # as if nobody had skipped at all
        # it named the target but never played on from there: only a skip if the stream didn't just start over
        left = self.near is not None and not just_played and pos >= self.start - 1
        self.near = None
        # (only forwards: a stream that starts over goes back by itself; a jump right after the seek is the seek's own)
        if (left or step > gap + 3) and passed >= SETTLE:
            self.moved, self.played = True, 0.0
        elif step < -1:
            self.played = 0.0
        elif self.moved:
            self.played += max(0.0, min(step, gap))      # nothing while it's paused or loading
            if self.played >= WATCHED:
                log("watching from somewhere else: following that instead")
                self.done = True
                return
        if self.moved or not just_played:
            self.tries = 0                 # the person is skipping about: leave them to it
        elif self.tries > 0 and passed >= 5 and pos - self.start >= 3:
            log("the video didn't resume: trying once more")
            self.seek()


def follow(info):
    key = info["key"]
    playing_file = wait_for_start(info.get("sent") or 0.0)
    if not playing_file:
        log("video never started: %s" % info.get("title"))
        return
    player.reset()          # forget how the previous video finished (it may have been stopped to start this one)

    if info.get("captions"):
        try:
            player.showSubtitles(True)
        except RuntimeError:
            log("Could not enable subtitles")
    resume = Resume(info.get("offset") or 0)

    opts = options()
    has_next = bool(info.get("next"))
    box = None              # the Next-episode box, while it's on screen
    box_failed = False      # it couldn't be shown (then the countdown at the end is used instead)
    dismissed = False       # Dismiss / Back / Stop was pressed on it
    picked_next = False     # Next episode was pressed (or its countdown ran out)
    pos = total = 0.0
    last_save = 0.0
    skip = add_skip_buttons(opts["step"]) if opts["skip"] else None
    try:
        while not monitor.abortRequested():
            try:
                if not player.isPlaying() or player.getPlayingFile() != playing_file:
                    break
                pos, total = player.getTime(), player.getTotalTime()
            except RuntimeError:
                break
            resume.look(pos)
            if resume.done and time.time() - last_save >= 10 and pos > 5:
                remember(key, info, pos, total, False)
                last_save = time.time()
            # A new Link Grabber video was started: stop following this one.
            if home.getProperty(lghistory.NOW_PLAYING):
                break

            if has_next and opts["button"] and not dismissed and total > 60:
                left = total - pos
                if box is None and not box_failed and 0.5 < left <= opts["lead"] and can_show_box():
                    player.reset()          # from here on, notes about how it finished are about this video
                    box = open_box(info, "playing")
                    box_failed = box is None
                if box is not None:
                    if box.choice == "next":
                        picked_next = True
                        break
                    if box.choice in (None, "menu") and (box.choice or menu_open()):
                        close_box(box)          # it mustn't cover the player's menu: it comes back afterwards
                        box = None
                        if not menu_open():
                            # (asking Kodi to wait would hold everything up here until the menu closes again)
                            xbmc.executebuiltin("ActivateWindow(videoosd)")
                            for _ in range(20):
                                if menu_open() or monitor.waitForAbort(0.05):
                                    break
                    elif box.choice is not None or left > opts["lead"] + 5:
                        # Dismissed - or the person went back to an earlier part of the episode.
                        dismissed = box.choice is not None
                        close_box(box)
                        box = None
                    elif opts["autoplay"] and left <= 0.5:
                        picked_next = True      # the countdown has run out
                        break
                    else:
                        box.count(left, opts["lead"], opts["autoplay"])
            # Check more often while the box is up, so a press is acted on straight away.
            # The last seconds are watched closely too, to tell "finished" from "stopped just before the end".
            wait = 0.25 if box is not None or 0 < total - pos <= 15 else 1
            if skip is None:
                if monitor.waitForAbort(wait):
                    break
            elif watch_skip(skip, wait, playing_file):
                break
    except Exception:
        close_box(box)                      # never leave the box stuck on the screen
        raise
    finally:
        if skip is not None:
            skip.forget()
            skip.detach()

    if skip is not None and skip.left:
        dismissed = True                    # left with the arrow: don't offer the next episode
    box_was_up = box is not None
    if box is not None and box.choice in ("dismiss", "stop"):
        dismissed = True                    # pressed in the very last moment
    close_box(box)
    box = None
    if not picked_next:
        monitor.waitForAbort(0.3)       # gives Kodi a moment to say whether it ended or was stopped
    reached_end = player.ended or (not player.stopped and total > 0 and total - pos <= 5)

    done = picked_next
    if pos > 5:
        done = picked_next or (total > 0 and pos >= total * lghistory.FINISHED)
        if done or resume.done:
            remember(key, info, 0 if done else pos, total, done)
            log("saved %s at %s of %s%s" % (info.get("title"), lghistory.clock(pos), lghistory.clock(total),
                                            " (finished)" if done else ""))
        else:
            log("never got to %s: keeping the old position" % lghistory.clock(resume.target))

    if not has_next or home.getProperty(lghistory.NOW_PLAYING):
        return
    if picked_next:
        start_next(info)
        return
    if not done or dismissed or not opts["autoplay"]:
        return
    if player.isPlaying() or home.getProperty(lghistory.NOW_PLAYING):
        return                              # something else has been started meanwhile
    if box_was_up:
        if reached_end:                     # the box already counted down to the end
            start_next(info)
        return                              # stopped while the box was showing: leave it at that
    # (stopping during the credits, before the box came up, offers the next one too: it can be cancelled)
    play_next(info, opts["countdown"])


def play_next(info, wait=10):
    """The episode finished: count down in the corner box, then start the next one (unless cancelled)."""
    if xbmc.getCondVisibility("System.HasActiveModalDialog"):
        # Something else is on screen (settings, a menu): the corner box would sit behind it where it
        # can't be cancelled, so use Kodi's own progress window, which always comes to the front.
        return play_next_plain(info, wait)
    box = open_box(info, "countdown")
    if box is None:
        return play_next_plain(info, wait)
    left = float(wait)
    try:
        while left > 0:
            box.count(left, wait)
            if monitor.waitForAbort(0.25):
                return
            left -= 0.25
            if box.choice == "next":
                break
            if box.choice is not None or player.isPlaying() or home.getProperty(lghistory.NOW_PLAYING):
                log("next episode cancelled")
                return
    finally:
        close_box(box)
    start_next(info)


def countdown_gone():
    """Waits for the countdown window to finish closing (it fades out). Starting a video while it was still
    closing froze Kodi for good on an iPhone, every time. False if it's still there after 5 seconds."""
    for _ in range(50):
        if not xbmc.getCondVisibility("Window.IsVisible(progressdialog)"):
            return not monitor.waitForAbort(0.2)
        if monitor.waitForAbort(0.1):
            return False
    log("the countdown window didn't close: not starting the next episode")
    return False


def play_next_plain(info, wait=10):
    """Same countdown in a standard Kodi progress window (used if the corner box can't be shown)."""
    title = info.get("next_title") or "Next episode"
    dialog = xbmcgui.DialogProgress()
    dialog.create("Up next", title)
    try:
        for left in range(wait, 0, -1):
            dialog.update(int(100 * (wait - left) / wait),
                          "%s\nStarting in %d seconds…  (Cancel to stop)" % (title, left))
            if (monitor.waitForAbort(1) or dialog.iscanceled() or player.isPlaying()
                    or home.getProperty(lghistory.NOW_PLAYING)):
                log("next episode cancelled")
                return
    finally:
        dialog.close()
    if countdown_gone() and not player.isPlaying() and not home.getProperty(lghistory.NOW_PLAYING):
        start_next(info)


def main():
    while not monitor.abortRequested():
        raw = home.getProperty(lghistory.NOW_PLAYING)
        if raw:
            home.clearProperty(lghistory.NOW_PLAYING)
            try:
                follow(json.loads(raw))
            except Exception as err:
                log("error: %s" % err)
            continue
        if monitor.waitForAbort(0.5):
            break


log("started")
if __name__ == "__main__":
    main()
