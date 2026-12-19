#!/usr/bin/env python3
"""The Gatez face print (0.2.0): the flat artwork that tools/render_pedal.py lays on the 3D box.

    python tools/face_paint.py        writes tools/chassis/face.png (colour), face_mask.png (white = metal-flake paint,
                                      black = ink and panel), pad.png (the rubber pad's colour) and pad_height.png (its
                                      moulding: lip, field and the Greasy.wtf mark standing proud)

The print is the 0.1.x flat face's own drawing (the RV-2 front photo's layout with our spin: "Gated / Gatez / GZ-2" and
our mark moulded in the pad), drawn at face_geom.TEX times its old screen size. All drawn from code; fixed seeds.
"""
import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import face_geom as G
import gc_mark     # the Greasy.wtf mark

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "chassis")
FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MONT = os.path.join(HERE, "fonts", "Montserrat-VF.ttf")          # OFL
FONT_JURA = os.path.join(HERE, "fonts", "Jura-VF.ttf")                # OFL (the model code under the wordmark)

GUN = (90, 89, 96)                # the gunmetal paint
PANEL = (12, 12, 14)
PRINT_W = (240, 238, 230)         # print on the black panel
PRINT_C = (236, 233, 222)         # cream print on the gunmetal
RUBBER = (38, 39, 42)
CHIP = (188, 195, 202)            # bare primer where the paint has chipped
S = G.TEX
W, HT = G.GRID_W * S, G.GRID_H * S
GROW = 1.05                       # the 3D pedal is a little smaller on screen than the flat one: print 5 % larger


def T(sx, sy):
    """Screen-grid pixels -> texture pixels."""
    return (sx - G.GRID_X) * S, (sy - G.GRID_Y) * S


def gx(x):
    return G.GRID_X + (x - 210) / G.FW * G.GRID_W


def gy(y):
    return G.GRID_Y + (y - 150) / G.FH * G.GRID_H


def rgba(rgb, a=255):
    return tuple(rgb) + (a,)


def font(path, size):
    return ImageFont.truetype(path, max(1, int(round(size * S))))


def _var(path, size, weight):
    f = font(path, size)
    try:
        f.set_variation_by_axes([weight])
    except Exception:
        pass
    return f


def mont(size, weight=800):
    return _var(FONT_MONT, size * GROW, weight)


def jura(size, weight=700):
    return _var(FONT_JURA, size, weight)


class Sheet:
    """An ink layer (L mask) per colour, drawn in screen-grid coordinates."""

    def __init__(self):
        self.inks = {}

    def mask(self, ink):
        if ink not in self.inks:
            m = Image.new("L", (W, HT), 0)
            self.inks[ink] = (m, ImageDraw.Draw(m))
        return self.inks[ink]

    def width(self, text, fnt, track):
        d = self.mask(PRINT_W)[1]
        return sum(d.textlength(c, font=fnt) for c in text) / S + track * (len(text) - 1)

    def text(self, xy, text, fnt, ink=PRINT_W, track=0.0, anchor="mm"):
        """Tracked text. anchor 'mm' = centred on xy, 'lm' = left, 'rm' = right."""
        d = self.mask(ink)[1]
        total = self.width(text, fnt, track)
        x = xy[0] - total / 2 if anchor[0] == "m" else (xy[0] - total if anchor[0] == "r" else xy[0])
        asc, desc = fnt.getmetrics()
        tx, ty = T(x, xy[1])
        ty -= (asc + desc) / 2 - desc * 0.35
        for ch in text:
            d.text((tx, ty), ch, font=fnt, fill=255)
            tx += d.textlength(ch, font=fnt) + track * S
        return total

    def narrow(self, xy, text, size, ink=PRINT_W, sx=0.86, weight=700, track=0.3, anchor="mm"):
        """Print in Montserrat at a narrower set width (full height, less width). Returns the width (grid px)."""
        f = mont(size, weight)
        d = self.mask(ink)[1]
        wd = sum(d.textlength(c, font=f) for c in text) + track * S * (len(text) - 1)
        hh = int(size * S * 2.2)
        tmp = Image.new("L", (int(wd + 4 * S), hh), 0)
        td = ImageDraw.Draw(tmp)
        asc, desc = f.getmetrics()
        x = 2 * S
        for c in text:
            td.text((x, hh / 2 - (asc + desc) / 2 + desc * 0.35), c, font=f, fill=255)
            x += td.textlength(c, font=f) + track * S
        w1 = max(1, int(round(tmp.width * sx)))
        tmp = tmp.resize((w1, hh), Image.LANCZOS)
        px, py = T(*xy)
        px = px - w1 / 2 if anchor[0] == "m" else (px - w1 if anchor[0] == "r" else px)
        m = self.mask(ink)[0]
        lay = Image.new("L", m.size, 0)
        lay.paste(tmp, (int(round(px)), int(round(py - hh / 2))))
        m.paste(255, (0, 0), lay)
        return wd * sx / S

    def line(self, pts, ink=PRINT_W, width=1.0):
        self.mask(ink)[1].line([T(*p) for p in pts], fill=255, width=int(round(width * S)), joint="curve")

    def rect(self, box, ink=PRINT_W, width=1.0, radius=0, fill=False):
        d = self.mask(ink)[1]
        b = list(T(box[0], box[1])) + list(T(box[2], box[3]))
        d.rounded_rectangle(b, radius=radius * S, fill=255 if fill else None, outline=None if fill else 255,
                            width=int(round(width * S)))

    def dot(self, x, y, r, ink=PRINT_W):
        self.mask(ink)[1].ellipse(list(T(x - r, y - r)) + list(T(x + r, y + r)), fill=255)

    def poly(self, pts, ink=PRINT_W):
        self.mask(ink)[1].polygon([T(*p) for p in pts], fill=255)

    def paste(self, mask, x, y, ink):
        m = self.mask(ink)[0]
        lay = Image.new("L", m.size, 0)
        px, py = T(x, y)
        lay.paste(mask, (int(round(px)), int(round(py))))
        m.paste(255, (0, 0), lay)

    def stamp(self, im, mask_im):
        for ink, (m, _) in self.inks.items():
            lay = Image.new("RGBA", (W, HT), rgba(ink, 0))
            lay.putalpha(m)
            im.alpha_composite(lay)
            mask_im.paste(0, (0, 0), m)

    # a boxed number / letter: outlined, or a solid plate with the glyph knocked out
    def boxed(self, x, y, ch, w=13, h=14, fnt=None, solid=False, under=None):
        fnt = fnt or font(FONT_SEMI, 13 * GROW)
        if solid:
            self.rect((x - w / 2, y - h / 2, x + w / 2, y + h / 2), radius=3, fill=True)
            self.text((x, y), ch, fnt, ink=under)
        else:
            self.rect((x - w / 2, y - h / 2, x + w / 2, y + h / 2), width=0.9)
            self.text((x, y), ch, fnt)


# --- the wordmark: our own letters in the real mark's style (a monoline face with squarish round bowls) --------------
def _arc(cx, cy, r, a0, a1, n=24):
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
        left = 0.30 if s > 0.25 else 0.26                          # the crossbar's reach left of the stem
        w = left + (0.76 if s > 0.25 else 0.56)
        r = min(R, 0.40)
        stem = [(left, cap + (0.10 if s > 0.25 else -0.06)), (left, r)] + _arc(left + r, r, r, 180, 270) + [(w, 0)]
        return [stem, [(0, 1.0), (w, 1.0)]], [], w
    if ch == "z":
        w = 1.24
        dx = s * 1.30
        polys = [[(-s / 2, 1 - s / 2), (w + s / 2, 1 - s / 2), (w + s / 2, 1 + s / 2), (-s / 2, 1 + s / 2)],
                 [(-s / 2, -s / 2), (w + s / 2, -s / 2), (w + s / 2, s / 2), (-s / 2, s / 2)],
                 [(w + s / 2 - dx, 1 - s / 2), (w + s / 2, 1 - s / 2), (-s / 2 + dx, s / 2), (-s / 2, s / 2)]]
        return [], polys, w
    raise ValueError(ch)


def wordmark_mask(text, unit, s, R, cap, gap, ss=2):
    """`text` in our drawn face as a mask. Returns (mask, baseline y in the mask). unit = texture px per x-height."""
    U = unit * ss
    gl = [glyph(ch, s, R, cap) for ch in text]
    width = sum(g[2] for g in gl) + s * len(gl) + gap * (len(gl) - 1)
    mw, mh = int(width * U) + 4 * ss, int((cap + 0.10 + s) * U) + 4 * ss
    m = Image.new("L", (mw, mh), 0)
    d = ImageDraw.Draw(m)
    base_y = mh - 2 * ss - s / 2 * U
    x = 2 * ss + s / 2 * U

    def P(pt):
        return (x + pt[0] * U, base_y - pt[1] * U)

    for paths, polys, w in gl:
        for pth in paths:
            d.line([P(q) for q in pth], fill=255, width=int(round(s * U)), joint="curve")
        for pg in polys:
            d.polygon([P(q) for q in pg], fill=255)
        x += (w + s + gap) * U
    # a hair of rounding on the cut stroke ends, as the real print has
    m = m.filter(ImageFilter.GaussianBlur(s * U * 0.10)).point(lambda v: 255 if v > 127 else 0).filter(ImageFilter.GaussianBlur(ss * 0.35))
    return m.resize((mw // ss, mh // ss), Image.LANCZOS), (base_y + s / 2 * U) / ss


# --- the paint, the chips -------------------------------------------------------------------------------------------
def gun_paint(seed=68):
    """Gunmetal enamel with a metal flake that still reads at screen size (flecks about 1 screen px)."""
    rng = np.random.default_rng(seed)

    def grain(cell, r_hi, r_lo, hi, lo):
        h, w = HT // cell + 1, W // cell + 1
        r = rng.random((h, w)).astype(np.float32)
        a = rng.uniform(0.35, 1.0, (h, w)).astype(np.float32)
        f = (r > r_hi) * a * hi - (r < r_lo) * a * lo
        im = Image.fromarray(np.clip(f + 128, 0, 255).astype(np.uint8), "L").resize((W, HT), Image.BICUBIC)
        return np.asarray(im, np.float32) - 128.0

    base = np.zeros((HT, W, 3), np.float32) + np.array(GUN, np.float32)
    n = grain(4, 0.945, 0.05, 80.0, 30.0) + grain(2, 0.95, 0.06, 40.0, 16.0)
    base += n[..., None] * np.array([0.96, 0.97, 1.0], np.float32)
    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB").convert("RGBA")


def chip(im, mask_im, x, y, size, seed):
    """A paint chip: a small irregular flake of bare primer, a hair of shadow on its upper left where the paint stands."""
    size *= S
    n = int(size * 1.6 + 8 * S)
    rng = np.random.default_rng(seed)
    f = Image.fromarray((rng.random((n, n)) * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(max(0.9 * S, size * 0.17)))
    a = np.asarray(f, np.float32)
    a = (a - a.mean()) / (a.std() + 1e-6)
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    rr = np.hypot((xx - n / 2) * 1.25, yy - n / 2) / (size / 2)
    m = Image.fromarray((np.clip((0.92 - rr + a * 0.50) * 3.0, 0, 1) * 235).astype(np.uint8), "L")
    px, py = T(x, y)
    at = (int(px - n / 2), int(py - n / 2))
    edge = Image.new("RGBA", (n, n), (28, 28, 32, 0))
    edge.putalpha(m.point(lambda v: int(v * 0.55)))
    im.alpha_composite(edge, (at[0] - S // 2, at[1] - S // 2))
    flake = Image.new("RGBA", (n, n), CHIP + (0,))
    flake.putalpha(m)
    im.alpha_composite(flake, at)
    mask_im.paste(0, at, m)


# --- the face --------------------------------------------------------------------------------------------------------
def paint_face():
    im = gun_paint()
    mask_im = Image.new("L", (W, HT), 255)
    px0, py0, px1, py1 = gx(G.PANEL[0]), gy(G.PANEL[1]), gx(G.PANEL[2]), gy(G.PANEL[3])

    def box(x0, y0, x1, y1, radius, fill):
        b = list(T(x0, y0)) + list(T(x1, y1))
        ImageDraw.Draw(im).rounded_rectangle(b, radius=radius * S, fill=fill)
        ImageDraw.Draw(mask_im).rounded_rectangle(b, radius=radius * S, fill=0)

    # the black control panel, set into the housing: a shadow line round it, light caught on its far edges
    box(px0 - 1.6, py0 - 1.6, px1 + 1.6, py1 + 1.6, 9, (5, 5, 7, 255))
    ImageDraw.Draw(im).line([T(px0 + 8, py1 + 2.2), T(px1 - 8, py1 + 2.2)], fill=(150, 150, 158, 255), width=S)
    box(px0, py0, px1, py1, 8, PANEL + (255,))
    # the gap between the panel's housing and the hinged lid
    box(gx(G.BODY[0]), gy(G.BODY[1]) - 3.5, gx(G.BODY[2]), gy(G.BODY[1]) + 0.5, 0, (12, 12, 14, 255))
    # the seat round the rubber pad
    box(gx(G.PAD[0]) - 3.5, gy(G.PAD[1]) - 3.5, gx(G.PAD[2]) + 3.5, gy(G.PAD[3]) + 3.5, 12, (14, 14, 16, 255))

    sh = Sheet()
    # --- panel print ---
    sh.narrow((G.LED[0], 28), "CHECK", 15)
    for p, t in (("E.Level", "E.LEVEL"), ("Pre EQ", "PRE EQ"), ("Time", "TIME")):
        sh.narrow((G.KNOBS[p][0], 58), t, 15, sx=0.82)
    sh.narrow((G.MODE_BOX[5][0] - 1, 28), "MODE", 15)
    # MIN MAX / LO HI / S L under the knobs, each with a dot above it
    for p, txts in (("E.Level", ("MIN", "MAX")), ("Pre EQ", ("LO", "HI")), ("Time", ("S", "L"))):
        for sg, t in zip((-1, 1), txts):
            x = G.KNOBS[p][0] + sg * 17
            sh.dot(x, 136.5, 2.5)
            sh.text((x, 148), t, mont(12, 700))
    # the mode numbers: 4 5 6 in boxes over the dial, 2 3 beside them with leaders down to the dial's left, 1 under them
    for n_, (bx, by) in G.MODE_BOX.items():
        sh.boxed(bx, by, str(n_))
    ky = G.KNOBS["Mode"][1]
    x2, x3, x1 = G.MODE_BOX[2][0], G.MODE_BOX[3][0], G.MODE_BOX[1][0]
    sh.line([(x2, 54), (x2, ky - 2), (x2 + 6, ky + 2)], width=0.9)                      # 2: to nine o'clock
    sh.line([(x3 - 1, 54), (x3 - 1, ky - 21), (x3 + 3, ky - 17)], width=0.9)            # 3: to ten o'clock
    sh.line([(x1, 129), (x1, ky + 23), (x1 + 8, ky + 17)], width=0.9)                   # 1: to eight o'clock

    def arrow_left(x, y, s=1.0, ink=PRINT_W):
        sh.line([(x + 3, y), (x + 25 * s, y)], ink=ink, width=max(4.0, 5 * s))
        sh.poly([(x - 4, y), (x + 10 * s, y - 10 * s), (x + 10 * s, y + 10 * s)], ink=ink)

    # OUTPUT B
    yb = 171
    arrow_left(px0 + 10, yb, 0.90)
    w_out = sh.text((px0 + 39, yb), "OUTPUT", mont(18.5, 700), track=0.1, anchor="lm")
    sh.boxed(px0 + 39 + w_out + 15, yb, "B", w=20, h=22, fnt=mont(16.5, 800), solid=True, under=PANEL)
    # the mode legend, lower right of the panel: ROOM and HALL in a low column, PLATE DELAY GATE in a taller one
    nfs = font(FONT_SEMI, 12.4)
    rowh = 14.4
    lx1, ly1 = px1 - 6, py1 - 5
    lxm, lx0 = lx1 - 60, lx1 - 120
    ly0r, ly0l = ly1 - 3 * rowh, ly1 - 2 * rowh
    sh.line([(lx0, ly0l), (lxm, ly0l), (lxm, ly0r), (lx1, ly0r), (lx1, ly1), (lx0, ly1), (lx0, ly0l)], width=0.9)
    sh.line([(lxm, ly0l), (lxm, ly1)], width=0.9)
    for k_ in (1, 2):
        sh.line([(lxm, ly0r + k_ * rowh), (lx1, ly0r + k_ * rowh)], width=0.55)
    sh.line([(lx0, ly0l + rowh), (lxm, ly0l + rowh)], width=0.55)
    for cx0, cx1, y0_, rows_ in ((lx0 + 3, lxm - 3, ly0l, (("1", "ROOM"), ("23", "HALL"))),
                                 (lxm + 3, lx1 - 3, ly0r, (("4", "PLATE"), ("5", "DELAY"), ("6", "GATE")))):
        for i_, (n, t) in enumerate(rows_):
            yy = y0_ + rowh / 2 + i_ * rowh + 0.3
            for j_, c_ in enumerate(n):
                sh.boxed(cx0 + 5 + j_ * 10, yy, c_, w=9, h=11.5, fnt=nfs)
            if cx0 < lxm:
                sh.narrow((cx1, yy), t, 12, sx=0.83, track=0.2, anchor="rm")        # ROOM and HALL end together
            else:
                sh.narrow((cx0 + 13, yy), t, 12, sx=0.83, track=0.2, anchor="lm")

    # --- lower body print (cream on the gunmetal) ---
    ya = gy(716)
    arrow_left(gx(250), ya, s=1.12, ink=PRINT_C)
    big = mont(20.5, 700)
    w_o = sh.text((gx(334), ya), "OUTPUT", big, ink=PRINT_C, track=0.2, anchor="lm")
    xa = gx(334) + w_o + 17
    sh.rect((xa - 11, ya - 12, xa + 11, ya + 12), ink=PRINT_C, radius=3, fill=True)
    sh.text((xa, ya), "A", mont(18.5, 800), ink=(70, 69, 74))
    sh.text((gx(334) + w_o / 2, gy(768)), "(MONO)", mont(15, 700), ink=PRINT_C, track=0.2)
    wi = sh.width("INPUT", big, 0.2)
    sh.text((gx(928) - wi, ya), "INPUT", big, ink=PRINT_C, track=0.2, anchor="lm")
    arrow_left(gx(928) + 12, ya, s=1.12, ink=PRINT_C)
    # the wordmark in the real rhythm: a light small line over a heavy one, then the code (our spin)
    m1, b1 = wordmark_mask("Gated", 16.2 * S, 0.18, 0.38, 1.36, 0.30)
    sh.paste(m1, gx(296), gy(872) - b1 / S, PRINT_C)
    m2, b2 = wordmark_mask("Gatez", 22.4 * S, 0.35, 0.44, 1.29, 0.14)
    sh.paste(m2, gx(958) - m2.width / S, gy(976) - b2 / S, PRINT_C)
    cm = Image.new("L", (130 * S, 44 * S), 0)                            # the code: Jura Bold, thickened
    cd = ImageDraw.Draw(cm)
    f = jura(27, 700)
    x = 4 * S
    for ch in "GZ-2":
        cd.text((x, 4 * S), ch, font=f, fill=255)
        x += cd.textlength(ch, font=f) + 1.6 * S
    cm = cm.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(1.0))
    cm = cm.crop(cm.getbbox())
    sh.paste(cm, gx(958) - cm.width / S, gy(1006), PRINT_C)

    sh.stamp(im, mask_im)
    # a little wear, as on the photo: chips by the wordmark and on the body's right edge, a rubbed housing corner
    for cxp, cyp, sz, sd in ((1012, 918, 12, 3), (1006, 868, 7, 5), (1026, 954, 4, 8), (1034, 1262, 6, 11), (228, 1506, 5, 14)):
        chip(im, mask_im, gx(cxp), gy(cyp), sz, sd)
    chip(im, mask_im, gx(G.HOUSING[2]) - 6, gy(G.HOUSING[1]) + 5, 5, 21)

    im.convert("RGB").save(os.path.join(OUT, "face.png"), optimize=True)
    mask_im.save(os.path.join(OUT, "face_mask.png"), optimize=True)


# --- the rubber pad ---------------------------------------------------------------------------------------------------
def noise(w, h, seed, blur, amp):
    rng = np.random.default_rng(seed)
    n = rng.normal(0, 1, (h, w)).astype(np.float32)
    im = Image.fromarray(np.clip(n * 40 + 128, 0, 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(blur))
    return (np.asarray(im, np.float32) - 128) / 40 * amp


def paint_pad(seed=5):
    """The pad's colour and moulding. Height: white = 1.0 of render_pedal.PAD_RISE (a raised lip, a field set a little
    lower, the Greasy.wtf mark standing proud of it, where the maker's logo is moulded on the real pedal)."""
    w = int(round((G.PAD[2] - G.PAD[0]) / G.FW * G.GRID_W * S))
    h = int(round((G.PAD[3] - G.PAD[1]) / G.FH * G.GRID_H * S))
    fm = Image.new("L", (w, h), 0)
    ImageDraw.Draw(fm).rounded_rectangle([9 * S, 9 * S, w - 9 * S, h - 9 * S], radius=6 * S, fill=255)
    field = np.asarray(fm.filter(ImageFilter.GaussianBlur(1.1 * S)), np.float32) / 255.0
    mk = gc_mark.mask(int(0.70 * w))                 # the Greasy.wtf mark (tools/gc_mark.py), moulded whole
    lm = Image.new("L", (w, h), 0)
    lm.paste(mk, ((w - mk.width) // 2, int(0.33 * h - mk.height / 2)))
    logo = np.asarray(lm.filter(ImageFilter.GaussianBlur(0.55 * S)), np.float32) / 255.0
    hm = 0.55 - field * 0.25 + logo * 0.45
    Image.fromarray(np.clip(hm * 255, 0, 255).astype(np.uint8), "L").save(os.path.join(OUT, "pad_height.png"), optimize=True)
    base = np.zeros((h, w, 3), np.float32) + np.array(RUBBER, np.float32)
    base += noise(w, h, seed, 1.4, 6.0)[:, :, None]                      # the rubber's stipple
    base += noise(w, h, seed + 3, 30.0, 14.0)[:, :, None]                # and a little uneven wear
    base += (logo * 15.0)[:, :, None]                                    # the letters' flat tops, rubbed lighter
    Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB").save(os.path.join(OUT, "pad.png"), optimize=True)


def main():
    os.makedirs(OUT, exist_ok=True)
    paint_face()
    paint_pad()
    print("face_paint: face.png %dx%d, face_mask.png, pad.png, pad_height.png" % (W, HT))


if __name__ == "__main__":
    main()
