"""Draws the pictures used by the home screen and the player's skip buttons (python tests/make_icons2.py)."""
import math, os
from PIL import Image, ImageChops, ImageDraw, ImageFilter
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "plugin.video.linkgrabber", "resources", "skins",
                   "Default", "media")
Z = 4


def canvas(w, h=None):
    im = Image.new("L", (w * Z, (h or w) * Z), 0)
    return im, ImageDraw.Draw(im)


def save(name, mask, shadow=False, colour=255):
    """A white shape; shadow puts a soft dark edge round it so it reads over a bright picture."""
    mask = mask.resize((mask.width // Z, mask.height // Z), Image.LANCZOS)
    out = Image.new("RGBA", mask.size, (colour, colour, colour, 0))
    out.putalpha(mask)
    if shadow:
        dark = Image.new("RGBA", mask.size, (0, 0, 0, 0))
        soft = ImageChops.offset(mask, 0, 3).filter(ImageFilter.GaussianBlur(7)).point(lambda v: min(170, int(v * 1.1)))
        dark.putalpha(soft)
        out = Image.alpha_composite(dark, out)
    out.save(os.path.join(OUT, name), optimize=True)


def skip(name, forward):
    """An open circle with an arrowhead at the top; the number of seconds goes in the middle."""
    im, d = canvas(200)
    c, r, t = 100 * Z, 74 * Z, 10 * Z
    d.arc((c - r, c - r, c + r, c + r), -90, 205, fill=255, width=t)
    a = math.radians(205)
    mid = r - t / 2
    x, y = c + mid * math.cos(a), c + mid * math.sin(a)
    d.ellipse((x - t / 2, y - t / 2, x + t / 2, y + t / 2), fill=255)
    top = c - mid
    d.polygon([(c + 4 * Z, top - 27 * Z), (c + 4 * Z, top + 27 * Z), (c - 34 * Z, top)], fill=255)
    if forward:
        im = im.transpose(Image.FLIP_LEFT_RIGHT)
    save(name, im, True)


skip("lg_skip_back.png", False)
skip("lg_skip_forward.png", True)
im, d = canvas(200)
for points in ([(60, 100), (144, 100)], [(97, 60), (57, 100), (97, 140)]):
    d.line([(x * Z, y * Z) for x, y in points], fill=255, width=12 * Z, joint="curve")
    for x, y in (points[0], points[-1]):
        d.ellipse(((x - 6) * Z, (y - 6) * Z, (x + 6) * Z, (y + 6) * Z), fill=255)
save("lg_leave.png", im, True)
im, d = canvas(200)
for x in (58, 114):
    d.rounded_rectangle((x * Z, 44 * Z, (x + 28) * Z, 156 * Z), 6 * Z, fill=255)
save("lg_pause.png", im, True)
im, d = canvas(200)
d.polygon([(66 * Z, 42 * Z), (66 * Z, 158 * Z), (160 * Z, 100 * Z)], fill=255)
save("lg_play_big.png", im, True)
im, d = canvas(48)
d.polygon([(12 * Z, 6 * Z), (12 * Z, 42 * Z), (42 * Z, 24 * Z)], fill=255)
save("lg_play.png", im)
im, d = canvas(48)
d.line((24 * Z, 8 * Z, 24 * Z, 40 * Z), fill=255, width=5 * Z)
d.line((8 * Z, 24 * Z, 40 * Z, 24 * Z), fill=255, width=5 * Z)
save("lg_plus.png", im)
im, d = canvas(120)
d.ellipse((0, 0, 120 * Z - 1, 120 * Z - 1), fill=255)
save("lg_circle.png", im)
for name, w, h, r in (("lg_mask_card.png", 420, 236, 20), ("lg_mask_site.png", 380, 168, 20)):
    im, d = canvas(w, h)
    d.rounded_rectangle((0, 0, w * Z - 1, h * Z - 1), r * Z, fill=255)
    save(name, im)
im, d = canvas(428, 244)
d.rounded_rectangle((2, 2, 428 * Z - 3, 244 * Z - 3), 24 * Z, outline=255, width=5 * Z)
save("lg_ring_card.png", im)
im, d = canvas(388, 176)
d.rounded_rectangle((2, 2, 388 * Z - 3, 176 * Z - 3), 24 * Z, outline=255, width=5 * Z)
save("lg_ring_site.png", im)
for name, w, h, r in (("lg_button_300.png", 300, 128, 20), ("lg_button_420.png", 420, 128, 20),
                      ("lg_button_864.png", 864, 236, 20)):
    im, d = canvas(w, h)
    d.rounded_rectangle((0, 0, w * Z - 1, h * Z - 1), r * Z, fill=255)
    save(name, im)
for name, w, h, r in (("lg_corners_card.png", 420, 236, 20), ("lg_corners_site.png", 380, 168, 20)):
    im = Image.new("L", (w * Z, h * Z), 255)
    ImageDraw.Draw(im).rounded_rectangle((0, 0, w * Z - 1, h * Z - 1), r * Z, fill=0)
    save(name, im)
# fades: dark on the left / bottom, clear at the other side, eased so no edge shows
ease = [int(255 * (1 - (i / 255.0)) ** 1.6) for i in range(256)]
left, bottom = Image.new("L", (256, 64)), Image.new("L", (64, 256))
left.putdata(ease * 64)
bottom.putdata([v for v in reversed(ease) for _ in range(64)])
for name, im in (("lg_shade_left.png", left), ("lg_shade_bottom.png", bottom)):
    o = Image.new("RGBA", im.size, (255, 255, 255, 0)); o.putalpha(im); o.save(os.path.join(OUT, name), optimize=True)
Image.new("RGBA", (4, 4), (0, 0, 0, 0)).save(os.path.join(OUT, "lg_blank.png"))
