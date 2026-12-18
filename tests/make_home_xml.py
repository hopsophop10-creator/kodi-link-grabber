"""Writes Link Grabber's two home-screen layouts (Kodi skin XML, 1920x1080 coordinates):
   linkgrabber-home.xml        TV / computer: remote, keyboard, mouse
   linkgrabber-home-phone.xml  phones and tablets: big touch buttons along the top, bigger text and
                               posters, a small "hero" in the top bar
Both show two rows of posters, Continue watching and Your websites, and both rows always fit on the
screen. While nothing is half-watched, a "Nothing to continue yet" card stands in for the Continue
watching row, so the screen keeps its shape. home.py picks the file (setting "Screen layout").

Run:  python make_home_xml.py            writes both files into the add-on's skins/Default/1080i folder
      python make_home_xml.py OUT_DIR    writes both files into OUT_DIR instead
      python make_home_xml.py FILE.xml   (old way) writes the TV file there, the phone file next to it

The control ids are the same in both files - home.py relies on them:
  106 Back (closes the home screen)   101 Search   102 Open a website   104 List view   105 Settings
  100 TV button bar (grouplist)   200 rows of posters (grouplist)   301 Continue watching
  302 Your websites (rows 301/302 sit inside groups 401/402)   400 the "Nothing to continue yet" card
  250 scrollbar for the rows (only shows up if the rows ever don't fit)
Fonts used are all defined in Kodi 21 Estuary's Font.xml (both its font sets)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "..", "plugin.video.linkgrabber", "resources", "skins", "Default", "1080i")
TV_FILE = "linkgrabber-home.xml"
PHONE_FILE = "linkgrabber-home-phone.xml"

ROWS = [(301, "Continue watching"), (302, "Your websites")]
EMPTY_ID = 400                    # the card shown instead of an empty Continue watching row
ACCENT = "FF5AD8FF"
DARK = "FF0B0F19"
LIGHT = "FFE6EDF5"
SCROLL_BORDER = 'border="0,12,0,12"'


# ---------- one poster in a row ----------
def tile(focused, s=1.0, font="font13"):
    """A poster. s scales it (1.0 = TV size). Without a picture, the title is written on the card."""
    def r(v):
        return int(round(v * s))
    frame = """
              <control type="image">
                <left>%d</left><top>%d</top><width>%d</width><height>%d</height>
                <texture colordiffuse="%s">lg_white.png</texture>
              </control>""" % (r(6), r(6), r(196), r(290), ACCENT) if focused else ""
    zoom = """
              <animation effect="zoom" start="100" end="106" center="%d,%d" time="160" tween="sine" easing="out">Focus</animation>""" % (
        r(104), r(151)) if focused else ""
    return """
            <control type="group">%s
              <control type="image">
                <left>0</left><top>%d</top><width>%d</width><height>%d</height>
                <texture>lg_shadow.png</texture>
              </control>%s
              <control type="image">
                <left>%d</left><top>%d</top><width>%d</width><height>%d</height>
                <texture colordiffuse="FF1B2436">lg_white.png</texture>
              </control>
              <control type="label">
                <left>%d</left><top>%d</top><width>%d</width><height>%d</height>
                <font>%s</font><textcolor>FFDDE6F0</textcolor><align>center</align><aligny>center</aligny>
                <wrapmultiline>true</wrapmultiline><label>$INFO[ListItem.Label]</label>
                <visible>String.IsEmpty(ListItem.Art(thumb))</visible>
              </control>
              <control type="image">
                <left>%d</left><top>%d</top><width>%d</width><height>%d</height>
                <aspectratio>scale</aspectratio><fadetime>200</fadetime>
                <texture background="true">$INFO[ListItem.Art(thumb)]</texture>
              </control>
              <control type="image">
                <left>%d</left><top>%d</top><width>%d</width><height>%d</height>
                <texture colordiffuse="FFFF9F43">lg_white.png</texture>
                <visible>!String.IsEmpty(ListItem.Property(progress))</visible>
              </control>
            </control>""" % (zoom, r(4), r(208), r(300), frame,
                             r(10), r(10), r(188), r(282),
                             r(20), r(20), r(168), r(262), font,
                             r(10), r(10), r(188), r(282),
                             r(10), r(282), r(188), r(10))


def empty_row_xml(g):
    """Stands in for the Continue watching row while it's empty: the row's title and a quiet card saying
    what will appear there. Same height as a row, so nothing moves when the real row arrives. It can't
    be highlighted, so the remote and taps go straight past it."""
    s = g["scale"]

    def r(v):
        return int(round(v * s))
    left, top = g["list_x"] + r(10), g["title_h"] + r(10)
    width, height = 4 * r(214) - r(26), r(282)           # as wide as four posters, as tall as one
    head_h, sub_h, gap = g["empty_head_h"], g["empty_sub_h"], r(6)
    text_top = top + (height - head_h - gap - sub_h) // 2
    return """
      <control type="group" id="%d">
        <height>%d</height><width>%d</width>
        <visible>!Integer.IsGreater(Container(301).NumItems,0)</visible>
        <control type="label">
          <left>%d</left><top>0</top><width>1200</width><height>%d</height>
          <font>%s</font><textcolor>FFF2F5FA</textcolor><aligny>center</aligny><label>[B]%s[/B]</label>
        </control>
        <control type="image">
          <left>%d</left><top>%d</top><width>%d</width><height>%d</height>
          <texture border="20" colordiffuse="14FFFFFF">lg_round.png</texture>
        </control>
        <control type="label">
          <left>%d</left><top>%d</top><width>%d</width><height>%d</height>
          <font>%s</font><textcolor>FFDDE6F0</textcolor><align>center</align><aligny>center</aligny>
          <label>[B]Nothing to continue yet[/B]</label>
        </control>
        <control type="label">
          <left>%d</left><top>%d</top><width>%d</width><height>%d</height>
          <font>%s</font><textcolor>FF9AA6B8</textcolor><align>center</align><aligny>center</aligny>
          <label>Start a video and it will wait for you here.</label>
        </control>
      </control>""" % (EMPTY_ID, g["title_h"] + g["list_h"], g["rows_w"],
                       g["title_x"], g["title_h"], g["title_font"], ROWS[0][1],
                       left, top, width, height,
                       left, text_top, width, head_h, g["empty_head_font"],
                       left, text_top + head_h + gap, width, sub_h, g["empty_sub_font"])


def rows_xml(g):
    """All the rows of posters (the empty-row card first). g = the layout's sizes."""
    s = g["scale"]
    item_w, item_h = int(round(214 * s)), int(round(310 * s))
    if g["list"] == "fixedlist":
        # Kodi only lets a tap/click pick a poster within <movement> of the focus position; further right,
        # a tap opens the highlighted poster instead. So movement = the last fully visible poster: taps work
        # on all but the right edge, and at the end of a row the highlight never sits on a cut-off poster.
        how = "<focusposition>0</focusposition><movement>%d</movement>" % g["movement"]
    else:
        how = ""
    out = empty_row_xml(g)
    for cid, title in ROWS:
        out += """
      <control type="group" id="%d">
        <height>%d</height><width>%d</width>
        <visible>Integer.IsGreater(Container(%d).NumItems,0)</visible>
        <control type="label">
          <left>%d</left><top>0</top><width>1200</width><height>%d</height>
          <font>%s</font><textcolor>FFF2F5FA</textcolor><aligny>center</aligny><label>[B]%s[/B]</label>
        </control>
        <control type="%s" id="%d">
          <left>%d</left><top>%d</top><width>%d</width><height>%d</height>
          <orientation>horizontal</orientation>%s
          <scrolltime tween="cubic" easing="out">260</scrolltime>
          <itemlayout width="%d" height="%d">%s
          </itemlayout>
          <focusedlayout width="%d" height="%d">%s
          </focusedlayout>
        </control>
      </control>""" % (cid + 100, g["title_h"] + g["list_h"], g["rows_w"], cid,
                       g["title_x"], g["title_h"], g["title_font"], title,
                       g["list"], cid, g["list_x"], g["title_h"], g["list_w"], g["list_h"], how,
                       item_w, item_h, tile(False, s, g["tile_font"]),
                       item_w, item_h, tile(True, s, g["tile_font"]))
    return out


def scrollbar(left, top, width, height):
    """Drag (or tap) it to move up and down the rows. Wide to touch, slim to look at."""
    return """
    <control type="scrollbar" id="250">
      <left>%d</left><top>%d</top><width>%d</width><height>%d</height>
      <texturesliderbackground %s colordiffuse="1FFFFFFF">lg_scroll.png</texturesliderbackground>
      <texturesliderbar %s colordiffuse="66FFFFFF">lg_scroll.png</texturesliderbar>
      <texturesliderbarfocus %s colordiffuse="%s">lg_scroll.png</texturesliderbarfocus>
      <orientation>vertical</orientation><showonepage>false</showonepage>
      <onleft>200</onleft>
    </control>""" % (left, top, width, height, SCROLL_BORDER, SCROLL_BORDER, SCROLL_BORDER, ACCENT)


def icon_pair(bid, icon, left, top, size):
    """The button's icon: light normally, dark when the button is highlighted (its background is then bright)."""
    out = ""
    for colour, cond in ((LIGHT, "!Control.HasFocus(%d)" % bid), (DARK, "Control.HasFocus(%d)" % bid)):
        out += """
    <control type="image">
      <left>%d</left><top>%d</top><width>%d</width><height>%d</height>
      <texture colordiffuse="%s">%s</texture>
      <visible>%s</visible>
    </control>""" % (left, top, size, size, colour, icon, cond)
    return out


def background():
    return """
    <control type="image">
      <left>0</left><top>0</top><width>1920</width><height>1080</height>
      <texture colordiffuse="%s">lg_white.png</texture>
    </control>""" % DARK


# ---------- TV / computer ----------
TV = dict(scale=1.0, list="fixedlist", movement=7, rows_w=1920, title_x=80, title_h=50, title_font="font27",
          list_x=66, list_w=1820, list_h=320, tile_font="font13",
          empty_head_font="font13", empty_head_h=44, empty_sub_font="font12", empty_sub_h=38)
TV_ROWS_TOP = 330                 # two rows (370 each + an 8 gap) fill the rest of the screen exactly


def tv_xml():
    buttons = ""
    for bid, text in ((101, "Search"), (102, "Open a website"), (104, "List view"), (105, "Settings")):
        buttons += """
        <control type="button" id="%d">
          <width min="60" max="420">auto</width><height>56</height>
          <font>font13</font><textoffsetx>28</textoffsetx><align>center</align><aligny>center</aligny>
          <textcolor>FFC9D4E3</textcolor><focusedcolor>%s</focusedcolor>
          <texturefocus colordiffuse="%s">lg_pill.png</texturefocus>
          <texturenofocus colordiffuse="1AFFFFFF">lg_pill.png</texturenofocus>
          <label>%s</label>
        </control>""" % (bid, DARK, ACCENT, text)

    return """<?xml version="1.0" encoding="UTF-8"?>
<!-- Made by tests/make_home_xml.py - edit that and run it again rather than editing this file. -->
<window>
  <defaultcontrol always="true">200</defaultcontrol>
  <controls>%s

    <!-- big picture of the highlighted title (it fades out behind the first row) -->
    <control type="group">
      <animation effect="fade" start="0" end="100" time="300">WindowOpen</animation>
      <control type="image">
        <left>700</left><top>0</top><width>1220</width><height>600</height>
        <aspectratio>scale</aspectratio><fadetime>350</fadetime>
        <texture background="true">$INFO[Window.Property(hero.fanart)]</texture>
      </control>
      <control type="image">
        <left>700</left><top>0</top><width>900</width><height>600</height>
        <texture>lg_fade_left.png</texture>
      </control>
      <control type="image">
        <left>700</left><top>240</top><width>1220</width><height>360</height>
        <texture>lg_fade_bottom.png</texture>
      </control>
    </control>

    <!-- top bar: Back on the left, then the name, then the buttons on the right -->
    <control type="button" id="106">
      <left>60</left><top>38</top><width>168</width><height>60</height>
      <font>font13</font><textoffsetx>70</textoffsetx><align>left</align><aligny>center</aligny>
      <textcolor>%s</textcolor><focusedcolor>%s</focusedcolor>
      <texturefocus border="20" colordiffuse="%s">lg_round.png</texturefocus>
      <texturenofocus border="20" colordiffuse="26FFFFFF">lg_round.png</texturenofocus>
      <label>[B]Back[/B]</label>
      <onright>100</onright><ondown>200</ondown>
    </control>%s
    <control type="image">
      <left>256</left><top>40</top><width>56</width><height>56</height>
      <texture>lg_logo.png</texture>
    </control>
    <control type="label">
      <left>326</left><top>40</top><width>330</width><height>56</height><aligny>center</aligny>
      <font>font30_title</font><textcolor>%s</textcolor><label>[B]LINK GRABBER[/B]</label>
    </control>
    <control type="grouplist" id="100">
      <left>660</left><top>40</top><width>1200</width><height>56</height>
      <orientation>horizontal</orientation><itemgap>16</itemgap><align>right</align>
      <onleft>106</onleft><ondown>200</ondown>%s
    </control>

    <!-- what's highlighted: its name, a line about it (e.g. where you stopped), and its web address -->
    <control type="label">
      <left>80</left><top>132</top><width>1100</width><height>76</height>
      <font>font52_title</font><textcolor>FFFFFFFF</textcolor><scroll>false</scroll>
      <label>$INFO[Window.Property(hero.title)]</label>
    </control>
    <control type="label">
      <left>82</left><top>210</top><width>1100</width><height>40</height>
      <font>font13</font><textcolor>%s</textcolor>
      <label>$INFO[Window.Property(hero.info)]</label>
    </control>
    <control type="label">
      <left>82</left><top>254</top><width>1100</width><height>40</height>
      <font>font13</font><textcolor>FFB8C3D3</textcolor>
      <label>$INFO[Window.Property(hero.plot)]</label>
    </control>

    <!-- rows of posters -->
    <control type="grouplist" id="200">
      <left>0</left><top>%d</top><width>1920</width><height>%d</height>
      <orientation>vertical</orientation><itemgap>8</itemgap><scrolltime tween="cubic" easing="out">300</scrolltime>
      <pagecontrol>250</pagecontrol>
      <onup>100</onup>%s
    </control>%s
  </controls>
</window>
""" % (background(), LIGHT, DARK, ACCENT, icon_pair(106, "lg_icon_back.png", 82, 50, 36),
       ACCENT, buttons, ACCENT, TV_ROWS_TOP, 1080 - TV_ROWS_TOP, rows_xml(TV),
       scrollbar(1890, TV_ROWS_TOP + 10, 26, 1070 - TV_ROWS_TOP - 10))


# ---------- phones and tablets ----------
# Everything a finger needs to hit is at least 120 tall (about 8 mm on a 6.5-inch phone).
# Both rows of bigger posters fit under the top bar; the scrollbar on the right (72 wide) is only
# there in case they ever don't.
PHONE = dict(scale=1.2, list="list", rows_w=1836, title_x=40, title_h=60, title_font="font37",
             list_x=26, list_w=1810, list_h=392, tile_font="font14",
             empty_head_font="font14", empty_head_h=48, empty_sub_font="font13", empty_sub_h=44)
PHONE_BUTTONS = [(101, "Search", "lg_icon_search.png"), (102, "Website", "lg_icon_web.png"),
                 (104, "List", "lg_icon_list.png"), (105, "Settings", "lg_icon_settings.png")]
BAR_TOP, BAR_H, BTN_W, BTN_GAP, BACK_W = 15, 120, 168, 10, 196


def phone_button(bid, text, icon, left, width, onleft, onright):
    """A big button: icon on top, word underneath."""
    nav = "".join("<%s>%d</%s>" % (k, v, k) for k, v in (("onleft", onleft), ("onright", onright)) if v)
    return """
    <control type="button" id="%d">
      <left>%d</left><top>%d</top><width>%d</width><height>%d</height>
      <font>font14</font><align>center</align><aligny>top</aligny><textoffsety>72</textoffsety>
      <textcolor>%s</textcolor><focusedcolor>%s</focusedcolor>
      <texturefocus border="20" colordiffuse="%s">lg_round.png</texturefocus>
      <texturenofocus border="20" colordiffuse="2EFFFFFF">lg_round.png</texturenofocus>
      <label>%s</label>
      %s<ondown>200</ondown>
    </control>%s""" % (bid, left, BAR_TOP, width, BAR_H, LIGHT, DARK, ACCENT, text, nav,
                       icon_pair(bid, icon, left + (width - 54) // 2, BAR_TOP + 12, 54))


def phone_xml():
    first_btn = 1920 - 20 - len(PHONE_BUTTONS) * BTN_W - (len(PHONE_BUTTONS) - 1) * BTN_GAP
    buttons = phone_button(106, "[B]Back[/B]", "lg_icon_back.png", 20, BACK_W, 0, PHONE_BUTTONS[0][0])
    for i, (bid, text, icon) in enumerate(PHONE_BUTTONS):
        left = first_btn + i * (BTN_W + BTN_GAP)
        prev_id = PHONE_BUTTONS[i - 1][0] if i else 106
        next_id = PHONE_BUTTONS[i + 1][0] if i + 1 < len(PHONE_BUTTONS) else 0
        buttons += phone_button(bid, text, icon, left, BTN_W, prev_id, next_id)
    text_left, text_w = 20 + BACK_W + 28, first_btn - 20 - (20 + BACK_W + 28)
    return """<?xml version="1.0" encoding="UTF-8"?>
<!-- Made by tests/make_home_xml.py - edit that and run it again rather than editing this file. -->
<window>
  <defaultcontrol always="true">200</defaultcontrol>
  <controls>%s
    <!-- the highlighted title's picture, faint, behind everything -->
    <control type="image">
      <left>0</left><top>0</top><width>1920</width><height>1080</height>
      <aspectratio>scale</aspectratio><fadetime>350</fadetime>
      <texture background="true" colordiffuse="38FFFFFF">$INFO[Window.Property(hero.fanart)]</texture>
      <animation effect="fade" start="0" end="100" time="300">WindowOpen</animation>
    </control>

    <!-- top bar: Back on the left, what's highlighted in the middle (name, a line about it, its web
         address), big buttons on the right -->
    <control type="image">
      <left>0</left><top>0</top><width>1920</width><height>150</height>
      <texture colordiffuse="D90B0F19">lg_white.png</texture>
    </control>%s
    <control type="label">
      <left>%d</left><top>10</top><width>%d</width><height>56</height>
      <font>font40_title</font><textcolor>FFFFFFFF</textcolor><scroll>false</scroll><aligny>center</aligny>
      <label>$INFO[Window.Property(hero.title)]</label>
    </control>
    <control type="label">
      <left>%d</left><top>66</top><width>%d</width><height>40</height>
      <font>font14</font><textcolor>%s</textcolor><aligny>center</aligny>
      <label>$INFO[Window.Property(hero.info)]</label>
    </control>
    <control type="label">
      <left>%d</left><top>106</top><width>%d</width><height>38</height>
      <font>font13</font><textcolor>FF9AA6B8</textcolor><aligny>center</aligny>
      <label>$INFO[Window.Property(hero.plot)]</label>
    </control>

    <!-- rows of posters: swipe sideways along a row, swipe up/down (or drag the bar on the right) for more rows -->
    <control type="grouplist" id="200">
      <left>0</left><top>160</top><width>1836</width><height>920</height>
      <orientation>vertical</orientation><itemgap>10</itemgap><scrolltime tween="cubic" easing="out">300</scrolltime>
      <pagecontrol>250</pagecontrol>
      <onup>101</onup>%s
    </control>%s
  </controls>
</window>
""" % (background(), buttons, text_left, text_w, text_left, text_w, ACCENT, text_left, text_w,
       rows_xml(PHONE), scrollbar(1842, 170, 72, 900))


def write(path, text):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    print("written", os.path.basename(path), len(text))


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else OUT_DIR
    if target.lower().endswith(".xml"):
        tv_path = target
        phone_path = target[:-4] + "-phone.xml"
    else:
        os.makedirs(target, exist_ok=True)
        tv_path, phone_path = os.path.join(target, TV_FILE), os.path.join(target, PHONE_FILE)
    write(tv_path, tv_xml())
    write(phone_path, phone_xml())
