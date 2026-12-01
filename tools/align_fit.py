"""
Terrain-following track alignment, no cuts. Searches every candidate mountain for the route whose
best-fitting alignment needs the least structure.

    python tools/align_fit.py [site ...]

Instead of dropping one fixed curve onto the ground (tools/site_fit.py), the vertical alignment is
fitted to the terrain the way a railway's is: the track hugs the ground as closely as the limits
allow and is never below it (the heightmap is never lowered). Limits, along chainage s:

    accelerator  7.5 m/s^2 along the track, v = sqrt(2 a s), release at s = 4,790 m (268 m/s)
    sag curves   v^2 / R <= 0.7 g   (pull-up load on the rocket, the report's limit)
    crest curves v^2 / R <= 0.5 g   (never unload the cradles; inferred)
    slope        at most 45 degrees climbing, at most 3 degrees descending
    yard         level from x = -150 to 120 m (hall and fuelling bay)
    release      at least 30 degrees (hard constraint)
    decelerator  empty carrier braking at 3 g plus gravity; curves up to 3 g either way

Each route is a linear programme (scipy HiGHS): heights z_i every dx metres, the curvature limits
linearised with the slope and speed of the previous solution, three passes. The objective is the
total height of the guideway above the ground, so the track sits as low as it can.

Search: the fixed-profile fit (tools/site_fit.py, open-cutting mode) ranks start points and
headings cheaply; the best 300 distinct candidates per site get the full alignment, then the best
few are refined at 10 m spacing. Cost per metre of track afterwards uses the same embankment and
steel prices as site_fit.py (slab up to 1.1 m, embankment to ~15 m, steel above), plus a penalty
for ground above yard level on the station pad (that would need cutting).

Outputs data/sites/align_results.json, data/sites/align_routes.geojson and
docs/reference_images/align_profiles.png.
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
sys.path.insert(0, HERE)
import site_fit as sf  # noqa: E402  (loader, sampler, cost helpers)

G = 9.81
ACCEL = 7.5
S_REL = 4790.0
V_REL = math.sqrt(2 * ACCEL * S_REL)
SAG_G, CREST_G = 0.7, 0.5
DEC_G, DEC_CURVE_G = 3.0, 3.0
SMAX = 1.0
SMIN = -math.tan(math.radians(3))
REL_MIN = math.tan(math.radians(30))
X0, X_YARD_END, X_END = -150.0, 120.0, 14000.0
HEADINGS = (30, 150)     # --headings A B: launch azimuth range searched (deg from north)
FOUND = 0.8
PLATFORM = 120.0
MIN_REL_ELEV = None     # --min-release-m: penalise releases below this elevation (1 cost unit per metre)
LATERAL = (-4.0, 0.0, 4.0)
# station platform: hall, fuelling bay and propellant farm (power plant etc. sit on their own ground)
PAD = [(x, y) for x in (-110.0, -60.0, 0.0, 50.0, 100.0) for y in (-40.0, 0.0, 40.0, 80.0, 110.0)]
PAD_FILL_COST = 0.3     # per metre of platform height above the ground, per sample point
PAD_CUT_COST = 2.0      # ground above the platform top would need cutting (not allowed)


def kinematics(z, dx):
    """Chainage, speed, phase masks for one alignment z at x = X0 + i dx."""
    dz = np.diff(z)
    seg = np.sqrt(dx * dx + dz * dz)
    s = np.concatenate([[0.0], np.cumsum(seg)])
    s -= s[int(round(-X0 / dx))]
    sin_t = np.concatenate([dz / seg, dz[-1:] / seg[-1:]])
    acc = s <= S_REL
    v = np.sqrt(2 * ACCEL * np.clip(s, 0, None))
    ds = np.concatenate([[0.0], seg])
    loss = np.where(acc, 0.0, 2 * (DEC_G * G + G * sin_t) * ds)
    v2 = V_REL ** 2 - np.cumsum(loss)
    v = np.where(acc, v, np.sqrt(np.clip(v2, 0, None)))
    stopped = (~acc) & (v2 <= 1.0)
    i_stop = int(np.argmax(stopped)) if stopped.any() else len(z) - 1
    i_end = min(len(z) - 1, i_stop + int(PLATFORM / dx))
    i_rel = int(np.argmax(s >= S_REL))
    return s, v, acc, stopped, i_rel, i_end


def solve(lo, ground, dx, passes=3):
    """Lowest-structure alignment above lo; returns z or None if infeasible."""
    M = len(lo)
    ny = int(round((X_YARD_END - X0) / dx)) + 1
    # first guess: the obstacle line smoothed, clipped to legal slopes
    z = lo.copy()
    for i in range(1, M):
        z[i] = max(z[i], z[i - 1] + SMIN * dx)
    for i in range(M - 2, -1, -1):
        z[i] = max(z[i], z[i + 1] - SMAX * dx)
    for _ in range(passes):
        s, v, acc, stopped, i_rel, i_end = kinematics(z, dx)
        m = np.gradient(z, dx)
        f = (1 + np.clip(m, -1, 1) ** 2) ** 1.5
        vv = np.maximum(v, 4.0)
        ks = np.where(acc, SAG_G, DEC_CURVE_G) * G / vv ** 2 * f * dx * dx
        kc = np.where(acc, CREST_G, DEC_CURVE_G) * G / vv ** 2 * f * dx * dx
        smin = np.where(stopped, -0.05, SMIN) * dx
        rows, cols, vals, ub = [], [], [], []
        r = 0
        # slopes: z[i+1]-z[i] <= SMAX dx ; z[i]-z[i+1] <= -smin
        for i in range(M - 1):
            rows += [r, r]; cols += [i + 1, i]; vals += [1.0, -1.0]; ub.append(SMAX * dx); r += 1
            rows += [r, r]; cols += [i, i + 1]; vals += [1.0, -1.0]; ub.append(-smin[i]); r += 1
        # curvature: z[i-1]-2z[i]+z[i+1] <= ks ; -(...) <= kc
        for i in range(1, M - 1):
            rows += [r, r, r]; cols += [i - 1, i, i + 1]; vals += [1.0, -2.0, 1.0]; ub.append(ks[i]); r += 1
            rows += [r, r, r]; cols += [i - 1, i, i + 1]; vals += [-1.0, 2.0, -1.0]; ub.append(kc[i]); r += 1
        # release angle: -(z[r+1]-z[r-1]) <= -2 dx tan30
        rows += [r, r]; cols += [i_rel + 1, i_rel - 1]; vals += [-1.0, 1.0]; ub.append(-2 * dx * REL_MIN); r += 1
        A = sparse.csr_matrix((vals, (rows, cols)), shape=(r, M))
        # yard level
        eq_rows, eq_cols, eq_vals = [], [], []
        for i in range(ny - 1):
            eq_rows += [i, i]; eq_cols += [i, i + 1]; eq_vals += [1.0, -1.0]
        Aeq = sparse.csr_matrix((eq_vals, (eq_rows, eq_cols)), shape=(ny - 1, M))
        w = np.where(np.arange(M) <= i_end, 1.0, 0.01)
        res = linprog(w, A_ub=A, b_ub=np.array(ub), A_eq=Aeq, b_eq=np.zeros(ny - 1),
                      bounds=list(zip(lo, [None] * M)), method="highs")
        if res.status != 0:
            return None
        z = res.x
    return z


def evaluate(f, sx, sy, az, dx):
    a = math.radians(az)
    ex, ey = math.sin(a), math.cos(a)
    xs = np.arange(X0, X_END + 1e-6, dx)
    px, py = sx + xs * ex, sy + xs * ey
    g = f(px, py)
    lo = g.copy()
    for yl in LATERAL:
        if yl:
            lo = np.maximum(lo, f(px - yl * ey, py + yl * ex))
    lo = lo + FOUND
    z = solve(lo, g, dx)
    if z is None:
        return None
    s, v, acc, stopped, i_rel, i_end = kinematics(z, dx)
    if not stopped.any():
        return None
    used = np.arange(len(z)) <= i_end
    c = z - g
    cost = float((np.minimum(sf.steel_cost(c), sf.embankment_cost(c)) * (dx / 30.0))[used].sum())
    pad = 0.0
    for X, Y in PAD:
        gp = float(f(np.array([sx + X * ex - Y * ey]), np.array([sy + X * ey + Y * ex]))[0])
        over = gp - (z[0] - FOUND)
        pad += over * PAD_CUT_COST if over > 0 else -over * PAD_FILL_COST
    rel_deg = math.degrees(math.atan((z[i_rel + 1] - z[i_rel - 1]) / (2 * dx)))
    if MIN_REL_ELEV is not None:
        cost += max(0.0, MIN_REL_ELEV - float(z[i_rel])) * 1.0
    return dict(cost=cost + pad, pad=pad, z=z, g=g, s=s, v=v, used=used, xs=xs, rel_deg=rel_deg, i_rel=i_rel)


def candidates(key, n=300):
    """Cheap ranking with the fixed profile (open cuttings allowed) to find promising slopes."""
    sf.NO_TUNNEL = True
    sf.init(35.0)
    z, res, half, lat0, lon0 = sf.load(key)
    f = sf.sampler(z, res, half)
    grid = np.arange(-24000, 24001, 300.0)
    gx, gy = np.meshgrid(grid, grid)
    m = gx ** 2 + gy ** 2 <= 24000 ** 2
    sx, sy = gx[m], gy[m]
    pool = []
    for az in range(int(HEADINGS[0]), int(HEADINGS[1]) + 1, 5):
        r = sf.evaluate(f, sx, sy, az)
        for i in np.argsort(r["cost"])[:60]:
            pool.append((float(r["cost"][i]), float(sx[i]), float(sy[i]), float(az)))
    pool.sort()
    out = []
    for c, x, y, az in pool:
        if any(math.hypot(x - a, y - b) < 450 and abs(az - d) < 6 for _, a, b, d in out):
            continue
        out.append((c, x, y, az))
        if len(out) >= n:
            break
    return f, out, lat0, lon0


def search(key):
    f, cands, lat0, lon0 = candidates(key)
    scored = []
    for _, x, y, az in cands:
        r = evaluate(f, x, y, az, 20.0)
        if r is not None:
            scored.append((r["cost"], x, y, az))
    scored.sort()
    refined = []
    seen = []
    for cst, x0, y0, az in scored:
        if any(math.hypot(x0 - a, y0 - b) < 2000 and abs(az - c) < 15 for a, b, c in seen):
            continue
        seen.append((x0, y0, az))
        best = None
        for dx_ in (-150.0, 0.0, 150.0):
            for dy_ in (-150.0, 0.0, 150.0):
                for daz in (-2.0, 0.0, 2.0):
                    r = evaluate(f, x0 + dx_, y0 + dy_, az + daz, 20.0)
                    if r is not None and (best is None or r["cost"] < best[0]):
                        best = (r["cost"], x0 + dx_, y0 + dy_, az + daz)
        refined.append(best)
        if len(refined) >= 3:
            break
    out = []
    for cst, x0, y0, az in sorted(refined):
        r = evaluate(f, x0, y0, az, 10.0)
        if r is None:
            continue
        u = r["used"]
        zz, gg, ss, vv, xs = r["z"][u], r["g"][u], r["s"][u], r["v"][u], r["xs"][u]
        c = zz - gg
        zy = float(zz[0])
        emb = (c > 1.1) & (sf.embankment_cost(c) <= sf.steel_cost(c))
        stl = (c > 1.1) & ~emb
        out.append(dict(
            cost=round(r["cost"], 1), start_x=x0, start_y=y0,
            start_lat=round(lat0 + y0 / 111320.0, 5),
            start_lon=round(lon0 + x0 / (111320.0 * math.cos(math.radians(lat0))), 5),
            heading_deg=az, station_elev_m=round(zy - FOUND), release_deg=round(r["rel_deg"], 1),
            release_elev_m=round(float(np.interp(S_REL, ss, zz))),
            at_grade_m=float((c <= 1.1).sum() * 10), embankment_m=float(emb.sum() * 10),
            max_embankment_m=round(float(np.where(emb, c, 0).max()), 1), steel_m=float(stl.sum() * 10),
            max_height_m=round(float(c.max()), 1), pad_penalty=round(r["pad"], 1), dx=10.0,
            x=[round(float(v), 1) for v in xs], z=[round(float(v - zy), 2) for v in zz],
            ground=[round(float(v - zy), 2) for v in gg], s=[round(float(v), 1) for v in ss],
            v=[round(float(v), 1) for v in vv], z_yard_elev_m=round(zy, 2),
            accel_mps2=ACCEL, s_release_m=S_REL, sag_g=SAG_G, crest_g=CREST_G))
    return out


def configure(accel_g=None, sag_g=None, crest_g=None, exit_mps=None):
    """Change the along-track acceleration (release stays at 268 m/s, so the track shortens) and the
    curve limits. Returns a tag for output file names; empty for the defaults."""
    global ACCEL, S_REL, SAG_G, CREST_G, V_REL
    tag = ""
    if exit_mps:
        V_REL = exit_mps
        S_REL = V_REL ** 2 / (2 * ACCEL)
        sf.track_profile.S_RELEASE = S_REL
        tag += f"_v{exit_mps:.0f}"
    if accel_g:
        ACCEL = accel_g * G
        S_REL = V_REL ** 2 / (2 * ACCEL)
        sf.track_profile.ACCEL = ACCEL
        sf.track_profile.S_RELEASE = S_REL
        tag += f"_a{accel_g:g}g"
    if sag_g:
        SAG_G = sag_g
        sf.track_profile.PULLUP_G = sag_g
        tag += f"_sag{sag_g:g}g"
    if crest_g:
        CREST_G = crest_g
        tag += f"_crest{crest_g:g}g"
    return tag


def _opt(args, name):
    if name in args:
        i = args.index(name)
        v = float(args[i + 1])
        del args[i:i + 2]
        return v
    return None


def main():
    args = sys.argv[1:]
    global MIN_REL_ELEV, REL_MIN, DEC_G, DEC_CURVE_G
    rel_tag = ""
    v = _opt(args, "--release-min-deg")
    if v is not None:
        REL_MIN = math.tan(math.radians(v))
        rel_tag += f"_rmin{v:.0f}"
    v = _opt(args, "--decel-g")
    if v is not None:
        DEC_G = v
        DEC_CURVE_G = max(DEC_CURVE_G, v)
        rel_tag += f"_dec{v:g}g"
    global HEADINGS
    if "--headings" in args:
        i = args.index("--headings")
        HEADINGS = (float(args[i + 1]), float(args[i + 2]))
        del args[i:i + 3]
        rel_tag += f"_hdg{HEADINGS[0]:.0f}-{HEADINGS[1]:.0f}"
    ex = _opt(args, "--exit-mps")
    tag = configure(None, None, None, ex) if ex else ""
    tag += configure(_opt(args, "--accel-g"), _opt(args, "--sag-g"), _opt(args, "--crest-g"))
    tag += rel_tag
    MIN_REL_ELEV = _opt(args, "--min-release-m")
    global X_YARD_END
    ye = _opt(args, "--yard-end")
    if ye is not None:
        X_YARD_END = ye
        tag += f"_yard{ye:.0f}"
    if MIN_REL_ELEV is not None:
        tag += f"_rel{MIN_REL_ELEV:.0f}"
    keys = args or list(sf.SITES)
    path = os.path.join(sf.SDIR, f"align_results{tag}.json")
    results = json.load(open(path)) if os.path.exists(path) else {}
    for key in keys:
        r = search(key)
        if r:
            for b in r:
                b["yard_end_x"] = X_YARD_END
        if not r:
            print(f"{sf.SITES[key]['name']:28s} no feasible route", flush=True)
            continue
        results[key] = r
        b = r[0]
        print(f"{sf.SITES[key]['name']:28s} cost {b['cost']:7.1f}  heading {b['heading_deg']:5.1f}  station {b['station_elev_m']:5d} m  "
              f"release {b['release_elev_m']:5d} m at {b['release_deg']:4.1f} deg  at grade {b['at_grade_m']:5.0f} m  "
              f"embankment {b['embankment_m']:5.0f} m (max {b['max_embankment_m']:4.1f})  steel {b['steel_m']:5.0f} m  "
              f"max {b['max_height_m']:5.1f} m  pad {b['pad_penalty']}", flush=True)
        json.dump(results, open(path, "w"))
    feats = []
    for key, routes in results.items():
        s = sf.SITES[key]
        for rank, b in enumerate(routes):
            a = math.radians(b["heading_deg"])
            pts = []
            for d in (b["x"][0], 0.0, b["x"][-1]):
                e, n = b["start_x"] + d * math.sin(a), b["start_y"] + d * math.cos(a)
                pts.append([s["lon"] + e / (111320.0 * math.cos(math.radians(s["lat"]))), s["lat"] + n / 111320.0])
            props = {k: v for k, v in b.items() if k not in ("x", "z", "ground", "s", "v")}
            props.update(site=key, name=s["name"], rank=rank + 1)
            feats.append(dict(type="Feature", properties=props, geometry=dict(type="LineString", coordinates=pts)))
    json.dump(dict(type="FeatureCollection", features=feats), open(os.path.join(sf.SDIR, f"align_routes{tag}.geojson"), "w"))
    plot(results, tag)


def plot(results, tag=""):
    if not results:
        return
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    keys = list(results)
    fig, axes = plt.subplots(len(keys), 1, figsize=(11, 2.6 * len(keys)))
    for ax, key in zip(np.atleast_1d(axes), keys):
        b = results[key][0]
        x = np.array(b["x"])
        base = b["z_yard_elev_m"]
        gnd = np.array(b["ground"]) + base
        trk = np.array(b["z"]) + base
        ax.fill_between(x, gnd.min() - 50, gnd, color="#8a7a63", alpha=0.6, lw=0)
        ax.plot(x, gnd, color="#5b4d3a", lw=1)
        ax.plot(x, trk, color="#c0392b", lw=1.6)
        ax.axvline(float(np.interp(S_REL, b["s"], b["x"])), color="k", ls=":", lw=1)
        ax.set_aspect("equal")
        ax.set_title(f"{sf.SITES[key]['name']}: cost {b['cost']}, release {b['release_elev_m']} m at {b['release_deg']} deg, "
                     f"embankment {b['embankment_m']:.0f} m, steel {b['steel_m']:.0f} m, tallest {b['max_height_m']:.0f} m",
                     fontsize=9, loc="left")
        ax.set_ylabel("m ASL")
    fig.tight_layout()
    out = os.path.join(ROOT, "docs", "reference_images", f"align_profiles{tag}.png")
    fig.savefig(out, dpi=110)
    print("wrote", os.path.relpath(out, ROOT))


if __name__ == "__main__":
    main()
