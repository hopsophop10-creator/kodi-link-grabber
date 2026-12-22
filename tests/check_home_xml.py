"""Checks the home screen's four layouts without Kodi:  python tests/check_home_xml.py
They match their generator, every id / font / picture exists, and nothing you can press is off screen,
overlapping or too small. Also: every .py file compiles and the layout setting is there."""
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
used_buttons = {101, 102, 104, 105, 106, 110}
used_lists = {301, 302}



def rects(el, ox=0, oy=0, out=None):
    """(id, kind, left, top, width, height) of everything you can press, on the 1920x1080 screen."""
    out = [] if out is None else out
    for c in el.findall("control"):
        x, y = ox + int(c.findtext("left") or 0), oy + int(c.findtext("top") or 0)
        if c.get("type") == "group":
            rects(c, x, y, out)
        elif c.get("type") in ("button", "list"):
            out.append((int(c.get("id")), c.get("type"), x, y, int(c.findtext("width")), int(c.findtext("height"))))
    return out


for name, width in make_home_xml.LAYOUTS.items():
    path = os.path.join(SKIN, "1080i", name)
    print("\n== %s" % name)
    text = open(path, encoding="utf-8").read()
    check("matches what make_home_xml.py makes", text == make_home_xml.home_xml(width))
    check("home.py opens this file", ('"%s"' % name) in home_src)
    root = ET.parse(path).getroot()
    controls = list(root.iter("control"))
    ids = [int(c.get("id")) for c in controls if c.get("id")]
    kinds = {int(c.get("id")): c.get("type") for c in controls if c.get("id")}
    check("no id used twice", len(ids) == len(set(ids)), sorted(i for i in ids if ids.count(i) > 1))
    check("buttons home.py uses exist", all(kinds.get(i) == "button" for i in used_buttons),
          {i: kinds.get(i) for i in used_buttons})
    lists = {i for i, k in kinds.items() if k in ("list", "fixedlist")}
    check("just the two rows, both lists", lists == used_lists, lists)
    targets = [(c.get("id"), tag, int(n.text)) for c in controls
               for tag in ("onup", "ondown", "onleft", "onright") for n in c.findall(tag)]
    targets.append(("window", "defaultcontrol", int(root.findtext("defaultcontrol"))))
    missing = [t for t in targets if t[2] not in kinds]
    check("every navigation target exists (%d)" % len(targets), not missing, missing)
    asked = {int(n) for n in re.findall(r"(?:HasFocus|Container)\((\d+)\)", text)}
    check("every condition is about a control that exists", asked <= set(kinds), asked - set(kinds))
    fonts = {n.text.strip() for n in root.iter("font")}
    check("fonts all in Estuary: %s" % ", ".join(sorted(fonts)), fonts <= ESTUARY_FONTS, fonts - ESTUARY_FONTS)
    empty = "!Integer.IsGreater(Container(301).NumItems,0)"
    check("the empty card shows only while Continue watching is empty", text.count("<visible>%s</visible>" % empty) == 3,
          text.count("<visible>%s</visible>" % empty))
    top = rects(root.find("controls"))
    off = [r for r in top if r[2] < 0 or r[3] < 0 or r[2] + r[4] > 1920 or r[3] + r[5] > 1080]
    check("everything you can press is fully on screen", not off, off)
    # (110 is hidden, and 102 slides into its place, when there's nothing to resume)
    clash = [(a[0], b[0]) for i, a in enumerate(top) for b in top[i + 1:] if overlap(a, b)]
    check("nothing you can press overlaps", not clash, clash)
    small = [r for r in top if r[1] == "button" and (r[5] < 100 or r[4] * width / 1920.0 < 100)]
    check("buttons at least 100x100", not small, small)

print("\n== pictures")
code = "".join(open(p, encoding="utf-8").read() for p in glob.glob(os.path.join(ADDON, "*.py")))
used = set(re.findall(r"lg_\w+\.png", code + "".join(
    open(p, encoding="utf-8").read() for p in glob.glob(os.path.join(SKIN, "1080i", "*.xml")))))
have = set(os.listdir(os.path.join(SKIN, "media")))
check("every picture used exists (%d)" % len(used), used <= have, used - have)
check("every picture in the media folder is used", have <= used, have - used)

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
check("home.py (via lgscreen.py) reads that setting", "from lgscreen import phone_layout" in home_src
      and 'getSetting("screen_layout")' in open(os.path.join(ADDON, "lgscreen.py"), encoding="utf-8").read())

print()
print("ALL PASSED" if not FAILS else "%d FAILED: %s" % (len(FAILS), ", ".join(FAILS)))
sys.exit(1 if FAILS else 0)
