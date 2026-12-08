"""
Lifts the pavement wherever the game's ground stands above it, or nearer under it than MARGIN.

    python tools/lift_over_ground.py [--dry] [--data FILE]

Owner, 2026-12-04: "can you fix the runway terrain bump at the end?" A patch of grass stood on the runway's
threshold markings near the link road's junction. A mod cannot cut the game's ground (the game's own pads
flatten it with a Decal modifier in the planet's definition; there is no call for it at run time), so the
pavement goes up instead, by a few decimetres, over a length long enough that a craft does not feel it.

What it reads: data/sites/pavement_ground_<site>.npz, the game's ground under every square metre of pavement
(tools/terrain_clearance.py, which needs the game running once). Without that file it does nothing.

What it does, on the files in src/LaunchCatapult/:

  1. need = ground + MARGIN - pavement as it is drawn NOW, at every measured point. Where that is above 0
     the pavement must rise. A second run finds no need and changes nothing.
  2. A lift for every place in plan: nowhere under the need, falling away from it at no more than the slope
     of its kind of pavement (the runway 0.3 %: the 2.4 m it needs is spread over 800 m each way), then smoothed
     so it has no kink a fast craft would feel.
     One field for the whole site, so pieces that meet still meet.
  3. Every vertex of every mesh in reach goes up by the lift at its place. What is drawn more than DEEP
     under the nearest pavement keeps its height and what is between is stretched: an embankment's toe and a
     wall's foot stay in the ground, the top goes up.
  4. The lift is kept in data/sites/pavement_lift_<site>.npz. tools/make_ksa_lights.py reads it and moves
     the lights with the pavement.

Two kinds of pavement are cleared (ONLY), each with its own slope; every piece in reach of a lift moves with it.
Measured 2026-12-04:
  the runway: one knoll at the link road's junction, up to 2.11 m above it over 700 m2 (Airfield_Runway_12);
  the link road: eight spots where the hillside comes 1 to 4 m in over its uphill edge, the worst 33 m2 up to
  1.61 m (LinkRoad_07). The owner asked for these the same day ("Lift the road spots"). The road is a taxi way,
  not a runway, so its lift may fall away five times as fast and stays within 210 m of a spot.
Ground above pavement elsewhere is printed and left: platform ramps go into the ground on purpose, and so does
the link road's first piece (LEAVE). The track's pieces are never moved (the sled's path is read from them).
A measured point more than LOW under the pavement next to it is not pavement (a ledge at the slab's edge,
three cells of LinkRoad_29 stood 3 m down and read as 3.4 m of ground "above the road"); it is not counted.
  5. The collision boxes of LaunchCatapultAssets.xml go up and tilt with the lift at their top, once: a line
     near the head of that file says it was done. The first try left them to tools/fit_colliders.py, which
     took 2.4 m of raised runway for buildings and boxed it (72,000 m2 of "plant" on four runway pieces).

Run it before tools/fit_colliders.py, on the file as tools/make_ksa_mod.py writes it; that tool runs both in
that order. A file the fit has already written is refused: the fit must see the lifted boxes.
"""
import argparse
import os
import sys

import numpy as np
from scipy import ndimage

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import facility as F  # noqa: E402
import fit_colliders as FC  # noqa: E402
import terrain_clearance as TC  # noqa: E402

MARGIN = 0.30           # the pavement ends at least this far above the game's ground, m
# The pieces whose pavement is lifted clear, by the start of their name: (slope, sigma).
#   slope: the lift falls away no faster than this
#   sigma: and is smoothed over this, m. The crest's radius comes to about 2.5 * sigma / (2 * slope).
# The runway: 21 km, so a craft crossing it at 150 m/s is lightened by a tenth of its weight and no more.
# The link road: 1.7 km, a twentieth of its weight at 30 m/s.
# Elsewhere pavement in the ground is often meant: every platform's ramp runs down into natural ground. Other
# places are reported.
ONLY = {"LC_Airfield_Runway": (0.003, 50.0), "LC_LinkRoad": (0.015, 20.0)}
LEAVE = ("LC_LinkRoad_00",)            # the road's mouth at the runway: 2,800 m2 of it is under the ground on purpose
LOW = (1.0, 3.0)        # a point this far under the highest pavement within this distance of it is not pavement, m
GRID = 2.0              # the lift's own grid, m
DEEP = (0.5, 2.5)       # full lift down to the first depth under the nearest pavement, none below the second, m
MOST = 3.0              # a need above this is not a bump but a siting fault: stop and say so, m
FIELD = os.path.join(F.ROOT, "data", "sites", f"pavement_lift_{TC.SITE}.npz")


class Field:
    """The lift in plan: one flat map for the whole site (east, north from its middle), and a grid per region."""

    def __init__(self, c, east, north, regions):
        self.c, self.east, self.north, self.regions = c, east, north, regions      # regions: [(e0, n0, L)]

    @classmethod
    def load(cls, path=FIELD):
        if not os.path.exists(path):
            return None
        z = np.load(path)
        n = int(z["count"])
        return cls(z["c"], z["east"], z["north"], [(float(z[f"o{i}"][0]), float(z[f"o{i}"][1]), z[f"L{i}"].astype(np.float64)) for i in range(n)])

    def save(self, path=FIELD):
        d = dict(c=self.c, east=self.east, north=self.north, count=len(self.regions), grid=GRID)
        for i, (e0, n0, L) in enumerate(self.regions):
            d[f"o{i}"], d[f"L{i}"] = np.array([e0, n0]), L.astype(np.float32)
        np.savez_compressed(path, **d)

    def plan(self, W):
        d = np.atleast_2d(W) - self.c
        return d @ self.east, d @ self.north

    def at(self, W):
        """The lift at world points, m."""
        e, n = self.plan(W)
        out = np.zeros(len(e))
        for e0, n0, L in self.regions:
            i, j = (e - e0) / GRID, (n - n0) / GRID
            m = (i >= 0) & (i <= L.shape[1] - 1) & (j >= 0) & (j <= L.shape[0] - 1)
            if m.any():
                out[m] = np.maximum(out[m], ndimage.map_coordinates(L, [j[m], i[m]], order=1, mode="nearest"))
        return out

    def reaches(self, w, radius):
        e, n = self.plan(w)
        return any(e0 - radius < e[0] < e0 + L.shape[1] * GRID + radius and n0 - radius < n[0] < n0 + L.shape[0] * GRID + radius
                   for e0, n0, L in self.regions)


def spread(N, slope, sigma):
    """The lowest surface that is nowhere under N, falls no faster than slope, and is smooth."""
    drop = slope * GRID * np.array([[2 ** 0.5, 1.0, 2 ** 0.5], [1.0, 0.0, 1.0], [2 ** 0.5, 1.0, 2 ** 0.5]])
    pad = 1.25 * slope * sigma + 0.01                              # what smoothing takes off a peak, and a little for reading between grid points
    for _ in range(4):
        E = np.where(N > 0, N + pad, 0.0)
        while True:
            nxt = ndimage.grey_dilation(E, structure=-drop)
            if np.abs(nxt - E).max() < 1e-4:
                break
            E = nxt
        L = ndimage.gaussian_filter(E, sigma / GRID, mode="constant")
        short = float((N - L)[N > 0].max()) if (N > 0).any() else 0.0
        if short <= -0.005:
            break
        pad += short + 0.01
    L[L < 0.0005] = 0.0
    return L


def build(fld, W, need, slope, sigma):
    """Adds to the field the places of these world points, from what each needs."""
    e, n = fld.plan(W)
    reach = need.max() / slope + 4 * sigma + 2 * GRID
    coarse = 64.0
    e0, n0 = e.min() - reach - coarse, n.min() - reach - coarse
    occ = np.zeros((int((n.max() - n0 + reach) / coarse) + 2, int((e.max() - e0 + reach) / coarse) + 2), bool)
    occ[((n - n0) / coarse).astype(int), ((e - e0) / coarse).astype(int)] = True
    grown = ndimage.binary_dilation(occ, iterations=int(np.ceil(reach / coarse)))
    lab, count = ndimage.label(grown, structure=np.ones((3, 3)))
    which = lab[((n - n0) / coarse).astype(int), ((e - e0) / coarse).astype(int)]
    for r in range(1, count + 1):
        m = which == r
        re0, rn0 = e[m].min() - reach, n[m].min() - reach
        N = np.zeros((int((n[m].max() + reach - rn0) / GRID) + 2, int((e[m].max() + reach - re0) / GRID) + 2))
        np.maximum.at(N, (np.rint((n[m] - rn0) / GRID).astype(int), np.rint((e[m] - re0) / GRID).astype(int)), need[m])
        fld.regions.append((re0, rn0, spread(N, slope, sigma)))


def weight(p, V):
    """How much of the lift each vertex of a piece takes: 1 at the pavement and above, 0 deep under it."""
    have = np.isfinite(p.ground)
    if not have.any():
        return np.ones(len(V))
    jj, ii = ndimage.distance_transform_edt(~have, return_distances=False, return_indices=True)
    i = np.clip(np.rint((V[:, 1] - p.x0) / p.step).astype(int), 0, p.nx - 1)
    j = np.clip(np.rint((V[:, 2] - p.y0) / p.step).astype(int), 0, p.ny - 1)
    depth = p.ground[jj[j, i], ii[j, i]] - V[:, 0]
    return np.clip((DEEP[1] - depth) / (DEEP[1] - DEEP[0]), 0.0, 1.0)


MARK = "<!-- tools/lift_over_ground.py: the boxes are lifted with the pavement. -->"


def boxes(fld, fr, pieces, dry, lifted):
    """Moves and tilts the boxes of the assets file with the lift at each one's top. Once: MARK says it was done.
    lifted: the pieces' drawn ground is read from meshes that have the lift in them already."""
    import re
    text = open(F.XML, encoding="utf-8").read()
    if MARK in text:
        print("lift_over_ground: the boxes are already lifted")
        return
    if re.search(r'<Box Key="(%s)\d' % "|".join(FC.STEMS.values()), text):
        sys.exit("lift_over_ground: LaunchCatapultAssets.xml was fitted before its boxes were lifted. Put back the file "
                 "from before the fit (tools/make_ksa_mod.py writes it) and run this, then tools/fit_colliders.py.")
    new, count, top = {}, 0, 0.0
    for k, rows in F.read_boxes(text).items():
        if not rows or k not in fr.t or k.startswith(FC.SKIP) or FC.is_track(k) or not fld.reaches(fr.t[k], 600.0):
            continue
        if k not in pieces and os.path.exists(os.path.join(F.MESHES, k + ".glb")):
            pieces[k] = FC.Piece(fr, k)
        out, any_ = [], False
        for key, loc, eul, length in rows:
            c, A, h = np.array(loc), F.euler_matrix(eul), np.array(length) / 2
            ax = int(np.argmax(np.abs(A[0])))                     # the box's axis nearest the piece's up (x)
            arm = A[:, ax] * h[ax] * np.sign(A[0, ax])
            t = c + arm                                           # the middle of its top
            P = np.array([t, t + (0, 1, 0), t - (0, 1, 0), t + (0, 0, 1), t - (0, 0, 1)])
            L = fld.at(P @ fr.R[k].T + fr.t[k])
            # a box's depth under the pavement is judged as it was before the lift: against lifted pavement every
            # floor box is the lift's own height "deep" and would be left half way (it was, on the first try)
            w = float(weight(pieces[k], (t + (L[0] if lifted else 0.0, 0, 0))[None])[0]) if k in pieces else 1.0
            if L[0] * w < 0.001:
                out.append((loc, eul, length))
                continue
            ge, gn = w * (L[1] - L[2]) / 2, w * (L[3] - L[4]) / 2
            U, _, Vt = np.linalg.svd((np.eye(3) + np.array([[0, ge, gn], [-ge, 0, 0], [-gn, 0, 0]])) @ A)
            A2 = U @ Vt                                           # the same box, turned to lie along the lifted surface
            t2 = t + (L[0] * w, 0, 0)
            c2 = t2 - A2[:, ax] * h[ax] * np.sign(A[0, ax])
            out.append((c2.tolist(), list(F.euler_of(A2)), length))
            any_, count, top = True, count + 1, max(top, L[0] * w)
        if any_:
            new[k] = out
    print(f"lift_over_ground: {count} boxes of {len(new)} pieces lifted with the pavement, by as much as {top:.2f} m")
    if dry:
        return
    text = F.write_boxes(new, text, path=None)
    head = text.index(chr(10), text.index("<!--")) + 1
    open(F.XML, "w", encoding="utf-8", newline=chr(10)).write(text[:head] + MARK + chr(10) + text[head:])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true", help="say what would be done; write nothing")
    ap.add_argument("--data", default=TC.KEPT)
    a = ap.parse_args()
    if not os.path.exists(a.data):
        print(f"lift_over_ground: no {os.path.relpath(a.data, F.ROOT)} (tools/terrain_clearance.py makes it, with the game running); nothing done")
        return
    z = np.load(a.data)
    fr = F.Frame()
    names = [str(k) for k in z["names"]]
    W, over, which = z["world"], z["over"].astype(np.float64), z["which"]
    pieces = {}
    need = np.full(len(W), -np.inf)
    moved = np.zeros(len(W))
    kind = np.full(len(W), -1)                                    # which of ONLY a point's piece is
    for i, k in enumerate(names):
        m = which == i
        if not m.any() or over[m].max() <= -MARGIN - MOST or k not in fr.t or not os.path.exists(os.path.join(F.MESHES, k + ".glb")):
            continue
        if FC.is_track(k):
            continue                                              # its points are whatever is drawn highest, banks and all: no measure of the guideway
        mine = [n for n, stem in enumerate(ONLY) if k.startswith(stem)]
        if not mine or k.startswith(LEAVE):
            if over[m].max() > 0:
                print(f"lift_over_ground: {k[3:]} is left as it is: the ground is above its pavement over "
                      f"{int((over[m] > 0).sum() * float(z['every']) ** 2 * F.STEP ** 2)} m2, highest {over[m].max():+.2f} m")
            continue
        pieces[k] = p = FC.Piece(fr, k)
        now = p.ground_at(W[m])                                   # the pavement as drawn now, against the height it was measured at
        moved[m] = np.nan_to_num(now)
        need[m] = over[m] + MARGIN - np.nan_to_num(now)
        kind[m] = mine[0]
        # not pavement: a point well under the highest pavement next to it
        size = 2 * int(round(LOW[1] / p.step)) + 1
        low = p.ground < ndimage.maximum_filter(np.where(np.isfinite(p.ground), p.ground, -np.inf), size=size) - LOW[0]
        ci, cj, ok = p.cells((W[m] - fr.t[k]) @ fr.R[k])
        ledge = np.zeros(int(m.sum()), bool)
        ledge[ok] = low[cj[ok], ci[ok]]
        if (ledge & (need[m] > 0)).any():
            print(f"lift_over_ground: {k[3:]}: {int((ledge & (need[m] > 0)).sum())} measured points are on a ledge more than {LOW[0]} m "
                  f"under the pavement beside them and are not counted (the ground stands up to {over[m][ledge].max():+.2f} m over them)")
        need[np.flatnonzero(m)[ledge]] = -np.inf
    hot = need > 0
    if not hot.any():
        if np.abs(moved).max() < 0.01 and os.path.exists(FIELD) and not a.dry:
            os.remove(FIELD)                                      # nothing was ever lifted in these meshes: an old field would move the lights
        print(f"lift_over_ground: the pavement is {MARGIN} m or more above the game's ground everywhere" +
              (" (already lifted)" if np.abs(moved).max() >= 0.01 else ""))
        fld = Field.load() if np.abs(moved).max() >= 0.01 else None
        if fld is not None:
            boxes(fld, fr, pieces, a.dry, True)
        return
    if np.abs(moved).max() >= 0.01:
        sys.exit("lift_over_ground: these meshes are partly lifted already. Write them again (tools/make_ksa_mod.py) and run this once.")
    if need.max() > MOST:
        sys.exit(f"lift_over_ground: the ground is {need.max() - MARGIN:.1f} m above the pavement somewhere. That is a siting fault, not a bump; nothing done.")
    cell = (float(z["every"]) * F.STEP) ** 2
    for i, k in enumerate(names):
        m = (which == i) & hot
        if m.any():
            print(f"lift_over_ground: {k[3:]}: the ground is above the pavement over {int((over[which == i] > 0).sum() * cell)} m2 "
                  f"(highest {over[which == i].max():+.2f} m) and within {MARGIN} m of it over {int(m.sum() * cell)} m2")
    first = W[hot & (kind == kind[hot].min())]                   # the plan's middle: the first kind's, so adding a kind does not shift its grid
    c = first.mean(axis=0)
    _, east, north = F.basis(np.degrees(np.arcsin(c[2] / np.linalg.norm(c))), np.degrees(np.arctan2(c[1], c[0])))
    fld = Field(c, east, north, [])
    for n, (stem, (slope, sigma)) in enumerate(ONLY.items()):
        m = hot & (kind == n)
        if not m.any():
            continue
        was = len(fld.regions)
        build(fld, W[m], need[m], slope, sigma)
        other = hot & (kind != n)
        if other.any() and Field(c, east, north, fld.regions[was:]).at(W[other]).max() > 0.01:
            print(f"lift_over_ground: NOTE the lift of {stem[3:]} reaches pavement of another kind that needs a lift of its own; "
                  "where two lifts meet the higher is taken, and the join has a kink")
    left = need[hot] - fld.at(W[hot])
    print(f"lift_over_ground: {len(fld.regions)} places, highest lift {max(float(L.max()) for _, _, L in fld.regions):.2f} m, "
          f"{sum(float((L > 0.01).sum()) for _, _, L in fld.regions) * GRID * GRID / 1e4:.1f} ha moved by more than 1 cm; "
          f"least clearance afterwards {MARGIN - left.max():.2f} m")

    changed = 0
    for k in fr.t:
        path = os.path.join(F.MESHES, k + ".glb")
        if k.startswith(FC.SKIP) or FC.is_track(k) or not os.path.exists(path) or not fld.reaches(fr.t[k], 600.0):
            continue
        g = F.Glb(path)
        p, top, done = pieces.get(k), 0.0, set()
        for _, prim in g.meshes():
            i = prim["attributes"]["POSITION"]
            if i in done:
                continue
            done.add(i)
            V = g.get(i).astype(np.float64)
            lift = fld.at(V @ fr.R[k].T + fr.t[k])
            if lift.max() < 0.001:
                continue
            if p is None:
                p = pieces[k] = FC.Piece(fr, k)
            lift *= weight(p, V)
            V[:, 0] += lift
            g.put(i, V.astype(np.float32))
            top = max(top, float(lift.max()))
        if top >= 0.001:
            changed += 1
            print(f"lift_over_ground: {k[3:]}: up by as much as {top:.2f} m")
            if not a.dry:
                g.save()
    for k in ("LC_RunwaySite",):
        if k in fr.t and fld.at(fr.t[k])[0] > 0.02:
            print(f"lift_over_ground: NOTE the runway's launch site stands where the pavement rose {fld.at(fr.t[k])[0]:.2f} m; "
                  "its height in LaunchCatapultSites.txt was not changed")
    if a.dry:
        boxes(fld, fr, pieces, True, False)
        print(f"lift_over_ground: dry run, nothing written ({changed} meshes would change)")
        return
    fld.save()
    pieces.clear()                                               # read again from the lifted meshes
    boxes(fld, fr, pieces, False, True)
    print(f"lift_over_ground: {changed} meshes written; the lift is kept in {os.path.relpath(FIELD, F.ROOT)}")


if __name__ == "__main__":
    main()
