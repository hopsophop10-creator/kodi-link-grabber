"""Draws the round buttons' icons (make_icons2.py draws everything else).
   lg_icon_*.png - icons for the big phone buttons and the Back button
Run:  python make_icons.py   (writes into the add-on's skins/Default/media folder)"""
import math
import os
import sys

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
MEDIA = os.path.join(HERE, "..", "plugin.video.linkgrabber", "resources", "skins", "Default", "media")
WHITE = (255, 255, 255, 255)
CLEAR = (0, 0, 0, 0)
SS = 4            # draw 4x bigger, then shrink: smooth edges


def canvas(size):
    img = Image.new("RGBA", (size * SS, size * SS), CLEAR)
    return img, ImageDraw.Draw(img)


def finish(img, size, name):
    img = img.resize((size, size), Image.LANCZOS)
    img.save(os.path.join(MEDIA, name))
    print("wrote", name)


def line(d, points, width):
    """A thick line with round ends and round joins (coordinates on a 128 grid)."""
    pts = [(x * SS, y * SS) for x, y in points]
    w = width * SS
    d.line(pts, fill=WHITE, width=int(w), joint="curve")
    for x, y in (pts[0], pts[-1]):
        d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=WHITE)


def ring(d, cx, cy, r, width):
    s = SS
    d.ellipse(((cx - r) * s, (cy - r) * s, (cx + r) * s, (cy + r) * s), outline=WHITE, width=int(width * s))


def icon_back():
    img, d = canvas(128)
    line(d, [(100, 64), (30, 64)], 13)
    line(d, [(60, 32), (28, 64), (60, 96)], 13)
    finish(img, 128, "lg_icon_back.png")


def icon_search():
    img, d = canvas(128)
    ring(d, 54, 54, 31, 12)
    line(d, [(78, 78), (104, 104)], 15)
    finish(img, 128, "lg_icon_search.png")


def icon_list():
    img, d = canvas(128)
    s = SS
    for y in (34, 64, 94):
        d.ellipse((14 * s, (y - 8) * s, 30 * s, (y + 8) * s), fill=WHITE)
        line(d, [(46, y), (112, y)], 13)
    finish(img, 128, "lg_icon_list.png")


def icon_settings():
    """A gear: teeth around a ring, with a hole in the middle."""
    img, d = canvas(128)
    s = SS
    cx = cy = 64
    teeth, r_out, r_in = 8, 56, 42
    pts = []
    for i in range(teeth * 4):
        a = (i / (teeth * 4.0)) * 2 * math.pi
        r = r_out if (i % 4) in (0, 1) else r_in
        pts.append(((cx + r * math.cos(a - math.pi / (teeth * 4))) * s, (cy + r * math.sin(a - math.pi / (teeth * 4))) * s))
    d.polygon(pts, fill=WHITE)
    d.ellipse(((cx - 44) * s, (cy - 44) * s, (cx + 44) * s, (cy + 44) * s), fill=WHITE)
    d.ellipse(((cx - 18) * s, (cy - 18) * s, (cx + 18) * s, (cy + 18) * s), fill=CLEAR)  # the hole
    finish(img, 128, "lg_icon_settings.png")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        MEDIA = sys.argv[1]
    os.makedirs(MEDIA, exist_ok=True)
    icon_back()
    icon_search()
    icon_list()
    icon_settings()
