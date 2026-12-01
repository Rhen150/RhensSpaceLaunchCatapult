"""
Link road from the airfield apron to the launch station, no cuts (owner 2026-11-16: "add a road
that allows transport from the airfield to the launch pad"). A landed vehicle (Skylon-like, 70 m
long, 25 m span) is towed or carried up on a multi-axle transporter, so the road is laid out like a
heavy-haul road, not a public one.

    python tools/road_fit.py [--site kilimanjaro] [--name v650] [--grade-pct 6] [--radius 70]
                             [--width 30] [--plot]

Reads data/sites/layout_<site>[_<name>].json, which every blender/build_concept.py run writes: where
the station deck, the outlying platforms, the runway and the apron ended up (track frame). Run the
build once, then this tool, then the build again; the build picks the road file up by itself.

Rules (the same as the track and the runway)
    - The heightmap is never lowered. The pavement is everywhere at or above the highest natural
      ground across the formation. blender/road.py fills the gap with an embankment (2:1 slopes
      where they reach the ground, else 1:1, else a wall).
    - Open-facility rule: nothing along the road stands higher than a kerb or a low barrier, so a
      wide load can overhang the pavement.

Limits used (stated, so they can be argued with)
    - Grade at most 6 % (--grade-pct). Self-propelled modular transporters climb about 6-8 % loaded;
      NASA's crawlerway ramps are 5 %. The station is about 600 m above the apron, so the road is at
      least 10 km long whatever the route.
    - Centreline radius at least 70 m (--radius), for a 70 m load on steered axles. The grid
      search turns 45 degrees per 60 m move, about 75 m, and the smoothing keeps close to that.
    - Vertical curve radius at least 1,500 m.
    - Pavement 30 m (--width), the stub taxiway's width, so the 25 m span stays over pavement
      (owner 2026-11-16: "make the road wider"; the first version was 16 m). Formation 32 m.
    - Junctions (owner 2026-11-16: "a section that junctions into the runway at a shallow slope",
      "the launch pad will also need a junction"; later "a much longer ramp to get on and off").
      For 150 m from each gate the grade is at most
      1.5 %, the runway's own limit, and over the last 120 m the pavement flares out to both
      sides at the runway (18 m each side at the edge) like a taxiway fillet. At the deck the road
      arrives at about 30 degrees, so its mouth is 60 m wide without a flare.
      The road leaves the runway within 20 degrees of square.

Method
    1. Gates. The station lies on the far side of the runway from the apron, so the road does not
       start at the apron: it leaves the runway's formation edge on the side away from the apron,
       and a vehicle from the apron crosses the runway on the stub taxiway's line (a landed vehicle
       can be towed off the runway straight onto the road). Candidate gates sit every 300 m along
       that edge, clear of the distance-remaining signs and the edge lights, only where the runway is on an
       embankment (not on its deck on columns). The station deck is entered through its south edge
       behind the launch apron (the service bunkers stand further east, the hall is north of the
       track). For each gate a straight approach of 120 m is tried at several angles and slopes and
       kept if it needs no cut. At the station the hillside rises steeply to the south, so the
       approach comes in at a shallow angle along the slope.
    2. Route. Shortest path from the station approach to every runway gate at once, on a 60 m grid,
       over states (cell, heading, pavement height above the ground): 16 headings, at most 45
       degrees of turn per move, heights in 4 m steps up to 28 m. On a move the pavement may rise
       or fall by no more than the search grade, whatever the ground does, so the road can leave
       the ground on fill and come back down. A move costs its length, raised on side slopes
       (side-hill ground means fill under the downhill edge) and by 25 % per metre of height, plus
       a turn penalty. Runway, apron, platforms and the track corridor are closed. The runway gate
       with the cheapest route wins (approach fill and distance from the taxiway count a little).
       A road held on the ground does not exist here: beside the station the mountainside is
       steeper than 45 %.
    3. The path is smoothed (ends held), resampled every 10 m, and its radius is checked.
    4. Profile. A linear programme (scipy HiGHS) sets the pavement height at every station: never
       below the highest ground across the formation plus 0.45 m, grade and vertical curvature within
       the limits, fixed to the runway edge and deck levels at the ends, least fill. A cut is allowed
       only as a heavily priced slack; if any is left the search grade is lowered and the route is
       found again.

Outputs data/sites/road_<site>[_<name>].json (centreline and both pavement edges in the track frame
and in the DEM's east/north metres, heights in metres above sea level, the gap in the station
parapet and in the runway kerb), a .geojson of the centreline for QGIS, and with --plot a plan and profile picture in
blender/renders/.
"""
import json
import math
import os
import sys

import numpy as np
from scipy import sparse
from scipy.ndimage import gaussian_filter, gaussian_filter1d
from scipy.optimize import linprog
from scipy.sparse.csgraph import dijkstra

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, ".."))

DS = 10.0                 # station spacing
APPROACH = 150.0          # straight run at each gate
JUNCTION_LEN = 150.0      # this far from each gate the grade is at most JUNCTION_GRADE (the smoothing holds the
                          # road straight this far too, on the line the gate was tested on)
JUNCTION_GRADE = 0.015    # the runway's own limit; the stub taxiway is 2.6 %
FLARE_LEN = 120.0         # the pavement widens over this length towards a gate (owner 2026-11-16: "a much longer
                          # ramp to get on and off"; these two were 100 m and 45 m. 200 m and 300 m were tried
                          # for JUNCTION_LEN: the ground beside the runway rises too soon and 0.65 m and
                          # 4.47 m of cut were left, so 150 m is the longest that keeps the no-cut rule)
FLARE = (18.0, 0.0)       # extra width on each side at the runway edge and at the deck edge. None at the deck: the road
                          # meets it at about 30 degrees, so its mouth is twice the pavement width already, and a
                          # wider mouth pushes the gate west onto 18 m of fill
RUNWAY_ANGLES = (-40.0, -20.0, 0.0, 20.0, 40.0)   # how far from square the road may leave the runway (40: like a rapid-exit taxiway, 2026-11-19)
MARGIN = 0.45             # pavement above the highest ground across the formation
VCURVE_R = 1500.0
EMB_MAX = 15.0            # deeper fill than this is reported (the track and the runway switch to steel / columns there)
GATE_FILL_COST = 30.0     # route metres charged per metre of mean fill on a runway gate's approach
HOLD = 60.0               # m held straight at each gate before the smoothing. 100 m packed the turn off a
                          # runway approach into a 34 m radius on the vanilla terrain (2026-11-19); 60 m gives 71 m
GATE_TURN_COST = 0.5      # metres of station-approach fill charged per degree its heading is off the runway's direction
GATE_TAXI_COST = 0.1     # route metres charged per metre between a runway gate and the taxiway line
STATION_GATE_X = (-100.0, -6.0)   # along the south edge: the open deck behind the launch apron. The road meets the edge at
                                  # about 30 degrees, so its mouth runs some 30 m either side of the gate;
                                  # further east it would end in front of the apron's service bunkers (x = 30 and 66)
K_CROSS = 3.0             # route cost per unit of side slope, for a 16 m pavement (scaled with the width)
TURN_COST = 15.0          # metres per heading step (22.5 degrees) of turn
PANEL = 8.0               # border wall panel length (blender/build_concept.py WALL_MODULE)


def arg(args, name, default):
    return args[args.index(name) + 1] if name in args else default


class Site:
    """DEM plus the two frames: track frame (X along the track heading, Y to its left, heights above
    the station datum z0) and airfield frame (u along the runway, v to its left)."""

    def __init__(self, key, lay):
        d = np.load(os.path.join(ROOT, "data", "sites", key + ".npz"))
        self.z, self.res, self.half = d["z"].astype(np.float64), float(d["res"]), float(d["half"])
        self.lat0, self.lon0 = float(d["lat0"]), float(d["lon0"])
        self.sx, self.sy, self.z0 = lay["start_e"], lay["start_n"], lay["z0"]
        a = math.radians(lay["heading_deg"])
        self.ex, self.ey = math.sin(a), math.cos(a)
        af = lay["airfield"]
        self.Xc, self.Yc, self.uX, self.uY = af["Xc"], af["Yc"], af["uX"], af["uY"]

    def to_en(self, X, Y):
        X, Y = np.asarray(X, float), np.asarray(Y, float)
        return self.sx + X * self.ex - Y * self.ey, self.sy + X * self.ey + Y * self.ex

    def to_xy(self, e, n):
        de, dn = np.asarray(e, float) - self.sx, np.asarray(n, float) - self.sy
        return de * self.ex + dn * self.ey, -de * self.ey + dn * self.ex

    def to_uv(self, X, Y):
        dX, dY = np.asarray(X, float) - self.Xc, np.asarray(Y, float) - self.Yc
        return dX * self.uX + dY * self.uY, -dX * self.uY + dY * self.uX

    def from_uv(self, u, v):
        u, v = np.asarray(u, float), np.asarray(v, float)
        return self.Xc + u * self.uX - v * self.uY, self.Yc + u * self.uY + v * self.uX

    def latlon(self, X, Y):
        e, n = self.to_en(X, Y)
        return self.lat0 + n / 111320.0, self.lon0 + e / (111320.0 * math.cos(math.radians(self.lat0)))

    def elev(self, e, n):
        e, n = np.asarray(e, float), np.asarray(n, float)
        N = self.z.shape[0]
        c = np.clip((e + self.half) / self.res - 0.5, 0, N - 1.001)
        r = np.clip((self.half - n) / self.res - 0.5, 0, N - 1.001)
        c0, r0 = np.floor(c).astype(np.int64), np.floor(r).astype(np.int64)
        fc, fr = c - c0, r - r0
        z = self.z
        a = z[r0, c0] * (1 - fc) + z[r0, c0 + 1] * fc
        b = z[r0 + 1, c0] * (1 - fc) + z[r0 + 1, c0 + 1] * fc
        return a * (1 - fr) + b * fr

    def nat(self, X, Y):
        """Natural ground above the station datum, track frame."""
        return self.elev(*self.to_en(X, Y)) - self.z0


def in_rect(X, Y, rect, grow=0.0):
    x0, x1, y0, y1 = rect
    return (X >= x0 - grow) & (X <= x1 + grow) & (Y >= y0 - grow) & (Y <= y1 + grow)


def cross_ground(site, X, Y, half):
    """Highest, lowest and mean natural ground across the formation at every station of a line."""
    X, Y = np.asarray(X, float), np.asarray(Y, float)
    tx, ty = np.gradient(X), np.gradient(Y)
    n = np.hypot(tx, ty)
    nx, ny = -ty / n, tx / n
    lat = np.array([-1.0, -0.5, 0.0, 0.5, 1.0])[None, :] * (np.zeros(len(X)) + half)[:, None]     # half: number or one per station
    g = site.nat(X[:, None] + lat * nx[:, None], Y[:, None] + lat * ny[:, None])
    return g.max(axis=1), g.min(axis=1), g.mean(axis=1)


def approaches(site, gates, levels, half, on_deck, gmax_pct):
    """gates: (x, y, heading_rad of travel away from the deck), levels: pavement height at each gate.
    Tries each as a straight APPROACH long with a constant slope and returns, for every gate that
    can be reached without a cut, (fill, x, y, heading, slope, gate index) with its least-fill slope."""
    d = np.arange(0.0, APPROACH + 0.1, 5.0)
    out = []
    for k, ((gx, gy, hd), level) in enumerate(zip(gates, levels)):
        X, Y = gx + d * math.cos(hd), gy + d * math.sin(hd)
        hi, lo, mean = cross_ground(site, X, Y, half)
        free = ~on_deck(X, Y) & (d > 4.0)
        best = None
        for sl in np.arange(-gmax_pct, gmax_pct + 0.01, 0.5) / 100.0:
            zr = level + sl * d
            if np.any((zr < hi + MARGIN)[free]):
                continue
            fill = float((zr - lo)[free].mean())
            if best is None or fill < best[0]:
                best = (fill, gx, gy, hd, float(sl), k)
        if best is not None:
            out.append(best)
    return out


# Route search grid: 60 m cells (2 x 2 DEM cells), 16 headings, and the pavement's height above the
# ground in 4 m steps. A search that keeps the road on the ground finds no route here: next to the
# station the mountainside is steeper than 45 %, and on a slope that steep only directions within a
# few degrees of the contour stay under 6 %, so a grid path cannot follow them and cannot turn.
# With the height as part of the state the road may leave the ground on fill, ramp down at its own
# grade and land again, which is what a real mountain road does at such a face.
CELL_N = 2
HEIGHTS = np.arange(0.0, 28.1, 4.0)       # pavement above the highest ground of the cell
K_FILL = 0.25                             # route cost per metre of that height (a 4 m causeway costs double)
MOVES = sorted([(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1),
                (2, 1), (2, -1), (-2, 1), (-2, -1), (1, 2), (1, -2), (-1, 2), (-1, -2)],
               key=lambda m: math.atan2(-m[1], m[0]))      # counter-clockwise from east; rows grow southwards
NH = len(MOVES)
NB = len(HEIGHTS)
MAX_TURN = 2                              # heading steps per move (45 degrees: about 75 m radius on 60 m moves)


def heading_index(e_dir, n_dir):
    a = math.atan2(n_dir, e_dir)
    return int(np.argmin([abs((math.atan2(-dr, dc) - a + math.pi) % (2 * math.pi) - math.pi) for dc, dr in MOVES]))


class Lattice:
    """Grid graph for one search grade over states (cell, heading, height above ground).
    search() runs Dijkstra from one (point, heading) at any height; path() then gives the route to
    any other state, as track-frame arrays."""

    def __init__(self, site, lay, points, grade, open_points, k_cross):
        self.site = site
        res = site.res
        self.cell = cell = res * CELL_N
        N = site.z.shape[0]
        en = [site.to_en(*p) for p in points]
        es, ns = [float(e) for e, n in en], [float(n) for e, n in en]
        pad = 1200.0
        self.c0 = c0 = max(2, int((min(es) - pad + site.half) / res))
        c1 = min(N - 2, int((max(es) + pad + site.half) / res))
        self.r0 = r0 = max(2, int((site.half - max(ns) - pad) / res))
        r1 = min(N - 2, int((site.half - min(ns) + pad) / res))
        H, W = (r1 - r0) // CELL_N, (c1 - c0) // CELL_N
        zb = site.z[r0:r0 + H * CELL_N, c0:c0 + W * CELL_N].reshape(H, CELL_N, W, CELL_N)
        ghi, gmean = zb.max(axis=(1, 3)), zb.mean(axis=(1, 3))
        zs = gaussian_filter(gmean, 0.7)
        ce = -site.half + (c0 + (np.arange(W) + 0.5) * CELL_N) * res
        rn = site.half - (r0 + (np.arange(H) + 0.5) * CELL_N) * res
        E, Nn = np.meshgrid(ce, rn)
        X, Y = site.to_xy(E, Nn)
        self.X, self.Y = X.ravel(), Y.ravel()
        self.H, self.W = H, W

        # closed ground
        blocked = in_rect(X, Y, lay["station"]["rect"], 25.0)
        if "gate_rect" in lay["station"]:
            blocked |= in_rect(X, Y, lay["station"]["gate_rect"], 25.0)
        for p in lay["platforms"].values():
            blocked |= in_rect(X, Y, p["rect"], 45.0)
        blocked |= (X > -170.0) & (X < lay["track"]["x_end"] + 200.0) & (np.abs(Y) < 110.0)
        af = lay["airfield"]
        u, v = site.to_uv(X, Y)
        blocked |= (np.abs(u) < af["L"] / 2 + 200.0) & (np.abs(v) < 100.0)             # runway and its faces
        blocked |= (np.abs(u) < af["L"] / 2 + 1000.0) & (np.abs(v) < 80.0)             # approach lights
        blocked |= in_rect(u, v, af["apron"]["rect"], 40.0)
        for px, py in open_points:
            blocked &= np.hypot(X - px, Y - py) > 90.0

        dzde = np.gradient(zs, axis=1) / cell
        dzdn = -np.gradient(zs, axis=0) / cell
        idx = np.arange(H * W, dtype=np.int64).reshape(H, W)
        rows, cols, data = [], [], []
        for k, (dc, dr) in enumerate(MOVES):
            L = cell * math.hypot(dc, dr)
            te, tn = dc / math.hypot(dc, dr), -dr / math.hypot(dc, dr)
            ne, nn = -tn, te
            rs = slice(max(0, -dr), H - max(0, dr))
            cs = slice(max(0, -dc), W - max(0, dc))
            rt = slice(max(0, -dr) + dr, H - max(0, dr) + dr)
            ct = slice(max(0, -dc) + dc, W - max(0, dc) + dc)
            ok = ~blocked[rs, cs] & ~blocked[rt, ct]
            dg = (ghi[rt, ct] - ghi[rs, cs])[ok]
            cross = ((np.abs(dzde[rs, cs] * ne + dzdn[rs, cs] * nn) + np.abs(dzde[rt, ct] * ne + dzdn[rt, ct] * nn)) / 2)[ok]
            base = L * (1.0 + k_cross * cross)
            src, tgt = idx[rs, cs][ok], idx[rt, ct][ok]
            for i, hi in enumerate(HEIGHTS):
                for j, hj in enumerate(HEIGHTS):
                    m = np.abs(hj - hi + dg) <= grade * L            # the pavement's own rise or fall on this move
                    if not m.any():
                        continue
                    c = (base[m] * (1.0 + K_FILL * (hi + hj) / 2)).astype(np.float32)
                    sm, tm = src[m], tgt[m]
                    for dk in range(-MAX_TURN, MAX_TURN + 1):
                        rows.append(((sm * NH + (k - dk) % NH) * NB + i).astype(np.int32))
                        cols.append(((tm * NH + k) * NB + j).astype(np.int32))
                        data.append(c + np.float32(TURN_COST * abs(dk)))
        self.n = H * W * NH * NB
        self.rows, self.cols, self.data = np.concatenate(rows), np.concatenate(cols), np.concatenate(data)

    def cell_of(self, p):
        e, n = self.site.to_en(*p)
        r = (int((self.site.half - n) / self.site.res) - self.r0) // CELL_N
        c = (int((e + self.site.half) / self.site.res) - self.c0) // CELL_N
        return r * self.W + c

    def heading(self, h):
        site = self.site
        return heading_index(math.cos(h) * site.ex - math.sin(h) * site.ey, math.cos(h) * site.ey + math.sin(h) * site.ex)

    def search(self, p, h):
        """From point p heading h (rad, track frame), at any height: a virtual source node feeds
        every height of the start cell at no cost."""
        base = (self.cell_of(p) * NH + self.heading(h)) * NB
        rows = np.concatenate([self.rows, np.full(NB, self.n, np.int32)])
        cols = np.concatenate([self.cols, (base + np.arange(NB)).astype(np.int32)])
        data = np.concatenate([self.data, np.full(NB, 1e-3, np.float32)])
        graph = sparse.csr_matrix((data, (rows, cols)), shape=(self.n + 1, self.n + 1))
        self.dist, self.pred = dijkstra(graph, directed=True, indices=self.n, return_predecessors=True)

    def cost_to(self, p, h):
        """Cheapest arrival at p within one heading step of h, at any height: (cost, state)."""
        c, k = self.cell_of(p), self.heading(h)
        sts = [(c * NH + (k + dk) % NH) * NB + j for dk in (-1, 0, 1) for j in range(NB)]
        return min((float(self.dist[st]), st) for st in sts)

    def path(self, st):
        out = [st]
        while True:
            q = int(self.pred[out[-1]])
            if q == self.n or q < 0:
                break
            out.append(q)
        st_ = np.array(out[::-1])
        cells = st_ // (NH * NB)
        return self.X[cells], self.Y[cells], HEIGHTS[st_ % NB]


def resample(X, Y, step):
    s = np.concatenate([[0.0], np.cumsum(np.hypot(np.diff(X), np.diff(Y)))])
    n = max(2, int(round(s[-1] / step)) + 1)
    t = np.linspace(0.0, s[-1], n)
    return np.interp(t, s, X), np.interp(t, s, Y)


def radius(X, Y):
    dx, dy = np.gradient(X), np.gradient(Y)
    ddx, ddy = np.gradient(dx), np.gradient(dy)
    k = np.abs(dx * ddy - dy * ddx) / np.maximum((dx * dx + dy * dy) ** 1.5, 1e-9)
    return 1.0 / np.maximum(k, 1e-9)


def smooth(X, Y, sigma_m, hold_m=100.0):
    """Gaussian smoothing along the line with both ends held straight for hold_m."""
    X, Y = resample(X, Y, 5.0)
    s = np.arange(len(X)) * 5.0
    # The blend from the held end into the smoothed line runs over 2.5 sigma (at least hold_m). Over a
    # fixed 100 m it packed the turn off a runway approach into a 34 m radius (2026-11-19).
    ramp = max(hold_m, 2.5 * sigma_m)
    w = np.clip((np.minimum(s, s[-1] - s) - hold_m) / ramp, 0.0, 1.0)
    w = w * w * (3 - 2 * w)
    Xs = gaussian_filter1d(X, sigma_m / 5.0, mode="nearest")
    Ys = gaussian_filter1d(Y, sigma_m / 5.0, mode="nearest")
    return X + (Xs - X) * w, Y + (Ys - Y) * w


def fit_profile(ground_hi, z_a, z_b, fixed_a, fixed_b, free, ds, grade):
    """Pavement heights: >= ground_hi + MARGIN where `free`, grade and vertical curvature limited,
    the first fixed_a stations at z_a and the last fixed_b at z_b, least total height. Returns
    (z, cut) where cut is the slack that had to be used (all zero if the road needs no cutting)."""
    n = len(ground_hi)
    I = sparse.identity(n, format="csr")
    D1 = sparse.diags([-1.0, 1.0], [0, 1], shape=(n - 1, n), format="csr")
    D2 = sparse.diags([1.0, -2.0, 1.0], [0, 1, 2], shape=(n - 2, n), format="csr")
    Z1, Z2 = sparse.csr_matrix((n - 1, n)), sparse.csr_matrix((n - 2, n))
    fr = np.flatnonzero(free)
    A = sparse.vstack([sparse.hstack([-I[fr], -I[fr]]),
                       sparse.hstack([D1, Z1]), sparse.hstack([-D1, Z1]),
                       sparse.hstack([D2, Z2]), sparse.hstack([-D2, Z2])], format="csr")
    kmax = ds * ds / VCURVE_R
    gl = (np.zeros(n - 1) + grade) * ds                     # grade: number or one per segment
    b = np.concatenate([-(ground_hi[fr] + MARGIN), gl, gl, np.full(2 * (n - 2), kmax)])
    fix = list(range(fixed_a)) + list(range(n - fixed_b, n))
    Aeq = sparse.hstack([I[fix], sparse.csr_matrix((len(fix), n))], format="csr")
    beq = np.array([z_a] * fixed_a + [z_b] * fixed_b)
    c = np.concatenate([np.ones(n), np.full(n, 1e4)])
    r = linprog(c, A_ub=A, b_ub=b, A_eq=Aeq, b_eq=beq, bounds=[(None, None)] * n + [(0.0, None)] * n, method="highs")
    if r.status != 0:
        return None, None
    return r.x[:n], r.x[n:]


def pin_beyond(P, inside, origin, normal):
    """Edge polyline P (n x 2) whose first or last run lies on a platform (`inside`). Those points
    are pulled back to where the polyline crosses the platform edge (the line through `origin`,
    `normal` pointing into the platform), so the pavement ends flush with the edge even when the
    road meets it at an angle. Returns the polyline and the crossing point (None if none)."""
    P = P.copy()
    n = len(P)
    if inside[-1]:
        i = n - 1
        while i > 0 and inside[i - 1]:
            i -= 1
        run, a, b = slice(i, n), max(i - 1, 0), i
    elif inside[0]:
        i = 0
        while i < n - 1 and inside[i + 1]:
            i += 1
        run, a, b = slice(0, i + 1), min(i + 1, n - 1), i
    else:
        return P, None
    d = (P - origin) @ normal
    t = d[a] / (d[a] - d[b]) if d[a] != d[b] else 0.0
    cross = P[a] + (P[b] - P[a]) * t
    P[run] = cross
    return P, cross


def main():
    args = sys.argv[1:]
    key = arg(args, "--site", "kilimanjaro")
    name = arg(args, "--name", "")
    tag = key + (("_" + name) if name else "")
    gmax = float(arg(args, "--grade-pct", "6")) / 100.0
    rmin = float(arg(args, "--radius", "70"))
    width = float(arg(args, "--width", "30"))
    # --max-fill: the highest the search may carry the pavement over the ground (default 28 m). On KSA
    # 2026.11's vanilla Kilimanjaro no route exists under 28 m: the ground between the runway and the
    # station has valleys deeper than that under any line within 6 % (2026-11-19).
    global HEIGHTS, NB, K_FILL, TURN_COST
    K_FILL = float(arg(args, "--k-fill", str(K_FILL)))
    TURN_COST = float(arg(args, "--turn-cost", str(TURN_COST)))
    HEIGHTS = np.arange(0.0, float(arg(args, "--max-fill", "28")) + 0.1, float(arg(args, "--fill-step", "4")))
    NB = len(HEIGHTS)
    half = width / 2 + 1.0
    lay = json.load(open(os.path.join(ROOT, "data", "sites", f"layout_{tag}.json")))
    site = Site(key, lay)
    # the deck the road enters: the manoeuvring deck beside the station where the build made one
    srect, slevel = lay["station"].get("gate_rect", lay["station"]["rect"]), lay["station"]["level"]
    gate_x = lay["station"].get("gate_x", STATION_GATE_X)
    north = lay["station"].get("gate_side", "south") == "north"     # the road crosses the deck's north edge
    gate_y = srect[3] if north else srect[2]
    af = lay["airfield"]
    ap = af["apron"]
    arect, sd = ap["rect"], ap["side"]
    rs_, rz_ = np.array(af["s"], float), np.array(af["z"], float)
    out_v = -sd                                             # the runway side away from the apron

    def on_station(X, Y):
        return in_rect(np.asarray(X, float), np.asarray(Y, float), srect)

    def on_runway(X, Y):
        u, v = site.to_uv(X, Y)
        return (np.abs(u) <= af["L"] / 2) & (np.abs(v) <= af["form"])

    # 1. gates
    s_gates = [(x, gate_y, math.radians((0.0 if north else 180.0) + deg))   # heading AWAY from the deck
               for x in np.arange(max(srect[0] + 20.0, gate_x[0]), min(srect[1] - 20.0, gate_x[1]) + 0.1, 5.0)
               for deg in (12, 18, 25, 32, 40, 50, 65, 90, 115, 130, 140, 148, 155, 162, 168)]
    half_gate = (half + FLARE[1], half + FLARE[0])          # formation half width at the deck and at the runway
    s_ok = approaches(site, s_gates, [slevel] * len(s_gates), half_gate[0], on_station, JUNCTION_GRADE * 100)
    if not s_ok:
        sys.exit("no approach to the station deck without a cut")
    # Least fill, plus GATE_TURN_COST m of fill per degree between the road's outward heading and the
    # direction to the runway. On the vanilla terrain (2026-11-19) the least-fill gate pointed 80
    # degrees away from the airfield and the route hooked round onto it with a 22 m radius.
    to_rw = math.atan2(af["Yc"] - (gate_y), af["Xc"] - np.mean(gate_x))
    def gate_cost(g):
        off = abs((g[3] - to_rw + math.pi) % (2 * math.pi) - math.pi)
        return g[0] + GATE_TURN_COST * math.degrees(off)
    s_gate = min(s_ok, key=gate_cost)
    print(f"station gate: x {s_gate[1]:.0f} on the {'north' if north else 'south'} edge, road leaves heading {math.degrees(s_gate[3]):.0f} deg from +x, "
          f"mean fill {s_gate[0]:.1f} m, slope {100 * s_gate[4]:.0f} %")
    r_gates, r_levels, r_u, r_side = [], [], [], []
    # Midway between two runway edge lights (every 60 m) and 120 or 180 m past a distance-remaining
    # sign (every 300 m), so the road's mouth misses both; at least 449 m from either end. Until
    # 2026-11-19 only the 180 m positions were tried, one every 300 m: on KSA 2026.11's vanilla
    # Kilimanjaro the runway stands on columns for all but 270 m (u 1,440 to 1,710) and none of
    # those positions fell in that stretch.
    # Both sides of the runway are tried. The first layouts had the station on the far side from the
    # apron; on the vanilla terrain it lies 8.5 km past the runway's +u end, a little to the apron side.
    for k in range(int(af["L"] // 60.0) + 1):
        uq = -af["L"] / 2 + 60.0 * k
        if (60 * k) % 300 not in (120, 180) or not 449.0 <= 60.0 * k <= af["L"] - 449.0:
            continue
        bay = int((uq + af["L"] / 2) // 30.0)
        if any(kd != "emb" for kd in af["bay_kind"][max(bay - 1, 0):bay + 2]):
            continue
        for side in (out_v, -out_v):
            for deg in RUNWAY_ANGLES:
                du, dv = math.sin(math.radians(deg)), side * math.cos(math.radians(deg))
                gx, gy = site.from_uv(uq, side * af["form"])
                r_gates.append((float(gx), float(gy), math.atan2(du * site.uY + dv * site.uX, du * site.uX - dv * site.uY)))
                r_levels.append(float(np.interp(uq, rs_, rz_)) - af["crown"] * af["form"])
                r_u.append(float(uq))
                r_side.append(float(side))
    r_ok = approaches(site, r_gates, r_levels, half_gate[1], on_runway, JUNCTION_GRADE * 100)
    if not r_ok:
        sys.exit("no way off the runway edge without a cut")
    print(f"runway gates: {len(r_ok)} of {len(r_gates)} need no cut")

    def far(g):
        return (g[1] + APPROACH * math.cos(g[3]), g[2] + APPROACH * math.sin(g[3]))
    pg = far(s_gate)

    # 2-4. route, smoothing, profile; the search grade drops until the profile needs no cut
    result = None
    for gs in np.arange(gmax - 0.005, 0.029, -0.005):
        lat_ = Lattice(site, lay, [pg] + [far(g) for g in r_ok], gs, [pg], K_CROSS * width / 16.0)
        lat_.search(pg, s_gate[3])                              # outward from the station
        best = None
        for g in r_ok:
            cost, st = lat_.cost_to(far(g), g[3] + math.pi)     # arriving at the runway
            cost += GATE_FILL_COST * g[0] + GATE_TAXI_COST * abs(r_u[g[5]] - ap["u_taxi"])
            if np.isfinite(cost) and (best is None or cost < best[0]):
                best = (cost, st, g)
        if best is None:
            print(f"search grade {100 * gs:.1f} %: no route")
            continue
        a_gate = best[2]
        a_level = r_levels[a_gate[5]]
        pa = far(a_gate)
        route = lat_.path(best[1])
        # runway -> station; the two grid nodes next to each approach go, so the smoothing has room to
        # turn from the grid's heading (22.5 degree steps, 60 m cells) onto the approach line
        route = (route[0][::-1][2:-2], route[1][::-1][2:-2])
        print(f"  search: route cost {best[0]:.0f}, {len(route[0])} moves, {int((lat_.path(best[1])[2] > 0).sum())} of them off the ground")
        X = np.concatenate([np.linspace(a_gate[1], pa[0], 13), route[0], np.linspace(pg[0], s_gate[1], 13)])
        Y = np.concatenate([np.linspace(a_gate[2], pa[1], 13), route[1], np.linspace(pg[1], s_gate[2], 13)])
        keep = np.concatenate([[True], np.hypot(np.diff(X), np.diff(Y)) > 0.5])
        X, Y = X[keep], Y[keep]
        tries = []
        for sigma in np.arange(30.0, 121.0, 10.0):              # the least smoothing that gives the radius, else the best
            Xs, Ys = resample(*smooth(X, Y, sigma, HOLD), DS)
            rad = radius(Xs, Ys)[3:-3]
            tries.append((float(rad.min()), sigma, Xs, Ys, int(rad.argmin()) + 3))
            if tries[-1][0] >= rmin:
                break
        rr, sigma, Xs, Ys, kmin = tries[-1] if tries[-1][0] >= rmin else max(tries, key=lambda t: t[0])
        # Run each end on past its gate, onto the runway shoulder and onto the deck, far enough for
        # BOTH pavement edges to cross the platform edge. Without this a road that arrives at an
        # angle leaves a wedge between its square end and the edge (the south deck edge is met at
        # about 25 degrees). The edges are pulled back to the platform edge further down.
        def run_on(xa, ya, xb, yb, edge_dir):
            """Stations past (xb, yb) along the direction a->b; edge_dir is the platform edge's direction."""
            t = np.array([xb - xa, yb - ya])
            t /= np.hypot(*t)
            sin_ = abs(t[0] * edge_dir[1] - t[1] * edge_dir[0])
            ext = min(110.0, (width / 2 + max(FLARE)) * math.sqrt(max(1.0 - sin_ * sin_, 0.0)) / max(sin_, 0.15) + 4.0)
            k = np.arange(1, int(math.ceil(ext / DS)) + 1) * DS
            return xb + t[0] * k, yb + t[1] * k
        ex_a = run_on(Xs[1], Ys[1], Xs[0], Ys[0], (site.uX, site.uY))
        ex_b = run_on(Xs[-2], Ys[-2], Xs[-1], Ys[-1], (1.0, 0.0))
        Xs = np.concatenate([ex_a[0][::-1], Xs, ex_b[0]])
        Ys = np.concatenate([ex_a[1][::-1], Ys, ex_b[1]])
        kmin += len(ex_a[0])
        s = np.concatenate([[0.0], np.cumsum(np.hypot(np.diff(Xs), np.diff(Ys)))])
        ds = float(s[-1] / (len(s) - 1))
        # junctions: distance from each gate, the flare, and the gentle grade
        d_a = np.maximum(s - s[len(ex_a[0])], 0.0)
        d_b = np.maximum(s[len(s) - 1 - len(ex_b[0])] - s, 0.0)
        hw = (width / 2 + FLARE[0] * np.clip(1.0 - d_a / FLARE_LEN, 0.0, 1.0) ** 2
              + FLARE[1] * np.clip(1.0 - d_b / FLARE_LEN, 0.0, 1.0) ** 2)
        hi, lo, mean = cross_ground(site, Xs, Ys, hw + 1.0)
        deck = on_station(Xs, Ys) | on_runway(Xs, Ys)
        dm = np.minimum(d_a, d_b)
        glim = np.where((dm[:-1] + dm[1:]) / 2 < JUNCTION_LEN, JUNCTION_GRADE, gmax)
        z, cut = fit_profile(hi, a_level, slevel, len(ex_a[0]) + 3, len(ex_b[0]) + 3, ~deck, ds, glim)
        if z is None:
            print(f"search grade {100 * gs:.1f} %: {s[-1] / 1000:.2f} km, profile infeasible")
            continue
        print(f"search grade {100 * gs:.1f} %: runway gate u {r_u[a_gate[5]]:.0f}, {s[-1] / 1000:.2f} km, min radius {rr:.0f} m "
              f"at {kmin * DS / 1000:.2f} km (smoothing {sigma:.0f} m), cut left {cut.max():.2f} m over {int((cut > 0.02).sum()) * ds:.0f} m at {s[int(cut.argmax())] / 1000:.2f} km, "
              f"deepest fill {(z - lo)[~deck].max():.1f} m")
        if result is None or cut.max() < result["cut"].max():
            result = dict(X=Xs, Y=Ys, s=s, z=z, cut=cut, hi=hi, lo=lo, mean=mean, deck=deck, rr=rr, gs=gs, ds=ds, hw=hw,
                          s_gate_a=float(s[len(ex_a[0])]), s_gate_b=float(s[len(s) - 1 - len(ex_b[0])]),
                          a_gate=a_gate, u_gate=r_u[a_gate[5]], side=r_side[a_gate[5]])
        if cut.max() < 0.02:
            break
    if result is None:
        sys.exit("no route found")
    R = result
    X, Y, s, z = R["X"], R["Y"], R["s"], R["z"]
    a_gate = R["a_gate"]
    for nm, p in lay["platforms"].items():                  # smoothing may have pulled the line towards a platform
        r = p["rect"]
        d = np.hypot(np.maximum(np.maximum(r[0] - X, X - r[1]), 0.0), np.maximum(np.maximum(r[2] - Y, Y - r[3]), 0.0)).min()
        print(f"clearance to the {nm} platform: {d:.0f} m" + ("  WARNING: under 30 m" if d < 30.0 else ""))
    if R["cut"].max() >= 0.02:
        print(f"WARNING: {R['cut'].max():.2f} m of cut is left; ground stands above the road there")

    # pavement edges, ended flush with the platform edges
    tx, ty = np.gradient(X), np.gradient(Y)
    nrm = np.hypot(tx, ty)
    nx, ny = -ty / nrm, tx / nrm
    hw = R["hw"]
    Ledge = np.column_stack([X + nx * hw, Y + ny * hw])
    Redge = np.column_stack([X - nx * hw, Y - ny * hw])
    # station: the south edge, platform on its +y side
    so, sn = np.array([0.0, gate_y]), np.array([0.0, -1.0 if north else 1.0])
    Ledge, cl = pin_beyond(Ledge, on_station(Ledge[:, 0], Ledge[:, 1]), so, sn)
    Redge, cr = pin_beyond(Redge, on_station(Redge[:, 0], Redge[:, 1]), so, sn)
    xs = sorted(c[0] for c in (cl, cr) if c is not None) or [s_gate[1] - width / 2, s_gate[1] + width / 2]
    station_gap = [xs[0] - PANEL / 2 - 0.2, xs[-1] + PANEL / 2 + 0.2, gate_y - 3.0, gate_y + 3.0]
    # runway: its formation edge on the road's side, in the airfield frame
    out_v = R["side"]                                       # the side the chosen gate is on
    ao = np.array(site.from_uv(0.0, out_v * af["form"]), float)
    an = -out_v * np.array([-site.uY, site.uX])             # pointing into the runway
    Ledge, cl = pin_beyond(Ledge, on_runway(Ledge[:, 0], Ledge[:, 1]), ao, an)
    Redge, cr = pin_beyond(Redge, on_runway(Redge[:, 0], Redge[:, 1]), ao, an)
    us = sorted(float(site.to_uv(c[0], c[1])[0]) for c in (cl, cr) if c is not None) or [R["u_gate"] - width / 2, R["u_gate"] + width / 2]
    runway_gap = [us[0] - 2.0, us[-1] + 2.0]

    free = ~R["deck"]
    fill = z - R["lo"]
    grade = np.abs(np.diff(z)) / np.diff(s)
    e, n = site.to_en(X, Y)
    lat, lon = site.latlon(X, Y)
    out_d = dict(
        site=key, layout=f"layout_{tag}.json", station_rect=srect, width_m=width, formation_half_m=half,
        junction_len_m=JUNCTION_LEN, junction_grade_pct=100 * JUNCTION_GRADE, flare_len_m=FLARE_LEN, flare_m=list(FLARE),
        s_runway_gate=round(R["s_gate_a"], 2), s_station_gate=round(R["s_gate_b"], 2), half_width=[round(float(v), 2) for v in hw],
        length_m=round(float(s[-1]), 1), climb_m=round(float(z[-1] - z[0]), 1), max_grade_pct=round(100 * float(grade.max()), 2),
        mean_grade_pct=round(100 * float(grade.mean()), 2), min_radius_m=round(R["rr"], 1), search_grade_pct=round(100 * float(R["gs"]), 1),
        fill_mean_m=round(float(fill[free].mean()), 2), fill_max_m=round(float(fill[free].max()), 2),
        fill_over_emb_max_m=round(float((fill[free] > EMB_MAX).sum() * R["ds"]), 0),
        at_grade_m=round(float((fill[free] < 1.0).sum() * R["ds"]), 0), cut_left_m=round(float(R["cut"].max()), 2),
        grade_limit_pct=100 * gmax, radius_limit_m=rmin, vcurve_radius_m=VCURVE_R,
        station_gate=dict(x=round(s_gate[1], 1), y=gate_y, arrival_deg_from_x=round(math.degrees(s_gate[3]) - 180.0, 1)),
        station_gap=[round(v, 2) for v in station_gap],
        runway_gate=dict(u=round(R["u_gate"], 1), v=out_v * af["form"], side=out_v), runway_gap_u=[round(v, 2) for v in runway_gap],
        s=[round(float(v), 2) for v in s], X=[round(float(v), 2) for v in X], Y=[round(float(v), 2) for v in Y],
        z=[round(float(v) + site.z0, 3) for v in z], e=[round(float(v), 1) for v in e], n=[round(float(v), 1) for v in n],
        left=[[round(float(a), 2), round(float(b), 2)] for a, b in Ledge], right=[[round(float(a), 2), round(float(b), 2)] for a, b in Redge],
        ground_low=[round(float(v) + site.z0, 2) for v in R["lo"]], ground_high=[round(float(v) + site.z0, 2) for v in R["hi"]],
        on_deck=[bool(v) for v in R["deck"]])
    path = os.path.join(ROOT, "data", "sites", f"road_{tag}.json")
    json.dump({key: [out_d]}, open(path, "w"))
    gj = dict(type="FeatureCollection", features=[dict(
        type="Feature", properties={k: v for k, v in out_d.items() if not isinstance(v, (list, dict))},
        geometry=dict(type="LineString", coordinates=[[round(float(b), 6), round(float(a), 6), round(float(c) + site.z0, 1)] for a, b, c in zip(lat, lon, z)]))])
    json.dump(gj, open(os.path.join(ROOT, "data", "sites", f"road_{tag}.geojson"), "w"))
    print(f"road: {s[-1] / 1000:.2f} km, climbs {z[-1] - z[0]:.0f} m, grade max {100 * grade.max():.1f} % mean {100 * grade.mean():.1f} %, "
          f"min radius {R['rr']:.0f} m, fill mean {fill[free].mean():.1f} m max {fill[free].max():.1f} m "
          f"({out_d['fill_over_emb_max_m']:.0f} m deeper than {EMB_MAX:.0f} m), {out_d['at_grade_m']:.0f} m within 1 m of the ground")
    print("wrote", os.path.relpath(path, ROOT))

    if "--plot" in args:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, (a1, a2) = plt.subplots(2, 1, figsize=(15, 13), gridspec_kw=dict(height_ratios=[2.6, 1]))
        gx, gy = np.meshgrid(np.arange(X.min() - 1500, X.max() + 1500, 30.0), np.arange(Y.min() - 1200, Y.max() + 1200, 30.0))
        gz = site.nat(gx, gy) + site.z0
        a1.contourf(gx, gy, gz, levels=30, cmap="terrain", alpha=0.7)
        cs = a1.contour(gx, gy, gz, levels=np.arange(3000, 5000, 50), colors="k", linewidths=0.3)
        a1.clabel(cs, cs.levels[::2], fontsize=6, fmt="%d")
        a1.plot(X, Y, "r-", lw=2.2, label=f"link road {s[-1] / 1000:.1f} km")
        deep = fill > EMB_MAX
        a1.plot(X[deep], Y[deep], "m.", ms=4, label=f"fill deeper than {EMB_MAX:.0f} m")
        ru = np.array([-af["L"] / 2, af["L"] / 2])
        a1.plot(*site.from_uv(ru, 0 * ru), "k-", lw=5, label="runway")
        r = arect
        a1.plot(*site.from_uv([r[0], r[1], r[1], r[0], r[0]], [r[2], r[2], r[3], r[3], r[2]]), "b-", lw=1.5, label="apron")
        r = srect
        a1.plot([r[0], r[1], r[1], r[0], r[0]], [r[2], r[2], r[3], r[3], r[2]], "g-", lw=1.5, label="station deck")
        a1.plot([-100, min(lay["track"]["x_end"], X.max() + 1400)], [0, 0], "g--", lw=1.2, label="launch track")
        for k in range(0, len(s), 100):
            a1.annotate(f"{s[k] / 1000:.0f} km", (X[k], Y[k]), fontsize=8, color="darkred")
        a1.set_aspect("equal"); a1.legend(loc="upper right"); a1.set_title("Link road, plan (track frame: +x along the launch track, metres)")
        a2.fill_between(s, R["lo"] + site.z0, R["hi"] + site.z0, color="saddlebrown", alpha=0.6, label="ground across the formation")
        a2.plot(s, z + site.z0, "r-", lw=1.5, label="pavement")
        a2.set_xlabel("distance from the runway, m"); a2.set_ylabel("m above sea level"); a2.legend(); a2.grid(alpha=0.3)
        a2.set_title(f"Profile: grade max {100 * grade.max():.1f} %, fill mean {fill[free].mean():.1f} m, max {fill[free].max():.1f} m")
        os.makedirs(os.path.join(ROOT, "blender", "renders"), exist_ok=True)
        pp = os.path.join(ROOT, "blender", "renders", f"road_{tag}_route.png")
        fig.tight_layout(); fig.savefig(pp, dpi=110)
        print("plot", pp)


if __name__ == "__main__":
    main()
