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
            "skip": switch("skip_buttons"), "step": seconds("skip_seconds", 10, 5, 60)}


def wait_for_start(sent=0.0, timeout=60):
    """Waits until the video has actually started. Returns its file, or None.
    Kodi keeps the old video going while the add-on finds the new one (e.g. after "Next episode"),
    so a video only counts if it started after the add-on asked for it (`sent`: Kodi says when a video
    starts, and a new one is still near its beginning), or is a different file from the one that was
    playing when the request arrived."""
    was_playing, old_file = player.isPlaying(), ""
    if was_playing:
        try:
            old_file = player.getPlayingFile()
        except RuntimeError:
            was_playing = False
    end = time.time() + timeout
    while time.time() < end and not monitor.abortRequested():
        if player.isPlaying():
            try:
                playing = player.getPlayingFile()
                fresh = (not was_playing or playing != old_file
                         or (sent and (player.started_at >= sent
                                       or player.getTime() < 3 + max(0.0, time.time() - sent))))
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


def osd_open():
    """Kodi's player menu is on screen (a tap on a phone, OK/Enter on a remote)."""
    return xbmc.getCondVisibility("Window.IsVisible(videoosd) | Window.IsVisible(musicosd)")


def open_bar(step, has_next):
    """Shows the -10 / +10 bar along the top of the screen. None if it couldn't be shown."""
    try:
        import skipbar
        bar = skipbar.SkipBar(skipbar.XML, ADDON_PATH, "Default", "1080i")
        bar.setup(step, has_next)
        bar.show()
        return bar
    except Exception as err:
        log("couldn't show the -10/+10 bar: %s" % err)
        return None


def close_box(box):
    if box is not None:
        try:
            box.shut()
        except Exception:
            pass


def start_next(info):
    title = info.get("next_title") or "Next episode"
    item = xbmcgui.ListItem(title)
    item.setProperty("IsPlayable", "true")
    log("playing next episode: %s" % title)
    player.play(info["next"], item)


# ---------- following a video ----------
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
    offset = info.get("offset") or 0
    if offset > 0:
        try:
            player.seekTime(float(offset))
            log("resumed at %s" % lghistory.clock(offset))
        except RuntimeError:
            pass

    opts = options()
    has_next = bool(info.get("next"))
    box = None              # the Next-episode box, while it's on screen
    box_failed = False      # it couldn't be shown (then the countdown at the end is used instead)
    dismissed = False       # Dismiss / Back / Stop was pressed on it
    picked_next = False     # Next episode was pressed (or its countdown ran out)
    bar = None              # the -10 / +10 bar, while it's on screen
    bar_failed = False
    bar_hidden = False      # Hide was pressed: don't bring it back until the player menu is reopened
    pos = total = 0.0
    last_save = 0.0
    try:
        while not monitor.abortRequested():
            try:
                if not player.isPlaying() or player.getPlayingFile() != playing_file:
                    break
                pos, total = player.getTime(), player.getTotalTime()
            except RuntimeError:
                break
            if time.time() - last_save >= 10 and pos > 5:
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
                    if box.choice is not None or left > opts["lead"] + 5:
                        # Dismissed - or the person went back to an earlier part of the episode.
                        dismissed = box.choice is not None
                        close_box(box)
                        box = None
                    elif opts["autoplay"] and left <= 0.5:
                        picked_next = True      # the countdown has run out
                        break
                    else:
                        box.count(left, opts["lead"], opts["autoplay"])
            # The -10 / +10 bar comes up with Kodi's player menu and goes away with it.
            if opts["skip"] and box is None and not bar_failed:
                menu = osd_open()
                if bar is None:
                    if menu and not bar_hidden:
                        bar = open_bar(opts["step"], has_next)
                        bar_failed = bar is None
                    elif not menu:
                        bar_hidden = False
                else:
                    if bar.choice == "next":
                        picked_next = True
                        break
                    if bar.choice == "hide":
                        bar_hidden = True
                        close_box(bar)
                        bar = None
                    elif not menu and time.time() - bar.last_press > 4:
                        close_box(bar)
                        bar = None
            elif bar is not None:
                close_box(bar)              # the Next-episode box takes over
                bar = None
            # Check more often while a box is up, so a press is acted on straight away.
            if monitor.waitForAbort(0.25 if (box is not None or bar is not None or opts["skip"]) else 1):
                break
    except Exception:
        close_box(box)                      # never leave the box stuck on the screen
        close_box(bar)
        raise

    close_box(bar)
    box_was_up = box is not None
    close_box(box)
    box = None
    if not picked_next:
        monitor.waitForAbort(0.3)       # gives Kodi a moment to say whether it ended or was stopped
    reached_end = player.ended or (not player.stopped and total > 0 and total - pos <= 5)

    done = picked_next
    if pos > 5:
        done = picked_next or (total > 0 and pos >= total * lghistory.FINISHED)
        remember(key, info, 0 if done else pos, total, done)
        log("saved %s at %s of %s%s" % (info.get("title"), lghistory.clock(pos), lghistory.clock(total),
                                        " (finished)" if done else ""))

    if not has_next:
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


def play_next_plain(info, wait=10):
    """Same countdown in a standard Kodi progress window (used if the corner box can't be shown)."""
    title = info.get("next_title") or "Next episode"
    dialog = xbmcgui.DialogProgress()
    dialog.create("Up next", title)
    for left in range(wait, 0, -1):
        dialog.update(int(100 * (wait - left) / wait), "%s\nStarting in %d seconds…  (Cancel to stop)" % (title, left))
        if dialog.iscanceled() or monitor.waitForAbort(1) or player.isPlaying():
            dialog.close()
            log("next episode cancelled")
            return
    dialog.close()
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
