"""Checks the two home-screen layouts without Kodi.  Run from the tests folder:  python check_home_xml.py
 - both files parse, and are exactly what make_home_xml.py makes now (nobody hand-edited them)
 - every control id home.py uses exists, with the right kind of control; only the two rows
   (Continue watching, Your websites) and the "Nothing to continue yet" card that stands in for an empty one
 - every onup/ondown/onleft/onright/pagecontrol/defaultcontrol points at a control that exists
 - only fonts that Kodi 21's default skin (Estuary) defines, only pictures that exist, no unused pictures
 - nothing you can click is off screen or on top of something else you can click
 - both rows fit on screen; phone: everything you tap is at least 100 tall; every poster on screen can be tapped
 - every .py file of the add-on compiles, settings.xml parses and has the layout setting"""
import glob
import os
import py_compile
import re
import sys
import tempfile
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import make_home_xml        # noqa: E402
import preview_home         # noqa: E402

ADDON = os.path.join(HERE, "..", "plugin.video.linkgrabber")
SKIN = os.path.join(ADDON, "resources", "skins", "Default")
ESTUARY_FONTS = {"font10", "font12", "font13", "font14", "font23_narrow", "font25_narrow", "font27", "font27_narrow",
                 "font32", "font37", "font45", "font60", "font_clock", "font_flag", "font20_title", "font25_title",
                 "font30_title", "font32_title", "font36_title", "font40_title", "font45_title", "font52_title",
                 "font_MainMenu", "WeatherTemp", "Mono26"}
FAILS = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else "   -> %s" % (detail,)))
    if not ok:
        FAILS.append(name)


def overlap(a, b):
    return a[2] < b[2] + b[4] and b[2] < a[2] + a[4] and a[3] < b[3] + b[5] and b[3] < a[3] + a[5]


home_src = open(os.path.join(ADDON, "home.py"), encoding="utf-8").read()
used_buttons = {101, 102, 104, 105, 106}
used_lists = {301, 302}
used_textures = set()

with tempfile.TemporaryDirectory() as tmp:
    for builder, name in ((make_home_xml.tv_xml, make_home_xml.TV_FILE), (make_home_xml.phone_xml, make_home_xml.PHONE_FILE)):
        path = os.path.join(SKIN, "1080i", name)
        print("\n== %s" % name)
        text = open(path, encoding="utf-8").read()
        check("matches what make_home_xml.py makes", text == builder())
        check("nothing left over from the removed Internet Archive section", "archive" not in text.lower()
              and 'id="103"' not in text)
        check("home.py opens this file", ('"%s"' % name) in home_src)
        root = ET.parse(path).getroot()
        controls = list(root.iter("control"))
        ids = [int(c.get("id")) for c in controls if c.get("id")]
        kinds = {int(c.get("id")): c.get("type") for c in controls if c.get("id")}
        # ids inside list item layouts don't count as window controls
        check("no id used twice", len(ids) == len(set(ids)), sorted(i for i in ids if ids.count(i) > 1))
        check("buttons home.py uses exist", all(kinds.get(i) == "button" for i in used_buttons),
              {i: kinds.get(i) for i in used_buttons})
        check("poster rows exist as lists", all(kinds.get(i) in ("list", "fixedlist") for i in used_lists),
              {i: kinds.get(i) for i in used_lists})
        lists = {i for i, k in kinds.items() if k in ("list", "fixedlist")}
        check("no other rows of posters", lists == used_lists, lists)
        check("rows are horizontal", all(c.findtext("orientation") == "horizontal"
                                         for c in controls if c.get("type") in ("list", "fixedlist")))
        check("rows grouplist 200 exists", kinds.get(200) == "grouplist")
        targets = [(c.get("id"), tag, int(n.text)) for c in controls for tag in ("onup", "ondown", "onleft", "onright", "pagecontrol")
                   for n in c.findall(tag)]
        targets.append(("window", "defaultcontrol", int(root.findtext("defaultcontrol"))))
        missing = [t for t in targets if t[2] not in kinds]
        check("every navigation target exists (%d)" % len(targets), not missing, missing)
        fonts = {n.text.strip() for n in root.iter("font")}
        check("fonts all in Estuary: %s" % ", ".join(sorted(fonts)), fonts <= ESTUARY_FONTS, fonts - ESTUARY_FONTS)
        textures = set()
        for n in root.iter():
            if n.tag.startswith("texture") and n.text and "$INFO" not in n.text:
                textures.add(n.text.strip())
        missing = [t for t in textures if not os.path.exists(os.path.join(SKIN, "media", t))]
        check("pictures all exist (%d)" % len(textures), not missing, missing)
        used_textures |= textures

        # the "Nothing to continue yet" card: in the Continue watching row's place, only while that row is
        # empty, exactly as tall (so nothing moves when the row fills), and nothing in it can be highlighted
        gl = next(c for c in controls if c.get("id") == "200")
        kids = [c.get("id") for c in gl.findall("control")]
        empty = next((c for c in controls if c.get("id") == str(make_home_xml.EMPTY_ID)), None)
        check("'Nothing to continue yet' card sits just above the Continue watching row",
              kids == [str(make_home_xml.EMPTY_ID), "401", "402"], kids)
        row_h = int(next(c for c in controls if c.get("id") == "401").findtext("height"))
        check("...shown only while Continue watching is empty, same height as a row",
              empty is not None and empty.findtext("visible") == "!Integer.IsGreater(Container(301).NumItems,0)"
              and int(empty.findtext("height")) == row_h,
              empty is not None and (empty.findtext("visible"), empty.findtext("height"), row_h))
        check("...and can't be highlighted", empty is not None and not [
            c for c in empty.iter("control") if c.get("type") in ("button", "list", "fixedlist", "scrollbar")])
        check("both rows fit on screen, so there's never anything to scroll (%d + %d + %d <= %d)"
              % (row_h, int(gl.findtext("itemgap")), row_h, int(gl.findtext("height"))),
              2 * row_h + int(gl.findtext("itemgap")) <= int(gl.findtext("height")))

        rects = preview_home.layout_rects(path, focus=0)
        # every clickable thing at the window level: buttons and the scrollbar; poster rows are in the grouplist
        top = [r for r in rects if r[1] in ("button", "scrollbar")]
        off = [r for r in top if r[2] < 0 or r[3] < 0 or r[2] + r[4] > 1920 or r[3] + r[5] > 1080]
        check("buttons and scrollbar fully on screen", not off, off)
        clash = [(a[0], b[0]) for i, a in enumerate(top) for b in top[i + 1:] if overlap(a, b)]
        check("buttons don't overlap each other", not clash, clash)
        rows = [r for r in rects if r[1] in ("list", "fixedlist")]
        check("rows don't run under the scrollbar", all(not overlap(r, s) for r in rows for s in top if s[1] == "scrollbar"),
              [r for r in rows])
        check("rows don't run under the buttons", all(r[3] >= max(b[3] + b[5] for b in top if b[1] == "button") for r in rows))
        # fixedlist (Kodi's GUIFixedListContainer): the highlight can sit at positions 0..maxCursor and a
        # tap only picks a poster left of end = (maxCursor - 0.2 + 1) * poster width; further right it
        # opens the highlighted poster. A "list" picks whatever poster is tapped.
        for c in controls:
            if c.get("type") != "fixedlist":
                continue
            width = int(c.findtext("width"))
            item_w = int(c.find("itemlayout").get("width"))
            per_page = (width - item_w) // item_w + 1
            max_cursor = min(int(c.findtext("focusposition") or 0) + int(c.findtext("movement") or 0), per_page)
            full = width // item_w
            on_screen = (max_cursor + 1) * item_w <= width
            tappable = ((max_cursor + 0.8) * item_w) / item_w
            if c.get("id") == "301":
                check("highlight never on a cut-off poster (last spot %d of %d whole posters)" % (max_cursor + 1, full),
                      on_screen, (max_cursor, width, item_w))
                check("taps pick the right poster on the first %.1f of %.1f posters" % (tappable, width / float(item_w)),
                      tappable >= full - 0.2, tappable)
        if name == make_home_xml.PHONE_FILE:
            small = [r for r in top if r[5] < 100 or (r[1] == "button" and r[4] < 100)]
            check("phone: everything tappable at least 100x100", not small, small)
            item_h = int(next(c for c in controls if c.get("type") == "list").find("itemlayout").get("height"))
            check("phone: posters at least 360 tall (TV: 310)", item_h >= 360, item_h)

print("\n== pictures")
for xml in glob.glob(os.path.join(SKIN, "1080i", "*.xml")):
    if os.path.basename(xml) in (make_home_xml.TV_FILE, make_home_xml.PHONE_FILE):
        continue
    used_textures |= {n.text.strip() for n in ET.parse(xml).getroot().iter()
                      if n.tag.startswith("texture") and n.text and "$INFO" not in n.text}
unused = sorted(set(os.listdir(os.path.join(SKIN, "media"))) - used_textures)
check("every picture in the media folder is used by a window", not unused, unused)

print("\n== add-on code")
for py in sorted(glob.glob(os.path.join(ADDON, "*.py"))):
    try:
        py_compile.compile(py, doraise=True, cfile=os.path.join(tempfile.gettempdir(), "lgcheck.pyc"))
        check("compiles: " + os.path.basename(py), True)
    except py_compile.PyCompileError as err:
        check("compiles: " + os.path.basename(py), False, err)
settings = ET.parse(os.path.join(ADDON, "resources", "settings.xml")).getroot()
layout = [s for s in settings.iter("setting") if s.get("id") == "screen_layout"]
check("settings.xml has Screen layout (Auto/TV/Phone)", layout and layout[0].get("type") == "enum"
      and len(layout[0].get("values").split("|")) == 3 and layout[0].get("default") == "0")
check("home.py reads that setting", 'getSetting("screen_layout")' in home_src)

print()
print("ALL PASSED" if not FAILS else "%d FAILED: %s" % (len(FAILS), ", ".join(FAILS)))
sys.exit(1 if FAILS else 0)
