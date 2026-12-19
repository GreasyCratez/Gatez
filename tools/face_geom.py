"""Gatez face geometry, shared by the painter (face_paint.py) and the 3D bake (render_pedal.py). No imports.

Face units are the reference photo's own pixels (briefs/Gatez-ref, never shipped) measured from the pedal's top left
corner: photo x 210..1050, y 150..1600 -> u 0..840, v 0..1450.
Model space (Blender): inches, x to the right, y to the back (top of the pedal), z up, origin under the box's centre.
The print is painted on a "screen grid": the 334 x 580 px rectangle the 0.1.x flat face used (top left 34, 12), at
TEX texture pixels per grid pixel, so every label keeps the place it had on the flat face.
"""
FW, FH = 840, 1450
PED_W = 2.75                              # inches across
PED_L = PED_W / 0.566                     # about 4.86 long (the compact pedal's proportions)
H = 1.05                                  # the lower body (the hinged lid with the pad)
H_UP = 0.91                               # the upper housing (the control panel) sits a little lower

GRID_X, GRID_Y, GRID_W, GRID_H = 34, 12, 334, 580
TEX = 5


def u_of(photo_x):
    return photo_x - 210.0


def v_of(photo_y):
    return photo_y - 150.0


def model_xy(u, v):
    """Face units -> model x, y."""
    return (u / FW - 0.5) * PED_W, (0.5 - v / FH) * PED_L


def uv_of_grid(sx, sy):
    """Screen-grid pixels -> face units."""
    return (sx - GRID_X) / GRID_W * FW, (sy - GRID_Y) / GRID_H * FH


# rectangles in photo coordinates (x0, y0, x1, y1)
HOUSING = (260, 150, 1000, 626)           # the upper housing (88 % of the body's width)
BODY = (210, 612, 1050, 1600)             # the lower body
PANEL = (277, 168, 983, 592)              # the black panel
PAD = (262, 1085, 1010, 1560)             # the rubber pad

# face knobs: cap centres on the screen grid; radii in face units
KNOBS = {"E.Level": (96, 105), "Pre EQ": (165, 105), "Time": (234, 105), "Mode": (306, 105)}
CAP_R, SKIRT_R = 57.0, 70.0
KNOB_H = 0.30                             # inches; low, so the labels behind stay readable
LED = (200, 46)                           # screen grid
LED_R = 6.5                               # screen grid px
MODE_ANGLES = [-120, -90, -60, -30, 0, 30]          # six detents 30 degrees apart, 1 at eight o'clock
MODE_BOX = {2: (262, 46), 3: (276, 46), 4: (292, 46), 5: (306, 46), 6: (320, 46), 1: (264, 137)}
