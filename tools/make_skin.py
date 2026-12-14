#!/usr/bin/env python3
"""Gatez skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

The PEDAL page: on the left the pedal upright, drawn from the RV-2 Digital Reverb's front photo (briefs/Gatez-ref/): a
gunmetal compact enclosure with a narrower upper housing, the black control panel with four cream knobs with a black
line (E.LEVEL, PRE EQ, TIME, MODE), the numbered mode boxes and the boxed mode legend, the CHECK lamp, jack legends,
the two-line wordmark and the rubber pedal pad. Our spin: the maker's logo moulded in the pad becomes our record crate
and GREASYCRATEZ, and the wordmark reads "Gated / Gatez" with GZ-2. No brand, logo or product name of the real pedal.
Reskin 2026-12-10 (0.1.1): the paint and the pad are lit height maps (relief), the knobs show their knurled wall as in
the photo, the wordmark's letters are drawn here in the real mark's style (glyph / wordmark_mask), the print is a bold
wide grotesque, and the pedal sits 12 px under the page top. See docs/DESIGN.md, "Reskin 2026-12-10".

On the right, the deck (ours, labelled so): three Q-Link columns in the pedal's own colours,
  A  REVERB  E.Level, Time, Mode, Pre EQ
  B  GATE    Shape, Hold, Threshold, Snap
  C  SPACE   Pre-Delay, Width, Lo Cut, Level
and a picture panel, THE ENVELOPE, that draws the reverb's level over time for the chosen mode (and, in Gate mode,
for the chosen shape), a live time readout and one big EFFECT key. The face knobs turn too (touch), and the whole
rubber pad is the pedal switch.

BENT: the circuit-bent reverb board (tools/bent_board.py, shared by the family; tools/bent_spec.py), two Q-Link
columns: Feed, Tilt, Chatter, Drift | Crush, Leak, Chip, BEND.

One layout table drives both the TUI.json and the preview renders, so the previews show exactly the geometry the MPC
gets (text is approximate: the MPC draws live values in Titillium Web).

Usage:  make_skin.py <build/params.json> <out skins dir> [--preview <dir>] [--marker-font <path, mock-ups only>]
"""
import argparse
import json
import math
import os
import random
import shutil
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
sys.path.insert(0, os.path.join(HERE, "..", "src"))
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, menu_overlay_data, overlay_component)
import bent_board  # noqa: E402  the BENT page, shared look across the GreasyCratez family
import bent_spec   # noqa: E402
import gc_mark     # noqa: E402  the Greasy.wtf mark

FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")
FONT_MONT = os.path.join(HERE, "fonts", "Montserrat-VF.ttf")          # OFL
FONT_JURA = os.path.join(HERE, "fonts", "Jura-VF.ttf")                # OFL (the model code under the wordmark)
FONT_NAME = "Titillium Web"

# ------------------------------------------------------------------------------------------------------------------
# Parameters: a mirror of src/gate_params.h (checked against build/params.json)
# ------------------------------------------------------------------------------------------------------------------
PARAMS = ["Level", "E.Level", "Pre EQ", "Time", "Mode", "Effect On", "Shape", "Hold", "Threshold", "Snap", "Pre-Delay",
          "Width", "Lo Cut", "Crush", "Drift", "Feed", "Leak", "Chatter", "Tilt", "Chip", "Bend"]
P = {n: i for i, n in enumerate(PARAMS)}
CHOICES = {"Mode": ["Room", "Hall 1", "Hall 2", "Plate", "Delay", "Gate"],
           "Shape": ["Gate", "Nonlin", "Reverse", "Duck"],
           "Chip": ["Stock", "Flip", "Dice"]}
BOOLS = ["Effect On", "Bend"]
RANGES = {}


def H(name):
    return "Parameter %d" % P[name]


# ------------------------------------------------------------------------------------------------------------------
# Palette (sampled from the photo) and geometry
# ------------------------------------------------------------------------------------------------------------------
GUN = (92, 91, 97)            # the gunmetal paint (the photo is sunlit and lighter; ours is kept satin and darker)
GUN_HI = (134, 134, 141)
GUN_LO = (50, 49, 55)
GUN_EDGE = (20, 20, 24)
PANEL = (13, 13, 15)
PRINT_W = (238, 236, 228)        # print on the black panel
PRINT_C = (232, 230, 220)        # cream print on the gunmetal (the real lettering is off-white)
CREAM = (233, 221, 187)          # the knob caps (sampled 231, 219, 186)
RUBBER = (40, 41, 44)
CHIP = (188, 195, 202)           # bare primer where the paint has chipped
LED_RED = (255, 24, 48)
LED_UNLIT = (78, 16, 22)
BG_TOP, BG_BOT = (40, 41, 44), (14, 15, 17)
DECK = (16, 16, 19)
ACCENT = (226, 78, 178)          # fuchsia, the BENT mask's colour
ACCENT_HI = (255, 150, 220)
ECHO_L = (236, 224, 190)         # the delay's left echoes (the knob cream), so the legend has four colours
VAL_COL = (238, 240, 240)
W, HT = 1280, 628
SS = 4

# the pedal: photo coordinates (body x 210..1050, y 150..1600 of a 1280 x 1707 photo) mapped onto the screen. The
# pedal starts 12 px under the page top (2026-12-10 reskin: it used to touch it).
PX, PY, PW, PH = 34, 12, 334, 580


def gx(x):
    return PX + (x - 210) / 840.0 * PW


def gy(y):
    return PY + (y - 150) / 1450.0 * PH


KCAP = 23                                      # cream cap radius, px
KSKIRT = 26                                    # black knurled skirt radius
KDROP = 7                                      # the skirt's centre sits this far under the cap's (seen from the front)
KSIZE = 68                                     # face knob frame (square); the cap's centre is at (KSIZE / 2, KCY)
KCY = 27
KC = {"E.Level": (96, 94), "Pre EQ": (165, 94), "Time": (234, 94), "Mode": (306, 94)}   # cap centres, screen px
LED_C = (200, 46)
HOUSING = (260, 150, 1000, 625)                # the upper housing, photo coordinates (88 % of the body's width)
BODY = (210, 612, 1050, 1600)                  # the lower body
PANEL_PH = (277, 168, 983, 592)                # the black panel
PAD_PH = (262, 1085, 1010, 1560)               # the rubber pad
MODE_ANGLES = [-120, -90, -60, -30, 0, 30]     # the MODE switch: six detents 30 degrees apart, 1 at eight o'clock
MODE_BOX = {2: (262, 45), 3: (276, 45), 4: (292, 45), 5: (306, 45), 6: (320, 45), 1: (264, 130)}   # the number boxes

# the deck
DX0, DX1 = 392, 1270
COL_CX = (482, 658, 834)
ROW_CY = (116, 248, 380, 512)
DKNOB = 72
NAME_DY = 13
PILL_DY = 26
VAL_H = 22
CELL_W = 140
CARD_X0, CARD_X1 = 930, 1258
DISP = (942, 58, 304, 206)     # the envelope picture (x, y, w, h)
KEY_BOX = (946, 470, 296, 112)
TIME_BOX = (946, 404, 296, 44)

def font(path, size):
    return ImageFont.truetype(path, size)


def mont(size, weight=800):
    f = ImageFont.truetype(FONT_MONT, size)
    try:
        f.set_variation_by_axes([weight])
    except Exception:
        pass
    return f


def rgba(rgb, a=255):
    return tuple(rgb) + (a,)


def argb(rgb, a=255):
    return "%02x%02x%02x%02x" % (a, rgb[0], rgb[1], rgb[2])


def mix(c1, c2, t):
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


def tracked(d, xy, text, fnt, fill, track=1.5, anchor="mm"):
    """Text with letter spacing. anchor 'mm' = centred on xy, 'lm' = left, 'rm' = right."""
    widths = [d.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + track * (len(text) - 1)
    x = xy[0] - total / 2 if anchor[0] == "m" else (xy[0] - total if anchor[0] == "r" else xy[0])
    asc, desc = fnt.getmetrics()
    y = xy[1] - (asc + desc) / 2 + desc * 0.35 if anchor[1] == "m" else xy[1]
    for ch, w_ in zip(text, widths):
        d.text((x, y), ch, font=fnt, fill=fill)
        x += w_ + track
    return total


def downsample(im, w, h):
    return im.resize((w, h), Image.LANCZOS)


def linear(w, h, c1, c2, angle_deg=90):
    a = math.radians(angle_deg)
    dx, dy = math.cos(a), math.sin(a)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    proj = xx * dx + yy * dy
    lo, hi = proj.min(), proj.max()
    t = ((proj - lo) / max(1e-6, hi - lo))[:, :, None]
    c1a, c2a = np.array(c1, np.float32), np.array(c2, np.float32)
    return Image.fromarray(np.clip(c1a + (c2a - c1a) * t, 0, 255).astype(np.uint8), "RGB")


def radial(size, inner, outer, centre=(0.5, 0.5), power=1.0):
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    r = np.hypot(xx - centre[0] * size, yy - centre[1] * size) / (size / 2)
    t = (np.clip(r, 0, 1) ** power)[:, :, None]
    a, b = np.array(inner, np.float32), np.array(outer, np.float32)
    return Image.fromarray(np.clip(a + (b - a) * t, 0, 255).astype(np.uint8), "RGB")


def circle_mask(size, r, cx=None, cy=None):
    m = Image.new("L", (size, size), 0)
    cx = size / 2 if cx is None else cx
    cy = size / 2 if cy is None else cy
    ImageDraw.Draw(m).ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    return m


def noise(w, h, seed, blur=0.0, amp=1.0):
    rng = np.random.default_rng(seed)
    n = rng.normal(0, 1, (h, w)).astype(np.float32)
    if blur > 0:
        im = Image.fromarray(np.clip(n * 40 + 128, 0, 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(blur))
        n = (np.asarray(im, np.float32) - 128) / 40
    return n * amp


def pointer_bar(d, cx, cy, ang_deg, r0, r1, w, col=(246, 246, 244, 255)):
    a = math.radians(ang_deg - 90)
    ux, uy = math.cos(a), math.sin(a)
    nx, ny = -uy, ux
    p = [(cx + ux * r0 + nx * w / 2, cy + uy * r0 + ny * w / 2), (cx + ux * r1 + nx * w / 2, cy + uy * r1 + ny * w / 2),
         (cx + ux * r1 - nx * w / 2, cy + uy * r1 - ny * w / 2), (cx + ux * r0 - nx * w / 2, cy + uy * r0 - ny * w / 2)]
    d.polygon(p, fill=col)
    d.ellipse([cx + ux * r1 - w / 2, cy + uy * r1 - w / 2, cx + ux * r1 + w / 2, cy + uy * r1 + w / 2], fill=col)
    d.ellipse([cx + ux * r0 - w / 2, cy + uy * r0 - w / 2, cx + ux * r0 + w / 2, cy + uy * r0 + w / 2], fill=col)


def led_strip(size, colours):
    """The CHECK lamp: a small domed lens set in the black panel. Frame 0 = off (unlit), 1 = on (red).
    A colour of None draws the unlit lens (2026-12-10: off used to be a lit green, so the lamp read "on" both ways)."""
    big = size * SS
    c = big / 2
    strip = Image.new("RGBA", (size, size * len(colours)), (0, 0, 0, 0))
    for fi, col in enumerate(colours):
        im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        unlit = col is None
        if unlit:
            col = LED_UNLIT
        else:
            glow = Image.new("RGBA", (big, big), (0, 0, 0, 0))
            ImageDraw.Draw(glow).ellipse([c - big * 0.46, c - big * 0.46, c + big * 0.46, c + big * 0.46], fill=rgba(col, 120))
            im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(big * 0.09)))
        d = ImageDraw.Draw(im)
        d.ellipse([c - big * 0.25, c - big * 0.25, c + big * 0.25, c + big * 0.25], fill=(10, 10, 10, 255))
        lens = radial(big, mix(col, (255, 255, 255), 0.18 if unlit else 0.55), mix(col, (0, 0, 0), 0.45 if unlit else 0.25),
                      centre=(0.44, 0.40), power=0.9)
        im.paste(lens, (0, 0), circle_mask(big, big * 0.21, c, c))
        d = ImageDraw.Draw(im)
        d.ellipse([c - big * 0.11, c - big * 0.14, c - big * 0.02, c - big * 0.06], fill=(255, 255, 255, 110 if unlit else 190))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def blank(w, h):
    return Image.new("RGBA", (w, h), (0, 0, 0, 0))


def rubber_pad(w, h, seed, radius=16, ridge=True):
    """A rubber pad seen from above: fine stipple, a raised lip along the top edge, soft shading."""
    big_w, big_h = w * 2, h * 2
    base = np.zeros((big_h, big_w, 3), np.float32) + np.array(RUBBER, np.float32)
    yy = np.linspace(0, 1, big_h, dtype=np.float32)[:, None]
    base += (6 - 12 * yy)[:, :, None]                                     # a little lighter at the top
    n = noise(big_w, big_h, seed, blur=0.7, amp=3.2)
    base += n[:, :, None]
    im = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    m = Image.new("L", (big_w, big_h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, big_w - 1, big_h - 1], radius=radius * 2, fill=255)
    out = Image.new("RGBA", (big_w, big_h), (0, 0, 0, 0))
    out.paste(im, (0, 0), m)
    d = ImageDraw.Draw(out, "RGBA")
    d.rounded_rectangle([1, 1, big_w - 2, big_h - 2], radius=radius * 2, outline=(76, 80, 86, 230), width=3)
    d.rounded_rectangle([5, 5, big_w - 6, big_h - 6], radius=radius * 2 - 4, outline=(18, 19, 22, 200), width=3)
    if ridge:
        d.line([(radius * 2, 8), (big_w - radius * 2, 8)], fill=(96, 100, 108, 150), width=3)
    return downsample(out, w, h)


def emboss_text(im, xy, text, fnt, track=2.0, anchor="mm", depth=1, outline=True):
    """Tone-on-tone moulded letters (outlined, like the logo moulded into the pedal's rubber)."""
    w, h = im.size
    m = Image.new("L", (w, h), 0)
    tracked(ImageDraw.Draw(m), xy, text, fnt, 255, track=track, anchor=anchor)
    emboss_mask(im, m, depth, outline)


def emboss_mask(im, m, depth=1, outline=True, gain=1.0):
    if outline:
        edge = ImageChops.subtract(m.filter(ImageFilter.MaxFilter(5)), m.filter(ImageFilter.MinFilter(3)))
    else:
        edge = m
    dark = Image.new("RGBA", im.size, (8, 9, 11, 0))
    dark.putalpha(edge.point(lambda v: int(v * 0.85)))
    lite = Image.new("RGBA", im.size, (92 + int(40 * (gain - 1)), 96 + int(40 * (gain - 1)), 104 + int(40 * (gain - 1)), 0))
    lite.putalpha(ImageChops.offset(edge, -depth, -depth).point(lambda v: int(min(255, v * 0.55 * gain))))
    im.alpha_composite(lite)
    im.alpha_composite(dark)


def crate_mask(w, h, x, y, s):
    """Our record crate icon as a mask: a slatted crate with two record sleeves sticking out."""
    m = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(m)
    d.rectangle([x + 2 * s, y + 6 * s, x + 30 * s, y + 12 * s], fill=255)               # sleeves
    d.rectangle([x + 6 * s, y + 2 * s, x + 26 * s, y + 8 * s], fill=255)
    d.rectangle([x, y + 11 * s, x + 32 * s, y + 32 * s], fill=255)                     # the crate
    for k in range(3):
        d.rectangle([x + 3 * s, y + (15 + k * 6) * s, x + 29 * s, y + (16.5 + k * 6) * s], fill=0)   # slats
    d.rounded_rectangle([x + 11 * s, y + 13 * s, x + 21 * s, y + 16 * s], radius=s, fill=0)          # hand hole
    return m


def jack(im, x, y, side, kind):
    """A jack on the enclosure's side, seen from above: a chrome hex nut and threaded barrel, or a dark knurled sleeve."""
    d = ImageDraw.Draw(im, "RGBA")
    sg = -1 if side == "L" else 1

    def block(o0, o1, hh, c1, c2, rad):
        xa, xb = sorted((x + sg * o0, x + sg * o1))
        g = linear(int(xb - xa) + 1, int(hh), c1, c2, 90).convert("RGBA")
        m = Image.new("L", g.size, 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, g.width - 1, g.height - 1], radius=rad, fill=255)
        im.paste(g, (int(xa), int(y - hh / 2)), m)
        d.rounded_rectangle([xa, y - hh / 2, xb, y + hh / 2], radius=rad, outline=(70, 70, 76, 255), width=1)
        return xa, xb

    if kind == "chrome":
        xa, xb = block(-3, 9, 34, (246, 246, 248), (112, 112, 118), 3)        # the hex nut
        for yy in (y - 9, y + 9):
            d.line([(xa + 1, yy), (xb - 1, yy)], fill=(130, 130, 138, 220), width=1)
        xa, xb = block(9, 19, 24, (230, 230, 234), (104, 104, 110), 3)        # the threaded barrel
        for k in range(4):
            xx = xa + 2 + k * (xb - xa - 4) / 3
            d.line([(xx, y - 11), (xx, y + 11)], fill=(120, 120, 128, 200), width=1)
    else:
        xa, xb = block(-3, 13, 24, (120, 122, 128), (30, 30, 34), 4)
        for k in range(6):
            yy = y - 10 + k * 4
            d.line([(xa + 1, yy), (xb - 1, yy)], fill=(100, 102, 110, 170), width=1)


def label(kind, colour, height, just="horizontallyCentred verticallyCentred", style="SemiBold", text=None, handle="Data"):
    pairs = [("version", 1),
             ("textStyle", obj(("version", 1),
                               ("font", obj(("version", 1), ("name", FONT_NAME), ("style", style), ("height", float(height)))),
                               ("colour", colour), ("justification", just), ("case", "Original"))),
             ("type", kind), ("handleName", handle)]
    if text is not None:
        pairs.append(("text", text))
    return Obj(pairs)


def focus_child(w, h, accent=(255, 255, 255)):
    return entry("focus", "Focus", obj(("version", 1), ("backgroundColour", "18ffffff"), ("outlineColour", argb(accent)),
                                       ("backgroundInset", 2.0), ("outlineThickness", 1.0)),
                 "0 0 %d %d" % (w, h), "No", "Show", "WhenFocussed")


def acts(overlay, qlink=True, double_click=True):
    a = []
    if qlink:
        a.append(action("Mouse Down", "Q-Link", "Data", ""))
    if double_click:
        a.append(action("Double Click", "Show Overlay", "Data", overlay))
    a.append(action("Enter Pressed", "Show Overlay", "Data", overlay))
    return a


def knob_cell_def(strip, size, frames):
    """Deck knob + value readout (the name is printed in the background between them)."""
    w, h = CELL_W, size + PILL_DY + VAL_H
    kx = (w - size) // 2
    children = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(strip, frames), "%d 0 %d %d" % (kx, size, size), "No", "Show", "Always"),
                entry("value", "Label", label("Value", argb(VAL_COL), 19.0), "%d %d %d %d" % ((w - 118) // 2, size + PILL_DY - 1, 118, VAL_H),
                      "No", "Show", "Always")]
    return component_definition(acts("knob overlay"), children, "00000000")


def face_knob_def(strip, size, frames):
    children = [focus_child(size, size),
                entry("knob", "Knob", knob_filmstrip_data(strip, frames), "0 0 %d %d" % (size, size), "No", "Show", "Always")]
    return component_definition(acts("knob overlay"), children, "00000000")


def readout_def(w, h):
    children = [entry("value", "Label", label("Value", argb(VAL_COL), 24.0), "0 0 %d %d" % (w, h), "No", "Show", "Always")]
    return component_definition([action("Mouse Down", "Q-Link", "Data", "")], children, "00000000")


def frames_of(p):
    return len(CHOICES[p]) if p in CHOICES else 127


def widget_box(wd):
    k = wd["kind"]
    if k == "knob":
        return wd["cx"] - CELL_W // 2, wd["cy"] - wd["size"] // 2, CELL_W, wd["size"] + PILL_DY + VAL_H
    if k in ("face", "led"):
        return wd["x"], wd["y"], wd["size"], wd["size"]
    return wd["x"], wd["y"], wd["w"], wd["h"]


def column_qrect(col, gap=8):
    """A column's Q-Link frame: fitted round its own cells sideways, the same top and bottom for every column."""
    boxes = [widget_box(wd) for wd in deck_widgets() if wd.get("col") == col]
    every = [widget_box(wd) for wd in deck_widgets() if wd.get("col") is not None]
    l = min(b[0] for b in boxes) - gap
    t = min(b[1] for b in every) - gap
    r = max(b[0] + b[2] for b in boxes) + gap
    btm = max(b[1] + b[3] for b in every) + gap
    return "%d %d %d %d" % (l, t, r - l, btm - t)


def pedal_qrects():
    return [column_qrect(c) for c in range(3)]


def frame(img, k, frames):
    hh = img.height // frames
    return img.crop((0, k * hh, img.width, (k + 1) * hh))


def check_params(params_json):
    with open(params_json, encoding="utf-8") as f:
        params = json.load(f)["params"]
    names = [p["name"] for p in params]
    if names != PARAMS:
        for i, (a, b) in enumerate(zip(names, PARAMS)):
            if a != b:
                sys.exit('make_skin: parameter %d is "%s", the skin expects "%s"' % (i, a, b))
        sys.exit("make_skin: the plugin has %d parameters, the skin expects %d" % (len(names), len(PARAMS)))
    for p in params:
        if p["name"] in CHOICES and p.get("choices") and p["choices"] != CHOICES[p["name"]]:
            sys.exit("make_skin: choices of %s differ: %s" % (p["name"], p["choices"]))


# ------------------------------------------------------------------------------------------------------------------
# Hardware: the pedal's knobs (cream caps with a black line on a black knurled skirt), the CHECK lamp, the rubber pad
# ------------------------------------------------------------------------------------------------------------------
def knob_base(big, rc, rs, drop):
    """A cream cap on a black knurled body, one top-left light. drop > 0 is the face's knob seen from the front as in
    the photo (the knurled wall shows under the cap); drop = 0 is the deck's knob seen from straight above (the knurl
    is a ring round the cap). The cap's centre is returned, so the pointer turns about it."""
    cx = big / 2
    cy = big / 2 if drop == 0 else KCY * SS
    sy = cy + drop
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([cx - rs * 0.98 + rs * 0.12, sy - rs * 0.98 + rs * 0.16, cx + rs * 0.98 + rs * 0.12, sy + rs * 0.98 + rs * 0.16],
                               fill=(0, 0, 0, 170))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(rs * 0.10)))
    d = ImageDraw.Draw(im)
    wall = (15, 15, 17, 255)
    d.ellipse([cx - rs, sy - rs, cx + rs, sy + rs], fill=wall)
    if drop:
        # the wall between the cap and the foot, then its knurl: upright ridges, lit from the left
        d.polygon([(cx - rs, sy), (cx - rc, cy), (cx + rc, cy), (cx + rs, sy)], fill=wall)
        n = 23
        for k in range(n):
            u = -1 + 2 * (k + 0.5) / n                         # -1 .. 1 across the knob
            x = cx + u * rs * 0.985
            xr = min(1.0, abs(x - cx) / rc)
            y0 = cy + (math.sqrt(1 - xr * xr) * rc if xr < 1 else 0.0) - SS * 0.5
            y1 = sy + math.sqrt(max(0.0, 1 - (u * 0.985) ** 2)) * rs - SS * 0.8
            if y1 - y0 < SS * 1.5:
                continue
            lit = math.exp(-((u + 0.42) / 0.50) ** 2)             # brightest left of centre
            g = int(58 + 132 * lit)
            d.line([(x, y0), (x, y1)], fill=(g, g, g + 4, 255), width=max(2, int(SS * 1.15)))
        d.arc([cx - rs, sy - rs, cx + rs, sy + rs], 20, 160, fill=(92, 92, 98, 255), width=max(1, int(SS * 0.9)))   # the foot's rim
        d.arc([cx - rs, sy - rs, cx + rs, sy + rs], 60, 150, fill=(150, 150, 156, 255), width=max(1, int(SS * 0.6)))
        # the cap's own shadow on the wall
        ao = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        ImageDraw.Draw(ao).ellipse([cx - rc, cy - rc + SS * 2.2, cx + rc, cy + rc + SS * 2.2], fill=(0, 0, 0, 200))
        im = Image.alpha_composite(im, ao.filter(ImageFilter.GaussianBlur(SS * 1.1)))
    else:
        ridges = 40
        for k in range(ridges):                                    # the knurl, seen from above: a ring of ridges
            a = 2 * math.pi * (k + 0.5) / ridges
            lit = math.cos(a + 2.35)
            col = (176, 176, 182, int(60 + 150 * max(0, lit))) if lit > -0.2 else (0, 0, 0, 150)
            d.line([(cx + math.cos(a) * rc * 0.98, cy + math.sin(a) * rc * 0.98), (cx + math.cos(a) * rs * 0.985, cy + math.sin(a) * rs * 0.985)],
                   fill=col, width=max(2, int(SS * 1.2)))
        d.ellipse([cx - rs, cy - rs, cx + rs, cy + rs], outline=(96, 96, 102, 230), width=max(1, int(SS * 0.8)))
    # the cap: cream, flat with a rolled edge
    top = radial(big, mix(CREAM, (255, 250, 230), 0.22), mix(CREAM, (150, 134, 96), 0.50),
                 centre=(cx / big - 0.20 * rc / big, cy / big - 0.26 * rc / big), power=1.7)
    im.paste(top, (0, 0), circle_mask(big, rc, cx, cy))
    d = ImageDraw.Draw(im)
    d.ellipse([cx - rc, cy - rc, cx + rc, cy + rc], outline=(88, 76, 52, 255), width=max(1, int(SS * 0.7)))
    d.arc([cx - rc + SS * 1.6, cy - rc + SS * 1.6, cx + rc - SS * 1.6, cy + rc - SS * 1.6], 188, 292, fill=(255, 255, 248, 150), width=int(SS * 1.1))
    d.arc([cx - rc + SS * 1.2, cy - rc + SS * 1.2, cx + rc - SS * 1.2, cy + rc - SS * 1.2], 20, 110, fill=(120, 104, 70, 120), width=int(SS * 1.0))
    return im, cx, cy


def pointer_line(d, cx, cy, ang_deg, r0, r1, w, col=(16, 16, 18, 255)):
    """The cap's black line: a flat-ended bar from r0 to r1, as printed on the real knob."""
    a = math.radians(ang_deg - 90)
    ux, uy = math.cos(a), math.sin(a)
    nx, ny = -uy, ux
    d.polygon([(cx + ux * r0 + nx * w / 2, cy + uy * r0 + ny * w / 2), (cx + ux * r1 + nx * w / 2, cy + uy * r1 + ny * w / 2),
               (cx + ux * r1 - nx * w / 2, cy + uy * r1 - ny * w / 2), (cx + ux * r0 - nx * w / 2, cy + uy * r0 - ny * w / 2)], fill=col)


def cream_strip(rc, rs, angles, size, drop=0, ptr_w=0.17):
    """A knob film strip: the knob only, transparent round it; the pointer is a black line, one frame per angle."""
    big = size * SS
    base, cx, cy = knob_base(big, rc * SS, rs * SS, drop * SS)
    frames = len(angles)
    strip = Image.new("RGBA", (size, size * frames), (0, 0, 0, 0))
    for fi, ang in enumerate(angles):
        im = base.copy()
        pointer_line(ImageDraw.Draw(im), cx, cy, ang, rc * SS * 0.34, rc * SS * 0.985, rc * SS * ptr_w)
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def sweep_angles(n, span=270.0):
    if n <= 1:
        return [0.0]
    return [-span / 2 + span * i / (n - 1) for i in range(n)]


# --- lit surfaces: a height map shaded by one top-left light (the pedal's paint, the rubber pad's moulding) ----------
LIGHT = np.array([-0.50, -0.66, 0.56], np.float32)
LIGHT /= np.linalg.norm(LIGHT)


def relief(hm):
    """Lambert shade of a height map (px), relative to a flat surface: > 0 faces the light, < 0 faces away."""
    gy_, gx_ = np.gradient(hm.astype(np.float32))
    nz = 1.0 / np.sqrt(gx_ * gx_ + gy_ * gy_ + 1.0)
    return (gx_ * -LIGHT[0] + gy_ * -LIGHT[1] + LIGHT[2]) * nz - LIGHT[2]


def rr_mask(w, h, radius, inset=0, ss=4):
    """An anti-aliased rounded rectangle mask."""
    m = Image.new("L", (w * ss, h * ss), 0)
    ImageDraw.Draw(m).rounded_rectangle([inset * ss, inset * ss, (w - inset) * ss - 1, (h - inset) * ss - 1], radius=radius * ss, fill=255)
    return m.resize((w, h), Image.LANCZOS)


def slab_height(w, h, radius, bevel, lift):
    """Height map of a rounded slab: a flat top whose edges roll down over about `bevel` px."""
    pad = int(bevel * 3) + 2
    m = Image.new("L", (w + 2 * pad, h + 2 * pad), 0)
    ImageDraw.Draw(m).rounded_rectangle([pad, pad, pad + w - 1, pad + h - 1], radius=radius, fill=255)
    soft = np.asarray(m.filter(ImageFilter.GaussianBlur(bevel * 0.55)), np.float32) / 255.0
    return (np.clip((soft - 0.5) * 2.0, 0, 1) ** 0.75 * lift)[pad:pad + h, pad:pad + w]


def gun_paint(w, h, seed=68, bright=1.0):
    """Gunmetal paint as a float RGB array: light from the left, a fine metal-flake sparkle (bright and dark flecks)."""
    yy = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    xx = np.linspace(0, 1, w, dtype=np.float32)[None, :]
    t = np.clip((0.47 + 0.20 * np.cos((xx - 0.16) * 2.5) - 0.07 * yy) * bright, 0, 1)
    lo, hi = np.array(GUN_LO, np.float32), np.array(GUN_HI, np.float32)
    base = lo + (hi - lo) * t[:, :, None]
    rng = np.random.default_rng(seed)
    r = rng.random((h, w)).astype(np.float32)
    amp = rng.uniform(0.35, 1.0, (h, w)).astype(np.float32)
    fleck = (r > 0.968) * amp * 34.0 - (r < 0.035) * amp * 13.0
    fleck = np.asarray(Image.fromarray(np.clip(fleck * 3 + 128, 0, 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(0.38)),
                       np.float32) - 128.0
    base += (fleck / 3.0 * 1.5)[:, :, None] * np.array([0.96, 0.97, 1.0], np.float32)
    base += noise(w, h, seed + 1, blur=0.7, amp=2.2)[:, :, None]
    return base


def gun_slab(w, h, radius, bevel, lift, seed, bright=1.0, gain=1.05):
    """A painted metal slab: gun_paint over a lit rounded slab. Returns RGBA with an anti-aliased edge."""
    sh = relief(slab_height(w, h, radius, bevel, lift))
    base = gun_paint(w, h, seed, bright) * (1.0 + gain * sh[:, :, None])
    im = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    im.putalpha(rr_mask(w, h, radius))
    return im


def chip(im, x, y, size, seed):
    """A paint chip: a small irregular flake of bare primer, a hair of shadow on its upper left where the paint stands."""
    n = int(size * 3 + 8)
    rng = np.random.default_rng(seed)
    f = Image.fromarray((rng.random((n, n)) * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(max(0.9, size * 0.17)))
    a = np.asarray(f, np.float32)
    a = (a - a.mean()) / (a.std() + 1e-6)
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    rr = np.hypot((xx - n / 2) * 1.25, yy - n / 2) / (size / 2)
    m = Image.fromarray((np.clip((0.92 - rr + a * 0.50) * 3.0, 0, 1) * 235).astype(np.uint8), "L")
    edge = Image.new("RGBA", (n, n), (30, 30, 34, 0))
    edge.putalpha(m.point(lambda v: int(v * 0.5)))
    im.alpha_composite(edge, (int(x - n / 2) - 1, int(y - n / 2) - 1))
    flake = Image.new("RGBA", (n, n), CHIP + (0,))
    flake.putalpha(m)
    im.alpha_composite(flake, (int(x - n / 2), int(y - n / 2)))


# --- the wordmark: our own letters in the real mark's style (a monoline face with squarish round bowls) --------------
def _arc(cx, cy, r, a0, a1, n=18):
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / n)))
            for i in range(n + 1)]


def glyph(ch, s, R, cap):
    """One letter as strokes on its centre line (x right, y up, x-height 1, baseline 0), filled polygons, and its
    width. s = stroke width, R = bowl corner radius, cap = cap / ascender height."""
    if ch == "G":
        w = 1.42 if s > 0.25 else 1.18
        bar = 0.50 * cap
        path = ([(w, cap), (R, cap)] + _arc(R, cap - R, R, 90, 180) + [(0, R)] + _arc(R, R, R, 180, 270) + [(w - R, 0)]
                + _arc(w - R, R, R, 270, 360) + [(w, bar), (w * 0.52, bar)])
        return [path], [], w
    if ch in "ad":
        w = 1.26 if s > 0.25 else 0.96
        top = cap if ch == "d" else 1.0
        loop = [(w, 1.0), (R, 1.0)] + _arc(R, 1 - R, R, 90, 180) + [(0, R)] + _arc(R, R, R, 180, 270) + [(w, 0)]
        stem = [(w - s / 2, -s / 2), (w + s / 2, -s / 2), (w + s / 2, top + s / 2), (w - s / 2, top + s / 2)]
        return [loop], [stem], w
    if ch == "e":
        w = 1.32 if s > 0.25 else 1.0
        path = ([(0, 0.5), (w, 0.5), (w, 1 - R)] + _arc(w - R, 1 - R, R, 0, 90) + [(R, 1.0)] + _arc(R, 1 - R, R, 90, 180)
                + [(0, R)] + _arc(R, R, R, 180, 270) + [(w, 0)])
        return [path], [], w
    if ch == "t":
        l = 0.30 if s > 0.25 else 0.26                          # the crossbar's reach left of the stem
        w = l + (0.76 if s > 0.25 else 0.56)
        r = min(R, 0.40)
        stem = [(l, cap + (0.10 if s > 0.25 else -0.06)), (l, r)] + _arc(l + r, r, r, 180, 270) + [(w, 0)]
        return [stem, [(0, 1.0), (w, 1.0)]], [], w
    if ch == "z":
        w = 1.24
        dx = s * 1.30
        polys = [[(-s / 2, 1 - s / 2), (w + s / 2, 1 - s / 2), (w + s / 2, 1 + s / 2), (-s / 2, 1 + s / 2)],
                 [(-s / 2, -s / 2), (w + s / 2, -s / 2), (w + s / 2, s / 2), (-s / 2, s / 2)],
                 [(w + s / 2 - dx, 1 - s / 2), (w + s / 2, 1 - s / 2), (-s / 2 + dx, s / 2), (-s / 2, s / 2)]]
        return [], polys, w
    raise ValueError(ch)


def wordmark_mask(text, unit, s, R, cap, gap, ss=6):
    """`text` in our drawn face as a mask. Returns (mask, baseline y in the mask). unit = px per x-height."""
    U = unit * ss
    gl = [glyph(ch, s, R, cap) for ch in text]
    width = sum(g[2] for g in gl) + s * len(gl) + gap * (len(gl) - 1)
    mw, mh = int(width * U) + 4 * ss, int((cap + 0.10 + s) * U) + 4 * ss
    m = Image.new("L", (mw, mh), 0)
    d = ImageDraw.Draw(m)
    base_y = mh - 2 * ss - s / 2 * U
    x = 2 * ss + s / 2 * U

    def T(pt):
        return (x + pt[0] * U, base_y - pt[1] * U)

    for paths, polys, w in gl:
        for pth in paths:
            pts = [T(q) for q in pth]
            d.line(pts, fill=255, width=int(round(s * U)), joint="curve")
        for pg in polys:
            d.polygon([T(q) for q in pg], fill=255)
        x += (w + s + gap) * U
    # a hair of rounding on the cut stroke ends, as the real print has
    m = m.filter(ImageFilter.GaussianBlur(s * U * 0.10)).point(lambda v: 255 if v > 127 else 0).filter(ImageFilter.GaussianBlur(ss * 0.35))
    out = m.resize((mw // ss, mh // ss), Image.LANCZOS)
    return out, (base_y + s / 2 * U) / ss


def jura(size, weight=700):
    f = ImageFont.truetype(FONT_JURA, size)
    try:
        f.set_variation_by_axes([weight])
    except Exception:
        pass
    return f


def narrow(im, xy, text, size, ink=PRINT_W, sx=0.86, weight=700, track=0.3, anchor="mm", ss=4):
    """Print in Montserrat at a narrower set width (the panel's labels: full height, less width). Returns the width."""
    f = mont(size * ss, weight)
    tmp = Image.new("L", (int(size * ss * (len(text) + 2)), size * ss * 2), 0)
    wd = tracked(ImageDraw.Draw(tmp), (size * ss // 2, size * ss), text, f, 255, track=track * ss, anchor="lm")
    tmp = tmp.crop((size * ss // 2 - ss, 0, int(size * ss // 2 + wd + ss), tmp.height))
    w1 = max(1, int(round(tmp.width / ss * sx)))
    m = tmp.resize((w1, tmp.height // ss), Image.LANCZOS)
    x = xy[0] - w1 / 2 if anchor[0] == "m" else (xy[0] - w1 if anchor[0] == "r" else xy[0])
    lay = Image.new("RGBA", m.size, rgba(ink, 0))
    lay.putalpha(m)
    im.alpha_composite(lay, (int(round(x)), int(round(xy[1] - m.height / 2))))
    return w1


def boxed_num(d, x, y, ch, w=13, h=14, fnt=None, ink=PRINT_W, fill=None, line=True):
    d.rectangle([x - w / 2, y - h / 2, x + w / 2, y + h / 2], outline=rgba(ink) if line else None, fill=rgba(fill) if fill else None, width=1)
    tracked(d, (x, y), ch, fnt or font(FONT_SEMI, 13), rgba(ink if not fill else (20, 20, 22)), track=0)


# ------------------------------------------------------------------------------------------------------------------
# The pedal
# ------------------------------------------------------------------------------------------------------------------
def pad_art(w, h, seed=5):
    """The rubber pedal pad as a lit moulding: a raised lip, a field set a little lower, and our crate and
    GREASYCRATEZ standing proud of it, where the maker's logo is moulded on the real pedal."""
    S = 2
    bw, bh = w * S, h * S
    lip = slab_height(bw, bh, 9 * S, 4.0 * S, 3.2 * S)
    fm = Image.new("L", (bw, bh), 0)
    ImageDraw.Draw(fm).rounded_rectangle([8 * S, 8 * S, bw - 8 * S, bh - 8 * S], radius=5 * S, fill=255)
    field = np.asarray(fm.filter(ImageFilter.GaussianBlur(1.3 * S)), np.float32) / 255.0
    hm = lip - field * 1.5 * S                                      # the field sits a little under the lip
    # the logo: the crate and the word, 80 % of the pad's width, a fifth of the way down
    mk = gc_mark.mask(int(0.66 * bw))                 # the Greasy.wtf mark (tools/gc_mark.py), moulded whole
    lx, ly = (bw - mk.width) // 2, int(0.30 * bh - mk.height / 2)
    lm = Image.new("L", (bw, bh), 0)
    lm.paste(mk, (lx, ly))
    logo = np.asarray(lm.filter(ImageFilter.GaussianBlur(0.9 * S)), np.float32) / 255.0
    hm = hm + logo * 2.9 * S
    sh = relief(hm)
    yy = np.linspace(0, 1, bh, dtype=np.float32)[:, None]
    base = np.zeros((bh, bw, 3), np.float32) + np.array(RUBBER, np.float32) + (5 - 11 * yy)[:, :, None]
    base += noise(bw, bh, seed, blur=0.8, amp=4.2)[:, :, None]      # the rubber's stipple
    base += noise(bw, bh, seed + 3, blur=6.0, amp=2.0)[:, :, None]  # and a little uneven wear
    base = base * (1.0 + 2.1 * sh[:, :, None])
    base += (np.asarray(lm, np.float32) / 255.0 * 13.0)[:, :, None]   # the letters' flat tops catch a little more light
    im = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    im.putalpha(rr_mask(bw, bh, 9 * S, ss=2))
    return im.resize((w, h), Image.LANCZOS)


def draw_pedal(im):
    hx0, hy0, hx1, hy1 = [int(round(v)) for v in (gx(HOUSING[0]), gy(HOUSING[1]), gx(HOUSING[2]), gy(HOUSING[3]))]
    bx0, by0, bx1, by1 = [int(round(v)) for v in (gx(BODY[0]), gy(BODY[1]), gx(BODY[2]), gy(BODY[3]))]
    # the OUTPUT B jack first (it sits behind the upper housing's left side)
    jack(im, hx0, gy(545), "L", "chrome")
    # contact shadow of the whole pedal
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    sd.rounded_rectangle([hx0 + 5, hy0 + 8, hx1 + 6, hy1 + 8], radius=14, fill=(0, 0, 0, 170))
    sd.rounded_rectangle([bx0 + 5, by0 + 8, bx1 + 6, by1 + 11], radius=18, fill=(0, 0, 0, 185))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(9)))
    # the upper housing: a painted box, its rim lit along the top and left
    hw, hh = hx1 - hx0, hy1 - hy0
    im.alpha_composite(gun_slab(hw, hh, 11, 4.5, 3.6, seed=69, bright=1.04), (hx0, hy0))
    # the black control panel, set a hair into the housing
    px0, py0, px1, py1 = [int(round(v)) for v in (gx(PANEL_PH[0]), gy(PANEL_PH[1]), gx(PANEL_PH[2]), gy(PANEL_PH[3]))]
    pw_, ph_ = px1 - px0, py1 - py0
    arr = np.zeros((ph_, pw_, 3), np.float32) + np.array(PANEL, np.float32)
    arr += noise(pw_, ph_, 3, blur=0.8, amp=1.8)[:, :, None]
    arr += (np.linspace(5, 0, ph_, dtype=np.float32)[:, None] * np.linspace(1.0, 0.3, pw_, dtype=np.float32)[None, :])[:, :, None]
    pnl = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    pnl.putalpha(rr_mask(pw_, ph_, 7))
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([px0 - 1, py0 - 1, px1, py1], radius=8, fill=(6, 6, 8, 255))                    # the recess' shadow line
    d.arc([px1 - 16, py1 - 16, px1 + 1, py1 + 1], 0, 90, fill=(176, 176, 182, 150), width=1)            # light caught on its far edge
    d.line([(px0 + 8, py1 + 1), (px1 - 8, py1 + 1)], fill=(176, 176, 182, 130), width=1)
    d.line([(px1 + 1, py0 + 8), (px1 + 1, py1 - 8)], fill=(176, 176, 182, 110), width=1)
    im.alpha_composite(pnl, (px0, py0))
    # the lower body over the housing's foot: its shadow on the housing, then the slab with a broad rolled top edge
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([bx0 + 2, by0 - 5, bx1 - 2, by0 + 12], radius=6, fill=(0, 0, 0, 210))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(2.4)))
    bw, bh = bx1 - bx0, by1 - by0
    im.alpha_composite(gun_slab(bw, bh, 13, 6.5, 5.0, seed=68), (bx0, by0))
    d = ImageDraw.Draw(im, "RGBA")
    d.line([(bx0 + 12, by0 + 1), (bx1 - 13, by0 + 1)], fill=(226, 226, 230, 150), width=1)            # the lit top edge
    band = np.zeros((7, bw - 24, 4), np.uint8)                                                        # and its rolled shoulder
    band[:, :, :3] = 236
    band[:, :, 3] = (np.linspace(54, 0, 7)[:, None]).astype(np.uint8)
    im.alpha_composite(Image.fromarray(band, "RGBA"), (bx0 + 12, by0 + 2))
    d = ImageDraw.Draw(im, "RGBA")
    # the pedal's pivot screws in the body's sides
    for sx in (bx0 - 2, bx1 + 1):
        sy = gy(690)
        d.ellipse([sx - 5, sy - 5, sx + 5, sy + 5], fill=(66, 50, 40, 255), outline=(20, 14, 10, 255))
        d.ellipse([sx - 3, sy - 4, sx + 1, sy - 1], fill=(120, 100, 84, 160))
        d.line([(sx - 3, sy + 1), (sx + 3, sy - 1)], fill=(20, 14, 10, 255), width=1)

    # --- panel print ---
    # the real print is a bold grotesque; ours is Montserrat Bold at 15 px, set narrower so every label has air
    # round it (2026-12-10 review: E.LEVEL / PRE EQ / TIME stood 8 px apart at full width)
    sml = mont(12, 700)
    narrow(im, (LED_C[0], 28), "CHECK", 15)
    for p, t in (("E.Level", "E.LEVEL"), ("Pre EQ", "PRE EQ"), ("Time", "TIME")):
        narrow(im, (KC[p][0], 60), t, 15, sx=0.82)
    narrow(im, (MODE_BOX[5][0] - 1, 29), "MODE", 15)
    # MIN MAX / LO HI / S L under the knobs, each with a dot above it
    for p, txts in (("E.Level", ("MIN", "MAX")), ("Pre EQ", ("LO", "HI")), ("Time", ("S", "L"))):
        for sg, t in zip((-1, 1), txts):
            x = KC[p][0] + sg * 17
            d.ellipse([x - 2.5, 133 - 2.5, x + 2.5, 133 + 2.5], fill=(206, 206, 208, 255))
            tracked(d, (x, 145), t, sml, rgba(PRINT_W), track=0.0)
    # the mode numbers: 4 5 6 in boxes over the dial, 2 3 beside them with leaders down between the knobs to the
    # dial's left, and the 1 under them with its leader up
    nf = font(FONT_SEMI, 13)
    kx, ky = KC["Mode"]
    for n_, (bxn, byn) in MODE_BOX.items():
        boxed_num(d, bxn, byn, str(n_), w=13, h=14, fnt=nf)
    ink = rgba(PRINT_W)
    x2, x3, x1 = MODE_BOX[2][0], MODE_BOX[3][0], MODE_BOX[1][0]
    d.line([(x2, 53), (x2, ky - 2), (x2 + 5, ky + 1)], fill=ink, width=1)                              # 2: to nine o'clock
    d.line([(x3 - 1, 53), (x3 - 1, ky - 20), (x3 + 3, ky - 16)], fill=ink, width=1)                     # 3: to ten o'clock
    d.line([(x1, 122), (x1, ky + 23), (x1 + 8, ky + 17)], fill=ink, width=1)                           # 1: to eight o'clock
    # OUTPUT B
    big = mont(19, 700)
    yb = 171

    def arrow_left(x, y, s=1.0, ink=PRINT_W):
        d.line([(x + 3, y), (x + 25 * s, y)], fill=rgba(ink), width=max(4, int(round(5 * s))))
        d.polygon([(x - 4, y), (x + 10 * s, y - 10 * s), (x + 10 * s, y + 10 * s)], fill=rgba(ink))

    arrow_left(px0 + 10, yb, 0.90)
    w_out = tracked(d, (px0 + 39, yb), "OUTPUT", big, rgba(PRINT_W), track=0.1, anchor="lm")
    boxed_num(d, px0 + 39 + w_out + 14, yb, "B", w=20, h=22, fnt=mont(17, 800), ink=(222, 222, 220), fill=(222, 222, 220), line=False)
    # the mode legend, lower right of the panel, 7 px inside its edges: ROOM and HALL in a low column, PLATE DELAY
    # GATE in a taller one. 12 px lettering (2026-12-10 review: it sat on the panel's edge at 11 px).
    nfs = font(FONT_SEMI, 12)
    rowh = 14
    lx1, ly1 = px1 - 7, py1 - 7
    lxm, lx0 = lx1 - 58, lx1 - 58 - 58
    ly0r, ly0l = ly1 - 3 * rowh, ly1 - 2 * rowh
    d.line([(lx0, ly0l), (lxm, ly0l), (lxm, ly0r), (lx1, ly0r), (lx1, ly1), (lx0, ly1), (lx0, ly0l)], fill=ink, width=1)
    d.line([(lxm, ly0l), (lxm, ly1)], fill=ink, width=1)
    for k_ in (1, 2):
        d.line([(lxm, ly0r + k_ * rowh), (lx1, ly0r + k_ * rowh)], fill=rgba(PRINT_W, 120), width=1)
    d.line([(lx0, ly0l + rowh), (lxm, ly0l + rowh)], fill=rgba(PRINT_W, 120), width=1)
    for cx0, cx1, y0_, rows_ in ((lx0 + 3, lxm - 3, ly0l, (("1", "ROOM"), ("23", "HALL"))),
                                 (lxm + 3, lx1 - 3, ly0r, (("4", "PLATE"), ("5", "DELAY"), ("6", "GATE")))):
        for i_, (n, t) in enumerate(rows_):
            yy = y0_ + rowh / 2 + i_ * rowh + 0.5
            for j_, c_ in enumerate(n):
                boxed_num(d, cx0 + 5 + j_ * 10, yy, c_, w=9, h=11, fnt=nfs)
            if cx0 < lxm:
                narrow(im, (cx1, yy), t, 12, sx=0.84, track=0.2, anchor="rm")       # ROOM and HALL end together, as printed
            else:
                narrow(im, (cx0 + 13, yy), t, 12, sx=0.84, track=0.2, anchor="lm")
    d = ImageDraw.Draw(im, "RGBA")

    # --- lower body print (cream on the gunmetal) ---
    d = ImageDraw.Draw(im, "RGBA")
    ya = gy(716)
    arrow_left(gx(250), ya, s=1.12, ink=PRINT_C)
    big = mont(21, 700)
    w_o = tracked(d, (gx(334), ya), "OUTPUT", big, rgba(PRINT_C), track=0.2, anchor="lm")
    xa = gx(334) + w_o + 17
    d.rounded_rectangle([xa - 11, ya - 12, xa + 11, ya + 12], radius=3, fill=rgba(PRINT_C))
    tracked(d, (xa, ya), "A", mont(19, 800), rgba((70, 69, 74)), track=0)
    tracked(d, (gx(334) + w_o / 2, gy(766)), "(MONO)", mont(15, 700), rgba(PRINT_C), track=0.2)
    wi_ = sum(d.textlength(c_, font=big) for c_ in "INPUT") + 0.2 * 4
    w_i = tracked(d, (gx(928) - wi_, ya), "INPUT", big, rgba(PRINT_C), track=0.2, anchor="lm")
    arrow_left(gx(928) + 12, ya, s=1.12, ink=PRINT_C)
    # the wordmark in the real rhythm: a light small line over a heavy one, then the code (our spin: Gated / Gatez / GZ-2)
    ink_l = Image.new("L", im.size, 0)
    m1, b1 = wordmark_mask("Gated", 16.2, 0.18, 0.38, 1.36, 0.30)
    ink_l.paste(m1, (int(gx(296)), int(round(gy(872) - b1))))
    m2, b2 = wordmark_mask("Gatez", 22.4, 0.35, 0.44, 1.29, 0.14)
    ink_l.paste(m2, (int(gx(958)) - m2.width, int(round(gy(976) - b2))), m2)
    lay = Image.new("RGBA", im.size, rgba(PRINT_C, 0))
    lay.putalpha(ink_l)
    im.alpha_composite(lay)
    d = ImageDraw.Draw(im, "RGBA")
    cm = Image.new("L", (300, 120), 0)                                  # the code: Jura Bold, thickened to the mark's weight
    tracked(ImageDraw.Draw(cm), (294, 60), "GZ-2", jura(27 * 3, 700), 255, track=5.0, anchor="rm")
    cm = cm.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(1.0))
    cm = cm.crop(cm.getbbox())
    cm = cm.resize((cm.width // 3, cm.height // 3), Image.LANCZOS)
    cl = Image.new("RGBA", cm.size, rgba(PRINT_C, 0))
    cl.putalpha(cm)
    im.alpha_composite(cl, (int(gx(958)) - cm.width, int(gy(1004))))
    # a little wear, as on the photo: chips by the wordmark and on the body's right edge, a rubbed housing corner
    for cxp, cyp, sz, sd_ in ((1012, 918, 12, 3), (1006, 868, 7, 5), (1026, 954, 4, 8), (1034, 1262, 6, 11), (228, 1506, 5, 14)):
        chip(im, gx(cxp), gy(cyp), sz, sd_)
    chip(im, hx1 - 6, hy0 + 5, 5, 21)

    # the rubber pad, with our crate and GREASYCRATEZ moulded where the maker's logo sits on the real pedal
    pd0 = (int(round(gx(PAD_PH[0]))), int(round(gy(PAD_PH[1]))))
    pd1 = (int(round(gx(PAD_PH[2]))), int(round(gy(PAD_PH[3]))))
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([pd0[0] - 3, pd0[1] - 3, pd1[0] + 3, pd1[1] + 4], radius=11, fill=(0, 0, 0, 235))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(2.2)))
    im.alpha_composite(pad_art(pd1[0] - pd0[0], pd1[1] - pd0[1]), pd0)
    # the thumbscrew under the pad
    d = ImageDraw.Draw(im, "RGBA")
    tsx, tsy = (bx0 + bx1) / 2, by1
    d.rounded_rectangle([tsx - 17, tsy - 4, tsx + 17, tsy + 13], radius=5, fill=(20, 20, 22, 255), outline=(8, 8, 9, 255))
    for k in range(9):
        x = tsx - 14 + k * 3.5
        d.line([(x, tsy - 2), (x, tsy + 11)], fill=(78, 80, 86, 230), width=1)


# ------------------------------------------------------------------------------------------------------------------
# The deck (ours) and the envelope card
# ------------------------------------------------------------------------------------------------------------------
DECK_COLS = (("REVERB", ("E.Level", "Time", "Mode", "Pre EQ")),
             ("GATE", ("Shape", "Hold", "Threshold", "Snap")),
             ("SPACE", ("Pre-Delay", "Width", "Lo Cut", "Level")))
DECK_NAMES = {"E.Level": "E.LEVEL", "Time": "TIME", "Mode": "MODE", "Pre EQ": "PRE EQ", "Shape": "SHAPE", "Hold": "HOLD",
              "Threshold": "THRESHOLD", "Snap": "SNAP", "Pre-Delay": "PRE-DELAY", "Width": "WIDTH", "Lo Cut": "LO CUT", "Level": "LEVEL"}


def draw_deck(im):
    # the deck: a black panel in a gunmetal frame, the pedal's own colours
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([DX0 + 3, 12, DX1 + 3, 622], radius=18, fill=(0, 0, 0, 160))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(7)))
    im.alpha_composite(gun_slab(DX1 - DX0, 612, 18, 4.0, 3.0, seed=71, bright=0.92), (DX0, 8))
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([DX0, 8, DX1 - 1, 619], radius=18, outline=GUN_EDGE + (255,), width=2)
    inner = Image.new("RGBA", (DX1 - DX0 - 16, 596), rgba(DECK))
    arr = np.asarray(inner, np.float32)
    arr[:, :, :3] += noise(inner.width, inner.height, 11, blur=0.8, amp=1.5)[:, :, None]
    inner = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")
    im_ = Image.new("L", inner.size, 0)
    ImageDraw.Draw(im_).rounded_rectangle([0, 0, inner.width - 1, inner.height - 1], radius=12, fill=255)
    im.paste(inner, (DX0 + 8, 16), im_)
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([DX0 + 8, 16, DX1 - 9, 611], radius=12, outline=(0, 0, 0, 255), width=1)
    tracked(d, (DX0 + 26, 32), "GATE DECK", font(FONT_SEMI, 17), rgba(PRINT_W), track=3.0, anchor="lm")
    tracked(d, (CARD_X0 - 16, 32), "OURS: NOT ON THE PEDAL", font(FONT_MED, 14), rgba(ACCENT), track=2.0, anchor="rm")
    d.line([(DX0 + 26, 45), (CARD_X0 - 16, 45)], fill=rgba(PRINT_W, 90), width=1)
    for (title, params), cx in zip(DECK_COLS, COL_CX):
        tracked(d, (cx, 60), title, font(FONT_SEMI, 15), rgba(ACCENT), track=2.4)
        for r, p in enumerate(params):
            tracked(d, (cx, ROW_CY[r] + DKNOB // 2 + NAME_DY), DECK_NAMES[p], font(FONT_SEMI, 17), rgba(PRINT_W), track=1.2)
    # the envelope card
    d.line([(CARD_X0 - 6, 24), (CARD_X0 - 6, 604)], fill=rgba(PRINT_W, 50), width=1)
    tracked(d, ((CARD_X0 + CARD_X1) / 2, 32), "THE ENVELOPE", font(FONT_SEMI, 17), rgba(PRINT_W), track=3.0)
    x, y, w, h = DISP
    d.rounded_rectangle([x - 4, y - 4, x + w + 4, y + h + 4], radius=8, fill=(6, 7, 8, 255), outline=(60, 64, 70, 255), width=1)
    leg = font(FONT_MED, 15)
    rows = (("REVERB", ACCENT), ("THE HIT", (176, 182, 190)), ("LEFT ECHO", ECHO_L), ("RIGHT ECHO", (96, 200, 230)))
    for k, (t, col) in enumerate(rows):
        lx = CARD_X0 + 14 + (k % 2) * 160
        ly = 290 + (k // 2) * 26
        d.rounded_rectangle([lx, ly - 7, lx + 14, ly + 7], radius=3, fill=rgba(col))
        d.text((lx + 22, ly - 10), t, font=leg, fill=rgba(PRINT_W, 220))
    d.text((CARD_X0 + 14, 336), "height = level in dB    time runs right", font=leg, fill=rgba(PRINT_W, 170))
    d.text((CARD_X0 + 14, 358), "GATE mode: TIME is the gate length", font=leg, fill=rgba(PRINT_W, 170))
    tracked(d, (CARD_X0 + 20, TIME_BOX[1] + TIME_BOX[3] / 2), "TIME", font(FONT_SEMI, 17), rgba(PRINT_W), track=1.5, anchor="lm")
    d.rounded_rectangle([TIME_BOX[0] + 96, TIME_BOX[1] + 6, TIME_BOX[0] + TIME_BOX[2] - 6, TIME_BOX[1] + TIME_BOX[3] - 6],
                        radius=6, fill=(4, 5, 6, 255), outline=(60, 64, 70, 255))
    tracked(d, ((CARD_X0 + CARD_X1) / 2, 598), "THE KEY TURNS THE EFFECT ON AND OFF", font(FONT_MED, 15),
            rgba(ACCENT, 210), track=0.8)


def key_img(on):
    """The big touch key: a rubber pad like the pedal's, a fuchsia lamp strip when the effect is on."""
    tw, th = KEY_BOX[2], KEY_BOX[3]
    im = Image.new("RGBA", (tw, th + 8), (0, 0, 0, 0))
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([0, 3, tw, th + 4], radius=12, fill=(0, 0, 0, 200))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(4)))
    im.alpha_composite(rubber_pad(tw, th, seed=9, radius=12), (0, 0))
    d = ImageDraw.Draw(im, "RGBA")
    col = ACCENT if on else (150, 156, 164)
    if on:
        glow = Image.new("RGBA", im.size, (0, 0, 0, 0))
        ImageDraw.Draw(glow).rounded_rectangle([8, 8, tw - 8, th - 8], radius=10, outline=rgba(ACCENT, 130), width=3)
        im.alpha_composite(glow.filter(ImageFilter.GaussianBlur(3)))
        d = ImageDraw.Draw(im, "RGBA")
        d.rounded_rectangle([8, 8, tw - 8, th - 8], radius=10, outline=rgba(ACCENT, 235), width=2)
    emboss_text(im, (tw / 2, th / 2 - 8), "EFFECT", mont(40, 900), track=4.0)
    d = ImageDraw.Draw(im, "RGBA")
    tracked(d, (tw / 2, th / 2 - 8), "EFFECT", mont(40, 900), rgba(col), track=4.0)
    tracked(d, (tw / 2, th - 20), "IS ON: TAP TO BYPASS" if on else "IS OFF: TAP TO TURN ON",
            font(FONT_MED, 15), rgba(col), track=1.0)
    return im.crop((0, 0, tw, th))


# --- the envelope pictures: one film strip frame per mode, and (Gate mode) one per shape -----------------------------
HIT = (176, 182, 190)
R_COL = (96, 200, 230)
DBR = 48.0                                    # the pictures show 0 .. -48 dB


def y_of_db(db, y0, hh):
    return y0 + hh * (min(0.0, max(-DBR, db)) / -DBR)


def amp_db(a):
    return 20.0 * math.log10(max(a, 1e-4))


def env_frame(kind, S=2):
    """kind: 'room', 'hall1', 'hall2', 'plate', 'delay', 'gate', 'nonlin', 'reverse', 'duck'."""
    w, h = DISP[2], DISP[3]
    im = Image.new("RGBA", (w * S, h * S), (6, 7, 8, 255))
    d = ImageDraw.Draw(im, "RGBA")
    titles = {"room": ("ROOM", "RT 0.8 S AT NOON", 1.2, 0.78), "hall1": ("HALL 1", "RT 1.6 S AT NOON", 2.4, 1.57),
              "hall2": ("HALL 2", "RT 2.5 S AT NOON", 3.8, 2.48), "plate": ("PLATE", "RT 1.4 S AT NOON", 2.0, 1.36),
              "delay": ("DELAY", "PING-PONG, 10 MS TO 1 S", 1.0, 0.0), "gate": ("GATE", "GATE 80 TO 800 MS", 0.4, 0.0),
              "nonlin": ("NONLIN", "FLAT, THEN CUT", 0.4, 0.0), "reverse": ("REVERSE", "SWELL, THEN CUT", 0.4, 0.0),
              "duck": ("DUCK", "BLOOMS AFTER THE HIT", 0.4, 0.0)}
    t1, t2, axis_s, rt = titles[kind]
    tracked(d, (14 * S, 18 * S), t1, font(FONT_SEMI, 19 * S), rgba(PRINT_W), track=2.0 * S, anchor="lm")
    tracked(d, (w * S - 14 * S, 18 * S), t2, font(FONT_SEMI, 15 * S), rgba(ACCENT), track=1.2 * S, anchor="rm")
    x0, y0, ww, hh = 18 * S, 46 * S, (w - 36) * S, 118 * S
    for g in range(5):                               # level grid: 0, -12, -24, -36, -48 dB
        yy = y0 + hh * g / 4
        d.line([(x0, yy), (x0 + ww, yy)], fill=(44, 48, 52, 255) if g not in (0, 4) else (70, 76, 82, 255), width=S)
    for g in range(5):
        xx = x0 + ww * g / 4
        d.line([(xx, y0), (xx, y0 + hh)], fill=(34, 38, 42, 255), width=S)
    fnt = font(FONT_MED, 15 * S)
    for g, t in ((0, "0"), (2, "")):
        pass
    tracked(d, (x0 - 4 * S, y0 + 2 * S), "0", font(FONT_MED, 13 * S), rgba(PRINT_W, 140), track=0, anchor="rm")
    tracked(d, (x0 - 4 * S, y0 + hh), "-48", font(FONT_MED, 13 * S), rgba(PRINT_W, 140), track=0, anchor="rm")
    N = 400

    def curve(fn):
        return [(x0 + ww * k / N, y_of_db(amp_db(fn(k / N * axis_s)), y0, hh)) for k in range(N + 1)]

    def draw_curve(pts, col, fill_alpha=70, width=3):
        poly = pts + [(x0 + ww, y0 + hh), (x0, y0 + hh)]
        d.polygon(poly, fill=rgba(col, fill_alpha))
        d.line(pts, fill=rgba(col), width=width * S, joint="curve")

    def hit_marker():
        d.line([(x0, y0), (x0, y0 + hh)], fill=rgba(HIT, 200), width=2 * S)
        rng = random.Random(3)
        for k in range(14):
            xx = x0 + k * 1.6 * S
            a = math.exp(-k / 5.0)
            d.line([(xx, y0 + hh * 0.5 - hh * 0.46 * a * rng.uniform(0.4, 1)), (xx, y0 + hh * 0.5 + hh * 0.46 * a * rng.uniform(0.4, 1))],
                   fill=rgba(HIT, 200), width=S)

    if kind in ("room", "hall1", "hall2", "plate"):
        rise = {"room": 0.012, "hall1": 0.03, "hall2": 0.05, "plate": 0.008}[kind]
        pdl = {"room": 0.0, "hall1": 0.01, "hall2": 0.02, "plate": 0.0}[kind]
        rr = random.Random(5)
        noise_tbl = [rr.uniform(-1, 1) for _ in range(N + 1)]
        fuzz = 2.4 if kind == "plate" else (1.3 if kind == "room" else 0.7)

        def fn(t, _rise=rise, _pdl=pdl):
            tt = max(0.0, t - _pdl)
            return min(1.0, tt / _rise) * math.exp(-6.91 * tt / rt) if t > _pdl else 1e-4
        pts = []
        for k in range(N + 1):
            db = amp_db(fn(k / N * axis_s)) + noise_tbl[k] * fuzz * (1.0 if k > 6 else 0.0)
            pts.append((x0 + ww * k / N, y_of_db(db, y0, hh)))
        draw_curve(pts, ACCENT)
        # the RT60 mark: where the level reaches -48 dB is the end of the picture; a dotted drop at RT
        xr = x0 + ww * rt / axis_s
        d.line([(xr, y0 + hh * 0.5), (xr, y0 + hh)], fill=rgba(PRINT_W, 90), width=S)
        tracked(d, (min(xr, x0 + ww - 30 * S), y0 + hh * 0.5 - 9 * S), "RT60", font(FONT_MED, 13 * S), rgba(PRINT_W, 150), track=0.5 * S)
        hit_marker()
        labels = ("0", "%.1f S" % (axis_s / 2), "%.1f S" % axis_s)
    elif kind == "delay":
        # alternating left / right echoes at T, 2T, 3T ...
        T = 0.2
        for k in range(1, 5):
            xx = x0 + ww * (k * T / axis_s)
            db = -3.0 - 8.0 * (k - 1)
            col = ECHO_L if k % 2 == 1 else R_COL
            yt = y_of_db(db, y0, hh)
            d.rectangle([xx - 3 * S, yt, xx + 3 * S, y0 + hh], fill=rgba(col, 220))
        hit_marker()
        tracked(d, (x0 + ww * 0.2 / axis_s, y0 + hh + 11 * S), "T", font(FONT_MED, 14 * S), rgba(PRINT_W, 170), track=0)
        labels = ("0", "L R L R", "1 S")
    else:
        Tg = 0.28
        snap = 0.012

        def gate_curve(t):
            up = min(1.0, 0.18 + 0.82 * min(1.0, t / 0.035))
            if kind == "nonlin":
                lv = 0.92 * up * (1.0 - 0.18 * t / Tg)
                return lv if t < Tg else (lv * max(0.0, 1.0 - (t - Tg) / snap) if t < Tg + snap else 1e-4)
            if kind == "gate":
                th = Tg * 0.78
                if t < th:
                    return 0.95 * up * (1.0 - 0.10 * t / th)
                if t < Tg:
                    return 0.85 * (1.0 - 0.6 * (t - th) / (Tg - th))
                if t < Tg + snap:
                    return 0.34 * (1.0 - (t - Tg) / snap)
                return 1e-4
            if kind == "reverse":
                if t < Tg:
                    return max(1e-4, 0.95 * (t / Tg) ** 2.2)
                return 0.95 * max(1e-4, 1.0 - (t - Tg) / snap) if t < Tg + snap else 1e-4
            # duck: low while the hit plays, then blooms back and decays
            if t < 0.03:
                return 0.04
            u = (t - 0.03) / 0.26
            return min(1.0, 0.04 + 0.95 * (1 - math.exp(-4.5 * u))) * math.exp(-1.2 * max(0.0, t - 0.2))
        pts = [(x0 + ww * k / N, y_of_db(amp_db(gate_curve(k / N * axis_s)), y0, hh)) for k in range(N + 1)]
        draw_curve(pts, ACCENT)
        hit_marker()
        if kind in ("nonlin", "gate", "reverse"):
            xg = x0 + ww * Tg / axis_s
            d.line([(xg, y0 + hh * 0.08), (xg, y0 + hh)], fill=rgba(PRINT_W, 90), width=S)
            tracked(d, (xg + 4 * S, y0 + hh * 0.10), "CUT", font(FONT_SEMI, 14 * S), rgba(PRINT_W, 200), track=1.0 * S, anchor="lm")
        labels = ("0", "%d MS" % (axis_s * 500), "%d MS" % (axis_s * 1000))
    tracked(d, (x0, y0 + hh + 12 * S), labels[0], font(FONT_MED, 14 * S), rgba(PRINT_W, 170), track=0, anchor="lm")
    tracked(d, (x0 + ww / 2, y0 + hh + 12 * S), labels[1], font(FONT_MED, 14 * S), rgba(PRINT_W, 170), track=S * 0.6)
    tracked(d, (x0 + ww, y0 + hh + 12 * S), labels[2], font(FONT_MED, 14 * S), rgba(PRINT_W, 170), track=0, anchor="rm")
    return downsample(im, w, h)


MODE_KINDS = ["room", "hall1", "hall2", "plate", "delay"]
SHAPE_KINDS = ["gate", "nonlin", "reverse", "duck"]


def mode_strip():
    """One frame per Mode (Room .. Gate); the Gate frame is clear, the shape strip shows over it."""
    w, h = DISP[2], DISP[3]
    strip = Image.new("RGBA", (w, h * 6), (0, 0, 0, 0))
    for i, k in enumerate(MODE_KINDS):
        strip.paste(env_frame(k), (0, i * h))
    return strip


def shape_strip():
    w, h = DISP[2], DISP[3]
    strip = Image.new("RGBA", (w, h * 4), (0, 0, 0, 0))
    for i, k in enumerate(SHAPE_KINDS):
        strip.paste(env_frame(k), (0, i * h))
    return strip


# ------------------------------------------------------------------------------------------------------------------
# Layout table: every live control, shared by TUI.json and the previews
# ------------------------------------------------------------------------------------------------------------------
def face_widgets():
    wg = []
    s = KSIZE
    for p in ("E.Level", "Pre EQ", "Time"):
        c = KC[p]
        wg.append(dict(kind="face", param=p, x=int(c[0] - s / 2), y=int(c[1] - KCY), size=s, strip="k_cap.png", frames=127))
    c = KC["Mode"]
    wg.append(dict(kind="face", param="Mode", x=int(c[0] - s / 2), y=int(c[1] - KCY), size=s, strip="k_mode.png", frames=6))
    ls = 26
    wg.append(dict(kind="led", param="Effect On", x=int(LED_C[0] - ls / 2), y=int(LED_C[1] - ls / 2), size=ls, strip="led_check.png", frames=2))
    px0, py0, px1, py1 = [int(round(v)) for v in (gx(PAD_PH[0]), gy(PAD_PH[1]), gx(PAD_PH[2]), gy(PAD_PH[3]))]
    wg.append(dict(kind="button", param="Effect On", x=px0, y=py0, w=px1 - px0, h=py1 - py0, on="pad_on.png", off="pad_off.png"))
    return wg


def deck_widgets():
    wg = []
    for c, ((title, params), cx) in enumerate(zip(DECK_COLS, COL_CX)):
        for r, p in enumerate(params):
            cy = ROW_CY[r]
            wg.append(dict(kind="knob", param=p, cx=cx, cy=cy, size=DKNOB, frames=frames_of(p),
                           strip="deck_knob_%d.png" % frames_of(p), col=c))
    tx, ty, tw, th = KEY_BOX
    wg.append(dict(kind="button", param="Effect On", x=tx, y=ty, w=tw, h=th, on="key_on.png", off="key_off.png"))
    x, y, w, h = TIME_BOX
    wg.append(dict(kind="readout", param="Time", x=x + 96, y=y + 6, w=w - 102, h=h - 12))
    wg.append(dict(kind="display", param="Mode", x=DISP[0], y=DISP[1], w=DISP[2], h=DISP[3], strip="env_mode.png", frames=6))
    wg.append(dict(kind="display", param="Shape", x=DISP[0], y=DISP[1], w=DISP[2], h=DISP[3], strip="env_shape.png", frames=4, gate=True))
    return wg


def pedal_widgets():
    return face_widgets() + deck_widgets()


# ------------------------------------------------------------------------------------------------------------------
# TUI
# ------------------------------------------------------------------------------------------------------------------
def build_tui(widgets, defs_extra):
    defs = list(defs_extra.items())
    bgc = "ff101214"
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), bgc)))
    defs.append(("menu overlay", overlay_component("MenuOverlay", menu_overlay_data(), bgc)))
    ch = []
    for wd in widgets:
        p = wd["param"]
        remap = [("Data", H(p))]
        k = wd["kind"]
        if k == "knob":
            name = "deck_knob_%d" % wd["frames"]
            x, y, w, h = widget_box(wd)
            ch.append(entry(p, name, obj(("version", 1), ("handleName", "Data")), "%d %d %d %d" % (x, y, w, h), "Yes", "Hide", "Always",
                            remap=remap))
        elif k == "face":
            name = "face_" + wd["strip"].split(".")[0]
            ch.append(entry(p + " face", name, obj(("version", 1), ("handleName", "Data")),
                            "%d %d %d %d" % (wd["x"], wd["y"], wd["size"], wd["size"]), "Yes", "Hide", "Always", remap=remap))
        elif k == "button":
            ch.append(entry(p + " button " + wd["on"].split(".")[0], "Button", button_data(wd["on"], wd["off"], 1, 1),
                            "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
        elif k == "led":
            s = wd["size"]
            strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", wd["strip"]),
                        ("numFrames", wd["frames"]), ("handleName", "Data"))
            ch.append(entry(p + " led", "Image", strip, "%d %d %d %d" % (wd["x"], wd["y"], s, s), "No", "Hide", "Always", remap=remap))
        elif k == "readout":
            ch.append(entry(p + " readout", "time readout", obj(("version", 1), ("handleName", "Data")),
                            "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
        elif k == "display":
            strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", wd["strip"]),
                        ("numFrames", wd["frames"]), ("handleName", "Data"))
            inv = ["IndexedEnabling/%d/%d/%s" % (5, 6, H("Mode"))] if wd.get("gate") else None
            ch.append(entry("envelope " + p, "Image", strip, "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]),
                            "No", "Hide", "Always", remap=remap, invalidating=inv))
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    defs.extend(bdefs.items())
    tabs = [obj(("version", 1), ("tabName", "PEDAL"), ("fnKeyIndex", 0), ("fnKeySubIndex", 0),
                ("componentDefinition", component_definition([], ch, "ff101214", bg_image="bg_pedal.png")),
                ("qlinkBoundsData", pedal_qrects())),
            obj(("version", 1), ("tabName", "BENT"), ("fnKeyIndex", 1), ("fnKeySubIndex", 0),
                ("componentDefinition", component_definition([], bchildren, "ff101214", bg_image="bg_bent.png")),
                ("qlinkBoundsData", brects))]
    replacements = []
    for n, c in CHOICES.items():
        replacements.append(obj(("key", H(n)), ("value", list(c))))
    for n in BOOLS:
        replacements.append(obj(("key", H(n)), ("value", ["Off", "On"])))
    page = obj(("version", 1),
               ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                            ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in defs]))),
               ("replacementStrings", replacements),
               ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("tabs", tabs))
    return obj(("pageData", page))


def build_qlinks():
    def qmap(groups):
        m = {}
        for c, params in enumerate(groups):
            for r, p in enumerate(params):
                if p:
                    m[13 + c - 4 * r] = P[p]
        return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))

    face = [list(DECK_COLS[0][1]), list(DECK_COLS[1][1]), list(DECK_COLS[2][1]), [None] * 4]
    entries = [obj(("Tab", 1), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap(face))),
               obj(("Tab", 2), ("SubTab", 1), ("Bank Direction", "Column"),
                   ("Q-Links", qmap(bent_spec.qlink_columns(bent_spec.SPEC))))]
    prog = qmap([list(DECK_COLS[0][1]), list(DECK_COLS[1][1]), list(DECK_COLS[2][1]), ["Effect On", None, None, None]])
    return obj(("version", 4), ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", obj(("version", 4), ("map", entries))),
               ("Program Mode Q-Links", prog))


# ------------------------------------------------------------------------------------------------------------------
# Previews
# ------------------------------------------------------------------------------------------------------------------
DEMO = {"Level": 64, "E.Level": 76, "Pre EQ": 64, "Time": 70, "Mode": 5, "Effect On": 1, "Shape": 1, "Hold": 110, "Threshold": 60,
        "Snap": 30, "Pre-Delay": 10, "Width": 64, "Lo Cut": 10}
DEMO_TEXT = {"Level": "+0.0 dB", "E.Level": "60 %", "Pre EQ": "Flat", "Time": "285 ms", "Mode": "Gate", "Shape": "Nonlin",
             "Hold": "92 %", "Threshold": "-25 dB", "Snap": "6.3 ms", "Pre-Delay": "11.8 ms", "Width": "100 %", "Lo Cut": "26 Hz"}


def norm_of(p):
    v = DEMO.get(p, 0)
    if p in CHOICES:
        return v / max(1, len(CHOICES[p]) - 1)
    if p in BOOLS:
        return float(v)
    return v / 127.0


def render_preview(bg, widgets, assets, qrects=None):
    im = bg.copy()
    d = ImageDraw.Draw(im, "RGBA")
    vf = font(FONT_SEMI, 17)
    for wd in widgets:
        p, k = wd["param"], wd["kind"]
        if k == "knob":
            s = wd["size"]
            fi = int(round(norm_of(p) * (wd["frames"] - 1)))
            im.alpha_composite(frame(assets[wd["strip"]], fi, wd["frames"]), (wd["cx"] - s // 2, wd["cy"] - s // 2))
            tracked(d, (wd["cx"], wd["cy"] - s // 2 + s + PILL_DY + VAL_H / 2), DEMO_TEXT.get(p, ""), vf, rgba(VAL_COL), track=0.5)
        elif k == "face":
            fi = int(round(norm_of(p) * (wd["frames"] - 1)))
            im.alpha_composite(frame(assets[wd["strip"]], fi, wd["frames"]), (wd["x"], wd["y"]))
        elif k == "button":
            im.alpha_composite(assets[wd["on"] if norm_of(p) >= 0.5 else wd["off"]], (wd["x"], wd["y"]))
        elif k == "led":
            im.alpha_composite(frame(assets[wd["strip"]], int(DEMO.get(p, 0)), wd["frames"]), (wd["x"], wd["y"]))
        elif k == "readout":
            tracked(d, (wd["x"] + wd["w"] / 2, wd["y"] + wd["h"] / 2), DEMO_TEXT.get(p, ""), font(FONT_SEMI, 22), rgba(VAL_COL), track=0.5)
        elif k == "display":
            if wd.get("gate"):
                if DEMO["Mode"] == 5:
                    im.alpha_composite(frame(assets[wd["strip"]], DEMO["Shape"], wd["frames"]), (wd["x"], wd["y"]))
            else:
                im.alpha_composite(frame(assets[wd["strip"]], DEMO["Mode"], wd["frames"]), (wd["x"], wd["y"]))
    for q in (qrects or []):
        x, y, w, h = map(int, q.split())
        d.rounded_rectangle([x, y, x + w, y + h], radius=10, outline=(255, 162, 26, 255), width=3)
    return im


# ------------------------------------------------------------------------------------------------------------------
def draw_pedal_tab():
    im = Image.new("RGBA", (W, HT), BG_BOT + (255,))
    im.alpha_composite(linear(W, HT, BG_TOP, BG_BOT, 90).convert("RGBA"))
    draw_pedal(im)
    draw_deck(im)
    return im


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("params")
    ap.add_argument("out")
    ap.add_argument("--preview")
    ap.add_argument("--marker-font", default="sedgwick", help="sedgwick (ships) or a path to a font for mock-ups only")
    a = ap.parse_args()
    if a.marker_font != "sedgwick":
        bent_board.set_marker_font("slopdogz", a.marker_font)
    check_params(a.params)
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    # the face's knobs: 270 degrees, MIN at 7:30; the MODE knob points at its six numbers
    save("k_cap.png", cream_strip(KCAP, KSKIRT, sweep_angles(127), KSIZE, drop=KDROP))
    save("k_mode.png", cream_strip(KCAP, KSKIRT, MODE_ANGLES, KSIZE, drop=KDROP))
    save("led_check.png", led_strip(26, [None, LED_RED]))
    pad_w = int(round(gx(PAD_PH[2]))) - int(round(gx(PAD_PH[0])))
    pad_h = int(round(gy(PAD_PH[3]))) - int(round(gy(PAD_PH[1])))
    save("pad_on.png", blank(pad_w, pad_h))
    save("pad_off.png", blank(pad_w, pad_h))
    # the deck: the same cream knob, bigger (choices step through their positions)
    r = DKNOB // 2 - 6
    for fr in sorted({wd["frames"] for wd in deck_widgets() if wd["kind"] == "knob"}):
        save("deck_knob_%d.png" % fr, cream_strip(int(r * 0.80), r, sweep_angles(fr), DKNOB))
    save("key_on.png", key_img(True))
    save("key_off.png", key_img(False))
    save("env_mode.png", mode_strip())
    save("env_shape.png", shape_strip())

    bg_pedal = draw_pedal_tab()
    # value slots printed into the background (an Image widget under the value label was not drawn on the MPC)
    dd = ImageDraw.Draw(bg_pedal, "RGBA")
    for wd in deck_widgets():
        if wd["kind"] == "knob":
            x0 = wd["cx"] - 59
            y0 = wd["cy"] - wd["size"] // 2 + wd["size"] + PILL_DY
            dd.rounded_rectangle([x0, y0, x0 + 118, y0 + VAL_H], radius=5, fill=(4, 5, 6, 255), outline=(60, 64, 70, 255))
    bg_pedal.convert("RGB").save(os.path.join(a.out, "bg_pedal.png"), optimize=True)

    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)

    defs = {}
    for fr in sorted({wd["frames"] for wd in deck_widgets() if wd["kind"] == "knob"}):
        defs["deck_knob_%d" % fr] = knob_cell_def("deck_knob_%d.png" % fr, DKNOB, fr)
    for wd in face_widgets():
        if wd["kind"] == "face":
            nm = "face_" + wd["strip"].split(".")[0]
            if nm not in defs:
                defs[nm] = face_knob_def(wd["strip"], wd["size"], wd["frames"])
    defs["time readout"] = readout_def(TIME_BOX[2] - 102, TIME_BOX[3] - 12)
    tui = build_tui(pedal_widgets(), defs)
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(tui) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")

    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        render_preview(bg_pedal, pedal_widgets(), assets, pedal_qrects()).convert("RGB").save(os.path.join(a.preview, "Gatez - PEDAL.png"))
        render_preview(bg_pedal, pedal_widgets(), assets, None).convert("RGB").save(os.path.join(a.preview, "Gatez - PEDAL (clean).png"))
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "Gatez - BENT.png"))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
