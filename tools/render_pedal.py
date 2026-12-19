"""Optional art bake: blender -b -P tools/render_pedal.py [-- --draft] [-- --desk] [-- --dry]  (Blender 5.x), after
python tools/face_paint.py and python tools/desk_wood.py --out build/desk.

The normal MPC build uses this script's checked-in results in tools/chassis/: pedal.png (the plate, 1280 x 628, RGBA on
a transparent film with the pedal's own shadow; make_skin.py lays it over the desk and the deck), desk.png (--desk: the
butcher-block desk alone under the same lights, the page background) and anchors.json (where every live part sits on the
screen). All geometry, materials and lighting are original. Positions are in inches (face_geom.py).
Same route as Slicez 0.2.0 / Prismz 0.1.1 (handbook references/pedal-3d-process.md, desk-and-margins.md).
--cpu renders on the processor (a busy GPU), --samples=N sets the samples of a full render (default 220).
--dry prints where the pedal lands on the screen and renders nothing (for framing).
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import face_geom as G  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
DRAFT = "--draft" in ARGS
DESK = "--desk" in ARGS
DRY = "--dry" in ARGS
OUT = TOOLS / "chassis"
DESKTEX = TOOLS.parent / "build" / "desk"          # desk_wood.py --out build/desk
OUT.mkdir(exist_ok=True)
SW, SH = 1280, 628


def arg(name, default):
    return float(next((a.split("=")[1] for a in ARGS if a.startswith("--%s=" % name)), default))


TILT = math.radians(arg("tilt", 12.0))
DIST = arg("dist", 22.9)
LENS = arg("lens", 70.0)
CAMX = arg("camx", 3.90)
SHX = arg("shx", 0.0078)
SHY = arg("shy", -0.011)
# the plate's pad moulding: white in pad_height.png is this many inches above the pad's underside
PAD_RISE = 0.11

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = 24 if DRAFT else int(next((a.split("=")[1] for a in ARGS if a.startswith("--samples=")), 220))
scene.cycles.use_denoising = True
prefs = bpy.context.preferences.addons["cycles"].preferences
for backend in () if "--cpu" in ARGS else ("OPTIX", "CUDA", "HIP", "METAL"):      # --cpu: when the GPU is busy
    try:
        prefs.compute_device_type = backend
        prefs.refresh_devices()
        if any(dev.type == backend for dev in prefs.devices):
            for dev in prefs.devices:
                dev.use = dev.type == backend
            scene.cycles.device = "GPU"
            break
    except (TypeError, RuntimeError):
        continue
scene.render.resolution_x, scene.render.resolution_y = SW, SH
scene.render.resolution_percentage = 100
scene.render.film_transparent = not DESK
scene.render.image_settings.color_mode = "RGB" if DESK else "RGBA"
scene.world = bpy.data.worlds.new("Soft studio")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.42, 0.42, 0.44, 1)
scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.35
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"


def srgb(c):
    return tuple(((v / 255.0) / 12.92) if v / 255.0 <= 0.04045 else (((v / 255.0) + 0.055) / 1.055) ** 2.4 for v in c)


def material(name, color, metal=0.0, rough=0.4, coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*color, 1)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    if coat:
        p.inputs["Coat Weight"].default_value = coat
        p.inputs["Coat Roughness"].default_value = 0.08
    return m


def image_node(nt, path, colour=True, extension="EXTEND"):
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = bpy.data.images.load(str(path))
    if not colour:
        t.image.colorspace_settings.name = "Non-Color"
    t.extension = extension
    t.interpolation = "Cubic"
    return t


chrome = material("Chrome", (0.86, 0.85, 0.83), 1.0, 0.10)
nickel = material("Satin nickel", (0.55, 0.54, 0.52), 1.0, 0.32)
rust = material("Dark screw", srgb((62, 48, 40)), 0.8, 0.40)
black = material("Black knurl", (0.016, 0.016, 0.019), 0.0, 0.24, 0.5)
skirt_black = material("Knob skirt", (0.030, 0.030, 0.034), 0.45, 0.24, 0.6)   # catches the light on its ribs
rubber = material("Black plastic", (0.010, 0.010, 0.011), 0.0, 0.5)
bezel = material("Lamp bezel", (0.02, 0.02, 0.02), 0.0, 0.3, 0.3)
lens_red = material("Lamp lens", srgb((92, 14, 20)), 0.0, 0.10, 0.9)
cream = material("Cream cap", srgb((228, 215, 180)), 0.0, 0.34, 0.45)
GUN = srgb((90, 89, 96))


# ---- the paint: the face print projected straight down on the top, plain gunmetal on the walls -----------------------
def paint_material():
    m = bpy.data.materials.new("Gunmetal enamel")
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Location"].default_value = (0.5, 0.5, 0)
    mp.inputs["Scale"].default_value = (1.0 / G.PED_W, 1.0 / G.PED_L, 1)
    tex = image_node(nt, OUT / "face.png")
    mask = image_node(nt, OUT / "face_mask.png", colour=False)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    top = nt.nodes.new("ShaderNodeMapRange")
    top.inputs["From Min"].default_value = 0.55
    top.inputs["From Max"].default_value = 0.90
    mixc = nt.nodes.new("ShaderNodeMix")
    mixc.data_type = "RGBA"
    mixc.inputs["A"].default_value = (*GUN, 1)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], mask.inputs["Vector"])
    nt.links.new(geo.outputs["Normal"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], top.inputs["Value"])
    nt.links.new(top.outputs["Result"], mixc.inputs["Factor"])
    nt.links.new(tex.outputs["Color"], mixc.inputs["B"])
    nt.links.new(mixc.outputs["Result"], bsdf.inputs["Base Color"])
    pm = nt.nodes.new("ShaderNodeMix")                  # how much "paint": 1 on the walls, the mask on the top
    pm.data_type = "FLOAT"
    pm.inputs["A"].default_value = 1.0
    nt.links.new(top.outputs["Result"], pm.inputs["Factor"])
    nt.links.new(mask.outputs["Color"], pm.inputs["B"])

    def lerp(lo, hi):
        r = nt.nodes.new("ShaderNodeMapRange")
        r.inputs["To Min"].default_value = lo
        r.inputs["To Max"].default_value = hi
        nt.links.new(pm.outputs["Result"], r.inputs["Value"])
        return r.outputs["Result"]

    nt.links.new(lerp(0.0, 0.38), bsdf.inputs["Metallic"])
    nt.links.new(lerp(0.52, 0.36), bsdf.inputs["Roughness"])
    nt.links.new(lerp(0.06, 0.40), bsdf.inputs["Coat Weight"])
    nt.links.new(lerp(0.22, 0.5), bsdf.inputs["Specular IOR Level"])
    bsdf.inputs["Coat Roughness"].default_value = 0.10
    vo = nt.nodes.new("ShaderNodeTexNoise")             # the metal flake's sparkle
    vo.inputs["Scale"].default_value = 110
    vo.inputs["Detail"].default_value = 0
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Distance"].default_value = 0.006
    nt.links.new(tc.outputs["Object"], vo.inputs["Vector"])
    nt.links.new(vo.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(lerp(0.0, 0.55), bump.inputs["Strength"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return m


paint = paint_material()


# ---- geometry ----------------------------------------------------------------------------------------------------------
def finish(obj, name, mat, bevel=0.0, segments=4):
    obj.name = name
    obj.data.materials.append(mat)
    if bevel:
        mod = obj.modifiers.new("Rolled edge", "BEVEL")
        mod.width = bevel
        mod.segments = segments
        normal = obj.modifiers.new("Machined normals", "WEIGHTED_NORMAL")
        normal.keep_sharp = True
    return obj


def link(name, me):
    o = bpy.data.objects.new(name, me)
    scene.collection.objects.link(o)
    return o


def slab(name, rect, z0, z1, mat, radius, bevel, segments=8):
    """A die-cast slab: rect = photo coordinates (x0, y0, x1, y1), corners rounded in plan, then every edge rolled.
    The mesh sits in model coordinates (origin stays at 0, so the print projects by x, y)."""
    x0, y1 = G.model_xy(G.u_of(rect[0]), G.v_of(rect[1]))
    x1, y0 = G.model_xy(G.u_of(rect[2]), G.v_of(rect[3]))
    pts = []
    for cx, cy, a0 in ((x1 - radius, y1 - radius, 0), (x0 + radius, y1 - radius, 90), (x0 + radius, y0 + radius, 180),
                       (x1 - radius, y0 + radius, 270)):
        for i in range(13):
            a = math.radians(a0 + 90 * i / 12)
            pts.append((cx + radius * math.cos(a), cy + radius * math.sin(a)))
    bm = bmesh.new()
    lo = [bm.verts.new((x, y, z0)) for x, y in pts]
    hi = [bm.verts.new((x, y, z1)) for x, y in pts]
    n = len(pts)
    for i in range(n):
        bm.faces.new((lo[i], lo[(i + 1) % n], hi[(i + 1) % n], hi[i]))
    bm.faces.new(hi)
    bm.faces.new(list(reversed(lo)))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = link(name, me)
    me.materials.append(mat)
    mod = o.modifiers.new("Rolled edge", "BEVEL")
    mod.width = bevel
    mod.segments = segments
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(40)
    mod.harden_normals = False
    for f in me.polygons:
        f.use_smooth = True
    normal = o.modifiers.new("Machined normals", "WEIGHTED_NORMAL")
    normal.keep_sharp = True
    return o


def cyl(name, loc, r, h, mat, rot=(0, 0, 0), bevel=0.012, n=96):
    bpy.ops.mesh.primitive_cylinder_add(vertices=n, radius=r, depth=h, location=loc, rotation=rot)
    o = bpy.context.object
    for f in o.data.polygons:
        f.use_smooth = len(f.vertices) == 4
    return finish(o, name, mat, bevel)


def lathe(name, x, y, z0, profile, mat, knurl=0, depth=0.0, seg=288):
    """A turned part from (z, r, knurl weight) rings; knurl > 0 cuts that many ribs where the weight is 1."""
    bm = bmesh.new()
    loops = []
    for zf, rf, kw in profile:
        loop = []
        for i in range(seg):
            a = i * math.tau / seg
            rib = 1.0 - depth * kw * (0.5 - 0.5 * math.cos(knurl * a)) if knurl else 1.0
            loop.append(bm.verts.new((rf * rib * math.cos(a), rf * rib * math.sin(a), zf)))
        loops.append(loop)
    for la, lb in zip(loops, loops[1:]):
        for i in range(seg):
            j = (i + 1) % seg
            bm.faces.new((la[i], la[j], lb[j], lb[i]))
    cap = bm.verts.new((0, 0, profile[-1][0]))
    for i in range(seg):
        bm.faces.new((loops[-1][i], loops[-1][(i + 1) % seg], cap))
    bm.faces.new(list(reversed(loops[0])))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for f in me.polygons:
        f.use_smooth = True
    me.set_sharp_from_angle(angle=math.radians(50))
    o = link(name, me)
    o.location = (x, y, z0)
    me.materials.append(mat)
    return o


# the upper housing (the control panel) and the hinged lid, both painted
slab("Upper housing", G.HOUSING, 0.0, G.H_UP, paint, 0.12, 0.07)
slab("Lid", G.BODY, 0.0, G.H, paint, 0.14, 0.10, 12)


# ---- the rubber pad: a real moulding (lip, field, the mark standing proud) from pad_height.png ------------------------
def pad_mesh():
    x0, y1 = G.model_xy(G.u_of(G.PAD[0]), G.v_of(G.PAD[1]))
    x1, y0 = G.model_xy(G.u_of(G.PAD[2]), G.v_of(G.PAD[3]))
    himg = bpy.data.images.load(str(OUT / "pad_height.png"))
    himg.colorspace_settings.name = "Non-Color"
    iw, ih = himg.size
    buf = [0.0] * (iw * ih * himg.channels)
    himg.pixels.foreach_get(buf)
    ch = himg.channels
    nx, ny, R = 600, 380, 0.11
    z_base = G.H - 0.02

    def rounded(x, y):
        """Pull a grid point outside the rounded rectangle back onto its corner arc."""
        cx = min(max(x, x0 + R), x1 - R)
        cy = min(max(y, y0 + R), y1 - R)
        dx, dy = x - cx, y - cy
        d = math.hypot(dx, dy)
        if d > R:
            x, y = cx + dx * R / d, cy + dy * R / d
        edge = R - min(d, R) if d > 0 else min(x - x0, x1 - x, y - y0, y1 - y)
        return x, y, edge

    verts, uvs = [], []
    for j in range(ny + 1):
        fy = j / ny
        for i in range(nx + 1):
            fx = i / nx
            x, y, edge = rounded(x0 + (x1 - x0) * fx, y0 + (y1 - y0) * fy)
            h = buf[(int(fy * (ih - 1)) * iw + int(fx * (iw - 1))) * ch]
            roll = math.sin(min(1.0, max(0.0, edge) / 0.045) * math.pi / 2)      # the lip rolls down at the border
            verts.append((x, y, G.H + 0.012 + h * PAD_RISE * roll))
            uvs.append((fx, fy))
    faces = []
    for j in range(ny):
        for i in range(nx):
            a = j * (nx + 1) + i
            faces.append((a, a + 1, a + nx + 2, a + nx + 1))
    # the skirt round the moulding
    ring = ([i for i in range(nx + 1)] + [j * (nx + 1) + nx for j in range(1, ny + 1)]
            + [ny * (nx + 1) + i for i in range(nx - 1, -1, -1)] + [j * (nx + 1) for j in range(ny - 1, 0, -1)])
    first = len(verts)
    for k in ring:
        verts.append((verts[k][0], verts[k][1], z_base))
        uvs.append(uvs[k])
    n = len(ring)
    for k in range(n):
        faces.append((ring[(k + 1) % n], ring[k], first + k, first + (k + 1) % n))
    me = bpy.data.meshes.new("Pad")
    me.from_pydata(verts, [], faces)
    me.update()
    uvl = me.uv_layers.new(name="UVMap")
    loop_verts = [0] * len(me.loops)                    # bulk copies: per-loop access is far too slow on this mesh
    me.loops.foreach_get("vertex_index", loop_verts)
    uvl.uv.foreach_set("vector", [c for v in loop_verts for c in uvs[v]])
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.set_sharp_from_angle(angle=math.radians(60))
    m = bpy.data.materials.new("Pad rubber")
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    tex = image_node(nt, OUT / "pad.png")
    nt.links.new(tex.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.50
    b.inputs["Specular IOR Level"].default_value = 0.42
    tc = nt.nodes.new("ShaderNodeTexCoord")
    no = nt.nodes.new("ShaderNodeTexNoise")
    no.inputs["Scale"].default_value = 70
    no.inputs["Detail"].default_value = 2
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.35
    bump.inputs["Distance"].default_value = 0.006
    nt.links.new(tc.outputs["Object"], no.inputs["Vector"])
    nt.links.new(no.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    me.materials.append(m)
    link("Pad", me)
    return (x0, x1, y0, y1)


pad = pad_mesh()


def at(u_photo, v_photo):
    return G.model_xy(G.u_of(u_photo), G.v_of(v_photo))


# ---- the four knobs: a knurled black skirt, a cream cap set in its top (the black line is the skin's film strip) ------
UNIT = G.PED_W / G.FW
anchors = {}
for name, (sx, sy) in G.KNOBS.items():
    x, y = G.model_xy(*G.uv_of_grid(sx, sy))
    R, Rc, h = G.SKIRT_R * UNIT, G.CAP_R * UNIT, G.KNOB_H
    z0 = G.H_UP
    lathe("Skirt " + name, x, y, z0, [(0.0, R * 1.02, 1.0), (0.03, R * 1.03, 1.0), (h * 0.80, R, 1.0),
                                      (h * 0.90, R * 0.975, 0.3), (h * 0.93, Rc * 1.03, 0.0), (h * 0.90, Rc * 1.0, 0.0)],
          skirt_black, knurl=36, depth=0.11)
    lathe("Cap " + name, x, y, z0, [(h * 0.82, Rc * 0.99, 0.0), (h * 0.97, Rc * 0.985, 0.0), (h * 0.992, Rc * 0.95, 0.0),
                                    (h, Rc * 0.90, 0.0)], cream)
    ztop = z0 + h
    anchors[name] = dict(c=(x, y, ztop), ex=(x + Rc, y, ztop), ey=(x, y + Rc, ztop))

# the CHECK lamp: a black bezel, a dark red dome (the skin lights it)
lx, ly = G.model_xy(*G.uv_of_grid(*G.LED))
LR = G.LED_R / G.GRID_W * G.PED_W
cyl("Lamp bezel", (lx, ly, G.H_UP + 0.012), LR * 1.15, 0.03, bezel, bevel=0.010, n=48)
bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=LR * 0.82, location=(lx, ly, G.H_UP + 0.022))
dome = bpy.context.object
dome.scale = (1, 1, 0.75)
for f in dome.data.polygons:
    f.use_smooth = True
dome.data.materials.append(lens_red)
LED_Z = G.H_UP + 0.022 + LR * 0.82 * 0.75

HW = G.PED_W / 2


def side_x(rect, side):
    """Model x of a slab's left (-1) or right (+1) wall."""
    return G.model_xy(G.u_of(rect[0] if side < 0 else rect[2]), 0)[0]


# the OUTPUT B jack on the upper housing's left side: washer, hex nut, threaded barrel
jy = at(260, 545)[1]
jx = side_x(G.HOUSING, -1)
rot = (0, math.pi / 2, 0)
cyl("Jack B washer", (jx - 0.012, jy, 0.56), 0.25, 0.024, nickel, rot, bevel=0.005)
cyl("Jack B nut", (jx - 0.075, jy, 0.56), 0.225, 0.10, chrome, rot, bevel=0.016, n=6)
cyl("Jack B barrel", (jx - 0.175, jy, 0.56), 0.165, 0.11, chrome, rot, bevel=0.010)
for k in range(4):
    cyl("Jack B thread", (jx - 0.135 - k * 0.027, jy, 0.56), 0.172, 0.009, nickel, rot, bevel=0.002)
cyl("Jack B bore", (jx - 0.232, jy, 0.56), 0.105, 0.004, rubber, rot, bevel=0)
# the lid's pivot screws (the photo's two dark heads at the top of the lid)
for side in (-1, 1):
    wx = side_x(G.BODY, side)
    py_ = at(260, 692)[1] - 0.20
    cyl("Pivot screw", (wx + side * 0.030, py_, G.H - 0.24), 0.095, 0.085, rust, rot, bevel=0.028, n=32)
    cyl("Pivot slot", (wx + side * 0.073, py_, G.H - 0.24), 0.045, 0.006, rubber, rot, bevel=0, n=6)
# the thumbscrew under the pad, on the front wall
fy = at(210, 1600)[1]
rotf = (math.pi / 2, 0, 0)
cyl("Thumbscrew washer", (0, fy - 0.010, 0.52), 0.235, 0.020, nickel, rotf, bevel=0.004, n=48)
lathe_o = lathe("Thumbscrew", 0, 0, 0, [(0.0, 0.185, 1.0), (0.015, 0.205, 1.0), (0.19, 0.205, 1.0), (0.215, 0.165, 0.0)],
                black, knurl=30, depth=0.10, seg=180)
lathe_o.rotation_euler = rotf
lathe_o.location = (0, fy - 0.015, 0.52)


# ---- the desk: the house butcher block (tools/desk_wood.py), shadow catcher under the pedal ---------------------------
TABLE_W, TABLE_H, TABLE_CX = 18.0, 10.0, CAMX
wood = bpy.data.materials.new("Butcher block")
wood.use_nodes = True
wn = wood.node_tree
wb = wn.nodes["Principled BSDF"]
wtc = wn.nodes.new("ShaderNodeTexCoord")
wmp = wn.nodes.new("ShaderNodeMapping")
wmp.inputs["Location"].default_value = (0.5 - TABLE_CX / TABLE_W, 0.5, 0)
wmp.inputs["Scale"].default_value = (1.0 / TABLE_W, 1.0 / TABLE_H, 1)
wcol = image_node(wn, DESKTEX / "desk_albedo.png", extension="REPEAT")
whgt = image_node(wn, DESKTEX / "desk_height.png", colour=False, extension="REPEAT")
wbump = wn.nodes.new("ShaderNodeBump")
wbump.inputs["Strength"].default_value = 0.22
wbump.inputs["Distance"].default_value = 0.012
wrough = wn.nodes.new("ShaderNodeMapRange")       # pores and seams stay matt, the sanded wood takes the oil
wrough.inputs["To Min"].default_value = 0.68
wrough.inputs["To Max"].default_value = 0.50
wn.links.new(wtc.outputs["Object"], wmp.inputs["Vector"])
wn.links.new(wmp.outputs["Vector"], wcol.inputs["Vector"])
wn.links.new(wmp.outputs["Vector"], whgt.inputs["Vector"])
wn.links.new(wcol.outputs["Color"], wb.inputs["Base Color"])
wn.links.new(whgt.outputs["Color"], wbump.inputs["Height"])
wn.links.new(wbump.outputs["Normal"], wb.inputs["Normal"])
wn.links.new(whgt.outputs["Color"], wrough.inputs["Value"])
wn.links.new(wrough.outputs["Result"], wb.inputs["Roughness"])
wb.inputs["Coat Weight"].default_value = 0.10
wb.inputs["Coat Roughness"].default_value = 0.34

bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 0, 0))
catcher = bpy.context.object
catcher.name = "Desk"
catcher.data.materials.append(wood)
catcher.is_shadow_catcher = not DESK


def area(name, loc, power, color, size, height, aim=(0, 0, 1.0)):
    bpy.ops.object.light_add(type="AREA", location=loc)
    ob = bpy.context.object
    ob.name = name
    ob.rotation_euler = (Vector(aim) - ob.location).to_track_quat("-Z", "Y").to_euler()
    ob.data.energy = power
    ob.data.color = color
    ob.data.shape = "RECTANGLE"
    ob.data.size = size
    ob.data.size_y = height


area("Key softbox", (-7.5, 4.0, 12), 1500, (1.0, 0.97, 0.92), 9, 7)
area("Front fill", (1.5, -11, 7.0), 420, (1.0, 0.98, 0.95), 10, 3)
area("Right edge", (9, 1, 5.5), 420, (0.86, 0.92, 1.0), 4, 6)
area("Back strip", (0, 11, 7.0), 380, (1.0, 0.92, 0.82), 10, 1.2)

# camera: in front of and above the pedal; aimed to its right, so the pedal stands on the left and shows its right wall
target = Vector((CAMX, 0.0, G.H * 0.55))
bpy.ops.object.camera_add(location=target + Vector((0, -math.sin(TILT) * DIST, math.cos(TILT) * DIST)))
cam = bpy.context.object
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.type = "PERSP"
cam.data.lens = LENS
cam.data.shift_x = SHX
cam.data.shift_y = SHY
scene.camera = cam
bpy.context.view_layer.update()


def pixel(pos):
    v = world_to_camera_view(scene, cam, Vector(pos))
    return [round(SW * v.x, 2), round(SH * (1 - v.y), 2)]


layout = {"knobs": {k: {n: pixel(p) for n, p in d.items()} for k, d in anchors.items()}}
layout["led"] = dict(c=pixel((lx, ly, LED_Z)))
x0, x1, y0, y1 = pad
pad_pts = [pixel((x_, y_, G.H + 0.08)) for x_ in (x0, x1) for y_ in (y0, y1)]
layout["pad"] = [min(p[0] for p in pad_pts), min(p[1] for p in pad_pts), max(p[0] for p in pad_pts), max(p[1] for p in pad_pts)]
corners = [pixel((*at(px_, py__), z)) for px_ in (210, 1050) for py__, z in ((150, 0), (150, G.H_UP), (1600, 0), (1600, G.H))]
layout["box"] = [min(c[0] for c in corners), min(c[1] for c in corners), max(c[0] for c in corners), max(c[1] for c in corners)]
print("BOX", layout["box"], "thumb", pixel((0, fy - 0.23, 0.32)), "jack B", pixel((side_x(G.HOUSING, -1) - 0.23, at(260, 545)[1], 0.56)),
      "pad", layout["pad"])
if DRY:
    sys.exit(0)
if not DESK:
    (OUT / "anchors.json").write_text(json.dumps(layout, indent=1) + "\n")
else:
    for ob in scene.objects:
        if ob.type == "MESH" and ob is not catcher:
            ob.hide_render = True
scene.render.filepath = str(OUT / ("desk.png" if DESK else ("pedal_draft.png" if DRAFT else "pedal.png")))
bpy.ops.render.render(write_still=True)
