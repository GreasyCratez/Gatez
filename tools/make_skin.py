#!/usr/bin/env python3
"""Gatez skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

0.2.0: the pedal as a 3D object, after the RV-2 Digital Reverb's front photo (briefs/Gatez-ref/), by the route of
Slicez 0.2.0 and Prismz 0.1.1 (handbook references/pedal-3d-process.md, desk-and-margins.md). tools/chassis/pedal.png
is a path-traced plate (tools/render_pedal.py, Blender; the print and the pad's moulding are tools/face_paint.py),
chassis/desk.png the butcher-block desk under the same lights, anchors.json where every live control sits. This script
needs no Blender: it lays the desk, the deck on it, the pedal plate over both, and draws only the moving parts (the four
knobs' black lines, the CHECK lamp). No brand, logo or product name of the real pedal; our spin is "Gated / Gatez /
GZ-2" and the Greasy.wtf mark moulded in the pad.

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
import face_geom as G  # noqa: E402  the face's positions, shared with the painter and the Blender bake

FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")
FONT_MONT = os.path.join(HERE, "fonts", "Montserrat-VF.ttf")          # OFL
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
GUN = (92, 91, 97)            # the gunmetal paint (the deck's frame)
GUN_HI = (134, 134, 141)
GUN_LO = (50, 49, 55)
GUN_EDGE = (20, 20, 24)
PRINT_W = (238, 236, 228)        # print on the black deck
CREAM = (233, 221, 187)          # the knob caps (sampled 231, 219, 186)
RUBBER = (40, 41, 44)
LED_RED = (255, 24, 48)
LED_UNLIT = (78, 16, 22)
DECK = (16, 16, 19)
ACCENT = (226, 78, 178)          # fuchsia, the BENT mask's colour
ACCENT_HI = (255, 150, 220)
ECHO_L = (236, 224, 190)         # the delay's left echoes (the knob cream), so the legend has four colours
VAL_COL = (238, 240, 240)
W, HT = 1280, 628
SS = 4

# the baked plates (tools/render_pedal.py): the pedal on a transparent film, the desk, where the live parts sit
CHASSIS = os.path.join(HERE, "chassis")
with open(os.path.join(CHASSIS, "anchors.json"), encoding="utf-8") as _f:
    ANCH = json.load(_f)
MARGIN = 26                      # wood showing round the deck (handbook desk-and-margins.md)
GAP = 22                         # wood between the pedal and the deck


def _pedal_right():
    """The pedal's right-most solid pixel on the screen (its side jacks), read off the plate."""
    a = np.asarray(Image.open(os.path.join(CHASSIS, "pedal.png")).convert("RGBA"))[..., 3]
    return int(np.where((a > 200).any(axis=0))[0].max())


CHIP_PAD = 4                     # BENT's Chip keys: clear pixels above and below for a 48 px touch target
FACE_S = 64                      # a face knob's cell, centred on its cap
LED_S = 26

# the deck: beside the pedal, a margin of wood round it
DX0, DX1 = _pedal_right() + GAP, W - MARGIN
DY0, DY1 = MARGIN, HT - MARGIN
DISP = (DX1 - 8 - 10 - 304, 66, 304, 206)     # the envelope picture (x, y, w, h)
CARD_X0, CARD_X1 = DISP[0] - 12, DISP[0] + DISP[2] + 12
_L, _R = DX0 + 8, CARD_X0 - 6
COL_CX = tuple(int(round(_L + (_R - _L) * (2 * i + 1) / 6.0)) for i in range(3))
ROW_CY = (123, 249, 375, 501)
DKNOB = 70
NAME_DY = 12
PILL_DY = 24
VAL_H = 24
CELL_W = 140
TIME_BOX = (DISP[0] + 4, 388, 296, 44)
KEY_BOX = (DISP[0] + 4, 448, 296, 112)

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
                entry("value", "Label", label("Value", argb(VAL_COL), 22.0), "%d %d %d %d" % ((w - 118) // 2, size + PILL_DY, 118, VAL_H),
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
# Hardware: the deck's cream knobs (the face's knobs are geometry in the Blender plate)
# ------------------------------------------------------------------------------------------------------------------
def knob_base(big, rc, rs):
    """A cream cap in a black knurled ring, seen from straight above, one top-left light."""
    cx = cy = big / 2
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([cx - rs * 0.98 + rs * 0.12, cy - rs * 0.98 + rs * 0.16, cx + rs * 0.98 + rs * 0.12, cy + rs * 0.98 + rs * 0.16],
                               fill=(0, 0, 0, 170))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(rs * 0.10)))
    d = ImageDraw.Draw(im)
    d.ellipse([cx - rs, cy - rs, cx + rs, cy + rs], fill=(15, 15, 17, 255))
    ridges = 40
    for k in range(ridges):                                    # the knurl: a ring of ridges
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


def cream_strip(rc, rs, angles, size, ptr_w=0.17):
    """A deck knob's film strip: transparent round it; the pointer is a black line, one frame per angle."""
    big = size * SS
    base, cx, cy = knob_base(big, rc * SS, rs * SS)
    frames = len(angles)
    strip = Image.new("RGBA", (size, size * frames), (0, 0, 0, 0))
    for fi, ang in enumerate(angles):
        im = base.copy()
        pointer_line(ImageDraw.Draw(im), cx, cy, ang, rc * SS * 0.34, rc * SS * 0.985, rc * SS * ptr_w)
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def face_origin(name):
    c = ANCH["knobs"][name]["c"]
    return int(round(c[0] - FACE_S / 2.0)), int(round(c[1] - FACE_S / 2.0))


def face_pointer_strip(name, angles):
    """A pedal knob's black line in the plate's own perspective, from the anchors (cap centre, one cap radius along x
    and along y): only the line, the cap itself is in the plate."""
    a = ANCH["knobs"][name]
    c = np.array(a["c"])
    ex, ey = np.array(a["ex"]) - c, np.array(a["ey"]) - c
    ox, oy = face_origin(name)
    strip = Image.new("RGBA", (FACE_S, FACE_S * len(angles)), (0, 0, 0, 0))
    for fi, ang in enumerate(angles):
        t = math.radians(ang)
        along = ex * math.sin(t) + ey * math.cos(t)
        across = ex * math.cos(t) - ey * math.sin(t)
        pts = [c + along * r + across * s * 0.095 for r, s in ((0.30, -1), (0.96, -1), (0.96, 1), (0.30, 1))]
        im = Image.new("RGBA", (FACE_S * SS, FACE_S * SS), (16, 16, 18, 0))
        ImageDraw.Draw(im).polygon([((q[0] - ox) * SS, (q[1] - oy) * SS) for q in pts], fill=(16, 16, 18, 255))
        strip.paste(downsample(im, FACE_S, FACE_S), (0, fi * FACE_S))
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


# ------------------------------------------------------------------------------------------------------------------
# The deck (ours) and the envelope card
# ------------------------------------------------------------------------------------------------------------------
DECK_COLS = (("REVERB", ("E.Level", "Time", "Mode", "Pre EQ")),
             ("GATE", ("Shape", "Hold", "Threshold", "Snap")),
             ("SPACE", ("Pre-Delay", "Width", "Lo Cut", "Level")))
DECK_NAMES = {"E.Level": "E.LEVEL", "Time": "TIME", "Mode": "MODE", "Pre EQ": "PRE EQ", "Shape": "SHAPE", "Hold": "HOLD",
              "Threshold": "THRESHOLD", "Snap": "SNAP", "Pre-Delay": "PRE-DELAY", "Width": "WIDTH", "Lo Cut": "LO CUT", "Level": "LEVEL"}


def lay_panel(im, pan, x, y):
    """Lay the deck on the desk: a tight contact shadow and a wider soft one, thrown right and down like the pedal's
    (the key light is up and to the left)."""
    a = pan.getchannel("A")
    for dx, dy, blur, alpha in ((2, 3, 2.5, 150), (7, 10, 13, 115)):
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        sh.paste((18, 10, 4, alpha), (x + dx, y + dy), a)
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)))
    im.alpha_composite(pan, (x, y))


def draw_deck(im):
    # the deck: a black panel in a gunmetal frame, the pedal's own colours
    dw, dh = DX1 - DX0, DY1 - DY0
    lay_panel(im, gun_slab(dw, dh, 18, 4.0, 3.0, seed=71, bright=0.92), DX0, DY0)
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([DX0, DY0, DX1 - 1, DY1 - 1], radius=18, outline=GUN_EDGE + (255,), width=2)
    arr = np.asarray(Image.new("RGBA", (dw - 16, dh - 16), rgba(DECK)), np.float32).copy()
    arr[:, :, :3] += noise(dw - 16, dh - 16, 11, blur=0.8, amp=1.5)[:, :, None]
    inner = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")
    m = Image.new("L", inner.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, inner.width - 1, inner.height - 1], radius=12, fill=255)
    im.paste(inner, (DX0 + 8, DY0 + 8), m)
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([DX0 + 8, DY0 + 8, DX1 - 9, DY1 - 9], radius=12, outline=(0, 0, 0, 255), width=1)
    tracked(d, (DX0 + 26, 46), "GATE DECK", font(FONT_SEMI, 17), rgba(PRINT_W), track=3.0, anchor="lm")
    tracked(d, (CARD_X0 - 16, 46), "OURS: NOT ON THE PEDAL", font(FONT_MED, 14), rgba(ACCENT), track=2.0, anchor="rm")
    d.line([(DX0 + 26, 58), (CARD_X0 - 16, 58)], fill=rgba(PRINT_W, 90), width=1)
    for (title, params), cx in zip(DECK_COLS, COL_CX):
        tracked(d, (cx, 71), title, font(FONT_SEMI, 15), rgba(ACCENT), track=2.4)
        for r, p in enumerate(params):
            tracked(d, (cx, ROW_CY[r] + DKNOB // 2 + NAME_DY), DECK_NAMES[p], font(FONT_SEMI, 17), rgba(PRINT_W), track=1.2)
    # the envelope card
    d.line([(CARD_X0 - 6, DY0 + 16), (CARD_X0 - 6, DY1 - 16)], fill=rgba(PRINT_W, 50), width=1)
    mid = DISP[0] + DISP[2] / 2
    tracked(d, (mid, 46), "THE ENVELOPE", font(FONT_SEMI, 17), rgba(PRINT_W), track=3.0)
    x, y, w, h = DISP
    d.rounded_rectangle([x - 4, y - 4, x + w + 4, y + h + 4], radius=8, fill=(6, 7, 8, 255), outline=(60, 64, 70, 255), width=1)
    leg = font(FONT_MED, 15)
    rows = (("REVERB", ACCENT), ("THE HIT", (176, 182, 190)), ("LEFT ECHO", ECHO_L), ("RIGHT ECHO", (96, 200, 230)))
    for k, (t, col) in enumerate(rows):
        lx = DISP[0] + 6 + (k % 2) * 160
        ly = 295 + (k // 2) * 24
        d.rounded_rectangle([lx, ly - 7, lx + 14, ly + 7], radius=3, fill=rgba(col))
        d.text((lx + 22, ly - 10), t, font=leg, fill=rgba(PRINT_W, 220))
    d.text((DISP[0] + 6, 336), "height = level in dB    time runs right", font=leg, fill=rgba(PRINT_W, 170))
    d.text((DISP[0] + 6, 356), "GATE mode: TIME is the gate length", font=leg, fill=rgba(PRINT_W, 170))
    tracked(d, (TIME_BOX[0] + 10, TIME_BOX[1] + TIME_BOX[3] / 2), "TIME", font(FONT_SEMI, 17), rgba(PRINT_W), track=1.5, anchor="lm")
    d.rounded_rectangle([TIME_BOX[0] + 96, TIME_BOX[1] + 6, TIME_BOX[0] + TIME_BOX[2] - 6, TIME_BOX[1] + TIME_BOX[3] - 6],
                        radius=6, fill=(4, 5, 6, 255), outline=(60, 64, 70, 255))
    tracked(d, (mid, 577), "THE KEY TURNS THE EFFECT ON AND OFF", font(FONT_MED, 15), rgba(ACCENT, 210), track=0.8)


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
FACE_STRIPS = (("E.Level", "k_level.png"), ("Pre EQ", "k_eq.png"), ("Time", "k_time.png"), ("Mode", "k_mode.png"))


def pad_rect():
    x0, y0, x1, y1 = [int(round(v)) for v in ANCH["pad"]]
    return x0, y0, x1 - x0, y1 - y0


def face_widgets():
    wg = []
    for p, strip in FACE_STRIPS:
        x, y = face_origin(p)
        wg.append(dict(kind="face", param=p, x=x, y=y, size=FACE_S, strip=strip, frames=6 if p == "Mode" else 127))
    lx, ly = ANCH["led"]["c"]
    wg.append(dict(kind="led", param="Effect On", x=int(round(lx - LED_S / 2.0)), y=int(round(ly - LED_S / 2.0)), size=LED_S,
                   strip="led_check.png", frames=2))
    x, y, w, h = pad_rect()
    wg.append(dict(kind="button", param="Effect On", x=x, y=y, w=w, h=h, on="pad_on.png", off="pad_off.png"))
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
    # BENT looks as before, but the SDK wants 48 px touch targets: the Chip keys' cells grow 4 px up and down (their
    # pictures are padded with clear pixels to match, see main)
    layout = bent_board.control_layout
    bent_board.control_layout = lambda ctl, row, col: [dict(w_, y=w_["y"] - CHIP_PAD, h=w_["h"] + 2 * CHIP_PAD)
                                                       if w_["kind"] == "bseg" else w_ for w_ in layout(ctl, row, col)]
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    bent_board.control_layout = layout
    defs.extend(bdefs.items())
    tabs = [obj(("version", 1), ("tabName", "PEDAL"), ("fnKeyIndex", 0), ("fnKeySubIndex", 0),
                ("componentDefinition", component_definition([], ch, "ff5e4330", bg_image="bg_pedal.png")),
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
def plate(name, mode):
    im = Image.open(os.path.join(CHASSIS, name)).convert(mode)
    if im.size != (W, HT):
        raise ValueError("tools/chassis/%s must be %dx%d" % (name, W, HT))
    return im


def draw_pedal_tab():
    im = plate("desk.png", "RGBA")
    draw_deck(im)
    im.alpha_composite(plate("pedal.png", "RGBA"))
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
    for p, strip in FACE_STRIPS:
        save(strip, face_pointer_strip(p, G.MODE_ANGLES if p == "Mode" else sweep_angles(127)))
    save("led_check.png", led_strip(26, [None, LED_RED]))
    _, _, pad_w, pad_h = pad_rect()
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
    bent_assets = bent_board.make_assets(bent_spec.SPEC)
    for n, im in bent_assets.items():
        if n.startswith("bend_seg_"):
            tall = blank(im.width, im.height + 2 * CHIP_PAD)
            tall.paste(im, (0, CHIP_PAD))
            save(n, tall)
        else:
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
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, bent_assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "Gatez - BENT.png"))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
