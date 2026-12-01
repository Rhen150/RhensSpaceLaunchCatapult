"""
Small-scale detail for the launch catapult modules (phase 3 and 4 work the owner approved by number
on 2026-11-16: lights, cabinets, sub-stations, trench, stairs, buildings, portals, ramps, buffers,
airfield extras). blender/build_concept.py, airfield.py and road.py call in here; nothing in this
file decides where a module stands, only what it looks like close up.

Every function adds geometry to an MB (build_concept.MB) in the module's own frame, in metres.
init(g) must be called once with build_concept's globals before anything else.

Rules kept here:
  - Open facility: nothing is added inside the clear zone above the track or over any pavement a
    vehicle uses. Fittings stay on walls, roofs, verges and kerbs.
  - Modules placed many times (trench x334, stairs x400) get a few dozen faces at most.
  - Lamps use the emissive materials (light_white, light_red), so they read as lit.
"""
import math

from mathutils import Matrix, Vector

G = None        # build_concept globals, set by init()


def init(g):
    global G
    G = g


# ---------------------------------------------------------------- helpers
class placed:
    """with placed(mb, loc, yaw, pitch): everything added lands in that frame (nests)."""

    def __init__(self, mb, loc=(0, 0, 0), yaw=0.0, pitch=0.0, roll=0.0):
        self.mb = mb
        self.T = Matrix.Translation(Vector(loc)) @ Matrix.Rotation(yaw, 4, "Z") @ Matrix.Rotation(pitch, 4, "Y") @ Matrix.Rotation(roll, 4, "X")

    def __enter__(self):
        self.old = self.mb.M
        self.mb.M = self.T if self.old is None else self.old @ self.T
        return self.mb

    def __exit__(self, *a):
        self.mb.M = self.old


def panel(mb, ax, face, s, a0, a1, z0, z1, mat, t=0.04):
    """Thin plate standing `t` proud of a wall. ax "x": the wall is the plane x = face and the plate
    spans y a0..a1; ax "y": plane y = face, spans x. s = +1 or -1, the way the wall faces."""
    lo, hi = sorted((face, face + s * t))
    a0, a1 = sorted((a0, a1))
    if ax == "x":
        mb.box(lo, hi, a0, a1, z0, z1, mat)
    else:
        mb.box(a0, a1, lo, hi, z0, z1, mat)


def door(mb, ax, face, s, c, z, w=1.0, h=2.1, mat="door", canopy=True, lamp=True, leaves=1, step=True):
    """Steel door in a frame, with handle(s); optional canopy, lamp over it and a step."""
    panel(mb, ax, face, s, c - w / 2 - 0.08, c + w / 2 + 0.08, z, z + h + 0.08, "steel", 0.05)
    lw = w / leaves
    for k in range(leaves):
        a = c - w / 2 + k * lw
        panel(mb, ax, face + s * 0.05, s, a + 0.02, a + lw - 0.02, z + 0.02, z + h, mat, 0.03)
        hx = a + lw - 0.14 if k == 0 else a + 0.14
        panel(mb, ax, face + s * 0.08, s, hx - 0.02, hx + 0.02, z + 0.95, z + 1.15, "steel_light", 0.06)
    if canopy:
        panel(mb, ax, face, s, c - w / 2 - 0.3, c + w / 2 + 0.3, z + h + 0.25, z + h + 0.31, "steel", 0.9)
    if lamp:
        panel(mb, ax, face, s, c - 0.15, c + 0.15, z + h + 0.12, z + h + 0.2, "light_white", 0.14)
    if step:
        panel(mb, ax, face, s, c - w / 2 - 0.2, c + w / 2 + 0.2, z - 0.18, z, "concrete", 0.9)


def roller_door(mb, ax, face, s, c, z, w, h, mat="building_dark", ribs=6):
    """Roller shutter: frame, slatted curtain, hood."""
    panel(mb, ax, face, s, c - w / 2 - 0.15, c + w / 2 + 0.15, z, z + h + 0.15, "steel", 0.06)
    panel(mb, ax, face + s * 0.06, s, c - w / 2, c + w / 2, z, z + h, mat, 0.03)
    for k in range(1, ribs):
        zz = z + h * k / ribs
        panel(mb, ax, face + s * 0.09, s, c - w / 2, c + w / 2, zz - 0.04, zz + 0.04, mat, 0.03)
    panel(mb, ax, face, s, c - w / 2 - 0.2, c + w / 2 + 0.2, z + h + 0.15, z + h + 0.6, "steel", 0.35)


def windows(mb, ax, face, s, a0, a1, z, h, n, frame="steel_light"):
    """A row of n glazed panes between a0 and a1 with a frame, mullions and a sill."""
    a0, a1 = sorted((a0, a1))
    panel(mb, ax, face, s, a0, a1, z, z + h, "glass", 0.03)
    panel(mb, ax, face, s, a0 - 0.08, a1 + 0.08, z - 0.1, z, frame, 0.12)
    panel(mb, ax, face, s, a0 - 0.08, a1 + 0.08, z + h, z + h + 0.08, frame, 0.07)
    for k in range(n + 1):
        a = a0 + (a1 - a0) * k / n
        panel(mb, ax, face, s, a - 0.04, a + 0.04, z, z + h, frame, 0.07)


def louvre(mb, ax, face, s, a0, a1, z0, z1, n=5, mat="steel_light"):
    """Ventilation louvre: a frame with n slats."""
    panel(mb, ax, face, s, a0, a1, z0, z1, "bearing", 0.02)
    for k in range(n):
        zz = z0 + (z1 - z0) * (k + 0.5) / n
        panel(mb, ax, face + s * 0.02, s, a0, a1, zz - 0.25 * (z1 - z0) / n, zz + 0.25 * (z1 - z0) / n, mat, 0.05)
    for a in (a0, a1):
        panel(mb, ax, face, s, a - 0.03, a + 0.03, z0 - 0.03, z1 + 0.03, mat, 0.07)
    for zz in (z0, z1):
        panel(mb, ax, face, s, a0, a1, zz - 0.03, zz + 0.03, mat, 0.07)


def warning_sign(mb, ax, face, s, c, z, size=0.4):
    """Yellow warning plate with a dark border."""
    panel(mb, ax, face, s, c - size / 2 - 0.03, c + size / 2 + 0.03, z - 0.03, z + size + 0.03, "label", 0.015)
    panel(mb, ax, face + s * 0.015, s, c - size / 2, c + size / 2, z, z + size, "marker", 0.01)


def pipe(mb, pts, r, mat="steel_light", seg=8, flange=True):
    """Pipe along a polyline with a ball at each bend and a flange ring at both ends."""
    pts = [Vector(p) for p in pts]
    for a, b in zip(pts, pts[1:]):
        mb.cyl(a, b, r, mat, seg=seg, caps=False)
    for p in pts[1:-1]:
        mb.sphere(p, r * 1.02, mat, seg=seg, rings=4)
    if flange:
        for a, b in ((pts[0], pts[1]), (pts[-1], pts[-2])):
            d = (b - a).normalized()
            mb.cyl(a, a + d * 0.06, r * 1.5, mat, seg=seg)


def handrail(mb, pts, h=1.1, mat="rail_yellow", every=1.5, toe=False):
    """Two-rail handrail on posts along a polyline (posts vertical)."""
    pts = [Vector(p) for p in pts]
    up = Vector((0, 0, 1))
    for a, b in zip(pts, pts[1:]):
        L = (b - a).length
        if L < 1e-3:
            continue
        mb.beam(a + up * h, b + up * h, 0.05, 0.05, mat)
        mb.beam(a + up * h * 0.5, b + up * h * 0.5, 0.035, 0.035, mat)
        if toe:
            mb.beam(a + up * 0.06, b + up * 0.06, 0.02, 0.12, mat)
        n = max(1, int(round(L / every)))
        for k in range(n + 1):
            p = a + (b - a) * (k / n)
            mb.beam(p, p + up * h, 0.045, 0.045, mat)


def bolts(mb, c, r, n, size=0.04, h=0.07, mat="anchor"):
    """Ring of anchor bolts round c (bolt bottoms at c.z)."""
    c = Vector(c)
    for k in range(n):
        t = 2 * math.pi * (k + 0.5) / n
        x, y = c.x + r * math.cos(t), c.y + r * math.sin(t)
        mb.box(x - size / 2, x + size / 2, y - size / 2, y + size / 2, c.z, c.z + h, mat)


def flood_unit(mb, c, yaw=0.0, tilt=35.0, w=0.62, hgt=0.46):
    """LED floodlight on a yoke: finned housing, lit lens facing -y after yaw, tilted down."""
    with placed(mb, c, yaw):
        mb.box(-w / 2 - 0.05, -w / 2 - 0.01, -0.03, 0.03, -0.32, 0.03, "steel")       # yoke arms
        mb.box(w / 2 + 0.01, w / 2 + 0.05, -0.03, 0.03, -0.32, 0.03, "steel")
        mb.box(-w / 2 - 0.05, w / 2 + 0.05, -0.03, 0.03, 0.0, 0.05, "steel")
        with placed(mb, (0, 0, -0.26), 0.0, 0.0, math.radians(tilt)):     # +roll turns the -y face downwards
            mb.box(-w / 2, w / 2, -0.07, 0.07, -hgt / 2, hgt / 2, "bearing")
            mb.box(-w / 2 + 0.03, w / 2 - 0.03, -0.085, -0.07, -hgt / 2 + 0.03, hgt / 2 - 0.03, "light_white")
            for k in range(5):                                                          # cooling fins
                x = -w / 2 + 0.06 + k * (w - 0.12) / 4
                mb.box(x - 0.012, x + 0.012, 0.07, 0.13, -hgt / 2 + 0.04, hgt / 2 - 0.04, "steel_light")


def cage_ladder(mb, p0, p1, out, cage_from=2.4, hoop_every=1.8):
    """Fixed ladder with a safety cage: build_concept.ladder plus hoops and three straps."""
    G["ladder"](mb, p0, p1, out)
    p0, p1 = Vector(p0), Vector(p1)
    o = Vector(out).normalized()
    side = (p1 - p0).normalized().cross(o).normalized()
    H = (p1 - p0).length
    if H < cage_from + 1.0:
        return
    axis = (p1 - p0).normalized()
    r = 0.36
    ctr = lambda z: p0 + axis * z + o * (0.2 + r)
    ang = [math.radians(a) for a in (-90, -45, 0, 45, 90)]
    ring = lambda z: [ctr(z) + side * (r * math.sin(a)) + o * (r * math.cos(a)) for a in ang]
    z = cage_from
    zs = []
    while z <= H + 1e-6:
        zs.append(z)
        z += hoop_every
    if H - zs[-1] > 0.5:
        zs.append(H)
    for z in zs:
        q = ring(z)
        mb.beam(p0 + axis * z + o * 0.2 - side * r, q[0], 0.04, 0.012, "steel_light")
        mb.beam(p0 + axis * z + o * 0.2 + side * r, q[-1], 0.04, 0.012, "steel_light")
        for a, b in zip(q, q[1:]):
            mb.beam(a, b, 0.04, 0.012, "steel_light")
    for k in (0, 2, 4):
        mb.beam(ring(zs[0])[k], ring(zs[-1])[k], 0.04, 0.012, "steel_light")


# ---------------------------------------------------------------- 1. floodlight mast
def flood_mast(mb, height=18.0):
    """High mast, lamps facing -y. Bolted base, three tapered sections with collars, caged ladder,
    head platform with a rail, eight LED floodlights on two crossarms, lightning rod, red light."""
    mb.box(-0.9, 0.9, -0.9, 0.9, 0.0, 0.45, "concrete")
    mb.box(-0.6, 0.6, -0.6, 0.6, 0.45, 0.6, "concrete_dark")
    mb.cyl((0, 0, 0.6), (0, 0, 0.66), 0.5, "steel", seg=12)
    bolts(mb, (0, 0, 0.66), 0.42, 8)
    for k in range(8):                                                   # base stiffener gussets
        t = 2 * math.pi * k / 8
        d = Vector((math.cos(t), math.sin(t), 0))
        mb.beam(d * 0.4 + Vector((0, 0, 0.68)), d * 0.27 + Vector((0, 0, 1.05)), 0.02, 0.1, "steel")
    zs = [0.66, 0.66 + (height - 0.66) / 3, 0.66 + 2 * (height - 0.66) / 3, height]
    rs = [0.30, 0.25, 0.20, 0.16]
    for k in range(3):
        mb.cyl((0, 0, zs[k]), (0, 0, zs[k + 1]), rs[k], "steel_light", r1=rs[k + 1], seg=12, caps=False)
        if k:
            mb.cyl((0, 0, zs[k] - 0.15), (0, 0, zs[k] + 0.15), rs[k] + 0.025, "steel", seg=12)
    panel(mb, "x", -0.3, -1, -0.11, 0.11, 1.0, 1.55, "steel", 0.02)       # hand-hole cover
    # caged ladder on the back (+y), platform under the lamps
    cage_ladder(mb, (0, 0.28, 0.8), (0, 0.21, height - 0.5), (0, 1, 0), cage_from=2.6, hoop_every=2.2)
    zp = height - 0.5
    mb.box(-1.0, 1.0, -0.2, 1.3, zp - 0.06, zp, "grating")
    for x in (-0.95, 0.95):
        mb.beam((x, 0.0, zp - 0.4), (x, 1.25, zp - 0.03), 0.05, 0.05, "steel")
    handrail(mb, [(-0.97, -0.17, zp), (-0.97, 1.27, zp), (-0.2, 1.27, zp)], 1.1, "rail_yellow", 1.0)
    handrail(mb, [(0.2, 1.27, zp), (0.97, 1.27, zp), (0.97, -0.17, zp)], 1.1, "rail_yellow", 1.0)
    # head frame: two crossarms on a short spine, four lamps each
    mb.box(-0.09, 0.09, -0.09, 0.09, height, height + 1.75, "steel")
    for k, z in enumerate((height + 0.75, height + 1.6)):
        mb.box(-1.75, 1.75, -0.07, 0.07, z - 0.06, z + 0.06, "steel")
        mb.beam((-1.2, 0, z - 0.05), (0, 0, z - 0.6), 0.04, 0.04, "steel")
        mb.beam((1.2, 0, z - 0.05), (0, 0, z - 0.6), 0.04, 0.04, "steel")
        for x in (-1.4, -0.5, 0.5, 1.4):
            flood_unit(mb, (x, -0.02, z - 0.06), 0.0, 32.0 + 12.0 * (1 - k))
    mb.cyl((0, 0, height + 1.75), (0, 0, height + 3.6), 0.025, "steel_light", r1=0.008, seg=6)
    mb.sphere((0, 0.14, height + 1.85), 0.12, "light_red", seg=8, rings=5)
    mb.box(-0.03, 0.03, 0.0, 0.14, height + 1.68, height + 1.74, "steel")
    # control cabinet at the foot and the cable duct into the base
    mb.box(-1.45, -1.0, -0.2, 0.2, 0.0, 0.12, "concrete_dark")
    mb.box(-1.42, -1.03, -0.16, 0.16, 0.12, 1.25, "building")
    mb.box(-1.46, -0.99, -0.2, 0.2, 1.25, 1.29, "steel")
    panel(mb, "y", -0.16, -1, -1.39, -1.06, 0.2, 1.2, "door", 0.02)
    panel(mb, "y", -0.18, -1, -1.12, -1.09, 0.65, 0.8, "steel_light", 0.03)
    warning_sign(mb, "y", -0.18, -1, -1.27, 0.85, 0.16)
    pipe(mb, [(-1.03, 0.0, 0.3), (-0.6, 0.0, 0.3), (-0.6, 0.0, 0.6)], 0.04, "steel_light", 6, False)


# ---------------------------------------------------------------- 3. walkway light
def walkway_light(mb):
    """3 m bollard-height walkway light, arm towards -y (kept below carrier deck height)."""
    mb.box(-0.13, 0.13, -0.13, 0.13, 0.0, 0.02, "steel")
    bolts(mb, (0, 0, 0.02), 0.13, 4, 0.03, 0.03)
    mb.cyl((0, 0, 0.02), (0, 0, 0.5), 0.075, "steel", r1=0.055, seg=8, caps=False)      # base sleeve
    mb.cyl((0, 0, 0.5), (0, 0, 2.72), 0.05, "steel_light", r1=0.04, seg=8, caps=False)
    panel(mb, "y", 0.07, 1, -0.04, 0.04, 0.16, 0.36, "steel_light", 0.01)                # hand-hole
    pts = [(0, 0, 2.72), (0, -0.06, 2.9), (0, -0.2, 3.0), (0, -0.42, 3.02)]             # gooseneck
    for a, b in zip(pts, pts[1:]):
        mb.cyl(a, b, 0.035, "steel_light", seg=6, caps=False)
    mb.sphere(pts[1], 0.04, "steel_light", seg=6, rings=4)
    mb.sphere(pts[2], 0.04, "steel_light", seg=6, rings=4)
    mb.hexa([(-0.11, -0.78, 2.96), (0.11, -0.78, 2.96), (0.13, -0.34, 2.95), (-0.13, -0.34, 2.95),
             (-0.08, -0.76, 3.03), (0.08, -0.76, 3.03), (0.1, -0.34, 3.07), (-0.1, -0.34, 3.07)], "bearing")
    mb.box(-0.09, 0.09, -0.74, -0.4, 2.945, 2.96, "light_white")
    mb.cyl((0, -0.4, 3.07), (0, -0.4, 3.12), 0.025, "bearing", seg=6)                    # photocell


# ---------------------------------------------------------------- 2. road street light (world frame, added to a road mesh)
def street_light(mb, base, toward, height=10.0, reach=2.4):
    """Column light on the road verge. base: (x, y, z) at the verge; toward: 2D direction to the road."""
    yaw = math.atan2(toward[1], toward[0])
    with placed(mb, base, yaw):
        mb.box(-0.3, 0.3, -0.3, 0.3, -0.6, 0.12, "concrete_dark")
        mb.cyl((0, 0, 0.12), (0, 0, 0.16), 0.2, "steel", seg=8)
        mb.cyl((0, 0, 0.16), (0, 0, 1.4), 0.12, "steel", r1=0.1, seg=8, caps=False)
        panel(mb, "x", -0.115, -1, -0.05, 0.05, 0.5, 0.95, "steel_light", 0.01)
        mb.cyl((0, 0, 1.4), (0, 0, height - 0.5), 0.1, "steel_light", r1=0.065, seg=8, caps=False)
        pts = [(0, 0, height - 0.5), (0.25, 0, height - 0.05), (0.9, 0, height + 0.22), (reach - 0.5, 0, height + 0.3)]
        for a, b in zip(pts, pts[1:]):
            mb.cyl(a, b, 0.05, "steel_light", seg=6, caps=False)
        mb.sphere(pts[1], 0.055, "steel_light", seg=6, rings=4)
        mb.sphere(pts[2], 0.055, "steel_light", seg=6, rings=4)
        x0, x1 = reach - 0.6, reach + 0.45
        mb.hexa([(x0, -0.17, height + 0.2), (x1, -0.13, height + 0.2), (x1, 0.13, height + 0.2), (x0, 0.17, height + 0.2),
                 (x0, -0.12, height + 0.38), (x1, -0.08, height + 0.3), (x1, 0.08, height + 0.3), (x0, 0.12, height + 0.38)], "bearing")
        mb.box(x0 + 0.12, x1 - 0.06, -0.11, 0.11, height + 0.185, height + 0.2, "light_white")


# ---------------------------------------------------------------- 5. switch cabinet
def switch_cabinet(mb):
    """Motor block switch cabinet: 2.4 x 0.9 m kiosk, doors and vents on the track side (+y)."""
    mb.box(-1.3, 1.3, -0.7, 0.7, -0.4, -0.05, "concrete")
    mb.box(-1.25, 1.25, -0.6, 0.6, -0.05, 0.0, "concrete_dark")
    mb.box(-1.2, 1.2, -0.42, 0.42, 0.0, 0.1, "bearing")                                   # plinth frame
    mb.box(-1.2, 1.2, -0.42, 0.42, 0.1, 2.05, "building")
    mb.hexa([(-1.3, -0.52, 2.05), (1.3, -0.52, 2.05), (1.3, 0.56, 2.05), (-1.3, 0.56, 2.05),
             (-1.3, -0.52, 2.2), (1.3, -0.52, 2.2), (1.3, 0.56, 2.11), (-1.3, 0.56, 2.11)], "roof")
    for k, c in enumerate((-0.8, 0.0, 0.8)):                                             # three doors, track side
        panel(mb, "y", 0.42, 1, c - 0.38, c + 0.38, 0.14, 2.0, "door", 0.03)
        hx = c + (0.3 if k < 2 else -0.3)
        panel(mb, "y", 0.45, 1, hx - 0.02, hx + 0.02, 0.95, 1.2, "steel_light", 0.05)
        louvre(mb, "y", 0.45, 1, c - 0.26, c + 0.26, 1.55, 1.85, 4)
        louvre(mb, "y", 0.45, 1, c - 0.26, c + 0.26, 0.25, 0.45, 3)
    warning_sign(mb, "y", 0.45, 1, 0.0, 1.05, 0.3)
    panel(mb, "y", 0.45, 1, -1.05, -0.55, 1.25, 1.4, "tank", 0.01)
    for c in (-0.6, 0.6):                                                                # rear panels and vents
        panel(mb, "y", -0.42, -1, c - 0.55, c + 0.55, 0.14, 2.0, "building_dark", 0.02)
        louvre(mb, "y", -0.44, -1, c - 0.35, c + 0.35, 1.5, 1.85, 4)
    for sg in (-1, 1):                                                                   # end panels, lifting eyes
        louvre(mb, "x", sg * 1.2, sg, -0.25, 0.25, 1.4, 1.85, 5)
        mb.box(sg * 1.05 - 0.04, sg * 1.05 + 0.04, -0.02, 0.02, 2.14, 2.3, "steel")
    for x in (-0.9, -0.6, -0.3):                                                         # cable ducts to the trench
        pipe(mb, [(x, -0.42, 0.45), (x, -0.62, 0.45), (x, -0.62, -0.05)], 0.05, "steel_light", 6, False)
    mb.cyl((1.05, -0.3, 2.14), (1.05, -0.3, 2.75), 0.02, "steel_light", seg=6)            # status beacon
    mb.sphere((1.05, -0.3, 2.82), 0.09, "light_red", seg=8, rings=5)
    panel(mb, "y", 0.56, 1, -0.2, 0.2, 1.98, 2.04, "light_white", -0.12)                 # door light under the eave
    for x in (-1.22, 1.22):                                                              # bollards against vehicles
        mb.cyl((x, 0.62, -0.05), (x, 0.62, 0.9), 0.06, "marker", seg=8)


# ---------------------------------------------------------------- 6. power storage sub-station
def bushing(mb, p, h, r=0.09, discs=4, lean=(0, 0)):
    """Porcelain insulator: a core with sheds, lean = (dx, dy) of the top."""
    p = Vector(p)
    top = p + Vector((lean[0], lean[1], h))
    mb.cyl(p, top, r * 0.55, "tank", seg=8, caps=False)
    for k in range(discs):
        c = p + (top - p) * ((k + 0.6) / (discs + 0.4))
        mb.cyl(c, c + (top - p).normalized() * 0.05, r * 1.25, "tank", r1=r * 0.7, seg=8)
    mb.cyl(top, top + Vector((0, 0, 0.12)), r * 0.4, "steel_light", seg=6)
    return top + Vector((0, 0, 0.12))


def transformer(mb, c, w=3.2, d=1.9, h=2.6):
    """Oil transformer at c (centre of its base), long axis x: tank, radiator banks, conservator, bushings."""
    with placed(mb, c):
        mb.box(-w / 2 - 0.2, w / 2 + 0.2, -d / 2 - 0.9, d / 2 + 0.9, 0.0, 0.05, "grating")          # oil pit grating
        for x in (-w / 2 + 0.4, w / 2 - 0.4):
            mb.box(x - 0.12, x + 0.12, -d / 2 - 0.1, d / 2 + 0.1, 0.05, 0.3, "steel")                # skids
        mb.box(-w / 2, w / 2, -d / 2, d / 2, 0.3, h, "transformer")
        mb.box(-w / 2 - 0.05, w / 2 + 0.05, -d / 2 - 0.05, d / 2 + 0.05, h, h + 0.1, "transformer")  # lid flange
        for z in (0.9, 1.7):
            mb.box(-w / 2 - 0.04, w / 2 + 0.04, -d / 2 - 0.04, d / 2 + 0.04, z, z + 0.08, "transformer")   # stiffeners
        for sg in (-1, 1):                                                                           # radiator banks
            for k in range(9):
                x = -w / 2 + 0.3 + k * (w - 0.6) / 8
                ya, yb = sorted((sg * (d / 2 + 0.12), sg * (d / 2 + 0.72)))
                mb.box(x - 0.025, x + 0.025, ya, yb, 0.55, h - 0.2, "steel_light")
            ya, yb = sorted((sg * (d / 2), sg * (d / 2 + 0.72)))
            for z in (0.62, h - 0.32):
                mb.box(-w / 2 + 0.25, w / 2 - 0.25, ya, yb, z, z + 0.1, "transformer")               # headers
        # conservator on brackets, pipe down to the lid
        zc = h + 0.95
        mb.cyl((-w / 2 + 0.2, d / 2 - 0.25, zc), (w / 2 - 0.9, d / 2 - 0.25, zc), 0.32, "transformer", seg=12)
        for x in (-w / 2 + 0.5, w / 2 - 1.2):
            mb.box(x - 0.04, x + 0.04, d / 2 - 0.45, d / 2 - 0.05, h + 0.1, zc - 0.25, "steel")
        pipe(mb, [(w / 2 - 0.9, d / 2 - 0.25, zc - 0.2), (w / 2 - 0.6, d / 2 - 0.25, zc - 0.2), (w / 2 - 0.6, d / 2 - 0.25, h + 0.1)], 0.04, "steel_light", 6, False)
        tops = [bushing(mb, (x, -d / 2 + 0.45, h + 0.1), 1.25, 0.11, 5, (0, -0.25)) for x in (-0.9, 0.0, 0.9)]
        for x in (-0.6, 0.0, 0.6):
            bushing(mb, (w / 2 - 0.35, x * 0.9, h + 0.1), 0.45, 0.07, 2)
        mb.box(w / 2, w / 2 + 0.35, -0.5, 0.5, 0.6, 1.9, "building")                                 # control box
        panel(mb, "x", w / 2 + 0.35, 1, -0.42, 0.42, 0.7, 1.8, "door", 0.02)
        mb.cyl((-w / 2 - 0.02, 0.3, 0.45), (-w / 2 - 0.22, 0.3, 0.45), 0.06, "steel_light", seg=8)   # drain valve
        mb.cyl((-w / 2 - 0.16, 0.3, 0.45), (-w / 2 - 0.16, 0.3, 0.62), 0.09, "light_red", seg=8)
    return [Vector(c) + t for t in tops]


def substation(mb):
    """Power storage sub-station on a 22 x 9 m slab: storage building (x < 0), transformer bay with a
    busbar gantry (x > 0), fire wall between them, fence with a gate on the track side (+y)."""
    fence, MAT = G["fence"], G["MAT"]
    mb.box(-11, 11, -4.5, 4.5, -0.6, 0.0, "concrete")
    # ---- storage building
    bx0, bx1, by, bh = -10.0, -1.2, 3.0, 4.5
    mb.box(bx0 - 0.15, bx1 + 0.15, -by - 0.15, by + 0.15, 0.0, 0.25, "concrete_dark")
    mb.box(bx0, bx1, -by, by, 0.25, bh, "building")
    mb.hexa([(bx0 - 0.3, -by - 0.3, bh), (bx1 + 0.3, -by - 0.3, bh), (bx1 + 0.3, by + 0.3, bh), (bx0 - 0.3, by + 0.3, bh),
             (bx0 - 0.3, -by - 0.3, bh + 0.3), (bx1 + 0.3, -by - 0.3, bh + 0.3), (bx1 + 0.3, by + 0.3, bh + 0.55), (bx0 - 0.3, by + 0.3, bh + 0.55)], "roof")
    mb.box(bx0 - 0.35, bx1 + 0.35, -by - 0.42, -by - 0.3, bh + 0.05, bh + 0.2, "steel_light")        # gutter
    for x in (bx0 + 0.2, bx1 - 0.2):
        pipe(mb, [(x, -by - 0.36, bh + 0.05), (x, -by - 0.36, 0.3)], 0.05, "steel_light", 6, False)
    roller_door(mb, "y", by, 1, -7.4, 0.25, 3.0, 3.2)
    door(mb, "y", by, 1, -3.4, 0.25, 1.0, 2.1)
    warning_sign(mb, "y", by + 0.02, 1, -2.4, 1.5, 0.35)
    for c in (-8.2, -5.6, -3.0):
        louvre(mb, "y", -by, -1, c - 0.8, c + 0.8, 2.6, 3.6, 5)
    louvre(mb, "x", bx0, -1, -1.5, 1.5, 2.4, 3.6, 6)
    for xc in (-7.8, -3.6):                                                                          # roof cooling units
        mb.box(xc - 1.3, xc + 1.3, -1.2, 1.2, bh + 0.5, bh + 0.62, "steel")
        mb.box(xc - 1.2, xc + 1.2, -1.0, 1.0, bh + 0.62, bh + 1.55, "steel_light")
        louvre(mb, "y", -1.0, -1, xc - 1.0, xc + 1.0, bh + 0.8, bh + 1.4, 4)
        for dx in (-0.6, 0.6):
            mb.cyl((xc + dx, 0, bh + 1.55), (xc + dx, 0, bh + 1.68), 0.45, "bearing", seg=12)
    pipe(mb, [(-5.7, 0.0, bh + 1.0), (-5.7, 0.0, bh + 2.2)], 0.02, "steel_light", 6, False)          # lightning rod
    # ---- fire wall
    mb.box(-0.55, -0.25, -3.9, 3.9, 0.0, 5.6, "concrete")
    mb.box(-0.65, -0.15, -4.0, 4.0, 5.6, 5.75, "concrete_dark")
    # ---- transformer bay
    for (ax, bx_, ay, by_) in ((0.6, 7.4, -3.4, -3.2), (0.6, 7.4, 3.2, 3.4), (0.6, 0.8, -3.4, 3.4), (7.2, 7.4, -3.4, 3.4)):
        mb.box(ax, bx_, ay, by_, 0.0, 0.35, "concrete_dark")                                         # oil bund kerb
    tops = transformer(mb, (4.0, 0.3, 0.0))
    # busbar gantry over the bushings, droppers, and cable sealing ends at the wall
    gz = 6.3
    for x in (1.3, 6.7):
        mb.ibeam((x, -2.6, 0.35), (x, -2.6, gz), 0.22, 0.22, "steel_light", up=(1, 0, 0))
        mb.box(x - 0.25, x + 0.25, -2.85, -2.35, 0.35, 0.4, "steel")
    mb.ibeam((1.3, -2.6, gz), (6.7, -2.6, gz), 0.2, 0.26, "steel_light")
    for k, t in enumerate(tops):
        hang = Vector((t.x, -2.6, gz - 0.13))
        end = bushing(mb, hang - Vector((0, 0, 0.75)), 0.6, 0.08, 3)
        mb.cyl(t, hang - Vector((0, 0, 0.75)), 0.018, "coil_prop", seg=5, caps=False)
        mb.cyl((t.x, -2.6, gz + 0.2), (t.x, -2.6, gz + 0.13), 0.03, "steel", seg=5)
    for k, y in enumerate((-0.9, 0.0, 0.9)):                                                         # low-voltage cables to the building
        pipe(mb, [(5.6, y * 0.9 + 0.3, 3.3), (5.6, y + 0.3, 3.9), (0.0, y + 0.3, 4.6), (-1.2, y + 0.3, 4.2)], 0.035, "coil_prop", 5, False)
    for y in (-0.6, 0.3, 1.2):
        bushing(mb, (-1.12, y, 4.0), 0.3, 0.06, 2, (0.12, 0))
    mb.box(7.9, 9.9, -2.0, 0.0, 0.0, 0.12, "concrete_dark")                                          # auxiliary kiosk
    mb.box(8.0, 9.8, -1.9, -0.1, 0.12, 2.2, "building")
    mb.box(7.9, 9.9, -2.0, 0.0, 2.2, 2.3, "roof")
    door(mb, "y", -0.1, 1, 8.9, 0.12, 1.4, 1.9, canopy=False, lamp=True, leaves=2, step=False)
    louvre(mb, "x", 9.8, 1, -1.6, -0.4, 1.3, 1.9, 4)
    # ---- fence with a double gate on the track side, signs, yard light
    for (ax, bx_, ay, by_) in ((-10.8, 10.8, -4.3, -4.3), (-10.8, -10.8, -4.3, 4.3), (10.8, 10.8, -4.3, 4.3), (-10.8, 1.0, 4.3, 4.3), (6.0, 10.8, 4.3, 4.3)):
        n = max(1, int(round(math.hypot(bx_ - ax, by_ - ay) / 2.7)))
        for k in range(n + 1):
            px, py = ax + (bx_ - ax) * k / n, ay + (by_ - ay) * k / n
            mb.box(px - 0.04, px + 0.04, py - 0.04, py + 0.04, 0.0, 2.3, "steel_light")
        for zr in (0.15, 1.2, 2.1):
            mb.beam((ax, ay, zr), (bx_, by_, zr), 0.03, 0.03, "steel_light")
    for a, b in ((1.0, 3.5), (3.5, 6.0)):                                                            # gate leaves, ajar
        hinge, free = (a, b) if a == 1.0 else (b, a)
        ang = math.radians(18.0 if a == 1.0 else -18.0)
        with placed(mb, (hinge, 4.3, 0.0), ang):
            sx = 1.0 if free > hinge else -1.0
            for z in (0.12, 2.05):
                mb.beam((0, 0, z), (sx * 2.45, 0, z), 0.05, 0.05, "steel")
            for x in (0.0, sx * 2.45):
                mb.beam((x, 0, 0.1), (x, 0, 2.08), 0.05, 0.05, "steel")
            mb.beam((0, 0, 0.12), (sx * 2.45, 0, 2.05), 0.03, 0.03, "steel")
            for k in range(1, 6):
                mb.beam((sx * 2.45 * k / 6, 0, 0.12), (sx * 2.45 * k / 6, 0, 2.05), 0.02, 0.02, "steel_light")
            warning_sign(mb, "y", 0.03, 1, sx * 1.2, 1.1, 0.4)
    for x in (1.0, 6.0):
        mb.box(x - 0.08, x + 0.08, 4.22, 4.38, 0.0, 2.5, "steel")
    for x in (-8.0, -3.0, 8.5):
        warning_sign(mb, "y", 4.34, 1, x, 1.2, 0.4)
    mb.cyl((10.3, 3.8, 0.0), (10.3, 3.8, 6.0), 0.07, "steel_light", r1=0.05, seg=8)                  # yard light
    flood_unit(mb, (10.3, 3.7, 6.35), math.radians(-60.0), 40.0, 0.45, 0.34)
    mb.box(10.26, 10.34, 3.6, 3.85, 6.0, 6.05, "steel")


# ---------------------------------------------------------------- 7. cable trench (one 6.2 m unit, x along the track)
def cable_trench_extras(mb, L):
    """Lifting slots in the four lids, steel edge angles, one cable marker post, a pull-pit frame."""
    for k in range(4):
        xc = -L / 2 + (k + 0.5) * L / 4
        for dx in (-0.45, 0.45):
            mb.box(xc + dx - 0.07, xc + dx + 0.07, -0.025, 0.025, 0.07, 0.074, "bearing")
    for y in (-0.33, 0.33):
        mb.box(-L / 2, L / 2, y - 0.02, y + 0.02, 0.05, 0.078, "steel_light")
    mb.box(L / 2 - 0.5, L / 2 - 0.42, -0.5, -0.42, 0.05, 0.6, "marker")
    mb.box(L / 2 - 0.51, L / 2 - 0.41, -0.51, -0.41, 0.6, 0.63, "label")


# ---------------------------------------------------------------- 8. service stair (one 6.2 m unit)
def stair_extras(mb, L, w, treads, th, both_sides=True):
    """Toe boards, down-turned handrail ends, yellow nosings. treads: [(x_nose, z_nose)] in the unit
    frame, th the unit's pitch (the treads are level in the world, so the nosings are turned back)."""
    sides = (-1, 1) if both_sides else (-1,)
    for sg in sides:
        y = sg * (w / 2 - 0.05)
        mb.beam((-L / 2, y, 0.08), (L / 2, y, 0.08), 0.015, 0.12, "rail_yellow")
        for x, dx in ((-L / 2, 0.12), (L / 2, -0.12)):
            mb.beam((x + dx, y, 0.55), (x + dx, y, 1.1), 0.04, 0.04, "rail_yellow")
    for x, z in treads:
        with placed(mb, (x, 0.0, z), 0.0, th):
            mb.box(0.0, 0.05, -w / 2 + 0.08, w / 2 - 0.08, -0.004, 0.006, "marker")


# ---------------------------------------------------------------- 10. integration hall and control centre
def hall_extras(mb, x0, x1, y, h, g, door_w, door_h):
    """Integration hall close-up: ribbed door leaves and their floor rail, loading doors and
    personnel doors on the track side, annex windows and plant, gutters and downpipes, back wall
    louvres and roof ladder, corner obstruction lights, a concrete base course."""
    for sg in (-1, 1):                                                   # the two parked door leaves
        ya, yb = sorted((sg * (door_w / 2 + 0.3), sg * (door_w + 0.3)))
        for k in range(7):
            yy = ya + (yb - ya) * k / 6
            mb.box(x1 + 0.8, x1 + 0.95, yy - 0.12, yy + 0.12, g + 0.3, door_h - 0.2, "building_dark")
        for z in (g + 0.3, door_h * 0.5, door_h - 0.5):
            mb.box(x1 + 0.8, x1 + 0.92, ya, yb, z, z + 0.3, "building_dark")
        for k in range(3):                                               # leaf wheels
            yy = ya + (yb - ya) * (k + 0.5) / 3
            mb.box(x1 + 0.2, x1 + 0.7, yy - 0.4, yy + 0.4, g, g + 0.3, "bearing")
    mb.box(x1 + 0.35, x1 + 0.55, -door_w - 1.0, door_w + 1.0, g, g + 0.03, "rail")        # flush floor rail
    for sg in (-1, 1):                                                   # base course, gutter, downpipes
        panel(mb, "y", sg * y, sg, x0, x1, g, g + 1.2, "concrete", 0.12)
        ya, yb = sorted((sg * (y + 0.5), sg * (y + 0.85)))
        mb.box(x0 - 0.5, x1 + 0.5, ya, yb, h + 0.15, h + 0.4, "steel_light")
        for k in range(9):
            xp = x0 + 0.5 + (x1 - x0 - 1.0) * k / 8
            mb.cyl((xp + 0.5, sg * (y + 0.68), h + 0.15), (xp + 0.5, sg * (y + 0.68), g + 0.2), 0.09, "steel_light", seg=6, caps=False)
    panel(mb, "x", x0, -1, -y, y, g, g + 1.2, "concrete", 0.12)
    # track side (-y): loading doors with bollards, personnel doors, signs, wall lights
    for xc in (x0 + 30.0, x0 + 63.0):
        roller_door(mb, "y", -y - 0.5, -1, xc, g, 5.0, 5.5, ribs=9)
        for dx in (-3.0, 3.0):
            mb.cyl((xc + dx, -y - 1.6, g), (xc + dx, -y - 1.6, g + 1.0), 0.09, "marker", seg=8)
    for xc in (x0 + 6.6, x0 + 46.5, x1 - 6.0):
        door(mb, "y", -y, -1, xc, g, 1.1, 2.2)
        warning_sign(mb, "y", -y - 0.02, -1, xc + 1.2, g + 1.5, 0.35)
    for k in range(8):
        xp = x0 + 6.2 + (x1 - x0 - 1.0) * k / 8
        flood_unit(mb, (xp, -y - 0.75, 12.0), 0.0, 55.0, 0.5, 0.36)
        mb.box(xp - 0.04, xp + 0.04, -y - 0.75, -y, 11.95, 12.03, "steel")
    # annex (offices, clean room) on the far side: windows, door, roof plant and parapet
    ax0, ax1, ay, ah = x0 + 10, x0 + 50, y + 14, 10.0
    for z in (g + 1.6, g + 5.0, 7.6):
        windows(mb, "y", ay, 1, ax0 + 2, ax1 - 2, z, 1.5, 14)
        windows(mb, "x", ax0, -1, y + 2, ay - 2, z, 1.5, 4)
        windows(mb, "x", ax1, 1, y + 2, ay - 2, z, 1.5, 4)
    door(mb, "y", ay, 1, (ax0 + ax1) / 2, g, 2.0, 2.3, leaves=2)
    for (a, b, c_, d) in ((ax0, ax1, ay - 0.3, ay), (ax0, ax0 + 0.3, y, ay), (ax1 - 0.3, ax1, y, ay)):
        mb.box(a, b, c_, d, ah, ah + 0.7, "building_dark")
    for xc in (ax0 + 8, ax0 + 20, ax0 + 32):
        mb.box(xc - 2.0, xc + 2.0, y + 4.0, y + 7.0, ah, ah + 0.15, "steel")
        mb.box(xc - 1.8, xc + 1.8, y + 4.2, y + 6.8, ah + 0.15, ah + 1.7, "steel_light")
        louvre(mb, "y", y + 6.8, 1, xc - 1.5, xc + 1.5, ah + 0.4, ah + 1.4, 5)
        for dx in (-0.9, 0.9):
            mb.cyl((xc + dx, y + 5.5, ah + 1.7), (xc + dx, y + 5.5, ah + 1.85), 0.6, "bearing", seg=12)
    pipe(mb, [(ax0 + 37, y + 9.0, ah), (ax0 + 37, y + 9.0, ah + 3.5)], 0.25, "steel_light", 10, False)       # flue
    mb.cyl((ax0 + 37, y + 9.0, ah + 3.5), (ax0 + 37, y + 9.0, ah + 3.8), 0.4, "steel", r1=0.1, seg=10)
    # back wall: high louvres, door, caged ladder to the roof
    for yc in (-12.0, -4.0, 4.0, 12.0):
        louvre(mb, "x", x0, -1, yc - 2.5, yc + 2.5, h - 6.0, h - 3.0, 7)
    door(mb, "x", x0, -1, 8.0, g, 1.1, 2.2)
    cage_ladder(mb, (x0, -15.0, g), (x0, -15.0, h + 0.6), (-1, 0, 0), 2.6, 2.4)
    for xr in (x0 + 1, x1 - 1):                                          # obstruction lights at the roof corners
        for yr in (-y + 1, y - 1):
            mb.sphere((xr, yr + 0.2, h + 0.75), 0.16, "light_red", seg=8, rings=5)


def control_centre_extras(mb, g):
    """Control centre: window mullions, end and rear windows, entrance, roof plant, antenna mast
    with cross-arms, penthouse glazing, escape ladder, base course."""
    for k in range(17):                                                  # mullions over the three ribbons
        x = -20.0 + 40.0 * k / 16
        panel(mb, "y", -12.55, -1, x - 0.06, x + 0.06, 2.3, 11.7, "steel_light", 0.16)
    for z in (2.5, 6.5, 10.0):
        panel(mb, "y", -12.55, -1, -20.0, 20.0, z - 0.12, z, "steel_light", 0.12)
        for sg in (-1, 1):
            windows(mb, "x", sg * 20.0, sg, -10.0, 10.0, z, 1.5, 8)
    for z in (6.5, 10.0):
        windows(mb, "y", 12.5, 1, -17.0, -4.0, z, 1.5, 6)
        windows(mb, "y", 12.5, 1, 4.0, 17.0, z, 1.5, 6)
    for sg in (-1, 1):
        panel(mb, "y", sg * 12.5, sg, -20.0, 20.0, g, g + 1.0, "concrete_dark", 0.1)
        panel(mb, "x", sg * 20.0, sg, -12.5, 12.5, g, g + 1.0, "concrete_dark", 0.1)
    door(mb, "y", 12.6, 1, 0.0, g, 2.4, 2.4, leaves=2)                   # main entrance behind the blast wall
    mb.box(-3.0, 3.0, 12.5, 15.0, g + 2.9, g + 3.1, "steel")
    for x in (-2.8, 2.8):
        mb.cyl((x, 14.8, g), (x, 14.8, g + 2.9), 0.08, "steel_light", seg=8)
    door(mb, "x", 20.0, 1, -9.0, g, 1.0, 2.1)
    cage_ladder(mb, (20.0, 9.0, g), (20.0, 9.0, 12.6), (1, 0, 0), 2.6, 2.4)
    # roof: parapet kerb, plant, penthouse glazing and door
    for (a, b, c_, d) in ((-20, 20, -12.5, -12.2), (-20, 20, 12.2, 12.5), (-20, -19.7, -12.5, 12.5), (19.7, 20, -12.5, 12.5)):
        mb.box(a, b, c_, d, 12.0, 12.35, "concrete_dark")
    for xc in (-16.0, -11.5, 14.5):
        yc = 7.0 if xc < 0 else -7.5
        mb.box(xc - 1.7, xc + 1.7, yc - 1.3, yc + 1.3, 12.0, 12.15, "steel")
        mb.box(xc - 1.5, xc + 1.5, yc - 1.1, yc + 1.1, 12.15, 13.5, "steel_light")
        louvre(mb, "y", yc - 1.1, -1, xc - 1.2, xc + 1.2, 12.4, 13.3, 5)
        mb.cyl((xc, yc, 13.5), (xc, yc, 13.65), 0.8, "bearing", seg=12)
    windows(mb, "y", -6.0, -1, -5.0, 5.0, 13.6, 1.6, 6)
    windows(mb, "x", -6.0, -1, -5.0, 5.0, 13.6, 1.6, 6)
    windows(mb, "x", 6.0, 1, -5.0, 5.0, 13.6, 1.6, 6)
    door(mb, "y", 6.0, 1, 3.0, 12.0, 1.0, 2.1, canopy=False, step=False)
    mb.box(-6.3, 6.3, -6.3, 6.3, 16.0, 16.25, "roof")
    # antenna mast: cross-arms with panel antennas, drums, a red light; two whips on the penthouse
    for z, L in ((20.0, 1.6), (24.0, 1.3), (28.0, 1.0)):
        for a in (0.0, math.pi / 2):
            d = Vector((math.cos(a), math.sin(a), 0)) * L
            mb.beam(Vector((10, 0, z)) - d, Vector((10, 0, z)) + d, 0.06, 0.06, "steel_light")
            for sg in (-1, 1):
                p = Vector((10, 0, z)) + d * sg
                mb.box(p.x - 0.12, p.x + 0.12, p.y - 0.12, p.y + 0.12, z - 0.9, z + 0.9, "tank")
    for z, a in ((22.0, 0.6), (26.0, 2.4)):
        d = Vector((math.cos(a), math.sin(a), 0))
        mb.cyl(Vector((10, 0, z)) + d * 0.3, Vector((10, 0, z)) + d * 0.75, 0.55, "tank", seg=12)
    mb.sphere((10, 0, 30.15), 0.18, "light_red", seg=8, rings=5)
    for k in range(3):                                                   # mast guys to the roof
        a = 2 * math.pi * k / 3 + 0.5
        mb.cyl((10, 0, 24.0), (10 + 7.0 * math.cos(a), 7.0 * math.sin(a), 12.35), 0.015, "steel_light", seg=4, caps=False)
    for (x, y_) in ((-5.0, -5.0), (5.0, 5.0)):
        mb.cyl((x, y_, 16.25), (x, y_, 21.5), 0.03, "steel_light", r1=0.01, seg=6)
    mb.cyl((2.0, -3.0, 16.25), (2.0, -3.0, 17.2), 0.12, "steel_light", seg=8)                              # second dish
    mb.cyl((2.0, -3.0, 17.2), (2.6, -3.9, 17.9), 0.12, "tank", r1=1.3, seg=16, caps=False)


# ---------------------------------------------------------------- 11. tunnel portal
def portal_extras(mb, d, half_w, wall_top, r, t, ln, found):
    """Portal face: raised arch ring and jambs, short wing walls, coping drain and downpipes, crest
    rail, number plate, signal posts, lamps along the crown inside. d as build_tunnel_portal."""
    xf, s = -1.5 * d, -d                    # outer face plane and the way it faces
    n = 12

    def pt(a, rr, x):
        return (x, rr * math.cos(a), wall_top + rr * math.sin(a))
    xa, xb = xf, xf + s * 0.3
    for k in range(n):
        a0, a1 = math.pi * k / n, math.pi * (k + 1) / n
        mb.hexa([pt(a0, r, xa), pt(a0, r, xb), pt(a1, r, xb), pt(a1, r, xa),
                 pt(a0, r + 0.7, xa), pt(a0, r + 0.7, xb), pt(a1, r + 0.7, xb), pt(a1, r + 0.7, xa)], "concrete_dark")
    for sg in (-1, 1):
        panel(mb, "x", xf, s, sg * half_w, sg * (half_w + 0.7), -found, wall_top, "concrete_dark", 0.3)
        # wing wall: steps down and out, away from the hill
        y0, y1 = sg * 13.0, sg * 16.5
        xe = xf + s * 9.0
        mb.hexa([(xf, y0, -6.0), (xe, y1, -6.0), (xe, y1 + sg * 0.9, -6.0), (xf, y0 + sg * 0.9, -6.0),
                 (xf, y0, 14.0), (xe, y1, 3.0), (xe, y1 + sg * 0.9, 3.0), (xf, y0 + sg * 0.9, 14.0)], "concrete")
        mb.beam((xf, y0 + sg * 0.45, 14.2), (xe, y1 + sg * 0.45, 3.2), 1.2, 0.3, "concrete_dark")
        pipe(mb, [(xf + s * 0.2, sg * 11.0, 14.0), (xf + s * 0.2, sg * 11.0, -found + 0.2)], 0.12, "steel_light", 8, False)
        # signal post beside the opening
        px = xf + s * 2.0
        mb.cyl((px, sg * 6.2, -found), (px, sg * 6.2, 4.6), 0.07, "steel_light", seg=8)
        mb.box(px - 0.12, px + 0.12, sg * 6.2 - 0.25, sg * 6.2 + 0.25, 4.6, 5.9, "bearing")
        mb.sphere((px + s * 0.13, sg * 6.2, 5.5), 0.14, "light_red", seg=8, rings=5)
        mb.sphere((px + s * 0.13, sg * 6.2, 5.0), 0.14, "light_white", seg=8, rings=5)
    lo, hi = sorted((xf + s * 0.3, xf - s * 0.3))
    mb.box(lo, hi, -13.0, 13.0, 14.8, 14.84, "grating")                  # coping drain
    handrail(mb, [(xf - s * 0.2, -13.2, 14.8), (xf - s * 0.2, 13.2, 14.8)], 1.1, "steel_light", 2.2)
    panel(mb, "x", xf, s, -1.6, 1.6, wall_top + r + 1.6, wall_top + r + 2.6, "label", 0.05)
    panel(mb, "x", xf + s * 0.05, s, -1.5, 1.5, wall_top + r + 1.7, wall_top + r + 2.5, "marker", 0.03)
    for k in range(5):                                                   # crown lamps inside the lining
        x = d * (2.0 + k * 4.5)
        mb.box(x - 0.5, x + 0.5, -0.15, 0.15, wall_top + r - 0.12, wall_top + r - 0.02, "bearing")
        mb.box(x - 0.45, x + 0.45, -0.12, 0.12, wall_top + r - 0.15, wall_top + r - 0.12, "light_white")
    for sg in (-1, 1):                                                   # cable trays along the lining
        ya, yb = sorted((sg * (half_w - 0.35), sg * (half_w - 0.05)))
        mb.box(min(0, d * ln), max(0, d * ln), ya, yb, 4.6, 4.68, "steel_light")


# ---------------------------------------------------------------- 12. access ramps and plinths
def ramp_extras(mb, secs):
    """Kerb and handrail down both sides of an access ramp, a stop line at its top.
    secs: [(a, b, top, bottom)] with a, b the two edge points (x, y) of each cross-section."""
    up = Vector((0, 0, 1))
    for side in (0, 1):
        pts = [Vector((*s[side], s[2])) for s in secs]
        inward = [(Vector((*s[1 - side], s[2])) - Vector((*s[side], s[2]))).normalized() for s in secs]
        for k in range(len(pts) - 1):
            a, b = pts[k] + inward[k] * 0.2, pts[k + 1] + inward[k + 1] * 0.2
            mb.beam(a + up * 0.2, b + up * 0.2, 0.4, 0.3, "concrete_dark")
            mb.beam(a + up * 1.3, b + up * 1.3, 0.05, 0.05, "rail_yellow")
            mb.beam(a + up * 0.82, b + up * 0.82, 0.035, 0.035, "rail_yellow")
            mb.beam(a + up * 0.35, a + up * 1.3, 0.05, 0.05, "rail_yellow")
        e = pts[-1] + inward[-1] * 0.2
        mb.beam(e + up * 0.35, e + up * 1.3, 0.05, 0.05, "rail_yellow")
    a, b = Vector((*secs[0][0], secs[0][2])), Vector((*secs[0][1], secs[0][2]))
    along = (Vector((*secs[1][0], 0)) - Vector((*secs[0][0], 0))).normalized()
    mb.beam(a + (b - a) * 0.08 + along * 1.0 + up * 0.07, b + (a - b) * 0.08 + along * 1.0 + up * 0.07, 0.4, 0.012, "tank")


def plinth_extras(mb, x, y, hx, hy, top, bottom, ground):
    """Equipment plinth: a coping, a drain spout, and steps on the track side (+y) where it stands
    more than a step above the ground."""
    mb.box(x - hx - 0.12, x + hx + 0.12, y - hy - 0.12, y + hy + 0.12, top - 0.22, top + 0.02, "concrete")
    mb.cyl((x - hx + 0.6, y - hy - 0.12, top - 0.4), (x - hx + 0.6, y - hy - 0.45, top - 0.45), 0.06, "steel_light", seg=6)
    xs = x + hx - 1.5
    gnd = ground(xs + 0.6, y + hy + 1.0)
    n = min(16, int((top - gnd) / 0.19))
    if n < 1:
        return
    for i in range(n):
        mb.box(xs, xs + 1.2, y + hy + 0.12 + i * 0.28, y + hy + 0.12 + (i + 1) * 0.28, bottom, top - (i + 1) * 0.19, "concrete")
    run = n * 0.28
    up = Vector((0, 0, 1))
    for xx in (xs + 0.04, xs + 1.16):
        a = Vector((xx, y + hy + 0.12, top))
        b = Vector((xx, y + hy + 0.12 + run, top - n * 0.19))
        mb.beam(a + up * 1.0, b + up * 1.0, 0.045, 0.045, "rail_yellow")
        mb.beam(a, a + up * 1.0, 0.045, 0.045, "rail_yellow")
        mb.beam(b, b + up * 1.0, 0.045, 0.045, "rail_yellow")


# ---------------------------------------------------------------- 13. yard buffer and track end
def yard_buffer_extras(mb, top, zb, tr_w):
    """Carrier return stop: anchor heads on the block, rail and ladder, hydraulic power pack with
    accumulators piped to the two buffers, rod gaiters, drip tray, striped head plates."""
    for sg in (-1, 1):
        for xk in (-8.6, -6.6, -4.6, -2.6):
            for z in (0.4, 2.2):
                panel(mb, "y", sg * 4.2, sg, xk - 0.3, xk + 0.3, z - 0.3, z + 0.3, "steel", 0.05)
                mb.cyl((xk, sg * 4.25, z), (xk, sg * 4.45, z), 0.14, "anchor", seg=8)
    handrail(mb, [(-1.6, -4.1, top), (-10.2, -4.1, top), (-10.2, 4.1, top), (-1.6, 4.1, top)], 1.1, "rail_yellow", 2.1, True)
    cage_ladder(mb, (-5.8, -4.2, -1.5), (-5.8, -4.2, top + 1.0), (0, -1, 0), 2.6, 2.2)
    # power pack on the block: reservoir, motor, three accumulator bottles
    mb.box(-9.0, -6.2, 0.6, 2.8, top, top + 0.12, "steel")
    mb.box(-8.9, -7.3, 0.8, 2.6, top + 0.12, top + 1.3, "transformer")
    mb.cyl((-6.9, 1.7, top + 0.45), (-6.3, 1.7, top + 0.45), 0.28, "steel", seg=12)
    for k in range(3):
        yy = 0.9 + k * 0.8
        mb.cyl((-9.4, yy, top), (-9.4, yy, top + 1.9), 0.2, "tank", seg=10)
        mb.sphere((-9.4, yy, top + 1.9), 0.2, "tank", seg=10, rings=5)
        pipe(mb, [(-9.4, yy, top + 0.3), (-9.0, yy, top + 0.3)], 0.03, "steel_light", 6, False)
    for yb in (-0.85, 0.85):
        pipe(mb, [(-7.3, 1.7 + yb * 0.3, top + 0.5), (-1.9, 1.7 + yb * 0.3, top + 0.5), (-1.9, yb, top + 0.5), (-1.35, yb, top + 0.5),
                  (-1.35, yb, zb + 0.45), (-0.9, yb, zb + 0.4)], 0.045, "steel_light", 6, False)
        for k in range(5):                                               # rod gaiter
            mb.cyl((2.7 + k * 0.5, yb, zb), (2.82 + k * 0.5, yb, zb), 0.25, "bearing", seg=10)
        panel(mb, "x", 5.75, 1, yb - 0.5, yb + 0.5, zb - 0.5, zb + 0.5, "label", 0.02)
        panel(mb, "x", 5.77, 1, yb - 0.4, yb + 0.4, zb - 0.12, zb + 0.12, "marker", 0.02)
    mb.box(-1.4, 2.8, -1.5, 1.5, zb - 0.75, zb - 0.68, "grating")
    warning_sign(mb, "x", -1.48, 1, -3.2, top - 2.0, 0.6)
    warning_sign(mb, "x", -1.48, 1, 3.2, top - 2.0, 0.6)


def track_end_extras(mb, tr_floor, tr_w):
    """End of the decelerator: tank saddle, ladders and rails, chevron board on the end block, a
    fill main and a drain main along the outside of the trough with a valve at every dam, a pump
    skid beside the block. Nothing stands above the trough walls (the carrier runs over them)."""
    # header tank: saddle ring, straps, cone roof, level gauge, ladder
    mb.cyl((26, 0, 8.0), (26, 0, 8.25), 3.15, "steel", seg=24)
    for k in range(8):
        a = 2 * math.pi * (k + 0.5) / 8
        cx, cy = 26 + 3.0 * math.cos(a), 3.0 * math.sin(a)
        mb.box(cx - 0.12, cx + 0.12, cy - 0.12, cy + 0.12, 8.0, 12.0, "steel")
    mb.cyl((26, 0, 12.0), (26, 0, 12.5), 3.0, "tank", r1=0.5, seg=24)
    cage_ladder(mb, (26, -3.05, 8.0), (26, -3.05, 12.6), (0, -1, 0), 2.6, 1.8)
    pipe(mb, [(28.4, 1.9, 8.3), (28.4, 1.9, 11.8)], 0.04, "glass", 6, True)
    handrail(mb, [(20.1, -5.9, 8.0), (31.9, -5.9, 8.0), (31.9, 5.9, 8.0), (20.1, 5.9, 8.0), (20.1, 2.2, 8.0)], 1.1, "rail_yellow", 2.4, True)
    cage_ladder(mb, (30.0, -6.0, -2.0), (30.0, -6.0, 9.0), (0, -1, 0), 2.6, 2.2)
    for k in range(6):                                                   # chevron board on the stop face
        y0 = -5.4 + k * 1.8
        panel(mb, "x", 20.0, -1, y0, y0 + 0.9, 3.4, 7.2, "marker", 0.04)
        panel(mb, "x", 20.0, -1, y0 + 0.9, y0 + 1.8, 3.4, 7.2, "label", 0.04)
    # fill main (-y) and drain main (+y) outside the trough walls, a stub and a valve at each dam
    for sg, z, r, mat in ((-1, 1.25, 0.16, "steel_light"), (1, 0.45, 0.2, "steel")):
        y = sg * (tr_w / 2 + 0.45)
        pipe(mb, [(-121.0, y, z), (19.0, y, z)], r, mat, 8, True)
        for xd in range(-115, 20, 10):
            mb.cyl((xd, y, z), (xd, sg * tr_w / 2, z), r * 0.6, mat, seg=6, caps=False)
            mb.cyl((xd, y, z), (xd, y, z + r + 0.25), 0.03, "steel", seg=5)
            mb.cyl((xd, y, z + r + 0.22), (xd, y, z + r + 0.27), 0.14, "light_red", seg=8)
        for xs in range(-110, 20, 20):                                   # pipe saddles
            mb.box(xs - 0.1, xs + 0.1, y - r - 0.05, y + r + 0.05, 0.0, z - r, "concrete_dark")
    pipe(mb, [(19.0, -(tr_w / 2 + 0.45), 1.25), (19.0, -7.2, 1.25), (22.0, -7.2, 1.25)], 0.16, "steel_light", 8, False)
    pipe(mb, [(19.0, tr_w / 2 + 0.45, 0.45), (19.0, 7.2, 0.45), (22.0, 7.2, 0.45)], 0.2, "steel", 8, False)
    # pump skid on a bracket block against the south face of the end block, riser to the tank
    mb.box(22.0, 27.0, -8.3, -6.0, -2.0, 0.0, "concrete_dark")
    mb.box(21.5, 27.5, -8.4, -6.0, 0.0, 0.25, "steel")
    for xc in (23.0, 25.8):
        mb.cyl((xc - 0.7, -7.2, 0.8), (xc + 0.5, -7.2, 0.8), 0.38, "transformer", seg=12)
        mb.cyl((xc + 0.5, -7.2, 0.8), (xc + 0.95, -7.2, 0.8), 0.3, "steel", seg=12)
        mb.box(xc - 0.8, xc + 1.0, -7.6, -6.8, 0.25, 0.4, "steel")
    pipe(mb, [(22.0, -7.2, 1.25), (22.3, -7.2, 0.8)], 0.16, "steel_light", 8, False)
    pipe(mb, [(26.8, -7.2, 0.8), (27.2, -7.2, 0.8), (27.2, -7.2, 9.0), (27.2, -2.4, 9.0)], 0.16, "steel_light", 8, True)
    mb.box(27.9, 29.3, -6.5, -6.0, 0.25, 2.0, "building")                # motor starter panel
    panel(mb, "y", -6.5, -1, 28.0, 29.2, 0.35, 1.9, "door", 0.02)
    handrail(mb, [(21.6, -8.3, 0.25), (27.4, -8.3, 0.25)], 1.1, "rail_yellow", 1.9, True)


# ---------------------------------------------------------------- 9. airfield buildings (own frame: x along the apron, front at y = 0 facing -y)
def fire_station_extras(mb):
    """Fire station: sectional doors with a glazed row, sign band, bay lights and bollards, watch
    room on the roof corner, side door and windows, siren, foam tank with its pipe, downpipes."""
    for k in range(4):
        x = -18.0 + k * 9.5
        for j in range(1, 6):
            panel(mb, "y", -0.1, -1, x, x + 7.5, j * 1.0 - 0.04, j * 1.0 + 0.04, "label", 0.03)
        panel(mb, "y", -0.1, -1, x + 0.5, x + 7.0, 3.15, 3.85, "glass", 0.035)
        panel(mb, "y", -0.25, -1, x + 3.25, x + 4.25, 6.25, 6.4, "light_white", 0.1)
        for xb in (x - 0.15, x + 7.65):
            mb.cyl((xb, -1.0, 0.06), (xb, -1.0, 1.1), 0.1, "marker", seg=8)
    panel(mb, "y", 0.0, -1, -20.0, 20.0, 6.7, 7.6, "label", 0.06)
    panel(mb, "y", -0.06, -1, -8.0, 8.0, 6.95, 7.35, "paint_white", 0.02)
    # watch room over the left corner
    mb.box(-22.0, -15.0, 0.0, 7.0, 8.4, 8.9, "building_dark")
    for (ax, f, sg, a0, a1) in (("y", 0.0, -1, -21.6, -15.4), ("x", -22.0, -1, 0.4, 6.6), ("x", -15.0, 1, 0.4, 6.6), ("y", 7.0, 1, -21.6, -15.4)):
        windows(mb, ax, f, sg, a0, a1, 8.9, 2.2, 4, "steel")
    mb.box(-22.4, -14.6, -0.4, 7.4, 11.1, 11.4, "roof")
    for (x, y) in ((-22.0, 0.0), (-15.0, 0.0), (-22.0, 7.0), (-15.0, 7.0)):
        mb.box(x - 0.12, x + 0.12, y - 0.12, y + 0.12, 8.9, 11.1, "steel")
    mb.cyl((-18.5, 3.5, 11.4), (-18.5, 3.5, 13.0), 0.04, "steel_light", seg=6)
    mb.sphere((-18.5, 3.5, 13.1), 0.15, "light_red", seg=8, rings=5)
    # sides and rear
    door(mb, "x", 22.0, 1, 5.0, 0.0, 1.1, 2.2)
    for sg in (-1, 1):
        windows(mb, "x", sg * 22.0, sg, 10.0, 26.0, 4.6, 1.5, 6)
        windows(mb, "x", sg * 22.0, sg, 10.0, 26.0, 1.3, 1.5, 6)
        panel(mb, "x", sg * 22.0, sg, 0.0, 30.0, 0.0, 0.9, "concrete", 0.1)
        for y in (0.4, 29.6):
            pipe(mb, [(sg * 22.2, y, 8.0), (sg * 22.2, y, 0.2)], 0.07, "steel_light", 6, False)
    windows(mb, "y", 30.0, 1, -18.0, 18.0, 4.6, 1.5, 12)
    roller_door(mb, "y", 30.0, 1, 12.0, 0.0, 4.0, 4.0)
    door(mb, "y", 30.0, 1, -14.0, 0.0, 1.1, 2.2)
    # siren on the existing mast, roof unit louvres
    mb.cyl((19.0, 26.0, 13.6), (19.0, 26.0, 14.3), 0.45, "sign_red", r1=0.25, seg=10)
    mb.cyl((19.0, 26.0, 13.0), (19.0, 26.0, 13.6), 0.25, "sign_red", r1=0.45, seg=10)
    louvre(mb, "y", 25.0, -1, 17.8, 20.2, 8.6, 9.4, 4)
    # foam concentrate tank beside the station
    mb.box(23.5, 28.5, 16.0, 21.0, 0.0, 0.25, "concrete_dark")
    mb.cyl((26.0, 18.5, 0.25), (26.0, 18.5, 5.5), 2.0, "tank", seg=20)
    mb.cyl((26.0, 18.5, 5.5), (26.0, 18.5, 5.9), 2.0, "tank", r1=0.3, seg=20)
    cage_ladder(mb, (26.0, 16.5, 0.25), (26.0, 16.5, 5.8), (0, -1, 0), 2.6, 1.6)
    pipe(mb, [(24.0, 18.5, 0.8), (22.6, 18.5, 0.8), (22.6, 18.5, 2.0), (22.1, 18.5, 2.0)], 0.1, "sign_red", 8, True)


def terminal_extras(mb):
    """Operations building: mullions and spandrels on the glazing, entrance doors and sign under the
    canopy, side and rear windows, loading dock, roof parapet, plant louvres, stair head, flagpoles."""
    for k in range(17):
        x = -38.0 + 76.0 * k / 16
        if k % 2:
            panel(mb, "y", -0.12, -1, x - 0.05, x + 0.05, 1.2, 8.0, "steel_light", 0.1)
    for z in (1.2, 4.2, 5.6, 8.0):
        panel(mb, "y", -0.12, -1, -38.0, 38.0, z - 0.06, z + 0.06, "steel_light", 0.1)
    for xc in (-3.0, 3.0):
        door(mb, "y", -0.12, -1, xc, 0.0, 2.2, 2.4, mat="glass", canopy=False, lamp=False, leaves=2, step=False)
    panel(mb, "y", -6.0, -1, -8.0, 8.0, 4.8, 5.9, "label", 0.08)
    panel(mb, "y", -6.08, -1, -6.0, 6.0, 5.1, 5.6, "paint_white", 0.02)
    for x in (-8.5, 8.5):
        mb.box(x - 0.35, x + 0.35, -5.85, -5.15, 0.0, 0.3, "concrete_dark")
    panel(mb, "y", 0.0, -1, -40.0, 40.0, 0.0, 0.8, "concrete", 0.14)
    for sg in (-1, 1):
        for z in (1.4, 5.8):
            windows(mb, "x", sg * 40.0, sg, 4.0, 36.0, z, 1.8, 10)
        panel(mb, "x", sg * 40.0, sg, 0.0, 40.0, 0.0, 0.8, "concrete", 0.14)
        door(mb, "x", sg * 40.0, sg, 2.0, 0.0, 1.0, 2.1)
        for y in (0.5, 39.5):
            pipe(mb, [(sg * 40.25, y, 9.0), (sg * 40.25, y, 0.2)], 0.08, "steel_light", 6, False)
    for z in (1.4, 5.8):
        windows(mb, "y", 40.0, 1, -36.0, 6.0, z, 1.8, 14)
    for xc in (16.0, 26.0):                                              # rear loading dock
        roller_door(mb, "y", 40.0, 1, xc, 1.1, 4.0, 4.0)
    mb.box(11.0, 31.0, 40.0, 43.5, 0.0, 1.1, "concrete")
    mb.box(11.0, 31.0, 40.0, 44.5, 5.6, 5.8, "roof")
    for x in (11.3, 30.7):
        mb.cyl((x, 44.2, 0.0), (x, 44.2, 5.6), 0.1, "steel_light", seg=8)
    for i in range(5):                                                   # dock steps
        mb.box(9.5 + i * 0.3, 9.8 + i * 0.3, 40.0, 41.5, 0.0, (i + 1) * 0.22, "concrete")
    # roof: parapet, plant, stair head, antennas
    for (a, b, c_, d) in ((-40.3, 40.3, -0.3, 0.0), (-40.3, 40.3, 40.0, 40.3), (-40.3, -40.0, -0.3, 40.3), (40.0, 40.3, -0.3, 40.3)):
        mb.box(a, b, c_, d, 9.5, 10.2, "building_dark")
    for x in (-30.0, -10.0, 10.0, 30.0):
        louvre(mb, "y", 14.0, -1, x - 1.7, x + 1.7, 9.8, 10.8, 5)
        for dx in (-1.0, 1.0):
            mb.cyl((x + dx, 16.0, 11.0), (x + dx, 16.0, 11.15), 0.7, "bearing", seg=12)
    mb.box(-4.0, 4.0, 26.0, 32.0, 9.5, 12.3, "building")
    mb.box(-4.2, 4.2, 25.8, 32.2, 12.3, 12.5, "roof")
    door(mb, "y", 26.0, -1, 0.0, 9.5, 1.0, 2.1, canopy=False, step=False)
    for (x, y) in ((-25.0, 30.0), (-20.0, 34.0)):
        mb.cyl((x, y, 9.5), (x, y, 16.0), 0.04, "steel_light", r1=0.012, seg=6)
    for x in (-13.0, -15.5, -18.0):                                      # flagpoles by the entrance
        mb.box(x - 0.3, x + 0.3, -9.3, -8.7, 0.0, 0.25, "concrete_dark")
        mb.cyl((x, -9.0, 0.25), (x, -9.0, 11.0), 0.07, "steel_light", r1=0.04, seg=8)
        mb.sphere((x, -9.0, 11.05), 0.09, "steel_light", seg=6, rings=4)
    for x in (-6.0, -2.0, 2.0, 6.0):
        mb.cyl((x, -7.2, 0.0), (x, -7.2, 0.9), 0.09, "marker", seg=8)


def hangar_extras(mb, W2, D, H, DH):
    """Hangar: ribbed door leaves, side doors with canopies, high louvres, base course, corner lights."""
    for sg in (-1.0, 1.0):
        for k in range(2):
            xa, xb = sorted((sg * (W2 + 2.0 + k * 26.0), sg * (W2 + 27.0 + k * 26.0)))
            y0 = -0.9 - k * 0.7
            for j in range(6):
                x = xa + (xb - xa) * j / 5
                mb.box(x - 0.15, x + 0.15, y0 - 0.4, y0 - 0.25, 0.5, DH, "building_dark")
            for z in (0.5, DH * 0.5, DH - 0.6):
                mb.box(xa, xb, y0 - 0.36, y0 - 0.25, z, z + 0.4, "building_dark")
            panel(mb, "y", y0 - 0.25, -1, xa + 2.0, xb - 2.0, DH * 0.62, DH * 0.72, "glass", 0.03)
        for y in (20.6, 62.0):
            door(mb, "x", sg * W2, sg, y if sg > 0 else y + 4.0, 0.15, 1.1, 2.2)
        for y in (14.0, 42.0, 70.0):
            louvre(mb, "x", sg * W2, sg, y - 3.0, y + 3.0, H - 6.0, H - 3.0, 7)
        panel(mb, "x", sg * W2, sg, 0.0, D, 0.15, 1.3, "concrete", 0.15)
        for y in (0.5, D - 0.5):
            mb.sphere((sg * (W2 - 0.5), y, H + 0.65), 0.25, "light_red", seg=8, rings=5)
    panel(mb, "y", D, 1, -W2, W2, 0.15, 1.3, "concrete", 0.15)
    for x in (-40.0, 0.0, 40.0):
        louvre(mb, "y", D, 1, x - 4.0, x + 4.0, H - 7.0, H - 3.5, 8)
    roller_door(mb, "y", D, 1, -20.0, 0.15, 6.0, 6.0, ribs=9)
    door(mb, "y", D, 1, 20.0, 0.15, 1.1, 2.2)
    cage_ladder(mb, (W2 + 0.1, 60.0, 0.2), (W2 + 0.1, 60.0, H + 0.6), (1, 0, 0), 2.6, 2.6)


def tower_extras(mb):
    """Control tower: base door and windows, slit windows up the shaft, cab mullions and sill, balcony
    posts, roof antennas and a rotating beacon, plant beside the base."""
    door(mb, "y", -5.0, -1, 0.0, 0.0, 1.2, 2.2)
    for sg in (-1, 1):
        windows(mb, "x", sg * 5.0, sg, -3.5, 3.5, 1.4, 1.4, 4)
        for z in (8.0, 14.0, 20.0, 25.0):
            panel(mb, "x", sg * 3.5, sg, -0.4, 0.4, z, z + 2.4, "glass", 0.03)
            panel(mb, "y", sg * 3.5, sg, -0.4, 0.4, z, z + 2.4, "glass", 0.03)
    for k in range(4):                                                   # cab mullions and sill ring
        a = math.pi / 2 * k
        ca, sa = round(math.cos(a)), round(math.sin(a))
        for t in (-0.5, 0.0, 0.5):
            lo = Vector((ca * 5.2 - sa * 5.2 * 2 * t, sa * 5.2 + ca * 5.2 * 2 * t, 30.4))
            hi = Vector((ca * 6.0 - sa * 6.0 * 2 * t, sa * 6.0 + ca * 6.0 * 2 * t, 34.2))
            mb.beam(lo, hi, 0.1, 0.1, "steel")
        for (r_, z) in ((5.25, 30.75), (5.6, 32.3)):
            p0 = Vector((ca * r_ - sa * r_, sa * r_ + ca * r_, z))
            p1 = Vector((ca * r_ + sa * r_, sa * r_ - ca * r_, z))
            mb.beam(p0, p1, 0.08, 0.1, "steel")
        for t in (-1.0, -0.5, 0.0, 0.5, 1.0):                            # balcony posts
            p = Vector((ca * 6.4 - sa * 6.4 * t, sa * 6.4 + ca * 6.4 * t, 30.4))
            mb.beam(p, p + Vector((0, 0, 1.1)), 0.05, 0.05, "rail_yellow")
    mb.box(-0.6, 0.6, -0.6, 0.6, 34.7, 35.3, "steel")                    # beacon housing
    mb.cyl((0, 0, 35.3), (0, 0, 35.9), 0.5, "light_green", seg=10)
    mb.cyl((0, 0, 35.9), (0, 0, 36.0), 0.55, "steel", seg=10)
    for (x, y, h) in ((-4.0, -4.0, 5.0), (4.5, -3.0, 3.5), (-3.0, 4.5, 4.2)):
        mb.cyl((x, y, 34.7), (x, y, 34.7 + h), 0.035, "steel_light", r1=0.01, seg=6)
    mb.box(5.6, 8.4, -2.0, 2.0, 0.0, 0.15, "concrete_dark")
    mb.box(5.8, 8.2, -1.8, 1.8, 0.15, 1.8, "steel_light")
    louvre(mb, "x", 8.2, 1, -1.5, 1.5, 0.4, 1.6, 5)
    cage_ladder(mb, (0.0, 3.55, 4.0), (0.0, 3.55, 30.0), (0, 1, 0), 2.6, 2.6)


def fuel_farm_extras(mb):
    """Fuel farm: tank straps, manholes and vents, a walkway across the tanks with a ladder, valves,
    a pump and filter skid with its dispenser cabinet, bund step-overs, gate and signs, lightning masts."""
    for k in range(3):
        y = -8.0 + k * 8.0
        for x in (-10.5, -4.0, 4.0, 10.5):
            mb.cyl((x - 0.08, y, 3.4), (x + 0.08, y, 3.4), 2.46, "steel", seg=24, caps=False)
        for x in (-12.0, 12.0):                                          # dished ends
            sg = 1 if x > 0 else -1
            mb.cyl((x, y, 3.4), (x + sg * 0.5, y, 3.4), 2.4, "tank", r1=1.2, seg=24)
        mb.cyl((-6.0, y, 5.75), (-6.0, y, 6.05), 0.45, "steel", seg=12)                 # manhole
        pipe(mb, [(6.0, y, 5.75), (6.0, y, 6.9), (6.4, y, 6.9), (6.4, y, 6.6)], 0.06, "steel_light", 6, False)   # vent
        mb.cyl((14.2, y, 3.4), (14.2, y, 3.95), 0.03, "steel", seg=5)                   # outlet valve
        mb.cyl((14.2, y - 0.02, 3.95), (14.2, y + 0.02, 3.95), 0.2, "sign_red", seg=10)
        mb.box(-0.5, 0.5, y - 0.6, y + 0.6, 5.7, 5.86, "steel")                         # walkway bearers
    mb.box(-0.6, 0.6, -11.0, 11.0, 5.86, 5.92, "grating")
    handrail(mb, [(-0.55, -11.0, 5.92), (-0.55, 11.0, 5.92)], 1.1, "rail_yellow", 2.0, True)
    handrail(mb, [(0.55, -11.0, 5.92), (0.55, 11.0, 5.92)], 1.1, "rail_yellow", 2.0, True)
    cage_ladder(mb, (0.0, -11.0, 0.2), (0.0, -11.0, 6.9), (0, -1, 0), 2.6, 1.9)
    # pump and filter skid inside the bund, dispenser cabinet outside it
    mb.box(13.6, 16.2, -11.8, -9.6, 0.2, 0.35, "steel")
    mb.cyl((14.2, -10.7, 0.75), (15.2, -10.7, 0.75), 0.35, "transformer", seg=12)
    mb.cyl((15.2, -10.7, 0.75), (15.7, -10.7, 0.75), 0.28, "steel", seg=12)
    mb.cyl((14.0, -9.9, 0.35), (14.0, -9.9, 1.9), 0.3, "tank", seg=12)                  # filter vessel
    mb.sphere((14.0, -9.9, 1.9), 0.3, "tank", seg=12, rings=5)
    pipe(mb, [(15.0, -8.0, 0.5), (15.0, -9.6, 0.5), (15.0, -10.2, 0.75)], 0.12, "steel_light", 8, False)
    pipe(mb, [(15.7, -10.7, 0.75), (16.1, -10.7, 0.75), (16.1, -10.7, 1.7), (16.1, -14.0, 1.7), (16.1, -14.0, 0.9)], 0.1, "steel_light", 8, False)
    mb.box(15.3, 16.9, -14.6, -13.6, 0.0, 0.15, "concrete_dark")
    mb.box(15.5, 16.7, -14.5, -13.7, 0.15, 1.9, "building")
    panel(mb, "y", -14.5, -1, 15.6, 16.6, 0.3, 1.8, "door", 0.02)
    mb.cyl((15.5, -14.1, 1.3), (15.1, -14.1, 1.3), 0.28, "label", seg=12)               # hose reel
    for x in (15.1, 17.1):
        mb.cyl((x, -14.9, 0.0), (x, -14.9, 0.9), 0.08, "marker", seg=8)
    for (x, y) in ((-10.0, -12.75), (10.0, 12.75)):                                     # step-overs
        for i, top in enumerate((0.55, 1.0, 1.45, 1.0, 0.55)):
            yy = y - 0.9 + i * 0.36
            mb.box(x - 0.5, x + 0.5, yy, yy + 0.36, 1.4 if i == 2 else 0.0, top, "grating")
        handrail(mb, [(x - 0.5, y - 0.9, 0.65), (x - 0.5, y, 1.6), (x - 0.5, y + 0.9, 0.65)], 1.0, "rail_yellow", 5.0)
    for (x, y) in ((-16.0, -12.0), (16.0, 12.0)):                                       # lightning masts
        mb.cyl((x, y, 1.4), (x, y, 12.0), 0.08, "steel_light", r1=0.02, seg=8)
    mb.box(-0.8, 0.8, -12.5, -12.4, 0.2, 0.26, "grating")                               # sump
    for x in (-10.0, 0.0, 10.0):
        warning_sign(mb, "y", -15.06, -1, x, 1.0, 0.5)
        warning_sign(mb, "y", 15.06, 1, x, 1.0, 0.5)
    for x in (-18.6, -17.4):                                                            # extinguisher cabinets
        mb.box(x - 0.25, x + 0.25, -14.9, -14.5, 0.3, 1.3, "sign_red")
        mb.box(x - 0.04, x + 0.04, -14.74, -14.66, 0.0, 0.3, "steel")


# ---------------------------------------------------------------- 14. airfield extras
def windsock(mb, base, yaw=0.0, h=7.5):
    """Lit windsock on a hinged mast: striped sock on a hoop, floodlight over it, red light on top."""
    with placed(mb, base, yaw):
        mb.cyl((0, 0, 0), (0, 0, 0.12), 0.45, "concrete_dark", seg=10)
        bolts(mb, (0, 0, 0.12), 0.18, 4, 0.03, 0.04)
        mb.cyl((0, 0, 0.12), (0, 0, 0.9), 0.08, "avi_orange", seg=8, caps=False)
        mb.cyl((0, 0, 0.9), (0, 0, h), 0.05, "paint_white", r1=0.035, seg=8, caps=False)
        mb.cyl((0, 0, h - 0.5), (0, 0, h + 0.1), 0.06, "steel", seg=8)                  # swivel
        segs = [(0.0, 0.45), (0.75, 0.39), (1.5, 0.33), (2.25, 0.27), (3.0, 0.21), (3.6, 0.17)]
        for k, ((x0, r0), (x1, r1)) in enumerate(zip(segs, segs[1:])):
            mb.cyl((0.2 + x0, 0, h - 0.2 - 0.06 * x0), (0.2 + x1, 0, h - 0.2 - 0.06 * x1), r0, "avi_orange" if k % 2 == 0 else "paint_white",
                   r1=r1, seg=10, caps=False)
        mb.cyl((0.18, 0, h - 0.2), (0.22, 0, h - 0.2), 0.47, "steel", seg=10, caps=False)
        for a in (0.0, 2.1, 4.2):
            mb.cyl((0, 0, h - 0.2), (0.2, 0.45 * math.cos(a), h - 0.2 + 0.45 * math.sin(a)), 0.012, "steel", seg=4, caps=False)
        mb.cyl((0, 0, h + 0.1), (0, 0, h + 1.1), 0.025, "steel_light", seg=6)
        mb.beam((0, 0, h + 1.0), (1.3, 0, h + 1.0), 0.04, 0.04, "steel_light")
        mb.box(1.1, 1.5, -0.2, 0.2, h + 0.9, h + 0.98, "bearing")
        mb.box(1.14, 1.46, -0.16, 0.16, h + 0.885, h + 0.9, "light_white")
        mb.sphere((0, 0, h + 1.18), 0.09, "light_red", seg=8, rings=5)


def gatehouse(mb, base, yaw=0.0):
    """Gatehouse at the airfield entrance: kiosk with windows all round, door, roof with an overhang,
    a lifting barrier across the road (arm towards +y), stop sign plate, bollards."""
    with placed(mb, base, yaw):
        mb.box(-2.0, 2.0, -1.6, 1.6, 0.0, 0.15, "concrete_dark")
        mb.box(-1.6, 1.6, -1.3, 1.3, 0.15, 2.9, "building")
        mb.box(-2.2, 2.2, -1.9, 2.3, 2.9, 3.1, "roof")
        windows(mb, "y", 1.3, 1, -1.3, 1.3, 1.1, 1.2, 3, "steel")
        windows(mb, "y", -1.3, -1, -1.3, 0.2, 1.1, 1.2, 2, "steel")
        windows(mb, "x", 1.6, 1, -1.0, 1.0, 1.1, 1.2, 2, "steel")
        windows(mb, "x", -1.6, -1, -1.0, 1.0, 1.1, 1.2, 2, "steel")
        door(mb, "y", -1.3, -1, 0.95, 0.15, 0.9, 2.05, canopy=False, step=False)
        panel(mb, "y", 2.3, 1, -1.0, 1.0, 2.75, 2.85, "light_white", -0.5)
        # barrier: pedestal, counterweight, striped arm, catch post
        mb.box(-0.3, 0.3, 2.6, 3.2, 0.0, 1.1, "marker")
        mb.box(-0.5, 0.1, 2.75, 3.05, 0.95, 1.15, "bearing")
        for k in range(7):
            y0 = 3.2 + k * 1.0
            mb.box(-0.05, 0.05, y0, y0 + 1.0, 0.95, 1.07, "sign_red" if k % 2 == 0 else "paint_white")
        mb.box(-0.08, 0.08, 10.2, 10.36, 0.0, 1.0, "steel_light")
        mb.box(-0.14, 0.14, 10.14, 10.42, 0.9, 0.96, "steel_light")
        for y in (2.2, 10.9):
            mb.cyl((1.2, y, 0.0), (1.2, y, 0.9), 0.08, "marker", seg=8)
        mb.cyl((-1.2, 3.6, 0.0), (-1.2, 3.6, 2.2), 0.04, "steel_light", seg=6)            # stop sign
        mb.cyl((-1.25, 3.6, 2.2), (-1.15, 3.6, 2.2), 0.38, "sign_red", seg=8)


def security_fence(mb, pts, h=2.4, post_every=3.0, top=True):
    """Chain-link style fence along a polyline at the heights given (posts, three rails, an angled top wire)."""
    pts = [Vector(p) for p in pts]
    up = Vector((0, 0, 1))
    for a, b in zip(pts, pts[1:]):
        L = (b - a).length
        if L < 0.5:
            continue
        n = max(1, int(round(L / post_every)))
        for k in range(n + 1):
            p = a + (b - a) * (k / n)
            mb.box(p.x - 0.04, p.x + 0.04, p.y - 0.04, p.y + 0.04, p.z, p.z + h, "steel_light")
        for zr in (0.12, h * 0.55, h - 0.05):
            mb.beam(a + up * zr, b + up * zr, 0.03, 0.03, "steel_light")
        if top:
            d = (b - a).normalized()
            out = Vector((-d.y, d.x, 0)) * 0.3
            mb.beam(a + up * (h + 0.3) + out, b + up * (h + 0.3) + out, 0.015, 0.015, "steel")


def sliding_gate(mb, a, b, h=2.4, open_frac=0.7):
    """Sliding gate leaf across the opening a-b, drawn back by open_frac along the fence, with its
    posts and a ground track."""
    a, b = Vector(a), Vector(b)
    d = (b - a)
    L = d.length
    d.normalize()
    up = Vector((0, 0, 1))
    side = Vector((-d.y, d.x, 0)) * 0.25
    for p in (a, b):
        mb.box(p.x - 0.1, p.x + 0.1, p.y - 0.1, p.y + 0.1, p.z, p.z + h + 0.3, "steel")
    mb.beam(a - d * L + side + up * 0.03, b + side + up * 0.03, 0.12, 0.06, "rail")
    g0 = a - d * (L * open_frac) + side
    g1 = g0 + d * L
    for z in (0.15, h):
        mb.beam(g0 + up * z, g1 + up * z, 0.08, 0.08, "steel")
    n = 8
    for k in range(n + 1):
        p = g0 + d * (L * k / n)
        mb.beam(p + up * 0.15, p + up * h, 0.06 if k in (0, n) else 0.03, 0.06 if k in (0, n) else 0.03, "steel" if k in (0, n) else "steel_light")
    mb.beam(g0 + up * 0.15, g1 + up * h, 0.04, 0.04, "steel")


# ---------------------------------------------------------------- 2 and 4. link road furniture (world frame, added to a road mesh)
SEG7 = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd",
        "6": "afgedc", "7": "abc", "8": "abcdefg", "9": "abcdfg"}


def delineator(mb, p, z, toward):
    """Roadside marker post: white post with a black band and a reflector facing the traffic."""
    yaw = math.atan2(toward[1], toward[0])
    with placed(mb, (p[0], p[1], z), yaw):
        mb.hexa([(-0.05, -0.06, 0.0), (0.05, -0.06, 0.0), (0.05, 0.06, 0.0), (-0.05, 0.06, 0.0),
                 (-0.03, -0.06, 1.05), (0.05, -0.06, 0.95), (0.05, 0.06, 0.95), (-0.03, 0.06, 1.05)], "tank")
        mb.box(-0.052, 0.052, -0.062, 0.062, 0.68, 0.9, "label")
        mb.box(0.052, 0.058, -0.035, 0.035, 0.72, 0.86, "marker")


def guardrail(mb, a, b, za, zb):
    """One length of steel crash barrier from a to b (plan points), a post at a."""
    A, Bv = Vector((a[0], a[1], za)), Vector((b[0], b[1], zb))
    up = Vector((0, 0, 1))
    mb.beam(A + up * 0.62, Bv + up * 0.62, 0.06, 0.3, "steel_light")
    mb.box(a[0] - 0.05, a[0] + 0.05, a[1] - 0.05, a[1] + 0.05, za - 0.3, za + 0.72, "steel_light")
    m = (A + Bv) / 2
    mb.box(m.x - 0.05, m.x + 0.05, m.y - 0.05, m.y + 0.05, m.z - 0.3, m.z + 0.72, "steel_light")


def km_post(mb, p, z, toward, text):
    """Distance sign on the verge: a white plate with black seven-segment figures, facing the road."""
    yaw = math.atan2(toward[1], toward[0])
    W, H, t, gap = 0.22, 0.42, 0.055, 0.09
    tw = len(text) * W + (len(text) - 1) * gap
    segs = dict(a=(0, W, H - t, H), g=(0, W, H / 2 - t / 2, H / 2 + t / 2), d=(0, W, 0, t), f=(0, t, H / 2, H),
                b=(W - t, W, H / 2, H), e=(0, t, 0, H / 2), c=(W - t, W, 0, H / 2))
    with placed(mb, (p[0], p[1], z), yaw):
        mb.box(-0.04, 0.04, -0.04, 0.04, 0.0, 1.5, "steel_light")
        mb.box(0.04, 0.07, -tw / 2 - 0.12, tw / 2 + 0.12, 1.5, 2.25, "label")
        mb.box(0.07, 0.08, -tw / 2 - 0.08, tw / 2 + 0.08, 1.54, 2.21, "tank")
        mb.box(-0.04, 0.04, -0.04, 0.04, 1.5, 2.25, "steel_light")
        for i, ch in enumerate(text):
            y0 = tw / 2 - i * (W + gap)                  # read left to right by someone facing the plate
            for k in SEG7[ch]:
                ya, yb, za, zb = segs[k]
                mb.box(0.08, 0.088, y0 - yb, y0 - ya, 1.66 + za, 1.66 + zb, "label")


def stop_sign(mb, p, z, toward):
    """Red stop plate on a post, facing `toward`."""
    yaw = math.atan2(toward[1], toward[0])
    with placed(mb, (p[0], p[1], z), yaw):
        mb.box(-0.04, 0.04, -0.04, 0.04, 0.0, 2.2, "steel_light")
        mb.cyl((0.04, 0, 2.5), (0.07, 0, 2.5), 0.42, "tank", seg=8)
        mb.cyl((0.07, 0, 2.5), (0.08, 0, 2.5), 0.37, "light_red", seg=8)
        mb.box(0.08, 0.086, -0.22, 0.22, 2.44, 2.56, "tank")
