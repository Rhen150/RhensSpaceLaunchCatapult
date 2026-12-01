"""
Turns a terrain sample written by the LaunchCatapult mod (src/LaunchCatapult/CatapultMod.cs) into
data/sites/<name>.npz, the layout tools/dem_extract.py writes (z, res, half, lat0, lon0), so the
fitting tools and blender/build_concept.py read the game's ground exactly as they read Copernicus.

    python tools/ksa_terrain_to_npz.py <exports dir> <name>

Also prints how the game's ground compares with the Copernicus file of the same site, if there
is one (<name> minus the "_ksa" suffix).
"""
import json
import os
import sys

import numpy as np

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


def main():
    src, name = sys.argv[1], sys.argv[2]
    meta = json.load(open(os.path.join(src, name + ".json"), encoding="utf-8-sig"))
    n = meta["n"]
    z = np.fromfile(os.path.join(src, name + ".f32"), dtype=np.float32).reshape(n, n)
    sphere = np.fromfile(os.path.join(src, name + "_sphere.f32"), dtype=np.float32).reshape(n, n)
    # The game's height call returns a garbage value (about -1e38) for a handful of points: 3 of
    # 4 million on KSA 2026.11.16.5901 at Kilimanjaro. Each is replaced by the median of its good
    # neighbours.
    bad = ~np.isfinite(z) | (z < -12000.0) | (z > 12000.0)
    for r, c in zip(*np.nonzero(bad)):
        win = z[max(r - 1, 0):r + 2, max(c - 1, 0):c + 2]
        ok = win[np.isfinite(win) & (np.abs(win) < 12000.0)]
        z[r, c] = float(np.median(ok)) if ok.size else 0.0
    if bad.any():
        print(f"replaced {int(bad.sum())} bad samples with their neighbours' median")
    out = os.path.join(ROOT, "data", "sites", name + ".npz")
    np.savez_compressed(out, z=z, res=meta["res"], half=meta["half"], lat0=meta["lat0"], lon0=meta["lon0"])
    # how far the game's sea level is from its mean sphere here: with the mean radius it gives the true
    # metres per degree on the ground, which blender/build_concept.py --export needs (horizontal scale)
    meta["sea_level_above_sphere_m"] = round(float(np.median(sphere[~bad] - z[~bad])), 2)
    json.dump(meta, open(os.path.join(ROOT, "data", "sites", name + "_source.json"), "w"), indent=1)
    print(f"wrote {os.path.relpath(out, ROOT)}: {n} x {n} at {meta['res']:.0f} m, "
          f"{z.min():.0f} to {z.max():.0f} m above sea level (sea level is {meta['sea_level_above_sphere_m']:.0f} m "
          f"above the mean sphere here, OblateEarth {'on' if meta.get('oblate_earth') else 'off'})")
    pr, pc = np.unravel_index(int(z.argmax()), z.shape)
    print(f"highest point: {z.max():.0f} m, {meta['half'] - (pr + 0.5) * meta['res']:.0f} m north and "
          f"{-meta['half'] + (pc + 0.5) * meta['res']:.0f} m east of the centre")
    ref = os.path.join(ROOT, "data", "sites", name.replace("_ksa", "") + ".npz")
    if name.endswith("_ksa") and os.path.exists(ref):
        r = np.load(ref)
        if r["z"].shape == z.shape and float(r["res"]) == float(meta["res"]):
            d = z - r["z"]
            rr, rc = np.unravel_index(int(r["z"].argmax()), r["z"].shape)
            print(f"against Copernicus: mean {d.mean():+.0f} m, standard deviation {d.std():.0f} m, "
                  f"range {d.min():+.0f} to {d.max():+.0f} m; Copernicus summit {r['z'].max():.0f} m, "
                  f"the two summits are {np.hypot(pr - rr, pc - rc) * meta['res']:.0f} m apart")


if __name__ == "__main__":
    main()
