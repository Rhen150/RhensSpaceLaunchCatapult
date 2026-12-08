"""
Convex hulls for the Cape airfield's buildings, in place of their boxes: tools/hull_colliders.py's job, for the
second site.

    python tools/cape_hulls.py [--only Cape_Airship,Cape_Mooring] [--report-only] [--fresh]
    python tools/make_cape_mod.py          writes them into the game files (it reads export_cape_c/hulls.json)
    python tools/check_cape_mod.py

Owner, 2026-12-05, after rolling a jet over the Cape's pavement: "collisions look good enough for now, though we
should schedule CoACD for tonight with the new runway as well." tools/coacd_night.sh runs this after the
Kilimanjaro pieces.

What it works on. The Cape is not a set of pieces with fitted boxes, as Kilimanjaro is: blender/cape_airfield.py
writes every box by hand beside the thing it stands for, and tools/make_cape_mod.py copies each to the 400 m
squares and launch sites near it. So this reads the dump (export_cape_c/model.npz, model.json) and writes one
more file beside it, hulls.json: the hulls, and which boxes they replace. Delete hulls.json and run
make_cape_mod.py, and the Cape has its boxes again.

The pavement keeps its boxes. They follow the drawn surface to 2 cm and a jet rolls over their joints without a
bump (docs/CAPE_AIRFIELD.md); a hull over pavement would only be a worse box. The banks have no collision and
get none.

What is tried: each connected solid of the buildings (the hangars, the airship hangar and its doors, the
mooring mast, the PAPI benches) that is 3 m or more across and has one of the 282 building boxes in its bounds.
The rules are hull_colliders.py's, with its own numbers: a part that is convex and not box-shaped becomes its
hull; a part that is not convex goes to CoACD (--coacd-all: every such part, and whatever stands is kept).

What a hull must pass, since the Cape has no fitted height map to hold it against (hull_colliders.clear):

  - nothing over open pavement: no hull may hold a point of the air over the pavement (a column of points over
    every 1.5 m of pavement near a building, 0.3 to 66 m up: an airship hangs high in its hangar) unless a box held that point already. That keeps
    every doorway, hangar floor and launch site as clear as the boxes left it;
  - no more than what is drawn: CLOSE of the hull's own surface must lie within NEAR_M of the part's drawn
    surface. A hull that bridges a hollow has most of its surface in the air and is not made;
  - the game's own verdict (tools/hullcheck), as for Kilimanjaro.

A box is taken out only when a part's kept hulls hold ALL of it (27 points through it, within COVER m), and a
part's hulls are kept only when they take a box out. Kilimanjaro's rule, a box whose centre a hull holds, is
wrong here: its boxes were fitted to single objects, and the Cape's are large hand-laid slabs. The first dry run
(2026-12-05) had 124 roof ribs of 12 triangles each "replace" a slab of the airship hangar's shell whose centre
happened to lie inside the rib. A part with no hull that stands keeps its boxes, and so does a box only partly
covered.
"""
import argparse
import ctypes
import hashlib
import json
import os
import sys

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import ConvexHull, cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hull_colliders as H  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SRC = os.path.join(ROOT, "export_cape_c")
OUT = os.path.join(SRC, "hulls.json")
CACHE = os.path.join(ROOT, "export_cache", "cape_coacd")

BUILDING = ("shell", "hangar", "bench", "annex", "mast")          # the kinds of box that are not pavement
SKIP_OBJECTS = ("Cape_Pavement", "Cape_Banks", "Cape_Paint", "Cape_Lights", "Cape_Signs")
# open work that a craft's wing may pass through or that is too thin to matter (fit_colliders.LATTICE, less the
# painted steel: here that is the airship hangar's end frames and ribs, which close its shell)
LATTICE = {"M_Handrail", "M_SteelGalv", "M_Grating", "M_AnchorHead", "M_Bearing", "M_RefMarker", "M_Label"}
LATTICE_STEMS = ("M_Sign", "M_Light", "M_Paint", "M_GuardLight")
UP = (0.3, 1.0, 2.0, 3.5, 5.0, 7.0, 10.0, 13.0, 16.0, 20.0, 25.0, 30.0, 36.0, 42.0, 48.0, 54.0, 60.0, 66.0)   # the air over the pavement that must stay air, m: an airship hangs high in its hangar
GRID = 1.5              # one column of those points over this much pavement, m
ROUND = 150.0           # pavement this near a building box is watched
CLOSE, NEAR_M = 0.8, 0.8
COVER = 0.5             # a box is replaced when hulls hold every sample point of it to within this, m


def stamp():
    """What hulls.json belongs to: the dump it was made from."""
    return hashlib.sha1(open(os.path.join(SRC, "model.json"), "rb").read()).hexdigest()


def box_frame(b):
    c, a, r, n = (np.array(b[k], float) for k in "carn")
    return c, a, r, n, b["length"], b["width"], b["thick"]


def in_box(P, b, grow=0.0):
    c, a, r, n, L, W, T = box_frame(b)
    d = P - c
    return (np.abs(d @ a) <= L / 2 + grow) & (np.abs(d @ r) <= W / 2 + grow) & (d @ n <= grow) & (d @ n >= -T - grow)


def box_points(b):
    """27 points through a box, its corners drawn in by a tenth."""
    c, a, r, n, L, W, T = box_frame(b)
    g = np.array([-0.45, 0.0, 0.45])
    return np.array([c - n * T / 2 + a * L * i + r * W * j + n * T * k for i in g for j in g for k in g])


def box_centre(b):
    c, a, r, n, L, W, T = box_frame(b)
    return c - n * T / 2


def load(only):
    info = json.load(open(os.path.join(SRC, "model.json"), encoding="utf-8"))
    tri = np.load(os.path.join(SRC, "model.npz"))
    if "objects" not in info:
        raise SystemExit("cape_hulls: the dump has no objects; build it again (blender/cape_airfield.py --dump)")
    names = info["objects"]
    skip = {i for i, n in enumerate(names) if n in SKIP_OBJECTS}
    want = {i for i, n in enumerate(names) if i not in skip and (not only or any(n.startswith(o) for o in only))}
    solid, pave = [], []
    for mat in info["materials"]:
        p, o = tri[mat + "|p"].astype(np.float64), tri[mat + "|o"]
        base = mat.split("+")[0]
        if "+" not in mat and base in ("M_RunwayAsphalt", "M_Apron", "M_Concrete"):
            q = p[o == names.index("Cape_Pavement")]
            if len(q):
                pave.append(q)
        if base in LATTICE or base.startswith(LATTICE_STEMS):
            continue
        keep = np.isin(o, list(want))
        if keep.any():
            solid.append(p[keep])
    return info, (np.concatenate(solid) if solid else np.zeros((0, 3, 3))), np.concatenate(pave)


def parts(P):
    """Triangles (n, 3, 3) -> (vertices, [triangles of each connected part])."""
    V, inv = np.unique(np.round(P.reshape(-1, 3) * 1000).astype(np.int64), axis=0, return_inverse=True)
    T = inv.ravel().reshape(-1, 3)
    V = V / 1000.0
    T = T[(T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 0] != T[:, 2])]
    e = np.vstack([T[:, [0, 1]], T[:, [1, 2]]])
    _, lab = connected_components(coo_matrix((np.ones(len(e), bool), (e[:, 0], e[:, 1])), shape=(len(V), len(V))), directed=False)
    tl = lab[T[:, 0]]
    order = np.argsort(tl, kind="stable")
    cuts = np.flatnonzero(np.r_[True, tl[order][1:] != tl[order][:-1], True])
    return V, [T[order[a:b]] for a, b in zip(cuts[:-1], cuts[1:])]


def on_triangles(rng, A, B, C, per):
    """Points spread over triangles, about one for every `per` m2, and every corner."""
    area = 0.5 * np.linalg.norm(np.cross(B - A, C - A), axis=1)
    n = np.maximum(np.ceil(area / per).astype(int), 1)
    i = np.repeat(np.arange(len(A)), n)
    u, v = rng.random(len(i)), rng.random(len(i))
    f = u + v > 1
    u[f], v[f] = 1 - u[f], 1 - v[f]
    return A[i] + (B[i] - A[i]) * u[:, None] + (C[i] - A[i]) * v[:, None]


def air(pave, boxes, sites):
    """The points that must stay air: columns over the pavement near the buildings and over every launch site,
    less what a building box holds already."""
    rng = np.random.default_rng(1)
    centres = np.array([box_centre(b)[:2] for b in boxes])
    tree = cKDTree(centres)
    n = np.cross(pave[:, 1] - pave[:, 0], pave[:, 2] - pave[:, 0])
    pave = pave[n[:, 2] > 0.9 * np.maximum(np.linalg.norm(n, axis=1), 1e-12)]
    mid = pave.mean(axis=1)
    d, _ = tree.query(mid[:, :2])
    reach = np.linalg.norm(pave - mid[:, None, :], axis=2).max(axis=1)
    pave = pave[d < ROUND + reach]
    G = on_triangles(rng, pave[:, 0], pave[:, 1], pave[:, 2], GRID * GRID)
    G = G[tree.query(G[:, :2])[0] < ROUND]
    for sid, sx, sy, sz, hd in sites:
        a = np.linspace(0, 2 * np.pi, 16, endpoint=False)
        ring = np.vstack([[sx, sy, sz]] + [[sx + r * np.cos(t), sy + r * np.sin(t), sz] for r in (3.0, 6.0) for t in a])
        G = np.vstack([G, ring])
    P = np.vstack([G + np.array([0.0, 0.0, h]) for h in UP])
    held = np.zeros(len(P), bool)
    for b in boxes:
        c = box_centre(b)
        r = 0.5 * np.sqrt(b["length"] ** 2 + b["width"] ** 2 + b["thick"] ** 2) + 0.5
        near = np.flatnonzero((np.abs(P - c) <= r).all(axis=1))
        if len(near):
            held[near[in_box(P[near], b, 0.25)]] = True
    return P[~held]


def stands(Hp, free, tree_free, surf_tree, rng):
    """(does the hull stand, why not)"""
    c = Hp.mean(axis=0)
    near = tree_free.query_ball_point(c, float(np.linalg.norm(Hp - c, axis=1).max()))
    if len(near) and H.inside(free[near], Hp).any():
        return False, "air"
    h = ConvexHull(Hp)
    A, B, C = (Hp[h.simplices[:, k]] for k in range(3))
    S = on_triangles(rng, A, B, C, max(0.5 * np.linalg.norm(np.cross(B - A, C - A), axis=1).sum() / 600.0, 0.02))
    d, _ = surf_tree.query(S)
    return (float((d <= NEAR_M).mean()) >= CLOSE), "bridges"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="only objects whose names start so (comma separated)")
    ap.add_argument("--report-only", action="store_true")
    ap.add_argument("--fresh", action="store_true", help="run CoACD again on parts it has an answer kept for (export_cache/cape_coacd)")
    ap.add_argument("--most", type=int, default=0, help="stop after this many parts have gone to CoACD (a dry run)")
    a = ap.parse_args()
    try:        # below everything the owner may be doing
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x40)
    except Exception:
        pass
    only = [o for o in a.only.split(",") if o]
    info, P, pave = load(only)
    boxes = info["boxes"]
    build = [i for i, b in enumerate(boxes) if b["kind"] in BUILDING]
    centres = np.array([box_centre(boxes[i]) for i in build])
    gone = np.zeros(len(build), bool)
    free = air(pave, [boxes[i] for i in build], info["sites"])
    tree_free = cKDTree(free)
    V, comps = parts(P)
    rng = np.random.default_rng(2)
    print(f"cape_hulls: {len(P)} triangles of building in {len(comps)} parts; {len(build)} building boxes; {len(free)} points of air watched", flush=True)
    import coacd
    coacd.set_log_level("error")
    hulls, made, tried, given, why = [], 0, 0, 0, {"air": 0, "bridges": 0}
    big = [Tc for Tc in comps if np.ptp(V[np.unique(Tc)], axis=0).max() >= H.LEAST]
    for Tc in sorted(big, key=len):
        U = np.unique(Tc)
        lo, hi = V[U].min(axis=0), V[U].max(axis=0)
        box = np.flatnonzero(((centres >= lo - 0.3) & (centres <= hi + 0.3)).all(axis=1) & ~gone)
        if not len(box):
            continue
        on, fill, got = H.judge(V, Tc)
        if got is None:
            continue
        new, cut = [], False
        if on >= H.CONVEX and fill <= H.BOXY and H.inside(centres[box], got[0], 0.3).any():
            new = [got[0]]
        elif on < H.CONVEX:
            if a.most and tried >= a.most:
                continue
            Uq, inv = np.unique(Tc, return_inverse=True)
            kw = dict(threshold=H.FINE[0], max_convex_hull=H.FINE[1], preprocess_mode="auto", max_ch_vertex=H.MOST_POINTS, seed=1)
            # CoACD's answer for this very mesh is kept (the whole Cape is 18 minutes of it, the rules after it seconds)
            key = hashlib.sha1(np.ascontiguousarray(V[Uq]).tobytes() + np.ascontiguousarray(inv).tobytes() + repr(sorted(kw.items())).encode()).hexdigest()
            kept_at = os.path.join(CACHE, key + ".npz")
            if os.path.exists(kept_at) and not a.fresh:
                z = np.load(kept_at)
                res = [z[k] for k in z.files]
            else:
                try:
                    res = [np.asarray(v, float) for v, _ in coacd.run_coacd(coacd.Mesh(V[Uq], inv.reshape(-1, 3)), **kw)]
                except Exception as e:                            # noqa: BLE001  a bad mesh must not stop the run
                    print("cape_hulls: CoACD gave up on a part:", e, flush=True)
                    continue
                os.makedirs(CACHE, exist_ok=True)
                np.savez(kept_at, *res)
            new = [h[0] for h in (H.hull_of(v) for v in res) if h is not None]
            cut = True
            tried += 1
            given += len(new)
        if not new:
            continue
        A, B, C = (V[Tc[:, k]] for k in range(3))
        surf = cKDTree(np.vstack([V[U], on_triangles(rng, A, B, C, 0.3)]))
        kept = []
        for Hp in new:
            ok, reason = stands(Hp, free, tree_free, surf, rng)
            if ok:
                kept.append(Hp)
            else:
                why[reason] += 1
        held = np.zeros(len(box), bool)                        # the boxes these hulls hold all of
        for q, i in enumerate(box):
            pts = box_points(boxes[build[i]])
            inn = np.zeros(len(pts), bool)
            for Hp in kept:
                inn |= H.inside(pts, Hp, COVER)
            held[q] = inn.all()
        mid = (lo + hi) / 2
        print(f"cape_hulls: part at ({mid[0]:.0f}, {mid[1]:.0f}, {mid[2]:.0f}), {np.ptp(V[U], axis=0).max():.0f} m, {len(Tc)} triangles, {len(box)} boxes in its bounds: "
              f"{'CoACD ' + str(len(new)) if cut else 'convex, 1'} hulls, {len(kept)} stand, {int(held.sum())} boxes wholly inside them", flush=True)
        if not held.any():                                        # hulls that take no box out add nothing the boxes do not give
            continue
        hulls += kept
        gone[box[held]] = True
        made += 1
    # the game's verdict, on each hull about its own middle (make_cape_mod.py asks again for every copy it writes)
    final = []
    for most in (H.MOST_POINTS, 16, 8):
        todo = [(f"h{i}", (Hp - Hp.mean(axis=0)).astype(np.float32)) for i, Hp in enumerate(hulls)]
        bad = H.refused(todo) if todo else set()
        final += [Hp for i, Hp in enumerate(hulls) if f"h{i}" not in bad]
        hulls = [g[0] for g in (H.hull_of(Hp, max(most // 2, 8)) for i, Hp in enumerate(hulls) if f"h{i}" in bad) if g is not None]
        if not hulls:
            break
    if hulls:
        print(f"cape_hulls: {len(hulls)} hulls the game refuses at any corner count; left out, and their boxes with them (re-run without them to keep the boxes)")
    drop = [build[i] for i in np.flatnonzero(gone)]
    print(f"cape_hulls: CoACD was given {tried} parts and made {given} hulls; turned down: {why['air']} over open pavement, {why['bridges']} bridging a hollow")
    print(f"cape_hulls: {len(final)} hulls from {made} parts stand; {len(drop)} of the {len(build)} building boxes are replaced")
    if a.report_only:
        return
    json.dump(dict(stamp=stamp(), hulls=[np.round(Hp, 4).tolist() for Hp in final], gone=sorted(int(i) for i in drop)), open(OUT, "w"))
    print("cape_hulls: wrote", os.path.relpath(OUT, ROOT), "- now tools/make_cape_mod.py")


if __name__ == "__main__":
    main()
