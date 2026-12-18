# Link Grabber's Netflix-style home screen: a big picture of what's highlighted, and two rows of posters
# (Continue watching, Your websites). It never waits for the internet: both rows come from what's saved.
import os
import sys
import urllib.parse

import xbmc
import xbmcaddon
import xbmcgui

PLUGIN = "plugin://plugin.video.linkgrabber/"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.argv = [PLUGIN, "-1", ""]          # lets the add-on's own code be used from here
import default as lg                   # noqa: E402  (must come after the line above)
import lghistory                       # noqa: E402

ADDON = xbmcaddon.Addon("plugin.video.linkgrabber")
ACCENT = "FF5AD8FF"
BACK_ACTIONS = (9, 10, 92, 247)       # back, previous menu, nav back, escape
# Moves that can change what's highlighted: arrows, page up/down, mouse move/wheel, scroll, first/last
# page, end of a touch swipe. Only these refresh the big picture (other actions can't change it).
NAV_ACTIONS = frozenset((1, 2, 3, 4, 5, 6, 104, 105, 107, 111, 112, 159, 160, 599))
SWIPE_UP = range(531, 541)            # finger flicked up (1-10 fingers): show the next row
SWIPE_DOWN = range(541, 551)          # finger flicked down: show the row above
CONTINUE_ROW, SITES_ROW = 301, 302
POSTER_ROWS = (CONTINUE_ROW, SITES_ROW)   # top to bottom
XML_TV = "linkgrabber-home.xml"       # both made by tests/make_home_xml.py
XML_PHONE = "linkgrabber-home-phone.xml"
HOME_PROP = "linkgrabber.home"        # on Kodi's main window: the home screen's window id while it's open


def plugin_url(**query):
    return PLUGIN + "?" + urllib.parse.urlencode(query)


def open_list(url):
    """Opens one of Link Grabber's normal lists on top of the home screen (Back returns here)."""
    xbmc.executebuiltin("ActivateWindow(Videos,%s,return)" % url)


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


def make_tile(label, thumb="", fanart="", plot="", info="", action="", url="", extra=None):
    item = xbmcgui.ListItem(label)
    item.setArt({"thumb": thumb, "fanart": fanart or thumb})
    for key, value in (("plot", plot), ("info", info), ("action", action), ("url", url)):
        item.setProperty(key, value)
    for key, value in (extra or {}).items():
        item.setProperty(key, value)
    return item


class Home(xbmcgui.WindowXML):
    def focus_id(self):
        """The highlighted control, or 0 (Kodi raises an error when nothing is highlighted yet)."""
        try:
            return self.getFocusId()
        except Exception:
            return 0

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.phone = False        # set by main() before the window opens
        self.relaunch = False     # True = closed only to reopen with the other layout
        self.hero_key = None      # what the big picture is showing, so it's only redrawn when that changes

    # ---------- filling the screen ----------
    def onInit(self):
        self.setProperty("layout", "phone" if self.phone else "tv")
        try:                      # lets the "Home" item in the lists come straight back here
            window_id = xbmcgui.getCurrentWindowId()
            xbmcgui.Window(10000).setProperty(HOME_PROP, str(window_id))
            self.setProperty(HOME_PROP, "1")
        except Exception as err:
            xbmc.log("[Link Grabber home] window id not saved: %s" % err, xbmc.LOGWARNING)
        self.fill_personal_rows()
        self.update_hero()

    def fill_personal_rows(self):
        """Continue watching and your websites - refreshed every time you come back to the home screen.
        (When nothing is half-watched, the screen shows a "Nothing to continue yet" card instead.)"""
        cont = self.getControl(CONTINUE_ROW)
        cont.reset()
        entries = sorted(lghistory.load().items(), key=lambda kv: kv[1].get("updated", 0), reverse=True)
        tiles = []
        for key, e in entries:
            if lghistory.is_finished(e) or e.get("pos", 0) <= 30:
                continue
            title = e.get("title") or "Video"
            info = "Stopped at %s of %s" % (lghistory.clock(e["pos"]), lghistory.clock(e.get("total")))
            tiles.append(make_tile(title, e.get("image", ""), e.get("image", ""), e.get("page", ""), info,
                                   "replay", e.get("replay") or key, {"progress": "1"}))
        cont.addItems(tiles)

        sites = self.getControl(SITES_ROW)
        sites.reset()
        tiles = []
        seen = set()
        for name, url in lg.saved_sites():
            seen.add(url)
            tiles.append(make_tile(name, "", "", url, "Your website", "site", url))
        for site in lghistory.load_sites():
            if site["url"] in seen:
                continue
            tiles.append(make_tile(site.get("name") or lg.host_of(site["url"]), site.get("image", ""),
                                   site.get("image", ""), site["url"], "Your website", "site", site["url"]))
        tiles.append(make_tile("+  Open a website", "", "", "Type in any web address.", "", "type", ""))
        sites.addItems(tiles)

    # ---------- the big picture at the top follows what's highlighted ----------
    def focused_item(self):
        fid = self.focus_id()
        if fid in POSTER_ROWS:
            try:
                return self.getControl(fid).getSelectedItem()
            except Exception:
                return None
        return None

    def update_hero(self):
        item = self.focused_item()
        if item is None:
            if not self.getProperty("hero.title"):
                self.setProperty("hero.title", "Find something to watch")
                self.setProperty("hero.plot", "Pick a website below, search HiMovies, or open any website.")
            return
        key = (self.focus_id(), item.getLabel(), item.getProperty("url"))
        if key == self.hero_key:
            return                # same poster as before: nothing to redraw
        self.hero_key = key
        self.setProperty("hero.title", item.getProperty("title") or item.getLabel())
        self.setProperty("hero.info", item.getProperty("info"))
        self.setProperty("hero.plot", item.getProperty("plot"))
        self.setProperty("hero.fanart", item.getArt("fanart"))

    def onFocus(self, control_id):
        self.update_hero()

    def onAction(self, action):
        # Kodi has already moved the highlight when this runs, so no waiting is needed.
        action_id = action.getId()
        if action_id in BACK_ACTIONS:
            self.close()
        elif action_id in SWIPE_UP:
            self.step_row(1)
        elif action_id in SWIPE_DOWN:
            self.step_row(-1)
        elif action_id in NAV_ACTIONS:
            self.update_hero()

    def step_row(self, direction):
        """Touch: a flick up or down over the posters moves to the next/previous row (a row of posters
        only scrolls sideways itself). Rows with nothing in them are hidden, so they're skipped."""
        fid = self.focus_id()
        if fid not in POSTER_ROWS:
            if direction > 0:                 # from the buttons at the top: a row that's on screen
                self.setFocusId(200)
            return
        here = POSTER_ROWS.index(fid)
        for row_id in (POSTER_ROWS[here + 1:] if direction > 0 else POSTER_ROWS[:here][::-1]):
            try:
                if self.getControl(row_id).size() > 0:
                    self.setFocusId(row_id)
                    return
            except Exception:
                continue

    # ---------- clicks ----------
    def onClick(self, control_id):
        if control_id == 106:
            self.close()
        elif control_id == 101:
            self.search()
        elif control_id == 102:
            self.type_address()
        elif control_id == 104:
            open_list(plugin_url(mode="menu"))
        elif control_id == 105:
            ADDON.openSettings()
            if phone_layout() != self.phone:  # "Screen layout" was changed: reopen with the new one
                self.relaunch = True
                self.close()
        elif control_id in POSTER_ROWS:
            item = self.getControl(control_id).getSelectedItem()
            if item:
                self.activate(item)

    def activate(self, item):
        action, url = item.getProperty("action"), item.getProperty("url")
        if action == "replay":
            xbmc.executebuiltin("PlayMedia(%s)" % url)
        elif action == "site":
            open_list(plugin_url(mode="browse", url=url, mine="1"))
        elif action == "type":
            self.type_address()

    def search(self):
        words = xbmcgui.Dialog().input("Search HiMovies · Movie or series").strip()
        if words:
            open_list(plugin_url(mode="hi_search", q=words))

    def type_address(self):
        url = xbmcgui.Dialog().input("Web address (for example www.example.com)").strip()
        if not url:
            return
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        lghistory.remember_site(url)
        open_list(plugin_url(mode="browse", url=url, mine="1"))


def open_window_id():
    """The id of the home screen if it's already open (behind a list), else None."""
    window_id = xbmcgui.Window(10000).getProperty(HOME_PROP)
    if not window_id:
        return None
    try:
        if xbmcgui.Window(int(window_id)).getProperty(HOME_PROP) == "1":   # really ours, still there
            return window_id
    except Exception:
        pass                                  # that window is gone
    xbmcgui.Window(10000).clearProperty(HOME_PROP)
    return None


def main():
    window_id = open_window_id()
    if window_id:                             # already open: just bring it to the front
        xbmc.executebuiltin("ActivateWindow(%s)" % window_id)
        return
    try:
        while True:
            phone = phone_layout()
            window = Home(XML_PHONE if phone else XML_TV, ADDON.getAddonInfo("path"), "Default", "1080i")
            window.phone = phone
            window.doModal()
            again = window.relaunch
            del window
            if not again:
                break
    finally:
        xbmcgui.Window(10000).clearProperty(HOME_PROP)


if __name__ == "__main__":
    main()
