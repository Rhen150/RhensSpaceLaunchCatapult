"""
The Cape airfield: the whole model, built from data/sites/layout_cape_c.json on the game's own ground.

    blender --background --factory-startup -t 2 --python blender/cape_airfield.py -- [--out FILE.blend] [--dump DIR]
                                                                                      [--shots DIR] [--lite]

--dump DIR writes DIR/model.npz (every triangle but the ground's, with its normal, its texture coordinates and
its material) and DIR/model.json (collision boxes, launch sites, tree clearing, lights) for
tools/make_cape_mod.py, which puts it in the game. --lite leaves the light fixtures and signs out.

Owner, 2026-12-05, of the block-out placed in the game: "the runway placeholder looks good. work until the model
is on parity with the existing runway in kilamjaro in terms of quality (not in terms of features per se)."
docs/CAPE_AIRFIELD.md has the rest of what was asked and how the site and layout were chosen;
tools/cape_airfield_fit.py makes the layout file (run it first after changing anything there).

What "parity" was taken to mean, from docs/MODULE_PHASES.md's five phases for the Kilimanjaro airfield:

  1. Fit: the layout file. Nothing here moves a centre line or changes a fitted height by more than the few
     centimetres the weld needs (cape_surface.py).
  2. Surface: one welded pavement (blender/cape_surface.py) in the Kilimanjaro facility's own materials, and paint
     to ICAO Annex 14 Volume I section 5.2 as on the Kilimanjaro runway (airfield.py markings(), same sizes),
     plus what three runways and a net of taxiways add: L and R on the parallel pair, taxiway centre lines that
     run on to the runway's centre line, a runway-holding position wherever a taxiway comes within 90 m of a
     runway's centre line.
  3. Structure: earth banks round the whole pavement; the Kilimanjaro hangar itself, eight times
     (airfield.py build_hangar(), called as it is); an airship hangar modelled to the same level (ribbed
     parabolic shell, clamshell doors at each end drawn open, annexes); a mooring mast and the
     ring track round it.
  4. Fittings: the Kilimanjaro runway's light fixtures and signs (airfield.py elevated(), inset(), sign(),
     guard_light(), copied here because they are written in that runway's own frame), laid out by the same
     rules on all three runways, and blue edge and green centre line lights on every taxiway.
  5. Game-ready: collision boxes fitted to the drawn pavement, boxes for every building, launch sites, tree
     clearing. tools/make_cape_mod.py cuts it into the game's pieces.

Not here, on purpose (features, not quality): the approach lights, a working PAPI (the units are modelled, their
lenses dark), lights that shine at night (src/LaunchCatapult/Lights.cs reads a file this does not write yet),
arrestor beds, a control tower, a fire station, fuel.

It borrows from build_concept.py without importing it (that file runs its whole build on import): the mesh
builder MB, the material makers and the materials themselves are taken out of its source by name. So a material
called "concrete" here is the very one the Kilimanjaro facility uses, and its game material already exists.

Frame: X east along the first runway from its centre, Y north from its centre line, Z metres above the game's
sea level. One Blender unit is a metre.
"""
import ast
import ctypes
import json
import math
import os
import sys
from types import SimpleNamespace

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(sys._getframe().f_code.co_filename))
ROOT = os.path.normpath(os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, HERE)
import cape_airfield_fit as F  # noqa: E402
import cape_surface as S  # noqa: E402
import details  # noqa: E402
import airfield as KA  # noqa: E402   the Kilimanjaro airfield: its hangar

ARGS = globals().get("ARGS", sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
FITTINGS = "--lite" not in ARGS

try:        # the owner may be in a game: this build asks for nothing it is not given
    ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x40)
except Exception:
    pass


def arg(name, default):
    return ARGS[ARGS.index(name) + 1] if name in ARGS else default


# ---------------------------------------------------------------- borrowed from build_concept.py
BC = dict(bpy=bpy, bmesh=bmesh, math=math, os=os, np=np, Vector=Vector, Matrix=Matrix, MAT={}, MATINFO={}, HERE=HERE,
          TEX_DIR=os.path.normpath(os.path.join(ROOT, "assets", "textures", "cc0")),
          WIDE=json.load(open(os.path.join(ROOT, "assets", "textures", "wide.json"))) if os.path.exists(os.path.join(ROOT, "assets", "textures", "wide.json")) else {})


def borrow(names):
    path = os.path.join(HERE, "build_concept.py")
    tree = ast.parse(open(path, encoding="utf-8").read())
    body = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name in names]
    missing = set(names) - {n.name for n in body}
    if missing:
        raise SystemExit(f"cape_airfield: build_concept.py no longer has {sorted(missing)}")
    exec(compile(ast.Module(body=body, type_ignores=[]), path, "exec"), BC)


borrow(["material", "_image", "_nodes", "tex_material", "terrain_tex_material", "make_materials", "MB", "ladder", "fence", "coll", "place"])
MAT, MATINFO, MB = BC["MAT"], BC["MATINFO"], BC["MB"]

HOLD = 90.0             # runway-holding position from the runway's centre line: a code 4 precision runway under 700 m (ICAO Table 3-2)
AIM, TDZ_GAUGE = KA.AIM, KA.TDZ_GAUGE
RW_HALF = 30.0
PAINT = 0.03            # paint stands this far over the pavement, as on the Kilimanjaro runway
PIECE = 7.5             # and is laid in pieces no longer than this, each corner on the drawn surface
HANGAR = dict(W2=60.0, D=85.0, H=30.0, DH=24.0, DW=50.0, LEAF=114.0)       # build_hangar's own sizes; LEAF: where the parked door leaves end
AIRSHIP = dict(w=55.0, h=65.0, bay=15.0, seg=24)
DOOR = dict(gap=0.0, nest=1.6, skin=0.5, show=1.5, top=0.07)      # the airship hangar's clamshell doors: Cape.doors()
SEG = dict(KA.SEG7, **{"L": "fed", "H": "fegbc", "R": "afbge", " ": ""})   # R has a leg as well: glyph()


def materials():
    BC["make_materials"]()
    t, m = BC["tex_material"], BC["material"]
    MAT.update(                                     # airfield.py make_materials(), the ones used here
        runway=t("M_RunwayAsphalt", "Asphalt012", 5.0, gain=0.7),
        paint_white=m("M_PaintWhite", (0.86, 0.86, 0.83), 0.6),
        paint_yellow=m("M_PaintYellow", (0.85, 0.62, 0.04), 0.6),
        light_green=m("M_LightGreen", (0.05, 0.8, 0.2), 0.4, emission=(0.05, 1.0, 0.25)),
        light_yellow=m("M_LightYellow", (0.9, 0.7, 0.05), 0.4, emission=(1.0, 0.75, 0.05)),
        sign_red=m("M_SignRed", (0.6, 0.04, 0.03), 0.5),
        light_blue=m("M_LightBlue", (0.05, 0.15, 0.9), 0.4, emission=(0.05, 0.2, 1.0)),
        wigwag_a=m("M_GuardLightA", (0.9, 0.7, 0.05), 0.4, emission=(1.0, 0.75, 0.05)),
        wigwag_b=m("M_GuardLightB", (0.9, 0.7, 0.05), 0.4, emission=(1.0, 0.75, 0.05)),
        sea=m("M_CapeSea", (0.06, 0.16, 0.30), 0.3),
    )
    details.init(BC)


def raw_mesh(name, verts, faces, slots, keys, uvs=None):
    """A mesh with its faces as given (no normals recalculated), a material slot per face, and MB.mesh's
    texture coordinates: box projection in metres. With uvs, a texture coordinate per vertex in its place."""
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(map(float, v)) for v in verts], [], [tuple(map(int, f)) for f in faces])
    for k in keys:
        me.materials.append(MAT[k])
    me.polygons.foreach_set("material_index", np.asarray(slots, np.int32))
    me.update()
    uv = me.uv_layers.new(name="UVMap")
    co = np.array([v.co[:] for v in me.vertices])
    for p in me.polygons:
        if uvs is not None:
            for li in p.loop_indices:
                uv.data[li].uv = uvs[me.loops[li].vertex_index]
            continue
        n = p.normal
        ax = max(range(3), key=lambda k: abs(n[k]))
        for li in p.loop_indices:
            c = co[me.loops[li].vertex_index]
            uv.data[li].uv = (c[0], c[1]) if ax == 2 else ((c[1], c[2]) if ax == 0 else (c[0], c[2]))
    return me


class Runway:
    def __init__(self, strip, name):
        self.strip, self.name = strip, name
        self.O = strip.P[0].copy()
        d = strip.P[-1] - strip.P[0]
        self.L = float(np.linalg.norm(d))
        self.u = d / self.L
        self.v = np.array([-self.u[1], self.u[0]])
        self.des = name.split("/")                  # the one read rolling out from the start of the line, then the other
        self.white = []                             # white paint, (u0, u1, v0, v1): yellow lines stop at it

    def pt(self, u, v):
        return self.O + self.u * u + self.v * v

    def uv(self, p):
        r = np.asarray(p, float) - self.O
        return r @ self.u, r @ self.v


class Cape:
    def __init__(self):
        self.g = F.Ground()
        self.o = o = json.load(open(os.path.join(ROOT, "data", "sites", "layout_cape_c.json"), encoding="utf-8"))
        self.root = BC["coll"]("CapeAirfield_C")
        self.stats, self.boxes, self.lights = {}, [], []
        strips = [S.Strip(r["name"], "runway", r["pts"], r["width_m"] / 2 + S.SHOULDER) for r in o["runways"]]
        strips += [S.Strip(t["name"], "taxiway", t["pts"], t.get("half_m", t["width_m"] / 2)) for t in o["taxiways"]]
        ta = np.array(next(t for t in o["taxiways"] if t["name"] == "Taxiway_A")["pts"])
        ta = ta[np.abs(ta[:, 1] - F.A_Y) < 0.5]
        pads = []
        for h in o["hangars"]:
            pads.append(S.Pad(h["name"], h["rect"], h["floor_m"]))
            pads[-1].mat = "asphalt"
            # the door leaves park beside the opening, past the floor's edge: a strip of slab under their rail
            pads.append(S.Pad(h["name"] + "_DoorRail", [h["x"] - HANGAR["LEAF"] - 4.0, h["x"] + HANGAR["LEAF"] + 4.0, h["door_y"] - 3.0, h["door_y"] + 4.0], h["floor_m"]))
            pads[-1].mat = "asphalt"
        pads += [S.Pad(f"Arming_{k + 1}", a["rect"], lambda x, y: np.interp(x, ta[:, 0], ta[:, 2])) for k, a in enumerate(o["arming_pads"])]
        a = o["airship_hangar"]
        self.ax, self.ay1, self.az, self.aL = a["x"], a["door_y"], a["floor_m"], a["length_m"]
        self.ay0 = self.ay1 - self.aL
        pads.append(S.Pad("Airship", [self.ax - 65.0, self.ax + 65.0, self.ay0, self.ay1], self.az))
        # the clamshell doors swing over a half circle of floor outside each end (airship(), doors())
        # A disc and not a rectangle: off the south-west corner of a rectangle the ground stands over the floor.
        swing = AIRSHIP["w"] + 3.0
        pads.append(S.Round("Airship_DoorsNorth", self.ax, self.ay1 + DOOR["gap"], swing, self.az))
        pads.append(S.Round("Airship_DoorsSouth", self.ax, self.ay0 - DOOR["gap"], swing, self.az))
        # and the two taxiways that leave the doors stay at the floor's height across it, then ease back to their
        # own (the fit lets them fall from the door sill: 23 cm across the swing)
        for t in strips:
            if t.name in ("Link_Airship", "Link_Mooring"):
                t.zc[:] = self.az + (t.zc - self.az) * S.smooth((t.s - (swing + 6.0)) / 90.0)
        strips.append(self.ring(next(t for t in strips if t.name == "Link_Mooring")))
        self.surf = S.Surface(strips, pads, lambda x, y: self.g.at(x, y))
        self.runways = [Runway(s, s.name) for s in strips if s.kind == "runway"]
        self.taxi = [s for s in strips if s.kind == "taxiway" and s.name != "Mooring_Ring"]
        self.paint, self.lamps, self.signs = MB(), MB(), MB()

    def ring(self, link):
        """The mooring-out circle's track as one more strip of the pavement, so it is welded to the taxiway that
        crosses it: 10 m wide, following the natural ground round the circle, 35 cm or more over it everywhere
        across its width (the highest ground within 20 m along, then averaged over the same 20 m), and at the
        taxiway's own height where that crosses."""
        mx, my, mr = F.MOORING
        n = 192
        t = np.arange(n) * 2 * math.pi / n
        need = np.max([self.g.at(mx + r * np.cos(t), my + r * np.sin(t)) for r in (mr - 5.0, mr, mr + 5.0)], axis=0) + 0.35
        top = np.max([np.roll(need, k) for k in range(-2, 3)], axis=0)
        z = np.mean([np.roll(top, k) for k in range(-2, 3)], axis=0)
        # where the taxiway to the mast crosses, the ring comes to the taxiway's height (it was 0.3 m under it)
        _al, _lat, zl, _half, dist, before, after = link.near(np.column_stack([mx + mr * np.cos(t), my + mr * np.sin(t)]))
        f = S.smooth((95.0 - dist) / 80.0) * ((before > 0) & (after < 0))
        z = z + f * (zl - z)
        k = np.arange(n + 1) % n                       # once round, the last point on the first
        return S.Strip("Mooring_Ring", "taxiway", np.column_stack([mx + mr * np.cos(t[k]), my + mr * np.sin(t[k]), z[k]]).tolist(), 5.0, closed=True)

    # ------------------------------------------------------------ small helpers
    def sub(self, name):
        return BC["coll"]("Cape_" + name, self.root)

    def put(self, me, name, into, loc=(0, 0, 0), yaw=0.0):
        ob = bpy.data.objects.new(name, me)
        ob.location, ob.rotation_euler = loc, (0.0, 0.0, yaw)
        self.sub(into).objects.link(ob)
        return ob

    def count(self, k, n=1):
        self.stats[k] = self.stats.get(k, 0) + n

    def z(self, x, y):
        h = self.surf.z(x, y)
        return float(self.surf.field(np.array([[x, y]]))[0]) if h is None else h

    def box(self, c, a, r, length, width, thick, kind):
        """A collision box: c the middle of its top face, a and r the horizontal-ish axes of that face."""
        a, r = (np.append(np.asarray(v, float), 0.0) if len(v) == 2 else np.asarray(v, float) for v in (a, r))
        a = a / np.linalg.norm(a)
        n = np.cross(r, a)
        n /= np.linalg.norm(n)
        r = np.cross(a, n)
        if kind != "shell" and n[2] < 0.5:
            raise SystemExit(f"cape_airfield: the {kind} box at {c} faces {n}, not up")
        self.boxes.append(dict(c=[float(v) for v in c], a=a.tolist(), r=r.tolist(), n=n.tolist(), length=float(length), width=float(width),
                               thick=float(thick), kind=kind))

    # ------------------------------------------------------------ ground, pavement, banks
    def terrain(self):
        xs, ys = np.arange(-3600.0, 3601.0, 30.0), np.arange(-2400.0, 2701.0, 30.0)
        gx, gy = np.meshgrid(xs, ys)
        gz = self.g.at(gx, gy)
        n, m = gz.shape
        verts = np.column_stack([gx.ravel(), gy.ravel(), gz.ravel()])
        faces = [(i * m + j, i * m + j + 1, (i + 1) * m + j + 1, (i + 1) * m + j) for i in range(n - 1) for j in range(m - 1)]
        me = raw_mesh("Cape_Ground", verts, faces, np.zeros(len(faces)), ["terrain"])
        me.polygons.foreach_set("use_smooth", np.ones(len(faces), bool))
        self.put(me, "Cape_Ground", "Ground")
        me = raw_mesh("Cape_Sea", [(xs[0], ys[0], 0), (xs[-1], ys[0], 0), (xs[-1], ys[-1], 0), (xs[0], ys[-1], 0)], [(0, 1, 2, 3)], [0], ["sea"])
        self.put(me, "Cape_Sea", "Ground")

    def paving(self):
        s = self.surf
        slot = np.array([0, 1, 1, 2])[s.cls]            # floor: concrete; taxiway and runway shoulder: asphalt; runway: the darker asphalt
        # The hangars' aprons are asphalt, as the Kilimanjaro apron is (seen side by side in a textured render,
        # 2026-12-05: the concrete read as a white sheet beside it). Inside, each hangar has its own floor slab.
        dark = np.array([getattr(q, "mat", "") == "asphalt" for q in s.parts])
        slot[(s.cls == 0) & dark[np.maximum(s.part, 0)] & (s.part >= 0)] = 1
        self.put(raw_mesh("Cape_Pavement", s.V, s.T, slot, ["concrete", "asphalt", "runway"]), "Cape_Pavement", "Pavement")
        bv, bq, far = s.banks()
        bt = [t for a, ta, tb, b in bq for t in ((a, ta, tb), (a, tb, b))]         # triangles: a bank's quad is twisted wherever the edge turns
        # Concrete, not turf. Owner, 2026-12-05: "for the earth enbankments unless we can do proper terrain blending
        # we should leave it as concrete". There is none to be had: the game's static-object shader has one texture
        # per material and no reach into the terrain's colours, so a turf bank is a strip of another green.
        self.put(raw_mesh("Cape_Banks", bv, bt, np.zeros(len(bt)), ["concrete"]), "Cape_Banks", "Pavement")
        V, T = s.V, s.T
        area = 0.5 * np.abs((V[T[:, 1], 0] - V[T[:, 0], 0]) * (V[T[:, 2], 1] - V[T[:, 0], 1]) - (V[T[:, 1], 1] - V[T[:, 0], 1]) * (V[T[:, 2], 0] - V[T[:, 0], 0]))
        self.stats["pavement m2"] = int(area.sum())
        self.stats["pavement triangles"] = len(T)
        self.stats["pavement over the ground, least m"] = round(float((V[:, 2] - self.g.at(V[:, 0], V[:, 1])).min()), 2)
        self.stats["bank, widest m"] = round(far, 1)
        self.stats["notches paved"] = f"{len(s.fillets)}, {sum(f['area'] for f in s.fillets):.0f} m2, longest {max((f['length'] for f in s.fillets), default=0):.0f} m"
        sl, ar = s.slopes()
        big = sl[ar > 20.0]
        real = sl[ar > 1.0]                             # the overlay's slivers (a vertex on another triangle's edge) have no slope to speak of
        self.stats["pavement slope %"] = (f"median {np.median(real) * 100:.2f}, 99th percentile {np.percentile(real, 99) * 100:.2f}, steepest over 20 m2 {big.max() * 100:.2f}; "
                                          f"{ar[(sl > 0.02) & (ar > 1.0)].sum():.0f} m2 over 2 %")
        k = int(np.argmax(np.where(ar > 20.0, sl, 0)))
        self.stats["pavement steepest at"] = [round(float(v), 1) for v in s.V[s.T[k]].mean(0)]
        for b in s.boxes():
            self.boxes.append(dict(b, thick=2.0))
        self.stats["pavement boxes"] = len(self.boxes)
        self.stats["pavement boxes, worst miss m"] = round(max(b["miss"] for b in self.boxes), 3)

    # ------------------------------------------------------------ paint
    def slab(self, corners, mat, lift=PAINT, base=None):
        """A piece of paint: plan corners in order, counter-clockwise, each on the drawn surface (or on `base`)."""
        c = np.asarray(corners, float)
        z = self.surf.zs(c) if base is None else np.full(len(c), base)
        self.paint.hexa([(x, y, zz + 0.004) for (x, y), zz in zip(c, z)] + [(x, y, zz + lift) for (x, y), zz in zip(c, z)], mat)
        self.count("paint pieces")

    def quad(self, pts, mat, lift=PAINT, base=None):
        """A painted quad of any shape (p0 -> p1 one side, p3 -> p2 the other), cut into pieces."""
        p = np.asarray(pts, float)
        if (p[1, 0] - p[0, 0]) * (p[3, 1] - p[0, 1]) - (p[1, 1] - p[0, 1]) * (p[3, 0] - p[0, 0]) < 0:
            p = p[[1, 0, 3, 2]]
        na = max(1, int(math.ceil(max(np.linalg.norm(p[1] - p[0]), np.linalg.norm(p[2] - p[3])) / PIECE)))
        nb = max(1, int(math.ceil(max(np.linalg.norm(p[3] - p[0]), np.linalg.norm(p[2] - p[1])) / PIECE)))

        def at(s, t):
            return (1 - s) * (1 - t) * p[0] + s * (1 - t) * p[1] + s * t * p[2] + (1 - s) * t * p[3]
        for i in range(na):
            for j in range(nb):
                self.slab([at(i / na, j / nb), at((i + 1) / na, j / nb), at((i + 1) / na, (j + 1) / nb), at(i / na, (j + 1) / nb)], mat, lift, base)

    def mark(self, rw, u0, u1, v0, v1, mat="paint_white"):
        u0, u1 = sorted((u0, u1))
        v0, v1 = sorted((v0, v1))
        self.quad([rw.pt(u0, v0), rw.pt(u1, v0), rw.pt(u1, v1), rw.pt(u0, v1)], mat)
        if mat == "paint_white":
            rw.white.append((u0, u1, v0, v1))

    def glyph(self, ch, to_plan, W=7.0, H=20.0, t=1.8, mat="paint_white", rw=None):
        """A character laid on the ground. to_plan(a, b) gives the plan point of glyph point a across, b up."""
        segs = dict(a=(0, W, H - t, H), g=(0, W, H / 2 - t / 2, H / 2 + t / 2), d=(0, W, 0, t), f=(0, t, H / 2, H),
                    b=(W - t, W, H / 2, H), e=(0, t, 0, H / 2), c=(W - t, W, 0, H / 2))
        quads = [[(a0, b0), (a1, b0), (a1, b1), (a0, b1)] for a0, a1, b0, b1 in (segs[k] for k in SEG[ch])]
        if ch == "R":
            quads.append([(W - 1.25 * t, 0.0), (W, 0.0), (0.45 * W + 1.25 * t, H / 2 - t / 2), (0.45 * W, H / 2 - t / 2)])
        for q in quads:
            self.quad([to_plan(a, b) for a, b in q], mat)
            if rw is not None and mat == "paint_white":
                uu, vv = zip(*(rw.uv(to_plan(a, b)) for a, b in q))
                rw.white.append((min(uu), max(uu), min(vv), max(vv)))

    def runway_paint(self, rw):
        """airfield.py markings(), on a runway whose thresholds are at its two ends (no arrestor beds: taxiways
        cross both ends). With a letter (5.2.2.2, parallel runways) the letter comes first and the number after it."""
        pitch = (27.0 - 1.8 - 1.7) / 7.0
        starts = []
        for t0, d, des in ((0.0, 1.0, rw.des[0]), (rw.L, -1.0, rw.des[1])):
            for k in range(8):
                for sg in (-1.0, 1.0):
                    self.mark(rw, t0 + d * 6.0, t0 + d * 36.0, sg * (1.8 + k * pitch), sg * (3.5 + k * pitch))
            at = 48.0
            if len(des) > 2:
                self.glyph(des[2], lambda a, b, at=at: rw.pt(t0 + d * (at + b), -d * (-3.5 + a)), rw=rw)
                at += 32.0
            for ch, a0 in ((des[0], -9.5), (des[1], 2.5)):
                self.glyph(ch, lambda a, b, at=at, a0=a0: rw.pt(t0 + d * (at + b), -d * (a0 + a)), rw=rw)
            starts.append(at + 20.0 + 12.0)
            for dist, n in ((150.0, 3), (300.0, 3), (450.0, 2), (600.0, 2), (750.0, 1), (900.0, 1)):
                if dist < AIM + 60.0 + 50.0 and dist + 22.5 > AIM - 50.0:
                    continue                # within 50 m of the aiming point marking (5.2.6.4)
                for sg in (-1.0, 1.0):
                    for k in range(n):
                        self.mark(rw, t0 + d * dist, t0 + d * (dist + 22.5), sg * (TDZ_GAUGE + k * 3.3), sg * (TDZ_GAUGE + 1.8 + k * 3.3))
            for sg in (-1.0, 1.0):
                self.mark(rw, t0 + d * AIM, t0 + d * (AIM + 60.0), sg * TDZ_GAUGE, sg * (TDZ_GAUGE + 10.0))
        u, end = starts[0], rw.L - starts[1]
        n = int((end - u + 20.0) // 50.0)
        u += ((end - u) - (n * 50.0 - 20.0)) / 2            # whole stripes, the same margin at both ends
        for k in range(n):
            self.mark(rw, u + k * 50.0, u + k * 50.0 + 30.0, -0.45, 0.45)
        for sg in (-1.0, 1.0):
            self.mark(rw, 0.0, rw.L, sg * 29.1, sg * 30.0)

    def on_white(self, p, margin=0.35):
        """Is a plan point on a runway's white paint, or on its centre line's own track?"""
        for rw in self.runways:
            u, v = rw.uv(p)
            if -1.0 < u < rw.L + 1.0 and abs(v) < 1.3:
                return True
            if -5.0 < u < rw.L + 5.0 and abs(v) < RW_HALF + 1.0:
                for u0, u1, v0, v1 in rw.white:
                    if u0 - margin < u < u1 + margin and v0 - margin < v < v1 + margin:
                        return True
        return False

    def line(self, pts, mat="paint_yellow", width=0.3, lift=PAINT, base=None, clip=True):
        """A painted line along plan points, in pieces; a piece on white runway paint is left out."""
        p = np.asarray(pts, float)
        tg = np.gradient(p, axis=0)
        tg /= np.linalg.norm(tg, axis=1)[:, None]
        nl = np.column_stack([-tg[:, 1], tg[:, 0]]) * (width / 2)
        for i in range(len(p) - 1):
            if clip and self.on_white((p[i] + p[i + 1]) / 2):
                continue
            self.slab([p[i] - nl[i], p[i + 1] - nl[i + 1], p[i + 1] + nl[i + 1], p[i] + nl[i]], mat, lift, base)

    def dense(self, s, step=PIECE):
        """A strip's centre line with a point every `step` or less, and the distance along at each."""
        out, ss = [], []
        for i in range(len(s.P) - 1):
            n = max(1, int(math.ceil(s.seg[i] / step)))
            for k in range(n):
                out.append(s.P[i] + (s.P[i + 1] - s.P[i]) * k / n)
                ss.append(s.s[i] + s.seg[i] * k / n)
        return np.array(out + [s.P[-1]]), np.array(ss + [s.s[-1]])

    def taxi_paint(self):
        """Taxiway centre lines (5.2.8): yellow, continuous, on every taxiway's own centre line and on along the
        turn-offs' curves to the runway's centre line (0.3 m wide, twice the standard's least, to be seen from
        the air). Runway-holding positions (5.2.10, pattern A) wherever one comes within HOLD of a runway's
        centre line: two solid lines on the holding side, two broken on the runway's."""
        self.holds = []
        for s in self.taxi:
            p, ss = self.dense(s)
            self.line(p)
            fine, fs = self.dense(s, 1.0)
            for rw in self.runways:
                u, v = rw.uv(fine)
                near = (u > -40.0) & (u < rw.L + 40.0)
                f = np.abs(v) - HOLD
                for i in np.nonzero((f[:-1] * f[1:] < 0) & near[:-1])[0]:
                    away = 1.0 if f[i + 1] > f[i] else -1.0            # the way along the strip that leads away from the runway
                    self.hold(s, float(fs[i]), away, rw)
        self.stats["holding positions"] = len(self.holds)

    def hold(self, s, at, away, rw):
        c, d = s.at(at)
        if self.surf.which(*c) == S.CLASS.index("runway") or any(np.linalg.norm(c - h[0]) < 6.0 for h in self.holds):
            return
        half = float(np.interp(at, s.s, s.half)) - 0.6
        nl = np.array([-d[1], d[0]])
        for j in range(4):                              # j 0, 1: solid, the holding side; 2, 3: broken, the runway's
            c0 = c + d * away * (0.45 - j * 0.3)
            a, b = c0 - d * 0.075, c0 + d * 0.075
            if j < 2:
                self.quad([a - nl * half, b - nl * half, b + nl * half, a + nl * half], "paint_yellow")
            else:
                x = -half
                while x < half:
                    x1 = min(x + 0.9, half)
                    self.slab(self._ccw([a + nl * x, b + nl * x, b + nl * x1, a + nl * x1]), "paint_yellow")
                    x += 1.8
        self.holds.append((c, d * away, half + 0.6, rw))

    @staticmethod
    def _ccw(p):
        p = np.asarray(p, float)
        return p if (p[1, 0] - p[0, 0]) * (p[3, 1] - p[0, 1]) - (p[1, 1] - p[0, 1]) * (p[3, 0] - p[0, 0]) > 0 else p[[1, 0, 3, 2]]

    def apron_paint(self):
        """Each hangar: a lead-in line from the loop's centre line through the door to the spawn point, a bar
        across it there, the hangar's number on the apron (read coming in from the loop)."""
        for k, h in enumerate(self.o["hangars"]):
            x, door, fl = h["x"], h["door_y"], h["floor_m"]
            spawn = door - HANGAR["D"] / 2
            self.line([(x, y) for y in np.arange(F.LOOP_Y, door, -PIECE)] + [(x, door)], clip=False)
            self.line([(x, door - 0.5), (x, spawn)], lift=0.02, base=fl + 0.02, clip=False)       # on the hangar's own floor slab
            self.quad([(x - 4.0, spawn - 0.15), (x + 4.0, spawn - 0.15), (x + 4.0, spawn + 0.15), (x - 4.0, spawn + 0.15)], "paint_yellow", 0.02, fl + 0.02)
            for i, ch in enumerate("H" + str(k + 1)):
                # read by someone coming south from the loop: across runs to the west, up runs to the south
                self.glyph(ch, lambda a, b, i=i: np.array([x + 30.0 - i * 9.0 - a, door + 34.0 - b]), W=6.0, H=12.0, t=1.4, mat="paint_yellow")
        a = self.o["airship_hangar"]
        self.line([(self.ax, y) for y in np.arange(self.ay1, self.ay0, -PIECE)] + [(self.ax, self.ay0)], clip=False)
        sp = self.ay1 - 60.0
        self.quad([(self.ax - 8.0, sp - 0.2), (self.ax + 8.0, sp - 0.2), (self.ax + 8.0, sp + 0.2), (self.ax - 8.0, sp + 0.2)], "paint_yellow")

    # ------------------------------------------------------------ lights and signs (airfield.py's fixtures, in plan coordinates)
    def elevated(self, p, mat, h=0.36, z=None):
        """airfield.py elevated(): base plate, frangible coupling, stem, yellow body and a glass dome under a cap."""
        mb, (x, y) = self.lamps, p
        z = self.z(x, y) if z is None else z
        mb.cyl((x, y, z), (x, y, z + 0.03), 0.16, "concrete_dark", seg=8)
        mb.cyl((x, y, z + 0.03), (x, y, z + 0.10), 0.055, "anchor", seg=6, caps=False)
        mb.cyl((x, y, z + 0.10), (x, y, z + h - 0.14), 0.028, "steel_light", seg=6, caps=False)
        mb.cyl((x, y, z + h - 0.14), (x, y, z + h - 0.08), 0.045, "paint_yellow", r1=0.09, seg=8, caps=False)
        mb.cyl((x, y, z + h - 0.08), (x, y, z + h + 0.04), 0.09, mat, r1=0.06, seg=8)
        mb.cyl((x, y, z + h + 0.04), (x, y, z + h + 0.055), 0.068, "steel_light", seg=8)
        self.lights.append((float(x), float(y), float(z + h), mat))

    def inset(self, p, d, low=None, high=None):
        """airfield.py inset(): a steel ring flush in the pavement with a lens facing back along d (`low`, seen by
        traffic moving along d) and one facing along d (`high`)."""
        mb, (x, y) = self.lamps, p
        z = self.z(x, y)
        mb.cyl((x, y, z), (x, y, z + 0.045), 0.15, "anchor", seg=8)
        d = np.asarray(d, float)
        r = np.array([-d[1], d[0]])
        for mat, sg in ((low, -1.0), (high, 1.0)):
            if mat:
                def q(a, b, zz):
                    return (x + d[0] * a + r[0] * b, y + d[1] * a + r[1] * b, zz)
                a0, a1 = (0.03, 0.12) if sg > 0 else (-0.12, -0.03)
                ta0, ta1 = (a0, a1 - 0.03) if sg > 0 else (a0 + 0.03, a1)
                mb.hexa([q(a0, -0.07, z + 0.04), q(a1, -0.07, z + 0.04), q(a1, 0.07, z + 0.04), q(a0, 0.07, z + 0.04),
                         q(ta0, -0.07, z + 0.065), q(ta1, -0.07, z + 0.065), q(ta1, 0.07, z + 0.065), q(ta0, 0.07, z + 0.065)], mat)
        self.lights.append((float(x), float(y), float(z + 0.06), low or high))

    def obox(self, mb, c, n, x0, x1, d0, d1, z0, z1, mat):
        """airfield.py obox(): a box at plan point c turned to face the horizontal unit vector n."""
        r = (-n[1], n[0])

        def p(x, d, z):
            return (c[0] + r[0] * x + n[0] * d, c[1] + r[1] * x + n[1] * d, z)
        mb.hexa([p(x0, d0, z0), p(x1, d0, z0), p(x1, d1, z0), p(x0, d1, z0), p(x0, d0, z1), p(x1, d0, z1), p(x1, d1, z1), p(x0, d1, z1)], mat)

    def sign(self, c, n, text, face="label", ink="paint_white", H=0.7):
        """airfield.py sign(): a panel on two frangible legs facing n, its characters standing proud of it."""
        mb, z = self.signs, self.z(*c)
        W, t, gap = 0.36, 0.09, 0.14
        tw = len(text) * W + (len(text) - 1) * gap
        w = tw + 0.4
        for x in (-w / 2 + 0.2, w / 2 - 0.2):
            self.obox(mb, c, n, x - 0.04, x + 0.04, -0.04, 0.04, z, z + 0.32, "steel_light")
            self.obox(mb, c, n, x - 0.07, x + 0.07, -0.07, 0.07, z + 0.1, z + 0.14, "anchor")
        self.obox(mb, c, n, -w / 2 - 0.04, w / 2 + 0.04, -0.07, 0.05, z + 0.28, z + 0.3 + H + 0.34, "steel")
        self.obox(mb, c, n, -w / 2, w / 2, 0.05, 0.06, z + 0.32, z + 0.3 + H + 0.3, face)
        segs = dict(a=(0, W, H - t, H), g=(0, W, H / 2 - t / 2, H / 2 + t / 2), d=(0, W, 0, t), f=(0, t, H / 2, H),
                    b=(W - t, W, H / 2, H), e=(0, t, 0, H / 2), c=(W - t, W, 0, H / 2))
        r = (-n[1], n[0])
        for i, ch in enumerate(text):
            x0 = -tw / 2 + i * (W + gap)
            for k in SEG[ch]:
                xa, xb, za, zb = segs[k]
                self.obox(mb, c, n, x0 + xa, x0 + xb, 0.06, 0.07, z + 0.47 + za, z + 0.47 + zb, ink)
            if ch == "R":                               # the leg
                def p(x, d, zz):
                    return (c[0] + r[0] * (x0 + x) + n[0] * d, c[1] + r[1] * (x0 + x) + n[1] * d, z + 0.47 + zz)
                q = [(W - 1.25 * t, 0.0), (W, 0.0), (0.45 * W + 1.25 * t, H / 2 - t / 2), (0.45 * W, H / 2 - t / 2)]
                mb.hexa([p(x, 0.06, zz) for x, zz in q] + [p(x, 0.07, zz) for x, zz in q], ink)
        self.count("signs")

    def guard_light(self, c, n):
        """airfield.py guard_light(): two yellow lamps in a black box with hoods on a frangible post, facing n."""
        mb, z = self.signs, self.z(*c)
        self.obox(mb, c, n, -0.05, 0.05, -0.05, 0.05, z, z + 0.55, "steel_light")
        self.obox(mb, c, n, -0.09, 0.09, -0.09, 0.09, z + 0.1, z + 0.14, "anchor")
        self.obox(mb, c, n, -0.42, 0.42, -0.12, 0.1, z + 0.55, z + 0.95, "label")
        for x, mat in ((-0.2, "wigwag_a"), (0.2, "wigwag_b")):
            self.obox(mb, c, n, x - 0.13, x + 0.13, 0.1, 0.115, z + 0.62, z + 0.88, mat)
            self.obox(mb, c, n, x - 0.17, x + 0.17, 0.1, 0.3, z + 0.9, z + 0.92, "label")
        self.lights.append((float(c[0]), float(c[1]), float(z + 0.75), "wigwag_a"))

    def runway_lights(self, rw):
        """airfield.py fittings(), the same rules (ICAO Annex 14 Volume I, 5.3.9 to 5.3.13), with every end a landing end."""
        n = int(round(rw.L / 60.0))
        for k in range(1, n):
            u = k * rw.L / n
            caution = u < 600.0 or u > rw.L - 600.0
            for sg in (-1.0, 1.0):
                self.elevated(rw.pt(u, sg * 31.5), "light_yellow" if caution else "light_white")
        self.count("runway edge lights", 2 * (n - 1))
        for t0, d in ((0.0, 1.0), (rw.L, -1.0)):
            for k in range(-10, 11):
                self.inset(rw.pt(t0 + d * 0.6, k * 3.0), rw.u * d, "light_green", "light_red")
            for sg in (-1.0, 1.0):
                for q in range(5):
                    self.elevated(rw.pt(t0 + d * 0.6, sg * (31.5 + q * 1.4)), "light_green")
            for k in range(1, 31):                      # touchdown zone barrettes
                for sg in (-1.0, 1.0):
                    for q in range(3):
                        self.inset(rw.pt(t0 + d * k * 30.0, sg * (TDZ_GAUGE + q * 1.5)), rw.u * d, "light_white", None)
            self.papi(rw, t0, d)
        m = int(round(rw.L / 15.0))
        for k in range(1, m):
            u = k * 15.0

            def code(rem):
                return "light_red" if rem <= 300.0 else ("light_red" if k % 2 else "light_white") if rem <= 900.0 else "light_white"
            self.inset(rw.pt(u, 0.6), rw.u, code(rw.L - u), code(u))
        self.count("runway centre line lights", m - 1)
        for d, end in ((1.0, rw.L), (-1.0, 0.0)):       # distance-remaining signs, on the right of each direction, on the shoulder
            for k in range(1, int(rw.L / 300.0) + 1):
                u = end - d * k * 300.0
                if 30.0 < u < rw.L - 30.0:
                    c = rw.pt(u, -d * 36.0)
                    self.sign(c, tuple(-d * rw.u), str(3 * k))

    def papi(self, rw, t0, d):
        """The four approach-slope units, on the pilot's left abeam the aiming point marking (5.3.5.24 on), on a
        concrete bench out from the shoulder. The units are the Kilimanjaro runway's; the lenses are dark: making
        them work is mod code that reads each unit's place and setting, and this airfield does not write them yet."""
        mb = self.signs
        up = t0 + d * AIM
        nrm = tuple(-d * rw.u)
        top = self.z(*rw.pt(up, d * 36.5))
        a, b = rw.pt(up - 4.0, d * 37.4), rw.pt(up + 4.0, d * 76.0)
        pts = [rw.pt(up + du, d * dv) for du in (-4.0, 0.0, 4.0) for dv in np.linspace(37.5, 76.0, 9)]
        if any(self.surf.on(*p) for p in pts[3:]) and self.surf.on(*rw.pt(up, d * 60.0)):
            return                                      # pavement there already: no bench, no units
        low = min(float(self.g.at(p[0], p[1])) for p in pts)
        c = rw.pt(up, d * 56.7)
        self.obox(mb, c, tuple(rw.u), -19.3, 19.3, -4.0, 4.0, low - 1.5, top, "concrete")
        self.box((c[0], c[1], top), rw.u, -rw.v, 8.0, 38.6, top - low + 1.5, "bench")
        for k in range(4):
            c = rw.pt(up, d * (RW_HALF + 15.0 + 9.0 * k))
            self.obox(mb, c, nrm, -0.6, 0.6, -0.65, 0.65, top, top + 0.06, "concrete_dark")
            for x, dd in ((-0.3, 0.42), (0.3, 0.42), (0.0, -0.42)):
                self.obox(mb, c, nrm, x - 0.025, x + 0.025, dd - 0.025, dd + 0.025, top + 0.06, top + 0.5, "steel_light")
                self.obox(mb, c, nrm, x - 0.05, x + 0.05, dd - 0.05, dd + 0.05, top + 0.16, top + 0.2, "anchor")
            self.obox(mb, c, nrm, -0.42, 0.42, -0.5, 0.5, top + 0.5, top + 0.8, "paint_yellow")
            self.obox(mb, c, nrm, -0.44, 0.44, 0.3, 0.72, top + 0.8, top + 0.82, "paint_yellow")
            self.obox(mb, c, nrm, -0.38, 0.38, 0.5, 0.51, top + 0.54, top + 0.77, "label")
            for x in (-0.19, 0.19):
                self.obox(mb, c, nrm, x - 0.13, x + 0.13, 0.51, 0.52, top + 0.57, top + 0.74, "glass")
        self.count("PAPI sets (dark)")

    def taxi_lights(self):
        """Blue elevated edge lights (5.3.18) and green inset centre line lights (5.3.17) on every taxiway: 60 m
        apart on the straight and 30 m on a curve (the standard's figures for a taxiway this size). An edge light
        stands only where the edge is the pavement's own edge, and no centre line light is set on a runway."""
        rwy = S.CLASS.index("runway")
        for s in self.taxi:
            turn = np.abs(np.degrees(np.arctan2(s.tg[1:, 0] * s.tg[:-1, 1] - s.tg[1:, 1] * s.tg[:-1, 0], (s.tg[1:] * s.tg[:-1]).sum(1))))
            at, last_c = 7.5, -1e9
            while at < s.length - 5.0:
                k = min(int(np.searchsorted(s.s, at)) - 1, len(turn) - 1)
                curved = turn[max(k, 0)] > 1.0
                c, d = s.at(at)
                nl = np.array([-d[1], d[0]])
                half = float(np.interp(at, s.s, s.half))
                for sg in (-1.0, 1.0):
                    inner, outer = c + nl * sg * (half - 0.6), c + nl * sg * (half + 1.5)
                    if not self.surf.on(*outer) and self.surf.on(*inner):
                        self.elevated(inner, "light_blue")
                        self.count("taxiway edge lights")
                if self.surf.which(*c) != rwy and not self.on_white(c):
                    self.inset(c + nl * 0.5, d, "light_green", "light_green")
                    self.count("taxiway centre line lights")
                at += 30.0 if curved else 60.0
        for p in self.surf.pads:                        # round the floors and pads, where their edge is the pavement's
            if isinstance(p, S.Round):
                pts = [(p.x + p.radius * math.cos(a), p.y + p.radius * math.sin(a), math.cos(a), math.sin(a)) for a in np.arange(0.0, 2 * math.pi, 30.0 / p.radius)]
            else:
                pts = [(x, y, 0.0, sy) for sy, y in ((-1.0, p.y0), (1.0, p.y1)) for x in np.arange(p.x0 + 15.0, p.x1 - 5.0, 30.0)]
                pts += [(x, y, sx, 0.0) for sx, x in ((-1.0, p.x0), (1.0, p.x1)) for y in np.arange(p.y0 + 15.0, p.y1 - 5.0, 30.0)]
            for x, y, ox, oy in pts:
                if not self.surf.on(x + ox * 1.5, y + oy * 1.5) and self.surf.on(x - ox * 0.6, y - oy * 0.6):
                    self.elevated((x - ox * 0.6, y - oy * 0.6), "light_blue")
                    self.count("apron edge lights")

    def hold_fittings(self):
        """At each runway-holding position: runway guard lights each side (5.3.23, configuration A) and a red sign
        with the runway's two designators on the left, all facing traffic about to enter the runway."""
        for c, away, half, rw in self.holds:
            nl = np.array([-away[1], away[0]])
            face = tuple(away)
            for sg in (-1.0, 1.0):
                p = c + away * 3.0 + nl * sg * (half - 0.6)
                if self.surf.on(*p) and not self.surf.on(*(c + away * 3.0 + nl * sg * (half + 1.5))):
                    self.guard_light(p, face)
                    self.count("runway guard lights")
            p = c + away * 1.0 - nl * (half - 2.4)        # left of someone facing the runway (who looks along -away)
            if self.surf.on(*p) and not self.surf.on(*(c + away * 1.0 - nl * (half + 1.5))):
                self.sign(p, face, rw.des[0] + "-" + rw.des[1], face="sign_red")

    # ------------------------------------------------------------ the eight hangars
    def hangars(self):
        """The Kilimanjaro hangar (airfield.py build_hangar(), with its extras), one mesh, placed eight times with
        its door to the north. Its number stands on the dark band over the door."""
        fake = SimpleNamespace(B=SimpleNamespace(MB=MB, FITTINGS=FITTINGS, details=details))
        me = KA.Airfield.build_hangar(fake)
        me.name = "MOD_Cape_Hangar"
        W2, D, H, DH, DW = (HANGAR[k] for k in ("W2", "D", "H", "DH", "DW"))
        extra = MB()
        for k, h in enumerate(self.o["hangars"]):
            x, door, fl = h["x"], h["door_y"], h["floor_m"]
            self.put(me, f"Cape_Hangar_{h['name']}", "Hangars", (x, door, fl), math.pi)

            def w(xl, yl, zl, x=x, door=door, fl=fl):             # the hangar's own frame to the world: turned half round
                return np.array([x - xl, door - yl, fl + zl])
            for (x0, x1, y0, y1, z0, z1) in ((-W2, W2, D - 0.6, D, 0, H), (-W2, -W2 + 0.6, 0, D, 0, H), (W2 - 0.6, W2, 0, D, 0, H), (-W2, -DW, 0, 0.6, 0, DH),
                                             (DW, W2, 0, 0.6, 0, DH), (-W2, W2, 0, 0.6, DH, H), (-W2, W2, 0, D, H, H + 3.4),
                                             (-HANGAR["LEAF"], -W2 - 2.0, -1.9, -0.6, 0, DH + 0.2), (W2 + 2.0, HANGAR["LEAF"], -1.9, -0.6, 0, DH + 0.2),
                                             (-HANGAR["LEAF"], HANGAR["LEAF"], -1.9, -0.2, DH + 0.2, DH + 1.4)):
                c = w((x0 + x1) / 2, (y0 + y1) / 2, z1)
                self.box(c, (1, 0, 0), (0, -1, 0), x1 - x0, y1 - y0, z1 - z0, "hangar")
            if FITTINGS:
                for i, ch in enumerate(str(k + 1)):                 # the number over the door, 4 m tall, white on the dark band
                    Wd, Hd, t = 2.2, 4.0, 0.5
                    segs = dict(a=(0, Wd, Hd - t, Hd), g=(0, Wd, Hd / 2 - t / 2, Hd / 2 + t / 2), d=(0, Wd, 0, t), f=(0, t, Hd / 2, Hd),
                                b=(Wd - t, Wd, Hd / 2, Hd), e=(0, t, 0, Hd / 2), c=(Wd - t, Wd, 0, Hd / 2))
                    for sgm in SEG[ch]:
                        a0, a1, b0, b1 = segs[sgm]
                        xa, xb = sorted((x + Wd / 2 - a0, x + Wd / 2 - a1))          # read from the north: across runs to the west
                        extra.box(xa, xb, door, door + 0.06, fl + DH + 1.0 + b0, fl + DH + 1.0 + b1, "paint_white")
                for sg in (-1.0, 1.0):                              # a floodlight mast each side of the door, lamps on the apron
                    with details.placed(extra, (x + sg * 72.0, door + 7.0, fl), math.pi):
                        details.flood_mast(extra, 18.0)
                    self.lights.append((x + sg * 72.0, door + 7.0, fl + 19.0, "light_white"))
        self.put(extra.mesh("Cape_HangarExtras"), "Cape_HangarExtras", "Hangars")
        self.stats["hangars"] = len(self.o["hangars"])

    # ------------------------------------------------------------ the airship hangar
    def prof(self, s, grow=0.0):
        w, h = AIRSHIP["w"] + grow, AIRSHIP["h"] + grow
        return w * s, h * (1.0 - s * s)

    def airship(self):
        """A parabolic shed, 110 m wide, 65 m high, 360 m long, open at both ends, modelled to the level of the
        Kilimanjaro hangar: a double skin with a dark base band, an arch rib outside and inside every 15 m, seven
        purlins, a ridge ventilator with obstruction lights, a concrete base course, a lean-to annex each side,
        and at each end clamshell doors, drawn open: doors()."""
        w, hh, bay, N = AIRSHIP["w"], AIRSHIP["h"], AIRSHIP["bay"], AIRSHIP["seg"]
        L = self.aL
        ny = int(round(L / bay))
        ss = np.linspace(-1.0, 1.0, N + 1)
        verts, faces, slots = [], [], []

        def ring(grow):
            b = len(verts)
            for j in range(ny + 1):
                for s in ss:
                    x, z = self.prof(s, grow)
                    verts.append((x, j * L / ny, max(z, 0.0)))
            return lambda j, k: b + j * (N + 1) + k
        O, I = ring(0.0), ring(-0.6)
        for j in range(ny):
            for k in range(N):
                dark = k < 2 or k >= N - 2
                faces.append((O(j, k), O(j, k + 1), O(j + 1, k + 1), O(j + 1, k)))
                slots.append(1 if dark else 0)
                faces.append((I(j, k), I(j + 1, k), I(j + 1, k + 1), I(j, k + 1)))
                slots.append(2)
        for k in range(N):
            faces.append((O(0, k), I(0, k), I(0, k + 1), O(0, k + 1)))
            faces.append((O(ny, k), O(ny, k + 1), I(ny, k + 1), I(ny, k)))
            slots += [3, 3]
        V = np.array(verts)
        for i, f in enumerate(faces):                   # make sure of each face's side: outside faces look away from the middle
            p = V[list(f)]
            n = np.cross(p[1] - p[0], p[2] - p[0])
            c = p.mean(0)
            want = np.array([0.0, -1.0, 0.0]) if slots[i] == 3 and c[1] < 1 else np.array([0.0, 1.0, 0.0]) if slots[i] == 3 else (c - np.array([0.0, c[1], 12.0])) * (-1.0 if slots[i] == 2 else 1.0)
            if n @ want < 0:
                faces[i] = tuple(reversed(f))
        shell = raw_mesh("Cape_AirshipShell", verts, faces, slots, ["building", "building_dark", "roof", "steel"])
        org = (self.ax, self.ay0, self.az)
        self.put(shell, "Cape_Airship_Shell", "Airship", org)
        mb = MB()

        def arch(y, grow, radial, along, mat, s0=-1.0, s1=1.0, n=N):
            pts = [self.prof(s, grow) for s in np.linspace(s0, s1, n + 1)]
            for (xa, za), (xb, zb) in zip(pts, pts[1:]):
                mb.beam((xa, y, max(za, 0.0)), (xb, y, max(zb, 0.0)), radial, along, mat, up=(0, 1, 0))
        for j in range(ny + 1):
            end = j in (0, ny)
            y = j * L / ny                              # the end frames sit across the joint with the door shells and cover it
            arch(y, 0.6 if not end else 1.1, 1.0 if not end else 2.4, 0.8 if not end else 2.0, "steel")
            if not end:
                arch(y, -1.0, 0.8, 0.5, "steel")
        for s in (-0.85, -0.55, -0.25, 0.0, 0.25, 0.55, 0.85):
            x, z = self.prof(s, 0.45)
            for j in range(ny):
                mb.beam((x, j * L / ny, z), (x, (j + 1) * L / ny, z), 0.5, 0.5, "steel", up=(0, 0, 1) if abs(s) < 0.1 else (1, 0, 0))
        mb.box(-1.6, 1.6, 8.0, L - 8.0, hh + 0.3, hh + 2.0, "roof")              # ridge ventilator
        for y in np.arange(8.0, L - 7.0, 6.0):
            mb.box(-1.7, 1.7, y - 0.1, y + 0.1, hh + 0.5, hh + 1.8, "steel_light")
        for y in np.arange(15.0, L, 60.0):
            mb.sphere((0.0, y, hh + 2.35), 0.35, "light_red", seg=8, rings=5)
            self.lights.append((self.ax, self.ay0 + y, self.az + hh + 2.4, "light_red"))
        for sg in (-1.0, 1.0):
            mb.box(min(sg * (w - 0.3), sg * (w + 1.0)), max(sg * (w - 0.3), sg * (w + 1.0)), 0.0, L, 0.0, 1.2, "concrete")
            # lean-to annex at mid length: workshops and offices, a door and windows on the outer face
            x0, x1 = sorted((sg * (w - 6.0), sg * (w + 8.0)))
            y0, y1 = L / 2 - 20.0, L / 2 + 20.0
            mb.box(x0, x1, y0, y1, 0.0, 7.0, "building")
            mb.box(x0 - 0.3, x1 + 0.3, y0 - 0.3, y1 + 0.3, 7.0, 7.3, "roof")
            if FITTINGS:
                face = sg * (w + 8.0)
                details.windows(mb, "x", face, sg, y0 + 3.0, y0 + 15.0, 3.8, 1.6, 6)
                details.windows(mb, "x", face, sg, y1 - 15.0, y1 - 3.0, 3.8, 1.6, 6)
                details.door(mb, "x", face, sg, L / 2, 0.15, 1.8, 2.3, leaves=2)
                details.roller_door(mb, "x", face, sg, L / 2 - 10.0, 0.15, 5.0, 4.5)
                details.louvre(mb, "y", y0, -1, x0 + 3.0, x1 - 3.0, 4.5, 6.0, 5)
                details.louvre(mb, "y", y1, 1, x0 + 3.0, x1 - 3.0, 4.5, 6.0, 5)
            cx = self.ax + (x0 + x1) / 2
            self.box((cx, self.ay0 + L / 2, self.az + 7.3), (1, 0, 0), (0, -1, 0), x1 - x0, y1 - y0, 7.3, "annex")
        self.skins = dict(verts=[], faces=[], slots=[], uvs=[])
        for end_y, out in ((L, 1.0), (0.0, -1.0)):
            self.doors(mb, org, end_y + out * DOOR["gap"], out)
        k = self.skins
        self.put(raw_mesh("Cape_AirshipDoors", k["verts"], k["faces"], k["slots"], ["building", "building_dark", "roof"], k["uvs"]), "Cape_Airship_Doors", "Airship", org)
        self.put(mb.mesh("Cape_AirshipParts"), "Cape_Airship_Parts", "Airship", org)
        # collision: the shell as chords of the arch, each cut every 60 m along the hangar
        for k in range(N):
            (xa, za), (xb, zb) = self.prof(ss[k]), self.prof(ss[k + 1])
            ch = np.array([xb - xa, 0.0, zb - za])
            ln = float(np.linalg.norm(ch))
            nrm = np.array([-(zb - za), 0.0, xb - xa]) / ln
            if nrm[2] < 0:
                nrm = -nrm
            r = np.cross(np.array([0.0, 1.0, 0.0]), nrm)
            for y in np.arange(30.0, L, 60.0):
                self.box((self.ax + (xa + xb) / 2, self.ay0 + y, self.az + (za + zb) / 2), (0, 1, 0), r, 60.0, ln + 0.4, 1.0, "shell")
        self.stats["airship hangar"] = f"{2 * w:.0f} x {L:.0f} x {hh:.0f} m"

    def dome(self, ey, out, phi, rho, d=0.0):
        """A point of a door shell, in the hangar's own frame. The shells are the hangar's arch turned about the
        upright axis through (0, ey): phi is the angle round that axis from straight out of the hangar (degrees,
        positive to +x), rho the distance from the axis as a share of the shell's radius (1 at the floor, 0 at
        the top), d how far the shell is nested inside the outermost one."""
        W, H = AIRSHIP["w"] - d, AIRSHIP["h"] - d
        a = math.radians(phi)
        return Vector((W * rho * math.sin(a), ey + out * W * rho * math.cos(a), H * (1.0 - rho * rho)))

    def doors(self, mb, org, ey, out):
        """Clamshell ("orange peel") doors at one end. Owner, 2026-12-05: "can we use modern-er clamshell doors for
        the airship hangar? i believe the clamshell type reduces the airflow problem when releasing an airship".
        He is right about why: closed or open, the end stays rounded, so a crosswind runs round it and does not
        shed eddies across a flat door face onto a ship that is half out (the reason the Goodyear Airdock, 1929,
        and Hangar One at Moffett were given them). The modern pattern is the CargoLifter hall at Brand (2000): the
        end is half a dome cut into eight gores from the top down, the two next to the hall fixed and three each
        side moving, hung from a pivot at the top and rolling on curved rails at the floor.

        Here: a half dome of the hangar's own parabola, eight gores of 22.5 degrees. The fixed gore each side is
        the outermost shell; the three moving ones are each DOOR["nest"] smaller and are drawn parked inside it,
        each showing DOOR["show"] degrees past the one outside it. So the doors are open: 135 degrees of the half
        circle, 93 m clear at the floor and the full height on the centre line."""
        seg, n_phi, n_rho = 22.5, 3, AIRSHIP["seg"] // 2
        # The fixed shell's edge on the hall is the hall's own end arch, point for point, so the two skins meet with
        # no slot and no step (owner, 2026-12-05: "there is a seem on the airship hangar doors can you fix that
        # too?": the shells stood 1.5 m off the hall, and their arch was cut at other heights than the hall's).
        rhos = np.array([1.0 - j / n_rho for j in range(n_rho)] + [DOOR["top"]])
        merid = np.concatenate([[0.0], np.cumsum([(self.dome(ey, out, 90.0, rhos[j + 1]) - self.dome(ey, out, 90.0, rhos[j])).length for j in range(n_rho)])])
        sk = self.skins
        for sg in (-1.0, 1.0):
            for k in range(4):
                d = k * DOOR["nest"]
                p0 = 90.0 - seg - k * DOOR["show"]
                phis = [sg * (p0 + (90.0 - p0) * i / n_phi) for i in range(n_phi + 1)]
                # the shell: a closed skin DOOR["skin"] thick
                verts = [self.dome(ey, out, ph, r, d + dd) for dd in (0.0, DOOR["skin"]) for ph in phis for r in rhos]
                at = lambda layer, i, j: layer * (n_phi + 1) * (n_rho + 1) + i * (n_rho + 1) + j
                # The two skins carry their own texture coordinates: metres round the shell from its edge on the
                # hall, and metres up the arch. Box projection changes sides twice across a shell and showed as
                # two seams in the cladding. They go into their own mesh, as given, faces checked for their side.
                b = len(sk["verts"])
                sk["verts"] += [tuple(v) for v in verts]
                for layer in (0, 1):
                    for ph in phis:
                        for j, r in enumerate(rhos):
                            sk["uvs"].append((org[1] + ey + out * (AIRSHIP["w"] - d) * r * math.radians(90.0 - abs(ph)), merid[j]))
                axis = Vector((0.0, ey, -30.0))
                for i in range(n_phi):
                    for j in range(n_rho):
                        for layer in (0, 1):
                            f = [at(layer, i, j), at(layer, i + 1, j), at(layer, i + 1, j + 1), at(layer, i, j + 1)]
                            q = [verts[t] for t in f]
                            if (q[1] - q[0]).cross(q[2] - q[0]).dot((q[0] + q[2]) / 2 - axis) * (1.0 if layer == 0 else -1.0) < 0:
                                f.reverse()
                            sk["faces"].append(tuple(b + t for t in f))
                            sk["slots"].append(2 if layer else (0 if k == 0 else 1))
                faces = []
                for j in range(n_rho):
                    if k:                               # the fixed shell's edge on the hall is closed by the hall's own end
                        faces.append((at(0, n_phi, j), at(1, n_phi, j), at(1, n_phi, j + 1), at(0, n_phi, j + 1)))
                    faces.append((at(0, 0, j), at(0, 0, j + 1), at(1, 0, j + 1), at(1, 0, j)))
                for i in range(n_phi):
                    faces.append((at(0, i, 0), at(1, i, 0), at(1, i + 1, 0), at(0, i + 1, 0)))
                    faces.append((at(0, i, n_rho), at(0, i + 1, n_rho), at(1, i + 1, n_rho), at(1, i, n_rho)))
                mb.poly(verts, faces, "building" if k == 0 else "building_dark")
                # its frame: a rib up each edge, three girts, a base beam on bogies, an arm to the pivot
                for ph in ((phis[0], phis[-1]) if k else (phis[0],)):       # the fixed shell's other rib is the hall's end frame
                    a = math.radians(ph)
                    tang = (math.cos(a), -out * math.sin(a), 0.0)
                    for j in range(n_rho):
                        mb.beam(self.dome(ey, out, ph, rhos[j], d - 0.3), self.dome(ey, out, ph, rhos[j + 1], d - 0.3), 0.6, 0.5, "steel", up=tang)
                for j in (3, 6, 9):                     # the hall's purlin heights or near them
                    for i in range(n_phi):
                        mb.beam(self.dome(ey, out, phis[i], rhos[j], d - 0.25), self.dome(ey, out, phis[i + 1], rhos[j], d - 0.25), 0.4, 0.4, "steel")
                for i in range(n_phi):
                    a, b = self.dome(ey, out, phis[i], 1.0, d + 0.25), self.dome(ey, out, phis[i + 1], 1.0, d + 0.25)
                    mb.beam((a.x, a.y, 0.65), (b.x, b.y, 0.65), 1.3, 1.0, "steel")
                    if k:
                        mb.box(a.x - 0.5, a.x + 0.5, a.y - 0.5, a.y + 0.5, 0.04, 0.3, "anchor")       # a bogie
                    else:
                        mb.box(min(a.x, b.x) - 0.6, max(a.x, b.x) + 0.6, min(a.y, b.y) - 0.6, max(a.y, b.y) + 0.6, 0.0, 0.15, "concrete")     # the fixed gore's footing
                top = self.dome(ey, out, sg * (p0 + 90.0) / 2, DOOR["top"], d + 0.25)
                mb.beam(top, (0.0, ey, top.z + 1.2), 0.5, 0.7, "steel")
                self.count("airship door shells")
            # collision for the four parked shells of this side together: a box under each step of the fixed gore's outer face
            width = math.radians(seg + 3 * DOOR["show"])
            mid = sg * (90.0 - (seg + 3 * DOOR["show"]) / 2)
            a = math.radians(mid)
            tang = np.array([math.cos(a), -out * math.sin(a), 0.0])
            for j in range(n_rho):
                pa, pb = np.array(self.dome(ey, out, mid, rhos[j], 0.0)), np.array(self.dome(ey, out, mid, rhos[j + 1], 0.0))
                c = (pa + pb) / 2
                m = pb - pa
                if np.cross(m, tang) @ (c - np.array([0.0, ey, 0.0])) < 0:
                    m = -m
                arc = AIRSHIP["w"] * (rhos[j] + rhos[j + 1]) / 2 * width
                self.box(c + np.array(org), tang, m, arc + 0.6, float(np.linalg.norm(m)) + 0.3, 3 * DOOR["nest"] + DOOR["skin"] + 0.6, "shell")
        # the pivot the six moving shells hang from, on the end frame's crown, and their rails in the floor
        hz = AIRSHIP["h"]
        mb.cyl((0.0, ey, hz - 6.5), (0.0, ey, hz + 2.2), 1.6, "steel", seg=12)
        mb.cyl((0.0, ey, hz + 2.2), (0.0, ey, hz + 2.8), 2.4, "steel_light", seg=12)
        mb.box(-1.4, 1.4, min(ey, ey - out * (DOOR["gap"] + 2.0)), max(ey, ey - out * (DOOR["gap"] + 2.0)), hz - 4.5, hz + 1.5, "steel")
        mb.sphere((0.0, ey, hz + 3.3), 0.35, "light_red", seg=8, rings=5)
        self.lights.append((org[0], org[1] + ey, org[2] + hz + 3.3, "light_red"))
        for k in range(1, 4):
            pts = [self.dome(ey, out, ph, 1.0, k * DOOR["nest"] + 0.25) for ph in np.linspace(-90.0, 90.0, 37)]
            for a, b in zip(pts, pts[1:]):
                mb.beam((a.x, a.y, 0.02), (b.x, b.y, 0.02), 0.25, 0.04, "steel")

    # ------------------------------------------------------------ mooring mast and ring
    def mooring(self):
        """The mast at the centre of the mooring-out circle, where the taxiway from the hangar's south door ends.
        The circle's track (an airship's stern car rides round it as the wind turns the ship) is part of the
        pavement: ring()."""
        mx, my, mr = F.MOORING
        mb = MB()
        z0 = self.z(mx, my)
        with details.placed(mb, (mx, my, z0)):
            H = 42.0
            mb.box(-5.0, 5.0, -5.0, 5.0, -1.5, 0.8, "concrete")
            mb.box(-3.6, 3.6, -3.6, 3.6, 0.8, 1.1, "concrete_dark")
            legs = [(sx, sy) for sx in (-1.0, 1.0) for sy in (-1.0, 1.0)]
            lv = [1.1 + (H - 1.1) * k / 6 for k in range(7)]
            half = [3.0 - (3.0 - 0.9) * k / 6 for k in range(7)]
            for k in range(6):
                for sx, sy in legs:
                    mb.beam((sx * half[k], sy * half[k], lv[k]), (sx * half[k + 1], sy * half[k + 1], lv[k + 1]), 0.35, 0.35, "steel")
                for a, b in (((-1, -1), (1, -1)), ((1, -1), (1, 1)), ((1, 1), (-1, 1)), ((-1, 1), (-1, -1))):
                    mb.beam((a[0] * half[k + 1], a[1] * half[k + 1], lv[k + 1]), (b[0] * half[k + 1], b[1] * half[k + 1], lv[k + 1]), 0.2, 0.2, "steel")
                    lo, hi = (a, b) if k % 2 == 0 else (b, a)
                    mb.beam((lo[0] * half[k], lo[1] * half[k], lv[k]), (hi[0] * half[k + 1], hi[1] * half[k + 1], lv[k + 1]), 0.14, 0.14, "steel_light")
            mb.box(-2.2, 2.2, -2.2, 2.2, H, H + 0.12, "grating")
            details.handrail(mb, [(-2.15, -2.15, H + 0.12), (2.15, -2.15, H + 0.12), (2.15, 2.15, H + 0.12), (-2.15, 2.15, H + 0.12), (-2.15, -2.15, H + 0.12)], 1.1, "rail_yellow", 1.1)
            mb.cyl((0, 0, H + 0.12), (0, 0, H + 3.2), 0.7, "steel_light", r1=0.45, seg=12)
            mb.cyl((0, 0, H + 3.2), (0, 0, H + 4.6), 0.45, "paint_yellow", r1=0.12, seg=12)                   # the mooring cone
            mb.sphere((0, 0, H + 4.9), 0.3, "light_red", seg=8, rings=5)
            details.cage_ladder(mb, (0.0, -3.05, 1.1), (0.0, -0.95, H), (0, -1, 0), 2.6, 2.4)
            mb.box(-1.2, 1.2, 3.8, 5.4, 0.8, 3.2, "building")                                               # winch house
            mb.box(-1.4, 1.4, 3.6, 5.6, 3.2, 3.4, "roof")
        self.box((mx, my, z0 + 42.0), (1, 0, 0), (0, -1, 0), 4.4, 4.4, 41.2, "mast")
        self.box((mx, my, z0 + 0.8), (1, 0, 0), (0, -1, 0), 10.0, 10.0, 2.3, "mast")
        self.lights.append((mx, my, z0 + 47.0, "light_red"))
        self.put(mb.mesh("Cape_Mooring"), "Cape_Mooring", "Airship")

    # ------------------------------------------------------------ all of it
    def run(self):
        self.terrain()
        self.paving()
        for rw in self.runways:
            self.runway_paint(rw)
        self.taxi_paint()
        self.apron_paint()
        if FITTINGS:
            for rw in self.runways:
                self.runway_lights(rw)
            self.taxi_lights()
            self.hold_fittings()
        self.hangars()
        self.airship()
        self.mooring()
        self.put(self.paint.mesh("Cape_Paint"), "Cape_Paint", "Paint")
        self.put(self.lamps.mesh("Cape_Lights"), "Cape_Lights", "Fittings")
        self.put(self.signs.mesh("Cape_Signs"), "Cape_Signs", "Fittings")
        self.stats["collision boxes"] = len(self.boxes)
        self.stats["light fixtures"] = len(self.lights)
        return self

    # ------------------------------------------------------------ for tools/make_cape_mod.py
    def sites(self):
        """The launch sites: (id, x, y, floor, the heading a craft faces)."""
        out = [(f"Cape_Hangar_{k + 1}", h["x"], h["door_y"] - HANGAR["D"] / 2, h["floor_m"] + 0.02, 0.0) for k, h in enumerate(self.o["hangars"])]
        out.append(("Cape_Airship_Hangar", self.ax, self.ay1 - 60.0, self.az, 0.0))
        for rw in self.runways:
            p = rw.pt(100.0, 0.0)
            out.append((f"Cape_Runway_{rw.des[0]}", float(p[0]), float(p[1]), self.z(*p), float(self.o["runways"][self.runways.index(rw)]["heading_deg"])))
        return out

    def clearing(self):
        """Circles the game clears of trees and grass: a 25 m grid of them, wherever pavement or a bank is within 34 m."""
        s = self.surf
        lo, hi = s.V[:, :2].min(0) - 60.0, s.V[:, :2].max(0) + 60.0
        out = []
        for x in np.arange(lo[0], hi[0], 25.0):
            for y in np.arange(lo[1], hi[1], 25.0):
                hit = s.tree.find_nearest(Vector((x, y, float(self.g.at(x, y)) + 1.0)), 40.0)
                if hit[0] is not None and math.hypot(hit[0].x - x, hit[0].y - y) < 34.0:
                    out.append((float(x), float(y), 22.0))
        return out

    def dump(self, folder):
        os.makedirs(folder, exist_ok=True)
        bpy.context.view_layer.update()
        by, names = {}, []                          # names: the objects, for tools/cape_hulls.py, which works on whole solids
        for c in self.root.children:
            if c.name == "Cape_Ground":
                continue
            for ob in c.objects:
                me = ob.data
                me.calc_loop_triangles()
                nt = len(me.loop_triangles)
                if not nt:
                    continue
                M = np.array(ob.matrix_world)
                co = np.empty(len(me.vertices) * 3)
                me.vertices.foreach_get("co", co)
                co = co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
                tv = np.empty(nt * 3, np.int32)
                tl = np.empty(nt * 3, np.int32)
                tp = np.empty(nt, np.int32)
                me.loop_triangles.foreach_get("vertices", tv)
                me.loop_triangles.foreach_get("loops", tl)
                me.loop_triangles.foreach_get("polygon_index", tp)
                pn = np.empty(len(me.polygons) * 3)
                pm = np.empty(len(me.polygons), np.int32)
                me.polygons.foreach_get("normal", pn)
                me.polygons.foreach_get("material_index", pm)
                pn = pn.reshape(-1, 3) @ M[:3, :3].T
                uv = np.empty(len(me.loops) * 2)
                me.uv_layers["UVMap"].data.foreach_get("uv", uv)
                uv = uv.reshape(-1, 2)
                pos, nrm, tex, mat = co[tv].reshape(-1, 3, 3), np.repeat(pn[tp][:, None, :], 3, axis=1), uv[tl].reshape(-1, 3, 2), pm[tp]
                for i, m in enumerate(me.materials):
                    sel = mat == i
                    if sel.any():
                        # the banks wear the pavement's concrete but are not floor: they go out under their own
                        # name, "<material>+Banks", so the exporter can name their meshes and the check can pass them by
                        e = by.setdefault(m.name + ("+Banks" if ob.name == "Cape_Banks" else ""), [[], [], [], []])
                        e[0].append(pos[sel])
                        e[1].append(nrm[sel])
                        e[2].append(tex[sel])
                        e[3].append(np.full(int(sel.sum()), len(names), np.int16))
                names.append(ob.name)
        out = {}
        for name, (p, n, t, o) in by.items():
            out[name + "|p"], out[name + "|n"], out[name + "|t"] = np.concatenate(p).astype(np.float32), np.concatenate(n).astype(np.float32), np.concatenate(t).astype(np.float32)
            out[name + "|o"] = np.concatenate(o)        # which object each triangle is of: an index into "objects" in model.json
        np.savez_compressed(os.path.join(folder, "model.npz"), **out)
        base = lambda n: MATINFO.get(n.split("+")[0], {})
        info = dict(materials={n: dict(tile=base(n).get("tile", 1.0) if base(n).get("kind") == "tex" else 1.0, triangles=int(len(out[n + "|p"]))) for n in by},
                    boxes=self.boxes, sites=self.sites(), clear=self.clearing(), lights=self.lights, stats=self.stats, objects=names)
        json.dump(info, open(os.path.join(folder, "model.json"), "w", encoding="utf-8"))
        print(f"dumped {sum(len(out[n + '|p']) for n in by)} triangles in {len(by)} materials, {len(self.boxes)} boxes, {len(info['clear'])} clearing circles to {folder}")


# (name, eye, look, lens, over): with `over`, the two heights are metres over the pavement at those plan points
SHOTS = (("1_whole_from_south", (0, -4300, 3400), (0, 250, 0), 24, False), ("2_west_end_airship", (-2700, -1250, 330), (-2000, -520, 25), 32, False),
         ("3_hangars", (-1050, -250, 110), (-1300, -520, 12), 28, False), ("4_threshold_09R", (-2200, -45, 40), (-1950, 5, 14), 28, False),
         ("5_hold_close", (-915, -128, 4), (-915, -92, 0.5), 24, True), ("6_airship_door", (-2040, -250, 45), (-2040, -520, 40), 24, False),
         ("7_runway_number", (-2075, 0, 230), (-2020, 0, 15), 30, False), ("8_mooring", (-1000, -1350, 220), (-1340, -960, 20), 28, False),
         ("9_crossing_top", (-915, 0, 700), (-915, 1, 10), 30, False), ("10_threshold_lights", (-2112, -20, 5), (-2099, -30, 0.3), 28, True),
         ("11_hangar_front", (-1190, -400, 25), (-1190, -520, 14), 22, True), ("12_loop_join", (1000, -330, 120), (1040, -200, 6), 30, False),
         ("13_inside_airship", (-2040, -700, 20), (-2040, -480, 30), 18, False), ("14_taxi_edge", (30, -212, 4), (75, -196, 0.3), 28, True),
         ("15_third_runway", (-2050, 640, 160), (-1800, 860, 13), 30, False), ("16_east_end", (2350, -320, 200), (2060, 200, 4), 28, False),
         ("17_apron_number_top", (-1190, -480, 160), (-1190, -479, 0), 30, True), ("18_papi", (-1690, 50, 6), (-1700, 75, 0.5), 30, True),
         ("19_ring_crossing", (-1560, -1010, 60), (-1637, -960, 0), 30, True), ("20_edge_light_close", (-1502, -38, 1.2), (-1500, -31.5, 0.2), 50, True),
         ("21_sign_close", (-1500, -44, 1.6), (-1500, -36, 0.7), 35, True), ("22_airship_side", (-1880, -560, 30), (-2000, -630, 14), 24, True),
         ("23_mast", (-1300, -1000, 30), (-1340, -960, 22), 30, True), ("24_notch_top", (700, -190, 260), (700, -189, 0), 30, True))


def shots(folder, b):
    """Workbench pictures for a look (flat material colours, a second or two of the graphics card each)."""
    os.makedirs(folder, exist_ok=True)
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.display.shading.light = "STUDIO"
    sc.display.shading.color_type = "MATERIAL"
    sc.display.shading.show_shadows = False      # the fixtures are open tubes, and Workbench draws streaks from a mesh that is not closed
    sc.view_settings.view_transform = "Standard"
    sc.display.shading.show_cavity = True
    sc.render.resolution_x, sc.render.resolution_y = 1500, 750
    cam = bpy.data.objects.new("CapeCheckCam", bpy.data.cameras.new("CapeCheckCam"))
    sc.collection.objects.link(cam)
    cam.data.clip_start, cam.data.clip_end = 0.3, 30000.0
    sc.camera = cam
    for name, eye, look, lens, over in SHOTS:
        if over:
            eye = (eye[0], eye[1], eye[2] + b.z(eye[0], eye[1]))
            look = (look[0], look[1], look[2] + b.z(look[0], look[1]))
        cam.location = eye
        cam.rotation_euler = (Vector(look) - Vector(eye)).to_track_quat("-Z", "Y").to_euler()
        cam.data.lens = lens
        sc.render.filepath = os.path.join(folder, f"cape_{name}.png")
        bpy.ops.render.render(write_still=True)
        print("shot:", sc.render.filepath)
    bpy.data.objects.remove(cam)


def clear_live():
    """In an open Blender (the owner watching over the Blender MCP): take out only what an earlier run of this
    script made, so a rebuild replaces the model in place and leaves the window, the view and anything else alone.
    Never read_factory_settings here: it turns the MCP add-on off."""
    root = bpy.data.collections.get("CapeAirfield_C")
    if root:
        for c in list(root.children_recursive):
            for o in list(c.objects):
                bpy.data.objects.remove(o)
            bpy.data.collections.remove(c)
    for me in [m for m in bpy.data.meshes if m.users == 0 and m.name.startswith(("Cape_", "MOD_Cape_"))]:
        bpy.data.meshes.remove(me)


def main():
    if bpy.app.background:
        for o in list(bpy.data.objects):
            bpy.data.objects.remove(o)
    else:
        clear_live()
    materials()
    b = Cape().run()
    for k, v in sorted(b.stats.items()):
        print(f"cape_airfield: {k}: {v}")
    if "--dump" in ARGS:
        b.dump(arg("--dump", ""))
    if "--shots" in ARGS:
        shots(arg("--shots", ""), b)
    globals()["RESULT"] = b.stats
    if bpy.app.background:
        out = arg("--out", os.path.join(HERE, "CapeAirfield_c.blend"))
        bpy.ops.wm.save_as_mainfile(filepath=out)
        print("saved", out)


if __name__ == "__main__":
    main()
