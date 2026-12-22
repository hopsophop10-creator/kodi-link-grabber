# Is Link Grabber on a phone or tablet (touch screen) or a TV / computer? Used by the home screen
# to decide which layout to show.
import xbmc
import xbmcaddon


def phone_layout():
    """True = use the phone/tablet layout (big touch buttons). Setting "Screen layout": 0 Auto, 1 TV, 2 Phone.
    Auto: iPhone/iPad -> phone. Android -> phone, except when the screen is TV-shaped (16:9), because
    Android TV boxes (Fire TV, Shield, Chromecast...) run Android too; phones are wider than 16:9 and
    tablets narrower. Apple TV, Windows, Mac, Linux -> TV. Anyone can override it in the settings."""
    choice = xbmcaddon.Addon("plugin.video.linkgrabber").getSetting("screen_layout")   # fresh read
    if choice in ("1", "2"):
        return choice == "2"
    cond = xbmc.getCondVisibility
    if cond("System.Platform.TVOS"):
        return False
    if cond("System.Platform.IOS"):
        return True
    if not cond("System.Platform.Android"):
        return False
    try:
        width = int(xbmc.getInfoLabel("System.ScreenWidth"))
        height = int(xbmc.getInfoLabel("System.ScreenHeight"))
        ratio = max(width, height) / float(min(width, height))
    except (ValueError, ZeroDivisionError):
        return True
    return not 1.74 <= ratio <= 1.80


def on_a_tv():
    """TV boxes: their remotes can't reach the buttons in the player menu, and Left / Right already skip."""
    try:
        cond = xbmc.getCondVisibility
        return bool(cond("System.Platform.TVOS") or (cond("System.Platform.Android") and not phone_layout()))
    except Exception:
        return False
