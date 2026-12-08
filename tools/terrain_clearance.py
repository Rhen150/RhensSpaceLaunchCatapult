"""
The game's ground against the facility's pavement: where does the ground stand above what is drawn?

    python tools/terrain_clearance.py ask      # with KSA running and loaded: asks the mod for the ground
    python tools/terrain_clearance.py read     # when the mod has answered: keeps the answer, prints the table
    python tools/terrain_clearance.py          # prints the table from the kept answer

Owner, 2026-12-04: "can you fix the runway terrain bump at the end?" A patch of grass stood on the runway's
threshold markings. The model was fitted to a 30 m sample of the game's ground (data/sites/kilimanjaro_ksa.npz)
and the pavement was allowed to touch it. The ground the game draws has detail between those samples, so in
places it stands above the pavement. Nothing in the game hides it: ground and static objects are drawn
separately and a craft meets both.

`ask` writes one point per square metre of drawn pavement of every piece (tools/fit_colliders.py's reading of
the meshes; the track's pieces give the points of their guideway), as latitude and longitude, and asks the
running game for the ground at each (src/LaunchCatapult/CatapultMod.cs, "points"). The call is the one the game
places static objects with, GetTerrainHeightFromDirCcf(accurate: true). `read` keeps what matters in
data/sites/pavement_ground_<site>.npz: every point whose ground is less than KEEP m under the pavement.
tools/lift_over_ground.py reads that file.

The heights compare directly: a piece's origin is at its modelled height above sea level (StaticSites.cs sets
GroundOffset so), and the mod answers with the ground above sea level.
"""
import argparse
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import facility as F  # noqa: E402
import fit_colliders as FC  # noqa: E402

SITE = "kilimanjaro_ksa"
USERDIR = os.environ.get("KSA_USER_DIR") or os.path.join(os.environ.get("USERPROFILE", os.path.expanduser("~")),
                                                          "Documents", "My Games", "Kitten Space Agency")
REQUEST = os.path.join(USERDIR, "logs", "launchcatapult_points_request.txt")
ANSWER = os.path.join(USERDIR, "exports", "LaunchCatapult")
CACHE = os.path.join(F.ROOT, "export_cache", "ground")
KEPT = os.path.join(F.ROOT, "data", "sites", f"pavement_ground_{SITE}.npz")
NAME = "pavement_ground"
EVERY = 2               # one point per this many cells of the half-metre grid, each way
KEEP = 4.0              # points whose ground is further than this under the pavement are not kept, m


def points():
    """Every piece's pavement as world points: piece index, world position."""
    f = FC.Facility()
    names, which, world = [], [], []
    for k in f.names:
        if k in FC.SKIP:
            continue
        p = f.piece(k)
        G = p.ground if not FC.is_track(k) else p.anyt       # the track: whatever is drawn highest (its guideway and walks)
        jj, ii = np.nonzero(np.isfinite(G[::EVERY, ::EVERY]))
        if not len(jj):
            continue
        jj, ii = jj * EVERY, ii * EVERY
        W = p.world(p.x0 + ii * p.step, p.y0 + jj * p.step, G[jj, ii])
        which.append(np.full(len(W), len(names), dtype=np.int32))
        names.append(k)
        world.append(W)
    return names, np.concatenate(which), np.vstack(world)


def latlon(W):
    r = np.linalg.norm(W, axis=1)
    return np.degrees(np.arcsin(W[:, 2] / r)), np.degrees(np.arctan2(W[:, 1], W[:, 0])), r - F.MEAN_RADIUS


def ask():
    names, which, W = points()
    la, lo, h = latlon(W)
    os.makedirs(CACHE, exist_ok=True)
    np.column_stack([la, lo]).astype("<f8").tofile(os.path.join(CACHE, "points.f64"))
    np.savez(os.path.join(CACHE, "points.npz"), names=np.array(names), which=which, world=W)
    for ext in (".f32", ".json"):
        if os.path.exists(os.path.join(ANSWER, NAME + ext)):
            os.remove(os.path.join(ANSWER, NAME + ext))
    with open(REQUEST, "w", encoding="ascii") as fh:
        fh.write(f"{NAME} {os.path.join(CACHE, 'points.f64')}\n")
    print(f"asked for the ground at {len(W)} points of {len(names)} pieces; the answer comes to {ANSWER}")


def read():
    src = os.path.join(ANSWER, NAME + ".f32")
    if not os.path.exists(os.path.join(ANSWER, NAME + ".json")):
        sys.exit("the mod has not answered yet")
    z = np.load(os.path.join(CACHE, "points.npz"))
    ground = np.fromfile(src, dtype="<f4").astype(np.float64)
    W = z["world"]
    if len(ground) != len(W):
        sys.exit(f"the answer has {len(ground)} points, the question had {len(W)}")
    over = ground - (np.linalg.norm(W, axis=1) - F.MEAN_RADIUS)
    keep = over > -KEEP
    np.savez_compressed(KEPT, names=z["names"], which=z["which"][keep], world=W[keep], over=over[keep].astype(np.float32),
                        asked=np.bincount(z["which"], minlength=len(z["names"])), every=EVERY)
    print(f"kept {int(keep.sum())} of {len(W)} points in {KEPT}")


def table(limit=0.0):
    if not os.path.exists(KEPT):
        sys.exit(f"no {KEPT}: run ask (with the game running) and read first")
    z = np.load(KEPT)
    cell = (float(z["every"]) * F.STEP) ** 2
    print(f"{'piece':26s} {'pavement m2':>11s} {'ground above':>12s} {'within 0.3 m':>12s} {'highest m':>9s}")
    tot = np.zeros(3)
    for i, k in enumerate(z["names"]):
        o = z["over"][z["which"] == i]
        a, b = (o > limit).sum() * cell, ((o > -0.3) & (o <= limit)).sum() * cell
        tot += (z["asked"][i] * cell, a, b)
        if a or b:
            print(f"{str(k)[3:]:26s} {z['asked'][i] * cell:11.0f} {a:12.0f} {b:12.0f} {o.max():9.2f}")
    print(f"{'all':26s} {tot[0]:11.0f} {tot[1]:12.0f} {tot[2]:12.0f} {float(z['over'].max()):9.2f}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("what", nargs="?", choices=("ask", "read"))
    a = ap.parse_args()
    if a.what == "ask":
        ask()
    elif a.what == "read":
        read()
        table()
    else:
        table()
