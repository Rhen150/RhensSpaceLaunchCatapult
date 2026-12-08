"""
Convex hulls in place of boxes, where a box is the wrong shape.

    python tools/hull_colliders.py [--only LC_Station,...] [--piece LC_Track_1,...] [--report-only] [--coacd | --coacd-all]

Run it LAST, after tools/fit_colliders.py has written its boxes. tools/fit_colliders.py refuses a file
that holds hulls: it rewrites every piece's colliders and would drop them.

Owner, 2026-12-05: "is it better to have one object that is relatively simple made out of 100s of cubes or
out of a few convex hulls? there is a nice automated convex hull generator online we can use if convex is
better." (CoACD.) For the game's speed it hardly matters: a static object's colliders go into one compound
with a search tree (StaticObject.BuildCollisionShape, BigCompound). For the fit it does: a tapered buttress
is one hull and a staircase of boxes.

The game's side (KSA 2026.11.16, read in reference/ksa-game-assemblies):

- a collider list takes `<ConvexHull Key=".."><LocationAsmb/><Collider2Asmb/><Mesh Ref=".."/></ConvexHull>`
  beside `<Box>` (ColliderModule.Template); a static object adds whatever shape each one gives
  (StaticObject.AddColliders -> ColliderTemplate.GetShape);
- the mesh is looked up by NAME among every loaded mesh, so names here carry the piece that owns the copy;
- its points are read from the mesh kept in memory, which needs the file listed as
  `<MeshAtlas Id=".." Path=".." HostOnly="true" />` (as Content/Core/CoreCommandAAssets.xml does);
- the hull is built from the points alone (ConvexHullHelper.CreateShape). A mesh with no volume throws.

What is turned into a hull. Each connected solid part of a piece's mesh (the objects of fit_colliders, 6)
that is

- convex: nearly all of its surface lies on its own convex hull (CONVEX) AND its own volume fills the hull
  (SOLID). The first alone is fooled by anything flat and bent: a curved kerb's top and bottom lie on its
  hull's top and bottom, and the hull is a slab over the whole inside of the bend (first run, 2026-12-05:
  44 link-road hulls, 200,000 m2 of plan over air). A part that is not a closed solid has no volume to
  measure and stays with the boxes;
- clear of the sled: no hull holds a point of the sled's corridor (fit_colliders.tidy's rule for boxes);
- drawn: the hull's top is measured against the piece's drawn surface (clear()). A hull that stands over air,
  or over open pavement, is not made. "it's better to have too little collision than too much" (owner);
- not a box: the hull fills under BOXY of the box round it. A round column fills 0.79 and stays a box
  ("most cylinders can be cubes"); a wedge fills 0.5;
- big enough to matter (LEAST), and
- already has object boxes inside it. That one condition brings every rule of the fit along: nothing near
  the sled's path, nothing that had a shape before.

The object boxes inside the hull are taken out and the hull put in. Like a box, a hull is copied to every
piece whose anchor a craft near it may be nearest to (fit_colliders.share's rule).

--coacd also takes parts that are NOT convex but cost many boxes (MANY or more in their bounds), runs CoACD on
them (pip install coacd; https://github.com/SarahWeiii/CoACD), puts every hull it gives through the same two
checks (clear of the sled, no more than what is drawn), and keeps what stands when that is under half as many
hulls as the boxes inside them.

--coacd-all is --coacd without its two economies: every part that is not convex and has even one object box
is tried, and the hulls that stand are kept however many they are. Owner, 2026-12-05, after looking at the
boxes in the game: "collisions look good for the most part, though i think a lot of things should get coacd",
then "can you schedule the CoACD to run on the whole thing at 2am?". Counted that day: 1,623 parts against the
297 that --coacd tries, so it is hours, not minutes. Both safety checks stay (clear of the sled, no more than
what is drawn), and so does the 3 m floor on size (LEAST: 38,320 smaller parts, which stay boxes) and the rule
that a part with no object box stays bare. tools/coacd_night.sh runs it a piece at a time (--piece), so that a
part CoACD crashes on costs one piece and not the night.

Before anything is written every hull goes through tools/hullcheck, a few lines of C# that call the game's own
physics library as the game does. A hull it refuses is tried with 16 corners, then 8, then left out.

Files written: src/LaunchCatapult/Meshes/<piece>_Col.glb (one mesh a hull), and in the assets file the
MeshAtlas lines and the ConvexHull elements. Running it again starts from its own output: it strips what it
wrote and writes it again from the hulls kept in the .glb files, then looks for more. The kept hulls can also
be laid over a file that has not had them yet (the boxes inside them are taken out), which is how CoACD's
50 minutes are not spent twice.

tools/check_colliders.py does not see hulls. Its `tall` column counts what they cover as bare.
"""
import argparse
import glob
import json
import os
import re
import struct
import sys

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import ConvexHull, QhullError

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import facility as F  # noqa: E402
import fit_colliders as FC  # noqa: E402
import object_colliders as OC  # noqa: E402

CONVEX = 0.97           # this much of a part's surface must lie on its hull (within ON m) for the hull to stand for it
ON = 0.12
SOLID = 0.88            # and the part's own volume must be this much of the hull's
AIR = (2.0, 0.10)       # a hull is not made if its top stands over nothing drawn on more than this: m2, and share of its plan
STEP = 2.0              # or over open pavement on more than this, m2
FLOOR = 20.0            # --coacd: a hull whose top is pavement over more than this is a deck, and is not made, m2
FINE = (0.03, 32)       # --coacd: CoACD's threshold (a share of the part's size, 0.01 is its finest) and most hulls a part
BOXY = 0.72             # a hull filling more of its box than this is left to the boxes
LEAST = 3.0             # largest size under this: left to the boxes, m
MANY = 8                # --coacd: a part that is not convex and has this many boxes is tried
MOST_POINTS = 48        # a hull's corners; more are thinned (the physics tests every face)
STEM = "_ColMesh_"
_ATLAS = re.compile(r'[ \t]*<MeshAtlas Id="[^"]*_CollisionAtlas"[^>]*/>\n')
_HULL = re.compile(r'[ \t]*<ConvexHull Key="[^"]*">.*?</ConvexHull>\n', re.S)


# ---------------------------------------------------------------- hulls
def hull_of(P, most=MOST_POINTS):
    """The convex hull of points, with no more than `most` corners: (corners, triangles wound outwards) or None."""
    try:
        h = ConvexHull(P)
    except (QhullError, ValueError):
        return None
    V = P[h.vertices]
    if len(V) > most:                       # keep the corners that stand out most: farthest-point picks
        c = V.mean(axis=0)
        pick = [int(np.argmax(np.linalg.norm(V - c, axis=1)))]
        d = np.linalg.norm(V - V[pick[0]], axis=1)
        while len(pick) < most:
            i = int(np.argmax(d))
            pick.append(i)
            d = np.minimum(d, np.linalg.norm(V - V[i], axis=1))
        try:
            h = ConvexHull(V[pick])
        except (QhullError, ValueError):
            return None
        V = V[pick][h.vertices]
    try:
        h = ConvexHull(V)
    except (QhullError, ValueError):
        return None
    V = V[h.vertices]
    idx = np.full(h.points.shape[0], -1)
    idx[h.vertices] = np.arange(len(h.vertices))
    T = idx[h.simplices]
    n = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
    flip = np.einsum("ij,ij->i", n, V[T].mean(axis=1) - V.mean(axis=0)) < 0
    T[flip] = T[flip][:, ::-1]
    if h.volume < 0.05:
        return None
    return V, T


def inside(P, V, tol=0.0):
    """Which points are inside the hull of V (or outside by no more than tol)."""
    h = ConvexHull(V)
    return (P @ h.equations[:, :3].T + h.equations[:, 3] <= tol).all(axis=1)


def clear(p, V):
    """Is a hull (corners in the piece's frame) no more than what is drawn? Its top against the piece's drawn
    surface on the half-metre grid: (plan m2, m2 over nothing drawn, m2 over open pavement, m2 that IS pavement)."""
    h = ConvexHull(V)
    n, d = h.equations[:, :3], h.equations[:, 3]
    s = p.step
    Y, Z = np.meshgrid(np.arange(V[:, 1].min(), V[:, 1].max() + s, s), np.arange(V[:, 2].min(), V[:, 2].max() + s, s))
    Y, Z = Y.ravel(), Z.ravel()
    up, dn = n[:, 0] > 1e-3, n[:, 0] < -1e-3
    side = ~up & ~dn
    if not up.any() or not dn.any():
        return 0.0, 0.0, 0.0, 0.0
    top = np.min((-d[up] - np.outer(Y, n[up, 1]) - np.outer(Z, n[up, 2])) / n[up, 0], axis=1)
    bot = np.max((-d[dn] - np.outer(Y, n[dn, 1]) - np.outer(Z, n[dn, 2])) / n[dn, 0], axis=1)
    ok = top > bot
    if side.any():
        ok &= (np.outer(Y, n[side, 1]) + np.outer(Z, n[side, 2]) + d[side] <= 0).all(axis=1)
    if not ok.any():
        return 0.0, 0.0, 0.0, 0.0
    P = np.column_stack([top[ok], Y[ok], Z[ok]])
    i, j, inn = p.cells(P)
    anyt, gnd = np.full(len(P), np.nan), np.full(len(P), np.nan)
    anyt[inn], gnd[inn] = p.anyt[j[inn], i[inn]], p.ground[j[inn], i[inn]]
    air = np.isnan(anyt) | (P[:, 0] > anyt + 0.5)
    step = np.isfinite(gnd) & (P[:, 0] > gnd + 0.1) & (np.abs(anyt - gnd) < 0.05)
    floor = np.isfinite(gnd) & (np.abs(P[:, 0] - gnd) <= 0.1)
    return float(ok.sum() * s * s), float(air.sum() * s * s), float(step.sum() * s * s), float(floor.sum() * s * s)


def corridor(f):
    """Points filling the sled's corridor (fit_colliders.tidy's: 36 m wide, 3 to 18 m over the path), as a search tree."""
    from scipy.spatial import cKDTree
    path = f.sled_path()
    if len(path) < 2:
        return None
    d = np.gradient(path, axis=0)
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    up = path / np.linalg.norm(path, axis=1, keepdims=True)
    left = np.cross(up, d)
    left /= np.linalg.norm(left, axis=1, keepdims=True)
    return cKDTree(np.vstack([path + left * a + up * b for a in np.arange(-FC.CORRIDOR_HALF, FC.CORRIDOR_HALF + 0.1, 3.0)
                              for b in np.arange(FC.CORRIDOR_UP[0] - 1.0, FC.CORRIDOR_UP[1] + 0.1, 1.75)]))


def in_corridor(tree, W):
    """Does a hull (world corners) hold a point of the sled's corridor?"""
    if tree is None:
        return False
    c = W.mean(axis=0)
    near = tree.query_ball_point(c, float(np.linalg.norm(W - c, axis=1).max()))
    return bool(len(near)) and bool(inside(tree.data[near], W).any())


def fits(p, V, floors=True):
    """floors=False also turns down a hull whose top is the pavement: a deck with its girders. The floor has its
    boxes, and a hull over deck and girders is the deep floor the owner found too tall (2026-12-05)."""
    plan, air, step, floor = clear(p, V)
    return plan > 0 and air <= max(AIR[0], AIR[1] * plan) and step <= STEP and (floors or floor <= FLOOR)


def judge(V, T):
    """A part of mesh: (share of its surface that lies on its hull, how much of the box round it the hull fills, hull).
    The share is 0 for a part whose own volume does not fill its hull."""
    U = np.unique(T)
    got = hull_of(V[U])
    if got is None:
        return 0.0, 1.0, None
    h = ConvexHull(got[0])
    c = V[U].mean(axis=0)
    own = abs(float(np.einsum("ij,ij->i", V[T[:, 0]] - c, np.cross(V[T[:, 1]] - c, V[T[:, 2]] - c)).sum())) / 6.0
    if own < SOLID * h.volume:
        return 0.0, 1.0, got
    mid = V[T].mean(axis=1)
    area = 0.5 * np.linalg.norm(np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]), axis=1)
    depth = -(mid @ h.equations[:, :3].T + h.equations[:, 3]).max(axis=1)          # under the hull's surface, m
    on = float(area[depth <= ON].sum() / max(area.sum(), 1e-9))
    A = OC.frame(V[U])
    ext = np.ptp(V[U] @ A, axis=0)
    return on, float(h.volume / max(np.prod(np.maximum(ext, 1e-3)), 1e-9)), got


# ---------------------------------------------------------------- the game's own verdict
CHECKER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hullcheck")


def refused(meshes):
    """Which of [(name, corners)] the game would refuse: tools/hullcheck runs each through the game's own
    physics library the way the game does at load. One refused hull stops the game while it loads
    ("collision mesh .. has no volume", 2026-12-05: two CoACD hulls of 30 and 42 corners with corners bunched
    close together, both sound solids by every other measure)."""
    import subprocess
    exe = os.path.join(CHECKER, "bin", "Release", "net10.0", "HullCheck.exe")
    if not os.path.exists(exe):
        dotnet = os.path.join(os.environ.get("USERPROFILE", ""), ".dotnet", "dotnet.exe")
        subprocess.run([dotnet if os.path.exists(dotnet) else "dotnet", "build", os.path.join(CHECKER, "HullCheck.csproj"),
                        "-c", "Release", "-v", "quiet", "-nologo"], check=True)
    body = bytearray()
    for name, V in meshes:
        b = name.encode()
        body += struct.pack("<i", len(b)) + b + struct.pack("<i", len(V)) + np.ascontiguousarray(V, "<f4").tobytes()
    tmp = os.path.join(F.ROOT, "export_cache", "hullcheck_points.bin")
    os.makedirs(os.path.dirname(tmp), exist_ok=True)
    with open(tmp, "wb") as fh:
        fh.write(struct.pack("<i", len(meshes)) + bytes(body))
    out = subprocess.run([exe, tmp], capture_output=True, text=True, check=True).stdout.splitlines()
    if not out or not out[-1].startswith(f"checked {len(meshes)} "):
        raise SystemExit("hull_colliders: tools/hullcheck did not check every hull: " + (out[-1] if out else "no answer"))
    return {line[4:] for line in out if line.startswith(("BAD ", "OFF "))}


# ---------------------------------------------------------------- files
def write_glb(path, meshes):
    """meshes: [(name, corners (n, 3), triangles (m, 3))]. Laid out as the game's own collision atlases are:
    meshes only, each with positions, normals, texture coordinates and indices."""
    buf = bytearray()
    views, acc, out = [], [], []

    def add(a, kind, comp, minmax=False):
        nonlocal buf
        while len(buf) % 4:
            buf.append(0)
        data = a.tobytes()
        views.append({"buffer": 0, "byteOffset": len(buf), "byteLength": len(data)})
        buf += data
        d = {"bufferView": len(views) - 1, "byteOffset": 0, "componentType": comp, "count": len(a), "type": kind}
        if minmax:
            d["min"], d["max"] = a.min(axis=0).tolist(), a.max(axis=0).tolist()
        acc.append(d)
        return len(acc) - 1

    for name, V, T in meshes:
        V = np.ascontiguousarray(V, "<f4")
        N = V - V.mean(axis=0)
        N = np.ascontiguousarray(N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9), "<f4")
        prim = {"attributes": {"POSITION": add(V, "VEC3", 5126, True), "NORMAL": add(N, "VEC3", 5126),
                               "TEXCOORD_0": add(np.zeros((len(V), 2), "<f4"), "VEC2", 5126)},
                "indices": add(np.ascontiguousarray(T.ravel(), "<u4"), "SCALAR", 5125), "mode": 4}
        out.append({"primitives": [prim], "name": name})
    while len(buf) % 4:
        buf.append(0)
    js = json.dumps({"accessors": acc, "asset": {"generator": "LaunchCatapult hull_colliders.py", "version": "2.0"},
                     "buffers": [{"byteLength": len(buf)}], "bufferViews": views, "meshes": out}, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    with open(path, "wb") as f:
        f.write(b"glTF" + struct.pack("<II", 2, 12 + 8 + len(js) + 8 + len(buf)) + struct.pack("<I", len(js)) + b"JSON" + js
                + struct.pack("<I", len(buf)) + b"BIN\0" + bytes(buf))


def read_kept(fr):
    """The hulls this tool wrote before, each once, as world corners: {(home, number): corners}."""
    kept = {}
    for path in glob.glob(os.path.join(F.MESHES, "*_Col.glb")):
        owner = os.path.basename(path)[:-8]
        if owner not in fr.R:
            continue
        g = F.Glb(path)
        for name, p in g.meshes():
            m = re.fullmatch(re.escape(STEM + owner) + r"__(.+)_(\d+)", name)
            if m and m.group(1) == owner:                         # the copy its own piece carries
                kept[(owner, int(m.group(2)))] = g.get(p["attributes"]["POSITION"]).astype(np.float64) @ fr.R[owner].T + fr.t[owner]
    return kept


def parts(k):
    """A piece's solid parts: (vertices, [triangles of each part])."""
    ps = [(m, v, t) for m, v, t in F.triangles(k) if not (m in FC.LATTICE or m.startswith(FC.LATTICE_STEMS))]
    if not ps:
        return np.zeros((0, 3)), []
    V = np.vstack([v for _, v, _ in ps])
    off = np.cumsum([0] + [len(v) for _, v, _ in ps])
    T = np.vstack([t + o for (_, _, t), o in zip(ps, off)])
    _, inv = np.unique(np.round(V * 1000).astype(np.int64), axis=0, return_inverse=True)
    inv = inv.ravel()
    Tw = inv[T]
    e = np.vstack([Tw[:, [0, 1]], Tw[:, [1, 2]]])
    n = int(inv.max()) + 1
    _, lab = connected_components(coo_matrix((np.ones(len(e), bool), (e[:, 0], e[:, 1])), shape=(n, n)), directed=False)
    tl = lab[Tw[:, 0]]
    order = np.argsort(tl, kind="stable")
    cuts = np.flatnonzero(np.r_[True, tl[order][1:] != tl[order][:-1], True])
    return V, [T[order[a:b]] for a, b in zip(cuts[:-1], cuts[1:])]


def decompose(V, T, threshold=0.08, most=24):
    """CoACD's hulls for a part of mesh, or none if it is not installed or fails."""
    try:
        import coacd
    except ImportError:
        return None
    U, inv = np.unique(T, return_inverse=True)
    try:
        coacd.set_log_level("error")
        got = coacd.run_coacd(coacd.Mesh(V[U], inv.reshape(-1, 3)), threshold=threshold, max_convex_hull=most, preprocess_mode="auto",
                              max_ch_vertex=MOST_POINTS, seed=1)
    except Exception as e:                                        # noqa: BLE001  a bad mesh must not stop the run
        print("hull_colliders: CoACD gave up on a part:", e)
        return None
    return [np.asarray(v, float) for v, _ in got]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="only pieces whose names start so (comma separated)")
    ap.add_argument("--report-only", action="store_true")
    ap.add_argument("--piece", default="", help="only the pieces with exactly these names (comma separated)")
    ap.add_argument("--coacd", action="store_true", help="also decompose parts that are not convex and cost many boxes")
    ap.add_argument("--coacd-all", action="store_true", help="decompose every part that is not convex and has a box, and keep whatever stands")
    a = ap.parse_args()
    only = [o for o in a.only.split(",") if o]
    exactly = {o for o in a.piece.split(",") if o}
    a.coacd = a.coacd or a.coacd_all
    many = 1 if a.coacd_all else MANY
    f = FC.Facility()
    fr = f.fr
    kept = read_kept(fr)                                          # from an earlier run
    hulls = [(home, W) for (home, _), W in sorted(kept.items())]
    obj = [b for b in f.boxes if b.kind == "object"]
    centres = np.array([b.c for b in obj]) if obj else np.zeros((0, 3))
    gone = np.zeros(len(obj), bool)
    for _, W in hulls:                                            # a kept hull's boxes go too, if the file still has them
        near = np.flatnonzero(((centres >= W.min(axis=0) - 0.3) & (centres <= W.max(axis=0) + 0.3)).all(axis=1))
        if len(near):
            gone[near[inside(centres[near], W, 0.3)]] = True
    made = split = tried = given = stood = 0                      # the last three: CoACD's parts, its hulls, and those that passed the checks
    sled = corridor(f)
    for k in f.names:
        if only and not any(k.startswith(o) for o in only):
            continue
        if exactly and k not in exactly:
            continue
        V, comps = parts(k)
        piece = f.piece(k)
        R, t0 = fr.R[k], fr.t[k]
        near = np.flatnonzero(np.linalg.norm(centres - t0, axis=1) < 700.0) if len(centres) else np.zeros(0, int)
        L = (centres[near] - t0) @ R                             # the object boxes' centres in the piece's frame
        n0, taken = len(hulls), 0
        for Tc in comps:
            U = np.unique(Tc)
            lo, hi = V[U].min(axis=0), V[U].max(axis=0)
            if (hi - lo).max() < LEAST:
                continue
            box = np.flatnonzero(((L >= lo - 0.3) & (L <= hi + 0.3)).all(axis=1) & ~gone[near])
            if not len(box):
                continue
            on, fill, got = judge(V, Tc)
            if got is None:
                continue
            new, cut = [], False
            if on >= CONVEX and fill <= BOXY and inside(L[box], got[0], 0.3).any():
                # a box INSIDE it, not only in its bounds: a part with none was left bare by the fit on purpose,
                # or has its hull already (a second run made 68 hulls twice before this was asked)
                new = [got[0]]
            elif a.coacd and on < CONVEX and len(box) >= many:
                new = [h[0] for h in (hull_of(p) for p in decompose(V, Tc, *FINE) or []) if h is not None]
                cut = True
                tried += 1
                given += len(new)
            new = [H for H in new if fits(piece, H, floors=not cut) and not in_corridor(sled, H @ R.T + t0)]
            stood += len(new) if cut else 0
            if cut and new:
                # worth it only if the hulls that stand are under half as many as the boxes inside them
                # (the count above is of the part's bounds, which hold other things' boxes too). --coacd-all
                # keeps them whatever the count, so long as they hold a box at all: hulls holding none stand
                # where the fit left the part bare on purpose.
                held = np.zeros(len(box), bool)
                for H in new:
                    held |= inside(L[box], H, 0.3)
                if (not held.any()) if a.coacd_all else (len(new) * 2 > int(held.sum())):
                    new = []
                split += bool(new)
            if not new:
                continue
            for H in new:
                box = box[~gone[near[box]]]
                gone[near[box[inside(L[box], H, 0.3)]]] = True
                hulls.append((k, H @ R.T + t0))
            made += len(new)
        if len(hulls) > n0:
            print(f"hull_colliders: {k}: {len(hulls) - n0} hulls", flush=True)
    drop = {id(b) for b, g in zip(obj, gone) if g}
    print(f"hull_colliders: {made} new hulls ({split} parts decomposed by CoACD), {len(kept)} kept from before; {len(drop)} boxes they replace taken out")
    if a.coacd:
        print(f"hull_colliders: CoACD was given {tried} parts and made {given} hulls; {stood} passed the checks (drawn, clear of the sled)")
    if a.report_only:
        return
    f.boxes = [b for b in f.boxes if id(b) not in drop]
    # who carries each hull: its own piece, and every piece whose anchor a craft at it may be nearest to
    ks = list(f.names)
    anchors = np.array([fr.t[k] for k in ks])
    per = {}
    for n, (home, W) in enumerate(hulls):
        D = np.linalg.norm(W[:, None, :] - anchors[None, :, :], axis=2)
        need = ((D <= D.min(axis=1, keepdims=True) + FC.NEAR) & (D <= FC.REACH + FC.NEAR / 2)).any(axis=0)
        for k in {ks[j] for j in np.flatnonzero(need)} | {home}:
            got = hull_of((W - fr.t[k]) @ fr.R[k])
            if got is not None:
                per.setdefault(k, []).append((f"{STEM}{k}__{home}_{n}", got[0], got[1], n))
    # the game's verdict on every copy; a refused one is tried again with fewer corners, then left out
    left = 0
    for most in (16, 8, 0):
        bad = refused([(name, V) for ms in per.values() for name, V, _, _ in ms])
        if not bad:
            break
        for k in per:
            again = []
            for name, V, T, n in per[k]:
                if name in bad:
                    got = hull_of((hulls[n][1] - fr.t[k]) @ fr.R[k], most) if most else None
                    if got is None:
                        left += 1
                        print(f"hull_colliders: {name}: the game refuses it at any corner count; left out")
                        continue
                    V, T = got
                    print(f"hull_colliders: {name}: the game refuses it; tried again with {len(V)} corners")
                again.append((name, V, T, n))
            per[k] = again
    per = {k: ms for k, ms in per.items() if ms}
    # the assets file: the boxes without the replaced ones, then the hulls
    f.text = _HULL.sub("", _ATLAS.sub("", f.text))
    path = F.XML
    f.write(path)
    text = open(path, encoding="utf-8").read()
    for old in glob.glob(os.path.join(F.MESHES, "*_Col.glb")):
        if not os.path.basename(old).startswith("LC_Cape_"):      # the Cape airfield's hulls are tools/make_cape_mod.py's
            os.remove(old)
    last = [m for m in re.finditer(r'[ \t]*<MeshAtlas [^>]*/>\n', text)][-1].end()
    text = text[:last] + "".join(f'  <MeshAtlas Id="{k}_CollisionAtlas" Path="Meshes/{k}_Col.glb" HostOnly="true" />\n' for k in per) + text[last:]

    def one(m):
        k, body = m.group(2), m.group(3)
        if k not in per:
            return m.group(0)
        rows = "".join(f'          <ConvexHull Key="Hull{i}">\n            <LocationAsmb X="0" Y="0" Z="0" />\n'
                       f'            <Collider2Asmb X="0" Y="0" Z="0" />\n            <Mesh Ref="{name}" />\n          </ConvexHull>\n'
                       for i, (name, _, _, _) in enumerate(per[k], 1))
        at = body.index("        </Colliders>\n      </Collider>")
        return m.group(1) + body[:at] + rows + body[at:] + m.group(4)
    text = F._OBJ.sub(one, text)
    open(path, "w", encoding="utf-8", newline="\n").write(text)
    for k, ms in per.items():
        write_glb(os.path.join(F.MESHES, k + "_Col.glb"), [m[:3] for m in ms])
    print(f"hull_colliders: written: {len(hulls)} hulls, {sum(len(v) for v in per.values())} with the copies, in {len(per)} pieces")


if __name__ == "__main__":
    main()
