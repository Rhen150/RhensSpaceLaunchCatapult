"""
Boxes round drawn objects: the geometry of tools/fit_colliders.py's sixth pass, with no file in it.

Owner, 2026-12-05: "can you work some more on collisions? basically every mesh needs one unless it's a small
object, for example the flood light can use a single cube for the pole and a single cube for the lights. most
cylinders can be cubes."

The exported meshes are joined by material, one mesh a material a piece, so "a mesh" as it was in Blender is
gone. What is left is the drawn surface. This module takes the part of it that has no box yet, as points, and
gives back oriented boxes:

  clusters(P)   groups points that are within about a metre of one another: one lamp, one run of handrail,
                one truss. A handrail's posts and rails are separate pieces of mesh but one object here.
  fit(P)        boxes for one group. A box is laid round the group and judged by how much of it the object
                fills (columns filled from the object's lowest to its highest point, openings under GAP closed,
                so a handrail is a wall and a truss a beam). A box that is mostly empty is cut in two at the
                place that leaves the two halves smallest, each half is laid again in its own direction, and so
                on. A lamp post comes out as a tall box for the pole and a flat one for the head; a curved rail
                as a chain of straight boxes; a cylinder as the box round it.

A box's direction: along a rod if the points are a rod, flat in a sheet's plane if they are a sheet, upright
otherwise; and round that axis, the narrowest rectangle.

Frame: a piece's own, x up, y east, z north (tools/facility.py).
"""
import heapq

import numpy as np
from scipy import ndimage
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

VOX = 0.25              # the grid the surface is sampled and judged on, m
LINK = 1.0              # points whose LINK cells touch are one object, m
GAP = 1.0               # an opening narrower than this is closed, m
TIGHT = 0.6             # a box filled this much is kept as it is, unless a stretch of it over GAP long holds nothing
HOLLOW = 0.35           # a box filled less than this is cut even where no one cut makes it smaller (a shed: three walls and a roof)
LEAST = 1.5             # a box no longer than this is not cut further, m
SMALL = 1.0             # an object, or a box, whose largest size is under this gets none ("unless it's a small object"), m
THICK = 0.2             # no box is thinner than this: a sheet of mesh has no thickness of its own, m
MOST, BIGGEST = 60, 400 # boxes for one object at most, and for a very large one (one for every 400 points between the two)
CELLS = 600_000         # the judging grid is coarsened past this many cells
HOLE = 150.0            # an outline that encloses no more than this is solid inside (a tank 14 m across), m2
UP = np.array([1.0, 0.0, 0.0])


def sample(V, T, step=VOX, most=384, chunk=1_500_000):
    """Points on triangles no further apart than step (a triangle's own corners among them), in chunks."""
    A, B, C = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    edge = np.maximum(np.maximum(np.linalg.norm(B - A, axis=1), np.linalg.norm(C - B, axis=1)), np.linalg.norm(A - C, axis=1))
    m = np.clip(np.ceil(edge / step).astype(int), 1, most)
    for mm in np.unique(m):
        idx = np.flatnonzero(m == mm)
        i, j = np.meshgrid(np.arange(mm + 1), np.arange(mm + 1), indexing="ij")
        ok = i + j <= mm
        w = np.column_stack([i[ok], j[ok], mm - i[ok] - j[ok]]) / mm
        per = max(1, chunk // len(w))
        for s in range(0, len(idx), per):
            t = idx[s:s + per]
            yield (w[None, :, 0, None] * A[t][:, None, :] + w[None, :, 1, None] * B[t][:, None, :] + w[None, :, 2, None] * C[t][:, None, :]).reshape(-1, 3)


def _keys(P, cell):
    """One whole number for the cell of each point, and how to tell cells apart by it."""
    I = np.floor(P / cell).astype(np.int64)
    lo = I.min(axis=0)
    I -= lo
    n = I.max(axis=0) + 3                                         # room for a neighbour either side
    return (I[:, 0] + 1) * n[1] * n[2] + (I[:, 1] + 1) * n[2] + (I[:, 2] + 1), n


def thin(P, cell=VOX):
    """One point for every cell that holds any."""
    key, _ = _keys(P, cell)
    _, first = np.unique(key, return_index=True)
    return P[first]


def clusters(P, cell=LINK):
    """A label for every point: points share one if their cells touch, corners included."""
    key, n = _keys(P, cell)
    cells, inv = np.unique(key, return_inverse=True)
    inv = inv.ravel()
    rows, cols = [], []
    for d0 in (-1, 0, 1):
        for d1 in (-1, 0, 1):
            for d2 in (-1, 0, 1):
                off = d0 * n[1] * n[2] + d1 * n[2] + d2
                if off <= 0:
                    continue
                at = np.searchsorted(cells, cells + off)
                ok = (at < len(cells)) & (cells[np.minimum(at, len(cells) - 1)] == cells + off)
                rows.append(np.flatnonzero(ok))
                cols.append(at[ok])
    rows, cols = np.concatenate(rows), np.concatenate(cols)
    count, lab = connected_components(coo_matrix((np.ones(len(rows), bool), (rows, cols)), shape=(len(cells), len(cells))), directed=False)
    return lab[inv], count


def _rectangle(Q):
    """The direction (unit, 2D) of the long side of the narrowest rectangle round 2D points."""
    from scipy.spatial import ConvexHull, QhullError
    d = Q - Q.mean(axis=0)
    try:
        if len(Q) < 4:
            raise QhullError("few")
        H = Q[ConvexHull(Q).vertices]
        e = np.roll(H, -1, axis=0) - H
        e = e[np.linalg.norm(e, axis=1) > 1e-9]
        e /= np.linalg.norm(e, axis=1)[:, None]
        best = None
        for u in e:
            w = np.array([-u[1], u[0]])
            a, b = np.ptp(H @ u), np.ptp(H @ w)
            if best is None or a * b < best[0] - 1e-9:
                best = (a * b, u if a >= b else w)
        if best is None:
            raise ValueError("no edge")
        return best[1]
    except (QhullError, ValueError):
        w, E = np.linalg.eigh(d.T @ d)
        return E[:, 1]


def frame(P):
    """A box's axes for these points, as columns, the longest first."""
    Q = P - P.mean(axis=0)
    w, E = np.linalg.eigh(Q.T @ Q / max(len(P), 1))               # ascending
    w = np.maximum(w, 0.0)
    axis = UP                                                     # the axis the rectangle is laid round
    if w[2] > 1e-9:
        if np.sqrt(w[1] / w[2]) < 0.08:                           # a rod
            axis = E[:, 2] * (1.0 if E[0, 2] >= 0 else -1.0)
            if abs(axis[0]) > 0.9986:                             # within 3 degrees of upright: upright
                axis = UP
        elif w[1] > 1e-9 and np.sqrt(w[0] / w[1]) < 0.08:         # a sheet
            axis = E[:, 0] * (1.0 if E[0, 0] >= 0 else -1.0)
            if abs(axis[0]) < 0.052:                              # a wall within 3 degrees of plumb: plumb
                axis = axis - UP * axis[0]
                axis /= np.linalg.norm(axis)
    # two directions square to the axis
    ref = UP if abs(axis[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
    u = np.cross(axis, ref)
    u /= np.linalg.norm(u)
    v = np.cross(axis, u)
    d = _rectangle(np.column_stack([Q @ u, Q @ v]))
    a = u * d[0] + v * d[1]
    b = np.cross(axis, a)
    A = np.column_stack([a, b, axis])
    ext = np.ptp(P @ A, axis=0)
    order = np.argsort(-ext)                                      # longest first
    A = A[:, order]
    if np.linalg.det(A) < 0:
        A[:, 2] = -A[:, 2]
    return A


def _filled(L, lo, hi, A):
    """The object on a grid in the box's own frame: columns filled along the most upright axis, openings closed.
    Returns the grid and its cell size."""
    ext = np.maximum(hi - lo, 1e-6)
    v = VOX
    while np.prod(np.maximum(np.ceil(ext / v), 1)) > CELLS:
        v *= 1.5
    n = np.maximum(np.ceil(ext / v).astype(int), 1)
    I = np.minimum(((L - lo) / v).astype(int), n - 1)
    occ = np.zeros(n, bool)
    occ[I[:, 0], I[:, 1], I[:, 2]] = True
    k = int(np.argmax(np.abs(A[0])))                              # the box axis nearest up
    below = np.cumsum(occ, axis=k) > 0
    above = np.flip(np.cumsum(np.flip(occ, axis=k), axis=k), axis=k) > 0
    occ = below & above
    # What a closed outline encloses is solid: a column or a tank drawn as a tube with no lid. Slice by slice across
    # the upright axis. Only up to HOLE: a fence round a yard encloses the yard, and the first try laid one box over
    # the whole apron on the strength of it. Three walls and a roof stay open whatever their size.
    # The outline is thickened by a cell before it is judged closed, and the result thinned by one again. A wall's
    # points are one a cell of the sampling grid, and this grid is turned against that one, so a ring of them has
    # cells missing all the way up: that let the air out of a 92 m column, which came out as four plates.
    if min(occ.shape[a] for a in range(3) if a != k) >= 3:
        o = np.moveaxis(occ, k, 0)
        sq = np.ones((3, 3), bool)
        last = None
        for i in range(o.shape[0]):
            if not o[i].any():
                continue
            if last is not None and np.array_equal(last[0], o[i]):
                o[i] |= last[1]                                   # the same outline as the slice before: a prism
                continue
            before = o[i].copy()
            fat = ndimage.binary_dilation(np.pad(o[i], 2), structure=sq)
            holes = ndimage.binary_fill_holes(fat) & ~fat
            add = np.zeros_like(o[i])
            if holes.any():
                lab, count = ndimage.label(holes)
                size = np.bincount(lab.ravel())
                ok = (size + 0.0) * v * v <= HOLE
                ok[0] = False
                solid = fat & ~ndimage.binary_dilation(~(fat | ok[lab]), structure=sq)    # thinned by the cell it was thickened by
                add = ((ok[lab] | solid)[2:-2, 2:-2]) & ~o[i]
                keep, _ = ndimage.label(ndimage.binary_dilation(ok[lab], structure=sq, iterations=2)[2:-2, 2:-2] | False)
                add &= keep > 0                                   # only round the holes: nothing is closed elsewhere
            o[i] |= add
            last = (before, add)
        below = np.cumsum(occ, axis=k) > 0
        above = np.flip(np.cumsum(np.flip(occ, axis=k), axis=k), axis=k) > 0
        occ = below & above
    it = int(np.ceil(GAP / (2 * v)))
    if it > 0 and occ.size > 1:
        pad = np.pad(occ, it)
        pad = ndimage.binary_closing(pad, structure=ndimage.generate_binary_structure(3, 1), iterations=it)
        occ |= pad[it:-it, it:-it, it:-it]
    return occ, v


def _cut(occ):
    """Where to cut a filled grid in two so the boxes round the halves are smallest: (axis, index, volume in cells)."""
    best = None
    for d in range(3):
        o = np.moveaxis(occ, d, 0)
        n = o.shape[0]
        if n < 4:
            continue                                              # not across something a few cells thin: that parts a wall's two faces
        pa, pb = o.any(axis=2), o.any(axis=1)                     # slice by first other axis, by second
        use = pa.any(axis=1)

        def span(p):
            idx = np.arange(p.shape[1])
            first = np.where(p, idx, p.shape[1]).min(axis=1)
            last = np.where(p, idx, -1).max(axis=1)
            return first, last
        fa, la = span(pa)
        fb, lb = span(pb)
        sl = np.arange(n)
        s_first = np.where(use, sl, n)
        s_last = np.where(use, sl, -1)

        def vol(f_a, l_a, f_b, l_b, f_s, l_s):
            ok = l_s >= f_s
            return np.where(ok, (l_a - f_a + 1) * (l_b - f_b + 1) * (l_s - f_s + 1), 0)
        # the box round slices [0, i) and round [i, n), for i = 1 .. n-1
        left = vol(np.minimum.accumulate(fa), np.maximum.accumulate(la), np.minimum.accumulate(fb), np.maximum.accumulate(lb),
                   np.minimum.accumulate(s_first), np.maximum.accumulate(s_last))
        rev = slice(None, None, -1)
        right = vol(np.minimum.accumulate(fa[rev])[rev], np.maximum.accumulate(la[rev])[rev], np.minimum.accumulate(fb[rev])[rev],
                    np.maximum.accumulate(lb[rev])[rev], np.minimum.accumulate(s_first[rev])[rev], np.maximum.accumulate(s_last[rev])[rev])
        total = left[:-1] + right[1:]
        # Of the cuts that are nearly as good as the best, the one through the least material: beside a wall, not
        # between its two faces.
        through = (o[:-1] & o[1:]).reshape(n - 1, -1).sum(axis=1)
        near = np.flatnonzero(total <= 1.005 * total.min() + 1)
        i = int(near[np.argmin(through[near])])
        score = (int(total[i]), int(through[i]))
        if best is None or score < best[3]:
            best = (d, i + 1, int(total[i]), score)
    return best


def _bare(occ):
    """The longest stretch of the grid, along any axis, in which no slice holds anything: cells."""
    longest = 0
    for d in range(3):
        used = occ.any(axis=tuple(a for a in range(3) if a != d))
        run = 0
        for u in used:
            run = 0 if u else run + 1
            longest = max(longest, run)
    return longest


class _Part:
    __slots__ = ("P", "A", "lo", "hi", "occ", "v", "empty", "tight", "done")

    def __init__(self, P):
        self.P = P
        self.A = frame(P)
        L = P @ self.A
        self.lo, self.hi = L.min(axis=0), L.max(axis=0)
        ext = self.hi - self.lo
        self.occ, self.v = _filled(L, self.lo, self.hi, self.A)
        volume = float(np.prod(np.maximum(ext, self.v)))
        self.tight = float(self.occ.mean())
        self.empty = (1.0 - self.tight) * volume
        # A box with a bare stretch in it is never right, however full the rest: the first try kept a rail-thin box
        # 15 m long across the inside of a bend, on two slivers at its ends, because so thin a box has little room in it.
        self.done = ext.max() <= LEAST or len(P) < 8 or (self.tight >= TIGHT and _bare(self.occ) * self.v <= GAP)


def fit(P, most=None):
    """Boxes for one object's points: [(centre, axes as columns, half sizes)], in the points' frame."""
    if len(P) == 0 or np.ptp(P, axis=0).max() < SMALL:
        return []
    if most is None:
        most = int(np.clip(len(P) // 400, MOST, BIGGEST))
    parts = [_Part(P)]
    heap = [(-parts[0].empty, 0)] if not parts[0].done else []
    while heap and len(parts) < most:
        _, i = heapq.heappop(heap)
        p = parts[i]
        cut = _cut(p.occ)
        if cut is None or (p.tight >= HOLLOW and cut[2] > 0.92 * int(np.prod([np.ptp(np.nonzero(p.occ)[d]) + 1 for d in range(3)]))):
            p.done = True                                         # no cut makes it much smaller, and it is not a shell: kept whole
            continue
        d, at = cut[0], cut[1]
        L = p.P @ p.A
        side = (L[:, d] - p.lo[d]) / p.v < at
        if side.all() or not side.any():
            p.done = True
            continue
        # Each half keeps a lid where it was cut: the filled cells of the slice on its side of the cut, as points.
        # Without one a solid cut in two is two open shells, and those were cut again and again: a buttress 176 m
        # tall under the Station came out as 116 boxes.
        o = np.moveaxis(p.occ, d, 0)
        lids = []
        for sl in (at - 1, at):
            a, b = np.nonzero(o[sl])
            idx = np.empty((len(a), 3))
            idx[:, d] = sl
            idx[:, [x for x in range(3) if x != d]] = np.column_stack([a, b])
            lids.append((p.lo + (idx + 0.5) * p.v) @ p.A.T)
        for half in (np.vstack([p.P[side], lids[0]]), np.vstack([p.P[~side], lids[1]])):
            q = _Part(half)
            if i is not None:
                parts[i] = q
                j, i = i, None
            else:
                parts.append(q)
                j = len(parts) - 1
            if not q.done:
                heapq.heappush(heap, (-q.empty, j))
    out = []
    for p in parts:
        ext = p.hi - p.lo
        if ext.max() < SMALL:
            continue
        if ext.max() > LEAST and (_bare(p.occ) * p.v > GAP or p.tight < HOLLOW):
            continue                                              # left unfinished, mostly empty or with a bare stretch in it: no box is better than one across open air
        h = np.maximum(ext / 2, THICK / 2)
        out.append((p.A @ ((p.lo + p.hi) / 2), p.A, h))
    return out


_SIGNS = np.array([[sx, sy, sz] for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)], float)


def merge(boxes, grow=0.15, slack=1.15):
    """Boxes that lie in one line, or side by side in one plane, become one: a parapet cast in forty lengths is
    one wall. Two are joined when the box round both (in the larger one's direction) is hardly bigger than the two
    together, grows along one axis only, and bridges no opening over GAP. "The two together" is the sum of every
    box that has gone into each: judged pair by pair on their own sizes, 4,898 boxes of the Station snowballed into
    one box 337 m long, 15 % of air at a time."""
    from scipy.spatial import cKDTree
    boxes = [(np.asarray(c, float), np.asarray(A, float), np.asarray(h, float)) for c, A, h in boxes]
    held = [float(np.prod(2 * h)) for _, _, h in boxes]          # what each box holds: the volumes joined into it
    while len(boxes) > 1:
        C = np.array([b[0] for b in boxes])
        R = np.array([np.linalg.norm(b[2]) for b in boxes])
        tree = cKDTree(C)
        gone = np.zeros(len(boxes), bool)
        joined = 0
        for i in np.argsort(-R):
            if gone[i]:
                continue
            while True:
                ci, Ai, hi = boxes[i]
                best = None
                for j in tree.query_ball_point(C[i], 2.0 * float(np.linalg.norm(hi)) + R.max() + GAP):
                    if j == i or gone[j]:
                        continue
                    cj, Aj, hj = boxes[j]
                    if np.linalg.norm(cj - ci) > np.linalg.norm(hi) + np.linalg.norm(hj) + GAP:
                        continue
                    L = (cj + (_SIGNS * hj) @ Aj.T - ci) @ Ai
                    lo, top = np.minimum(L.min(axis=0), -hi), np.maximum(L.max(axis=0), hi)
                    ext = top - lo
                    more = ext - 2 * hi
                    if (more > grow).sum() > 1:
                        continue                                  # it would grow two ways: not in line
                    d = int(np.argmax(more))
                    if more[d] > np.ptp(L[:, d]) + GAP:
                        continue                                  # an opening between them
                    vol, both = float(np.prod(ext)), held[i] + held[j]
                    if vol <= slack * both and (best is None or vol / both < best[0]):
                        best = (vol / both, j, lo, top)
                if best is None:
                    break
                _, j, lo, top = best
                boxes[i] = (ci + Ai @ ((lo + top) / 2), Ai, (top - lo) / 2)
                held[i] = min(held[i] + held[j], float(np.prod(top - lo)))
                gone[j] = True
                joined += 1
        boxes = [b for b, g in zip(boxes, gone) if not g]
        held = [v for v, g in zip(held, gone) if not g]
        if not joined:
            break
    return boxes
