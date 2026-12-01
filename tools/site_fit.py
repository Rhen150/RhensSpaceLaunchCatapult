"""
Searches every candidate mountain for the straight route that fits the launch track best.

    python tools/site_fit.py

For each site (data/sites/<site>.npz from tools/dem_extract.py) it tries start points on a 300 m
grid within 24 km of the summit and headings from 30 to 150 degrees (roughly eastward, so the
launch gains Earth's rotation), drops the fixed track profile (tools/track_profile.py) onto the
terrain with the station yard at local ground level, and prices the civil works per 30 m of track:

    ground within 2.6 m below the track  -> slab and plinths, cost 0
    track 2.6-9 m up                     -> short piers, 0.2
    track 9-32 m up                      -> steel girders on tall piers, 0.5 + 0.03 per m
    track 32-150 m up                    -> trestle and truss, 1 + 0.04 per m
    track over 150 m up                  -> treated as unbuildable, +10
    track up to 40 m below ground        -> open rock cutting, 0.05 per m of depth
    track deeper than 40 m               -> tunnel, 3.0
    uneven station yard                  -> 0.02 per m of terrain variation over the 700 m yard

The weights are rough relative costs (in "30 m of short-pier track" units), not money. The best
route per site is refined on a 30 m / 1 degree grid. Outputs:
    data/sites/fit_results.json        best routes per site, with metrics
    data/sites/fit_routes.geojson      route lines (open in QGIS over the DEM)
    docs/reference_images/site_profiles.png   ground vs track for each site's best route
    (each file name carries the release angle, e.g. _30deg; pass --release-deg N, default 45)
"""
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
import track_profile  # noqa: E402

SITES = json.load(open(os.path.join(HERE, "sites.json")))
SDIR = os.path.join(ROOT, "data", "sites")
STEP = 30.0
RELEASE_DEG = 45.0
NO_CUT = False          # --no-cut: the terrain is never lowered (no cuttings, no tunnels)
NO_TUNNEL = False       # --no-tunnel: open cuttings of any depth (KSA terrain decals can cut trenches, never roofs)


def init(release_deg):
    """Builds the profile for a release angle (the report's reference is 45 degrees)."""
    global PROF, D, TRACK, YARD, REL_Z, RELEASE_DEG
    RELEASE_DEG = release_deg
    track_profile.THETA_MAX = math.radians(release_deg)
    PROF = track_profile.Profile()
    D = np.arange(-150.0, PROF.X[-1] + 1e-6, STEP)            # horizontal distance along the route
    TRACK = np.array([PROF.z_of_x(max(d, 0.0)) for d in D])   # track underside relative to station
    YARD = (D >= -150) & (D <= 700)
    REL_Z = PROF.release[2]


init(45.0)


def load(key):
    d = np.load(os.path.join(SDIR, key + ".npz"))
    return d["z"], float(d["res"]), float(d["half"]), float(d["lat0"]), float(d["lon0"])


def sampler(z, res, half):
    n = z.shape[0]

    def f(x, y):
        # x east, y north in metres; row 0 is the north edge
        c = (x + half) / res - 0.5
        r = (half - y) / res - 0.5
        c = np.clip(c, 0, n - 1.001)
        r = np.clip(r, 0, n - 1.001)
        c0 = np.floor(c).astype(np.int32)
        r0 = np.floor(r).astype(np.int32)
        fc, fr = c - c0, r - r0
        a = z[r0, c0] * (1 - fc) + z[r0, c0 + 1] * fc
        b = z[r0 + 1, c0] * (1 - fc) + z[r0 + 1, c0 + 1] * fc
        return a * (1 - fr) + b * fr
    return f


def steel_cost(c):
    return np.where(c <= 2.6, 0.0, np.where(c <= 9, 0.2, np.where(c <= 32, 0.5 + 0.03 * c,
                    1.0 + 0.04 * np.minimum(c, 150) + np.where(c > 150, 10.0, 0.0))))


def embankment_cost(c):
    """Trapezoid fill, 8 m top, 1:1 sides, per 30 m: volume (8 + h) h, scaled so 10 m costs 0.5."""
    h = np.maximum(c, 0.0)
    return np.where(c <= 2.6, 0.0, 0.0028 * (8 + h) * h)


def cost_of_nocut(clear):
    return np.minimum(steel_cost(clear), embankment_cost(clear)).sum(axis=-1)


def cost_of(clear, yard_ground):
    c = clear
    cost = np.zeros_like(c)
    cost += np.where((c > 2.6) & (c <= 9), 0.2, 0.0)
    cost += np.where((c > 9) & (c <= 32), 0.5 + 0.03 * c, 0.0)
    cost += np.where((c > 32), 1.0 + 0.04 * np.minimum(c, 150), 0.0)
    cost += np.where(c > 150, 10.0, 0.0)
    cut = -c
    cost += np.where((cut > 0) & (cut <= 40), 0.05 * cut, 0.0)
    cost += np.where(cut > 40, 0.05 * cut if NO_TUNNEL else 3.0, 0.0)
    total = cost.sum(axis=-1)
    total += 0.02 * (yard_ground.max(axis=-1) - yard_ground.min(axis=-1))
    return total


def evaluate(f, sx, sy, az_deg):
    """sx, sy: start points (N,), az: heading (deg from north, clockwise). Returns dict of arrays."""
    a = math.radians(az_deg)
    ex, ey = math.sin(a), math.cos(a)
    px = sx[:, None] + D[None, :] * ex
    py = sy[:, None] + D[None, :] * ey
    g = f(px, py)
    yard_g = g[:, YARD]
    z0 = np.median(yard_g, axis=1) + 0.8                 # track underside at the station
    if NO_CUT:
        # raise the whole track until it clears the ground everywhere by the 0.8 m foundation
        z0 = np.maximum(z0, (g - TRACK[None, :]).max(axis=1) + 0.8)
    t = z0[:, None] + TRACK[None, :]
    clear = t - g                                          # + = track above ground
    total = cost_of_nocut(clear) if NO_CUT else cost_of(clear, yard_g)
    return dict(cost=total, z0=z0, clear=clear, ground=g)


def metrics(clear):
    c = clear
    return dict(
        tunnel_m=float(((-c) > 40).sum() * STEP),
        cutting_m=float((((-c) > 1) & ((-c) <= 40)).sum() * STEP),
        max_cut_m=float(max(0.0, (-c).max())),
        bridge_over_9m_m=float((c > 9).sum() * STEP),
        trestle_over_32m_m=float((c > 32).sum() * STEP),
        max_height_m=float(max(0.0, c.max())),
        at_grade_m=float(((c <= 2.6) & (c >= -1)).sum() * STEP),
        embankment_m=float(((c > 2.6) & (embankment_cost(c) <= steel_cost(c))).sum() * STEP),
        max_embankment_m=float(np.where((c > 2.6) & (embankment_cost(c) <= steel_cost(c)), c, 0).max()),
        steel_framing_m=float(((c > 2.6) & (embankment_cost(c) > steel_cost(c))).sum() * STEP),
    )


def search(key):
    z, res, half, lat0, lon0 = load(key)
    f = sampler(z, res, half)
    xs = np.arange(-24000, 24001, 300.0)
    gx, gy = np.meshgrid(xs, xs)
    m = gx ** 2 + gy ** 2 <= 24000 ** 2
    sx, sy = gx[m], gy[m]
    best = []
    for az in range(30, 151, 5):
        r = evaluate(f, sx, sy, az)
        idx = np.argsort(r["cost"])[:20]
        for i in idx:
            best.append((float(r["cost"][i]), float(sx[i]), float(sy[i]), az))
    best.sort()
    # refine the top distinct candidates
    refined = []
    seen = []
    for cst, x0, y0, az in best:
        if any(math.hypot(x0 - a, y0 - b) < 2500 and abs(az - c) < 25 for a, b, c in seen):
            continue
        seen.append((x0, y0, az))
        rx = np.arange(x0 - 300, x0 + 301, 30.0)
        gx, gy = np.meshgrid(rx, rx)
        gx, gy = gx.ravel(), gy.ravel()
        top = None
        for daz in np.arange(-5, 5.01, 1.0):
            r = evaluate(f, gx, gy, az + daz)
            i = int(np.argmin(r["cost"]))
            if top is None or r["cost"][i] < top[0]:
                top = (float(r["cost"][i]), float(gx[i]), float(gy[i]), float(az + daz), float(r["z0"][i]),
                       r["clear"][i].copy(), r["ground"][i].copy())
        refined.append(top)
        if len(refined) >= 4:
            break
    refined.sort(key=lambda t: t[0])
    out = []
    for cst, x0, y0, az, z0, clear, ground in refined:
        lat = lat0 + y0 / 111320.0
        lon = lon0 + x0 / (111320.0 * math.cos(math.radians(lat0)))
        a = math.radians(az)
        ex, ey = math.sin(a), math.cos(a)
        rx, ry = x0 + PROF.release[1] * ex, y0 + PROF.release[1] * ey
        out.append(dict(cost=round(cst, 2), start_x=x0, start_y=y0, start_lat=round(lat, 5), start_lon=round(lon, 5),
                        heading_deg=az, station_elev_m=round(z0 - 0.8), release_elev_m=round(z0 + REL_Z),
                        summit_dist_km=round(math.hypot(rx, ry) / 1000, 1),
                        **metrics(clear), clear=[round(float(v), 1) for v in clear],
                        ground=[round(float(v), 1) for v in ground], track=[round(float(z0 + v), 1) for v in TRACK]))
    return out


def lonlat(key, x, y):
    s = SITES[key]
    return [s["lon"] + x / (111320.0 * math.cos(math.radians(s["lat"]))), s["lat"] + y / 111320.0]


def main():
    args = sys.argv[1:]
    deg = 45.0
    if "--release-deg" in args:
        i = args.index("--release-deg")
        deg = float(args[i + 1])
        del args[i:i + 2]
    global NO_CUT
    global NO_TUNNEL
    if "--no-tunnel" in args:
        NO_TUNNEL = True
        args.remove("--no-tunnel")
    if "--no-cut" in args:
        NO_CUT = True
        args.remove("--no-cut")
    init(deg)
    keys = args or list(SITES)
    results = {}
    for key in keys:
        r = search(key)
        results[key] = r
        b = r[0]
        print(f"{SITES[key]['name']:28s} cost {b['cost']:7.1f}  heading {b['heading_deg']:5.1f}  "
              f"station {b['station_elev_m']:5d} m  release {b['release_elev_m']:5d} m  "
              f"tunnel {b['tunnel_m']:5.0f} m  cut {b['cutting_m']:5.0f} m (max {b['max_cut_m']:4.0f})  "
              f"bridges>9m {b['bridge_over_9m_m']:5.0f} m  trestle {b['trestle_over_32m_m']:5.0f} m  max {b['max_height_m']:4.0f} m  "
              f"embankment {b['embankment_m']:5.0f} m (max {b['max_embankment_m']:3.0f})  steel {b['steel_framing_m']:5.0f} m")
    tag = f"{RELEASE_DEG:.0f}deg" + ("_nocut" if NO_CUT else "") + ("_notunnel" if NO_TUNNEL else "")
    for routes in results.values():
        for b in routes:
            b["release_deg"] = RELEASE_DEG
    json.dump(results, open(os.path.join(SDIR, f"fit_results_{tag}.json"), "w"), indent=1)
    feats = []
    for key, routes in results.items():
        for rank, b in enumerate(routes):
            a = math.radians(b["heading_deg"])
            pts = [lonlat(key, b["start_x"] + d * math.sin(a), b["start_y"] + d * math.cos(a)) for d in (D[0], 0.0, PROF.release[1], D[-1])]
            props = {k: v for k, v in b.items() if k not in ("clear", "ground", "track")}
            props.update(site=key, name=SITES[key]["name"], rank=rank + 1)
            feats.append(dict(type="Feature", properties=props, geometry=dict(type="LineString", coordinates=pts)))
    json.dump(dict(type="FeatureCollection", features=feats), open(os.path.join(SDIR, f"fit_routes_{tag}.geojson"), "w"))
    plot(results, tag)


def plot(results, tag):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib missing, no profile sheet")
        return
    keys = list(results)
    fig, axes = plt.subplots(len(keys), 1, figsize=(11, 2.6 * len(keys)), sharex=True)
    for ax, key in zip(np.atleast_1d(axes), keys):
        b = results[key][0]
        ax.fill_between(D, 0, b["ground"], color="#8a7a63", alpha=0.6, lw=0)
        ax.plot(D, b["ground"], color="#5b4d3a", lw=1)
        ax.plot(D, b["track"], color="#c0392b", lw=2)
        lo = min(min(b["ground"]), min(b["track"])) - 100
        hi = max(max(b["ground"]), max(b["track"])) + 100
        ax.set_ylim(lo, hi)
        ax.set_aspect("equal")
        ax.axvline(PROF.release[1], color="k", ls=":", lw=1)
        ax.set_title(f"{SITES[key]['name']}: cost {b['cost']}, heading {b['heading_deg']:.0f} deg, "
                     f"release {b['release_elev_m']} m, tunnel {b['tunnel_m']:.0f} m, bridges >9 m {b['bridge_over_9m_m']:.0f} m",
                     fontsize=9, loc="left")
        ax.set_ylabel("m ASL")
    np.atleast_1d(axes)[-1].set_xlabel("horizontal distance from station (m); red = track, dotted = release")
    fig.tight_layout()
    out = os.path.join(ROOT, "docs", "reference_images", f"site_profiles_{tag}.png")
    fig.savefig(out, dpi=110)
    print("wrote", os.path.relpath(out, ROOT))


if __name__ == "__main__":
    main()
