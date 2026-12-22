"""Makes the home screen's four layouts from one design:  python tests/make_home_xml.py
   linkgrabber-home.xml (TV / computer), linkgrabber-home-phone.xml, linkgrabber-home-tablet.xml,
   linkgrabber-home-iphone.xml (iPhones with a notch: Kodi squeezes its screens into the space beside it)

Kodi stretches an add-on's 1920x1080 screen to fill whatever screen it's on, which makes everything on a
phone 22% too wide (all but the letters: Kodi corrects those itself). So each layout is designed at its
screen's real shape (2340, 2130, 1920 or 1440 wide) and its sideways sizes are squeezed to fit 1920 as they're
written; Kodi's stretch then puts them back exactly right.

Control ids (home.py uses them): 106 Back  101 Search  104 List  105 Settings  110 the main button
102 Open a website  301 Continue watching  302 Your websites"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "..", "plugin.video.linkgrabber", "resources", "skins", "Default", "1080i")
LAYOUTS = {"linkgrabber-home.xml": 1920, "linkgrabber-home-phone.xml": 2340, "linkgrabber-home-tablet.xml": 1440,
           "linkgrabber-home-iphone.xml": 2130}
BACK, INK, SOFT, RED = "FF0C0C10", "FFFFFFFF", "FFB9B9C3", "FFF5333F"
CARD_W, CARD_H, SITE_W, SITE_H, GAP = 420, 236, 380, 168, 24
HERO = "!String.IsEmpty(Window.Property(hero.resume))"


squeeze = 1.0                     # set for each layout by home_xml()


def x(value):
    return int(round(value * squeeze))


def box(left, top, width, height):
    return "<left>%d</left><top>%d</top><width>%d</width><height>%d</height>" % (x(left), top, x(width), height)


def image(where, texture, extra=""):
    return '\n<control type="image">%s%s%s</control>' % (box(*where), texture, extra)


def label(where, font, colour, text, extra=""):
    return ('\n<control type="label">%s<font>%s</font><textcolor>%s</textcolor><aligny>center</aligny>'
            '<label>%s</label>%s</control>' % (box(*where), font, colour, text, extra))


def nav(**to):
    return "".join("<%s>%d</%s>" % (k, v, k) for k, v in to.items() if v)


def round_button(bid, icon, left, **to):
    """A round icon, 128 to touch and 100 to look at. It turns white when highlighted."""
    out = ('\n<control type="button" id="%d">%s<label></label><texturefocus>lg_blank.png</texturefocus>'
           '<texturenofocus>lg_blank.png</texturenofocus>%s</control>' % (bid, box(left - 4, 18, 128, 132), nav(**to)))
    on, off = "<visible>Control.HasFocus(%d)</visible>" % bid, "<visible>!Control.HasFocus(%d)</visible>" % bid
    circle = (left + 10, 34, 100, 100)
    out += image(circle, '<texture colordiffuse="33FFFFFF">lg_circle.png</texture>', off)
    out += image(circle, '<texture colordiffuse="FFFFFFFF">lg_circle.png</texture>', on)
    glyph = (left + 36, 60, 48, 48)
    out += image(glyph, '<texture colordiffuse="%s">%s</texture>' % (INK, icon), off)
    out += image(glyph, '<texture colordiffuse="%s">%s</texture>' % (BACK, icon), on)
    return out


def big_button(bid, text, icon, left, width, main, visible="", **to):
    fill, ink = ("E6FFFFFF", BACK) if main else ("40FFFFFF", INK)
    shape = "lg_button_%d.png" % width
    parts = ('\n<control type="button" id="%d">%s<label></label><texturefocus colordiffuse="FFFFFFFF">%s</texturefocus>'
             '<texturenofocus colordiffuse="%s">%s</texturenofocus>%s</control>' % (
                 bid, box(0, 0, width, 128), shape, fill, shape, nav(**to)))
    on, off = "<visible>Control.HasFocus(%d)</visible>" % bid, "<visible>!Control.HasFocus(%d)</visible>" % bid
    for colour, when in ((BACK, ""),) if main else ((BACK, on), (ink, off)):
        parts += image((34, 40, 48, 48), '<texture colordiffuse="%s">%s</texture>' % (colour, icon), when)
        parts += label((100, 0, width - 116, 128), "font37", colour, text, when)
    return '\n<control type="group">%s%s%s\n</control>' % (
        box(left, 296, width, 128), "<visible>%s</visible>" % visible if visible else "", parts)


def card(cid, w, h, mask, ring, focused):
    """One picture card. The highlight only shows on the row being used."""
    has_picture = "<visible>!String.IsEmpty(ListItem.Art(thumb))</visible>"
    out = image((4, 4, w, h), '<texture colordiffuse="FF25252E">%s</texture>' % mask)
    out += image((4, 4, w, h), '<aspectratio>scale</aspectratio><fadetime>200</fadetime>'
                 '<texture background="true">$INFO[ListItem.Art(thumb)]</texture>')
    if cid == 301:
        out += image((4, 4, w, h), '<texture colordiffuse="F0000000">lg_shade_bottom.png</texture>')
        out += label((28, h - 82, w - 48, 44), "font14", INK, "$INFO[ListItem.Label]")
        out += ('\n<control type="progress">%s<info>ListItem.PercentPlayed</info>'
                '<texturebg colordiffuse="59FFFFFF">lg_white.png</texturebg><lefttexture></lefttexture>'
                '<midtexture colordiffuse="%s">lg_white.png</midtexture><righttexture></righttexture>'
                '<overlaytexture></overlaytexture></control>' % (box(28, h - 28, w - 48, 8), RED))
    else:
        plus = "<visible>String.IsEqual(ListItem.Property(action),type)</visible>"
        site = "<visible>!String.IsEqual(ListItem.Property(action),type)</visible>"
        out += image((4, 4, w, h), '<texture colordiffuse="A6000000">lg_white.png</texture>', has_picture)
        out += image((28, h // 2 - 20, 48, 48), '<texture colordiffuse="%s">lg_plus.png</texture>' % INK, plus)
        out += label((92, 4, w - 104, h), "font14", INK, "$INFO[ListItem.Label]", plus)
        out += label((24, 4, w - 40, h), "font14", INK, "$INFO[ListItem.Label]", "<align>center</align>" + site)
    # rounds the picture's corners off, by painting them in the background's colour
    out += image((4, 4, w, h), '<texture colordiffuse="%s">%s</texture>' % (BACK, mask.replace("mask", "corners")))
    if focused:
        out += image((0, 0, w + 8, h + 8), "<texture>%s</texture>" % ring,
                     "<visible>Control.HasFocus(%d)</visible>" % cid)
    return out


def row(cid, title, top, width, margin, w, h, up, down, extra=""):
    item = x(w + GAP)
    mask, ring = ("lg_mask_card.png", "lg_ring_card.png") if cid == 301 else ("lg_mask_site.png", "lg_ring_site.png")
    return ('%s\n<control type="list" id="%d">%s<orientation>horizontal</orientation>'
            '<scrolltime tween="cubic" easing="out">260</scrolltime>%s%s'
            '\n<itemlayout width="%d" height="%d">%s\n</itemlayout>'
            '\n<focusedlayout width="%d" height="%d">%s\n</focusedlayout>\n</control>' % (
                label((margin, top, 900, 52), "font37", INK, "[B]%s[/B]" % title, extra),
                cid, box(margin - 4, top + 60, width - margin + 4, h + 8), nav(onup=up, ondown=down), extra,
                item, h + 8, card(cid, w, h, mask, ring, False), item, h + 8, card(cid, w, h, mask, ring, True)))


def home_xml(width):
    global squeeze
    squeeze = 1920.0 / width
    margin = 120 if width > 2200 else 70            # clear of a phone's camera (Kodi does that itself on iPhones)
    right = width - margin
    text_w = min(1100, width - 2 * margin)
    empty = "!Integer.IsGreater(Container(301).NumItems,0)"
    some = "<visible>Integer.IsGreater(Container(301).NumItems,0)</visible>"
    picture = "$INFO[Window.Property(hero.fanart)]"
    pic_left = width * 38 // 100
    body = image((0, 0, width, 1080), '<texture colordiffuse="%s">lg_white.png</texture>' % BACK)
    body += image((pic_left, 0, width - pic_left, 500), '<aspectratio aligny="top">scale</aspectratio>'
                  '<fadetime>350</fadetime><texture background="true" colordiffuse="B3FFFFFF">%s</texture>' % picture)
    body += image((pic_left - 2, 0, (width - pic_left) * 7 // 10, 502),
                  '<texture colordiffuse="%s">lg_shade_left.png</texture>' % BACK)
    body += image((pic_left - 2, 200, width - pic_left + 2, 302),
                  '<texture colordiffuse="%s">lg_shade_bottom.png</texture>' % BACK)
    body += round_button(106, "lg_icon_back.png", margin - 10, onright=101, ondown=110)
    body += round_button(101, "lg_icon_search.png", right - 370, onleft=106, onright=104, ondown=110)
    body += round_button(104, "lg_icon_list.png", right - 240, onleft=101, onright=105, ondown=110)
    body += round_button(105, "lg_icon_settings.png", right - 110, onleft=104, ondown=110)
    body += label((margin, 164, text_w, 76), "font52_title", INK, "$INFO[Window.Property(hero.title)]")
    body += label((margin, 240, text_w, 44), "font14", SOFT, "$INFO[Window.Property(hero.info)]")
    body += big_button(110, "$INFO[Window.Property(hero.button)]", "lg_play.png", margin, 300, True, HERO,
                       onright=102).replace("<onright>102</onright>", """<onright>102</onright>
<onup condition="HERO">101</onup><onup condition="!HERO">102</onup>
<ondown condition="HERO">301</ondown><ondown condition="!HERO">102</ondown>""".replace("HERO", "[" + HERO + "]"))
    # with nothing to resume, opening a website is the main thing to do and takes the first place
    body += ('\n<control type="group"><left>0</left><top>0</top>'
             '<animation effect="slide" end="%d,0" time="0" condition="!%s">Conditional</animation>'
             '%s\n</control>' % (x(-324), "[" + HERO + "]",
                                 big_button(102, "Open a website", "lg_plus.png", margin + 324, 420, False, "",
                                            onup=101, onleft=110, ondown=301)))
    body += row(301, "Continue watching", 446, width, margin, CARD_W, CARD_H, 110, 302, some)
    body += label((margin, 446, 900, 52), "font37", INK, "[B]Continue watching[/B]", "<visible>%s</visible>" % empty)
    body += image((margin, 510, 2 * CARD_W + GAP, CARD_H),
                  '<texture colordiffuse="FF17171D">lg_button_864.png</texture>', "<visible>%s</visible>" % empty)
    body += label((margin, 510, 2 * CARD_W + GAP, CARD_H), "font14", SOFT, "Videos you start will wait for you here",
                  "<align>center</align><visible>%s</visible>" % empty)
    body += row(302, "Your websites", 776, width, margin, SITE_W, SITE_H, 301, 0)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<!-- Made by tests/make_home_xml.py - edit that and run it again rather than editing this file. -->\n'
            '<window>\n<defaultcontrol always="true">110</defaultcontrol>\n<controls>\n<control type="group">'
            '<left>0</left><top>0</top><width>1920</width><height>1080</height>%s\n</control>\n</controls>\n</window>\n'
            % body)


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else OUT_DIR
    os.makedirs(target, exist_ok=True)
    for name, width in LAYOUTS.items():
        with open(os.path.join(target, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(home_xml(width))
        print("written", name)
