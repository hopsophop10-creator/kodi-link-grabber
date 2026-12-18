"""Draws rough pictures of the home-screen layouts, so they can be checked without Kodi.
   python preview_home.py   ->  tests/preview/home-tv.png, home-phone.png, home-phone-wide.png,
                                home-phone-back-focused.png, and home-tv-empty.png / home-phone-empty.png
                                (nothing half-watched yet: the "Nothing to continue yet" card shows)
(home-phone-wide.png is the phone picture stretched to 20:9, the way Kodi stretches its 16:9 screens
to fill a modern phone.)  Not pixel-exact: Kodi's fonts and spacing differ slightly.
layout_rects(xml_path) is also used by check_home_xml.py to find overlapping / off-screen controls."""
import os
import re
import sys
import xml.etree.ElementTree as ET

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.join(HERE, "..", "plugin.video.linkgrabber")
SKIN = os.path.join(ADDON, "resources", "skins", "Default")
OUT = os.path.join(HERE, "preview")
W, H = 1920, 1080

# Estuary (Kodi 21) font sizes; *_title fonts are bold
FONT_SIZES = {"font10": 23, "font12": 25, "font13": 30, "font14": 33, "font27": 27, "font32": 32, "font37": 37,
              "font45": 45, "font60": 60, "font20_title": 20, "font25_title": 25, "font30_title": 30,
              "font32_title": 32, "font36_title": 36, "font40_title": 40, "font45_title": 45, "font52_title": 52}
WIN_FONTS = "C:/Windows/Fonts/"
# What the big picture shows when the first Continue watching poster is highlighted...
SAMPLE_PROPS = {"hero.title": "Space Patrol S01E03", "hero.info": "Stopped at 12:40 of 25:00",
                "hero.plot": "https://www.example.com/show/space-patrol/episode-3/", "hero.fanart": "FANART"}
# ...and when a website is (nothing half-watched yet)
SITE_PROPS = {"hero.title": "HiMovies", "hero.info": "Your website", "hero.plot": "https://www.example.com/"}
SAMPLE_ROWS = {
    301: [dict(label="Space Patrol S01E03", thumb=1, progress=1), dict(label="Plan 9", thumb=1, progress=1),
          dict(label="Detour", thumb=1, progress=1)],
    302: [dict(label="HiMovies"), dict(label="example.com"), dict(label="+  Open a website")],
}
EMPTY_ROWS = {301: [], 302: SAMPLE_ROWS[302]}
DEFAULT_ROW = []


def font(name, bold=False):
    size = FONT_SIZES.get(name, 30)
    bold = bold or name.endswith("_title")
    for f in (("segoeuib.ttf", "arialbd.ttf") if bold else ("segoeui.ttf", "arial.ttf")):
        try:
            return ImageFont.truetype(WIN_FONTS + f, size)
        except OSError:
            pass
    return ImageFont.load_default()


def colour(argb, default="FFFFFFFF"):
    argb = (argb or default).strip()
    if len(argb) == 6:
        argb = "FF" + argb
    a, r, g, b = (int(argb[i:i + 2], 16) for i in (0, 2, 4, 6))
    return (r, g, b, a)


def num(el, tag, default=0):
    node = el.find(tag)
    if node is None or node.text is None:
        return default
    text = node.text.strip()
    return text if text == "auto" else int(float(text))


class Ctx:
    def __init__(self, focus, item=None, rows=None, props=None):
        self.focus = focus
        self.item = item or {}
        self.rows = SAMPLE_ROWS if rows is None else rows
        self.props = SAMPLE_PROPS if props is None else props

    def visible(self, el):
        node = el.find("visible")
        return True if node is None else self.cond(node.text.strip())

    def cond(self, text):
        if text.startswith("!"):
            return not self.cond(text[1:])
        m = re.match(r"Control\.HasFocus\((\d+)\)", text)
        if m:
            return int(m.group(1)) == self.focus
        if text == "String.IsEmpty(ListItem.Art(thumb))":
            return not self.item.get("thumb")
        if text == "String.IsEmpty(ListItem.Property(progress))":
            return not self.item.get("progress")
        m = re.match(r"Integer\.IsGreater\(Container\((\d+)\)\.NumItems,0\)", text)
        if m:
            return len(self.rows.get(int(m.group(1)), DEFAULT_ROW)) > 0
        return True

    def text(self, text):
        def info(m):
            key = m.group(1)
            if key.startswith("Window.Property("):
                return self.props.get(key[16:-1], "")
            if key == "ListItem.Label":
                return self.item.get("label", "")
            if key == "ListItem.Art(thumb)":
                return "1" if self.item.get("thumb") else ""
            return ""
        return re.sub(r"\$INFO\[([^\]]+)\]", info, text or "")


class Painter:
    def __init__(self, focus, rows=None, props=None):
        self.img = Image.new("RGBA", (W, H), (0, 0, 0, 255))
        self.focus = focus
        self.rows = SAMPLE_ROWS if rows is None else rows
        self.props = SAMPLE_PROPS if props is None else props
        self.rects = []          # (id, type, x, y, w, h) of every focusable control, for the checker
        self.fits = {}           # scrollbar id -> True when everything it scrolls is already on screen

    # ----- drawing helpers -----
    def layer(self, clip):
        return Image.new("RGBA", (W, H), (0, 0, 0, 0)), clip

    def paste(self, layer, clip):
        x0, y0, x1, y1 = [int(v) for v in clip]
        x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, W), min(y1, H)
        if x1 <= x0 or y1 <= y0:
            return
        self.img.alpha_composite(layer.crop((x0, y0, x1, y1)), (x0, y0))

    def texture(self, node, x, y, w, h, clip, ctx):
        if node is None or w <= 0 or h <= 0:
            return
        name = ctx.text(node.text).strip()
        col = colour(node.get("colordiffuse"))
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        box = (x, y, x + w - 1, y + h - 1)
        if not name:
            return
        if name == "lg_white.png":
            d.rectangle(box, fill=col)
        elif name in ("lg_pill.png", "lg_round.png"):
            d.rounded_rectangle(box, radius=min(h / 2 if name == "lg_pill.png" else 20, h / 2, w / 2), fill=col)
        elif name == "lg_scroll.png":
            sw = max(2, int(w * 16 / 64))
            d.rounded_rectangle((x + (w - sw) // 2, y, x + (w + sw) // 2, y + h - 1), radius=sw / 2, fill=col)
        elif name == "lg_shadow.png":
            d.rounded_rectangle(box, radius=12, fill=(0, 0, 0, 90))
        elif name == "lg_fade_left.png":
            for i in range(w):
                d.line((x + i, y, x + i, y + h), fill=(11, 15, 25, int(255 * max(0, 1 - i / float(w)))))
        elif name == "lg_fade_bottom.png":
            for i in range(h):
                d.line((x, y + i, x + w, y + i), fill=(11, 15, 25, int(255 * i / float(h))))
        elif name == "FANART":
            for i in range(h):
                d.line((x, y + i, x + w, y + i), fill=(70 + i * 60 // h, 50, 90 - i * 40 // h, col[3]))
        elif name == "1":                                   # a poster picture
            d.rectangle(box, fill=(120, 84, 60, 255))
            d.rectangle((x + w * 0.15, y + h * 0.55, x + w * 0.85, y + h * 0.62), fill=(230, 210, 170, 255))
        else:
            path = os.path.join(SKIN, "media", name)
            if os.path.exists(path):
                pic = Image.open(path).convert("RGBA").resize((w, h), Image.LANCZOS)
                if node.get("colordiffuse"):
                    tint = Image.new("RGBA", pic.size, col[:3] + (255,))
                    alpha = pic.getchannel("A").point(lambda v: v * col[3] // 255)
                    tint.putalpha(alpha)
                    pic = tint
                layer.alpha_composite(pic, (x, y))
            else:
                d.rectangle(box, outline=(255, 0, 0, 255), width=3)
                d.text((x + 4, y + 4), "missing " + name, fill=(255, 0, 0, 255))
        self.paste(layer, clip)

    def text(self, el, x, y, w, h, clip, ctx, label=None, color=None, offx=0, offy=0, wrap=False):
        raw = label if label is not None else ctx.text((el.find("label").text if el.find("label") is not None else ""))
        bold = "[B]" in raw
        raw = re.sub(r"\[/?(B|I|COLOR[^\]]*)\]", "", raw)
        if not raw:
            return
        f = font((el.findtext("font") or "font13").strip(), bold)
        col = colour(color or el.findtext("textcolor"))
        align = (el.findtext("align") or "left").strip()
        aligny = (el.findtext("aligny") or "top").strip()
        lines = [raw]
        if wrap or (el.findtext("wrapmultiline") or "").strip() == "true":
            lines, cur = [], ""
            for word in raw.split():
                test = (cur + " " + word).strip()
                if f.getlength(test) > w - 2 * offx and cur:
                    lines.append(cur)
                    cur = word
                else:
                    cur = test
            lines.append(cur)
        line_h = int(f.size * 1.35)
        total = line_h * len(lines)
        ty = y + offy + ((h - total) // 2 if aligny == "center" else 0)
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        inner = (max(clip[0], x), max(clip[1], y), min(clip[2], x + w), min(clip[3], y + h))
        for line in lines:
            # Kodi cuts lines that don't fit with "..."
            while f.getlength(line) > w - offx and len(line) > 1:
                line = line[:-2] + "…"
            lw = f.getlength(line)
            tx = x + offx if align == "left" else (x + (w - lw) / 2 if align == "center" else x + w - lw - offx)
            d.text((tx, ty + (line_h - f.size) // 2 - 4), line, font=f, fill=col)
            ty += line_h
        self.paste(layer, inner)

    # ----- controls -----
    def size_of(self, el, parent_w, parent_h):
        w, h = num(el, "width", parent_w), num(el, "height", parent_h)
        if w == "auto":
            f = font((el.findtext("font") or "font13").strip())
            label = re.sub(r"\[/?B\]", "", el.findtext("label") or "")
            w = int(f.getlength(label) + 2 * num(el, "textoffsetx", 0))
            mx = el.find("width").get("max")
            w = min(w, int(mx)) if mx else w
        return w, h

    def control(self, el, ox, oy, pw, ph, clip, ctx, at=None):
        if not ctx.visible(el):
            return
        kind = el.get("type")
        cid = int(el.get("id")) if el.get("id") else None
        w, h = self.size_of(el, pw, ph)
        x, y = at if at else (ox + num(el, "left"), oy + num(el, "top"))
        if kind in ("button", "fixedlist", "list", "scrollbar") and ctx.item == {}:
            self.rects.append((cid, kind, x, y, w, h))
        if kind == "group":
            for child in el.findall("control"):
                self.control(child, x, y, w, h, clip, ctx)
        elif kind == "grouplist":
            inner = (max(clip[0], x), max(clip[1], y), min(clip[2], x + w), min(clip[3], y + h))
            gap = num(el, "itemgap", 0)
            kids = [c for c in el.findall("control") if ctx.visible(c)]
            sizes = [self.size_of(c, w, h) for c in kids]
            if el.findtext("orientation", "vertical").strip() == "horizontal":
                total = sum(s[0] for s in sizes) + gap * (len(kids) - 1)
                pos = x + (w - total if (el.findtext("align") or "").strip() == "right" and total < w else 0)
                for c, s in zip(kids, sizes):
                    self.control(c, 0, 0, w, h, inner, ctx, at=(pos, y))
                    pos += s[0] + gap
            else:
                if el.findtext("pagecontrol"):
                    total = sum(s[1] for s in sizes) + gap * max(len(kids) - 1, 0)
                    self.fits[int(el.findtext("pagecontrol"))] = total <= h
                # like Kodi: scroll just enough for the highlighted row to be fully on screen
                pos, offset = y, 0
                for c, s in zip(kids, sizes):
                    if any(n.get("id") == str(ctx.focus) for n in c.iter("control")) and pos + s[1] > y + h:
                        offset = pos + s[1] - (y + h)
                    pos += s[1] + gap
                pos = y - offset
                for c, s in zip(kids, sizes):
                    self.control(c, x, 0, w, s[1], inner, ctx, at=(x, pos))
                    pos += s[1] + gap
        elif kind == "image":
            self.texture(el.find("texture"), x, y, w, h, clip, ctx)
        elif kind in ("label", "textbox"):
            self.text(el, x, y, w, h, clip, ctx, wrap=kind == "textbox")
        elif kind == "button":
            focused = cid == ctx.focus
            self.texture(el.find("texturefocus" if focused else "texturenofocus"), x, y, w, h, clip, ctx)
            self.text(el, x, y, w, h, clip, ctx, label=ctx.text(el.findtext("label")),
                      color=el.findtext("focusedcolor") if focused else el.findtext("textcolor"),
                      offx=num(el, "textoffsetx", 0), offy=num(el, "textoffsety", 0))
        elif kind in ("fixedlist", "list"):
            inner = (max(clip[0], x), max(clip[1], y), min(clip[2], x + w), min(clip[3], y + h))
            items = ctx.rows.get(cid, DEFAULT_ROW)
            item_layout, focus_layout = el.find("itemlayout"), el.find("focusedlayout")
            iw = int(item_layout.get("width"))
            ih = int(item_layout.get("height"))
            for i, item in enumerate(items):
                layout = focus_layout if (i == 0 and cid == ctx.focus) else item_layout
                ictx = Ctx(ctx.focus, item, ctx.rows, ctx.props)
                for child in layout.findall("control"):
                    self.control(child, x + i * iw, y, iw, ih, inner, ictx)
        elif kind == "scrollbar":
            if self.fits.get(cid) and (el.findtext("showonepage") or "").strip() == "false":
                return           # like Kodi: no scrollbar when there's nothing to scroll
            self.texture(el.find("texturesliderbackground"), x, y, w, h, clip, ctx)
            self.texture(el.find("texturesliderbar"), x, y, w, int(h * 0.45), clip, ctx)

    def window(self, path):
        root = ET.parse(path).getroot()
        ctx = Ctx(self.focus, rows=self.rows, props=self.props)
        for el in root.find("controls").findall("control"):
            self.control(el, 0, 0, W, H, (0, 0, W, H), ctx)
        return self


def layout_rects(path, focus=301, rows=None):
    return Painter(focus, rows).window(path).rects


def main():
    os.makedirs(OUT, exist_ok=True)
    xml_dir = os.path.join(SKIN, "1080i")
    shots = [("linkgrabber-home.xml", 301, SAMPLE_ROWS, SAMPLE_PROPS, "home-tv.png"),
             ("linkgrabber-home-phone.xml", 301, SAMPLE_ROWS, SAMPLE_PROPS, "home-phone.png"),
             ("linkgrabber-home-phone.xml", 106, SAMPLE_ROWS, SAMPLE_PROPS, "home-phone-back-focused.png"),
             ("linkgrabber-home.xml", 302, EMPTY_ROWS, SITE_PROPS, "home-tv-empty.png"),
             ("linkgrabber-home-phone.xml", 302, EMPTY_ROWS, SITE_PROPS, "home-phone-empty.png")]
    for name, focus, rows, props, png in shots:
        img = Painter(focus, rows, props).window(os.path.join(xml_dir, name)).img.convert("RGB")
        img.save(os.path.join(OUT, png))
        print("wrote", png)
        if png == "home-phone.png":
            img.resize((2400, 1080), Image.LANCZOS).save(os.path.join(OUT, "home-phone-wide.png"))
            print("wrote home-phone-wide.png")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        OUT = sys.argv[1]
    main()
