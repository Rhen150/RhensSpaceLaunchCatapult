"""
Link road from the runway to the launch station, built by blender/build_concept.py (it imports this
file and calls build()). The layout comes from tools/road_fit.py (data/sites/road_<site>[_<name>].json):
a heavy-haul road for carrying a landed vehicle back up to the launch pad (owner 2026-11-16: "add a
road that allows transport from the airfield to the launch pad", then "make the road wider and have
a section that junctions into the runway at a shallow slope, also give the roads some more shallow
embankments; the launch pad will also need a junction").

Same rules as the track and the runway:
  - The heightmap is never lowered. The pavement is at or above the highest natural ground across
    the formation everywhere.
  - Open-facility rule: nothing along the road stands higher than a kerb (0.25 m), or a 0.8 m barrier
    on top of a wall, so a wide load can overhang the pavement.
  - Five phases (docs/MODULE_PHASES.md): fit (tools/road_fit.py), surface (asphalt, edge lines,
    centre dashes, junction bars), structure (embankment), fittings (marker posts every 50 m),
    game-ready (300 m export segments with box colliders on the pavement).

Embankment. Beyond each pavement edge is a 2 m verge at pavement level, then a slope down to the
ground. Each side of each station takes the gentlest slope that reaches the ground within
EMB_REACH: 2:1 (2 m out per 1 m down, the usual earth embankment), else 1:1 (the track's and the
runway's concrete-faced bank), else a vertical concrete wall, which only happens where the ground
falls away about as steeply as the bank itself. The choice is evened out along the road so the bank
does not flicker between kinds. Everything is solid down to below the lowest ground under it, so
nothing floats. The first version (same day) had vertical faces everywhere.

Junctions. tools/road_fit.py holds the grade to 1.5 % for the first and last 100 m and flares the
pavement at the runway (fillets for the turn on and off the runway). Here the runway end gets a
holding-position bar 50 m short of the runway edge and the station end a stop bar 20 m short of the
deck. At the runway the pavement starts flush with the formation edge on the side away from the
apron (blender/airfield.py leaves the kerb out there); at the station it ends flush with the south
edge of the deck, where build_concept leaves the parapet out. The fit has already pulled the
pavement edges back to those lines, so a road that meets an edge at an angle ends on a skew.

Runway fillet (owner 2026-11-16: "blend the embankment in the joint between the road and the
runway"). Where the road leaves the runway its bank and the runway's 1:1 face used to meet in a
sharp valley. runway_fillet() lays a smooth surface over that corner on each side of the road. At
every point it takes the depth below the crest of each bank (e1 for the runway's, e2 for the
road's) and uses 1 / sqrt(1/e1^2 + 1/e2^2) in place of the smaller of the two: equal to either
bank far from the corner, rounded where they cross (0.71 of the depth on the valley line). Only
fill is added, nothing is lowered. The patch sinks under the old surfaces at its outer rim.

Frame: the main script's (track frame, X along the track heading, Y to its left, Z above the station
datum). Mesh data is in that frame and the objects sit at the origin, like the station platforms.
"""
import math
import os
from types import SimpleNamespace

import numpy as np

import bpy
from mathutils import Matrix

PAVE = 0.12             # asphalt thickness
KERB = (0.4, 0.25)      # width, height
BARRIER_H = 0.8         # kerb height on top of a wall more than BARRIER_FILL high
BARRIER_FILL = 2.0
BODY_DEPTH = 1.2        # underside below the lowest ground under the section
VERGE = 2.0             # level strip beyond the pavement edge
EMB_SLOPES = (2.0, 1.0) # metres out per metre down, gentlest first; neither reaching the ground = wall
EMB_REACH = 70.0        # a slope must reach the ground within this distance of the verge
EMB_DIG = 1.5           # the slope carries on this far into the ground
RIB_EVERY = 2           # stations (20 m) between ribs on a wall
RIB_MIN = 3.0           # wall height that gets ribs
MOUTH_BLEND = 120.0     # the road surface is warped to the runway edge's height over this distance from it
POST_EVERY = 5          # stations (50 m) between marker posts
BARRIER_BANK = 3.0      # a bank falling further than this below the road gets a steel crash barrier
BARRIER_RADIUS = 150.0  # so does the outside of a curve tighter than this
LIGHT_JUNCTION = 200.0  # street lights for this far from each gate, every 30 m, alternating sides
LIGHT_RADIUS = 120.0    # and round the outside of curves tighter than this, every 40 m
SEG_STATIONS = 30       # 300 m export segments (KSA collides a craft only within 300 m of a landmark)
COLLIDER_REACH = 250.0
EMB_MAX = 15.0          # fill deeper than this is counted in the stats (track and runway change structure there)
HOLD_BAR = 50.0         # runway holding position, from the formation edge (90 m from the centreline, ICAO code 4)
STOP_BAR = 20.0         # stop bar before the station deck
# Bridges (2026-11-19). On KSA 2026.11's vanilla Kilimanjaro the road crosses a gullied mountainside:
# 7 of its 9 km stand more than 15 m over the ground, up to 111 m. Solid fill there spread 2:1 banks
# up to 140 m out each side. Like the runway (blender/airfield.py, EMB_MAX), fill deeper than
# EMB_MAX becomes a bridge: a concrete box girder on two-column piers about every BRIDGE_SPAN.
BRIDGE_SPAN = 30.0      # target span, m (3 stations)
BRIDGE_SLAB = 0.35      # deck slab under the asphalt
BRIDGE_DEPTH = 2.6      # pavement surface to the girder's underside
BRIDGE_MIN = 3          # segments: shorter bridges stay embankment, shorter embankments between bridges become bridge
PARAPET_W = 0.5         # concrete parapet outside each pavement edge, BARRIER_H tall


class Road:
    def __init__(self, g, asm, meshes, af=None):
        self.B = B = SimpleNamespace(**g)
        self.asm, self.meshes, self.af = asm, meshes, af
        r = self.r = B.ROAD
        T = self.T = B.SITE_T
        self.C = np.column_stack([r["X"], r["Y"]]).astype(float)
        self.Le = np.array(r["left"], float)
        self.Re = np.array(r["right"], float)
        self.z = np.array(r["z"], float) - T.z0
        self.s = np.array(r["s"], float)
        self.deck = np.array(r["on_deck"], bool)
        self.n = len(self.s)
        self.w = float(r["width_m"])
        glo = np.array(r["ground_low"], float) - T.z0

        def nat(P):
            return T.natural(P[:, 0], P[:, 1])
        self.gl, self.gr = nat(self.Le), nat(self.Re)                      # ground at each pavement edge
        self.zb = np.minimum.reduce([glo, self.gl, self.gr, nat(self.C), self.z]) - BODY_DEPTH - B.BURY
        self.fill = self.z - np.minimum.reduce([glo, self.gl, self.gr])
        # unit vectors out of the road at each station (from the centreline's normal, so they stay
        # sensible where an edge is pinned to a platform edge)
        t = np.gradient(self.C, axis=0)
        t /= np.maximum(np.hypot(t[:, 0], t[:, 1]), 1e-9)[:, None]
        self.out = {id(self.Le): np.column_stack([-t[:, 1], t[:, 0]]), id(self.Re): np.column_stack([t[:, 1], -t[:, 0]])}
        self.tan = t
        self.bank = {id(e): self.fit_bank(e) for e in (self.Le, self.Re)}
        self.mouth_s = float(r["s_runway_gate"]) + MOUTH_BLEND + 60.0     # stations past this are never warped
        self.mouth_side = float(r["runway_gate"]["side"])
        self.coll = B.coll("LinkRoad", asm.root)
        self.nseg = int(math.ceil((self.n - 1) / SEG_STATIONS))
        self.mbs = [B.MB() for _ in range(self.nseg)]
        self.cols = []          # (world matrix, local centre, half size, role, chainage)
        self.stats = {}
        self.classify_bridges()
        if "paint_white" not in B.MAT:
            B.MAT.update(paint_white=B.material("M_PaintWhite", (0.86, 0.86, 0.83), 0.6),
                         paint_yellow=B.material("M_PaintYellow", (0.85, 0.62, 0.04), 0.6))

    def count(self, k, v):
        self.stats[k] = v

    # ------------------------------------------------------------ embankment
    def fit_bank(self, edge):
        """For one side: per station the slope kind (index into EMB_SLOPES, len(EMB_SLOPES) = wall),
        the verge's outer point, the toe point and the toe height."""
        o = self.out[id(edge)]
        V = edge + o * VERGE
        d = np.arange(0.0, EMB_REACH + 0.1, 1.0)
        G = self.T.natural(V[:, 0, None] + o[:, 0, None] * d[None, :], V[:, 1, None] + o[:, 1, None] * d[None, :])
        nk = len(EMB_SLOPES)
        kind = np.full(self.n, nk)
        reach = np.zeros((nk, self.n))
        for k in range(nk - 1, -1, -1):                     # gentlest last, so it wins where it lands
            hit = G >= self.z[:, None] - d[None, :] / EMB_SLOPES[k]
            lands = hit.any(axis=1)
            reach[k] = np.where(lands, hit.argmax(axis=1), 0.0)
            kind = np.where(lands, k, kind)
        # even the choice out: every station takes the steepest kind within 30 m either way
        pad = np.pad(kind, 3, mode="edge")
        kind = np.max(np.stack([pad[j:j + self.n] for j in range(7)]), axis=0)
        # a steeper kind chosen from a neighbour may not land here within reach: wall
        ok = np.array([k == nk or (G[i] >= self.z[i] - d / EMB_SLOPES[k]).any() for i, k in enumerate(kind)])
        kind = np.where(ok, kind, nk)
        toe = V.copy()
        ztoe = self.z.copy()
        for i, k in enumerate(kind):
            if k < nk:
                dd = float((G[i] >= self.z[i] - d / EMB_SLOPES[k]).argmax()) + EMB_DIG
                toe[i] = V[i] + o[i] * dd
                ztoe[i] = self.z[i] - dd / EMB_SLOPES[k]
        zlow = np.minimum(G.min(axis=1), ztoe) - BODY_DEPTH - self.B.BURY         # solid down to here on this side
        return SimpleNamespace(kind=kind, V=V, toe=toe, ztoe=ztoe, zlow=zlow, wall=kind == nk)

    # ------------------------------------------------------------ bridges
    def classify_bridges(self):
        """self.bridge[i] for the segment from station i to i+1, and the pier and abutment stations."""
        n = self.n
        f = np.where(self.deck, 0.0, self.fill)
        br = np.maximum(f[:-1], f[1:]) > EMB_MAX

        def runs(mask):
            out, i = [], 0
            while i < len(mask):
                j = i
                while j < len(mask) and mask[j] == mask[i]:
                    j += 1
                out.append((bool(mask[i]), i, j))
                i = j
            return out
        # an embankment shorter than BRIDGE_MIN between two bridges joins them; then a bridge shorter
        # than BRIDGE_MIN stays embankment
        for val, a, b in runs(br):
            if not val and 0 < a and b < len(br) and b - a < BRIDGE_MIN:
                br[a:b] = True
        for val, a, b in runs(br):
            if val and b - a < BRIDGE_MIN:
                br[a:b] = False
        self.bridge = br
        self.piers, self.abutments = [], []          # stations; abutments as (station, +1 if the bridge starts there)
        nb = 0
        for val, a, b in runs(br):
            if not val:
                continue
            nb += 1
            m = max(1, int(math.ceil((self.s[b] - self.s[a]) / BRIDGE_SPAN)))
            for j in range(1, m):
                target = self.s[a] + j * (self.s[b] - self.s[a]) / m
                self.piers.append(int(np.argmin(np.abs(self.s - target))))
            if a > 0 and not self.deck[a]:
                self.abutments.append((a, 1.0))
            if b < n - 1 and not self.deck[b]:
                self.abutments.append((b, -1.0))
        self.count("bridge m", round(float(sum(self.s[i + 1] - self.s[i] for i in np.where(br)[0]))))
        self.count("bridges", nb)

    def bridge_spans(self, mb, i):
        """Box girder under the deck slab between stations i and i+1: three webs and a bottom slab."""
        nl = self.out[id(self.Le)]
        hw = float(np.hypot(*(self.Le[i] - self.Re[i]))) / 2

        def P(k, v):
            return self.C[k] + nl[k] * v
        under = -PAVE - BRIDGE_SLAB
        for v in (-0.62 * hw, 0.0, 0.62 * hw):
            self.strip(mb, i, P(i, v - 0.3), P(i, v + 0.3), P(i + 1, v - 0.3), P(i + 1, v + 0.3), -BRIDGE_DEPTH, under, "concrete")
        self.strip(mb, i, P(i, -0.62 * hw - 0.3), P(i, 0.62 * hw + 0.3), P(i + 1, -0.62 * hw - 0.3), P(i + 1, 0.62 * hw + 0.3),
                   -BRIDGE_DEPTH, -BRIDGE_DEPTH + 0.25, "concrete")

    def pier(self, mb, k):
        """Crosshead on two columns at station k, each column on a footing below the lowest ground under it."""
        hw = float(np.hypot(*(self.Le[k] - self.Re[k]))) / 2
        yaw = math.atan2(self.tan[k][1], self.tan[k][0])
        top = float(self.z[k]) - BRIDGE_DEPTH
        cb = top - 1.8
        mb.M = Matrix.Translation((float(self.C[k][0]), float(self.C[k][1]), 0.0)) @ Matrix.Rotation(yaw, 4, "Z")
        mb.box(-1.1, 1.1, -(hw + PARAPET_W), hw + PARAPET_W, cb, top, "concrete")
        for v in (-0.62 * hw, 0.0, 0.62 * hw):
            mb.box(-0.6, 0.6, v - 0.6, v + 0.6, top, top + 0.03, "bearing")
        mb.M = None
        nl = self.out[id(self.Le)][k]
        tallest = 0.0
        for v in (-0.36 * hw, 0.36 * hw):
            p = self.C[k] + nl * v
            ring = np.array([[p[0] + dx, p[1] + dy] for dx in (-3.0, 0.0, 3.0) for dy in (-3.0, 0.0, 3.0)])
            g = self.T.natural(ring[:, 0], ring[:, 1])
            gmin, gmax = float(np.min(g)), float(np.max(g))
            h = cb - gmax
            x, y = float(p[0]), float(p[1])
            if h < 2.0:                               # the ground is nearly up to the crosshead: a plinth
                mb.box(x - 2.2, x + 2.2, y - 2.2, y + 2.2, gmin - 2.0 - self.B.BURY, cb, "concrete_dark")
                continue
            r = 1.0 + 0.012 * h                       # stouter as it gets taller: 1.2 m at 17 m, 2.3 m at 110 m
            mb.box(x - r - 1.5, x + r + 1.5, y - r - 1.5, y + r + 1.5, gmin - 2.5 - self.B.BURY, gmax + 0.4, "concrete_dark")
            mb.cyl((x, y, gmax + 0.4), (x, y, cb - 1.5), r, "concrete", seg=20)
            mb.cyl((x, y, cb - 1.5), (x, y, cb), r, "concrete", r1=r + 0.6, seg=20)
            tallest = max(tallest, h)
        self.stats["tallest pier m"] = round(max(self.stats.get("tallest pier m", 0.0), tallest), 1)

    def abutment(self, mb, k, ahead):
        """Where an embankment meets a bridge at station k: a wall across the formation that closes the
        fill, and a bearing shelf on the bridge side (ahead = +1 if the bridge starts at k)."""
        hw = float(np.hypot(*(self.Le[k] - self.Re[k]))) / 2
        yaw = math.atan2(self.tan[k][1], self.tan[k][0])
        zlow = min(float(self.zb[k]), float(self.bank[id(self.Le)].zlow[k]), float(self.bank[id(self.Re)].zlow[k]))
        top = float(self.z[k]) - PAVE
        mb.M = Matrix.Translation((float(self.C[k][0]), float(self.C[k][1]), 0.0)) @ Matrix.Rotation(yaw, 4, "Z")
        x0, x1 = (-2.0, 0.0) if ahead > 0 else (0.0, 2.0)
        mb.box(x0, x1, -(hw + VERGE), hw + VERGE, zlow, top, "concrete_dark")
        sx0, sx1 = (0.0, 1.6) if ahead > 0 else (-1.6, 0.0)
        mb.box(sx0, sx1, -(hw + PARAPET_W), hw + PARAPET_W, zlow, float(self.z[k]) - BRIDGE_DEPTH - 0.03, "concrete_dark")
        mb.M = None

    # ------------------------------------------------------------ geometry helpers
    def across(self, i, edge, d):
        """Point d metres in from a pavement edge (edge = self.Le or self.Re) towards the centreline."""
        v = self.C[i] - edge[i]
        L = float(np.hypot(*v))
        return edge[i] + v * (d / L) if L > 1e-6 else edge[i]

    def strip(self, mb, i, pa0, pb0, pa1, pb1, z0, z1, mat):
        """Hexahedron between stations i and i+1: plan corners pa (one side) and pb (other side) at
        each station, heights z0 / z1 as offsets from the pavement surface or callables of the
        station index giving absolute heights."""
        def zz(z, k, p):
            return z(k) if callable(z) else self.zat(p, k) + z
        mb.hexa([(*pa0, zz(z0, i, pa0)), (*pa1, zz(z0, i + 1, pa1)), (*pb1, zz(z0, i + 1, pb1)), (*pb0, zz(z0, i, pb0)),
                 (*pa0, zz(z1, i, pa0)), (*pa1, zz(z1, i + 1, pa1)), (*pb1, zz(z1, i + 1, pb1)), (*pb0, zz(z1, i, pb0))], mat)

    def zat(self, p, k):
        """Surface height at plan point p of station k. The fit gives one height per station, a level
        cross-section. That is right everywhere except at the runway: the road meets the runway's
        edge at an angle and that edge slopes at up to 1.5 %, so a level road mouth stood 0.44 m
        below the runway at one end and 0.45 m above it at the other (owner 2026-11-16: "LinkRoad_00
        has some gaps in it"). Within MOUTH_BLEND of the runway's formation edge the surface is
        warped to the edge's own height, fully at the edge and not at all MOUTH_BLEND out."""
        z = float(self.z[k])
        if self.af is None or self.s[k] > self.mouth_s:
            return z
        af = self.af
        dx, dy = float(p[0]) - af.Xc, float(p[1]) - af.Yc
        u, v = dx * af.uX + dy * af.uY, -dx * af.uY + dy * af.uX
        d = max(self.mouth_side * v - af.form, 0.0) / MOUTH_BLEND
        if d >= 1.0:
            return z
        w = 1.0 - d * d * (3.0 - 2.0 * d)
        return z + w * (float(np.interp(u, af.s, af.z)) - af.crown * af.form - z)

    def bar(self, mb, i, mat):
        """Painted bar across the pavement at station i (two 0.3 m lines 0.6 m apart)."""
        for off in (0.0, 0.9):
            a = self.across(i, self.Le, 1.3) + self.tan[i] * off
            b = self.across(i, self.Re, 1.3) + self.tan[i] * off
            a1, b1 = a + self.tan[i] * 0.3, b + self.tan[i] * 0.3
            za, zb = self.zat(a, i), self.zat(b, i)
            mb.hexa([(*b, zb), (*b1, zb), (*a1, za), (*a, za), (*b, zb + 0.02), (*b1, zb + 0.02), (*a1, za + 0.02), (*a, za + 0.02)], mat)

    # ------------------------------------------------------------ verge furniture
    def furniture(self, mb, i, edge, bk, o):
        """Phase 4 at station i on one side (owner 2026-11-16, items 2 and 4): a marker post every
        50 m, a steel crash barrier where the bank is deeper than BARRIER_BANK or the road curves
        tighter than BARRIER_RADIUS, a street light every LIGHT_EVERY m through the two junctions and
        round those curves (outer side), a distance sign every kilometre on the right. All of it
        stands on the 2 m verge, outside the pavement, so a wide load passes untouched."""
        D, z = self.B.details, self.zat(edge[i], i) - 0.03
        ds = float(self.s[min(i + 1, self.n - 1)] - self.s[max(i - 1, 0)])
        t0, t1 = self.tan[max(i - 1, 0)], self.tan[min(i + 1, self.n - 1)]
        turn = float(t0[0] * t1[1] - t0[1] * t1[0])                       # > 0: curving to the left
        radius = ds / max(abs(turn), 1e-6)
        left = edge is self.Le
        outer = (turn < 0) == left                                         # this side is the outside of the curve
        if i % POST_EVERY == 0:
            D.delineator(mb, edge[i] + o * 0.95, z, -o)
        j = min(i + 1, self.n - 1)
        fill = float(self.z[i] - bk.ztoe[i]) if not bk.wall[i] else 0.0    # a wall already carries a concrete barrier
        if j > i and not self.deck[j] and not bk.wall[i] and (fill > BARRIER_BANK or (radius < BARRIER_RADIUS and outer)):
            D.guardrail(mb, edge[i] + o * 0.5, edge[j] + self.out[id(edge)][j] * 0.5, z, self.zat(edge[j], j) - 0.03)
            self.stats["road crash barrier m"] = self.stats.get("road crash barrier m", 0) + 10
        r = self.r
        near = min(abs(self.s[i] - r["s_runway_gate"]), abs(self.s[i] - r["s_station_gate"]))
        k = int(round(self.s[i] / 10.0))
        if (near < LIGHT_JUNCTION and k % 3 == 0 and (k // 3) % 2 == (0 if left else 1)) or \
                (radius < LIGHT_RADIUS and outer and k % 4 == 0):
            D.street_light(mb, (float(edge[i][0] + o[0] * 1.5), float(edge[i][1] + o[1] * 1.5), z), (-o[0], -o[1]), 10.0, 1.2)
            self.stats["road street lights"] = self.stats.get("road street lights", 0) + 1
        if not left and k % 100 == 0 and k > 0:
            D.km_post(mb, edge[i] + o * 1.5, z, -o, str(k // 100))

    # ------------------------------------------------------------ build
    def build(self):
        B = self.B
        Le, Re, C = self.Le, self.Re, self.C
        nk = len(EMB_SLOPES)
        # Beside the runway the road's bank and verge are concrete like the fillet laid against them
        # (runway_fillet). In earth they showed through the fillet as olive streaks wherever the two
        # surfaces crossed (owner 2026-11-16: "LinkRoad_00 has some gaps in it").
        free = np.where(~self.deck)[0]
        mouth_i = (int(free[0]) + 10) if self.af is not None and len(free) else 0
        for i in range(self.n - 1):
            mb = self.mbs[min(i // SEG_STATIONS, self.nseg - 1)]
            ll = float(np.hypot(*(Le[i + 1] - Le[i])))
            lr = float(np.hypot(*(Re[i + 1] - Re[i])))
            if ll < 0.05 and lr < 0.05:
                continue                                    # both edges are pinned on a platform edge
            on_deck = self.deck[i] or self.deck[i + 1]
            bridge = bool(self.bridge[i])
            # phase 3: body under the pavement (deck slab and box girder on a bridge); phase 2: asphalt
            if bridge:
                self.strip(mb, i, Re[i], Le[i], Re[i + 1], Le[i + 1], -PAVE - BRIDGE_SLAB, -PAVE, "concrete")
                self.bridge_spans(mb, i)
            else:
                self.strip(mb, i, Re[i], Le[i], Re[i + 1], Le[i + 1], lambda k: self.zb[k], -PAVE, "concrete")
            self.strip(mb, i, Re[i], Le[i], Re[i + 1], Le[i + 1], -PAVE, 0.0, "asphalt")
            for edge, length in ((Le, ll), (Re, lr)):
                if length < 0.05:
                    continue
                # edge line, 0.2 m wide, 0.9 m in from the edge
                self.strip(mb, i, self.across(i, edge, 0.9), self.across(i, edge, 1.1),
                           self.across(i + 1, edge, 0.9), self.across(i + 1, edge, 1.1), 0.0, 0.02, "paint_white")
                if on_deck:
                    continue                                # no kerb or bank across a platform edge
                if bridge:                                  # parapet outside the edge, hanging below the slab
                    o0, o1 = self.out[id(edge)][i], self.out[id(edge)][i + 1]
                    self.strip(mb, i, edge[i], edge[i] + o0 * PARAPET_W, edge[i + 1], edge[i + 1] + o1 * PARAPET_W,
                               -PAVE - BRIDGE_SLAB - 0.4, BARRIER_H, "concrete_dark")
                    continue
                bk = self.bank[id(edge)]
                wall = bool(bk.wall[i] or bk.wall[i + 1])
                high = wall and max(self.z[i] - bk.zlow[i], self.z[i + 1] - bk.zlow[i + 1]) - BODY_DEPTH - self.B.BURY > BARRIER_FILL
                self.strip(mb, i, edge[i], self.across(i, edge, KERB[0]), edge[i + 1], self.across(i + 1, edge, KERB[0]),
                           0.0, BARRIER_H if high else KERB[1], "concrete_dark")
                # verge: level strip, solid to below the ground; its outer face is the wall where there is no slope
                self.strip(mb, i, edge[i], bk.V[i], edge[i + 1], bk.V[i + 1],
                           lambda k, bk=bk: min(bk.zlow[k], self.zb[k]), -0.03, "concrete" if wall or i < mouth_i else "earth")
                # slope from the verge down to the toe (a station without a slope has its toe on the verge)
                if not (bk.wall[i] and bk.wall[i + 1]):
                    mb.hexa([(*bk.V[i], bk.zlow[i]), (*bk.V[i + 1], bk.zlow[i + 1]), (*bk.toe[i + 1], bk.zlow[i + 1]), (*bk.toe[i], bk.zlow[i]),
                             (*bk.V[i], self.zat(bk.V[i], i) - 0.03), (*bk.V[i + 1], self.zat(bk.V[i + 1], i + 1) - 0.03),
                             (*bk.toe[i + 1], bk.ztoe[i + 1] if not bk.wall[i + 1] else self.zat(bk.V[i + 1], i + 1) - 0.03),
                             (*bk.toe[i], bk.ztoe[i] if not bk.wall[i] else self.zat(bk.V[i], i) - 0.03)],
                            "earth" if max(bk.kind[i], bk.kind[i + 1]) == 0 and i >= mouth_i else "concrete")
            if i % 2 == 0 and not on_deck:                  # centre dashes: 10 m on, 10 m off
                m0, m1 = (Le[i] + Re[i]) / 2, (Le[i + 1] + Re[i + 1]) / 2
                n0 = self.out[id(Le)][i] * 0.15
                n1 = self.out[id(Le)][i + 1] * 0.15
                self.strip(mb, i, m0 - n0, m0 + n0, m1 - n1, m1 + n1, 0.0, 0.02, "paint_yellow")
            # wall ribs and marker posts stand at station i
            if self.deck[i] or i == 0 or self.bridge[i] or self.bridge[i - 1]:
                continue
            for edge in (Le, Re):
                bk, o = self.bank[id(edge)], self.out[id(edge)][i]
                t = self.tan[i] * 0.3
                if bk.wall[i] and i % RIB_EVERY == 0 and self.z[i] - bk.zlow[i] - BODY_DEPTH - self.B.BURY > RIB_MIN:
                    a, b = bk.V[i] - t, bk.V[i] + t
                    mb.hexa([(*a, bk.zlow[i]), (*b, bk.zlow[i]), (*(b + o * 0.45), bk.zlow[i]), (*(a + o * 0.45), bk.zlow[i]),
                             (*a, self.z[i] - 0.3), (*b, self.z[i] - 0.3), (*(b + o * 0.25), self.z[i] - 0.3), (*(a + o * 0.25), self.z[i] - 0.3)], "concrete")
                if B.FITTINGS:                              # phase 4: verge furniture (blender/details.py)
                    self.furniture(mb, i, edge, bk, o)
        for k in self.piers:
            self.pier(self.mbs[min(k // SEG_STATIONS, self.nseg - 1)], k)
        for k, ahead in self.abutments:
            self.abutment(self.mbs[min(k // SEG_STATIONS, self.nseg - 1)], k, ahead)
        self.count("piers", len(self.piers))
        # junction bars
        r = self.r
        ia = int(np.searchsorted(self.s, r["s_runway_gate"] + HOLD_BAR))
        ib = int(np.searchsorted(self.s, r["s_station_gate"] - STOP_BAR))
        self.bar(self.mbs[min(ia // SEG_STATIONS, self.nseg - 1)], ia, "paint_yellow")
        self.bar(self.mbs[min(ib // SEG_STATIONS, self.nseg - 1)], ib, "paint_white")
        if B.FITTINGS and not self.deck[ib]:            # stop signs at the stop bar before the station deck
            for edge in (Le, Re):
                o = self.out[id(edge)][ib]
                B.details.stop_sign(self.mbs[min(ib // SEG_STATIONS, self.nseg - 1)], edge[ib] + o * 1.5, float(self.z[ib]) - 0.03, -self.tan[ib])
        self.runway_fillet()
        if B.FITTINGS and "wigwag_a" in B.MAT:      # phase 4: runway guard lights each side of the holding bar
            mb = self.mbs[min(ia // SEG_STATIONS, self.nseg - 1)]
            yaw = math.atan2(self.tan[ia][1], self.tan[ia][0])
            for edge in (Le, Re):
                p = edge[ia] + self.out[id(edge)][ia] * 1.0
                mb.M = Matrix.Translation((float(p[0]), float(p[1]), self.zat(p, ia) - 0.03)) @ Matrix.Rotation(yaw, 4, "Z")
                mb.box(-0.05, 0.05, -0.05, 0.05, 0.0, 0.55, "steel_light")
                mb.box(-0.12, 0.1, -0.42, 0.42, 0.55, 0.95, "label")
                for y, mat in ((-0.2, "wigwag_a"), (0.2, "wigwag_b")):
                    mb.box(0.1, 0.115, y - 0.13, y + 0.13, 0.62, 0.88, mat)
                    mb.box(0.1, 0.3, y - 0.17, y + 0.17, 0.9, 0.92, "label")
                mb.M = None
        # phase 5: one box collider on the pavement per 20 m
        for i in range(0, self.n - 1, 2):
            j = min(i + 2, self.n - 1)
            d = C[j] - C[i]
            L = float(np.hypot(*d))
            if L < 0.5:
                continue
            yaw, pitch = math.atan2(d[1], d[0]), math.atan2(self.z[j] - self.z[i], L)
            mid = ((C[i][0] + C[j][0]) / 2, (C[i][1] + C[j][1]) / 2, (self.z[i] + self.z[j]) / 2)
            hw = float(min(np.hypot(*(Le[i] - Re[i])), np.hypot(*(Le[j] - Re[j]))) / 2) or self.w / 2
            M = Matrix.Translation(mid) @ Matrix.Rotation(yaw, 4, "Z") @ Matrix.Rotation(-pitch, 4, "Y")
            self.cols.append((M, (0.0, 0.0, -0.5), (L / 2 / math.cos(pitch) + 0.3, max(hw, self.w / 2), 0.5), "link road", float(self.s[i] + self.s[j]) / 2))

    def runway_fillet(self):
        """Smooth fill in the corner between the runway's bank and the road's bank, both sides of the road."""
        af = self.af
        if af is None:
            return
        side = float(self.r["runway_gate"]["side"])
        form, nk = af.form, len(EMB_SLOPES)
        reach, step = 70.0, 2.5

        def to_uv(P):
            dx, dy = P[:, 0] - af.Xc, P[:, 1] - af.Yc
            return dx * af.uX + dy * af.uY, -dx * af.uY + dy * af.uX

        def smooth(e0, e1, x):
            t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
            return t * t * (3.0 - 2.0 * t)
        free = np.where(~self.deck)[0]
        if len(free) == 0:
            return
        i0 = int(free[0])
        idx = np.arange(max(i0 - 1, 0), min(i0 + 16, self.n))
        cu, _ = to_uv(self.C[idx])
        mb = self.mbs[0]
        done = 0
        for edge in (self.Le, self.Re):
            bk = self.bank[id(edge)]
            if bk.wall[i0:i0 + 6].any():
                continue                                    # a wall has no bank to blend
            slope = EMB_SLOPES[int(bk.kind[i0])]
            Vu, Vv = to_uv(bk.V[idx])
            bv = np.maximum.accumulate(Vv * side - form)    # how far out from the formation edge the verge line is
            sgn = 1.0 if float((Vu - cu).mean()) > 0 else -1.0
            zr = np.array([self.zat(bk.V[k], k) for k in idx]) - 0.03    # the road bank's crest (verge level)
            bb = np.arange(0.0, reach + 0.01, step)
            aa = np.arange(0.0, reach + 0.01, step)
            ur = np.interp(bb, bv, Vu)                      # the verge line's u at each distance out
            U = ur[:, None] + sgn * aa[None, :]
            Bq = np.repeat(bb[:, None], len(aa), axis=1)
            # depth below the road bank's crest: distance to the verge line over the slope
            P = np.stack([U.ravel(), (side * (form + Bq)).ravel()], axis=1)
            A0 = np.stack([Vu[:-1], Vv[:-1]], axis=1)
            D = np.stack([Vu[1:] - Vu[:-1], Vv[1:] - Vv[:-1]], axis=1)
            tt = np.clip(((P[:, None, :] - A0[None]) * D[None]).sum(-1) / np.maximum((D * D).sum(-1), 1e-9)[None], 0.0, 1.0)
            Q = A0[None] + tt[..., None] * D[None]
            dist = np.hypot(P[:, None, 0] - Q[..., 0], P[:, None, 1] - Q[..., 1])
            j = dist.argmin(axis=1)
            dmin = dist[np.arange(len(P)), j]
            c2 = (zr[:-1][j] + tt[np.arange(len(P)), j] * (zr[1:][j] - zr[:-1][j])).reshape(U.shape)
            c1 = np.interp(U, af.s, af.z) - af.crown * form                    # the runway bank's crest
            top = np.maximum(c1, c2) + 0.03
            e1 = np.maximum(Bq + (top - c1), 1e-3)
            e2 = np.maximum(dmin.reshape(U.shape) / slope + (top - c2), 1e-3)
            soft = 1.0 / np.sqrt(1.0 / (e1 * e1) + 1.0 / (e2 * e2))
            t = np.maximum(aa[None, :] / reach, Bq / reach)
            depth = soft + (np.minimum(e1, e2) - soft) * smooth(0.45, 0.85, t) + 0.8 * smooth(0.85, 1.0, t)
            # 6 cm proud of the two banks inside the patch, so it never shares a surface with them
            H = top - depth + 0.06 * (1.0 - smooth(0.6, 0.85, t))
            X = af.Xc + U * af.uX - (side * (form + Bq)) * af.uY
            Y = af.Yc + U * af.uY + (side * (form + Bq)) * af.uX
            # Where the hillside stands a little above the patch it showed through as ragged tears
            # (owner 2026-11-16: "gaps"). The patch rides 8 cm over ground that is up to 0.6 m above
            # it, fading out by 1.2 m; ground higher than that simply ends the patch, as a bank's toe does.
            over = self.T.natural(X.ravel(), Y.ravel()).reshape(H.shape) + 0.08 - H
            H = H + np.clip(over, 0.0, None) * (1.0 - smooth(0.6, 1.2, over))
            nb_, na_ = U.shape
            verts = [(float(X[q, k]), float(Y[q, k]), float(H[q, k])) for q in range(nb_) for k in range(na_)]
            faces = [(q * na_ + k, q * na_ + k + 1, (q + 1) * na_ + k + 1, (q + 1) * na_ + k) for q in range(nb_ - 1) for k in range(na_ - 1)]
            v0, v1, v3 = (np.array(verts[i]) for i in faces[0][:2] + (faces[0][3],))
            if np.cross(v1 - v0, v3 - v0)[2] < 0:
                faces = [f[::-1] for f in faces]
            # concrete like the runway's banks it runs into, whatever the road's own bank is
            # (owner 2026-11-16: the runway's banks are all concrete, the road keeps its grass)
            mb.poly(verts, faces, "concrete")
            done += 1
            self.count("runway fillet, most fill added m", round(max(self.stats.get("runway fillet, most fill added m", 0.0),
                                                                     float((np.minimum(e1, e2) - depth).max())), 1))
        self.count("runway fillets", done)

    def finish(self):
        B = self.B
        groups = {}
        for k, mb in enumerate(self.mbs):
            name = f"LinkRoad_{k:02d}"
            ob = B.place(mb.mesh(name), name, self.coll)
            i0, i1 = k * SEG_STATIONS, min((k + 1) * SEG_STATIONS, self.n - 1)
            im = (i0 + i1) // 2
            sm = float(self.s[im])
            groups[f"LC_LinkRoad_{k:02d}"] = dict(
                objs=[ob], anchor=(float(self.C[im][0]), float(self.C[im][1])),
                colliders=[(M, c, h, role) for M, c, h, role, s in self.cols if abs(s - sm) <= COLLIDER_REACH])
        if not hasattr(self.asm, "extra_groups"):
            self.asm.extra_groups = {}
        self.asm.extra_groups.update(groups)
        r = self.r
        free = ~self.deck
        on_emb = free.copy()                        # stations on embankment (not on a platform or a bridge)
        on_emb[:-1] &= ~self.bridge
        on_emb[1:] &= ~self.bridge
        nk = len(EMB_SLOPES)
        grade = np.abs(np.diff(self.z)) / np.maximum(np.diff(self.s), 1e-6)
        kinds = np.concatenate([self.bank[id(e)].kind[on_emb] for e in (self.Le, self.Re)])
        info = bpy.data.objects.new("LinkRoadInfo", None)
        info.location = (float(self.C[self.n // 2][0]), float(self.C[self.n // 2][1]), float(self.z[self.n // 2]))
        self.coll.objects.link(info)
        info["length_m"] = round(float(self.s[-1]))
        info["climb_m"] = round(float(self.z[-1] - self.z[0]))
        info["max_grade_pct"] = round(100 * float(grade.max()), 1)
        info["mean_grade_pct"] = round(100 * float(grade.mean()), 1)
        info["junction_grade_pct"] = r["junction_grade_pct"]
        info["min_radius_m"] = r["min_radius_m"]
        info["pavement_width_m"] = self.w
        info["deepest_fill_m"] = round(float(self.fill[free].max()), 1)
        info["runway_gate_u_m"] = r["runway_gate"]["u"]
        info["layout_file"] = "data/sites/" + os.path.basename(B.site_file("road"))
        self.count("m", round(float(self.s[-1])))
        self.count("max grade %", round(100 * float(grade.max()), 1))
        self.count("deepest fill m", round(float(self.fill[free].max()), 1))
        self.count("m deeper than 15 m", int((self.fill[free] > EMB_MAX).sum() * 10))
        self.count("deepest embankment m", round(float(self.fill[on_emb].max()), 1) if on_emb.any() else 0.0)
        self.count("bank 2:1, % of both sides", round(100 * float((kinds == 0).mean())))
        self.count("bank 1:1, % of both sides", round(100 * float((kinds == 1).mean())))
        self.count("wall, % of both sides", round(100 * float((kinds == nk).mean())))
        for k, v in self.stats.items():
            self.asm.count("link road " + k, v)
        print(f"link road: {info['length_m']} m in {self.nseg} segments, climbs {info['climb_m']} m, grade max {info['max_grade_pct']} %, "
              f"deepest fill {info['deepest_fill_m']} m, banks 2:1 {self.stats['bank 2:1, % of both sides']} %, "
              f"1:1 {self.stats['bank 1:1, % of both sides']} %, wall {self.stats['wall, % of both sides']} %; "
              f"{self.stats['bridges']} bridges {self.stats['bridge m']} m, {self.stats['piers']} piers, tallest {self.stats.get('tallest pier m', 0)} m, "
              f"deepest embankment {self.stats['deepest embankment m']} m")

    def check_shots(self):
        """Review cameras (name, camera, target, lens): overview, the tightest bend, the deepest fill,
        the station end and the runway end."""
        C, z = self.C, self.z
        dx, dy = np.gradient(C[:, 0]), np.gradient(C[:, 1])
        ddx, ddy = np.gradient(dx), np.gradient(dy)
        rad = (dx * dx + dy * dy) ** 1.5 / np.maximum(np.abs(dx * ddy - dy * ddx), 1e-9)
        kb = int(np.argmin(rad[15:-15])) + 15
        kf = int(np.argmax(np.where(self.deck, 0.0, self.fill)))
        mid = self.n // 2

        def at(k, off, up):
            return (float(C[k][0] + off[0]), float(C[k][1] + off[1]), float(z[k] + up))
        return [("r1_road_overview", (float(C[:, 0].mean()), float(C[:, 1].mean()) - 6500.0, float(z.max()) + 4200.0), at(mid, (0, 0), 0), 28),
                ("r2_tightest_bend", at(kb, (-160, -220), 130), at(kb, (0, 0), 0), 30),
                ("r3_deepest_fill", at(kf, (-90, -110), 25), at(kf, (0, 0), -5), 30),
                ("r4_station_end", at(self.n - 1, (-150, -190), 70), at(self.n - 8, (0, 0), 0), 30),
                ("r5_runway_end", at(0, (140, -160), 60), at(6, (0, 0), 0), 30),
                ("r6_runway_fillet", at(4, (95, -20), 14), at(3, (0, 0), -4), 30),
                ("r7_runway_fillet_other_side", at(4, (-30, -95), 14), at(3, (0, 0), -4), 30),
                ("r8_station_end", at(self.n - 1, (-60, -150), 60), at(self.n - 4, (0, 0), 0), 28)]


def build(g, asm, meshes, af=None):
    rd = Road(g, asm, meshes, af)
    rd.build()
    rd.finish()
    return rd
