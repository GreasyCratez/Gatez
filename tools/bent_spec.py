"""bent_spec.py - Gatez's BENT page: the reverb's board after a circuit bender got to it (drawn by tools/bent_board.py,
the family's shared board; this file only says what is on Gatez's board).

The board: a reverb DSP (U1) clocked by a crystal (Y1), the delay RAM (U2) its eight lines live in, the gate counter
(U3) that times the gated burst, the VCA that does the gating (U4) and the DAC (U5). The bends:
  DRIFT    a pot spliced into the crystal's line                 -> the clock wanders: the delay lines wobble
  FEED     a bodge cap on the RAM's feedback line                 -> the loop gain creeps up and the tail saturates
  CHATTER  a bodge wire on the gate counter's first output        -> the counter sticks: the gate chatters
  TILT     a fat electrolytic across the filter bank's cap        -> the wet goes dark
  CRUSH    kapton over the DAC's low bit lines                    -> fewer bits, held samples
  LEAK     a resistor bridging the VCA                            -> the gate never shuts, hiss leaks in
  CHIP     three jumpers on the counter's firmware pins           -> Stock / Flip (counts backwards: the gate inverts) / Dice
  BEND     the toggle that switches all of it in (down = the stock pedal)
Fuchsia solder mask, a portcullis slamming down on a snare drum in the copper, REV GC-68.

Q-Links in COLUMNS (the house direction): left column (bank 1) Feed, Tilt, Chatter, Drift; right column (bank 2)
Crush, Leak, Chip, BEND. The two-column layout is registered here at import (the Lost Hertz / Puddlez way), so
bent_board.py stays identical to MoodRing's master. The fuchsia mask and the portcullis are registered here too.
"""

import bent_board as bb

# ---- Gatez's own mask and mascot (added to the shared board's tables at import)
bb.MASKS.setdefault("fuchsia", dict(sub=(54, 8, 40), pour=(140, 22, 104), hi=(168, 34, 126), hi2=(196, 56, 150),
                                    hatch=(184, 52, 144), panel=(34, 6, 26), line=(250, 226, 244),
                                    dim=(226, 190, 216), edge=(40, 6, 30), bevel=(160, 46, 120)))

_mascot_mask = bb.mascot_mask


def _portcullis_mask(kind, x, y, s=1.0):
    """A portcullis slamming down on a snare drum. Redrawn bold on 2026-12-10 (the first one, eight thin bars over a
    slotted shell, did not read at board size): a heavy beam, four fat spiked bars and two rails; the spikes stab the
    drum head, each in its own cut so the gold outline separates gate from drum; impact lines fly off the rim."""
    if kind != "portcullis on snare":
        return _mascot_mask(kind, x, y, s)
    from PIL import Image, ImageDraw
    m = Image.new("L", (bb.W * bb.K, bb.H * bb.K), 0)
    d = ImageDraw.Draw(m)
    extras, dots = [], []

    def T(px, py):
        return (x + px * s, y + py * s)

    def poly(points, fill=255):
        d.polygon(bb.pts([T(*q) for q in points]), fill=fill)

    def ell(cx, cy, rx, ry, fill=255):
        a, b = T(cx - rx, cy - ry), T(cx + rx, cy + ry)
        d.ellipse([bb.P(a[0]), bb.P(a[1]), bb.P(b[0]), bb.P(b[1])], fill=fill)

    def rect(x0, y0, x1, y1, fill=255):
        a, b = T(x0, y0), T(x1, y1)
        d.rectangle([bb.P(a[0]), bb.P(a[1]), bb.P(b[0]), bb.P(b[1])], fill=fill)

    # the snare: a shell with four tension rods, and the head, cut free of the shell so its rim shows
    rect(0, 100, 156, 132)
    ell(78, 132, 78, 14)
    for lx in (22, 58, 94, 130):
        rect(lx, 118, lx + 5, 140, 0)                                     # tension rods: slits in the shell
    ell(78, 100, 81, 20, 0)
    ell(78, 100, 78, 17)
    # the portcullis, narrower than the drum: the beam, four spiked bars, two rails
    bars = (12, 49, 86, 123)
    for bx in bars:                                                       # a cut round each spike where it stabs the head
        poly([(bx - 5, 74), (bx + 21, 74), (bx + 21, 80), (bx + 8, 104), (bx - 5, 80)], 0)
    rect(8, 0, 148, 14)
    for bx in bars:
        rect(bx, 14, bx + 16, 76)
        poly([(bx, 76), (bx + 16, 76), (bx + 8, 97)])
    for ry in (28, 52):
        rect(8, ry, 148, ry + 9)
    # the slam: lines flying off the drum's rim, and sparks
    for a0, b0 in (((-5, 90), (-19, 80)), ((161, 90), (175, 80)), ((-7, 106), (-22, 107)), ((163, 106), (178, 107)),
                   ((-4, 124), (-17, 135)), ((160, 124), (173, 135))):
        extras.append(([T(*a0), T(*b0)], 2.6))
    return m, extras, dots


bb.mascot_mask = _portcullis_mask

# ---- the two-column layout (registered into the shared board at import) --------------------------------------
COL_X = (40, 962)                 # left / right column of panels
ROW_Y = (44, 186, 328, 470)       # the four panels of a column, top to bottom


def _slot_box(row, col):
    return COL_X[row], ROW_Y[col], bb.SLOT_W, bb.SLOT_H


def _qlink_rects():
    return ["%d %d %d %d" % (x - 6, ROW_Y[0] - 6, bb.SLOT_W + 12, ROW_Y[3] + bb.SLOT_H - ROW_Y[0] + 12) for x in COL_X]


bb.slot_box = _slot_box
bb.qlink_rects = _qlink_rects
bb.SLOT_X = list(COL_X)


def qlink_columns(spec):
    """The two Q-Link banks as columns, top to bottom (parameter names)."""
    return [[c["param"] for c in spec["top"]], [c["param"] for c in spec["bottom"]]]


LPAD = bb.SLOT_W + 14
RPAD = -14


def lpad(k):
    return (COL_X[0] + LPAD, ROW_Y[k] + bb.SLOT_H + 14)


def rpad(k):
    return (COL_X[1] + RPAD, ROW_Y[k] - 14)


# ---- the parts -------------------------------------------------------------------------------------------------
Y1 = (430, 96)           # crystal
RV1 = (400, 176)         # XTAL pot in the crystal's line
U1 = (640, 100)          # the DSP
U2 = (470, 290)          # delay RAM
U3 = (820, 250)          # gate counter
U4 = (650, 400)          # VCA
C9 = (760, 420)          # SMEAR cap
U5 = (470, 470)          # DAC
U6 = (850, 100)          # output amp
R12 = (690, 800, 528)    # BLEED resistor (x0, x1, y)
JMP = (850, 470)         # CHIP jumpers


def parts(d, lyr):
    _ = lyr
    bb.crystal(d, Y1[0], Y1[1], "12.288")
    bb.silk_text(d, (Y1[0] + 36, Y1[1] - 24), "Y1", 13)
    bb.ceramic(d, Y1[0] + 50, Y1[1] + 26, 9, "22p")
    bb.trimpot(d, RV1[0], RV1[1], 28, 60)
    bb.silk_text(d, (RV1[0] - 12, RV1[1] + 22), "RV1", 13)
    bb.dip(d, U1[0], U1[1], 16, 190, 58, ["VERB DSP", "8-LINE FDN"], print_size=14)
    bb.silk_text(d, (U1[0] - 120, U1[1] + 38), "U1", 14)
    bb.dip(d, U2[0], U2[1], 16, 150, 48, ["DELAY RAM", "8 x 16K"], print_size=13)
    bb.silk_text(d, (U2[0] + 52, U2[1] - 60), "U2", 14)
    bb.dip(d, U3[0], U3[1], 16, 130, 44, ["GATE CTR", "4040"], print_size=13)
    bb.silk_text(d, (U3[0] + 70, U3[1] - 10), "U3", 14)
    bb.dip(d, U4[0], U4[1], 8, 96, 40, ["VCA", "GATE"], print_size=13)
    bb.silk_text(d, (U4[0] - 70, U4[1] - 36), "U4", 14)
    bb.electrolytic(d, C9[0], C9[1], 22, "")
    bb.silk_text(d, (C9[0] + 36, C9[1] - 4), "C9 470u", 13)          # beside the cap (under it the glue swallowed it)
    bb.dip(d, U5[0], U5[1], 8, 96, 40, ["DAC", "24-BIT"], print_size=13)
    bb.silk_text(d, (U5[0] - 70, U5[1] - 36), "U5", 14)
    bb.dip(d, U6[0], U6[1], 8, 90, 38, ["OUT", "NE5532"], print_size=13)
    bb.silk_text(d, (U6[0] + 52, U6[1] - 6), "U6", 14)
    bb.resistor(d, R12[0], R12[1], R12[2])
    bb.silk_text(d, (R12[0] + 44, R12[2] - 30), "R12", 13)
    for k in range(3):
        bb.silk_rect(d, (JMP[0] - 30 + k * 34 - 12, JMP[1] - 10, JMP[0] - 30 + k * 34 + 12, JMP[1] + 10), r=3)
    bb.silk_text(d, (JMP[0] - 48, JMP[1] + 16), "JP1  STOCK FLIP DICE", 12)
    bb.ceramic(d, 846, 306, 9, "10n")
    bb.led(d, 920, 380, 9, (222, 30, 38))
    bb.silk_text(d, (900, 398), "CHECK", 12)


SPEC = dict(
    mask="fuchsia",
    title="GATEZ",
    rev="REV GC-68",
    mascot=("portcullis on snare", 573, 152, 1.0),
    seed=68,
    top=[
        dict(kind="knob", param="Feed", name="Feed", pad_dx=LPAD, to=(U2[0] - 60, U2[1] - 26),
             path=bb.route_hv(lpad(0), (U2[0] - 60, U2[1] - 26))),
        dict(kind="knob", param="Tilt", name="Tilt", pad_dx=LPAD, to=(C9[0] - 20, C9[1] - 14),
             path=bb.route_hv(lpad(1), (C9[0] - 20, C9[1] - 14))),
        dict(kind="knob", param="Chatter", name="Chatter", pad_dx=LPAD, to=(U3[0] - 56, U3[1] + 24),
             path=bb.route_hv(lpad(2), (U3[0] - 56, U3[1] + 24))),
        dict(kind="knob", param="Drift", name="Drift", pad_dx=LPAD, to=(RV1[0] - 14, RV1[1] + 10),
             path=bb.route_hv(lpad(3), (RV1[0] - 14, RV1[1] + 10))),
    ],
    bottom=[
        dict(kind="knob", param="Crush", name="Crush", pad_dx=RPAD, to=(U5[0] + 44, U5[1] - 20),
             path=bb.route_hv(rpad(0), (U5[0] + 44, U5[1] - 20))),
        dict(kind="knob", param="Leak", name="Leak", pad_dx=RPAD, to=(R12[1] - 6, R12[2]),
             path=bb.route_hv(rpad(1), (R12[1] - 6, R12[2]))),
        dict(kind="seg", param="Chip", name="Chip", options=["Stock", "Flip", "Dice"]),
        dict(kind="toggle", param="Bend", name="BEND"),
    ],
    traces=[
        [(Y1[0] + 30, Y1[1]), (U1[0] - 96, U1[1])],                                    # crystal -> DSP
        [(U1[0] + 96, U1[1]), (U6[0] - 46, U6[1])],                                    # DSP -> out amp
        [(U2[0] + 76, U2[1]), (U1[0] - 86, U2[1]), (U1[0] - 86, U1[1] + 30)],          # RAM -> DSP, clear of the mascot
        [(U1[0] + 11, U1[1] + 30), (U1[0] + 11, 154)],                                 # the gate hangs from the DSP: its chain
        [(U5[0] + 48, U5[1]), (U4[0] - 48, U4[1] + 10)],                               # DAC -> VCA
        [(U4[0] + 48, U4[1]), (C9[0] - 22, C9[1])],                                    # VCA -> control cap
    ],
    parts=parts,
    tape=[(560, 470, 70, 20, -8, 49)],
    wires=[
        ((U3[0] - 40, U3[1] - 24), (760, 180), (700, 180), (U1[0] + 60, U1[1] + 28), (226, 60, 60)),            # STICK
        ((RV1[0] + 12, RV1[1] - 10), (410, 140), (420, 120), (Y1[0] - 20, Y1[1] + 8), (60, 160, 236)),          # XTAL
        ((U2[0] + 60, U2[1] + 24), (560, 330), (600, 360), (U4[0] - 40, U4[1] - 18), (240, 200, 40)),          # SKIP
    ],
    leads=[((R12[0] - 6, R12[2]), (U4[0] + 30, U4[1] + 22), 20, 160, (220, 40, 40), 50)],                      # BLEED
    glue=[(C9[0], C9[1], 36, 28)],
    kapton=[(U5[0] + 4, U5[1] + 30, 70, 14, 6, 49)],
    sticker=(1190, 396),
    notes=[
        (340, 226, "bodge a cap", 19, -3),
        (706, 350, "fat filter cap", 19, 3),
        (772, 178, "stick the counter", 19, -3),
        (350, 30, "wobble the clock", 19, 4),
        (380, 520, "cut the low bits", 19, -4),
        (770, 556, "let the gate leak", 19, 3),
        (860, 420, "pick a chip", 19, 4),
        (1130, 548, "flip it", 20, -5),
    ],
    arrows=[[(900, 560), (920, 552), (944, 540)]],
    skulls=[(1150, 120, 10)],
    stars=[(352, 128), (930, 300)],
    tag=(840, 330),
    legend=(360, 566),
)

PRODUCT = "Gatez"
TABS = ["PEDAL", "BENT"]
ACTIVE = 1
DEMO = {"Feed": (0.4, "40 %"), "Tilt": (0.25, "25 %"), "Chatter": (0.0, "Off"), "Drift": (0.35, "35 %"),
        "Crush": (0.5, "50 %"), "Leak": (0.15, "15 %"), "Chip": (1, ""), "Bend": (1, "")}
