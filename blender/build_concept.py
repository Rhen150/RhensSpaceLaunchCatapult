"""
Builds the LaunchCatapult concept modules and a full assembled track, headless:

    blender --background --factory-startup --python blender/build_concept.py [-- options]

Options: --site KEY (default kilimanjaro; "designed" = the old hand-shaped mountain),
         --fixed (old fixed-profile fit with cuttings and tunnels, from tools/site_fit.py;
         default is the terrain-following, no-cut alignment from tools/align_fit.py),
         --release-deg N (only with --fixed), --render, --quick, --lite (no fittings),
         --no-airfield (leave out blender/airfield.py), --no-marshal (leave out the manoeuvring
         deck beside the station), --no-road (leave out blender/road.py, the
         link road from the runway to the station; it needs data/sites/road_<site>[_<name>].json from
         tools/road_fit.py, which in turn reads the layout_<site>[_<name>].json this script writes on
         every run), --check / --check-af / --check-road (EEVEE review shots: all, airfield only, road
         only), --export (KSA files, docs/EXPORT.md).

Writes blender/LaunchCatapult_<site>.blend (and renders PNGs into blender/renders/ with --render).
On a real site the terrain is Copernicus GLO-30 elevation (tools/dem_extract.py) along the best
route found by tools/site_fit.py, carved for cuttings and the station pad; deep cover = tunnel.

Every dimension comes from the "Modelling reference" table at the end of
docs/reports/Electromagnetic launch assist structures.md. Values marked "inferred" there are
inferred here too. Real-world scale, metres, Z up, the track climbs along +X, Y is lateral.

Module convention: every track module has its origin on the GUIDEWAY UNDERSIDE LINE (the
underside of the trough floor), so modules stack: trough units sit at z=0 of every substructure.
Span structures (girders, trusses) have their origin at the START of the span and run along +X.
"""
import json
import math
import os
import sys

import numpy as np

import bmesh
import bpy
from mathutils import Matrix, Vector, noise

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import details  # noqa: E402  (small-scale detail: lights, cabinets, doors, pipes)
OUT_BLEND = None        # set in main: LaunchCatapult_<site>.blend
RENDER_DIR = os.path.join(HERE, "renders")
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
DO_RENDER = "--render" in ARGS
QUICK = "--quick" in ARGS
FITTINGS = "--lite" not in ARGS     # phase 4 fittings (ladders, rails, lights, cables); --lite leaves them out
AIRFIELD = "--no-airfield" not in ARGS   # airfield from tools/airfield_fit.py (blender/airfield.py)
LINK_ROAD = "--no-road" not in ARGS      # airfield-to-station road from tools/road_fit.py (blender/road.py)
ROAD = None             # the road layout (data/sites/road_<site>[_<name>].json), read in main


def _arg(name, default):
    return ARGS[ARGS.index(name) + 1] if name in ARGS else default


SITE_KEY = _arg("--site", "kilimanjaro")
FIXED = "--fixed" in ARGS
FIT_FILE = _arg("--fit", "align_results.json")   # which tools/align_fit.py result to build (data/sites/)
OUT_SUFFIX = _arg("--name", "")                    # appended to the .blend name
ALIGNED = not FIXED and SITE_KEY != "designed"
RELEASE_DEG = float(_arg("--release-deg", "30"))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "tools")))
import track_profile  # noqa: E402
track_profile.THETA_MAX = math.radians(RELEASE_DEG)

G = 9.81

# ---------------------------------------------------------------- report dimensions
UNIT_L = 6.2            # precast trough unit length (Transrapid 6.2 m deck panel)
JOINT = 0.02
TR_W = 5.0              # trough outer width (inferred)
TR_IN = 3.4             # clear inside
TR_FLOOR = 0.6
TR_WALL_H = 1.6
TR_TOP = TR_FLOOR + TR_WALL_H      # 2.2
WALL_T = (TR_W - TR_IN) / 2        # 0.8
PROP_COIL = (1.42, 0.6)            # SCMaglev propulsion coil, two rows per wall
LEV_COIL = (0.9, 0.9)              # SCMaglev figure-8 levitation/guidance coil

FOUND_DEPTH = 0.8       # grout 0.05 + slab 0.5 + levelling 0.25 under the trough
# --bury <m>: every footing, wall, plinth, embankment toe and road body reaches this much further
# below the lowest ground under it. Owner 2026-11-16, after seeing the model in KSA: "the game
# geometry isn't exactly as you had it modelled, can you deepen the foundations a bit". The model is
# fitted to a 30 m sample of the game's ground and the game adds detail between the samples: at the
# 26 anchors of the first load the two differed by up to 3.56 m. Nothing above ground changes.
BURY = float(ARGS[ARGS.index("--bury") + 1]) if "--bury" in ARGS else 0.0
BAY_L = 4 * UNIT_L      # 24.8 m girder span (Shanghai 24.768 m)
CONC_GIRDER_D = 1.6
STEEL_GIRDER_D = 2.6    # steel box 2.5-3.0 m (inferred)
BEARING = 0.25
TRUSS_DECK = 0.35       # floor beams under the trough
TRUSS_CHORD = 0.7
TRUSS_SPAN = 6 * UNIT_L          # 37.2 m deck truss (Goteik 37 m)
TOWER_BAY = 2 * UNIT_L           # 12.4 m tower bay (Goteik 12 m)
TRUSS_DEPTH = TRUSS_SPAN / 8     # L/8
TRUSS_SUPPORT_D = TRUSS_DECK + TRUSS_CHORD + TRUSS_DEPTH   # deck underside to bottom chord underside

# Track profile lives in tools/track_profile.py (shared with the site search)
PLATFORM = track_profile.PLATFORM
TUNNEL_COVER = 40.0     # deeper than this below natural ground the track runs in a tunnel
KIT_Y = 15000.0         # the labelled module row sits well clear of any terrain

# Classification of a 24.8 m bay by its deepest clearance (deck underside to ground)
C_ATGRADE = 1.1
C_PLINTH = 2.6
C_CONC_GIRDER = 9.0
C_STEEL_GIRDER = 32.0
C_EMBANKMENT = 15.0     # aligned mode: concrete embankment up to here, steel above (cost crossover)
EMB_TOP_HALF = 6.0      # embankment top: trough, stair and cable trench
EMB_SIDE = 1.0          # 1:1 concrete-faced sides

# Start station (report: Soyuz MIK 92 x 41 x 22 m; fuelling bay = rocket length + ~20 m)
HALL = dict(x0=-100.0, x1=-8.0, w=41.0, h=22.0)
BAY = dict(x0=8.0, x1=92.0, w=40.0, h=22.0)   # wide enough for a 25 m span between the umbilical masts
ROCKET_L = 70.0          # Skylon-like vehicle, ~750 t class (Delta IV Heavy / Ariane 5 launch mass)
ROCKET_R = 3.0
WING_SPAN = 25.0
HALL_Y = 70.0            # integration hall centreline offset from the track (hall is beside the apron)
CLEAR_HALF_WIDTH = 15.0  # clear zone either side of the centreline above deck level (vehicle wings/nacelles)
CARRIER_UNITS = 3
CARRIER_UNIT_L = 21.5


# ---------------------------------------------------------------- materials
def material(name, color, rough=0.7, metal=0.0, noise_scale=0.0, noise_amt=0.0, emission=None):
    MATINFO[name] = dict(kind="flat", color=list(color), rough=rough, metal=metal,
                         emission=list(emission) if emission else None)
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    try:
        if hasattr(m, "node_tree") and m.node_tree is None:
            m.use_nodes = True
    except AttributeError:
        pass
    nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    m.diffuse_color = (*color, 1.0)
    if noise_amt > 0:
        tex = nt.nodes.new("ShaderNodeTexNoise")
        tex.inputs["Scale"].default_value = noise_scale
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        lo = [max(0.0, c * (1 - noise_amt)) for c in color]
        hi = [min(1.0, c * (1 + noise_amt)) for c in color]
        ramp.color_ramp.elements[0].color = (*lo, 1)
        ramp.color_ramp.elements[1].color = (*hi, 1)
        nt.links.new(tex.outputs["Fac"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = (*color, 1)
    if emission:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1)
        bsdf.inputs["Emission Strength"].default_value = 3.0
    return m


def terrain_material():
    m = bpy.data.materials.get("M_Terrain")
    if m:
        return m
    m = bpy.data.materials.new("M_Terrain")
    try:
        if hasattr(m, "node_tree") and m.node_tree is None:
            m.use_nodes = True
    except AttributeError:
        pass
    nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Roughness"].default_value = 0.95
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Normal"], sep.inputs["Vector"])
    tex = nt.nodes.new("ShaderNodeTexNoise")
    tex.inputs["Scale"].default_value = 0.02
    mix_in = nt.nodes.new("ShaderNodeMath")
    mix_in.operation = "MULTIPLY_ADD"
    nt.links.new(tex.outputs["Fac"], mix_in.inputs[0])
    mix_in.inputs[1].default_value = 0.25
    nt.links.new(sep.outputs["Z"], mix_in.inputs[2])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    els = ramp.color_ramp.elements
    els[0].position = 0.72
    els[0].color = (0.30, 0.27, 0.24, 1)      # bare rock
    els[1].position = 0.95
    els[1].color = (0.22, 0.27, 0.13, 1)      # alpine scrub
    nt.links.new(mix_in.outputs["Value"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    m.diffuse_color = (0.3, 0.28, 0.22, 1)
    return m


MAT = {}
MATINFO = {}            # material name -> how it is built, written to export/materials.json


TEX_DIR = os.path.normpath(os.path.join(HERE, "..", "assets", "textures", "cc0"))
# {set: K}: the sets tools/make_wide_textures.py has laid out over K of their own tiles each way, with no part a
# copy of another, because the game can only repeat a texture and the repeat showed. A material on one of them
# uses that picture and K times its tile; MATINFO keeps the tile itself, and the exporters divide by K.
WIDE = json.load(open(os.path.join(TEX_DIR, "..", "wide.json"))) if os.path.exists(os.path.join(TEX_DIR, "..", "wide.json")) else {}


def _image(tex_set, kind):
    path = os.path.join(TEX_DIR, tex_set, f"{tex_set}_1K-JPG_{kind}.jpg")
    if tex_set in WIDE:
        path = os.path.join(TEX_DIR, "..", "wide", f"{tex_set}_{kind}.png")
    img = bpy.data.images.load(path, check_existing=True)
    if kind != "Color":
        img.colorspace_settings.name = "Non-Color"
    return img


def _nodes(name):
    m = bpy.data.materials.new(name)
    try:
        if hasattr(m, "node_tree") and m.node_tree is None:
            m.use_nodes = True
    except AttributeError:
        pass
    nt = m.node_tree
    return m, nt, next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")


def tex_material(name, tex_set, tile, tint=None, gain=1.0, metal=0.0, rough_mul=1.0, macro=0.12):
    """Procedural material on a CC0 texture set (ambientCG, see assets/textures/cc0/CREDITS.md).
    UVs are in metres (box projection, MB.mesh), `tile` is the texture's size in metres. With a
    tint the texture only supplies wear and brightness variation and the tint supplies the colour,
    so one painted-metal set serves every paint colour. A large-scale noise hides the tiling."""
    MATINFO[name] = dict(kind="tex", set=tex_set, tile=tile, tint=list(tint) if tint else None, gain=gain,
                         metal=metal, rough_mul=rough_mul)
    m = bpy.data.materials.get(name)
    if m:
        return m
    m, nt, bsdf = _nodes(name)
    N, L = nt.nodes.new, nt.links.new
    uv = N("ShaderNodeTexCoord")
    mp = N("ShaderNodeMapping")
    wide = tile * WIDE.get(tex_set, 1)
    mp.inputs["Scale"].default_value = (1.0 / wide, 1.0 / wide, 1.0)
    L(uv.outputs["UV"], mp.inputs["Vector"])
    col, rgh, nrm = N("ShaderNodeTexImage"), N("ShaderNodeTexImage"), N("ShaderNodeTexImage")
    col.image, rgh.image, nrm.image = _image(tex_set, "Color"), _image(tex_set, "Roughness"), _image(tex_set, "NormalGL")
    for t in (col, rgh, nrm):
        L(mp.outputs["Vector"], t.inputs["Vector"])
    # macro variation, 0.07 cycles per metre
    noi = N("ShaderNodeTexNoise")
    noi.inputs["Scale"].default_value = 0.07
    noi.inputs["Detail"].default_value = 4.0
    L(uv.outputs["UV"], noi.inputs["Vector"])
    var = N("ShaderNodeMath")
    var.operation = "MULTIPLY_ADD"
    var.inputs[1].default_value = 2 * macro * gain
    var.inputs[2].default_value = (1 - macro) * gain
    L(noi.outputs["Fac"], var.inputs[0])
    out = N("ShaderNodeVectorMath")
    out.operation = "SCALE"
    if tint is None:
        L(col.outputs["Color"], out.inputs[0])
        L(var.outputs["Value"], out.inputs["Scale"])
        m.diffuse_color = (0.5 * gain, 0.5 * gain, 0.48 * gain, 1.0)
    else:
        bw = N("ShaderNodeRGBToBW")
        L(col.outputs["Color"], bw.inputs["Color"])
        lum = N("ShaderNodeMath")
        lum.operation = "MULTIPLY_ADD"
        lum.inputs[1].default_value = 0.9
        lum.inputs[2].default_value = 0.55
        L(bw.outputs["Val"], lum.inputs[0])
        both = N("ShaderNodeMath")
        both.operation = "MULTIPLY"
        L(lum.outputs["Value"], both.inputs[0])
        L(var.outputs["Value"], both.inputs[1])
        out.inputs[0].default_value = tint
        L(both.outputs["Value"], out.inputs["Scale"])
        m.diffuse_color = (*tint, 1.0)
    L(out.outputs["Vector"], bsdf.inputs["Base Color"])
    rm = N("ShaderNodeMath")
    rm.operation = "MULTIPLY"
    rm.use_clamp = True
    rm.inputs[1].default_value = rough_mul
    L(rgh.outputs["Color"], rm.inputs[0])
    L(rm.outputs["Value"], bsdf.inputs["Roughness"])
    nm = N("ShaderNodeNormalMap")
    L(nrm.outputs["Color"], nm.inputs["Color"])
    L(nm.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Metallic"].default_value = metal
    return m


def terrain_tex_material():
    """Rock on steep ground, scree/soil on gentle ground, both CC0 sets, broken up by noise."""
    m, nt, bsdf = _nodes("M_Terrain")
    N, L = nt.nodes.new, nt.links.new
    uv = N("ShaderNodeTexCoord")

    def tex(tex_set, tile, kind):
        mp = N("ShaderNodeMapping")
        tile *= WIDE.get(tex_set, 1)
        mp.inputs["Scale"].default_value = (1.0 / tile, 1.0 / tile, 1.0)
        L(uv.outputs["UV"], mp.inputs["Vector"])
        t = N("ShaderNodeTexImage")
        t.image = _image(tex_set, kind)
        L(mp.outputs["Vector"], t.inputs["Vector"])
        return t
    rock, soil, rock_n = tex("Rock030", 24.0, "Color"), tex("Ground037", 16.0, "Color"), tex("Rock030", 24.0, "NormalGL")
    geo = N("ShaderNodeNewGeometry")
    sep = N("ShaderNodeSeparateXYZ")
    L(geo.outputs["Normal"], sep.inputs["Vector"])
    noi = N("ShaderNodeTexNoise")
    noi.inputs["Scale"].default_value = 0.012
    noi.inputs["Detail"].default_value = 6.0
    L(uv.outputs["UV"], noi.inputs["Vector"])
    fac = N("ShaderNodeMath")
    fac.operation = "MULTIPLY_ADD"
    fac.inputs[1].default_value = 0.25
    L(noi.outputs["Fac"], fac.inputs[0])
    L(sep.outputs["Z"], fac.inputs[2])
    ramp = N("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.93
    ramp.color_ramp.elements[1].position = 1.12
    L(fac.outputs["Value"], ramp.inputs["Fac"])
    mix = N("ShaderNodeMix")
    mix.data_type = "RGBA"
    L(ramp.outputs["Color"], mix.inputs[0])
    L(rock.outputs["Color"], mix.inputs[6])
    L(soil.outputs["Color"], mix.inputs[7])
    var = N("ShaderNodeMath")
    var.operation = "MULTIPLY_ADD"
    var.inputs[1].default_value = 0.5
    var.inputs[2].default_value = 0.6
    L(noi.outputs["Fac"], var.inputs[0])
    out = N("ShaderNodeVectorMath")
    out.operation = "SCALE"
    L(mix.outputs[2], out.inputs[0])
    L(var.outputs["Value"], out.inputs["Scale"])
    L(out.outputs["Vector"], bsdf.inputs["Base Color"])
    nm = N("ShaderNodeNormalMap")
    L(rock_n.outputs["Color"], nm.inputs["Color"])
    L(nm.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Roughness"].default_value = 0.95
    m.diffuse_color = (0.3, 0.28, 0.22, 1)
    return m


def make_materials():
    C, P, G, K = "Concrete034", "PaintedMetal007", "Metal032", "CorrugatedSteel005"
    MAT.update(
        concrete=tex_material("M_Concrete", C, 3.0),
        concrete_dark=tex_material("M_ConcreteFooting", C, 3.0, gain=0.72),
        grout=tex_material("M_Grout", C, 1.5, gain=0.5),
        coil_prop=material("M_CoilPropulsion", (0.10, 0.07, 0.05), 0.4, 0.3),
        coil_lev=material("M_CoilLevitation", (0.16, 0.22, 0.20), 0.35),
        rail=tex_material("M_RunningStrip", G, 1.0, tint=(0.45, 0.45, 0.47), metal=1.0, rough_mul=0.8),
        marker=material("M_RefMarker", (0.9, 0.75, 0.05), 0.5),
        steel=tex_material("M_SteelPainted", P, 2.0, tint=(0.20, 0.27, 0.33), metal=0.3),
        steel_light=tex_material("M_SteelGalv", G, 1.5, tint=(0.6, 0.62, 0.63), metal=0.8),
        grating=tex_material("M_Grating", G, 1.0, tint=(0.35, 0.36, 0.37), metal=0.7),
        rail_yellow=tex_material("M_Handrail", P, 1.0, tint=(0.85, 0.65, 0.05)),
        anchor=tex_material("M_AnchorHead", G, 0.5, tint=(0.25, 0.22, 0.2), metal=0.9),
        bearing=material("M_Bearing", (0.15, 0.15, 0.16), 0.6),
        door=tex_material("M_DoorSteel", P, 1.0, tint=(0.34, 0.40, 0.36), metal=0.3),
        building=tex_material("M_Cladding", K, 3.0, tint=(0.82, 0.83, 0.84), metal=0.2),
        building_dark=tex_material("M_CladdingDark", K, 3.0, tint=(0.30, 0.32, 0.35), metal=0.2),
        roof=tex_material("M_Roof", K, 3.0, tint=(0.55, 0.57, 0.6), metal=0.5),
        glass=material("M_Glass", (0.10, 0.14, 0.18), 0.1, 0.5),
        tank=tex_material("M_Tank", P, 4.0, tint=(0.92, 0.92, 0.9), metal=0.1, macro=0.04),
        flywheel=tex_material("M_Flywheel", G, 2.0, tint=(0.32, 0.33, 0.36), metal=0.9),
        smes=tex_material("M_SMES", G, 3.0, tint=(0.70, 0.72, 0.76), metal=0.6),
        transformer=tex_material("M_Transformer", P, 2.0, tint=(0.38, 0.42, 0.36), metal=0.2),
        carrier=tex_material("M_Carrier", P, 3.0, tint=(0.75, 0.40, 0.08), metal=0.4),
        carrier_dark=tex_material("M_CarrierBogie", G, 1.5, tint=(0.18, 0.18, 0.2), metal=0.6),
        rocket=tex_material("M_RocketWhite", P, 6.0, tint=(0.93, 0.93, 0.92), macro=0.03),
        rocket_black=material("M_RocketBlack", (0.05, 0.05, 0.05), 0.5),
        nozzle=tex_material("M_Nozzle", G, 1.0, tint=(0.25, 0.2, 0.18), metal=0.9),
        water=material("M_WaterBrake", (0.08, 0.22, 0.30), 0.05),
        earth=tex_material("M_EarthBerm", "Ground037", 6.0, gain=0.9),
        asphalt=tex_material("M_Apron", "Asphalt012", 5.0),
        label=material("M_Label", (0.02, 0.02, 0.02), 0.9),
        light_red=material("M_LightRed", (0.8, 0.05, 0.03), 0.4, emission=(1.0, 0.05, 0.02)),
        light_white=material("M_LightWhite", (0.95, 0.93, 0.85), 0.4, emission=(1.0, 0.95, 0.8)),
        terrain=terrain_tex_material(),
    )


# ---------------------------------------------------------------- mesh builder
class MB:
    """Collects boxes, beams and cylinders into one bmesh, one material slot per material."""

    def __init__(self):
        self.bm = bmesh.new()
        self.mats = []
        self.M = None        # optional Matrix applied to everything added while it is set

    def _mi(self, mat):
        if mat not in self.mats:
            self.mats.append(mat)
        return self.mats.index(mat)

    def poly(self, verts, faces, mat):
        if self.M is not None:
            verts = [self.M @ Vector(v) for v in verts]
        vs = [self.bm.verts.new(v) for v in verts]
        i = self._mi(mat)
        for f in faces:
            try:
                face = self.bm.faces.new([vs[k] for k in f])
                face.material_index = i
            except ValueError:
                pass

    def hexa(self, c, mat):
        """c: 8 corners, bottom ring then top ring, each ring (x0y0, x1y0, x1y1, x0y1)."""
        self.poly(c, [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], mat)

    def box(self, x0, x1, y0, y1, z0, z1, mat):
        self.hexa([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
                   (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], mat)

    def prism(self, x0, x1, y0, y1, z0, zt0, zt1, mat):
        """Vertical prism, flat bottom at z0, top sloping from zt0 at x0 to zt1 at x1."""
        self.hexa([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
                   (x0, y0, zt0), (x1, y0, zt1), (x1, y1, zt1), (x0, y1, zt0)], mat)

    def beam(self, p0, p1, w, h, mat, up=(0, 0, 1)):
        p0, p1 = Vector(p0), Vector(p1)
        d = p1 - p0
        if d.length < 1e-6:
            return
        d.normalize()
        side = d.cross(Vector(up))
        if side.length < 1e-4:
            side = d.cross(Vector((1, 0, 0)))
        side.normalize()
        upv = side.cross(d).normalized()
        sw, uh = side * (w / 2), upv * (h / 2)
        c = []
        for p in (p0, p1):
            pass
        ring = lambda p: [p - sw - uh, p + sw - uh, p + sw + uh, p - sw + uh]
        a, b = ring(p0), ring(p1)
        # treat a as "bottom" ring and b as "top" ring of a hexahedron
        self.hexa([tuple(v) for v in a + b], mat)

    def ibeam(self, p0, p1, w, h, mat, up=(0, 0, 1)):
        """H-section member: two flange plates w wide, h apart along `up`, joined by a web."""
        p0, p1 = Vector(p0), Vector(p1)
        d = (p1 - p0).normalized()
        side = d.cross(Vector(up))
        if side.length < 1e-4:
            side = d.cross(Vector((1, 0, 0)))
        upv = side.normalized().cross(d).normalized()
        tf = max(0.04, 0.09 * h)
        for sg in (-1, 1):
            off = upv * (sg * (h - tf) / 2)
            self.beam(p0 + off, p1 + off, w, tf, mat, up)
        self.beam(p0, p1, max(0.03, 0.06 * w), h - 2 * tf, mat, up)

    def cyl(self, p0, p1, r0, mat, r1=None, seg=24, caps=True):
        r1 = r0 if r1 is None else r1
        p0, p1 = Vector(p0), Vector(p1)
        d = (p1 - p0).normalized()
        a = d.cross(Vector((0, 0, 1)))
        if a.length < 1e-4:
            a = d.cross(Vector((1, 0, 0)))
        a.normalize()
        b = d.cross(a).normalized()
        verts = []
        for p, r in ((p0, r0), (p1, r1)):
            for k in range(seg):
                t = 2 * math.pi * k / seg
                verts.append(tuple(p + (a * math.cos(t) + b * math.sin(t)) * r))
        faces = [(k, (k + 1) % seg, seg + (k + 1) % seg, seg + k) for k in range(seg)]
        if caps:
            if r0 > 1e-4:
                faces.append(tuple(reversed(range(seg))))
            if r1 > 1e-4:
                faces.append(tuple(range(seg, 2 * seg)))
        self.poly(verts, faces, mat)

    def sphere(self, c, r, mat, seg=24, rings=12):
        c = Vector(c)
        verts = [tuple(c + Vector((0, 0, -r)))]
        for i in range(1, rings):
            phi = -math.pi / 2 + math.pi * i / rings
            for k in range(seg):
                t = 2 * math.pi * k / seg
                verts.append(tuple(c + Vector((r * math.cos(phi) * math.cos(t), r * math.cos(phi) * math.sin(t), r * math.sin(phi)))))
        verts.append(tuple(c + Vector((0, 0, r))))
        top = len(verts) - 1
        faces = [(0, 1 + (k + 1) % seg, 1 + k) for k in range(seg)]
        for i in range(rings - 2):
            o = 1 + i * seg
            faces += [(o + k, o + (k + 1) % seg, o + seg + (k + 1) % seg, o + seg + k) for k in range(seg)]
        o = 1 + (rings - 2) * seg
        faces += [(o + k, o + (k + 1) % seg, top) for k in range(seg)]
        self.poly(verts, faces, mat)

    def mesh(self, name):
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        # UV unwrap: box projection in metres (1 UV unit = 1 m), so texel density is the same on
        # every module and materials set their own tile size. Never collapsed (KSA builds its normal
        # frame from UV derivatives).
        uv = self.bm.loops.layers.uv.new("UVMap")
        for f in self.bm.faces:
            n = f.normal
            ax = max(range(3), key=lambda k: abs(n[k]))
            for lp in f.loops:
                c = lp.vert.co
                lp[uv].uv = (c.x, c.y) if ax == 2 else ((c.y, c.z) if ax == 0 else (c.x, c.z))
        me = bpy.data.meshes.new(name)
        self.bm.to_mesh(me)
        self.bm.free()
        for m in self.mats:
            me.materials.append(MAT[m])
        return me


def ladder(mb, p0, p1, out, width=0.5, mat="steel_light"):
    """Ladder from p0 up to p1. `out` is the horizontal direction it stands off the surface."""
    p0, p1 = Vector(p0), Vector(p1)
    o = Vector(out).normalized() * 0.2
    d = p1 - p0
    n = max(2, int(d.length / 0.4))
    side = d.normalized().cross(Vector(out)).normalized() * (width / 2)
    for sg in (-1, 1):
        mb.beam(p0 + o + side * sg, p1 + o + side * sg, 0.06, 0.06, mat)
    for k in range(1, n):
        c = p0 + o + d * (k / n)
        mb.beam(c - side, c + side, 0.035, 0.035, mat)
    for k in range(0, n + 1, 8):
        c = p0 + d * (k / n)
        mb.beam(c, c + o, 0.05, 0.05, mat)


def fence(mb, x0, x1, y0, y1, z, h=2.0):
    """Post-and-rail security fence round a rectangle."""
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    for (ax, ay), (bx, by) in zip(corners, corners[1:] + corners[:1]):
        n = max(1, int(round(math.hypot(bx - ax, by - ay) / 3.0)))
        for k in range(n):
            px, py = ax + (bx - ax) * k / n, ay + (by - ay) * k / n
            mb.box(px - 0.04, px + 0.04, py - 0.04, py + 0.04, z, z + h, "steel_light")
        for zr in (z + 0.3, z + h * 0.6, z + h - 0.05):
            mb.beam((ax, ay, zr), (bx, by, zr), 0.03, 0.03, "steel_light")


def coll(name, parent=None):
    c = bpy.data.collections.get(name)
    if not c:
        c = bpy.data.collections.new(name)
        (parent or bpy.context.scene.collection).children.link(c)
    return c


def place(me, name, collection, loc=(0, 0, 0), pitch=0.0, yaw=0.0):
    ob = bpy.data.objects.new(name, me)
    ob.location = loc
    ob.rotation_euler = (0.0, -pitch, yaw)
    collection.objects.link(ob)
    return ob


# ---------------------------------------------------------------- track profile
Profile = track_profile.Profile
PROF = None


class AlignedProfile:
    """Same interface as track_profile.Profile, built from a fitted alignment (tools/align_fit.py):
    x, z (guideway underside relative to the station yard), chainage s and speed v every 10 m."""

    DS = 0.5

    def __init__(self, fit):
        x, z, s, v = (np.array(fit[k], float) for k in ("x", "z", "s", "v"))
        S = np.arange(s[0], s[-1], self.DS)
        X = np.interp(S, s, x)
        Z = np.interp(S, s, z)
        T = np.arctan2(np.gradient(Z), np.gradient(X))
        k = max(1, int(30 / self.DS))
        T = np.convolve(np.pad(T, k, mode="edge"), np.ones(2 * k + 1) / (2 * k + 1), mode="same")[k:-k]
        self.s0 = float(S[0])
        self.S, self.X, self.Z, self.T = list(S), list(X), list(Z), list(T)
        sr = float(fit.get("s_release_m", track_profile.S_RELEASE))
        accel = float(fit.get("accel_mps2", track_profile.ACCEL))
        self.release = (sr, float(np.interp(sr, S, X)), float(np.interp(sr, S, Z)), float(np.interp(sr, S, T)),
                        math.sqrt(2 * accel * sr))
        after = (s > sr) & (v <= 1.0)
        ss = float(s[np.argmax(after)]) if after.any() else float(s[-1])
        self.stop = (ss, float(np.interp(ss, S, X)), float(np.interp(ss, S, Z)))
        self.length = float(S[-1])

    def at(self, s):
        if s <= self.s0:
            return self.X[0] + (s - self.s0), self.Z[0], 0.0
        if s >= self.length:
            return self.X[-1] + (s - self.length), self.Z[-1], 0.0
        f = (s - self.s0) / self.DS
        i = int(f)
        u = f - i
        return (self.X[i] + (self.X[i + 1] - self.X[i]) * u,
                self.Z[i] + (self.Z[i + 1] - self.Z[i]) * u,
                self.T[i] + (self.T[i + 1] - self.T[i]) * u)

    def s_of_x(self, x):
        if x <= self.X[0]:
            return self.s0 + (x - self.X[0])
        if x >= self.X[-1]:
            return self.length + (x - self.X[-1])
        return float(np.interp(x, self.X, self.S))

    def z_of_x(self, x):
        return self.at(self.s_of_x(x))[1]
SITE_T = None


# ---------------------------------------------------------------- terrain (designed around the track)
def smoothstep(e0, e1, v):
    t = min(1.0, max(0.0, (v - e0) / (e1 - e0)))
    return t * t * (3 - 2 * t)


def bump(s, a, b, h, edge):
    return h * smoothstep(a, a + edge, s) * (1.0 - smoothstep(b - edge, b, s))


# Chainage bands where the ground falls away from the at-grade level. Lower ramp only: the report
# puts bridges on the gentler lower ramp and the steep upper ramp on benched rock.
DEPTH_BANDS = [
    (900, 1130, 1.2, 25),      # shallow dip -> plinths
    (1135, 1475, 72, 120),     # deep ravine -> steel girders on piers at the edges, trestle + truss in the middle
    (1480, 1580, 4.0, 25),     # short piers
    (1840, 2080, 24, 70),      # gully -> steel box girders on tall concrete piers
    (2330, 2410, 1.3, 15),     # plinths
    (2900, 3010, 4.5, 25),     # short piers
    (3620, 3690, 1.3, 12),     # plinths
]


def design_depth(s):
    return sum(bump(s, a, b, h, e) for a, b, h, e in DEPTH_BANDS)


def ground(x, y):
    if SITE_T is not None:
        return SITE_T.ground1(x, y)
    return designed_ground(x, y)


def designed_ground(x, y):
    ay = abs(y)
    s = PROF.s_of_x(x)
    if s < 0:
        base = -FOUND_DEPTH
    else:
        xx, zz, _ = PROF.at(s)
        base = zz - FOUND_DEPTH - design_depth(s)
        if x > PROF.X[-1]:
            base -= (x - PROF.X[-1]) * 0.35          # summit falls away behind the platform
    mountain = smoothstep(650, 1000, x)               # flat station plain before the foot of the mountain
    side_rise = smoothstep(9, 45, ay) * (ay - 9) * 0.30 * mountain
    n = noise.fractal(Vector((x / 260.0, y / 260.0, 0.37)), 1.0, 2.0, 5)
    rough = n * (5 + 60 * smoothstep(20, 500, ay)) * smoothstep(12, 60, ay) * mountain
    plain = n * 1.5 * smoothstep(60, 200, ay) * (1 - mountain)
    return base + side_rise + rough + plain


def build_designed_terrain(collection):
    xs = []
    x = -900.0
    x_end = PROF.X[-1] + 500
    while x < x_end:
        xs.append(x)
        x += 4.0 if -150 < x < PROF.X[-1] + 150 else 12.0
    ys = []
    y = -1400.0
    while y <= 1400.0:
        ys.append(y)
        ay = abs(y)
        y += 2.0 if ay < 30 else (6.0 if ay < 120 else 16.0)
    if QUICK:
        xs = xs[::3]
    verts = [(x, y, ground(x, y)) for x in xs for y in ys]
    ny = len(ys)
    faces = [(i * ny + j, (i + 1) * ny + j, (i + 1) * ny + j + 1, i * ny + j + 1)
             for i in range(len(xs) - 1) for j in range(ny - 1)]
    me = bpy.data.meshes.new("Terrain")
    me.from_pydata(verts, [], faces)
    me.update()
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(MAT["terrain"])
    place(me, "Terrain", collection)


# ---------------------------------------------------------------- terrain (real site)
def _smooth(e0, e1, v):
    t = np.clip((v - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


class SiteTerrain:
    """Real elevation along the chosen route. Blender X = along the track heading, Y = left of it,
    Z = metres above the track underside at the station."""

    PAD = (-430.0, 220.0, -340.0, 140.0)       # station pad x0, x1, y0, y1
    PAD_FALLOFF = 110.0
    CTRL = (-700.0, -650.0)

    def __init__(self, key, release_deg, aligned=False):
        root = os.path.normpath(os.path.join(HERE, ".."))
        self.aligned = aligned
        if aligned:
            fits = json.load(open(os.path.join(root, "data", "sites", FIT_FILE)))
        else:
            fits = json.load(open(os.path.join(root, "data", "sites", f"fit_results_{release_deg:.0f}deg.json")))
        self.fit = fits[key][0]
        self.name = json.load(open(os.path.join(root, "tools", "sites.json")))[key]["name"]
        d = np.load(os.path.join(root, "data", "sites", key + ".npz"))
        self.z, self.res, self.half = d["z"], float(d["res"]), float(d["half"])
        self.lat0, self.lon0 = float(d["lat0"]), float(d["lon0"])
        self.sx, self.sy = self.fit["start_x"], self.fit["start_y"]
        a = math.radians(self.fit["heading_deg"])
        self.ex, self.ey = math.sin(a), math.cos(a)
        self.px = np.array(PROF.X)
        self.pz = np.array(PROF.Z)
        yard = np.arange(-150.0, 700.1, 30.0)
        if aligned:
            self.z0 = float(self.fit["z_yard_elev_m"])
            # The station deck sits at the track's yard level and the heightmap is never lowered, so no
            # ground may stand above it inside the deck's minimum footprint. On KSA 2026.11's vanilla
            # Kilimanjaro it did (owner 2026-11-17: "some of the platform is underground"): the whole
            # station and track are lifted just enough, plus 0.3 m. Everything stays fitted to the
            # ground; supports and embankments grow by the lift.
            gx, gy = np.meshgrid(np.arange(STATION_PLATFORM_MIN[0], STATION_PLATFORM_MIN[1] + 0.1, 2.0),
                                 np.arange(STATION_PLATFORM_MIN[2], STATION_PLATFORM_MIN[3] + 0.1, 2.0), indexing="ij")
            over = float((self.raw(gx.ravel(), gy.ravel()) - self.z0).max()) + FOUND_DEPTH + 0.3
            self.station_lift = max(0.0, over)
            if self.station_lift > 0.0:
                self.z0 += self.station_lift
                print(f"station lifted {self.station_lift:.2f} m: ground stood above the deck inside its minimum footprint")
        else:
            self.z0 = float(np.median(self.raw(yard, np.zeros_like(yard)))) + FOUND_DEPTH
        cx = np.arange(-300.0, self.px[-1] + 300.0, 2.0)
        cover = self.natural(cx, np.zeros_like(cx)) - self.track_z(cx)
        tun = self._close(cover > TUNNEL_COVER, 20)   # bridge short daylight gaps, drop tiny tunnels
        if aligned:
            tun[:] = False
        self.cx, self.ctun = cx, tun.astype(float)
        self.ctrl_level = float(self.natural(np.array([self.CTRL[0]]), np.array([self.CTRL[1]]))[0])

    @staticmethod
    def _close(m, n):
        m = m.copy()
        idx = np.flatnonzero(np.diff(m.astype(int)))
        for r in np.split(np.arange(len(m)), idx + 1):
            if len(r) < n and 0 < r[0] and r[-1] < len(m) - 1:
                m[r] = not m[r[0]]
        return m

    def to_en(self, X, Y):
        return self.sx + X * self.ex - Y * self.ey, self.sy + X * self.ey + Y * self.ex

    def to_latlon(self, X, Y):
        e, n = self.to_en(X, Y)
        return self.lat0 + n / 111320.0, self.lon0 + e / (111320.0 * math.cos(math.radians(self.lat0)))

    def raw(self, X, Y):
        e, n = self.to_en(np.asarray(X, float), np.asarray(Y, float))
        N = self.z.shape[0]
        c = np.clip((e + self.half) / self.res - 0.5, 0, N - 1.001)
        r = np.clip((self.half - n) / self.res - 0.5, 0, N - 1.001)
        c0, r0 = np.floor(c).astype(np.int64), np.floor(r).astype(np.int64)
        fc, fr = c - c0, r - r0
        z = self.z
        a = z[r0, c0] * (1 - fc) + z[r0, c0 + 1] * fc
        b = z[r0 + 1, c0] * (1 - fc) + z[r0 + 1, c0 + 1] * fc
        return a * (1 - fr) + b * fr

    def natural(self, X, Y):
        return self.raw(X, Y) - self.z0

    def track_z(self, X):
        return np.interp(X, self.px, self.pz, left=0.0, right=self.pz[-1])

    def in_tunnel(self, X):
        return np.interp(X, self.cx, self.ctun, left=0.0, right=0.0) > 0.5

    def ground_np(self, X, Y):
        X, Y = np.asarray(X, float), np.asarray(Y, float)
        g = self.natural(X, Y)
        if self.aligned:
            # the heightmap is never touched; supports on the station platform stand on its deck
            for x0, x1, y0, y1 in [r for r in (STATION_PLATFORM, MARSHAL, MARSHAL_N) if r]:
                inside = (X >= x0) & (X <= x1) & (Y >= y0) & (Y <= y1)
                g = np.where(inside, np.maximum(g, -FOUND_DEPTH), g)
            return g
        t = self.track_z(X)
        ay = np.abs(Y)
        # rock cutting: benched faces at about 1:0.6 outside a 7 m wide formation
        cut_env = t - FOUND_DEPTH + np.maximum(ay - 7.0, 0.0) * 1.6
        g = np.where(self.in_tunnel(X), g, np.minimum(g, cut_env))
        # embankment under the level station yard, 1:1.7 side slopes
        fill_env = t - FOUND_DEPTH - np.maximum(ay - 7.0, 0.0) * 0.6
        g = np.where((X > -150) & (X < 760), np.maximum(g, fill_env), g)
        # graded station pad
        x0, x1, y0, y1 = self.PAD
        f = self.PAD_FALLOFF
        w = (_smooth(x0 - f, x0, X) * (1 - _smooth(x1, x1 + f, X)) *
             _smooth(y0 - f, y0, Y) * (1 - _smooth(y1, y1 + f, Y)))
        g = g * (1 - w) + (-FOUND_DEPTH) * w
        # control centre pad
        cx, cy = self.CTRL
        wc = 1 - _smooth(35.0, 90.0, np.hypot(X - cx, Y - cy))
        return g * (1 - wc) + self.ctrl_level * wc

    def ground1(self, x, y):
        return float(self.ground_np(np.array([x]), np.array([y]))[0])


def build_site_terrain(collection):
    T = SITE_T
    xe = PROF.X[-1]
    xs = []
    x = -2600.0
    while x < xe + 2600.0:
        xs.append(x)
        x += (6.0 if QUICK else 3.0) if -500.0 <= x <= xe + 250.0 else 40.0
    ys = []
    y = -5000.0
    while y <= 5000.0:
        ys.append(y)
        ay = abs(y)
        y += 2.0 if ay < 40 else (8.0 if ay < 450 else 40.0)
    xs, ys = np.array(xs), np.array(ys)
    X, Y = np.meshgrid(xs, ys, indexing="ij")
    Z = T.natural(X.ravel(), Y.ravel()) if T.aligned else T.ground_np(X.ravel(), Y.ravel())
    nx, ny = len(xs), len(ys)
    verts = np.column_stack([X.ravel(), Y.ravel(), Z]).astype(np.float32)
    i, j = np.meshgrid(np.arange(nx - 1), np.arange(ny - 1), indexing="ij")
    a = (i * ny + j).ravel()
    quads = np.column_stack([a, a + ny, a + ny + 1, a + 1]).astype(np.int32)
    me = bpy.data.meshes.new("Terrain_" + SITE_KEY)
    me.vertices.add(len(verts))
    me.vertices.foreach_set("co", verts.ravel())
    me.loops.add(quads.size)
    me.loops.foreach_set("vertex_index", quads.ravel())
    me.polygons.add(len(quads))
    me.polygons.foreach_set("loop_start", np.arange(0, quads.size, 4, dtype=np.int32))
    me.update(calc_edges=True)
    me.validate()
    uvl = me.uv_layers.new(name="UVMap")
    uvs = verts[quads.ravel(), :2].astype(np.float32).ravel()
    try:
        uvl.uv.foreach_set("vector", uvs)
    except Exception:
        uvl.data.foreach_set("uv", uvs)
    try:
        me.shade_smooth()
    except AttributeError:
        pass
    me.materials.append(MAT["terrain"])
    ob = place(me, "Terrain_" + SITE_KEY, collection)
    print(f"terrain: {len(verts)} verts")
    return ob


def build_tunnel_portal(direction):
    """Concrete portal headwall with a 22 m stretch of vaulted lining running into the hill.
    direction +1: lining runs along +X (track enters the hill going uphill), -1: along -X."""
    mb = MB()
    d = direction
    half_w, wall_top, r, t, ln = 4.0, 6.0, 4.0, 0.7, 22.0
    for sgn in (-1, 1):
        mb.box(min(0, d * ln), max(0, d * ln), sgn * half_w - (t if sgn < 0 else 0), sgn * half_w + (t if sgn > 0 else 0),
               -FOUND_DEPTH, wall_top, "concrete")
    n = 12

    def pt(a, rr, x):
        return (x, rr * math.cos(a), wall_top + rr * math.sin(a))
    for k in range(n):
        a0, a1 = math.pi * k / n, math.pi * (k + 1) / n
        mb.hexa([pt(a0, r, 0), pt(a0, r, d * ln), pt(a1, r, d * ln), pt(a1, r, 0),
                 pt(a0, r + t, 0), pt(a0, r + t, d * ln), pt(a1, r + t, d * ln), pt(a1, r + t, 0)], "concrete")
    x0, x1 = (-1.5, 0.0) if d > 0 else (0.0, 1.5)
    mb.box(x0, x1, -13.0, -half_w - t, -FOUND_DEPTH, 14.0, "concrete")
    mb.box(x0, x1, half_w + t, 13.0, -FOUND_DEPTH, 14.0, "concrete")
    mb.box(x0, x1, -half_w - t, half_w + t, wall_top + r + t, 14.0, "concrete")
    mb.box(min(x0, x1) - 0.3, max(x0, x1) + 0.3, -13.5, 13.5, 14.0, 14.8, "concrete_dark")
    if FITTINGS:
        details.portal_extras(mb, d, half_w, wall_top, r, t, ln, FOUND_DEPTH)
    return mb.mesh("MOD_TunnelPortal_" + ("Uphill" if d > 0 else "Downhill"))


# ---------------------------------------------------------------- platforms with steep concrete borders
STATION_PLATFORM = (-160.0, 104.0, -42.0, 114.0)   # hall, fuelling bay, propellant farm (track frame). The west
                                                    # edge was -118; it moved out so a vehicle on its transporter can
                                                    # pass behind the track's start (x = -100) to the hall side
# Manoeuvring deck (owner 2026-11-16: "the launch pad needs a much larger area to maneuver vehicles coming from the
# road"). A second platform at deck level joined to the station's south edge, where the link road arrives. It lies
# south-west of the station because that is the only side where the hillside is near deck level: north and west the
# ground is 40 to 80 m below the deck, south-east it stands above it. Its north edge is the station's south edge.
MARSHAL_PLATFORM = (-250.0, -50.0, -95.0, None)
MARSHAL_PLATFORM_MIN = (-200.0, -70.0, -80.0, None)
MARSHAL = None           # the fitted rectangle, set in main (None with --no-marshal)
# --marshal north: the deck joins the station's NORTH edge instead (owner 2026-11-16, on the game's terrain:
# "positioned closer to the runway instead of where it is now, that should make it a decent bit shorter").
# On KSA's Kilimanjaro the ground south-west of the station falls 100 to 200 m and the south deck needed
# 117 m walls; north of it the ground is within 20 m of deck level, and the airfield lies north-west.
MARSHAL_SIDE = _arg("--marshal", "south")
MARSHAL_NORTH = (-150.0, 40.0, None, 300.0)       # x0, x1, (station north edge), far edge
MARSHAL_NORTH_MIN = (-100.0, 10.0, None, 230.0)
MARSHAL_NORTH_Y = 30.0   # a second block north of the first, west of the station deck, up to this y. Together they
MARSHAL_N = None         # make a 90 m wide area at the west end, room to turn a 70 m load round. Set in main.
WALL_MODULE = 8.0        # precast border wall panel length
WALL_PARAPET = 1.1
WALL_BATTER = 0.1        # outer face leans back 1:10


FOOT_REVEAL = 0.3        # raised footings: the footing top stands this far above the highest ground under it
FOOT_TOE_MAX = 6.0       # raised footings: toe projection cap (a wider toe on a slope becomes a very tall block)


def natural_ground(x, y):
    """Untouched heightmap (the station deck is not counted as ground, unlike ground())."""
    if SITE_T is not None:
        return float(SITE_T.natural(np.array([x]), np.array([y]))[0])
    return ground(x, y)


def border_wall_modules(mb, x0, x1, y0, y1, level, raised=False, gaps=()):
    """Steep precast retaining-wall panels around a rectangular platform whose deck top is `level`.
    Each panel runs from below the natural ground at its outer toe up to a parapet; the outer face
    leans 1:10, with a pilaster rib at each panel joint and a footing toe.

    raised=True (owner 2026-11-16, Platform_Station: "the foundations are sticking below the floor,
    fix them so the foundations are above the ground"): the panel stands on a level footing block
    instead of a buried slab. The block's top is FOOT_REVEAL above the HIGHEST natural ground under
    its footprint and its underside 1 m below the LOWEST, so the footing shows all the way round,
    never hangs in the air, and steps with the slope from panel to panel (the pier footings follow
    the same rule). The toe is capped at FOOT_TOE_MAX. Where the ground outside the border stands
    above the deck the footing stays below the deck and is buried: nothing can show there.

    gaps: (xa, xb, ya, yb) rectangles. A panel whose middle lies in one gets no parapet, coping or
    drain outlet, so a road can cross the border at deck level."""
    sides = [((x0, y0), (x1, y0), (0.0, -1.0)), ((x1, y0), (x1, y1), (1.0, 0.0)),
             ((x1, y1), (x0, y1), (0.0, 1.0)), ((x0, y1), (x0, y0), (-1.0, 0.0))]
    tallest = 0.0
    for (ax, ay), (bx, by), (nx, ny) in sides:
        length = math.hypot(bx - ax, by - ay)
        n = max(1, int(math.ceil(length / WALL_MODULE)))
        ux, uy = (bx - ax) / length, (by - ay) / length
        for k in range(n):
            t0, t1 = k * length / n, (k + 1) * length / n - 0.04
            pa = (ax + ux * t0, ay + uy * t0)
            pb = (ax + ux * t1, ay + uy * t1)
            pm = ((pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2)
            toe = [ground(pa[0] + nx * 2.0, pa[1] + ny * 2.0), ground(pb[0] + nx * 2.0, pb[1] + ny * 2.0),
                   ground(pm[0] + nx * 2.0, pm[1] + ny * 2.0)]
            open_ = any(g0 <= pm[0] <= g1 and g2 <= pm[1] <= g3 for g0, g1, g2, g3 in gaps)
            bot = min(min(toe), level) - 1.5 - BURY
            top = level + (0.0 if open_ else WALL_PARAPET)
            tallest = max(tallest, level - min(toe))
            thick_top = 0.6

            # panel: inner face on the border line, outer face battered
            def q(pt, off, z):
                return (pt[0] + nx * off, pt[1] + ny * off, z)
            if raised:
                toe_w = min(max(1.5, 0.35 * (top - bot)), FOOT_TOE_MAX)
                reach = thick_top + (top - bot) * WALL_BATTER + toe_w
                gs = [natural_ground(p[0] + nx * off, p[1] + ny * off)
                      for p in (pa, pm, pb) for off in (-1.0, 0.0, reach * 0.5, reach)]
                foot_top = min(max(gs) + FOOT_REVEAL, level - 0.3)
                foot_bot = min(min(gs) - 1.0 - BURY, foot_top - 0.8)
                bot = foot_top
                h = top - bot
                thick_bot = thick_top + h * WALL_BATTER
                mb.hexa([q(pa, -1.0, foot_bot), q(pb, -1.0, foot_bot), q(pb, thick_bot + toe_w, foot_bot), q(pa, thick_bot + toe_w, foot_bot),
                         q(pa, -1.0, foot_top), q(pb, -1.0, foot_top), q(pb, thick_bot + toe_w, foot_top), q(pa, thick_bot + toe_w, foot_top)], "concrete_dark")
            else:
                h = top - bot
                thick_bot = thick_top + h * WALL_BATTER
                # footing toe
                toe_w = max(1.5, 0.35 * h)
                mb.hexa([q(pa, -1.0, bot - 0.8), q(pb, -1.0, bot - 0.8), q(pb, thick_bot + toe_w, bot - 0.8), q(pa, thick_bot + toe_w, bot - 0.8),
                         q(pa, -1.0, bot), q(pb, -1.0, bot), q(pb, thick_bot + toe_w, bot), q(pa, thick_bot + toe_w, bot)], "concrete_dark")
            mb.hexa([q(pa, 0.0, bot), q(pb, 0.0, bot), q(pb, thick_bot, bot), q(pa, thick_bot, bot),
                     q(pa, 0.0, top), q(pb, 0.0, top), q(pb, thick_top, top), q(pa, thick_top, top)], "concrete")
            # pilaster rib at the joint
            if h > 4.0:
                rib = (pa[0] - ux * 0.02, pa[1] - uy * 0.02)
                w = 0.4
                ra = (rib[0] - ux * w, rib[1] - uy * w)
                rb = (rib[0] + ux * w, rib[1] + uy * w)
                mb.hexa([q(ra, thick_bot, bot), q(rb, thick_bot, bot), q(rb, thick_bot + 0.6 + h * 0.05, bot), q(ra, thick_bot + 0.6 + h * 0.05, bot),
                         q(ra, thick_top, top - 0.3), q(rb, thick_top, top - 0.3), q(rb, thick_top + 0.3, top - 0.3), q(ra, thick_top + 0.3, top - 0.3)], "concrete")
            if open_:
                continue
            # coping
            mb.hexa([q(pa, -0.1, top), q(pb, -0.1, top), q(pb, thick_top + 0.1, top), q(pa, thick_top + 0.1, top),
                     q(pa, -0.1, top + 0.15), q(pb, -0.1, top + 0.15), q(pb, thick_top + 0.1, top + 0.15), q(pa, thick_top + 0.1, top + 0.15)], "concrete_dark")
            if FITTINGS and k % 3 == 1 and h > 3.0:      # phase 4: deck drain outlet through the panel
                mb.cyl(q(pm, 0.0, level - 0.9), q(pm, thick_top + 0.55, level - 0.9), 0.12, "steel_light", seg=8)
    return tallest


STATION_PLATFORM_MIN = (-112.0, 78.0, -24.0, 110.0)   # hall, apron clear zone and bunkers, tank farm


def fit_platform(rect, level, min_rect):
    """Pull the platform edges in until no natural ground inside it stands above the deck (the
    heightmap is never lowered, so the deck may only cover ground that is below it)."""
    x0, x1, y0, y1 = rect
    for _ in range(80):
        gx, gy = np.meshgrid(np.linspace(x0, x1, 28), np.linspace(y0, y1, 28), indexing="ij")
        over = SITE_T.natural(gx.ravel(), gy.ravel()).reshape(gx.shape) > level - 0.3
        if not over.any():
            break
        strips = {"x0": over[:3].sum() if x0 < min_rect[0] else -1, "x1": over[-3:].sum() if x1 > min_rect[1] else -1,
                  "y0": over[:, :3].sum() if y0 < min_rect[2] else -1, "y1": over[:, -3:].sum() if y1 > min_rect[3] else -1}
        edge = max(strips, key=strips.get)
        if strips[edge] <= 0:
            print("WARNING: ground stands above the station deck inside the minimum platform")
            break
        if edge == "x0":
            x0 = min(x0 + 4.0, min_rect[0])
        elif edge == "x1":
            x1 = max(x1 - 4.0, min_rect[1])
        elif edge == "y0":
            y0 = min(y0 + 3.0, min_rect[2])
        else:
            y1 = max(y1 - 3.0, min_rect[3])
    return (x0, x1, y0, y1)


def build_platform(collection, name, rect, level, raised=False, gaps=()):
    x0, x1, y0, y1 = rect
    mb = MB()
    mb.box(x0, x1, y0, y1, level - 0.6, level, "asphalt")
    tallest = border_wall_modules(mb, x0, x1, y0, y1, level, raised=raised, gaps=gaps)
    place(mb.mesh(name), name, collection)
    return tallest


RAMP_GRADE = 0.10


def build_access_ramp(collection, rect, level, name):
    """Phase 3: a road ramp from the platform edge down to natural ground at 10 %, built outward
    from whichever edge reaches the ground soonest. Vertical side walls, never across the track."""
    x0, x1, y0, y1 = rect

    def nat(x, y):
        return float(SITE_T.natural(np.array([x]), np.array([y]))[0])
    best = None
    for t in (0.15, 0.3, 0.5, 0.7, 0.85):
        for (px, py), (nx, ny) in ((((x0 + (x1 - x0) * t), y1), (0, 1)), (((x0 + (x1 - x0) * t), y0), (0, -1)),
                                    ((x0, y0 + (y1 - y0) * t), (-1, 0)), ((x1, y0 + (y1 - y0) * t), (1, 0))):
            if nx != 0 and abs(py) < 30.0:
                continue
            d = 0.0
            while d <= 160.0 and nat(px + nx * d, py + ny * d) < level - RAMP_GRADE * d - 0.3:
                d += 4.0
            if d <= 160.0 and (best is None or d < best[0]):
                best = (d, px, py, nx, ny)
    if best is None:
        print(f"{name}: no access ramp reaches the ground within 160 m")
        return None
    D, px, py, nx, ny = best
    tx, ty = -ny, nx
    mb = MB()
    secs = []
    for k in range(int(D / 4.0) + 2):
        d = k * 4.0
        cx, cy, top = px + nx * d, py + ny * d, level - RAMP_GRADE * d
        a, b = (cx - tx * 4.0, cy - ty * 4.0), (cx + tx * 4.0, cy + ty * 4.0)
        bot = min(nat(*a), nat(*b), top) - 1.0
        secs.append((a, b, top, bot))
    for (a0, b0, t0, z0), (a1, b1, t1, z1) in zip(secs, secs[1:]):
        mb.hexa([(*a0, z0), (*a1, z1), (*b1, z1), (*b0, z0), (*a0, t0), (*a1, t1), (*b1, t1), (*b0, t0)], "concrete")
        mb.hexa([(*a0, t0), (*a1, t1), (*b1, t1), (*b0, t0), (*a0, t0 + 0.06), (*a1, t1 + 0.06), (*b1, t1 + 0.06), (*b0, t0 + 0.06)], "asphalt")
    if FITTINGS and len(secs) > 1:
        details.ramp_extras(mb, secs)
    place(mb.mesh(name), name, collection)
    return D


def build_flood_mast():
    """Phase 4: floodlight mast for platform corners far from the track (outside the clear zone)."""
    mb = MB()
    # The masts stand on platform edges and every placement turns the module's -y side outwards
    # (owner 2026-11-16: the floodlights must face inwards, onto the deck). So the lamps go on +y.
    with details.placed(mb, (0, 0, 0), math.pi):
        details.flood_mast(mb)
    return mb.mesh("MOD_FloodlightMast")


def build_light_pole():
    """Phase 4: low walkway light, 3 m, kept below carrier deck height."""
    mb = MB()
    details.walkway_light(mb)
    return mb.mesh("MOD_WalkwayLight")


def mesh_bbox(me):
    xs = [v.co.x for v in me.vertices]
    ys = [v.co.y for v in me.vertices]
    return min(xs), max(xs), min(ys), max(ys)


def find_flat_site(w, h, taken, near=(0.0, 0.0), min_dist=0.0, max_dist=1500.0):
    """Best spot for a w x h footprint (track frame), clear of the track corridor and of `taken`
    rectangles. Returns (cx, cy, level) with level = highest ground.

    The score is in metres of trouble: the relief under the footprint (that is the height of the
    border wall), half the height difference to the station deck, and 2 m per 100 m of distance
    from `near`. It used to be the relief plus 0.4 m per 100 m and nothing for height, which on a
    steep mountainside sent the power plant 560 m away and 175 m below the station (owner
    2026-11-16: "the transformer station is in a bit of an odd spot, should that not go closer to
    the launch site?")."""
    best = None
    for cx in np.arange(-1600.0, 700.0, 40.0):
        for cy in np.arange(-1600.0, 1601.0, 40.0):
            d = math.hypot(cx - near[0], cy - near[1])
            if d < min_dist or d > max_dist:
                continue
            x0, x1, y0, y1 = cx - w / 2, cx + w / 2, cy - h / 2, cy + h / 2
            if y0 < 45 and y1 > -45 and x1 > -160:          # keep off the track corridor
                continue
            if any(not (x1 + 20 < a or x0 - 20 > b or y1 + 20 < c or y0 - 20 > d_) for a, b, c, d_ in taken):
                continue
            gx, gy = np.meshgrid(np.linspace(x0, x1, 6), np.linspace(y0, y1, 6))
            g = SITE_T.natural(gx.ravel(), gy.ravel())
            score = float(g.max() - g.min()) + 0.5 * abs(float(g.max()) + FOUND_DEPTH) + d * 0.02
            if best is None or score < best[0]:
                best = (score, cx, cy, float(g.max()))
    # the deck stands on the highest ground under it, read densely: the 6 x 6 search grid missed a
    # ridge under the power plant and the hillside came up through the middle of its deck
    _, cx, cy, _ = best
    gx, gy = np.meshgrid(np.arange(cx - w / 2, cx + w / 2 + 0.1, 5.0), np.arange(cy - h / 2, cy + h / 2 + 0.1, 5.0))
    return cx, cy, float(SITE_T.natural(gx.ravel(), gy.ravel()).max())


# ---------------------------------------------------------------- module 2: guideway trough unit
def build_trough_unit():
    """One 6.2 m precast U-trough unit, coils on both inner walls, origin at underside centre."""
    mb = MB()
    L = UNIT_L - JOINT
    x0, x1 = -L / 2, L / 2
    h = TR_W / 2
    mb.box(x0, x1, -h, h, 0, TR_FLOOR, "concrete")
    for sgn in (-1, 1):
        y_in, y_out = sgn * TR_IN / 2, sgn * h
        mb.box(x0, x1, min(y_in, y_out), max(y_in, y_out), TR_FLOOR, TR_TOP, "concrete")
        pitch = L / 4
        for k in range(4):
            cx = x0 + pitch * (k + 0.5)
            # two rows of propulsion coils, levitation/guidance coil laid over them
            for zc in (TR_FLOOR + 0.42, TR_FLOOR + 1.08):
                pw, ph = PROP_COIL
                yy = y_in - sgn * 0.05
                mb.box(cx - pw / 2, cx + pw / 2, min(y_in, yy), max(y_in, yy), zc - ph / 2, zc + ph / 2, "coil_prop")
            lw, lh = LEV_COIL
            zc = TR_FLOOR + 0.75
            yy = y_in - sgn * 0.09
            mb.box(cx - lw / 2, cx + lw / 2, min(y_in, yy), max(y_in, yy), zc - lh / 2, zc + lh / 2, "coil_lev")
        # low-speed wheel running strip on the floor (wheels below ~42 m/s)
        mb.box(x0, x1, sgn * 0.7 - 0.18, sgn * 0.7 + 0.18, TR_FLOOR, TR_FLOOR + 0.06, "rail")
        # location reference plate on the wall top (Transrapid-style)
        mb.box(-0.15, 0.15, sgn * (h - 0.15) - 0.1, sgn * (h - 0.15) + 0.1, TR_TOP, TR_TOP + 0.03, "marker")
    # phase 3: shear keys into the next unit, floor drain, steel frames round the coil band
    for sgn in (-1, 1):
        mb.box(x1 - 0.05, x1 + 0.12, sgn * 1.9 - 0.3, sgn * 1.9 + 0.3, 0.15, 0.45, "concrete_dark")
        y_in = sgn * TR_IN / 2
        for zc in (TR_FLOOR + 0.07, TR_FLOOR + 1.43):
            mb.box(x0, x1, min(y_in, y_in - sgn * 0.06), max(y_in, y_in - sgn * 0.06), zc - 0.03, zc + 0.03, "steel_light")
        mb.box(x0, x1, min(y_in, y_in + sgn * 0.3), max(y_in, y_in + sgn * 0.3), TR_TOP, TR_TOP + 0.02, "steel_light")
    mb.box(x0, x1, -0.12, 0.12, TR_FLOOR, TR_FLOOR + 0.015, "grating")
    if FITTINGS:
        # phase 4: coil feeder conduits and a junction box on the outer walls, earthing strap
        for sgn in (-1, 1):
            yo = sgn * (h + 0.12)
            for zc in (1.25, 1.5):
                mb.cyl((x0, yo, zc), (x1, yo, zc), 0.07, "steel_light", seg=8, caps=False)
            for k in range(4):
                xb = x0 + L * (k + 0.5) / 4
                mb.box(xb - 0.05, xb + 0.05, min(sgn * h, yo + sgn * 0.1), max(sgn * h, yo + sgn * 0.1), 1.1, 1.65, "steel_light")
            mb.box(x0 + 0.3, x0 + 0.36, min(sgn * h, sgn * (h + 0.02)), max(sgn * h, sgn * (h + 0.02)), 0.0, TR_TOP, "anchor")
        mb.box(-0.35, 0.35, -h - 0.32, -h, 0.6, 1.05, "building_dark")
    return mb.mesh("MOD_GuidewayTroughUnit")


# ---------------------------------------------------------------- module 3: concrete at grade
def build_atgrade_foundation():
    mb = MB()
    L = UNIT_L
    mb.box(-L / 2, L / 2, -TR_W / 2, TR_W / 2, -0.05, 0.0, "grout")
    mb.box(-L / 2, L / 2, -3.0, 3.0, -0.55, -0.05, "concrete")
    mb.box(-L / 2, L / 2, -3.2, 3.2, -1.1, -0.55, "concrete_dark")
    # Shinkansen-style stopper bosses at the slab joint, visible at the slab edges
    for sgn in (-1, 1):
        mb.cyl((-L / 2, sgn * 2.75, -0.05), (-L / 2, sgn * 2.75, 0.15), 0.2, "concrete", seg=12)
    # phase 3: steel shim packs under the trough edges; phase 4: survey monument
    for sgn in (-1, 1):
        for xs in (-L / 4, L / 4):
            mb.box(xs - 0.25, xs + 0.25, sgn * (TR_W / 2 - 0.2) - 0.2, sgn * (TR_W / 2 - 0.2) + 0.32, -0.05, 0.0, "anchor")
    if FITTINGS:
        mb.cyl((0.0, 2.9, -0.05), (0.0, 2.9, 0.03), 0.08, "marker", seg=10)
    return mb.mesh("MOD_Foundation_AtGrade")


def build_anchor_block():
    """Every ~62 m: a block keyed into rock that takes the downslope load and the motor reaction."""
    mb = MB()
    mb.box(-1.5, 1.5, -4.2, 4.2, -2.6, -0.05, "concrete_dark")
    for sgn in (-1, 1):
        for xa in (-0.9, 0.0, 0.9):
            for ya in (3.0, 3.8):
                mb.box(xa - 0.2, xa + 0.2, sgn * ya - 0.2, sgn * ya + 0.2, -0.05, 0.02, "anchor")
                mb.cyl((xa, sgn * ya, 0.02), (xa, sgn * ya, 0.2), 0.06, "anchor", seg=8)
    return mb.mesh("MOD_Foundation_AnchorBlock")


def build_cable_trench():
    mb = MB()
    L = UNIT_L - JOINT
    mb.box(-L / 2, L / 2, -0.4, -0.3, -1.0, 0.05, "concrete")
    mb.box(-L / 2, L / 2, 0.3, 0.4, -1.0, 0.05, "concrete")
    mb.box(-L / 2, L / 2, -0.4, 0.4, -1.1, -1.0, "concrete")
    for k in range(4):
        x0 = -L / 2 + k * L / 4
        mb.box(x0 + 0.01, x0 + L / 4 - 0.01, -0.32, 0.32, 0.0, 0.07, "concrete_dark")
    if FITTINGS:
        details.cable_trench_extras(mb, L)
    return mb.mesh("MOD_CableTrench")


_STAIRS = {}


def stair_mesh(theta_deg):
    """Service stair beside the track (Niesenbahn style), built in the tilted unit frame but with
    level treads. Quantized to 1 degree and shared."""
    key = int(round(theta_deg))
    if key in _STAIRS:
        return _STAIRS[key]
    th = math.radians(key)
    mb = MB()
    L = UNIT_L - JOINT
    w = 1.2
    run = L * math.cos(th)
    rise = L * math.sin(th)
    # in the unit frame the stair line is the local x axis; build in world-level terms then rotate
    def to_local(xw, zw):
        # world (xw, zw) relative to the unit start -> local frame (pitch theta)
        return (xw * math.cos(th) + zw * math.sin(th) - L / 2, -xw * math.sin(th) + zw * math.cos(th))
    noses = []
    if key < 6:
        mb.box(-L / 2, L / 2, -w / 2, w / 2, -0.15, 0.0, "concrete")
    else:
        n = max(1, int(round(rise / 0.19)))
        g, r = run / n, rise / n
        for i in range(n):
            xa, xb = i * g, (i + 1) * g
            zt = (i + 1) * r
            pts = [to_local(xa, i * r - 0.3), to_local(xb, (i + 1) * r - 0.3), to_local(xb, zt), to_local(xa, zt)]
            c = []
            for yy in (-w / 2, w / 2):
                pass
            bottom = [(pts[0][0], -w / 2, pts[0][1]), (pts[1][0], -w / 2, pts[1][1]),
                      (pts[1][0], w / 2, pts[1][1]), (pts[0][0], w / 2, pts[0][1])]
            top = [(pts[3][0], -w / 2, pts[3][1]), (pts[2][0], -w / 2, pts[2][1]),
                   (pts[2][0], w / 2, pts[2][1]), (pts[3][0], w / 2, pts[3][1])]
            mb.hexa(bottom + top, "concrete")
            noses.append((pts[3][0], pts[3][1]))
    # handrail on the track side, posts perpendicular to the ground line
    for k in range(5):
        xp = -L / 2 + k * L / 4
        mb.beam((xp, -w / 2 + 0.05, 0.0), (xp, -w / 2 + 0.05, 1.1), 0.05, 0.05, "rail_yellow")
    mb.beam((-L / 2, -w / 2 + 0.05, 1.1), (L / 2, -w / 2 + 0.05, 1.1), 0.05, 0.05, "rail_yellow")
    mb.beam((-L / 2, -w / 2 + 0.05, 0.55), (L / 2, -w / 2 + 0.05, 0.55), 0.04, 0.04, "rail_yellow")
    if FITTINGS:      # phase 4: handrail on the outer side too
        for k in range(5):
            xp = -L / 2 + k * L / 4
            mb.beam((xp, w / 2 - 0.05, 0.0), (xp, w / 2 - 0.05, 1.1), 0.05, 0.05, "rail_yellow")
        mb.beam((-L / 2, w / 2 - 0.05, 1.1), (L / 2, w / 2 - 0.05, 1.1), 0.05, 0.05, "rail_yellow")
        mb.beam((-L / 2, w / 2 - 0.05, 0.55), (L / 2, w / 2 - 0.05, 0.55), 0.04, 0.04, "rail_yellow")
        details.stair_extras(mb, L, w, noses, th)
    me = mb.mesh(f"MOD_ServiceStair_{key:02d}deg")
    _STAIRS[key] = me
    return me


def build_plinth(h_top0, h_top1, theta):
    """Plinth on a level footing bench: h_top0/1 are the deck underside heights above the footing
    top at the plinth's two faces (so the top follows the track slope)."""
    mb = MB()
    mb.box(-0.9, 0.9, -3.0, 3.0, -0.9, 0.0, "concrete_dark")
    mb.prism(-0.5, 0.5, -2.3, 2.3, 0.0, h_top0 + 0.05, h_top1 + 0.05, "concrete")
    return mb


def build_pier(h, th=0.0, foot_bottom=-1.5, tall=False, fx=2.2, fy=4.0):
    """Concrete pier. Origin = centre of the footing at the HIGHEST ground under its footprint.
    h is the height of the cap top centre above the origin. The cap and bearings are tilted by the
    track slope th so they sit square under the girder; the shaft stays vertical with a sloped
    head. The footing reaches down to foot_bottom (below the lowest ground under the footprint),
    so on a cross slope it steps out of the hillside instead of floating or burying one side."""
    mb = MB()
    mb.box(-fx, fx, -fy, fy, foot_bottom, 0.4, "concrete_dark")
    for sgn in (-1, 1):
        for xa in (-fx + 0.6, fx - 0.6):
            mb.box(xa - 0.2, xa + 0.2, sgn * (fy - 0.6) - 0.2, sgn * (fy - 0.6) + 0.2, 0.4, 0.45, "anchor")
    cap_h = 1.5 if tall else 0.9
    cx, cy = (2.0, 3.6) if tall else (1.2, 3.0)
    tx, ty = (1.5, 2.75) if tall else (0.75, 2.5)
    c, t = max(math.cos(th), 0.3), math.tan(th)
    z_lo = max(h - tx * abs(t) - cap_h / c + 0.25, 0.6)       # shaft head, low side
    z_a, z_b = h - tx * t - cap_h / c + 0.25, h + tx * t - cap_h / c + 0.25
    z_a, z_b = max(z_a, 0.6), max(z_b, 0.6)
    shaft = max(z_lo, 0.6)
    bx, by = (tx + shaft / 50, ty + shaft / 50) if tall else (tx, ty)
    mb.hexa([(-bx, -by, 0.4), (bx, -by, 0.4), (bx, by, 0.4), (-bx, by, 0.4),
             (-tx, -ty, z_a), (tx, -ty, z_b), (tx, ty, z_b), (-tx, ty, z_a)], "concrete")
    mb.M = Matrix.Translation((0, 0, h)) @ Matrix.Rotation(-th, 4, "Y")
    mb.box(-cx, cx, -cy, cy, -cap_h, 0.0, "concrete")
    for sgn in (-1, 1):
        for xa in ((-1.0, 1.0) if tall else (0.0,)):
            mb.box(xa - 0.45, xa + 0.45, sgn * 1.5 - 0.45, sgn * 1.5 + 0.45, 0.0, BEARING, "bearing")
            mb.box(xa - 0.6, xa + 0.6, sgn * 1.5 - 0.6, sgn * 1.5 + 0.6, 0.0, 0.08, "anchor")
    # phase 3: shear key between the bearings, keeper blocks on the fixed (-y) bearing, cap haunch
    mb.box(-0.5, 0.5, -0.6, 0.6, 0.0, BEARING - 0.04, "concrete")
    for xa in (-0.62, 0.62):
        mb.box(xa - 0.1, xa + 0.1, -1.95, -1.05, 0.0, BEARING + 0.1, "anchor")
    if h > 4.0:
        mb.hexa([(-tx - 0.05, -ty - 0.05, -cap_h - 0.9), (tx + 0.05, -ty - 0.05, -cap_h - 0.9),
                 (tx + 0.05, ty + 0.05, -cap_h - 0.9), (-tx - 0.05, ty + 0.05, -cap_h - 0.9),
                 (-cx + 0.15, -cy + 0.15, -cap_h), (cx - 0.15, -cy + 0.15, -cap_h),
                 (cx - 0.15, cy - 0.15, -cap_h), (-cx + 0.15, cy - 0.15, -cap_h)], "concrete")
    mb.M = None
    if FITTINGS:
        # phase 4: drainage downpipe; tall piers get an access door, ladder, cap landing, lightning strip
        mb.cyl((-tx * 0.6, by + 0.1, 0.4), (-tx * 0.6, ty + 0.1, z_lo), 0.08, "steel_light", seg=8)
        if tall:
            # Owner 2026-11-16: "the ladder is inside the pylon and doesn't appear to go anywhere. also the door's
            # material is a bit odd". The first ladder ran up into the haunch under the cap and stopped at a landing
            # beneath it; the door was a slab of wall cladding. Now: a caged ladder up the -y face of the shaft to a
            # landing below the haunch, a second ladder from the landing up the side of the cap, and a railed ledge
            # on the cap beside the bearings, which is what the ladder is for (bearing inspection).
            def yf(z):          # the battered -y face of the shaft at height z
                return by + (ty - by) * (z - 0.4) / max(z_lo - 0.4, 0.1)
            # steel door into the hollow shaft, on a step, with a frame, a handle, a canopy and a lamp
            mb.box(-1.2, 0.2, -by - 0.9, -by + 0.1, 0.4, 0.55, "concrete_dark")
            mb.box(-1.12, 0.12, -by - 0.06, -by + 0.3, 0.55, 2.75, "steel")
            mb.box(-1.0, 0.0, -by - 0.1, -by + 0.3, 0.6, 2.63, "door")
            mb.box(-0.2, -0.14, -by - 0.16, -by - 0.1, 1.5, 1.7, "steel_light")
            mb.box(-0.8, -0.2, -by - 0.115, -by - 0.1, 1.9, 2.3, "steel_light")
            mb.box(-1.2, 0.2, -by - 0.5, -by + 0.2, 2.85, 2.93, "steel")
            mb.box(-0.6, -0.4, -by - 0.2, -by - 0.02, 2.75, 2.85, "light_white")
            zl = max(z_lo - 3.4, 4.0)                      # landing, with standing room under the haunch
            xl, xu = 0.6, -0.5                              # lower ladder (shaft face), upper ladder (cap face)
            p0, p1 = Vector((xl, -yf(0.5), 0.5)), Vector((xl, -yf(zl + 1.1), zl + 1.1))
            ladder(mb, p0, p1, (0, -1, 0))
            d = p1 - p0
            for sgx in (-1, 1):                             # safety cage from 2.5 m up
                mb.beam(p0 + d * (2.5 / d.length) + Vector((sgx * 0.38, -0.95, 0)), p1 + Vector((sgx * 0.38, -0.95, 0)), 0.04, 0.04, "steel_light")
            zc_ = 2.5
            while zc_ < d.length:
                c0 = p0 + d * (zc_ / d.length)
                mb.beam(c0 + Vector((-0.38, -0.95, 0)), c0 + Vector((0.38, -0.95, 0)), 0.04, 0.04, "steel_light")
                for sgx in (-1, 1):
                    mb.beam(c0 + Vector((sgx * 0.38, -0.2, 0)), c0 + Vector((sgx * 0.38, -0.95, 0)), 0.04, 0.04, "steel_light")
                zc_ += 1.5
            yi, yo = -yf(zl), -cy - 1.3                     # landing from the shaft face out past the cap edge
            for xa, xb, ya in ((-1.1, xl - 0.42, yi), (xl - 0.42, xl + 0.42, yi - 1.05), (xl + 0.42, 1.3, yi)):
                mb.box(xa, xb, yo, ya, zl - 0.06, zl, "grating")
            for xa in (-1.0, 1.2):                          # brackets under the landing
                mb.beam((xa, yi + 0.05, zl - 1.6), (xa, yo + 0.1, zl - 0.1), 0.1, 0.12, "steel")
                mb.beam((xa, yi, zl - 0.12), (xa, yo, zl - 0.12), 0.1, 0.12, "steel")
            for zz in (0.55, 1.1):                          # guard rail round the three open sides
                mb.beam((-1.1, yo + 0.03, zl + zz), (1.3, yo + 0.03, zl + zz), 0.05, 0.05, "rail_yellow")
                for xa in (-1.1, 1.3):
                    mb.beam((xa, yo + 0.03, zl + zz), (xa, yi - 0.1, zl + zz), 0.05, 0.05, "rail_yellow")
            for xa, ya in ((-1.1, yo + 0.03), (0.1, yo + 0.03), (1.3, yo + 0.03), (-1.1, yi - 0.1), (1.3, yi - 0.1)):
                mb.box(xa - 0.03, xa + 0.03, ya - 0.03, ya + 0.03, zl, zl + 1.1, "rail_yellow")
            # upper ladder and the ledge rail, in the cap's own (tilted) frame
            mb.M = Matrix.Translation((0, 0, h)) @ Matrix.Rotation(-th, 4, "Y")
            q0 = mb.M.inverted() @ Vector((xu, -cy, zl))
            ladder(mb, (q0.x, -cy, q0.z), (q0.x, -cy, 1.1), (0, -1, 0))
            for xa, xb in ((-cx + 0.1, q0.x - 0.4), (q0.x + 0.4, cx - 0.1)):
                for zz in (0.55, 1.1):
                    mb.beam((xa, -cy + 0.1, zz), (xb, -cy + 0.1, zz), 0.05, 0.05, "rail_yellow")
                for xp in (xa, xb):
                    mb.box(xp - 0.03, xp + 0.03, -cy + 0.07, -cy + 0.13, 0.0, 1.1, "rail_yellow")
            for xp in (-cx + 0.1, cx - 0.1):                # the rail returns along the cap ends as far as the bearings
                for zz in (0.55, 1.1):
                    mb.beam((xp, -cy + 0.1, zz), (xp, -2.2, zz), 0.05, 0.05, "rail_yellow")
                mb.box(xp - 0.03, xp + 0.03, -2.23, -2.17, 0.0, 1.1, "rail_yellow")
            mb.M = None
            mb.beam((bx, by * 0.6, 0.4), (tx, ty * 0.6, z_b), 0.04, 0.02, "anchor")
    return mb


def build_short_pier(h, cap_top_offset=0.0):
    return build_pier(h, 0.0, -1.2, False, 2.2, 4.0)


def build_tall_pier(h):
    return build_pier(h, 0.0, -2.0, True, 3.5 + h / 12, 5.0 + h / 12)


# ---------------------------------------------------------------- module 4: steel bridge framing
def railing(mb, L, y, z, posts_every=1.55):
    n = max(1, int(round(L / posts_every)))
    for k in range(n + 1):
        xp = L * k / n
        mb.box(xp - 0.04, xp + 0.04, y - 0.04, y + 0.04, z, z + 1.1, "rail_yellow")
    mb.beam((0, y, z + 1.1), (L, y, z + 1.1), 0.06, 0.06, "rail_yellow")
    mb.beam((0, y, z + 0.55), (L, y, z + 0.55), 0.05, 0.05, "rail_yellow")


def walkways(mb, L, bracket_from_z):
    for sgn in (-1, 1):
        y0, y1 = sgn * (TR_W / 2 + 0.05), sgn * (TR_W / 2 + 1.05)
        mb.box(0, L, min(y0, y1), max(y0, y1), -0.06, 0.0, "grating")
        n = int(round(L / 3.1))
        for k in range(n + 1):
            xp = L * k / n
            mb.beam((xp, sgn * 1.9, bracket_from_z), (xp, sgn * (TR_W / 2 + 1.0), -0.06), 0.15, 0.15, "steel")
        railing(mb, L, sgn * (TR_W / 2 + 1.0), 0.0)
        if FITTINGS:      # phase 4: toe board, cable tray with two feeder cables under the walkway
            ye = sgn * (TR_W / 2 + 1.02)
            mb.box(0, L, min(ye, ye + sgn * 0.02), max(ye, ye + sgn * 0.02), 0.0, 0.12, "steel")
            yc = sgn * (TR_W / 2 + 0.45)
            mb.box(0, L, yc - 0.25, yc + 0.25, -0.36, -0.33, "steel_light")
            for dy in (-0.1, 0.1):
                mb.cyl((0, yc + dy, -0.27), (L, yc + dy, -0.27), 0.05, "bearing", seg=8, caps=False)


def build_concrete_girder(L=BAY_L):
    """Precast concrete U-girder under the trough for low elevated bays (short piers)."""
    mb = MB()
    d = CONC_GIRDER_D
    mb.hexa([(0.02, -1.7, -d), (L - 0.02, -1.7, -d), (L - 0.02, 1.7, -d), (0.02, 1.7, -d),
             (0.02, -2.4, 0), (L - 0.02, -2.4, 0), (L - 0.02, 2.4, 0), (0.02, 2.4, 0)], "concrete")
    walkways(mb, L, -0.9)
    # phase 3: end diaphragms and walkway joint covers
    for xe in (0.02, L - 0.5):
        mb.box(xe, xe + 0.48, -2.45, 2.45, -d - 0.05, -0.02, "concrete")
    for sgn in (-1, 1):
        ya, yb = sorted((sgn * (TR_W / 2 + 0.05), sgn * (TR_W / 2 + 1.05)))
        mb.box(L - 0.2, L + 0.2, ya, yb, 0.0, 0.02, "steel_light")
    return mb.mesh("MOD_ConcreteGirder_24m8")


def build_steel_box_girder(L=BAY_L):
    """Closed steel box 2.6 m deep (span/depth ~10), web stiffeners every 3.1 m, walkways."""
    mb = MB()
    d = STEEL_GIRDER_D
    mb.hexa([(0.02, -1.6, -d), (L - 0.02, -1.6, -d), (L - 0.02, 1.6, -d), (0.02, 1.6, -d),
             (0.02, -2.25, 0), (L - 0.02, -2.25, 0), (L - 0.02, 2.25, 0), (0.02, 2.25, 0)], "steel")
    n = int(round(L / 3.1))
    for k in range(1, n):
        xp = L * k / n
        for sgn in (-1, 1):
            mb.hexa([(xp - 0.03, sgn * 1.6, -d), (xp + 0.03, sgn * 1.6, -d), (xp + 0.03, sgn * 1.72, -d), (xp - 0.03, sgn * 1.72, -d),
                     (xp - 0.03, sgn * 2.25, 0), (xp + 0.03, sgn * 2.25, 0), (xp + 0.03, sgn * 2.37, 0), (xp - 0.03, sgn * 2.37, 0)], "steel")
    walkways(mb, L, -1.4)
    # phase 3: end diaphragms, bearing stiffeners, mid-span splice plates, joint covers, bottom hatch
    for xe in (0.02, L - 0.14):
        mb.box(xe, xe + 0.12, -2.3, 2.3, -d, -0.02, "steel")
    for xp, hw, proud in ((0.7, 0.06, 0.16), (L - 0.7, 0.06, 0.16), (L / 2, 0.45, 0.04)):
        for sgn in (-1, 1):
            mb.hexa([(xp - hw, sgn * 1.6, -d), (xp + hw, sgn * 1.6, -d), (xp + hw, sgn * (1.6 + proud), -d), (xp - hw, sgn * (1.6 + proud), -d),
                     (xp - hw, sgn * 2.25, 0), (xp + hw, sgn * 2.25, 0), (xp + hw, sgn * (2.25 + proud), 0), (xp - hw, sgn * (2.25 + proud), 0)], "steel")
    mb.box(L / 2 - 0.45, L / 2 + 0.45, -1.6, 1.6, -d - 0.04, -d, "steel")
    mb.box(1.6, 2.4, -0.4, 0.4, -d - 0.03, -d, "building_dark")
    for sgn in (-1, 1):
        ya, yb = sorted((sgn * (TR_W / 2 + 0.05), sgn * (TR_W / 2 + 1.05)))
        mb.box(L - 0.2, L + 0.2, ya, yb, 0.0, 0.02, "steel_light")
    return mb.mesh("MOD_SteelBoxGirder_24m8")


def build_deck_truss(L, panels, name):
    """Warren deck truss with verticals, two planes at y = +-2.9. Box chords, H-section web members
    with gusset plates at every panel point, floor beams under the trough, top and bottom lateral
    X-bracing, sway frames every second panel point, portal ends."""
    mb = MB()
    pl = L / panels
    yt = 2.9
    zt = -(TRUSS_DECK + TRUSS_CHORD / 2)
    zb = zt - TRUSS_DEPTH
    ch = TRUSS_CHORD
    Y = (0, 1, 0)
    for sgn in (-1, 1):
        y = sgn * yt
        mb.beam((0, y, zt), (L, y, zt), ch, ch, "steel")
        mb.beam((0, y, zb), (L, y, zb), ch, ch, "steel")
        for k in range(panels + 1):
            xp = pl * k
            end = k in (0, panels)
            mb.ibeam((xp, y, zb + ch / 2), (xp, y, zt - ch / 2), 0.65 if end else 0.42, 0.62 if end else 0.45, "steel", up=Y)
            for z in (zt, zb):
                for off in (-1, 1):
                    yo = y + off * (ch / 2 + 0.02)
                    mb.box(max(xp - 0.8, 0.0), min(xp + 0.8, L), yo - 0.02, yo + 0.02, z - 0.75, z + 0.75, "steel")
        for k in range(panels):
            xa, xb = pl * k, pl * (k + 1)
            a, b = ((xa, y, zt), (xb, y, zb)) if k % 2 == 0 else ((xa, y, zb), (xb, y, zt))
            mb.ibeam(a, b, 0.48, 0.5, "steel", up=Y)
    for k in range(panels + 1):
        xp = pl * k
        mb.box(xp - 0.3, xp + 0.3, -3.3, 3.3, -TRUSS_DECK, 0.0, "steel")       # floor beam
        mb.ibeam((xp, -yt, zb), (xp, yt, zb), 0.3, 0.35, "steel")               # bottom strut
        if k % 2 == 0 or k == panels:                                           # sway frame
            mb.beam((xp, -yt, zt), (xp, yt, zb), 0.22, 0.22, "steel")
            mb.beam((xp, yt, zt), (xp, -yt, zb), 0.22, 0.22, "steel")
    for sgn in (-1, 1):
        mb.box(0, L, sgn * 1.2 - 0.25, sgn * 1.2 + 0.25, -TRUSS_DECK, 0.0, "steel")  # stringers
    for k in range(panels):
        xa, xb = pl * k, pl * (k + 1)
        for z in (zt, zb):
            mb.beam((xa, -yt, z), (xb, yt, z), 0.2, 0.2, "steel")
            mb.beam((xa, yt, z), (xb, -yt, z), 0.2, 0.2, "steel")
    walkways(mb, L, zt)
    if FITTINGS:      # phase 4: inspection walkway along the bottom chord level
        mb.box(0, L, -0.5, 0.5, zb + ch / 2, zb + ch / 2 + 0.05, "grating")
        railing(mb, L, 0.5, zb + ch / 2 + 0.05, posts_every=3.1)
    return mb.mesh(name)


def build_trestle_tower(collection, name, xa, xb, ztop_a, ztop_b):
    """Steel trestle tower in WORLD coordinates (legs vertical along the track, battered 1:5
    across it). Leg tops at the deck truss bottom chord, feet on concrete footings."""
    mb = MB()
    top_half = 2.9
    batter = 0.2
    legs = []
    for xl, zt in ((xa, ztop_a), (xb, ztop_b)):
        for sgn in (-1, 1):
            zb = ground(xl, sgn * top_half)
            for _ in range(4):
                yb = sgn * (top_half + (zt - zb) * batter)
                zb = ground(xl, yb)
            legs.append((xl, sgn, zt, zb))
    yat = lambda sgn, zt, z: sgn * (top_half + (zt - z) * batter)
    for xl, sgn, zt, zb in legs:
        p = Vector((xl, yat(sgn, zt, zb), zb))
        gs = [ground(p.x + dx, p.y + dy) for dx in (-1.6, 1.6) for dy in (-1.6, 1.6)] + [zb]
        ftop = max(gs) + 0.5
        mb.box(p.x - 1.6, p.x + 1.6, p.y - 1.6, p.y + 1.6, min(gs) - 1.5 - BURY, ftop, "concrete_dark")
        mb.box(p.x - 0.7, p.x + 0.7, p.y - 0.7, p.y + 0.7, ftop, ftop + 0.08, "anchor")
        mb.beam((xl, yat(sgn, zt, ftop), ftop), (xl, yat(sgn, zt, zt), zt), 0.8, 0.8, "steel")
    z_low = max(l[3] for l in legs) + 2.5
    z_top_min = min(ztop_a, ztop_b)
    levels = []
    z = z_top_min - 10.0
    while z > z_low:
        levels.append(z)
        z -= 10.0
    if not levels or levels[-1] - z_low > 4.0:
        levels.append(z_low)
    def pt(xl, sgn, z):
        zt = ztop_a if xl == xa else ztop_b
        return (xl, yat(sgn, zt, z), z)
    def ring(z):
        return [pt(xa, -1, z), pt(xb, -1, z), pt(xb, 1, z), pt(xa, 1, z)]
    top_ring = [pt(xa, -1, ztop_a), pt(xb, -1, ztop_b), pt(xb, 1, ztop_b), pt(xa, 1, ztop_a)]
    rings = [top_ring] + [ring(z) for z in levels]
    for r in rings:
        for i in range(4):
            mb.beam(r[i], r[(i + 1) % 4], 0.45, 0.45, "steel")
    for ra, rb in zip(rings, rings[1:]):
        for i in range(4):
            j = (i + 1) % 4
            mb.beam(ra[i], rb[j], 0.28, 0.28, "steel")
            mb.beam(ra[j], rb[i], 0.28, 0.28, "steel")
    # phase 3: bearing shoes on the leg tops
    for xl, sgn, zt, zb in legs:
        yl = yat(sgn, zt, zt)
        mb.box(xl - 0.6, xl + 0.6, yl - 0.6, yl + 0.6, zt - 0.14, zt, "bearing")
    if FITTINGS:
        # phase 4: ladder up one leg, obstruction lights on tall towers
        xl, sgn, zt, zb = legs[0]
        ladder(mb, (xl, yat(sgn, zt, zb + 1.5), zb + 1.5), (xl, yat(sgn, zt, zt - 1.2), zt - 1.2), (-1, 0, 0))
        if zt - zb > 45.0:
            for xl, sgn, zt, zb in legs[::3]:
                mb.sphere((xl, yat(sgn, zt, zt) + sgn * 0.9, zt - 0.6), 0.3, "light_red", seg=10, rings=6)
    me = mb.mesh(name)
    return place(me, name, collection)


# ---------------------------------------------------------------- module 1: launch pad / start station
CARRIER_DECK_Z0 = TR_TOP + 0.25
CARRIER_DECK_Z1 = CARRIER_DECK_Z0 + 0.8


def build_carrier():
    """Carrier: 3 ganged units, bogies inside the trough, and a flat attachment deck. Owner
    2026-11-16: "keep the top of the sled flat, people will need to attach their vehicle to the top
    of the sled". Nothing stands above the deck top (CARRIER_DECK_Z1): the saddle rails, cradle
    saddles and latches of the earlier version are gone, the gaps between the units are plated
    over, and the only marks are flush hardpoint plates and edge stripes 5 mm proud.
    Origin on the guideway underside line, centred on the carrier."""
    mb = MB()
    n = CARRIER_UNITS
    ul = CARRIER_UNIT_L
    total = n * ul + (n - 1) * 0.5
    x0 = -total / 2
    z0, z1 = CARRIER_DECK_Z0, CARRIER_DECK_Z1
    for i in range(n):
        a = x0 + i * (ul + 0.5)
        mb.box(a, a + ul, -3.5, 3.5, z0, z1, "carrier")
        if i:
            mb.box(a - 0.5, a, -1.0, 1.0, z0 + 0.2, z1 - 0.2, "carrier_dark")       # coupling
        for bx in (a + 2.0, a + ul - 8.0):
            mb.box(bx, bx + 6.0, -1.55, 1.55, TR_FLOOR + 0.25, TR_TOP - 0.1, "carrier_dark")
            mb.box(bx + 1.0, bx + 5.0, -0.8, 0.8, TR_TOP - 0.1, z0, "carrier_dark")
            for sgn in (-1, 1):
                mb.box(bx + 0.5, bx + 5.5, sgn * 1.55 - 0.05, sgn * 1.55 + 0.05, TR_FLOOR + 0.4, TR_TOP - 0.3, "coil_lev")
                mb.cyl((bx + 1.2, sgn * 0.7, TR_FLOOR + 0.25), (bx + 1.2, sgn * 0.7, TR_FLOOR + 0.08), 0.22, "bearing", seg=10)
                mb.cyl((bx + 4.8, sgn * 0.7, TR_FLOOR + 0.25), (bx + 4.8, sgn * 0.7, TR_FLOOR + 0.08), 0.22, "bearing", seg=10)
    for end, d in ((x0 + total, 1), (x0, -1)):
        mb.hexa([(end, -3.5, z0), (end + d * 6, -2.0, z0), (end + d * 6, 2.0, z0), (end, 3.5, z0),
                 (end, -3.5, z1), (end + d * 6, -2.0, z0 + 0.1), (end + d * 6, 2.0, z0 + 0.1), (end, 3.5, z1)], "carrier")
    # flat attachment deck: cover plates over the unit gaps, flush hardpoints on a 2 m x 1.4 m grid, edge stripes
    for i in range(1, n):
        a = x0 + i * (ul + 0.5)
        mb.box(a - 0.5, a, -3.5, 3.5, z1 - 0.06, z1, "carrier_dark")
    for i in range(n):
        a = x0 + i * (ul + 0.5)
        k = int(ul // 2.0)
        for q in range(k):
            xh = a + (q + 0.5) * ul / k
            for yh in (-2.8, -1.4, 0.0, 1.4, 2.8):
                mb.box(xh - 0.16, xh + 0.16, yh - 0.16, yh + 0.16, z1, z1 + 0.005, "carrier_dark")
        for sgn in (-1, 1):
            mb.box(a + 0.1, a + ul - 0.1, sgn * 3.35 - 0.08, sgn * 3.35 + 0.08, z1, z1 + 0.005, "marker")
    if FITTINGS:      # phase 4: umbilical plates on both deck edges
        for sgn in (-1, 1):
            for xu in (-12.0, 12.0):
                ya, yb = sorted((sgn * 3.5, sgn * 3.56))
                mb.box(xu - 0.8, xu + 0.8, ya, yb, z0 + 0.1, z1 - 0.1, "steel_light")
    return mb.mesh("MOD_Carrier")


def build_integration_hall():
    """Horizontal integration hall, 92 x 41 x 22 m (Soyuz MIK at Kourou), door onto the track."""
    mb = MB()
    x0, x1, w, h = HALL["x0"], HALL["x1"], HALL["w"], HALL["h"]
    y = w / 2
    t = 0.6
    g = -FOUND_DEPTH
    mb.box(x0, x1, -y, -y + t, g, h, "building")
    mb.box(x0, x1, y - t, y, g, h, "building")
    mb.box(x0, x0 + t, -y, y, g, h, "building")
    door_w, door_h = 36.0, 19.0     # wide and tall for oversized vehicles
    mb.box(x1 - t, x1, -y, -door_w / 2, g, h, "building")
    mb.box(x1 - t, x1, door_w / 2, y, g, h, "building")
    mb.box(x1 - t, x1, -door_w / 2, door_w / 2, door_h, h, "building")
    # sliding door leaves, partly open
    # door leaves parked fully open on a header track that runs past both sides of the hall
    mb.box(x1 + 0.1, x1 + 0.8, -door_w - 0.3, -door_w / 2 - 0.3, g, door_h, "building_dark")
    mb.box(x1 + 0.1, x1 + 0.8, door_w / 2 + 0.3, door_w + 0.3, g, door_h, "building_dark")
    mb.box(x1 + 0.05, x1 + 0.95, -door_w - 1.0, door_w + 1.0, door_h, door_h + 0.8, "steel")
    for yp in (-door_w - 0.7, door_w + 0.7):
        mb.box(x1 + 0.1, x1 + 0.9, yp - 0.3, yp + 0.3, g, door_h, "steel")
    # roof with a shallow ridge
    mb.hexa([(x0 - 0.5, -y - 0.5, h), (x1 + 0.5, -y - 0.5, h), (x1 + 0.5, 0, h + 0.6), (x0 - 0.5, 0, h + 0.6),
             (x0 - 0.5, -y - 0.5, h + 0.5), (x1 + 0.5, -y - 0.5, h + 0.5), (x1 + 0.5, 0, h + 1.8), (x0 - 0.5, 0, h + 1.8)], "roof")
    mb.hexa([(x0 - 0.5, 0, h + 0.6), (x1 + 0.5, 0, h + 0.6), (x1 + 0.5, y + 0.5, h), (x0 - 0.5, y + 0.5, h),
             (x0 - 0.5, 0, h + 1.8), (x1 + 0.5, 0, h + 1.8), (x1 + 0.5, y + 0.5, h + 0.5), (x0 - 0.5, y + 0.5, h + 0.5)], "roof")
    # ribbon windows and a side annex (offices, clean room)
    for sgn in (-1, 1):
        mb.box(x0 + 4, x1 - 4, sgn * (y + 0.02) - 0.02, sgn * (y + 0.02) + 0.02, h - 4, h - 2.5, "glass")
    mb.box(x0 + 10, x0 + 50, y, y + 14, g, 10, "building_dark")
    # phase 3: external portal frames, crane rails and a bridge crane inside
    for k in range(9):
        xp = x0 + 0.5 + (x1 - x0 - 1.0) * k / 8
        for sgn in (-1, 1):
            ya, yb = sorted((sgn * y, sgn * (y + 0.5)))
            mb.box(xp - 0.3, xp + 0.3, ya, yb, g, h, "steel")
    for sgn in (-1, 1):
        mb.box(x0 + 2, x1 - 2, sgn * (y - 1.6) - 0.3, sgn * (y - 1.6) + 0.3, h - 2.6, h - 2.0, "steel")
    mb.box(x0 + 39, x0 + 41.5, -(y - 1.6), y - 1.6, h - 2.0, h - 0.9, "marker")
    if FITTINGS:
        # phase 4: ridge vents, personnel door on the track side, lightning rods
        for k in range(5):
            xv = x0 + 10 + k * 18.0
            mb.box(xv - 2.5, xv + 2.5, -1.5, 1.5, h + 1.7, h + 2.7, "steel_light")
        for xr in (x0 + 1, x1 - 1):
            for yr in (-y + 1, y - 1):
                mb.cyl((xr, yr, h + 0.5), (xr, yr, h + 4.5), 0.04, "steel_light", seg=6)
        details.hall_extras(mb, x0, x1, y, h, g, door_w, door_h)
    return mb.mesh("MOD_Station_IntegrationHall")


def build_fuelling_bay():
    """Open launch apron. Nothing stands over or beside the track inside the clear zone, so large and
    odd-shaped vehicles fit: the apron is a flat slab, the clear zone is painted on it, and fuelling
    is done from two low service bunkers per side whose umbilical booms lie folded outside the zone
    and from flush trench covers crossing to the track."""
    mb = MB()
    x0, x1, w = BAY["x0"], BAY["x1"], BAY["w"]
    g = -FOUND_DEPTH
    for sgn in (-1, 1):
        yz = sgn * CLEAR_HALF_WIDTH
        # clear-zone line, kept on the deck (owner 2026-11-17: "the lane markers on the platform extend
        # beyond the platform"; the deck is trimmed to the ground on each site, the bay is not)
        mb.box(max(x0 - 10, STATION_PLATFORM[0] + 1.0), min(x1 + 10, STATION_PLATFORM[1] - 1.0), yz - 0.25, yz + 0.25,
               g + 0.05, g + 0.07, "marker")
        for xm in (x0 + 22, x0 + 58):
            yb = sgn * (w / 2 - 2.0)
            mb.box(xm - 4, xm + 4, yb - 2.5, yb + 2.5, g, g + 3.2, "concrete")              # service bunker
            mb.box(xm - 4.3, xm + 4.3, yb - 2.8, yb + 2.8, g + 3.2, g + 3.5, "concrete_dark")
            mb.box(xm - 1.2, xm + 1.2, yb - sgn * 2.6 - 0.05, yb - sgn * 2.6 + 0.05, g + 0.3, g + 2.6, "building_dark")
            # folded umbilical boom on the bunker roof, pointing at the track, tip outside the clear zone
            tip = sgn * (CLEAR_HALF_WIDTH + 1.5)
            mb.beam((xm, yb, g + 4.0), (xm, tip, g + 4.0), 0.7, 0.5, "steel")
            mb.cyl((xm + 0.6, yb, g + 4.1), (xm + 0.6, tip, g + 4.1), 0.16, "steel_light", seg=10)
            mb.box(xm - 0.5, xm + 0.5, yb - 0.5, yb + 0.5, g + 3.5, g + 4.0, "steel")
            # flush trench cover from the bunker to the trough
            ya, yc = sorted((sgn * (TR_W / 2 + 0.3), yb - sgn * 2.5))
            mb.box(xm - 0.6, xm + 0.6, ya, yc, g + 0.05, g + 0.08, "grating")
    # phase 3: flush hold-down plates beside the trough, boom pivots; phase 4: flush lights, drains, fire monitors
    for k in range(int((x1 - x0) / 12) + 1):
        xh = x0 + k * 12.0
        for sgn in (-1, 1):
            mb.box(xh - 0.4, xh + 0.4, sgn * 4.5 - 0.4, sgn * 4.5 + 0.4, g + 0.05, g + 0.07, "anchor")
    for sgn in (-1, 1):
        yb = sgn * (w / 2 - 2.0)
        for xm in (x0 + 22, x0 + 58):
            mb.cyl((xm, yb, g + 3.5), (xm, yb, g + 3.75), 1.0, "steel_light", seg=16)
            mb.beam((xm - 0.5, yb, g + 3.6), (xm - 0.5, yb - sgn * 2.2, g + 4.2), 0.14, 0.14, "steel_light")
            if FITTINGS:
                xf = xm + 3.4
                mb.cyl((xf, yb, g + 3.5), (xf, yb, g + 4.5), 0.1, "marker", seg=8)
                mb.beam((xf, yb, g + 4.5), (xf, yb - sgn * 0.9, g + 4.8), 0.1, 0.1, "marker")
        if FITTINGS:
            yd = sgn * (TR_W / 2 + 1.2)
            mb.box(x0 - 10, x1 + 10, yd - 0.15, yd + 0.15, g + 0.05, g + 0.07, "grating")
            for k in range(int((x1 - x0 + 20) / 8) + 1):
                xl = x0 - 10 + k * 8.0
                yl = sgn * (CLEAR_HALF_WIDTH + 0.7)
                mb.box(xl - 0.15, xl + 0.15, yl - 0.15, yl + 0.15, g + 0.05, g + 0.08, "light_white")
    return mb.mesh("MOD_Station_LaunchApron")


def build_propellant_farm():
    mb = MB()
    g = -FOUND_DEPTH
    for (cx, cy, r, m) in ((35.0, 70.0, 9.0, "tank"), (62.0, 70.0, 9.0, "tank"), (35.0, 95.0, 6.0, "tank"), (62.0, 95.0, 6.0, "tank")):
        zc = g + r + 4.0
        mb.sphere((cx, cy, zc), r, m)
        for k in range(8):
            t = 2 * math.pi * k / 8
            mb.beam((cx + r * 0.95 * math.cos(t), cy + r * 0.95 * math.sin(t), g),
                    (cx + r * 0.85 * math.cos(t), cy + r * 0.85 * math.sin(t), zc), 0.4, 0.4, "steel_light")
        mb.box(cx - r - 2, cx + r + 2, cy - r - 2, cy + r + 2, g - 0.2, g + 0.6, "concrete")
    # pipe rack to the fuelling bay
    for xp in range(30, 70, 8):
        for yp in (BAY["w"] / 2 + 2, 60):
            pass
    # propellant lines run in a covered floor trench to the apron, so nothing stands near the clear zone
    mb.box(46.5, 49.5, CLEAR_HALF_WIDTH + 2.0, 60.0, g + 0.05, g + 0.09, "grating")
    # phase 3: containment bund round each tank
    for (cx, cy, r) in ((35.0, 70.0, 9.0), (62.0, 70.0, 9.0), (35.0, 95.0, 6.0), (62.0, 95.0, 6.0)):
        e = r + 2.6
        for (ax, bx_, ay, by_) in ((cx - e, cx + e, cy - e, cy - e + 0.3), (cx - e, cx + e, cy + e - 0.3, cy + e),
                                   (cx - e, cx - e + 0.3, cy - e, cy + e), (cx + e - 0.3, cx + e, cy - e, cy + e)):
            mb.box(ax, bx_, ay, by_, g, g + 1.3, "concrete")
        if FITTINGS:      # phase 4: tank ladder and vent stack
            ladder(mb, (cx + r * 0.72, cy, g + 1.0), (cx + r * 0.72, cy, g + r + 4.0), (1, 0, 0))
            mb.cyl((cx, cy, g + 2 * r + 4.0), (cx, cy, g + 2 * r + 6.5), 0.15, "steel_light", seg=8)
    return mb.mesh("MOD_Station_PropellantFarm")


def build_power_plant():
    """Flywheel hall (9 JET-scale flywheels, 9 m dia, open-sided), converter hall, 110 kV switchyard."""
    mb = MB()
    g = -FOUND_DEPTH
    hx0, hx1, hy0, hy1, hh = -70.0, 60.0, -140.0, -105.0, 18.0
    mb.box(hx0 - 4, hx1 + 4, hy0 - 4, hy1 + 4, g - 0.3, g + 0.4, "concrete")
    for k in range(12):
        xp = hx0 + (hx1 - hx0) * k / 11
        for yp in (hy0, hy1):
            mb.box(xp - 0.4, xp + 0.4, yp - 0.4, yp + 0.4, g, hh, "steel_light")
        mb.box(xp - 0.3, xp + 0.3, hy0, hy1, hh, hh + 1.5, "steel_light")
    mb.box(hx0 - 1, hx1 + 1, hy0 - 1, hy1 + 1, hh + 1.5, hh + 1.9, "roof")
    for k in range(9):
        cx = hx0 + 8 + k * (hx1 - hx0 - 16) / 8
        cy = (hy0 + hy1) / 2 + 3
        mb.box(cx - 6, cx + 6, cy - 6, cy + 6, g + 0.4, g + 2.4, "concrete_dark")
        mb.cyl((cx, cy, g + 2.4), (cx, cy, g + 6.4), 4.5, "flywheel", seg=32)
        mb.cyl((cx, cy, g + 6.4), (cx, cy, g + 9.0), 2.0, "flywheel", seg=20)
        mb.box(cx - 2.0, cx + 2.0, hy0 + 1.5, hy0 + 5.5, g + 0.4, g + 4.0, "transformer")
    # converter hall (water-cooled converters)
    mb.box(80, 165, -145, -110, g, 14, "building")
    mb.box(80, 165, -146, -110, 14, 15, "roof")
    for k in range(6):
        mb.box(85 + k * 13, 93 + k * 13, -146.2, -145.0, 9, 12, "building_dark")
    # switchyard
    mb.box(80, 165, -205, -155, g - 0.2, g + 0.1, "asphalt")
    for i in range(5):
        for j in range(3):
            cx, cy = 90 + i * 17, -195 + j * 15
            mb.box(cx - 2.5, cx + 2.5, cy - 1.8, cy + 1.8, g, g + 4.5, "transformer")
            for dx in (-1.5, 0, 1.5):
                mb.cyl((cx + dx, cy, g + 4.5), (cx + dx, cy, g + 7.0), 0.25, "building", seg=8)
    for i in range(6):
        xg = 84 + i * 15
        for yg in (-200, -160):
            mb.beam((xg, yg, g), (xg, yg, 16), 0.6, 0.6, "steel_light")
        mb.beam((xg, -200, 16), (xg, -160, 16), 0.5, 0.8, "steel_light")
    # phase 3: converter cooling towers; phase 4: roof vents on the converter hall, switchyard fence
    for k in range(4):
        yc = -141.0 + k * 9.0
        mb.cyl((174.0, yc, g), (174.0, yc, g + 6.0), 3.6, "steel_light", r1=3.0, seg=20)
        mb.cyl((174.0, yc, g + 6.0), (174.0, yc, g + 6.3), 2.6, "building_dark", seg=20)
    if FITTINGS:
        for k in range(6):
            mb.box(86 + k * 13, 90 + k * 13, -130, -126, 15, 16.2, "steel_light")
        fence(mb, 79.0, 166.0, -206.0, -154.0, g + 0.1, 2.4)
    return mb.mesh("MOD_Station_PowerPlant")


def build_smes_ring():
    """MagLifter 'Primary Power System (e.g. SMES option)': a large flat ring, 150 m across."""
    mb = MB()
    g = -FOUND_DEPTH
    R, n = 75.0, 72
    for k in range(n):
        a0, a1 = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n
        ri, ro = R - 4, R + 4
        c = [(ri * math.cos(a0), ri * math.sin(a0), g), (ro * math.cos(a0), ro * math.sin(a0), g),
             (ro * math.cos(a1), ro * math.sin(a1), g), (ri * math.cos(a1), ri * math.sin(a1), g)]
        top = [(p[0], p[1], g + 6) for p in c]
        mb.hexa(c + top, "smes")
    for k in range(8):
        a = 2 * math.pi * k / 8
        mb.box(R * math.cos(a) - 5, R * math.cos(a) + 5, R * math.sin(a) - 5, R * math.sin(a) + 5, g, g + 9, "building")
    mb.box(-15, 15, -10, 10, g, 12, "building")
    # phase 3: segment flanges round the ring and a cryogenic plant beside the centre building
    for k in range(0, n, 6):
        a = 2 * math.pi * k / n
        ca, sa = math.cos(a), math.sin(a)
        c = []
        for zz in (g, g + 6.4):
            for rr, tt in ((R - 4.5, -0.5), (R + 4.5, -0.5), (R + 4.5, 0.5), (R - 4.5, 0.5)):
                c.append((rr * ca - tt * sa, rr * sa + tt * ca, zz))
        mb.hexa(c, "steel_light")
    for yc in (-6.0, 6.0):
        mb.cyl((-30.0, yc - 5.0, g + 3.0), (-30.0, yc + 5.0, g + 3.0), 2.2, "tank", seg=20)
        for ys in (yc - 3.5, yc + 3.5):
            mb.box(-31.5, -28.5, ys - 0.3, ys + 0.3, g, g + 1.6, "concrete")
    mb.box(-24.0, -17.0, -5.0, 5.0, g, g + 8.0, "building_dark")
    if FITTINGS:
        ladder(mb, (-20.5, -5.0, g + 0.3), (-20.5, -5.0, g + 8.0), (0, -1, 0))
    return mb.mesh("MOD_Station_SMESRing")


def build_control_centre():
    mb = MB()
    g = -FOUND_DEPTH
    mb.box(-20, 20, -12.5, 12.5, g, 12, "concrete")
    for z in (2.5, 6.5, 10.0):
        mb.box(-20.05, 20.05, -12.55, -12.45, z, z + 1.5, "glass")
    mb.box(-6, 6, -6, 6, 12, 16, "building")
    mb.cyl((10, 0, 12), (10, 0, 30), 0.3, "steel_light", seg=8)
    # phase 3: entrance and blast wall facing the track side; phase 4: dish, roof rail
    mb.box(-1.5, 1.5, 12.45, 12.6, g, g + 2.6, "building_dark")
    mb.box(-6.0, 6.0, 16.0, 16.8, g, g + 4.0, "concrete")
    if FITTINGS:
        mb.cyl((-12.0, 0.0, 12.0), (-12.0, 0.0, 14.0), 0.25, "steel_light", seg=8)
        mb.cyl((-12.0, 0.0, 14.0), (-13.2, 1.2, 15.2), 0.2, "building", r1=2.4, seg=20, caps=False)
        fence(mb, -19.6, 19.6, -12.1, 12.1, 12.35, 0.9)
        details.control_centre_extras(mb, g)
    return mb.mesh("MOD_Station_ControlCentre")


def build_substation():
    """22 x 9 m yard: storage building, transformer bay, fire wall, fence and gate (details.substation)."""
    mb = MB()
    details.substation(mb)
    return mb.mesh("MOD_PowerStorageSubstation")


def build_switch_cabinet():
    mb = MB()
    details.switch_cabinet(mb)
    return mb.mesh("MOD_MotorBlockSwitchCabinet")


def build_track_end():
    """End of the decelerator: water-brake trough laid in the last 120 m, concrete end block, berm.
    Origin on the guideway underside line at the stop point."""
    mb = MB()
    mb.box(-120, 20, -1.2, 1.2, TR_FLOOR + 0.06, TR_FLOOR + 0.5, "water")
    mb.box(20, 32, -6, 6, -2, 8, "concrete_dark")
    pts = 16
    for k in range(pts):
        a0, a1 = math.pi * k / pts, math.pi * (k + 1) / pts
        r0, r1 = 26.0, 26.0
        c = [(32 + 0.0, -14 * math.cos(a0), -1.5), (32 + 0.0, -14 * math.cos(a1), -1.5),
             (32 + r1 * math.sin(a1) * 0.6, -14 * math.cos(a1), -1.5), (32 + r0 * math.sin(a0) * 0.6, -14 * math.cos(a0), -1.5)]
        t = [(32, -14 * math.cos(a0), 10 * math.sin(a0) + 1), (32, -14 * math.cos(a1), 10 * math.sin(a1) + 1),
             (36, -14 * math.cos(a1), 2 * math.sin(a1)), (36, -14 * math.cos(a0), 2 * math.sin(a0))]
        mb.hexa(c + t, "earth")
    # phase 3: dam plates in the water trough, crushable end stop in front of the block
    for xd in range(-110, 20, 10):
        mb.box(xd, xd + 0.05, -1.2, 1.2, TR_FLOOR + 0.06, TR_FLOOR + 0.75, "steel_light")
    for k in range(3):
        mb.box(14.0 + k * 2.0, 15.8 + k * 2.0, -1.6, 1.6, TR_FLOOR + 0.3, TR_FLOOR + 2.6, "marker")
    if FITTINGS:
        # phase 4: header tank and fill pipe for the water brake, warning beacons
        mb.cyl((26.0, 0.0, 8.0), (26.0, 0.0, 12.0), 3.0, "tank", seg=24)
        mb.cyl((21.0, 0.0, 9.0), (19.0, 0.0, 9.0), 0.2, "steel_light", seg=8)
        mb.cyl((19.0, 0.0, 9.0), (19.0, 0.0, TR_FLOOR + 0.6), 0.2, "steel_light", seg=8)
        for yb in (-5.5, 5.5):
            mb.cyl((20.5, yb, 8.0), (20.5, yb, 9.2), 0.06, "steel_light", seg=6)
            mb.sphere((20.5, yb, 9.4), 0.28, "light_red", seg=10, rings=6)
        details.track_end_extras(mb, TR_FLOOR, TR_W)
    return mb.mesh("MOD_TrackEnd_WaterBrakeAndBerm")


def build_yard_buffer():
    """Carrier return: the linear motor runs both ways, so the empty carrier is driven back down the
    track at low speed and the motor brakes it (returning the energy to the store). Nothing extra is
    needed on the track for that. This is the safety stop behind the yard for a returning carrier
    that overruns: two hydraulic buffers on an anchored block. Origin on the guideway underside at
    the start of the track, track towards +x."""
    mb = MB()
    mb.box(-10.0, -1.5, -4.2, 4.2, -1.5, TR_TOP + 2.2, "concrete_dark")
    mb.hexa([(-16.0, -4.2, -1.5), (-10.0, -4.2, -1.5), (-10.0, 4.2, -1.5), (-16.0, 4.2, -1.5),
             (-10.4, -4.2, TR_TOP + 2.2), (-10.0, -4.2, TR_TOP + 2.2), (-10.0, 4.2, TR_TOP + 2.2), (-10.4, 4.2, TR_TOP + 2.2)], "concrete")
    zb = TR_FLOOR + 1.3
    for yb in (-0.85, 0.85):
        mb.cyl((-1.5, yb, zb), (2.6, yb, zb), 0.34, "steel", seg=16)
        mb.cyl((2.6, yb, zb), (5.4, yb, zb), 0.17, "steel_light", seg=12)
        mb.box(5.4, 5.75, yb - 0.5, yb + 0.5, zb - 0.5, zb + 0.5, "marker")
        mb.box(-1.5, -1.2, yb - 0.6, yb + 0.6, zb - 0.6, zb + 0.6, "steel")
    mb.box(-1.5, 0.0, -TR_W / 2, TR_W / 2, 0.0, TR_TOP, "concrete")
    if FITTINGS:
        for yb in (-3.6, 3.6):
            mb.cyl((-2.0, yb, TR_TOP + 2.2), (-2.0, yb, TR_TOP + 3.4), 0.06, "steel_light", seg=6)
            mb.sphere((-2.0, yb, TR_TOP + 3.6), 0.28, "light_red", seg=10, rings=6)
        mb.box(-1.52, -1.48, -2.0, 2.0, TR_TOP + 0.6, TR_TOP + 1.8, "marker")
        details.yard_buffer_extras(mb, TR_TOP + 2.2, zb, TR_W)
    return mb.mesh("MOD_YardBuffer_CarrierReturnStop")


# ---------------------------------------------------------------- assembly along the profile
class Assembly:
    def __init__(self, root):
        self.root = root
        self.c_track = coll("Track_GuidewayUnits", root)
        self.c_found = coll("Track_ConcreteAtGrade", root)
        self.c_plinth = coll("Track_PlinthsAndShortPiers", root)
        self.c_bridge = coll("Track_SteelBridges", root)
        self.c_side = coll("Track_StairsTrenchesPower", root)
        self.c_station = coll("StartStation", root)
        self.c_vehicle = coll("Vehicles", root)
        self.c_terrain = coll("Terrain", root)
        self.stats = {}
        self._emb = {}
        self.units = []         # (chainage, position, pitch) of every trough unit, for colliders
        self.platforms = {}     # name -> (rect, deck level)

    def frame(self, s):
        x, z, th = PROF.at(s)
        return Vector((x, 0.0, z)), th

    def count(self, k, n=1):
        self.stats[k] = self.stats.get(k, 0) + n

    def classify_bays(self):
        bays = []
        s = 0.0
        while s < PROF.length - 14.0:        # right to the end stop, so the last stretch is supported too
            cmax = 0.0
            for k in range(9):
                ss = s + BAY_L * k / 8
                p, _ = self.frame(ss)
                cmax = max(cmax, p.z - ground(p.x, 0.0))
            if ALIGNED:
                t = ("embankment" if cmax <= C_EMBANKMENT
                     else "steel_girder" if cmax <= C_STEEL_GIRDER else "trestle")
            elif cmax <= C_ATGRADE:
                t = "atgrade"
            elif cmax <= C_PLINTH:
                t = "plinth"
            elif cmax <= C_CONC_GIRDER:
                t = "conc_girder"
            elif cmax <= C_STEEL_GIRDER:
                t = "steel_girder"
            else:
                t = "trestle"
            bays.append([s, t])
            s += BAY_L
        # trestle runs go in pairs of bays: 12.4 m tower + 37.2 m truss
        i = 0
        while i < len(bays):
            if bays[i][1] == "trestle":
                j = i
                while j < len(bays) and bays[j][1] == "trestle":
                    j += 1
                if (j - i) % 2 == 1 and j < len(bays):
                    bays[j][1] = "trestle"
                    j += 1
                for k in range(i, j, 2):
                    bays[k][1] = "trestle_a"
                    if k + 1 < len(bays):
                        bays[k + 1][1] = "trestle_b"
                i = j
            else:
                i += 1
        self.bays = bays
        self.bay_end = bays[-1][0] + BAY_L

    def bay_type_at(self, s):
        if s < 0 or s >= self.bay_end:
            return "atgrade"
        return self.bays[int(s // BAY_L)][1]

    def build(self, meshes):
        self.classify_bays()
        unit, fnd, anchor, trench = meshes["unit"], meshes["found"], meshes["anchor"], meshes["trench"]
        s = -100.0 + UNIT_L / 2
        i = 0
        while s < PROF.length - 14.0:
            p, th = self.frame(s)
            place(unit, f"Unit_{i:04d}", self.c_track, p, th)
            self.units.append((s, p.copy(), th))
            self.count("guideway units")
            t = self.bay_type_at(s)
            if t in ("atgrade", "embankment"):
                place(fnd, f"Found_{i:04d}", self.c_found, p, th)
                if i % 10 == 0 and s > 0 and t == "atgrade":
                    place(anchor, f"Anchor_{i:04d}", self.c_found, p, th)
                    self.count("anchor blocks")
            in_tun = SITE_T is not None and bool(SITE_T.in_tunnel(np.array([p.x]))[0])
            if t in ("atgrade", "plinth", "embankment") and s > BAY["x1"] + 10 and not in_tun:
                room_l, room_r = EMB_TOP_HALF, EMB_TOP_HALF
                if t == "embankment":
                    _, _, ((room_l, _, _), (room_r, _, _)) = self.emb_section(s)
                dn = Vector((math.sin(th), 0, -math.cos(th)))
                if FITTINGS and i % 8 == 0 and room_r >= EMB_TOP_HALF and t == "embankment":
                    place(meshes["light_pole"], f"WalkwayLight_{i:04d}", self.c_side,
                          (p.x, EMB_TOP_HALF - 0.45, p.z - FOUND_DEPTH / max(math.cos(th), 0.3)))
                if room_r >= 5.7:        # stair needs the deck out to y = +5.6
                    place(stair_mesh(math.degrees(th)), f"Stair_{i:04d}", self.c_side,
                          p + Vector((0, 5.0, 0)) + dn * (FOUND_DEPTH if t == "embankment" else 0.55), th)
                if room_l >= 5.1:
                    place(trench, f"Trench_{i:04d}", self.c_side, p + Vector((0, -4.6, 0)) + dn * 0.8, th)
            if t == "plinth":
                for xs in (-UNIT_L / 4, UNIT_L / 4):
                    self.plinth(s + xs, i)
            s += UNIT_L
            i += 1
        self.spans(meshes)
        self.embankments()
        self.trackside(meshes)
        self.portals(meshes)

    def emb_section(self, s):
        """Cross-section of the embankment at chainage s: per side, the top half-width (narrowed
        where the hillside rises above the deck, so terrain never pokes through the top) and the
        toe (the 1:1 face followed down until it is a metre under the ground on that side)."""
        key = round(s, 2)
        if key in self._emb:
            return self._emb[key]
        p, th = self.frame(s)
        top = p.z - FOUND_DEPTH / max(math.cos(th), 0.3)
        sides = []
        for sgn in (-1, 1):
            half = 3.4
            for y in (4.0, 5.0, EMB_TOP_HALF):
                if ground(p.x, sgn * y) <= top - 0.15:
                    half = y
                else:
                    break
            d = 0.0
            while d < 90.0:
                if top - d / EMB_SIDE < ground(p.x, sgn * (half + d)) - 1.0 - BURY:
                    break
                d += 1.0 if d < 12 else 3.0
            sides.append((half, half + d, top - d / EMB_SIDE))
        self._emb[key] = (p.x, top, sides)
        return self._emb[key]

    def embankments(self):
        """Concrete-faced embankment under every run of 'embankment' bays."""
        runs, cur = [], None
        for s0, t in self.bays:
            if t == "embankment":
                if cur and abs(cur[1] - s0) < 1e-6:
                    cur[1] = s0 + BAY_L
                else:
                    cur = [s0, s0 + BAY_L]
                    runs.append(cur)
        split = []          # phase 5: never longer than one export segment
        for a, b in runs:
            while a < b - 1e-6:
                e = min(b, (math.floor(a / SEG_LEN + 1e-9) + 1) * SEG_LEN)
                split.append([a, e])
                a = e
        ends = {round(r[0], 2) for r in runs} | {round(r[1], 2) for r in runs}
        runs = split
        for k, (a, b) in enumerate(runs):
            mb = MB()
            n = max(2, int(round((b - a) / (UNIT_L / 2))))
            secs = []
            for j in range(n + 1):
                x, top, ((hl, tl, zl), (hr, tr, zr)) = self.emb_section(a + (b - a) * j / n)
                secs.append([Vector((x, -tl, zl)), Vector((x, -hl, top)), Vector((x, hr, top)), Vector((x, tr, zr))])
            up = Vector((0, 0, 1))
            for j, ((bl0, tl0, tr0, br0), (bl1, tl1, tr1, br1)) in enumerate(zip(secs, secs[1:])):
                mb.hexa([bl0, bl1, br1, br0, tl0, tl1, tr1, tr0], "concrete")
                # phase 3: kerb along both top edges, a joint rib down each face every 6.2 m
                for t0, t1, sg in ((tl0, tl1, 1), (tr0, tr1, -1)):
                    inn = Vector((0, sg * 0.15, 0.15))
                    mb.beam(t0 + inn, t1 + inn, 0.3, 0.3, "concrete_dark")
                    if FITTINGS:      # phase 4: edge rail
                        post = Vector((0, sg * 0.15, 0.3))
                        mb.beam(t0 + post, t0 + post + up * 1.1, 0.05, 0.05, "rail_yellow")
                        mb.beam(t0 + post + up * 1.1, t1 + post + up * 1.1, 0.05, 0.05, "rail_yellow")
                        mb.beam(t0 + post + up * 0.55, t1 + post + up * 0.55, 0.04, 0.04, "rail_yellow")
                if j % 2 == 0:
                    for t0, b0 in ((tl0, bl0), (tr0, br0)):
                        if (t0 - b0).length > 1.0:
                            mb.beam(t0, b0, 0.3, 0.24, "concrete_dark", up=(1, 0, 0))
            # phase 3: abutment end wall where the run really ends (meets a girder or the platform)
            for sec, key in ((secs[0], round(a, 2)), (secs[-1], round(b, 2))):
                if key in ends:
                    bl, tl_, tr_, br = sec
                    dx = Vector((0.6, 0, 0))
                    mb.hexa([bl - dx, bl + dx, br + dx, br - dx, tl_ - dx, tl_ + dx, tr_ + dx, tr_ - dx], "concrete_dark")
            name = f"Embankment_{a:.0f}_{b:.0f}"
            place(mb.mesh(name), name, self.c_found)
            self.count("embankment runs")
            self.count("embankment m", round(b - a))

    def portals(self, meshes):
        self.tunnels = []
        if SITE_T is None:
            return
        cx, ct = SITE_T.cx, SITE_T.ctun > 0.5
        edges = np.flatnonzero(np.diff(ct.astype(int)))
        start = None
        for e in edges:
            x = float(cx[e])
            s = PROF.s_of_x(x)
            p, th = self.frame(s)
            if ct[e + 1]:
                place(meshes["portal_up"], f"TunnelPortal_{s:.0f}", self.c_found, p, th)
                start = s
            else:
                place(meshes["portal_down"], f"TunnelPortal_{s:.0f}", self.c_found, p, th)
                self.tunnels.append((start, s))
            self.count("tunnel portals")

    def plinth(self, s, i):
        p, th = self.frame(s)
        gz = ground(p.x, 0.0)
        top = gz + 0.9 - 0.9   # footing top at ground level, bench cut level
        zt0 = (p.z - 0.5 * math.tan(th)) - (gz + 0.0)
        zt1 = (p.z + 0.5 * math.tan(th)) - (gz + 0.0)
        mb = build_plinth(zt0, zt1, th)
        me = mb.mesh(f"Plinth_{s:.0f}")
        place(me, f"Plinth_{s:.0f}", self.c_plinth, (p.x, 0, gz))
        self.count("plinths")

    def support_depth(self, t):
        return {"conc_girder": CONC_GIRDER_D, "steel_girder": STEEL_GIRDER_D, "embankment": 0.0,
                "trestle_a": TRUSS_SUPPORT_D, "trestle_b": TRUSS_SUPPORT_D}.get(t, 0.0)

    def pier(self, s, depth, name):
        p, th = self.frame(s)
        top = p.z - (depth + BEARING) / max(math.cos(th), 0.3)        # cap top centre
        h0 = top - ground(p.x, 0.0)
        if h0 < 0.3:
            return
        tall = h0 > 9.0
        fx, fy = (3.5 + h0 / 12, 5.0 + h0 / 12) if tall else (2.2, 4.0)
        gs = [ground(p.x + dx, dy) for dx in (-fx, 0.0, fx) for dy in (-fy, 0.0, fy)]
        z0 = max(gs)
        h = top - z0
        if h < 1.6:                       # footing would swallow the cap: bench it lower
            z0 = top - 1.6
            h = 1.6
        mb = build_pier(h, th, min(gs) - z0 - 1.5 - BURY, tall, fx, fy)
        me = mb.mesh(name)
        place(me, name, self.c_bridge if tall else self.c_plinth, (p.x, 0, z0))
        self.count("tall concrete piers" if tall else "short piers")

    def on_plinth(self, me, name, collection, x, y, hx, hy, base=0.0, yaw=0.0):
        """Place a flat-based module on a concrete plinth that reaches from below the lowest ground
        under its footprint up to just above the highest, so it never floats or sinks on a slope."""
        gs = [ground(x + dx, y + dy) for dx in (-hx, 0.0, hx) for dy in (-hy, 0.0, hy)]
        top = max(gs) + 0.3
        mb = MB()
        mb.box(x - hx, x + hx, y - hy, y + hy, min(gs) - 1.0 - BURY, top, "concrete_dark")
        if FITTINGS:
            details.plinth_extras(mb, x, y, hx, hy, top, min(gs) - 1.0 - BURY, ground)
        place(mb.mesh("Plinth_" + name), "Plinth_" + name, collection)
        return place(me, name, collection, (x, y, top + base), 0.0, yaw)

    def span(self, me, s0, s1, name, coll_):
        a, _ = self.frame(s0)
        b, _ = self.frame(s1)
        d = b - a
        ang = math.atan2(d.z, d.x)
        place(me, name, coll_, a, ang)

    def spans(self, meshes):
        n = len(self.bays)
        for k, (s0, t) in enumerate(self.bays):
            if t == "conc_girder":
                self.span(meshes["conc_girder"], s0, s0 + BAY_L, f"ConcGirder_{k:03d}", self.c_plinth)
                self.count("concrete girders")
            elif t == "steel_girder":
                self.span(meshes["steel_girder"], s0, s0 + BAY_L, f"SteelGirder_{k:03d}", self.c_bridge)
                self.count("steel box girders")
            elif t == "trestle_a":
                # tower under the first 12.4 m, truss over the remaining 37.2 m
                a, tha = self.frame(s0)
                b, thb = self.frame(s0 + TOWER_BAY)
                za = a.z - TRUSS_SUPPORT_D / math.cos(tha)
                zb = b.z - TRUSS_SUPPORT_D / math.cos(thb)
                build_trestle_tower(self.c_bridge, f"TrestleTower_{k:03d}", a.x, b.x, za, zb)
                self.count("trestle towers")
                self.span(meshes["truss_tower"], s0, s0 + TOWER_BAY, f"TowerTruss_{k:03d}", self.c_bridge)
                self.span(meshes["truss_main"], s0 + TOWER_BAY, s0 + 2 * BAY_L, f"DeckTruss_{k:03d}", self.c_bridge)
                self.count("deck trusses")
        # piers at bay boundaries where an elevated span ends (not inside trestle pairs)
        for k in range(n + 1):
            s = k * BAY_L
            left = self.bays[k - 1][1] if k > 0 else "atgrade"
            right = self.bays[k][1] if k < n else "atgrade"
            if right == "trestle_b" or (right == "trestle_a" and left in ("trestle_b",)):
                continue
            if right == "trestle_a":
                # the span on the left lands on the tower: steel pedestal handled by the tower top level
                if left in ("conc_girder", "steel_girder"):
                    p, th = self.frame(s)
                    mb = MB()
                    top = p.z - self.support_depth(left) / math.cos(th) - BEARING
                    bot = p.z - TRUSS_SUPPORT_D / math.cos(th)
                    mb.box(-0.8, 0.8, -2.4, 2.4, bot, top, "steel")
                    place(mb.mesh(f"Pedestal_{k:03d}"), f"Pedestal_{k:03d}", self.c_bridge, (p.x, 0, 0))
                continue
            d = max(self.support_depth(left), self.support_depth(right))
            if d > 0:
                self.pier(s, d, f"Pier_{k:03d}")

    def trackside(self, meshes):
        # motor block switch cabinets every ~500 m, power storage sub-stations every ~800 m, denser near the top
        s = 0.0
        k = 0
        while s < PROF.release[0]:
            p0, _ = self.frame(s)
            hidden = SITE_T is not None and bool(SITE_T.in_tunnel(np.array([p0.x]))[0])
            if not hidden:
                p, th = self.frame(s)
                self.on_plinth(meshes["cabinet"], f"SwitchCabinet_{k:02d}", self.c_side, p.x, -9.0, 1.3, 0.9, 0.4)
                self.count("switch cabinets")
            s += 496.0
            k += 1
        for k, s in enumerate((800, 1700, 2500, 3200, 3700, 4150, 4550, 4900)):
            p, th = self.frame(s)
            yy = -26.0
            if SITE_T is not None and SITE_T.in_tunnel(np.array([p.x]))[0]:
                continue
            self.on_plinth(meshes["substation"], f"PowerSubstation_{k:02d}", self.c_side, p.x, yy, 11.5, 5.0, 0.6)
            self.count("power sub-stations")

    def station(self, meshes):
        if ALIGNED:
            self.station_aligned(meshes)
        else:
            for key in ("hall", "bay", "farm", "power"):
                place(meshes[key], meshes[key].name.replace("MOD_", ""), self.c_station)
            place(meshes["smes"], "Station_SMESRing", self.c_station, (-330, -260, 0))
            cxy = SiteTerrain.CTRL if SITE_T is not None else (-700, -650)
            place(meshes["control"], "Station_ControlCentre", self.c_station, (cxy[0], cxy[1], ground(cxy[0], cxy[1]) + 0.8))
        self.station_vehicles(meshes)

    def station_aligned(self, meshes):
        """Hall, fuelling bay and propellant farm on one platform at track level. Power plant, SMES ring
        and control centre each on the flattest nearby ground, on their own bordered platform."""
        # the link road (blender/road.py) crosses the south border at deck level and takes the access ramp's place
        gaps = [ROAD["station_gap"]] if ROAD else []
        north = MARSHAL_SIDE == "north"
        if MARSHAL:
            # no parapet along the joint between the two decks
            yj = MARSHAL[2] if north else MARSHAL[3]
            joint = (max(MARSHAL[0], STATION_PLATFORM[0]), min(MARSHAL[1], STATION_PLATFORM[1]), yj - 3.0, yj + 3.0)
            gaps.append(joint)
        if MARSHAL_N:
            gaps.append((MARSHAL_N[0], MARSHAL_N[1], MARSHAL_N[2] - 3.0, MARSHAL_N[2] + 3.0))
            gaps.append((MARSHAL_N[1] - 3.0, MARSHAL_N[1] + 3.0, MARSHAL_N[2], MARSHAL_N[3]))
        tallest = build_platform(self.c_station, "Platform_Station", STATION_PLATFORM, -FOUND_DEPTH, raised=True, gaps=gaps)
        self.platforms["Station"] = (STATION_PLATFORM, -FOUND_DEPTH)
        if MARSHAL:
            t = build_platform(self.c_station, "Platform_Marshalling", MARSHAL, -FOUND_DEPTH, raised=True, gaps=gaps)
            self.platforms["Marshalling"] = (MARSHAL, -FOUND_DEPTH)
            area = (MARSHAL[1] - MARSHAL[0]) * (MARSHAL[3] - MARSHAL[2])
            if MARSHAL_N:
                t = max(t, build_platform(self.c_station, "Platform_MarshallingNorth", MARSHAL_N, -FOUND_DEPTH, raised=True, gaps=gaps))
                self.platforms["MarshallingNorth"] = (MARSHAL_N, -FOUND_DEPTH)
                area += (MARSHAL_N[1] - MARSHAL_N[0]) * (MARSHAL_N[3] - MARSHAL_N[2])
            self.count("manoeuvring deck m2", round(area))
            self.count("manoeuvring deck border, tallest m", round(t, 1))
            # phase 2/4: a turning circle for a 70 m load (45 m radius to the centreline), painted; floodlights on
            # the two corners furthest from the track
            mb = MB()
            mx0, mx1, my0, my1 = MARSHAL
            cx, cy = (mx0 + mx1) / 2, (my0 + my1) / 2
            rr = min(45.0, (my1 - my0) / 2 - 6.0)
            if MARSHAL_N:           # the turning circle sits in the wide part at the west end
                cx, cy = (MARSHAL_N[0] + MARSHAL_N[1]) / 2, (my0 + MARSHAL_N[3]) / 2
                rr = min(45.0, (MARSHAL_N[1] - MARSHAL_N[0]) / 2 - 4.0, (MARSHAL_N[3] - my0) / 2 - 6.0)
            lv = -FOUND_DEPTH
            n = 72
            for k in range(n):
                if k % 2:
                    continue
                a0, a1 = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n
                mb.hexa([(cx + (rr - 0.25) * math.cos(a0), cy + (rr - 0.25) * math.sin(a0), lv), (cx + (rr + 0.25) * math.cos(a0), cy + (rr + 0.25) * math.sin(a0), lv),
                         (cx + (rr + 0.25) * math.cos(a1), cy + (rr + 0.25) * math.sin(a1), lv), (cx + (rr - 0.25) * math.cos(a1), cy + (rr - 0.25) * math.sin(a1), lv),
                         (cx + (rr - 0.25) * math.cos(a0), cy + (rr - 0.25) * math.sin(a0), lv + 0.02), (cx + (rr + 0.25) * math.cos(a0), cy + (rr + 0.25) * math.sin(a0), lv + 0.02),
                         (cx + (rr + 0.25) * math.cos(a1), cy + (rr + 0.25) * math.sin(a1), lv + 0.02), (cx + (rr - 0.25) * math.cos(a1), cy + (rr - 0.25) * math.sin(a1), lv + 0.02)], "marker")
            lines = ((my1 - 1.9, my1 - 1.6), (my0 - 0.15, my0 + 0.15)) if north else ((my0 + 1.6, my0 + 1.9), (my1 - 0.15, my1 + 0.15))
            for ya, yb in lines:                                                  # edge line; the joint with the station deck
                mb.box(mx0 + 1.6, mx1 - 1.6, ya, yb, lv, lv + 0.02, "marker")
            place(mb.mesh("Marshalling_Paint"), "Marshalling_Paint", self.c_station)
            if FITTINGS:
                corners = (((mx0 + 2.0, my1 - 2.0, math.pi), (mx1 - 2.0, my1 - 2.0, math.pi)) if north else
                           ((mx0 + 2.0, my0 + 2.0, 0.0), (mx0 + 2.0, (MARSHAL_N[3] if MARSHAL_N else my1) - 2.0, math.pi)))
                for k, (xm, ym, yw) in enumerate(corners):
                    place(meshes["flood_mast"], f"FloodlightMast_Marshalling_{k}", self.c_station, (xm, ym, lv), 0.0, yw)
        if not ROAD:
            d = build_access_ramp(self.c_station, STATION_PLATFORM, -FOUND_DEPTH, "AccessRamp_Station")
            if d is not None:
                self.count("station access ramp m", round(d))
        if FITTINGS:      # only on the corners far from the track
            px0, px1, _, py1 = STATION_PLATFORM
            for k, xm in enumerate((px0 + 2.0, px1 - 2.0)):
                if north and MARSHAL and MARSHAL[0] - 3.0 < xm < MARSHAL[1] + 3.0:
                    continue                    # that corner is now the open joint with the manoeuvring deck
                place(meshes["flood_mast"], f"FloodlightMast_{k}", self.c_station, (xm, py1 - 2.0, -FOUND_DEPTH), 0.0, math.pi)
        self.count("station platform border, tallest m", round(tallest, 1))
        # the hall stands beside the track, not over it; vehicles roll out of its door onto the apron
        place(meshes["hall"], "Station_IntegrationHall", self.c_station, (0.0, HALL_Y, 0.0))
        for key in ("bay", "farm"):
            place(meshes[key], meshes[key].name.replace("MOD_", ""), self.c_station)
        taken = [r for r in (STATION_PLATFORM, MARSHAL, MARSHAL_N) if r]
        if MARSHAL:
            # keep the ground the link road needs beyond its gate free of platforms. With the control
            # centre and the storage ring standing there the road found no way out without 14.5 m of cut.
            if north:
                taken.append((MARSHAL[0] - 450.0, MARSHAL[1] + 150.0, MARSHAL[3], MARSHAL[3] + 750.0))
            else:
                taken.append((MARSHAL[0] - 150.0, MARSHAL[1] + 150.0, MARSHAL[2] - 400.0, MARSHAL[2]))
        for key, near, dmin, dmax in (("power", (0.0, -250.0), 0.0, 1200.0), ("smes", (-300.0, -300.0), 0.0, 1500.0),
                                      ("control", (-600.0, -600.0), 800.0, 1600.0)):
            me = meshes[key]
            bx0, bx1, by0, by1 = mesh_bbox(me)
            w, h = bx1 - bx0 + 12.0, by1 - by0 + 12.0
            cx, cy, level = find_flat_site(w, h, taken, near, dmin, dmax)
            rect = (cx - w / 2, cx + w / 2, cy - h / 2, cy + h / 2)
            taken.append(rect)
            level += 0.3
            name = me.name.replace("MOD_", "")
            # raised footings like the station's (owner 2026-11-16, on the game's steep ground: "the
            # foundations for the transformer station and the storage ring are sticking out of the terrain
            # in an odd way"): the buried slab's toe was up to 17 m wide and hung out of the slope
            t = build_platform(self.c_station, "Platform_" + name.replace("Station_", ""), rect, level, raised=True)
            self.platforms[name.replace("Station_", "")] = (rect, level)
            build_access_ramp(self.c_station, rect, level, "AccessRamp_" + name.replace("Station_", ""))
            ox, oy = cx - (bx0 + bx1) / 2, cy - (by0 + by1) / 2
            place(me, name, self.c_station, (ox, oy, level + FOUND_DEPTH))
            self.count(f"{key} platform border, tallest m", round(t, 1))

    def station_vehicles(self, meshes):
        # empty carrier parked in the fuelling bay, a second one mid-ramp during a run (the example vehicle
        # was removed on the owner's word, 2026-11-16: players attach their own to the flat deck)
        p, th = self.frame((BAY["x0"] + BAY["x1"]) / 2)
        place(meshes["carrier"], "Carrier_OnApron", self.c_vehicle, p, th)
        sp = 3350.0
        p, th = self.frame(sp)
        place(meshes["carrier"], "Carrier_MidRun", self.c_vehicle, p, th)
        # carrier return: an empty carrier on its way back down, and the safety stop behind the yard
        p, th = self.frame(min(PROF.release[0] + 700.0, PROF.length - 400.0))
        place(meshes["carrier"], "Carrier_Returning", self.c_vehicle, p, th)
        p, th = self.frame(-100.0)       # the first trough unit starts here
        place(meshes["yard_buffer"], "YardBuffer_CarrierReturnStop", self.c_station, p, th)
        gs = [ground(p.x + dx, dy) for dx in (-16.0, -8.0, -1.0) for dy in (-4.5, 0.0, 4.5)]
        if p.z - 1.5 > min(gs) - 1.0 - BURY:
            mb = MB()
            mb.box(p.x - 16.5, p.x - 1.0, -4.7, 4.7, min(gs) - 1.0 - BURY, p.z - 1.5, "concrete_dark")
            place(mb.mesh("Plinth_YardBuffer"), "Plinth_YardBuffer", self.c_station)
        p, th = self.frame(PROF.length - 32.0)
        place(meshes["track_end"], "TrackEnd", self.c_station, p, 0.0)
        gs = [ground(p.x + dx, dy) for dx in (18.0, 35.0, 50.0) for dy in (-14.0, 0.0, 14.0)]
        if p.z - 1.5 > min(gs) - 1.0 - BURY:
            mb = MB()
            mb.box(p.x + 18.0, p.x + 50.0, -14.5, 14.5, min(gs) - 1.0 - BURY, p.z - 1.5, "concrete_dark")
            place(mb.mesh("Plinth_TrackEnd"), "Plinth_TrackEnd", self.c_station)


# ---------------------------------------------------------------- kit sheet (modules side by side)
def label(text, loc, size, collection, rot_z=0.0):
    cu = bpy.data.curves.new("Label_" + text[:20], "FONT")
    cu.body = text
    cu.size = size
    cu.align_x = "CENTER"
    ob = bpy.data.objects.new("Label_" + text[:20], cu)
    ob.location = loc
    ob.rotation_euler = (math.radians(90), 0, rot_z)
    ob.data.materials.append(MAT["label"])
    collection.objects.link(ob)
    return ob


def build_kit(meshes, root):
    """All four module families on a flat test pad far from the mountain, labelled."""
    c = coll("Kit_ModulesSideBySide", root)
    ky = KIT_Y
    base = MB()
    base.box(-40, 470, ky - 60, ky + 60, -FOUND_DEPTH - 0.5, -FOUND_DEPTH, "asphalt")
    place(base.mesh("Kit_Ground"), "Kit_Ground", c)
    gz = -FOUND_DEPTH

    # 1: guideway units, one with the carrier above
    x = 0.0
    for k in range(3):
        place(meshes["unit"], f"Kit_Unit_{k}", c, (x + k * UNIT_L, ky, 0))
        place(meshes["found"], f"Kit_Found_{k}", c, (x + k * UNIT_L, ky, 0))
    label("2  GUIDEWAY UNIT 6.2 m\ncoil-lined U-trough", (x + UNIT_L, ky - 12, 8), 1.6, c)

    # 3a: at grade on a 30 deg slope: foundation, anchor block, stair, trench
    x = 40.0
    th = math.radians(30)
    for k in range(4):
        p = Vector((x + k * UNIT_L * math.cos(th), ky, k * UNIT_L * math.sin(th)))
        place(meshes["unit"], f"Kit_SlopeUnit_{k}", c, p, th)
        place(meshes["found"], f"Kit_SlopeFound_{k}", c, p, th)
        place(stair_mesh(30), f"Kit_Stair_{k}", c, p + Vector((0, 5.0, 0)) + Vector((math.sin(th), 0, -math.cos(th))) * 0.55, th)
        place(meshes["trench"], f"Kit_Trench_{k}", c, p + Vector((0, -4.6, 0)) + Vector((math.sin(th), 0, -math.cos(th))) * 0.8, th)
    place(meshes["anchor"], "Kit_Anchor", c, Vector((x + 2 * UNIT_L * math.cos(th), ky, 2 * UNIT_L * math.sin(th))), th)
    wedge = MB()
    L4 = 4 * UNIT_L * math.cos(th)
    wedge.prism(x - UNIT_L / 2 * math.cos(th), x + L4 - UNIT_L / 2 * math.cos(th), ky - 12, ky + 12,
                gz, gz - UNIT_L / 2 * math.sin(th) - 0.5, gz + (4 * UNIT_L - UNIT_L / 2) * math.sin(th) - 0.5, "earth")
    place(wedge.mesh("Kit_SlopeRock"), "Kit_SlopeRock", c)
    cab = place(meshes["cabinet"], "Kit_Cabinet", c, (x - 6, ky - 7, gz))
    label("3  AT GRADE ON ROCK (30 deg)\nslab, anchor block, stair, cable trench", (x + 10, ky - 14, 22), 1.6, c)

    # 3b: plinths, deck 1.8 m above the bench
    x = 90.0
    for k in range(4):
        place(meshes["unit"], f"Kit_PlinthUnit_{k}", c, (x + k * UNIT_L, ky, gz + 1.8 + 0.8))
    for k in range(9):
        xp = x - UNIT_L / 2 + k * UNIT_L / 2
        if k in (0, 8):
            continue
        mb = build_plinth(2.6, 2.6, 0.0)
        place(mb.mesh(f"Kit_Plinth_{k}"), f"Kit_Plinth_{k}", c, (xp, ky, gz))
    label("3  PLINTHS every 3.1 m\ndeck 0.8-2.5 m above the bench", (x + 9, ky - 12, 9), 1.6, c)

    # 3c: short piers + concrete girder
    x = 130.0
    h = 5.0
    zdeck = gz + h + BEARING + CONC_GIRDER_D
    for k in range(4):
        place(meshes["unit"], f"Kit_CGUnit_{k}", c, (x + UNIT_L / 2 + k * UNIT_L, ky, zdeck))
    place(meshes["conc_girder"], "Kit_ConcGirder", c, (x, ky, zdeck))
    for k, xp in enumerate((x, x + BAY_L)):
        place(build_short_pier(h).mesh(f"Kit_ShortPier_{k}"), f"Kit_ShortPier_{k}", c, (xp, ky, gz))
    label("3  SHORT PIERS 1-9 m\nconcrete U-girder 24.8 m", (x + 12, ky - 12, 14), 1.6, c)

    # 4a: tall piers + steel box girder
    x = 180.0
    h = 22.0
    zdeck = gz + h + BEARING + STEEL_GIRDER_D
    for k in range(4):
        place(meshes["unit"], f"Kit_SGUnit_{k}", c, (x + UNIT_L / 2 + k * UNIT_L, ky, zdeck))
    place(meshes["steel_girder"], "Kit_SteelGirder", c, (x, ky, zdeck))
    for k, xp in enumerate((x, x + BAY_L)):
        place(build_tall_pier(h).mesh(f"Kit_TallPier_{k}"), f"Kit_TallPier_{k}", c, (xp, ky, gz))
    label("4  STEEL BOX GIRDER 24.8 m\non battered concrete piers", (x + 12, ky - 14, 34), 1.6, c)

    # 4b: trestle tower + deck truss + tower truss, ending on a tall pier
    x = 240.0
    H = 40.0
    zdeck = gz + H + TRUSS_SUPPORT_D
    for k in range(8):
        place(meshes["unit"], f"Kit_TrUnit_{k}", c, (x + UNIT_L / 2 + k * UNIT_L, ky, zdeck))
    global ground
    real_ground = ground
    ground = lambda xx, yy: gz
    build_trestle_tower(c, "Kit_TrestleTower", x, x + TOWER_BAY, zdeck - TRUSS_SUPPORT_D, zdeck - TRUSS_SUPPORT_D)
    ground = real_ground
    place(meshes["truss_tower"], "Kit_TowerTruss", c, (x, ky, zdeck))
    place(meshes["truss_main"], "Kit_DeckTruss", c, (x + TOWER_BAY, ky, zdeck))
    place(build_tall_pier(H - BEARING).mesh("Kit_TrussEndPier"), "Kit_TrussEndPier", c, (x + 2 * BAY_L, ky, gz))
    # (Kit_TowerTruss / Kit_DeckTruss share the module meshes with the assembly)
    for o in c.objects:
        if o.name.startswith("Kit_TrestleTower"):
            o.location.y += ky
    label("4  STEEL TRESTLE TOWER 12.4 m bay\n+ WARREN DECK TRUSS 37.2 m (L/8)", (x + 25, ky - 30, 52), 2.0, c)

    # 1: carrier and rocket on the level track
    x = 330.0
    for k in range(13):
        place(meshes["unit"], f"Kit_CarUnit_{k}", c, (x + k * UNIT_L, ky, 0))
        place(meshes["found"], f"Kit_CarFound_{k}", c, (x + k * UNIT_L, ky, 0))
    place(meshes["carrier"], "Kit_Carrier", c, (x + 6 * UNIT_L, ky, 0))
    label("1  CARRIER (3 ganged units), flat attachment deck", (x + 37, ky - 14, 16), 2.0, c)
    return c


# ---------------------------------------------------------------- phase 5: export for KSA
SEG_BAYS = 14
SEG_LEN = SEG_BAYS * BAY_L          # 347.2 m: one static object per segment (KSA collides a craft
                                    # only with the nearest launch-pad landmark within 300 m)
COLLIDER_REACH = 250.0              # each segment carries colliders this far from its anchor
EXPORT_DIR = os.path.normpath(os.path.join(HERE, "..", "export" if SITE_KEY == "kilimanjaro" else "export_" + SITE_KEY))


def export_ksa(asm):
    """Writes export/: one .glb per static object (track segments, station, outlying platforms, the
    carrier), box colliders and anchors in manifest.json, and materials.json for
    tools/make_export_textures.py. Geometry is baked into each object's own East-North-Up frame
    at its anchor (file axes = object axes, glTF Y-up off), because KSA orients static objects
    up/east/north and ignores node transforms. UVs are divided by each material's tile size."""
    os.makedirs(EXPORT_DIR, exist_ok=True)
    bpy.context.view_layer.update()
    T = SITE_T
    # track frame -> the static object's frame. KSA draws a static object with X up, Y east, Z north
    # (LocationReference.UpdateStaticObjectRenderData builds the matrix from up, east, north in that
    # order; the game's own CoreLaunchPadA meshes are 0.1 m thick in X). So ENU (e, n, u) is written
    # as (u, e, n): a cyclic swap, which keeps the triangle winding.
    ENU = Matrix(((T.ex, -T.ey, 0.0), (T.ey, T.ex, 0.0), (0.0, 0.0, 1.0)))
    R3 = Matrix(((0.0, 0.0, 1.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))) @ ENU

    def all_objs(c):
        out = list(c.objects)
        for ch in c.children:
            out += all_objs(ch)
        return out

    def centre(ob):
        return sum((ob.matrix_world @ Vector(c) for c in ob.bound_box), Vector()) / 8.0

    groups = {}
    for pname, (rect, level) in asm.platforms.items():
        groups["LC_" + pname] = dict(objs=[], anchor=((rect[0] + rect[1]) / 2, (rect[2] + rect[3]) / 2), rect=rect, level=level)
    nseg = int(math.ceil((PROF.length - 1.0) / SEG_LEN))
    for k in range(nseg):
        sc = min((k + 0.5) * SEG_LEN, PROF.length - 10.0)
        groups[f"LC_Track_{k:02d}"] = dict(objs=[], anchor=(PROF.at(sc)[0], 0.0), s0=k * SEG_LEN, s1=(k + 1) * SEG_LEN)
    skip = set(asm.c_terrain.objects) | set(asm.c_vehicle.objects)
    for gid, eg in getattr(asm, "extra_groups", {}).items():      # airfield: its own objects and colliders
        groups[gid] = dict(objs=list(eg["objs"]), anchor=tuple(eg["anchor"]), extra_cols=eg["colliders"])
        skip |= set(eg["objs"])
    for ob in all_objs(asm.root):
        if ob.type != "MESH" or ob in skip:
            continue
        c = centre(ob)
        gid = None
        for pname, (rect, level) in asm.platforms.items():
            if rect[0] - 30 <= c.x <= rect[1] + 30 and rect[2] - 30 <= c.y <= rect[3] + 30:
                gid = "LC_" + pname
                break
        if gid is None:
            k = min(nseg - 1, max(0, int(PROF.s_of_x(c.x) // SEG_LEN)))
            gid = f"LC_Track_{k:02d}"
        groups[gid]["objs"].append(ob)

    # Map scale. The model is drawn on a flat map of 111,320 m per degree, the scale the terrain was
    # sampled at. KSA's ground is further from the planet's centre than that implies (mean sphere
    # 6,371 km, plus OblateEarth's sea level about 7 km above it here, plus 4 to 5 km of mountain), so
    # two anchors a model-metre apart are about 1.0007 m apart in the game: a 24 cm gap at every
    # 347 m track joint. Each object is therefore stretched horizontally about its anchor by that
    # ratio (heights untouched). Every piece stays over the ground it was fitted to and the joints
    # close; the whole facility is 0.07 % larger in plan. Mod code that moves things along the track
    # must apply the same factor (manifest "horizontal_scale").
    hscale = 1.0
    src = os.path.join(HERE, "..", "data", "sites", SITE_KEY + "_source.json")
    if os.path.exists(src):
        sj = json.load(open(src))
        if "sea_level_above_sphere_m" in sj:
            zs = [float(T.natural(np.array([g["anchor"][0]]), np.array([g["anchor"][1]]))[0]) + T.z0 for g in groups.values() if g["objs"]]
            r_true = sj["mean_radius_m"] + sj["sea_level_above_sphere_m"] + sum(zs) / len(zs)
            hscale = r_true * math.pi / 180.0 / 111320.0
    HS = Matrix.Diagonal((1.0, hscale, hscale, 1.0))
    print(f"export: horizontal scale {hscale:.6f}")

    def box_entry(A, M, c_local, half):
        q = (R3 @ M.to_3x3()).to_quaternion()
        c = A @ (M @ Vector(c_local))
        # euler_xyz is KSA's Collider2Asmb (radians). The game's pad file pairs X=3.1416 Z=-0.0335 with
        # the glTF quaternion (0.99986, -0.01677, 0, 0), which is Rz * Rx: Blender's "XYZ" order.
        return dict(center=[round(v, 3) for v in c], half=[round(v, 3) for v in half],
                    quat_wxyz=[round(v, 5) for v in q], euler_xyz=[round(v, 5) for v in q.to_euler("XYZ")])

    tiles = {n: (i.get("tile", 1.0) if i["kind"] == "tex" else 1.0) for n, i in MATINFO.items()}
    exp_coll = coll("ExportTemp")
    for o in bpy.context.view_layer.objects:
        try:
            o.select_set(False)
        except RuntimeError:
            pass
    manifest = dict(
        site=T.name, horizontal_scale=round(hscale, 7), heading_deg=T.fit["heading_deg"], exit_speed_mps=round(PROF.release[4], 1),
        elevation_source=T.name + " (data/sites); origin_elev_m is that ground at the anchor",
        axes="KSA static-object frame: x up, y east, z north, metres, relative to each object's anchor; glTF exported with Y-up off",
        assumptions=["box colliders only (KSA has no mesh collider); a craft collides with the nearest launch-pad landmark within 300 m"],
        objects=[])
    for gid, g in groups.items():
        if not g["objs"]:
            continue
        ax, ay = g["anchor"]
        az = float(T.natural(np.array([ax]), np.array([ay]))[0])
        A = HS @ R3.to_4x4() @ Matrix.Translation((-ax, -ay, -az))
        reach = 0.0
        big = bmesh.new()
        uvl = big.loops.layers.uv.new("UVMap")
        names = []
        for ob in g["objs"]:
            me = ob.data
            tmp = bmesh.new()
            tmp.from_mesh(me)
            tmp.transform(A @ ob.matrix_world)
            reach = max([reach] + [math.hypot(v.co.y, v.co.z) for v in tmp.verts])
            tuv = tmp.loops.layers.uv.active
            for f in tmp.faces:
                mname = me.materials[f.material_index].name
                if mname not in names:
                    names.append(mname)
                f.material_index = names.index(mname)
                if tuv is not None:
                    sc = 1.0 / tiles.get(mname, 1.0)
                    for lp in f.loops:
                        lp[tuv].uv = lp[tuv].uv * sc
            tme = bpy.data.meshes.new("tmp")
            tmp.to_mesh(tme)
            tmp.free()
            big.from_mesh(tme)
            bpy.data.meshes.remove(tme)
        tris = sum(len(f.verts) - 2 for f in big.faces)
        me = bpy.data.meshes.new(gid)
        big.to_mesh(me)
        big.free()
        for n in names:
            me.materials.append(bpy.data.materials[n])
        ob = bpy.data.objects.new(gid, me)
        exp_coll.objects.link(ob)
        bpy.context.view_layer.update()
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob
        bpy.ops.export_scene.gltf(filepath=os.path.join(EXPORT_DIR, gid + ".glb"), export_format="GLB", use_selection=True,
                                  export_yup=False, export_materials="PLACEHOLDER", export_apply=False)
        ob.select_set(False)
        bpy.data.objects.remove(ob)
        bpy.data.meshes.remove(me)
        cols = []
        for s_u, p_u, th_u in asm.units:
            if math.hypot(p_u.x - ax, ay) > COLLIDER_REACH:
                continue
            M = Matrix.Translation(p_u) @ Matrix.Rotation(-th_u, 4, "Y")
            cols.append(dict(box_entry(A, M, (0, 0, TR_FLOOR / 2), (UNIT_L / 2, TR_W / 2, TR_FLOOR / 2)), role="trough floor"))
            for sgn in (-1, 1):
                cols.append(dict(box_entry(A, M, (0, sgn * (TR_IN + WALL_T) / 2, TR_FLOOR + TR_WALL_H / 2),
                                           (UNIT_L / 2, WALL_T / 2, TR_WALL_H / 2)), role="trough wall"))
            if asm.bay_type_at(s_u) == "embankment":
                cols.append(dict(box_entry(A, M, (0, 0, -FOUND_DEPTH - 0.25), (UNIT_L / 2, 4.0, 0.25)), role="embankment top"))
        for M_e, c_e, half_e, role_e in g.get("extra_cols", []):
            cols.append(dict(box_entry(A, M_e, c_e, half_e), role=role_e))
        if "rect" in g:
            r = g["rect"]
            M = Matrix.Translation(((r[0] + r[1]) / 2, (r[2] + r[3]) / 2, g["level"] - 0.3))
            cols.append(dict(box_entry(A, M, (0, 0, 0), ((r[1] - r[0]) / 2, (r[3] - r[2]) / 2, 0.3)), role="platform deck"))
        lat, lon = T.to_latlon(ax, ay)
        manifest["objects"].append(dict(
            id=gid, glb=gid + ".glb", lat=round(lat, 9), lon=round(lon, 9), origin_elev_m=round(az + T.z0, 2),
            ground_offset_m=0.0, footprint_radius_m=round(reach, 1), triangles=tris, materials=names, colliders=cols,
            chainage_m=[round(g["s0"]), round(g["s1"])] if "s0" in g else None))
        print(f"export {gid}: {tris} tris, {len(cols)} colliders")
    # the carrier is its own (moving) object, in its own frame: x forward, z up, origin on the track underside
    # The carrier is three ganged units (build_carrier). Each is written as its own object, in its own
    # frame (x forward, y left, z up, origin on the guideway underside under the unit's middle), so the
    # mod can set each one on the rail by its two bogies. As one rigid 65 m piece its ends stood a metre
    # off the rail in the pull-up (owner 2026-11-16: "the sled doesn't follow the rail very closely").
    # Same treatment as the static objects otherwise: UVs divided by the tile size, only the used
    # materials, in slot order (tools/make_ksa_mod.py names the glTF primitives from that list).
    src_me = bpy.data.meshes.get("MOD_Carrier")
    c_total = CARRIER_UNITS * CARRIER_UNIT_L + (CARRIER_UNITS - 1) * 0.5
    units = []
    for k in range(CARRIER_UNITS):
        xc = -c_total / 2 + k * (CARRIER_UNIT_L + 0.5) + CARRIER_UNIT_L / 2
        cbm = bmesh.new()
        cbm.from_mesh(src_me)
        drop = [f for f in cbm.faces
                if min(CARRIER_UNITS - 1, max(0, int((f.calc_center_median().x + c_total / 2 + 0.25) // (CARRIER_UNIT_L + 0.5)))) != k]
        bmesh.ops.delete(cbm, geom=drop, context="FACES")
        cbm.transform(Matrix.Translation((-xc, 0.0, 0.0)))
        cuv = cbm.loops.layers.uv.active
        cnames = []
        for f in cbm.faces:
            mname = src_me.materials[f.material_index].name
            if mname not in cnames:
                cnames.append(mname)
            f.material_index = cnames.index(mname)
            if cuv is not None:
                sc = 1.0 / tiles.get(mname, 1.0)
                for lp in f.loops:
                    lp[cuv].uv = lp[cuv].uv * sc
        ctris = sum(len(f.verts) - 2 for f in cbm.faces)
        uid = f"LC_Carrier_{k}"
        cme = bpy.data.meshes.new(uid)
        cbm.to_mesh(cme)
        cbm.free()
        for n in cnames:
            cme.materials.append(bpy.data.materials[n])
        ob = bpy.data.objects.new(uid, cme)
        exp_coll.objects.link(ob)
        bpy.context.view_layer.update()
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob
        bpy.ops.export_scene.gltf(filepath=os.path.join(EXPORT_DIR, uid + ".glb"), export_format="GLB", use_selection=True,
                                  export_yup=False, export_materials="PLACEHOLDER", export_apply=False)
        ob.select_set(False)
        bpy.data.objects.remove(ob)
        bpy.data.meshes.remove(cme)
        # the bogies of build_carrier: 6 m long, starting 2 m from the unit's rear and 8 m from its front
        units.append(dict(id=uid, glb=uid + ".glb", materials=cnames, triangles=ctris, offset_m=round(xc, 3),
                          bogies_m=[round(5.0 - CARRIER_UNIT_L / 2, 3), round(CARRIER_UNIT_L / 2 - 5.0, 3)]))
    manifest["carrier"] = dict(axes="each unit: x forward, y left, z up; origin on the guideway underside under the unit's middle",
                               units=units,
                               deck=dict(top_z_m=round(CARRIER_DECK_Z1, 3), length_m=round(c_total, 2),
                                         width_m=7.0, note="flat attachment surface; nothing stands above it"))
    # The path the carrier runs, for the mod (src/LaunchCatapult/Sled.cs): the guideway underside on
    # the centreline every 2 m of chainage, as latitude, longitude and height above sea level, so the
    # mod needs neither the flat-map scale nor the heading. pitch_deg is the slope there.
    if ALIGNED:
        pts = []
        s_t = PROF.s0 if hasattr(PROF, "s0") else 0.0
        while s_t <= PROF.length:
            x_t, z_t, th_t = PROF.at(s_t)
            la, lo = T.to_latlon(x_t, 0.0)
            pts.append([round(s_t, 2), round(la, 9), round(lo, 9), round(z_t + T.z0, 3), round(math.degrees(th_t), 4)])
            s_t += 2.0
        manifest["track"] = dict(
            note="rows: chainage_m (model metres), lat, lon, height above sea level of the guideway underside, pitch_deg",
            release_chainage_m=round(PROF.release[0], 2), release_speed_mps=round(PROF.release[4], 2),
            accel_mps2=round(PROF.release[4] ** 2 / (2 * PROF.release[0]), 3),
            stop_chainage_m=round(PROF.stop[0], 2), heading_deg=T.fit["heading_deg"], points=pts)
    va = getattr(asm, "visual_aids", None)
    if va:
        # lights that need mod code: PAPI units change colour with the viewer's elevation angle, flashers follow a clock
        def where(p):
            lat, lon = T.to_latlon(p[0], p[1])
            return dict(lat=round(lat, 7), lon=round(lon, 7), elev_m=round(p[2] + T.z0, 2))
        manifest["visual_aids"] = dict(
            note="glTF cannot carry these. PAPI: show red when the viewer's elevation angle from the unit is below setting_deg, "
                 "white above, about 3 arc minutes of transition, visible only from the approach side. Flashers: on for on_s "
                 "at time = (phase + n) * period_s.",
            approach_bearing_deg=va["approach_bearing_deg"],
            papi=[dict(where(it["xyz"]), setting_deg=it["setting_deg"], runway=it["runway"], unit=it["unit"]) for it in va["papi"]],
            approach_flashers=[dict(where(it["xyz"]), period_s=it["period_s"], phase=it["phase"], runway=it["runway"]) for it in va["flashers"]],
            threshold_flashers=[dict(where(it["xyz"]), period_s=it["period_s"], phase=it["phase"], runway=it["runway"]) for it in va["threshold_flashers"]])
    json.dump(manifest, open(os.path.join(EXPORT_DIR, "manifest.json"), "w"), indent=1)
    json.dump(MATINFO, open(os.path.join(EXPORT_DIR, "materials.json"), "w"), indent=1)
    print("export written to", os.path.relpath(EXPORT_DIR, os.path.join(HERE, "..")))


# ---------------------------------------------------------------- render
def setup_render():
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "OPTIX"
        prefs.get_devices()
        for d in prefs.devices:
            d.use = d.type != "CPU"
        sc.cycles.device = "GPU"
    except Exception as e:  # noqa
        print("GPU setup failed, CPU render:", e)
    sc.cycles.samples = 24 if QUICK else 96
    sc.cycles.use_denoising = True
    sc.render.resolution_x = 1920
    sc.render.resolution_y = 1080
    sc.render.film_transparent = False
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast" if False else "None"
    w = bpy.data.worlds.new("Sky")
    sc.world = w
    try:
        if w.node_tree is None:
            w.use_nodes = True
    except AttributeError:
        pass
    bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs["Color"].default_value = (0.55, 0.68, 0.85, 1)
    bg.inputs["Strength"].default_value = 0.9
    sun = bpy.data.lights.new("Sun", "SUN")
    sun.energy = 4.0
    sun.angle = math.radians(1.0)
    so = bpy.data.objects.new("Sun", sun)
    so.rotation_euler = (math.radians(50), math.radians(10), math.radians(-35))
    sc.collection.objects.link(so)


def camera_shot(name, loc, target, lens=35.0, clip_end=20000.0):
    cam = bpy.data.cameras.new("CAM_" + name)
    cam.lens = lens
    cam.clip_end = clip_end
    cam.clip_start = 0.5
    ob = bpy.data.objects.new("CAM_" + name, cam)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    d = Vector(target) - Vector(loc)
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    return ob


def render_shots(shots):
    os.makedirs(RENDER_DIR, exist_ok=True)
    sc = bpy.context.scene
    out = []
    for name, cam in shots:
        sc.camera = cam
        path = os.path.join(RENDER_DIR, name + ".png")
        sc.render.filepath = path
        bpy.ops.render.render(write_still=True)
        out.append(path)
        print("rendered", path)
    return out


def setup_viewports():
    """Long clip range, material colours in Solid mode, view framed on the start station."""
    from mathutils import Euler
    for scr in bpy.data.screens:
        for area in scr.areas:
            if area.type != "VIEW_3D":
                continue
            for sp in area.spaces:
                if sp.type != "VIEW_3D":
                    continue
                sp.clip_start = 0.1
                sp.clip_end = 30000.0
                sp.shading.type = "MATERIAL"
                sp.shading.color_type = "MATERIAL"
                r3d = sp.region_3d
                r3d.view_perspective = "PERSP"
                r3d.view_location = (300.0, 0.0, 20.0)
                r3d.view_distance = 900.0
                r3d.view_rotation = Euler((math.radians(62), 0, math.radians(-35))).to_quaternion()


def parts_preview(meshes, extra=()):
    """Self-review only (--parts key,key,... --parts-out <dir>): each named module alone on a grey
    floor, two EEVEE views, no terrain and no assembly. Takes seconds, so small parts can be judged
    without building the mountain."""
    keys = [k for k in _arg("--parts", "").split(",") if k]
    out = _arg("--parts-out", os.path.join(RENDER_DIR, "parts"))
    os.makedirs(out, exist_ok=True)
    setup_render()
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.render.resolution_x, sc.render.resolution_y = 1100, 760
    sc.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.35
    c = coll("Parts")
    pool = dict(meshes)
    pool.update(extra)
    if any(k.startswith("af_") for k in keys):        # airfield buildings, built without a site
        from types import SimpleNamespace
        import airfield
        af = object.__new__(airfield.Airfield)
        af.B = SimpleNamespace(**globals())
        af.make_materials()
        pool.update(af_hangar=af.build_hangar(), af_terminal=af.build_terminal(), af_tower=af.build_tower(),
                    af_fire=af.build_fire_station(), af_fuel=af.build_fuel_farm())
        for nm, fn in (("af_windsock", lambda m: details.windsock(m, (0, 0, 0))), ("af_gatehouse", lambda m: details.gatehouse(m, (0, 0, 0)))):
            m = MB()
            fn(m)
            pool[nm] = m.mesh("PART_" + nm)
    for k in keys:
        if k.startswith("stair"):
            pool[k] = stair_mesh(float(k[5:] or 20))
        if k not in pool:
            print("parts: no module", k, "- have", sorted(pool))
            continue
        me = pool[k]
        ob = place(me, "PART_" + k, c)
        co = [v.co for v in me.vertices]
        lo = Vector([min(c[i] for c in co) for i in range(3)])
        hi = Vector([max(c[i] for c in co) for i in range(3)])
        ctr, size = (lo + hi) / 2, max((hi - lo).length, 2.0)
        fmb = MB()
        fmb.box(-300, 300, -300, 300, lo.z - 0.2, lo.z - 0.01, "concrete_dark")
        fz = place(fmb.mesh("PartsFloor"), "floor_" + k, c)
        views = [("a", Vector((-0.75, -1.0, 0.55)), ctr, size * 1.15), ("b", Vector((0.9, 0.8, 0.4)), ctr, size * 1.15)]
        if hi.z - lo.z > 2.0 * max(hi.x - lo.x, hi.y - lo.y):      # a mast: a third view of its head
            top = Vector((ctr.x, ctr.y, hi.z - 1.5))
            views.append(("c", Vector((-0.6, -1.0, 0.25)), top, max(hi.x - lo.x, hi.y - lo.y, 1.5) * 2.2))
        for tag, d, tgt, dist in views:
            cam = camera_shot(f"{k}_{tag}", tuple(tgt + d.normalized() * dist), tuple(tgt), 40.0)
            sc.camera = cam
            sc.render.filepath = os.path.join(out, f"{k}_{tag}.png")
            bpy.ops.render.render(write_still=True)
            print("rendered", sc.render.filepath, "faces", len(me.polygons))
        ob.hide_render = True
        fz.hide_render = True


# ---------------------------------------------------------------- main
def site_file(kind):
    """data/sites/<kind>_<site>[_<name>].json: files that belong to one built variant."""
    return os.path.normpath(os.path.join(HERE, "..", "data", "sites", f"{kind}_{SITE_KEY}{('_' + OUT_SUFFIX) if OUT_SUFFIX else ''}.json"))


def write_layout(asm, af):
    """Where the build put things, for tools that plan round them (tools/road_fit.py). Track frame:
    X along the track heading, Y to its left, heights above the station datum z0 (metres above sea
    level); start_e / start_n are the frame origin in the DEM's east / north metres."""
    T = SITE_T
    lay = dict(site=SITE_KEY, fit_file=FIT_FILE, z0=T.z0, start_e=T.sx, start_n=T.sy, heading_deg=T.fit["heading_deg"],
               station=dict(rect=list(STATION_PLATFORM), level=-FOUND_DEPTH),
               platforms={k: dict(rect=list(r), level=lv) for k, (r, lv) in asm.platforms.items() if k not in ("Station", "Marshalling", "MarshallingNorth")},
               track=dict(x_end=float(PROF.X[-1])))
    if MARSHAL:
        # the link road enters the manoeuvring deck, not the station deck: anywhere along its south edge
        lay["station"]["gate_rect"] = list(MARSHAL)
        lay["station"]["gate_x"] = [MARSHAL[0] + 35.0, MARSHAL[1] - 35.0]
        lay["station"]["gate_side"] = MARSHAL_SIDE      # which edge of gate_rect the road crosses
    if af is not None:
        lay["airfield"] = dict(Xc=af.Xc, Yc=af.Yc, uX=af.uX, uY=af.uY, L=af.L, strip_half=150.0, form=af.form, crown=af.crown,
                               s=[float(v) for v in af.s], z=[float(v) for v in af.z], bay_kind=list(af.kinds),
                               apron=dict(rect=list(af.apron_rect), level=af.alevel, side=af.sd, u_taxi=af.uc))
    json.dump(lay, open(site_file("layout"), "w"), indent=1)


def main():
    global PROF
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    make_materials()
    details.init(globals())
    global SITE_T
    PROF = Profile()
    if ALIGNED:
        fit = json.load(open(os.path.join(HERE, "..", "data", "sites", FIT_FILE)))[SITE_KEY][0]
        PROF = AlignedProfile(fit)
    if SITE_KEY != "designed":
        SITE_T = SiteTerrain(SITE_KEY, RELEASE_DEG, aligned=ALIGNED)
        if ALIGNED:
            global STATION_PLATFORM
            STATION_PLATFORM = fit_platform(STATION_PLATFORM, -FOUND_DEPTH, STATION_PLATFORM_MIN)
            print("station platform:", tuple(round(v) for v in STATION_PLATFORM))
            global MARSHAL
            if "--no-marshal" not in ARGS and MARSHAL_SIDE == "north":
                y0 = STATION_PLATFORM[3]
                MARSHAL = fit_platform((MARSHAL_NORTH[0], MARSHAL_NORTH[1], y0, MARSHAL_NORTH[3]), -FOUND_DEPTH,
                                       (MARSHAL_NORTH_MIN[0], MARSHAL_NORTH_MIN[1], y0, MARSHAL_NORTH_MIN[3]))
                print("manoeuvring deck (north):", tuple(round(v) for v in MARSHAL))
            elif "--no-marshal" not in ARGS:
                y1 = STATION_PLATFORM[2]
                MARSHAL = fit_platform(MARSHAL_PLATFORM[:3] + (y1,), -FOUND_DEPTH, MARSHAL_PLATFORM_MIN[:3] + (y1,))
                print("manoeuvring deck:", tuple(round(v) for v in MARSHAL))
                global MARSHAL_N
                if MARSHAL[0] < STATION_PLATFORM[0] - 20.0:
                    rn = (MARSHAL[0], STATION_PLATFORM[0], y1, MARSHAL_NORTH_Y)
                    MARSHAL_N = fit_platform(rn, -FOUND_DEPTH, rn)
                    print("manoeuvring deck, north block:", tuple(round(v) for v in MARSHAL_N))
            global ROAD
            if LINK_ROAD and AIRFIELD and os.path.exists(site_file("road")):
                ROAD = json.load(open(site_file("road")))[SITE_KEY][0]
                if [round(v, 1) for v in ROAD["station_rect"]] != [round(v, 1) for v in (MARSHAL or STATION_PLATFORM)]:
                    print("WARNING: the road file was fitted to a different station platform; run tools/road_fit.py again. Road left out.")
                    ROAD = None
        f = SITE_T.fit
        lat, lon = SITE_T.to_latlon(0.0, 0.0)
        rlat, rlon = SITE_T.to_latlon(PROF.release[1], 0.0)
        print(f"site {SITE_T.name}: station {lat:.5f}, {lon:.5f} at {SITE_T.z0 - FOUND_DEPTH:.0f} m, heading {f['heading_deg']:.1f} deg, "
              f"release {rlat:.5f}, {rlon:.5f} at {SITE_T.z0 + PROF.release[2]:.0f} m")
    r = PROF.release
    print(f"release: s={r[0]:.0f} m, x={r[1]:.0f} m, z={r[2]:.0f} m, {math.degrees(r[3]):.1f} deg, {r[4]:.0f} m/s")
    print(f"carrier stops: s={PROF.stop[0]:.0f} m (decelerator {PROF.stop[0]-r[0]:.0f} m), "
          f"x={PROF.stop[1]:.0f} m, z={PROF.stop[2]:.0f} m (+{PROF.stop[2]-r[2]:.0f} m above release)")

    root = coll("LaunchCatapult")
    lib = coll("MOD_Library", root)
    meshes = dict(
        unit=build_trough_unit(), found=build_atgrade_foundation(), anchor=build_anchor_block(),
        trench=build_cable_trench(), conc_girder=build_concrete_girder(), steel_girder=build_steel_box_girder(),
        truss_main=build_deck_truss(TRUSS_SPAN, 6, "MOD_DeckTruss_37m2"),
        truss_tower=build_deck_truss(TOWER_BAY, 2, "MOD_TowerTruss_12m4"),
        carrier=build_carrier(), hall=build_integration_hall(), bay=build_fuelling_bay(),
        farm=build_propellant_farm(), power=build_power_plant(), smes=build_smes_ring(),
        control=build_control_centre(), substation=build_substation(), cabinet=build_switch_cabinet(),
        track_end=build_track_end(), yard_buffer=build_yard_buffer(), flood_mast=build_flood_mast(), light_pole=build_light_pole(), portal_up=build_tunnel_portal(1), portal_down=build_tunnel_portal(-1),
    )
    # library copies (hidden) so every module exists as a named object at the origin
    for k, me in meshes.items():
        ob = place(me, me.name, lib)
        ob.hide_render = True
        ob.hide_viewport = True

    if "--parts" in ARGS:
        parts_preview(meshes)
        return
    asm = Assembly(coll("Assembled_Mountain", root))
    if SITE_T is not None:
        build_site_terrain(asm.c_terrain)
    else:
        build_designed_terrain(asm.c_terrain)
    asm.build(meshes)
    asm.station(meshes)
    af = None
    if ALIGNED and AIRFIELD and os.path.exists(os.path.join(HERE, "..", "data", "sites", f"airfield_{SITE_KEY}.json")):
        sys.path.insert(0, HERE)
        import airfield
        af = airfield.build(globals(), asm, meshes)
    rd = None
    if af is not None and ROAD is not None:
        import road
        rd = road.build(globals(), asm, meshes, af)
    if ALIGNED and SITE_T is not None:
        write_layout(asm, af)
    print("assembly:", asm.stats)
    if SITE_T is not None:
        info = bpy.data.objects.new("SiteInfo", None)
        asm.root.objects.link(info)
        lat, lon = SITE_T.to_latlon(0.0, 0.0)
        rlat, rlon = SITE_T.to_latlon(PROF.release[1], 0.0)
        info["site"] = SITE_T.name
        info["station_lat_lon"] = f"{lat:.5f}, {lon:.5f}"
        info["release_lat_lon"] = f"{rlat:.5f}, {rlon:.5f}"
        info["heading_deg"] = SITE_T.fit["heading_deg"]
        info["station_elev_m"] = round(SITE_T.z0 - FOUND_DEPTH)
        info["release_elev_m"] = round(SITE_T.z0 + PROF.release[2])
        info["release_deg"] = round(math.degrees(PROF.release[3]), 1)
        info["alignment"] = "terrain-following, no cuts" if ALIGNED else "fixed profile with cuttings and tunnels"
        info["fit_file"] = FIT_FILE
        info["exit_speed_mps"] = round(PROF.release[4], 1)
        info["z_zero_is_elev_m"] = round(SITE_T.z0, 1)
        info["elevation_data"] = "Copernicus GLO-30 DEM (c) DLR/Airbus, ESA/EU"
        info["tunnels_chainage_m"] = str([(round(a or 0), round(b)) for a, b in asm.tunnels])
    kinds = {}
    for s0, t in asm.bays:
        kinds[t] = kinds.get(t, 0) + 1
    print("bays:", kinds)

    kit = build_kit(meshes, root)
    setup_render()

    # cameras
    rel = Vector((PROF.release[1], 0, PROF.release[2]))
    shots = []
    shots.append(("01_overview_mountain", camera_shot("overview", (1500, -5200, 2100), (2300, 0, 900), 30)))
    shots.append(("02_start_station", camera_shot("station", (260, -330, 170), (-10, -40, 0), 30)))
    rv = PROF.at(1300)
    shots.append(("03_ravine_trestle", camera_shot("ravine", (rv[0] - 120, -230, rv[1] - 20), (rv[0] + 10, 0, rv[1] - 40), 28)))
    gv = PROF.at(1960)
    shots.append(("04_gully_steel_girders", camera_shot("gully", (gv[0] - 40, -150, gv[1] + 5), (gv[0] + 20, 0, gv[1] - 10), 30)))
    uv = PROF.at(4300)
    shots.append(("05_upper_ramp_45deg", camera_shot("upper", (uv[0] - 30, -70, uv[1] + 25), (uv[0] + 60, 0, uv[1] + 50), 28)))
    mv = PROF.at(3350)
    shots.append(("06_carrier_mid_run", camera_shot("midrun", (mv[0] - 60, -45, mv[1] - 10), (mv[0] + 10, 0, mv[1] + 8), 35)))
    ev = PROF.stop
    shots.append(("07_release_and_decelerator", camera_shot("decel", (r[1] + 300, -900, r[2] + 250), (r[1] + 550, 0, r[2] + 300), 35)))
    shots.append(("08_kit_modules", camera_shot("kit", (220, KIT_Y - 330, 130), (220, KIT_Y, 8), 30)))
    shots.append(("09_kit_bridge_closeup", camera_shot("kitbridge", (250, KIT_Y - 95, 35), (275, KIT_Y, 18), 30)))

    if ALIGNED and ("--check" in ARGS or "--check-af" in ARGS or "--check-road" in ARGS):
        # close-ups for self-review only: EEVEE, small, few samples (the GPU is shared)
        def near(kind, min_deg, min_s=300.0):
            for s0, t in asm.bays:
                pt, tht = asm.frame(s0)
                if t == kind and math.degrees(tht) >= min_deg and s0 > min_s:
                    return pt
            return None
        shots = []

        def shot(nm, cam, tgt, lens):
            cam = Vector(cam)
            cam.z = max(cam.z, ground(cam.x, cam.y) + 6.0)
            shots.append((nm, camera_shot(nm, tuple(cam), tuple(tgt), lens)))
        for nm, kind, deg, off, tgt, lens in (("c1_pier_on_slope", "steel_girder", 8, (-28, -40, -2), (6, 0, -6), 35),
                                               ("c2_embankment", "embankment", 5, (-30, -34, 9), (10, 0, -1), 30),
                                               ("c3_trestle", "trestle_a", 5, (-70, -150, -10), (15, 0, -30), 30),
                                               ("c6_truss_node", "trestle_a", 5, (-4, -17, -1), (10, 0, -4), 35),
                                               ("c7_tower_base", "trestle_a", 5, (-22, -30, -40), (4, 0, -44), 30)):
            pt = near(kind, deg)
            if pt is not None:
                shot(nm, pt + Vector(off), pt + Vector(tgt), lens)
        shot("c4_apron", (170, -150, 75), (30, 20, 0), 28)
        shot("c5_station_wall", (-260, 230, -10), (-110, 60, -22), 30)
        shot("c8_apron_close", (75, -42, 14), (40, 0, 3), 30)
        pe, _ = asm.frame(PROF.length - 32.0)
        shot("c9_track_end", (pe.x - 60, -70, pe.z + 30), (pe.x + 15, 0, pe.z + 3), 30)
        gzk = -FOUND_DEPTH
        shots.append(("c11_pier_ladder", camera_shot("c11", (180 - 17, KIT_Y - 26, gzk + 21), (180.5, KIT_Y - 3.5, gzk + 17.5), 35)))
        shots.append(("c12_pier_door", camera_shot("c12", (180 - 5, KIT_Y - 15, gzk + 2.4), (180, KIT_Y - 5.5, gzk + 2.0), 35)))
        shots.append(("c13_carrier_deck", camera_shot("c13", (330 + 6 * UNIT_L - 34, KIT_Y - 24, 11), (330 + 6 * UNIT_L, KIT_Y, 2.5), 35)))
        shot("c14_manoeuvring_deck", (-470, -330, 130), (-160, -40, -5), 30)
        shot("c15_manoeuvring_deck_north", (-420, 240, 60), (-190, -20, -20), 30)
        if "--check-af" in ARGS:
            shots = []
        p0, _ = asm.frame(-100.0)
        shot("c10_yard_buffer", (p0.x + 22, -26, p0.z + 12), (p0.x - 4, 0, p0.z + 2), 30)
        if af is not None:
            for nm, cam, tgt, lens in af.check_shots():
                shot(nm, cam, tgt, lens)
        if "--check-road" in ARGS:
            shots = []
        if rd is not None:
            for nm, cam, tgt, lens in rd.check_shots():
                shot(nm, cam, tgt, lens)
        sc = bpy.context.scene
        for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
            try:
                sc.render.engine = eng
                break
            except TypeError:
                pass
        try:
            sc.eevee.taa_render_samples = 16
        except AttributeError:
            pass
        sc.render.resolution_x, sc.render.resolution_y = 1280, 720
        render_shots(shots)
    setup_viewports()
    out_blend = os.path.join(HERE, f"LaunchCatapult_{SITE_KEY}{'_fixed' if FIXED else ''}{('_' + OUT_SUFFIX) if OUT_SUFFIX else ''}.blend")
    bpy.ops.wm.save_as_mainfile(filepath=out_blend)
    bpy.ops.file.make_paths_relative()
    bpy.ops.wm.save_mainfile()
    if ALIGNED and "--export" in ARGS:
        export_ksa(asm)
    print("saved", os.path.basename(out_blend))
    if DO_RENDER:
        render_shots(shots)


main()
