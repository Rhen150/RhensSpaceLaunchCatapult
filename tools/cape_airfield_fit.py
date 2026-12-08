"""
The Cape airfield's layout, fitted to the game's own ground: writes data/sites/layout_cape_c.json and a plan
picture, and prints every height and slope.

    python tools/cape_airfield_fit.py [--plot docs/reference_images/<name>.png]

It reads data/sites/cape_ksa.npz (the game's ground in a 30 km square round the default pad, LC-39A at
28.6083, -80.6041, sampled 2026-12-05 by `tools/ksa_terrain.sh cape_ksa 28.6083 -80.6041 15000 30`).

What the owner asked for, 2026-12-05:

- "lets make a new runway stationed close to the default launch pad ... ideally having the runway face due
  east ... same length as the current one." (4,200 x 60 m.) "4200 is a good number, some people might bring
  specialized space planes with very poor flight charactersistics that need the space."
- "im thinking we should make a more military style airfield so people can spawn in their own aircraft in a
  hangar without worrying where people are spawned." (Multiplayer: nobody spawns on the runway.)
- "lets plan for 8 hangars, i'm also thinking of one airship hangar."
- The site: "I'm leaning towards C, if we start running into issues we can adjust." C is the south-east
  slope, the first runway's centre 8.0 km east and 2.38 km south of the pad (docs/CAPE_AIRFIELD.md has the
  four sites that were compared).
- "the hangars don't necessarily have to be perfetly at the same height as the runway, but if they have
  different heights they will need very very shallow slopes that meet the runway." Here: 0.5 % at most
  (SLOPE) on every hangar loop and on the airship hangar's link.
- Of the airship hangar: "is it possible to bring the airship closer to the runway? main reason being some
  people may want super large aircraft and use the airship hangar to deploy it." So it stands end-on by the
  09 thresholds, its door towards the runways, with a 60 m link straight across both.
- "can we add multiple runways? we don't have to worry about spacing them like real life because there are
  no top vortices of course (but for aesthetics there should be some space). also can we have the roads
  blend more into eachother in terms of angle instead of everything being 90 degrees?"
- Of the proposal with a second parallel runway 450 m north, a third on heading 060, loops that leave on a
  slant, 30 degree turn-offs and round corners (docs/reference_images/cape_airfield_plan_v5_proposal_2026-12-05.png):
  "looks good, can we add few more road connections to the 3rd runway?" Hence taxiway C beside the third
  runway, its links at both ends, its turn-offs, and the two crossings carried on north to it.
- Of the same picture: "also the bottom right corner has a weird corner". There taxiway A stopped square at
  the east crossing and the last loop's leg came in 45 m short of it. Now A bends round into the crossing as
  one road, and the leg lands on the bend.

The frame of everything here and in the JSON: x east along the first (south) runway from its centre, y north
from its centre line, metres on the ground; heights are metres above the game's sea level.

Fill only. The game's ground cannot be cut: pavement set below it has the ground come up through it
(EXPORT.md, "Pavement lifted clear of the game's ground"). So every paved surface stands at least CLEAR over
the highest ground under it, and what is left is fill.

How the heights are found (solve): every runway and taxiway is a centre line with a height every 15 or 30 m,
and every hangar floor with its apron is one height. One linear programme finds the least fill that keeps:
the ground cleared; each line's slope under its limit; the runways' vertical curves over 30 km radius (ICAO
Annex 14, code 4); and pavement that lies on other pavement at the same height. For that last rule the lines
are in an order (runways, the airship link, the long taxiways, crossings, turn-offs, loops, corners), and a
point of a later line that is on an earlier line's pavement, or on a hangar's apron, takes that height.

Not the owner's, and open to change: the hangars' size (the Kilimanjaro hangar's, 120 x 85 m), the four
pairs, the arming pads, the taxiway widths, the 450 m between the parallels (he was shown it and said "looks
good"), where the mooring circle is, the south side for the hangars.
"""
import argparse
import json
import math
import os

import numpy as np

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

PAD = (28.6083, -80.6041)               # LC-39A, the middle of the terrain file
CENTRE = (8000.0, -2380.0)              # the first runway's centre: m east and north of the pad
LENGTH, WIDTH = 4200.0, 60.0            # the Kilimanjaro runway's
SHOULDER = 7.5
SECOND_Y = 450.0                        # the second runway, parallel, this far north
THIRD = (-1900.0, 800.0, 60.0, 2500.0)  # the third: its south-west end, its heading, its length
TAXIWAY_W = 30.0
A_Y, B_Y, C_OFF = -190.0, 225.0, 190.0  # taxiway A south of the first runway, B between the parallels, C this far south-east of the third
SLOPE = 0.005                           # the steepest a hangar's loop, or the airship hangar's link, may be
TAXI_SLOPE = 0.008                      # every other taxiway (ICAO allows 1.5 %; the owner wants shallow)
RUNWAY_SLOPE, RUNWAY_CURVE = 0.008, 30000.0
CLEAR = 0.5                             # paved surfaces stand this far over the highest ground under them (the ground is known every 30 m)
HANGAR_W, HANGAR_D = 120.0, 85.0        # blender/airfield.py build_hangar
APRON_D = 110.0                         # the apron in front of each hangar
DOOR_Y = -520.0                         # the eight hangars' door line. A 31 m hangar is under the 1:7 side surface from 367 m out
LOOP_Y = DOOR_Y + APRON_D + 20.0        # each pair's loop, where it runs along the aprons
PAIRS = (-1380.0, -450.0, 525.0, 1575.0)        # each pair's middle, by x; a hangar 190 m either side
BIG_X, BIG_DOOR_Y, BIG_W, BIG_L = -2040.0, -450.0, 110.0, 360.0    # the airship hangar, end-on to the runways
BIG_LINK_W = 60.0
EAST_X = 2085.0                         # where taxiway A turns north across the east ends
CROSS = (-915.0, 37.5, 1050.0)          # crossings from A to the second runway: half way between neighbouring pairs, where their loops' legs meet
LANDS = (PAIRS[0] - 465.0,) + CROSS + (EAST_X,)         # where the loops' legs meet taxiway A, west to east
TURNOFF = (((-500.0, 550.0), 0.0, A_Y), ((-450.0, 600.0), SECOND_Y, B_Y))      # 30 degree turn-offs: where they leave, which runway, which taxiway
TURNOFF_3 = 1500.0                      # and the third runway's, by distance from its south-west end
MOORING = (-1340.0, -960.0, 300.0)      # the mooring circle: middle and radius. The flattest of four spots tried near the hangar


class Ground:
    def __init__(self, key="cape_ksa"):
        d = np.load(os.path.join(ROOT, "data", "sites", key + ".npz"))
        self.z, self.res, self.half = d["z"].astype(np.float64), float(d["res"]), float(d["half"])
        self.lat0, self.lon0 = float(d["lat0"]), float(d["lon0"])

    def at(self, x, y):
        """The ground at runway-frame points."""
        e, n = CENTRE[0] + np.asarray(x, float), CENTRE[1] + np.asarray(y, float)
        last = self.z.shape[0] - 1.001
        c = np.clip((e + self.half) / self.res - 0.5, 0, last)
        r = np.clip((self.half - n) / self.res - 0.5, 0, last)
        c0, r0 = np.floor(c).astype(np.int64), np.floor(r).astype(np.int64)
        fc, fr = c - c0, r - r0
        z = self.z
        return (z[r0, c0] * (1 - fc) + z[r0, c0 + 1] * fc) * (1 - fr) + (z[r0 + 1, c0] * (1 - fc) + z[r0 + 1, c0 + 1] * fc) * fr

    def box(self, x0, x1, y0, y1):
        gx, gy = np.meshgrid(np.arange(x0, x1 + 1, 15.0), np.arange(y0, y1 + 1, 15.0))
        return self.at(gx, gy)

    def latlon(self, x, y):
        return (self.lat0 + (CENTRE[1] + y) / 111320.0,
                self.lon0 + (CENTRE[0] + x) / (111320.0 * np.cos(np.radians(self.lat0))))


# ------------------------------------------------------------------ centre lines
def fillet(pts, r, n=12):
    """The polyline with every corner replaced by an arc of radius r (less where a leg is too short for it)."""
    pts = [np.array(p, float) for p in pts]
    out = [pts[0]]
    for a, b, c in zip(pts, pts[1:], pts[2:]):
        u, v = b - a, c - b
        lu, lv = np.linalg.norm(u), np.linalg.norm(v)
        u, v = u / lu, v / lv
        th = math.acos(max(-1.0, min(1.0, float(u @ v))))
        if th < 1e-3 or not r:
            out.append(b)
            continue
        t = min(r * math.tan(th / 2), lu / 2, lv / 2)
        rr = t / math.tan(th / 2)
        side = 1.0 if u[0] * v[1] - u[1] * v[0] > 0 else -1.0
        cen = b - u * t + np.array([-u[1], u[0]]) * side * rr
        a0 = math.atan2(b[1] - u[1] * t - cen[1], b[0] - u[0] * t - cen[0])
        out += [cen + rr * np.array([math.cos(q), math.sin(q)]) for q in np.linspace(a0, a0 + side * th, n)]
    out.append(pts[-1])
    return np.array(out)


def resample(line, step):
    d = np.r_[0.0, np.cumsum(np.hypot(*np.diff(line, axis=0).T))]
    s = np.linspace(0.0, d[-1], max(1, int(math.ceil(d[-1] / step))) + 1)
    return np.column_stack([np.interp(s, d, line[:, 0]), np.interp(s, d, line[:, 1])]), s


class Path:
    """A runway or a taxiway: its centre line, sampled, and after solve() a height at every sample."""

    def __init__(self, name, kind, pts, width=TAXIWAY_W, slope=TAXI_SLOPE, radius=100.0, step=15.0, curve=None, half=None):
        self.name, self.kind, self.width, self.slope, self.curve = name, kind, width, slope, curve
        self.xy, self.s = resample(fillet(pts, radius), step)
        t = np.gradient(self.xy, axis=0)
        t /= np.linalg.norm(t, axis=1)[:, None]
        self.left = np.column_stack([-t[:, 1], t[:, 0]])
        self.half = np.full(len(self.s), width / 2) if half is None else np.array([half(x, y) for x, y in self.xy])
        self.reach = width / 2 + (SHOULDER if kind == "runway" else 0.0)      # later lines' points nearer than this are on its pavement
        self.z = None

    def need(self, g):
        out = np.full(len(self.s), -1e9)
        edge = self.half + SHOULDER
        for f in np.linspace(-1.0, 1.0, 9):
            p = self.xy + self.left * (f * edge)[:, None]
            out = np.maximum(out, g.at(p[:, 0], p[:, 1]))
        return out

    def nearest(self, p):
        a, d = self.xy[:-1], np.diff(self.xy, axis=0)
        t = np.clip(((p - a) * d).sum(1) / (d * d).sum(1), 0.0, 1.0)
        dist = np.hypot(*(a + d * t[:, None] - p).T)
        i = int(dist.argmin())
        return float(dist[i]), i, float(t[i])

    def at(self, x, y):
        _, i, t = self.nearest(np.array([x, y], float))
        return float(self.z[i] * (1 - t) + self.z[i + 1] * t)


def third(s, off=0.0):
    """A point of the third runway: s along it from its south-west end, off to its right (south-east)."""
    x0, y0, hd, _ = THIRD
    ux, uy = math.sin(math.radians(hd)), math.cos(math.radians(hd))
    return (x0 + s * ux + off * uy, y0 + s * uy - off * ux)


def network():
    """Every runway and taxiway, in the order that decides whose height a shared piece of pavement takes."""
    R = lambda name, a, b: Path(name, "runway", [a, b], WIDTH, RUNWAY_SLOPE, 0.0, 30.0, RUNWAY_CURVE)
    T = lambda name, kind, pts, **k: Path(name, kind, pts, **k)
    L3 = THIRD[3]
    out = [R("09R/27L", (-LENGTH / 2, 0.0), (LENGTH / 2, 0.0)), R("09L/27R", (-LENGTH / 2, SECOND_Y), (LENGTH / 2, SECOND_Y)), R("06/24", third(0.0), third(L3))]
    flare = lambda x, y: BIG_LINK_W / 2 + (BIG_W / 2 - BIG_LINK_W / 2) * min(1.0, max(0.0, (BIG_DOOR_Y + 120.0 - y) / 120.0))
    out.append(T("Link_Airship", "link", [(BIG_X, BIG_DOOR_Y), (BIG_X, SECOND_Y)], width=BIG_LINK_W, slope=SLOPE, half=flare))
    out.append(T("Taxiway_A", "taxiway", [(BIG_X, A_Y), (EAST_X, A_Y), (EAST_X, SECOND_Y)]))       # round the east ends as one road
    out.append(T("Taxiway_B", "taxiway", [(BIG_X, B_Y), (EAST_X, B_Y)]))
    out.append(T("Taxiway_C", "taxiway", [third(15.0), third(15.0, C_OFF), third(L3 - 15.0, C_OFF), third(L3 - 15.0)], radius=70.0))
    cx, cy = third(15.0, C_OFF)
    out.append(T("Link_West_C", "taxiway", [(BIG_X, SECOND_Y), (BIG_X, cy), (cx, cy), third(140.0, C_OFF)]))
    ux = math.sin(math.radians(THIRD[2]))
    for i, k in enumerate(CROSS):
        s = (k - third(0.0, C_OFF)[0]) / ux                    # where this crossing's line meets taxiway C
        if s < L3 - 200.0:
            px, py = third(s, C_OFF)
            out.append(T(f"Cross_{i + 1}", "taxiway", [(k, A_Y), (px, py), third(s + 140.0, C_OFF)], radius=120.0))
            out.append(T(f"Cross_{i + 1}_Back", "corner", [(k, py - 260.0), (px, py), third(s - 260.0, C_OFF)], radius=70.0))
        else:
            out.append(T(f"Cross_{i + 1}", "taxiway", [(k, A_Y), (k, SECOND_Y)]))
    for apex, yr, yt in TURNOFF:                                 # both ways from one point, at 30 degrees
        run = abs(yt - yr) / math.tan(math.radians(30.0))
        for xa in apex:
            for sg, nm in ((1, "E"), (-1, "W")):
                out.append(T(f"Turnoff_{'A' if yt == A_Y else 'B'}_{xa:+.0f}{nm}", "turnoff",
                             [(xa - sg * 260.0, yr), (xa, yr), (xa + sg * run, yt), (xa + sg * (run + 160.0), yt)], radius=350.0))
    run = C_OFF / math.tan(math.radians(30.0))
    for sg, nm in ((1, "NE"), (-1, "SW")):
        out.append(T(f"Turnoff_C_{nm}", "turnoff", [third(TURNOFF_3 - sg * 260.0), third(TURNOFF_3), third(TURNOFF_3 + sg * run, C_OFF),
                                                     third(TURNOFF_3 + sg * (run + 160.0), C_OFF)], radius=350.0))
    for i, c in enumerate(PAIRS):                                # off the taxiway on a slant, along the aprons, back on a slant
        w, e = LANDS[i], LANDS[i + 1]
        tail = (EAST_X, A_Y + 140.0) if e == EAST_X else (e + 70.0, A_Y)       # the last one lands on A's bend and goes north with it
        out.append(T(f"Loop_{i + 1}", "loop", [(w - 70.0, A_Y), (w, A_Y), (c - 265.0, LOOP_Y), (c + 265.0, LOOP_Y), (e, A_Y), tail], slope=SLOPE))
    for k in CROSS + (EAST_X,):                                  # a round corner in every angle of every square crossing
        for yt in (A_Y, B_Y):
            for sx in (1, -1):
                for sy in (1, -1):
                    if (yt == A_Y and (sy < 0 or k == EAST_X)) or (k == EAST_X and sx > 0):
                        continue
                    out.append(T(f"Corner_{k:+.0f}_{yt:+.0f}_{sx:+d}{sy:+d}", "corner", [(k + sx * 120.0, yt), (k, yt), (k, yt + sy * 120.0)], radius=70.0))
        for yr in (0.0, SECOND_Y):
            for sx in (1, -1):
                for sy in (1, -1):
                    if (k == EAST_X and sx > 0) or (yr == SECOND_Y and sy > 0 and k in (CROSS[2], EAST_X)):
                        continue
                    out.append(T(f"Corner_{k:+.0f}_{yr:+.0f}_{sx:+d}{sy:+d}", "corner", [(k + sx * 150.0, yr), (k, yr), (k, yr + sy * 150.0)], radius=90.0))
    mx, my, _ = MOORING
    out.append(T("Link_Mooring", "link", [(BIG_X, BIG_DOOR_Y - BIG_L), (BIG_X, my), (mx, my)], radius=200.0, slope=0.015))
    return out


def pads():
    """The level places: each hangar's floor with its apron, and the airship hangar's floor. (name, x0, x1, y0, y1)"""
    out = []
    for c in PAIRS:
        for x in (c - 190.0, c + 190.0):
            out.append((f"H{len(out) + 1}", x - HANGAR_W / 2 - 20.0, x + HANGAR_W / 2 + 20.0, DOOR_Y - HANGAR_D - 10.0, LOOP_Y - TAXIWAY_W / 2))
    out.append(("Airship", BIG_X - BIG_W / 2 - 10.0, BIG_X + BIG_W / 2 + 10.0, BIG_DOOR_Y - BIG_L, BIG_DOOR_Y))
    return out


def arming():
    """Arming pads: inside the first and the last loop, against taxiway A, at its height. (x0, x1, y0, y1)"""
    return [(c - 60.0, c + 60.0, A_Y - TAXIWAY_W / 2 - 120.0, A_Y - TAXIWAY_W / 2) for c in (PAIRS[0], PAIRS[3])]


def solve(g):
    from scipy.optimize import linprog
    from scipy.sparse import coo_matrix
    net, pad = network(), pads()
    start = np.cumsum([0] + [len(p.s) for p in net])
    nv = int(start[-1]) + len(pad)
    low, cost = np.zeros(nv), np.zeros(nv)
    rows = {"ub": ([], [], [], []), "eq": ([], [], [], [])}       # row, column, value, bound

    def add(kind, pairs, bound):
        r, c, v, b = rows[kind]
        k = len(b)
        for j, w in pairs:
            r.append(k), c.append(j), v.append(w)
        b.append(bound)
    for k, (_, x0, x1, y0, y1) in enumerate(pad):
        low[start[-1] + k] = float(g.box(x0, x1, y0, y1).max()) + CLEAR
        cost[start[-1] + k] = (x1 - x0) * (y1 - y0)
    arm = arming()
    for pi, p in enumerate(net):
        o = int(start[pi])
        need = p.need(g) + CLEAR
        if p.name == "Taxiway_A":                                 # the arming pads hang off it at its height
            for x0, x1, y0, y1 in arm:
                m = (p.xy[:, 0] > x0 - 8) & (p.xy[:, 0] < x1 + 8) & (p.xy[:, 1] < A_Y + 1)
                need[m] = np.maximum(need[m], float(g.box(x0, x1, y0, y1).max()) + CLEAR)
        low[o:o + len(need)] = need
        cost[o:o + len(need)] = p.width * np.gradient(p.s)
        owner = [None] * len(p.s)
        box = [(q.xy.min(0) - q.reach, q.xy.max(0) + q.reach) for q in net[:pi]]
        for i, xy in enumerate(p.xy):
            for k, (_, x0, x1, y0, y1) in enumerate(pad):
                if x0 - 1 <= xy[0] <= x1 + 1 and y0 - 1 <= xy[1] <= y1 + TAXIWAY_W / 2 + 1:
                    owner[i] = ("pad", k)
                    add("eq", [(o + i, 1.0), (int(start[-1]) + k, -1.0)], 0.0)
                    break
            if owner[i]:
                continue
            for qi, q in enumerate(net[:pi]):
                if np.any(xy < box[qi][0]) or np.any(xy > box[qi][1]):
                    continue
                d, j, t = q.nearest(xy)
                if d < q.reach:
                    owner[i] = ("path", qi)
                    add("eq", [(o + i, 1.0), (int(start[qi]) + j, -(1 - t)), (int(start[qi]) + j + 1, -t)], 0.0)
                    break
        for i in range(len(p.s) - 1):
            if owner[i] is not None and owner[i] == owner[i + 1]:
                continue                                            # both on the same earlier pavement: that one's own slope rule holds
            ds = p.s[i + 1] - p.s[i]
            add("ub", [(o + i + 1, 1.0), (o + i, -1.0)], p.slope * ds)
            add("ub", [(o + i + 1, -1.0), (o + i, 1.0)], p.slope * ds)
        if p.curve:
            for i in range(1, len(p.s) - 1):
                ds = p.s[i + 1] - p.s[i]
                add("ub", [(o + i - 1, 1.0), (o + i, -2.0), (o + i + 1, 1.0)], ds * ds / p.curve)
                add("ub", [(o + i - 1, -1.0), (o + i, 2.0), (o + i + 1, -1.0)], ds * ds / p.curve)
    mat = lambda k: coo_matrix((rows[k][2], (rows[k][0], rows[k][1])), shape=(len(rows[k][3]), nv)).tocsr()
    res = linprog(cost, A_ub=mat("ub"), b_ub=rows["ub"][3], A_eq=mat("eq"), b_eq=rows["eq"][3], bounds=[(v, None) for v in low], method="highs")
    if not res.success:
        raise SystemExit("cape_airfield_fit: no heights meet every rule: " + res.message)
    for pi, p in enumerate(net):
        p.z = res.x[int(start[pi]):int(start[pi + 1])]
        p.fill = p.z - (low[int(start[pi]):int(start[pi + 1])] - CLEAR)
    return net, [(n, x0, x1, y0, y1, float(res.x[int(start[-1]) + k])) for k, (n, x0, x1, y0, y1) in enumerate(pad)]


def fit(g):
    net, pad = solve(g)
    by = {p.name: p for p in net}
    r2 = lambda v: round(float(v), 2)
    lat, lon = g.latlon(0.0, 0.0)
    out = dict(
        site="cape_c", terrain="cape_ksa", frame="x east along the first (south) runway from its centre, y north from its centre line, m; heights m above sea level",
        rule=f"fill only: every paved surface at least {CLEAR} m over the highest ground under it",
        pad=dict(lat=PAD[0], lon=PAD[1]), centre=dict(east_of_pad_m=CENTRE[0], north_of_pad_m=CENTRE[1], lat=round(float(lat), 6), lon=round(float(lon), 6)),
        runways=[], taxiways=[], hangars=[], arming_pads=[])
    for p in net:
        slope = np.abs(np.diff(p.z) / np.diff(p.s))
        d = dict(name=p.name, kind=p.kind, width_m=p.width, steepest_pct=r2(100 * slope.max()), fill_m=[r2(p.fill.min()), r2(p.fill.mean()), r2(p.fill.max())],
                 pts=[[round(float(x), 2), round(float(y), 2), round(float(z), 3)] for (x, y), z in zip(p.xy, p.z)])
        if p.kind == "runway":
            d.update(heading_deg=round(math.degrees(math.atan2(p.xy[-1, 0] - p.xy[0, 0], p.xy[-1, 1] - p.xy[0, 1])), 1), length_m=r2(p.s[-1]),
                     start_m=r2(p.z[0]), end_m=r2(p.z[-1]), mean_grade_pct=r2(100 * (p.z[-1] - p.z[0]) / p.s[-1]))
            out["runways"].append(d)
        else:
            if p.half.max() > p.width / 2 + 0.01:
                d["half_m"] = [r2(h) for h in p.half]
            out["taxiways"].append(d)
    for k, (name, x0, x1, y0, y1, h) in enumerate(pad):
        ground = g.box(x0, x1, y0, y1)
        if name == "Airship":
            la, lo = g.latlon(BIG_X, BIG_DOOR_Y - BIG_L / 2)
            link = by["Link_Airship"]
            there = by["09R/27L"].at(BIG_X, 0.0)
            out["airship_hangar"] = dict(
                x=BIG_X, door_y=BIG_DOOR_Y, width_m=BIG_W, length_m=BIG_L, faces="north, and a second door south to the mooring circle",
                floor_m=r2(h), runway_there_m=r2(there), slope_pct=r2(100 * (h - there) / (abs(BIG_DOOR_Y) - WIDTH / 2 - SHOULDER)),
                fill_m=[r2((h - ground).min()), r2((h - ground).max())], link_fill_m=[r2(link.fill.min()), r2(link.fill.max())],
                lat=round(float(la), 6), lon=round(float(lo), 6))
            continue
        x, loop = (x0 + x1) / 2, by[f"Loop_{k // 2 + 1}"]
        land = LANDS[k // 2 + (k % 2)]                          # where this hangar's nearer leg meets taxiway A
        there = by["Taxiway_A"].at(land, A_Y)
        way = math.hypot(land - (PAIRS[k // 2] + (265.0 if k % 2 else -265.0)), A_Y - LOOP_Y) + 75.0
        la, lo = g.latlon(x, DOOR_Y - HANGAR_D / 2)
        out["hangars"].append(dict(
            name=name, x=x, door_y=DOOR_Y, width_m=HANGAR_W, depth_m=HANGAR_D, apron_depth_m=APRON_D, faces="north", rect=[x0, x1, y0, y1],
            floor_m=r2(h), taxiway_there_m=r2(there), slope_pct=r2(100 * (h - there) / way), loop_steepest_pct=r2(100 * (np.abs(np.diff(loop.z) / np.diff(loop.s)) * (loop.xy[1:, 1] < A_Y - 16.0) * (loop.xy[:-1, 1] < A_Y - 16.0)).max()),
            fill_m=[r2((h - ground).min()), r2((h - ground).max())], lat=round(float(la), 6), lon=round(float(lo), 6)))
    for x0, x1, y0, y1 in arming():
        out["arming_pads"].append(dict(rect=[x0, x1, y0, y1], height="taxiway A's at the same x"))
    th, rr = np.linspace(0, 2 * np.pi, 72), np.linspace(0, MOORING[2], 9)
    gm = np.array([g.at(MOORING[0] + r * np.cos(th), MOORING[1] + r * np.sin(th)) for r in rr])
    out["mooring_circle"] = dict(x=MOORING[0], y=MOORING[1], radius_m=MOORING[2], ground_m=[r2(gm.min()), r2(gm.max())])
    return out


def report(o):
    print(f"Cape airfield, site C, centre {o['centre']['lat']}, {o['centre']['lon']}")
    for r in o["runways"]:
        print(f"runway {r['name']:8} {r['length_m']:.0f} x {r['width_m']:.0f} m, heading {r['heading_deg']:.0f}: {r['start_m']} m to {r['end_m']} m, mean {r['mean_grade_pct']:+.2f} %, "
              f"steepest {r['steepest_pct']:.2f} %; fill {r['fill_m'][0]:.1f} to {r['fill_m'][2]:.1f} m, mean {r['fill_m'][1]:.1f}")
    kinds = {}
    for t in o["taxiways"]:
        k = kinds.setdefault(t["kind"], [0, 0.0, 0.0, 0.0])
        ln = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(t["pts"], t["pts"][1:]))
        k[0] += 1
        k[1] += ln
        k[2], k[3] = max(k[2], t["steepest_pct"]), max(k[3], t["fill_m"][2])
    for kind, (n, ln, st, fl) in kinds.items():
        print(f"{kind:8} {n:3} pieces, {ln / 1000:5.1f} km, steepest {st:.2f} %, deepest fill {fl:.1f} m")
    print("hangar      x   floor_m  taxiway_m  slope_%  loop_%  fill_m")
    for h in o["hangars"]:
        print(f"  {h['name']:3} {h['x']:7.0f} {h['floor_m']:8.1f} {h['taxiway_there_m']:9.1f} {h['slope_pct']:8.2f} {h['loop_steepest_pct']:7.2f}   {h['fill_m'][0]:.1f} to {h['fill_m'][1]:.1f}")
    a = o["airship_hangar"]
    print(f"airship hangar {a['width_m']:.0f} x {a['length_m']:.0f} m: floor {a['floor_m']} m, first runway there {a['runway_there_m']} m, slope {a['slope_pct']:+.2f} %, "
          f"fill {a['fill_m'][0]} to {a['fill_m'][1]} m; fill under its link {a['link_fill_m'][0]:.1f} to {a['link_fill_m'][1]:.1f} m")
    m = o["mooring_circle"]
    print(f"mooring circle r {m['radius_m']:.0f} m: ground {m['ground_m'][0]} to {m['ground_m'][1]} m")


def edges(t):
    """A path's two edges, from its JSON."""
    p = np.array(t["pts"])[:, :2]
    tg = np.gradient(p, axis=0)
    tg /= np.linalg.norm(tg, axis=1)[:, None]
    half = np.array(t.get("half_m", [t["width_m"] / 2] * len(p)))[:, None]
    left = np.column_stack([-tg[:, 1], tg[:, 0]]) * half
    return p + left, p - left


def plot(g, o, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Circle, Polygon, Rectangle
    fig, ax = plt.subplots(figsize=(24, 16.5), dpi=100)
    X, Y = np.arange(-3000, 3001, 30.0), np.arange(-1800, 2301, 30.0)
    GX, GY = np.meshgrid(X, Y)
    G = g.at(GX, GY)
    ax.contourf(X, Y, G, levels=[-50, 0], colors=["#274b7a"])
    cf = ax.contourf(X, Y, G, levels=np.arange(0, 41, 1), cmap="YlGn_r", alpha=0.85, extend="max")
    cs = ax.contour(X, Y, G, levels=np.arange(0, 41, 2), colors="k", linewidths=0.4, alpha=0.45)
    ax.clabel(cs, fmt="%d m", fontsize=8)
    fig.colorbar(cf, ax=ax, fraction=0.02, pad=0.01, label="the game's ground, m above sea level")
    for t in o["taxiways"]:
        a, b = edges(t)
        ax.add_patch(Polygon(np.vstack([a, b[::-1]]), fc="#3a3a3a", ec="#3a3a3a", lw=0.6, zorder=3))
    for x0, x1, y0, y1 in (p["rect"] for p in o["arming_pads"]):
        ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc="#5a5a5a", ec="#ffd24a", lw=1.5, zorder=3))
        ax.text((x0 + x1) / 2, y0 - 12, "arming pad", ha="center", va="top", fontsize=9, zorder=6)
    for r in o["runways"]:
        a, b = edges(r)
        ax.add_patch(Polygon(np.vstack([a, b[::-1]]), fc="#141414", ec="white", lw=1.2, zorder=4))
        p, rot = np.array(r["pts"]), 90.0 - r["heading_deg"]
        mid = p[len(p) // 2]
        ax.text(mid[0], mid[1], f"RUNWAY {r['name']}   {r['length_m']:,.0f} x {r['width_m']:.0f} m", color="white", fontsize=10, weight="bold", ha="center", va="center",
                rotation=rot, rotation_mode="anchor", zorder=5)
        d = (p[-1, :2] - p[0, :2]) / np.linalg.norm(p[-1, :2] - p[0, :2])
        ax.text(*(p[0, :2] - d * 40), f"{r['start_m']:.1f} m", ha="right", va="center", fontsize=10, weight="bold", rotation=rot, rotation_mode="anchor")
        ax.text(*(p[-1, :2] + d * 40), f"{r['end_m']:.1f} m", ha="left", va="center", fontsize=10, weight="bold", rotation=rot, rotation_mode="anchor")
    for h in o["hangars"]:
        x0, x1, y0, y1 = h["rect"]
        ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc="#6a6a6a", ec="none", zorder=3))
        ax.add_patch(Rectangle((h["x"] - HANGAR_W / 2, DOOR_Y - HANGAR_D), HANGAR_W, HANGAR_D, fc="#c9772e", ec="k", lw=1.2, zorder=4))
        ax.text(h["x"], DOOR_Y - HANGAR_D / 2, h["name"], ha="center", va="center", fontsize=11, weight="bold", zorder=5)
        ax.text(h["x"], DOOR_Y - HANGAR_D - 22, f"{h['floor_m']:.1f} m\n{h['slope_pct']:+.2f} %", ha="center", va="top", fontsize=9, zorder=5)
    a = o["airship_hangar"]
    ax.add_patch(Rectangle((BIG_X - BIG_W / 2, BIG_DOOR_Y - BIG_L), BIG_W, BIG_L, fc="#8a5fd0", ec="k", lw=1.4, zorder=4))
    ax.text(BIG_X, BIG_DOOR_Y - BIG_L / 2, f"AIRSHIP\nHANGAR\n{BIG_W:.0f} x {BIG_L:.0f} m\nfloor {a['floor_m']:.1f} m\n{a['slope_pct']:+.2f} %",
            ha="center", va="center", fontsize=9, weight="bold", color="white", zorder=5)
    mx, my, mr = MOORING
    ax.add_patch(Circle((mx, my), mr, fc="none", ec="#8a5fd0", lw=2, ls="--", zorder=4))
    ax.text(mx, my - 70, f"mooring circle\nr {mr:.0f} m, {o['mooring_circle']['ground_m'][0]:.0f} to {o['mooring_circle']['ground_m'][1]:.0f} m", ha="center", va="top",
            fontsize=10, color="#3d1f80", weight="bold")
    cpt = third(700.0, C_OFF)
    for name, at, to in (("A", (-1960, A_Y), (-2350, -120)), ("B", (-1500, B_Y), (-1560, 330)), ("C", cpt, (cpt[0] + 160, cpt[1] - 130))):
        ax.annotate(f"taxiway {name}", xy=at, xytext=to, fontsize=10, weight="bold", ha="center", arrowprops=dict(arrowstyle="-", lw=1), bbox=dict(fc="white", alpha=0.8, lw=0), zorder=6)
    ax.annotate("to LC-39A, 8.3 km", xy=(-2950, 1500), xytext=(-2600, 1380), fontsize=11, arrowprops=dict(arrowstyle="->", lw=1.5))
    ax.text(-2950, -1750, "Cape airfield, site C. North up. Under each hangar: its floor height, and the slope from it down to taxiway A. A spawn point in each hangar.\n"
            "Dark grey: taxiways (30 m; the airship hangar's link 60 m). Fill only: nothing is cut into the game's ground.", fontsize=11, va="bottom",
            bbox=dict(fc="white", alpha=0.85, lw=0))
    ax.set_aspect("equal")
    ax.set_xlim(-3000, 3000)
    ax.set_ylim(-1800, 2300)
    ax.set_xlabel("m east of the first runway's centre")
    ax.set_ylabel("m north of the first runway's centre line")
    fig.tight_layout()
    fig.savefig(path)
    print("plan:", path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plot", default="", help="also draw the plan to this file")
    a = ap.parse_args()
    g = Ground()
    o = fit(g)
    report(o)
    out = os.path.join(ROOT, "data", "sites", "layout_cape_c.json")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(o, f, separators=(",", ":"))
    print("wrote", os.path.relpath(out, ROOT))
    if a.plot:
        plot(g, o, a.plot)


if __name__ == "__main__":
    main()
