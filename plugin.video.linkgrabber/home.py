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
XML_TABLET = "linkgrabber-home-tablet.xml"
XML_IPHONE = "linkgrabber-home-iphone.xml"
SHAPES = {XML_TV: 1.778, XML_TABLET: 1.333, XML_IPHONE: 1.973, XML_PHONE: 2.167}      # width / height
LAST_LIST = "linkgrabber.lastlist"    # on Kodi's main window: the list last opened from the home screen
HOME_PROP = "linkgrabber.home"        # on Kodi's main window: the home screen's window id while it's open


def plugin_url(**query):
    return PLUGIN + "?" + urllib.parse.urlencode(query)


def open_list(url):
    """Opens one of Link Grabber's normal lists on top of the home screen (Back returns here).
    Asked for the same address twice in a row, Kodi goes back to wherever you had got to from it, instead of
    opening it: so every second time the address is a little different."""
    window = xbmcgui.Window(10000)
    if window.getProperty(LAST_LIST) == url:
        url += "&again=1"
    window.setProperty(LAST_LIST, url)
    xbmc.executebuiltin("ActivateWindow(Videos,%s,return)" % url)


from lgscreen import phone_layout   # noqa: E402  (kept where the home screen and helper can both use it)


def make_tile(label, thumb="", fanart="", plot="", info="", action="", url="", extra=None):
    item = xbmcgui.ListItem(label)
    item.setArt({"thumb": thumb, "fanart": fanart or thumb})
    for key, value in (("plot", plot), ("info", info), ("action", action), ("url", url)):
        item.setProperty(key, value)
    for key, value in (extra or {}).items():
        item.setProperty(key, value)
    return item


def time_left(entry):
    minutes = int(round(((entry.get("total") or 0) - entry.get("pos", 0)) / 60.0))
    if minutes < 1:
        return "Almost finished" if entry.get("total") else "Stopped at " + lghistory.clock(entry.get("pos"))
    if minutes < 60:
        return "%d min left" % minutes
    return "%d hr %d min left" % divmod(minutes, 60)


def layout_file(phone):
    """The layout drawn for the shape closest to this screen's (see tests/make_home_xml.py)."""
    if not phone:
        return XML_TV
    try:
        width, height = xbmcgui.getScreenWidth(), xbmcgui.getScreenHeight()
        shape = max(width, height) / float(min(width, height))
    except Exception:
        return XML_PHONE
    if shape > 2 and xbmc.getCondVisibility("System.Platform.IOS"):
        return XML_IPHONE                     # Kodi keeps clear of the notch, so it has less width than the screen
    return min(SHAPES, key=lambda name: abs(SHAPES[name] - shape))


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
        self.latest = self.hero_item = None   # the video last watched / the one the big title shows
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
        if self.latest is None:   # no Resume button to start on
            self.setFocusId(102)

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
            info = time_left(e)
            tiles.append(make_tile(title, e.get("image", ""), e.get("image", ""), e.get("page", ""), info,
                                   "replay", e.get("replay") or key))
            try:                  # draws the red line under the picture
                tiles[-1].getVideoInfoTag().setResumePoint(float(e["pos"]), float(e.get("total") or 0))
            except Exception:
                pass
        cont.addItems(tiles)
        self.latest, self.hero_key = (tiles[0] if tiles else None), None
        self.hero_item = None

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
        tiles.append(make_tile("Open a website", "", "", "Type in any web address.", "", "type", ""))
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
        """The big title and picture: the video you were last watching - or, with a remote or mouse,
        whatever is highlighted in the rows."""
        if not self.phone and self.hero_item is not None and self.focus_id() == 110:
            return                # on the Resume / Open button: it's for the one that was highlighted
        item = self.focused_item() if not self.phone else None
        if item is None or item.getProperty("action") == "type":
            item = self.latest
        key = (item.getLabel(), item.getProperty("url")) if item else ()
        if key == self.hero_key:
            return                # same as before: nothing to redraw
        self.hero_key = key
        self.hero_item = item
        resume = item is not None and item.getProperty("action") == "replay"
        self.setProperty("hero.title", item.getLabel() if item else "Find something to watch")
        self.setProperty("hero.info", item.getProperty("info") if item else "Open any website and play its videos.")
        self.setProperty("hero.fanart", item.getArt("fanart") if item else "")
        self.setProperty("hero.button", "Resume" if resume else "Open")
        self.setProperty("hero.resume", "1" if item else "")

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
                self.setFocusId(CONTINUE_ROW if self.latest else SITES_ROW)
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
        elif control_id == 110:
            if self.hero_item:
                self.activate(self.hero_item)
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
            # carries straight on, without asking "resume or start again?"
            xbmc.executebuiltin("PlayMedia(%s&resume=1)" % url if "?" in url else "PlayMedia(%s)" % url)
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
            window = Home(layout_file(phone), ADDON.getAddonInfo("path"), "Default", "1080i")
            window.phone = phone
            # Kodi keeps each window once in its trail of windows to go back to. If its Videos window is already
            # there, under the home screen, opening a list would drop the home screen from the trail, and Back
            # from the list would miss it. So start the trail afresh.
            xbmc.executebuiltin("ActivateWindow(Home)", True)
            window.doModal()
            again = window.relaunch
            del window
            if not again:
                break
    finally:
        xbmcgui.Window(10000).clearProperty(HOME_PROP)


if __name__ == "__main__":
    main()
