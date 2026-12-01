"""
Airfield siting, no cuts. Finds where a runway of a given length fits on the real terrain round the
launch station with the least fill, the same rule as the track: the heightmap is never lowered, so
the pavement is everywhere at or above natural ground and the gap is concrete embankment (or a deck
on columns where it gets deep, as at Madeira).

    python tools/airfield_fit.py [--site kilimanjaro] [--fit <align_results file>] [--length 4200]
                                 [--slope-pct 1.5] [--radius-km 12] [--max-elev 4400]
    python tools/airfield_fit.py --refit [--site kilimanjaro] [--tag ""]

--refit keeps the site already chosen (centre, heading, apron) and only solves the pavement heights
again against a dense reading of the ground: every 5 m over the whole formation, the turn pads at
both ends included, plus REFIT_REACH beyond its edges. The search reads the ground at five points
across each 30 m station, which is enough to rank sites but let the hillside stand up to 0.7 m
above the pavement edge between those points (owner 2026-11-16: "this piece is sticking through
the terrain a bit", Airfield_Runway_00). Run it after the search; the link road needs a new fit
afterwards (tools/road_fit.py) because the runway moves up a little.

Search
    1. Screen every centre on a 150 m grid within --radius-km of the station and every heading in
       5 degree steps with a straight grade (best of 9 slopes), keeping off the track corridor.
    2. Refine the best distinct candidates with a linear programme (scipy HiGHS): pavement heights
       every 30 m, never below the highest ground across the 80 m formation, slope at most
       --slope-pct, vertical curve radius at least 30 km (ICAO Annex 14, code 4), objective = fill.
    3. Check a 2 % obstacle surface off each end out to 10 km; at least one end must be clear
       (a one-way mountain strip lands uphill and departs downhill over the clear end).
    4. Fit an apron beside the runway and a stub taxiway to it, both also never below the ground.

Limits used (stated, so they can be argued with): runway 60 m wide plus 7.5 m shoulders (wider than
the 45 m standard, for odd aircraft), strip kept free of anything tall 150 m either side, slope
1.5 % (ICAO allows 1 % for the largest aircraft and 2 % for small ones; high mountain airports sit
in between), length 4,200 m (Daocheng Yading, 4,411 m elevation, has 4,200 m).

Outputs data/sites/airfield_<site>.json (layout in the DEM's east/north metres, heights in metres
above sea level) and prints the ranking.
"""
import json
import math
import os
import sys

import numpy as np
from scipy import sparse
from scipy.optimize import linprog

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, ".."))

DX = 30.0
RWY_W = 60.0
SHOULDER = 7.5
FORM_HALF = 40.0            # formation half width: runway, shoulders and edge kerb
STRIP_HALF = 150.0          # nothing tall inside this
VCURVE_R = 30000.0
EMB_MAX = 15.0              # deeper than this the runway is a deck on columns
APRON = (420.0, 220.0)      # along runway, across
APRON_OFFSET = 190.0        # apron near edge from the runway centreline
TAXI_W = 30.0
TAXI_SLOPE = 0.03
OBST_SLOPE = 0.02
OBST_LEN = 10000.0
TRACK_CLEAR = 600.0
TURN_PAD = (150.0, 85.0)    # as blender/airfield.py: length along the runway, outer edge from the centreline
REFIT_REACH = 10.0          # ground read this far beyond the formation: the terrain mesh has 10 m cells,
                            # so a height just outside the edge reaches in under the pavement
REFIT_STEP = 5.0


def arg(args, name, default):
    return args[args.index(name) + 1] if name in args else default


class Dem:
    def __init__(self, key):
        d = np.load(os.path.join(ROOT, "data", "sites", key + ".npz"))
        self.z, self.res, self.half = d["z"].astype(np.float64), float(d["res"]), float(d["half"])
        self.lat0, self.lon0 = float(d["lat0"]), float(d["lon0"])

    def at(self, e, n):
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

    def latlon(self, e, n):
        return self.lat0 + n / 111320.0, self.lon0 + e / (111320.0 * math.cos(math.radians(self.lat0)))


def seg_dist(px, py, ax, ay, bx, by):
    """Distance from points (px, py) to the segment a-b."""
    dx, dy = bx - ax, by - ay
    t = np.clip(((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy), 0.0, 1.0)
    return np.hypot(px - (ax + t * dx), py - (ay + t * dy))


def cross_section(dem, ce, cn, hdg, L):
    """Highest and mean ground across the formation at every station. ce, cn may be arrays."""
    a = math.radians(hdg)
    ux, uy = math.sin(a), math.cos(a)           # along the runway
    vx, vy = -uy, ux                            # to its left
    s = np.arange(0.0, L + 0.1, DX) - L / 2
    lat = np.array([-FORM_HALF, -FORM_HALF / 2, 0.0, FORM_HALF / 2, FORM_HALF])
    ce, cn = np.asarray(ce, float)[..., None, None], np.asarray(cn, float)[..., None, None]
    e = ce + s[:, None] * ux + lat[None, :] * vx
    n = cn + s[:, None] * uy + lat[None, :] * vy
    g = dem.at(e, n)
    return s, g.max(axis=-1), g.mean(axis=-1)


def screen(dem, station, track, L, smax, radius, max_elev):
    sx, sy = station
    grid = np.arange(-radius, radius + 1, 150.0)
    ce, cn = np.meshgrid(sx + grid, sy + grid)
    ce, cn = ce.ravel(), cn.ravel()
    keep = (np.hypot(ce - sx, cn - sy) <= radius) & (np.abs(ce) < dem.half - L) & (np.abs(cn) < dem.half - L)
    ce, cn = ce[keep], cn[keep]
    out = []
    slopes = np.linspace(-smax, smax, 9)
    for hdg in range(0, 180, 5):
        a = math.radians(hdg)
        ux, uy = math.sin(a), math.cos(a)
        ok = np.ones(len(ce), bool)
        for t in np.linspace(-0.5, 0.5, 15):     # keep the whole strip off the track corridor
            ok &= seg_dist(ce + t * L * ux, cn + t * L * uy, *track) > TRACK_CLEAR
        if not ok.any():
            continue
        s, gmax, gmean = cross_section(dem, ce[ok], cn[ok], hdg, L)
        best = np.full(ok.sum(), np.inf)
        bmaxh = np.zeros(ok.sum())
        belev = np.zeros(ok.sum())
        for b in slopes:
            lift = (gmax - b * s).max(axis=1)
            h = lift[:, None] + b * s - gmean
            fill = h.mean(axis=1)
            better = fill < best
            best = np.where(better, fill, best)
            bmaxh = np.where(better, h.max(axis=1), bmaxh)
            belev = np.where(better, lift, belev)
        good = belev < max_elev
        for i in np.flatnonzero(good):
            out.append((float(best[i]), float(ce[ok][i]), float(cn[ok][i]), hdg, float(bmaxh[i]), float(belev[i])))
    out.sort()
    return out


def dense_section(dem, ce, cn, hdg, L, side):
    """Height the pavement centreline needs at every station to stand on the ground everywhere:
    highest ground over the formation (turn pads on `side` included) within half a bay of the
    station and REFIT_REACH further, with the crossfall added back where the ground is off the
    centreline. Returns (s, need, mean ground)."""
    a = math.radians(hdg)
    ux, uy = math.sin(a), math.cos(a)
    vx, vy = -uy, ux
    s = np.arange(0.0, L + 0.1, DX) - L / 2
    need, mean = [], []
    for u in s:
        lo, hi = -FORM_HALF, FORM_HALF
        if abs(u) > L / 2 - TURN_PAD[0] - DX / 2 - REFIT_REACH:
            lo, hi = (lo, TURN_PAD[1]) if side > 0 else (-TURN_PAD[1], hi)
        uu = np.arange(max(-L / 2 - REFIT_REACH, u - DX / 2 - REFIT_REACH), min(L / 2 + REFIT_REACH, u + DX / 2 + REFIT_REACH) + 0.1, REFIT_STEP)
        vv = np.arange(lo - REFIT_REACH, hi + REFIT_REACH + 0.1, REFIT_STEP)
        gu, gv = np.meshgrid(uu, vv)
        g = dem.at(ce + gu * ux + gv * vx, cn + gu * uy + gv * vy)
        need.append(float((g + 0.015 * np.minimum(np.abs(gv), FORM_HALF)).max()))
        mean.append(float(g.mean()))
    return s, np.array(need), np.array(mean)


def refine(dem, ce, cn, hdg, L, smax, section=None):
    """Linear programme for the pavement profile. Returns (s, z, gmax, gmean)."""
    s, gmax, gmean = section or cross_section(dem, ce, cn, hdg, L)
    n = len(s)
    rows, cols, vals, ub = [], [], [], []

    def add(idx, coef, bound):
        r = len(ub)
        for i, c in zip(idx, coef):
            rows.append(r)
            cols.append(i)
            vals.append(c)
        ub.append(bound)
    for i in range(n - 1):
        add((i + 1, i), (1.0, -1.0), smax * DX)
        add((i + 1, i), (-1.0, 1.0), smax * DX)
    k = DX * DX / VCURVE_R
    for i in range(1, n - 1):
        add((i - 1, i, i + 1), (1.0, -2.0, 1.0), k)
        add((i - 1, i, i + 1), (-1.0, 2.0, -1.0), k)
    A = sparse.csr_matrix((vals, (rows, cols)), shape=(len(ub), n))
    res = linprog(np.ones(n), A_ub=A, b_ub=np.array(ub), bounds=[(g + 0.3, None) for g in gmax], method="highs")
    if not res.success:
        return None
    return s, res.x, gmax, gmean


def obstacle_clear(dem, e0, n0, z0, ux, uy):
    """True if a 2 % surface from a runway end clears the ground out to 10 km (10 % splay)."""
    d = np.arange(60.0, OBST_LEN + 1, 60.0)
    worst = -1e9
    for f in (-1.0, -0.5, 0.0, 0.5, 1.0):
        w = f * (STRIP_HALF + 0.10 * d)
        g = dem.at(e0 + d * ux - w * uy, n0 + d * uy + w * ux)
        worst = max(worst, float((g - (z0 + OBST_SLOPE * d)).max()))
    return worst <= 0.0, worst


def fit_apron(dem, ce, cn, hdg, L, s, z):
    """Apron beside the runway, deck at the highest ground under it, joined by a stub taxiway whose
    straight grade stays at or above the ground. Returns the cheapest, or None."""
    a = math.radians(hdg)
    ux, uy = math.sin(a), math.cos(a)
    vx, vy = -uy, ux
    al, aw = APRON
    best = None
    for side in (-1.0, 1.0):
        for uc in np.arange(-L / 2 + al / 2 + 150.0, L / 2 - al / 2 - 150.0 + 1, 60.0):
            gu, gv = np.meshgrid(np.linspace(uc - al / 2, uc + al / 2, 15),
                                 side * np.linspace(APRON_OFFSET, APRON_OFFSET + aw, 9))
            g = dem.at(ce + gu * ux + gv * vx, cn + gu * uy + gv * vy)
            level = float(g.max()) + 0.3
            zr = float(np.interp(uc, s, z))
            run = APRON_OFFSET - RWY_W / 2
            if abs(level - zr) > TAXI_SLOPE * run:
                continue
            tv = np.linspace(RWY_W / 2, APRON_OFFSET, 12)
            tz = zr + (level - zr) * (tv - RWY_W / 2) / run
            tg = np.max([dem.at(ce + (uc + o) * ux + side * tv * vx, cn + (uc + o) * uy + side * tv * vy)
                         for o in (-TAXI_W / 2, 0.0, TAXI_W / 2)], axis=0)
            if (tg > tz - 0.2).any():
                continue
            fill = float((level - g).mean())
            if best is None or fill < best["fill_mean_m"]:
                best = dict(side=int(side), u_centre=float(uc), level_elev_m=round(level, 2), fill_mean_m=round(fill, 2),
                            fill_max_m=round(float((level - g).max()), 2), taxi_slope_pct=round(100 * (level - zr) / run, 2))
    return best


def refit(key, tag, smax):
    """Solve the chosen site's pavement heights again on the dense ground reading (see the top)."""
    dem = Dem(key)
    out = os.path.join(ROOT, "data", "sites", f"airfield_{key}{tag}.json")
    doc = json.load(open(out))
    r = doc[key][0]
    ce, cn, hdg, L, ap = r["centre_e"], r["centre_n"], r["heading_deg"], r["length_m"], r["apron"]
    old = np.array(r["z"])
    res = refine(dem, ce, cn, hdg, L, smax, dense_section(dem, ce, cn, hdg, L, ap["side"]))
    if res is None:
        print("refit: no profile satisfies the slope and vertical curve limits on the dense ground")
        return
    s, z, need, gmean = res
    # the centreline constraint carries the crossfall, so the fill figures use the formation edge level
    hfill = z - 0.015 * FORM_HALF - gmean
    run = APRON_OFFSET - RWY_W / 2
    zr = float(np.interp(ap["u_centre"], s, z))
    # the apron: the same dense reading under it, and raised with the runway where the stub taxiway
    # would otherwise be steeper than TAXI_SLOPE
    a = math.radians(hdg)
    ux, uy = math.sin(a), math.cos(a)
    vx, vy = -uy, ux
    gu, gv = np.meshgrid(np.arange(ap["u_centre"] - APRON[0] / 2 - REFIT_REACH, ap["u_centre"] + APRON[0] / 2 + REFIT_REACH + 0.1, REFIT_STEP),
                         ap["side"] * np.arange(APRON_OFFSET - REFIT_REACH, APRON_OFFSET + APRON[1] + REFIT_REACH + 0.1, REFIT_STEP))
    g = dem.at(ce + gu * ux + gv * vx, cn + gu * uy + gv * vy)
    level = max(ap["level_elev_m"], float(g.max()) + 0.3, zr - TAXI_SLOPE * run)
    print(f"refit: apron raised {level - ap['level_elev_m']:.2f} m")
    ap.update(level_elev_m=round(level, 2), fill_mean_m=round(float((level - g).mean()), 2), fill_max_m=round(float((level - g).max()), 2),
              taxi_slope_pct=round(100 * (level - zr) / run, 2))
    if abs(level - zr) > TAXI_SLOPE * run + 0.01:
        print(f"refit: WARNING taxiway now {ap['taxi_slope_pct']} %, over {100 * TAXI_SLOPE:.0f} %")
    for sgn, zi, k in ((-1.0, z[0], "a"), (1.0, z[-1], "b")):
        ok, worst = obstacle_clear(dem, ce + sgn * L / 2 * ux, cn + sgn * L / 2 * uy, zi, sgn * ux, sgn * uy)
        r[f"end_{k}_clear"], r[f"end_{k}_worst_m"] = bool(ok), round(worst, 1)
    r.update(fill_mean_m=round(float(hfill.mean()), 2), fill_max_m=round(float(hfill.max()), 2),
             fill_volume_mm3=round(float(hfill.sum() * DX * 2 * FORM_HALF) / 1e6, 2), deck_m=float((hfill > EMB_MAX).sum() * DX),
             elev_low_end_m=round(float(z[0]), 1), elev_high_end_m=round(float(z[-1]), 1), elev_mean_m=round(float(z.mean()), 1),
             slope_max_pct=round(float(np.abs(np.diff(z)).max() / DX * 100), 2),
             z=[round(float(v), 2) for v in z], ground_max=[round(float(v), 2) for v in need],
             ground_mean=[round(float(v), 2) for v in gmean], refit="dense")
    json.dump(doc, open(out, "w"))
    lift = z - old
    print(f"refit {os.path.relpath(out, ROOT)}: pavement raised {lift.mean():.2f} m on average, {lift.max():.2f} m at most "
          f"(u = {s[int(lift.argmax())]:.0f} m), lowered at most {-lift.min():.2f} m; slope {r['slope_max_pct']} %, "
          f"taxiway {ap['taxi_slope_pct']} %, ends clear A {r['end_a_clear']} B {r['end_b_clear']}")


def main():
    args = sys.argv[1:]
    key = arg(args, "--site", "kilimanjaro")
    if "--refit" in args:
        refit(key, arg(args, "--tag", ""), float(arg(args, "--slope-pct", "1.5")) / 100.0)
        return
    fit_file = arg(args, "--fit", "align_results_v650_a4g_sag2g_crest1g_rmin20_dec8g_hdg70-110.json")
    L = float(arg(args, "--length", "4200"))
    smax = float(arg(args, "--slope-pct", "1.5")) / 100.0
    radius = float(arg(args, "--radius-km", "12")) * 1000.0
    max_elev = float(arg(args, "--max-elev", "4400"))
    # The link road has to reach the runway at no more than 6 %. On KSA 2026.11's vanilla Kilimanjaro
    # the best earthworks site was 1,320 m below the station, more than 20 km of road away, and the
    # road search found no route. A site is only kept if the height difference to the station is at
    # most this, and the ranking adds 1 Mm3 per 100 m of it.
    max_drop = float(arg(args, "--max-drop", "400"))
    tag = arg(args, "--tag", "")
    dem = Dem(key)
    fit = json.load(open(os.path.join(ROOT, "data", "sites", fit_file)))[key][0]
    sx, sy = fit["start_x"], fit["start_y"]
    h = math.radians(fit["heading_deg"])
    tl = fit["x"][-1]
    track = (sx - 300 * math.sin(h), sy - 300 * math.cos(h), sx + tl * math.sin(h), sy + tl * math.cos(h))

    cands = screen(dem, (sx, sy), track, L, smax, radius, max_elev)
    print(f"{len(cands)} screened candidates; best straight-grade mean fill {cands[0][0]:.1f} m")
    picked = []
    for c in cands:
        if all(math.hypot(c[1] - p[1], c[2] - p[2]) > 600.0 or abs(c[3] - p[3]) > 20 for p in picked):
            picked.append(c)
        if len(picked) >= 40:
            break
    results = []
    for _, ce, cn, hdg, _, _ in picked:
        r = refine(dem, ce, cn, hdg, L, smax)
        if r is None:
            continue
        s, z, gmax, gmean = r
        hfill = z - gmean
        a = math.radians(hdg)
        ux, uy = math.sin(a), math.cos(a)
        ends = []
        for sgn, zi in ((-1.0, z[0]), (1.0, z[-1])):
            ok, worst = obstacle_clear(dem, ce + sgn * L / 2 * ux, cn + sgn * L / 2 * uy, zi, sgn * ux, sgn * uy)
            ends.append((ok, round(worst, 1)))
        apron = fit_apron(dem, ce, cn, hdg, L, s, z)
        volume = float(hfill.sum() * DX * 2 * FORM_HALF)
        results.append(dict(
            centre_e=ce, centre_n=cn, heading_deg=hdg, length_m=L, width_m=RWY_W, shoulder_m=SHOULDER,
            formation_half_m=FORM_HALF, strip_half_m=STRIP_HALF,
            fill_mean_m=round(float(hfill.mean()), 2), fill_max_m=round(float(hfill.max()), 2),
            fill_volume_mm3=round(volume / 1e6, 2), deck_m=float((hfill > EMB_MAX).sum() * DX),
            elev_low_end_m=round(float(z[0]), 1), elev_high_end_m=round(float(z[-1]), 1),
            elev_mean_m=round(float(z.mean()), 1), slope_max_pct=round(float(np.abs(np.diff(z)).max() / DX * 100), 2),
            end_a_clear=bool(ends[0][0]), end_a_worst_m=ends[0][1], end_b_clear=bool(ends[1][0]), end_b_worst_m=ends[1][1],
            dist_station_km=round(math.hypot(ce - sx, cn - sy) / 1000, 2), apron=apron,
            s=[round(float(v), 1) for v in s], z=[round(float(v), 2) for v in z],
            ground_max=[round(float(v), 2) for v in gmax], ground_mean=[round(float(v), 2) for v in gmean]))
    st = float(fit["station_elev_m"])
    usable = [r for r in results if (r["end_a_clear"] or r["end_b_clear"]) and r["apron"]
              and abs(r["elev_mean_m"] - st) <= max_drop]
    usable.sort(key=lambda r: r["fill_volume_mm3"] + 0.15 * r["dist_station_km"] + 0.01 * abs(r["elev_mean_m"] - st))
    print(f"{len(results)} refined, {len(usable)} with a clear end and an apron site")
    print("  fill Mm3  mean  max  deck m   elev m  hdg  dist km  ends   apron fill")
    for r in usable[:12]:
        lat, lon = dem.latlon(r["centre_e"], r["centre_n"])
        print(f"  {r['fill_volume_mm3']:7.2f} {r['fill_mean_m']:5.1f} {r['fill_max_m']:5.1f} {r['deck_m']:6.0f}  {r['elev_mean_m']:7.0f}"
              f"  {r['heading_deg']:3d}  {r['dist_station_km']:6.1f}   {'A' if r['end_a_clear'] else '-'}{'B' if r['end_b_clear'] else '-'}"
              f"   {r['apron']['fill_mean_m']:5.1f}   {lat:.4f}, {lon:.4f}")
    if not usable:
        print("no usable site")
        return
    for r in usable[:5]:
        r["centre_lat"], r["centre_lon"] = (round(v, 6) for v in dem.latlon(r["centre_e"], r["centre_n"]))
    out = os.path.join(ROOT, "data", "sites", f"airfield_{key}{tag}.json")
    json.dump({key: usable[:5]}, open(out, "w"))
    print("wrote", os.path.relpath(out, ROOT))


if __name__ == "__main__":
    main()
