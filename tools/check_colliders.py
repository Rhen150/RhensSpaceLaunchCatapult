"""
Checks the facility's collision boxes against what is drawn. It changes nothing in the mod.

    python tools/check_colliders.py [--xml FILE] [--maps FOLDER] [piece ...]

Run it after tools/fit_colliders.py, or on any assets file with --xml. For each piece that is not track,
on the half-metre grid of tools/facility.py, it prints (areas in m2):

  no box   drawn pavement with no box top within 8 cm of it. A wheel sinks in there, or falls through.
  off      how far box tops are from the pavement where there is one: the 95th percentile, cm.
  step     pavement with a box top more than 30 cm above it: something unseen stands in the way.
           Expect a little round buildings, whose boxes are cut on a 1 m grid, and round whatever
           stands on the pavement: a box round a post or a parapet is a little wider than the thing.
  unseen   the part of `step` that is more than 1 m from anything drawn above the pavement: a box
           standing where nothing is drawn. The check on the objects' boxes (fit_colliders, 6).
  body     pavement where the piece the GAME would use has no box within 30 cm. The game collides a
           craft's body with one static object only: the pad whose anchor is nearest, within 300 m
           (ConstraintSim.UpdateStaticObjectCollider). This is the check on fit_colliders' sharing.
  tall     drawn things standing more than 2 m above every box. Since the objects' boxes: small
           things, and whatever is within 30 m of the sled's path.

and for the whole facility:

  how many boxes each piece carries (the game builds one compound shape per piece);
  which boxes that are not the track's own reach into the sled's corridor (36 m wide, 4 to 18 m above
  the guideway). A box there breaks up a craft riding the sled. None is the only right answer.

--maps writes a picture per named piece (all pieces if none is named): the drawn relief, box tops
against the pavement, the body check, and the height of the boxes above the pavement level.

The exit code is 1 if a box is in the sled's corridor, else 0.
"""
import argparse
import os
import sys

import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import facility as F  # noqa: E402
import fit_colliders as FC  # noqa: E402

CORRIDOR_HALF = 18.0
CORRIDOR_UP = (4.0, 18.0)


def corridor(f):
    """Points of the sled's corridor (world) and, for each box that holds any, how many."""
    path = f.sled_path()
    if len(path) < 2:
        return 0, []
    d = np.gradient(path, axis=0)
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    up = path / np.linalg.norm(path, axis=1, keepdims=True)
    left = np.cross(up, d)
    left /= np.linalg.norm(left, axis=1, keepdims=True)
    P = np.vstack([path + left * a + up * b for a in np.arange(-CORRIDOR_HALF, CORRIDOR_HALF + 0.1, 6.0)
                   for b in np.arange(CORRIDOR_UP[0], CORRIDOR_UP[1] + 0.1, 3.5)])
    tree = cKDTree(P)
    bad = []
    for b in f.boxes:
        if b.kind == "old" and FC.is_track(b.home):
            continue                                    # the track's own; a box fit_colliders made is tried wherever it is
        idx = tree.query_ball_point(b.c, float(np.linalg.norm(b.h)))
        if not idx:
            continue
        inside = (np.abs((P[idx] - b.c) @ b.A) <= b.h).all(axis=1)
        if inside.any():
            bad.append((b, int(inside.sum())))
    return len(P), bad


def body_surface(f, p, anchors, names):
    """The box tops the game would use at each cell of a piece's grid: those of the piece whose anchor is nearest."""
    G = p.ground
    jj, ii = np.nonzero(np.isfinite(G))
    out = np.full(G.shape, np.nan)
    if not len(jj):
        return out
    W = p.world(p.x0 + ii * p.step, p.y0 + jj * p.step, G[jj, ii] + 2.0)          # a craft's middle is a little above the ground
    close = [i for i, a in enumerate(anchors) if np.linalg.norm(a - p.fr.t[p.k]) < 1500.0]
    D = np.stack([np.linalg.norm(W - anchors[i], axis=1) for i in close])
    near = D.argmin(axis=0)
    reach = D.min(axis=0) < FC.REACH
    for q in np.unique(near):
        k = names[close[q]]
        top = p.collision([b for b in f.boxes if k in b.owners])
        m = (near == q) & reach
        out[jj[m], ii[m]] = top[jj[m], ii[m]]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--xml", default=F.XML)
    ap.add_argument("--maps", default=None, help="folder for pictures")
    ap.add_argument("pieces", nargs="*")
    a = ap.parse_args()
    f = FC.Facility(a.xml)
    counts = {k: len(v) for k, v in f.before.items() if v}
    names = [k for k in f.names if counts.get(k)]                                 # a pad with no boxes is not a pad to the game
    anchors = [f.fr.t[k] for k in names]
    print(f"{len(f.boxes)} different boxes, {sum(counts.values())} with the copies, in {len(counts)} pieces; "
          f"most in one piece: {max(counts.values())} ({max(counts, key=counts.get)})")
    print(f"{'piece':24s} {'boxes':>6s} {'pavement':>9s} {'no box':>7s} {'off cm':>7s} {'step':>6s} {'unseen':>6s} {'body':>6s} {'tall':>6s}")
    tot = np.zeros(6)
    for k in f.names:
        if FC.is_track(k) or (a.pieces and k not in a.pieces and k[3:] not in a.pieces):
            continue
        p = f.piece(k)
        G, cell = p.ground, p.step ** 2
        C = p.collision(f.boxes)
        have = np.isfinite(G)
        d = C - G
        on = have & np.isfinite(C) & (np.abs(d) <= FC.COVER_TOL)
        nobox = have & (np.isnan(C) | (d < -FC.COVER_TOL))
        step = have & (d > 0.3)
        stands = np.isfinite(p.anyt) & (~have | (p.anyt - G > 0.3))                # something drawn above the pavement
        unseen = step & (ndimage.distance_transform_edt(~stands) * p.step > 1.0) if stands.any() else step
        B = body_surface(f, p, anchors, names)
        body = have & ~nobox & (np.isnan(B) | (np.abs(B - G) > 0.3)) & ~step
        tall = np.isfinite(p.anyt) & (np.isnan(C) | (p.anyt - C > 2.0))
        near = have & np.isfinite(d) & (np.abs(d) <= 1.0)
        off = float(np.percentile(np.abs(d[near]), 95)) * 100 if near.any() else float("nan")
        row = np.array([have.sum(), nobox.sum(), step.sum(), unseen.sum(), body.sum(), tall.sum()]) * cell
        tot += row
        print(f"{k[3:]:24s} {counts.get(k, 0):6d} {row[0]:9.0f} {row[1]:7.0f} {off:7.1f} {row[2]:6.0f} {row[3]:6.0f} {row[4]:6.0f} {row[5]:6.0f}", flush=True)
        if a.maps:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            os.makedirs(a.maps, exist_ok=True)
            ext = [p.x0, p.x0 + p.nx * p.step, p.y0, p.y0 + p.ny * p.step]
            fig, ax = plt.subplots(2, 2, figsize=(22, 22 * max(0.35, min(1.6, p.ny / p.nx))))
            base = float(np.nanmedian(G)) if have.any() else 0.0
            panels = ((p.anyt - base, "drawn: height above the pavement's middle level, m", "turbo", -5, 30),
                      (np.where(nobox, 0.5, np.where(have, d, np.nan)), "box top minus pavement, m (dark red: no box)", "seismic", -0.5, 0.5),
                      (np.where(body, 1.0, np.where(have, 0.0, np.nan)), "yellow: the piece the game would use has no box here", "viridis", 0, 1),
                      (np.where(np.isfinite(C), C - base, np.nan), "boxes: height above the pavement's middle level, m", "turbo", -5, 30))
            for q, (img, title, cmap, lo, hi) in zip(ax.flat, panels):
                im = q.imshow(img, origin="lower", extent=ext, cmap=cmap, vmin=lo, vmax=hi, interpolation="nearest")
                q.set_title(k + ": " + title)
                q.set_xlabel("east, m")
                q.set_ylabel("north, m")
                plt.colorbar(im, ax=q, fraction=0.03)
            plt.tight_layout()
            plt.savefig(os.path.join(a.maps, k + ".png"), dpi=60)
            plt.close(fig)
    print(f"{'all':24s} {'':6s} {tot[0]:9.0f} {tot[1]:7.0f} {'':7s} {tot[2]:6.0f} {tot[3]:6.0f} {tot[4]:6.0f} {tot[5]:6.0f}")
    n, bad = corridor(f)
    if not n:
        print("no sled path in this build; the corridor was not checked")
        return
    if not bad:
        print(f"the sled's corridor is clear ({n} points tried)")
        return
    print(f"IN THE SLED'S CORRIDOR: {len(bad)} boxes that are not the track's own")
    for b, hits in sorted(bad, key=lambda x: -x[1])[:25]:
        print(f"  {b.home} {b.kind:9s} size {2 * b.h[0]:.1f} x {2 * b.h[1]:.1f} x {2 * b.h[2]:.1f} m, holds {hits} points")
    sys.exit(1)


if __name__ == "__main__":
    main()
