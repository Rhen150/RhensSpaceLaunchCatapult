"""
The Cape airfield's pavement as one welded surface, for blender/cape_airfield.py.

The layout (data/sites/layout_cape_c.json, from tools/cape_airfield_fit.py) is a set of centre lines with a
height every 15 or 30 m, and some rectangles. In the block-out each was its own strip, and where two shared
ground they lay on top of each other. Here they become one mesh:

  - **Plan.** Every strip is cut into one quad per step of its centre line, every rectangle is one face, and
    Blender's constrained Delaunay overlay (mathutils.geometry.delaunay_2d_cdt) triangulates the lot at once.
    It says for each triangle which quads it lies in, so a triangle takes the material of the most important
    one: runway, runway shoulder, taxiway, floor. No two triangles overlap and every joint shares its vertices.
  - **Height.** One height field, Surface.field(): each strip offers its own height (its centre line's, flat
    across, as the fit solved it) with a weight that rises from nothing 20 m outside its edge to full 12 m
    inside. Taxiways and floors share by those weights. A runway overrules them by its own weight, so well
    inside a runway the surface is the runway's and nothing else's. So a taxiway that runs onto a runway is
    bent to the runway's height across 32 m at the runway's edge, two taxiways that meet share the difference,
    and an apron and the taxiway along its edge meet in a ramp and not a step. The fit already holds pavement that
    shares ground to one height at the centre lines; what is blended away here is what is left over, a few
    centimetres (a taxiway is level across its 30 m, the runway it crosses climbs along them).
  - **Fillets.** Where two strips part at a shallow angle the bare overlay leaves a blade of grass between them
    that narrows to nothing. A real airfield paves that: weld() finds every such notch in the first overlay's
    edge (the edge doubling back on itself within NOTCH_DEG) and paves it out to where it is FILLET wide.
  - **No crown.** The Kilimanjaro runway falls 1.5 % each side of its centre line. This airfield has twenty
    taxiways across its runways and a crown would be a ridge across every one of them; it is left flat across.
  - **Banks.** The edge of the whole pavement gets an earth bank, 1 in 3, down to BURY under the ground.
  - **Looking up a height.** z(x, y) is the welded mesh's own height (a ray down a BVH tree), so paint, lights
    and collision boxes sit on the surface that is drawn and not on a formula that is close to it.
  - **Collision.** boxes() lays a box under every quad: a plane fitted to the drawn surface, cut in two wherever
    one plane is not within TOL of it. The Kilimanjaro facility's own figure (EXPORT.md): tops within 3 cm.

Frame: x east, y north, z above the game's sea level, metres (the layout's).
"""
import math

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import delaunay_2d_cdt

SHOULDER = 7.5          # paved runway shoulder, each side (the fit's)
RUNWAY_HALF = 30.0
REACH_OUT = 20.0        # a strip's height counts from this far outside its edge, so two that close on each other at a shallow angle meet in a ramp
FILLET = 7.0            # a notch between two strips is paved until it is this wide
NOTCH_DEG = 50.0        # and counts as a notch when the pavement's edge doubles back within this angle
AGREE = 0.05            # two strips' heights within about this are one height, and their weights do not add (Surface.share)
REACH_IN = 12.0         # and in full from this far inside
BANK = 3.0              # an earth bank runs out this many metres for each metre it comes down
BURY = 0.6              # and ends this far under the ground
TOL = 0.02              # a collision box's top is within this of the drawn surface
CLASS = ("pad", "taxiway", "shoulder", "runway")       # least to most important; a triangle is its most important one's


def smooth(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)


class Strip:
    """A centre line with a half width and a height at every point. closed: a ring, its last point on its first;
    it has no ends, so nothing of it fades out."""

    def __init__(self, name, kind, pts, half, closed=False):
        self.name, self.kind, self.closed = name, kind, closed
        p = np.asarray(pts, float)
        self.P, self.zc = p[:, :2].copy(), p[:, 2].copy()
        self.half = np.broadcast_to(np.asarray(half, float), (len(p),)).copy()
        tg = np.gradient(self.P, axis=0)
        if closed:
            tg[0] = tg[-1] = self.P[1] - self.P[-2]
        self.tg = tg / np.linalg.norm(tg, axis=1)[:, None]
        self.nl = np.column_stack([-self.tg[:, 1], self.tg[:, 0]])          # to the left of the way it runs
        d = np.diff(self.P, axis=0)
        self.seg = np.linalg.norm(d, axis=1)
        self.s = np.r_[0.0, np.cumsum(self.seg)]
        self.length = float(self.s[-1])
        self.lo = self.P.min(0) - self.half.max() - 40.0
        self.hi = self.P.max(0) + self.half.max() + 40.0

    def edge(self, half=None, side=1.0):
        h = self.half if half is None else np.minimum(self.half, half)
        return self.P + side * self.nl * h[:, None]

    def near(self, Q):
        """For points Q (m, 2): how far along, how far left of the centre line, and the height and half width there."""
        A, B = self.P[:-1], self.P[1:]
        d = B - A
        t = ((Q[:, None, :] - A[None]) * d[None]).sum(2) / (self.seg ** 2)[None]
        t = np.clip(t, 0.0, 1.0)
        C = A[None] + t[..., None] * d[None]
        dist = np.linalg.norm(Q[:, None, :] - C, axis=2)
        k = dist.argmin(1)
        i = np.arange(len(Q))
        tk = t[i, k]
        along = self.s[k] + tk * self.seg[k]
        rel = Q - C[i, k]
        lat = rel[:, 0] * (-d[k, 1] / self.seg[k]) + rel[:, 1] * (d[k, 0] / self.seg[k])
        z = self.zc[k] * (1 - tk) + self.zc[k + 1] * tk
        half = self.half[k] * (1 - tk) + self.half[k + 1] * tk
        # past an end: the distance beyond it, along the line
        before = ((Q - self.P[0]) * self.tg[0]).sum(1)
        after = ((Q - self.P[-1]) * self.tg[-1]).sum(1)
        if self.closed:
            before, after = np.full(len(Q), np.inf), np.full(len(Q), -np.inf)
        return along, lat, z, half, dist[i, k], before, after

    def offer(self, Q):
        """(height, how deep inside in metres; negative outside) for points Q."""
        along, lat, z, half, dist, before, after = self.near(Q)
        depth = np.minimum(half - dist, np.minimum(before, -after))
        return z, depth

    def at(self, s, v=0.0):
        """The plan point at s along and v to the left."""
        k = np.clip(np.searchsorted(self.s, s) - 1, 0, len(self.seg) - 1)
        t = (s - self.s[k]) / self.seg[k]
        p = self.P[k] * (1 - t) + self.P[k + 1] * t
        d = (self.P[k + 1] - self.P[k]) / self.seg[k]
        return np.array([p[0] - d[1] * v, p[1] + d[0] * v]), d


class Pad:
    """A rectangle of pavement: a floor at one height, or at a height that is a function of (x, y)."""

    def __init__(self, name, rect, z):
        self.name, self.kind = name, "pad"
        self.x0, self.x1, self.y0, self.y1 = map(float, rect)
        self.zf = z if callable(z) else (lambda x, y, zz=float(z): np.full(np.shape(x), zz))
        self.lo = np.array([self.x0, self.y0]) - 40.0
        self.hi = np.array([self.x1, self.y1]) + 40.0

    def offer(self, Q):
        x, y = Q[:, 0], Q[:, 1]
        dx = np.minimum(x - self.x0, self.x1 - x)
        dy = np.minimum(y - self.y0, self.y1 - y)
        inside = np.minimum(dx, dy)
        out = -np.hypot(np.minimum(dx, 0.0), np.minimum(dy, 0.0))
        return self.zf(np.clip(x, self.x0, self.x1), np.clip(y, self.y0, self.y1)), np.where(inside >= 0, inside, out)


class Round(Pad):
    """A disc of pavement at one height (the floor the airship hangar's clamshell doors swing over)."""

    def __init__(self, name, x, y, radius, z):
        Pad.__init__(self, name, [x - radius, x + radius, y - radius, y + radius], z)
        self.x, self.y, self.radius = float(x), float(y), float(radius)

    def offer(self, Q):
        return self.zf(Q[:, 0], Q[:, 1]), self.radius - np.hypot(Q[:, 0] - self.x, Q[:, 1] - self.y)

    def outline(self, n=72):
        t = np.arange(n) * 2 * math.pi / n
        return np.column_stack([self.x + self.radius * np.cos(t), self.y + self.radius * np.sin(t)])


class Surface:
    def __init__(self, strips, pads, ground):
        """strips: [Strip]; pads: [Pad]; ground(x, y) -> the game's ground height (arrays)."""
        self.strips, self.pads, self.ground = strips, pads, ground
        self.parts = list(strips) + list(pads)
        self.weld()
        self.heights()
        self.tree = BVHTree.FromPolygons([Vector(v) for v in self.V], [tuple(map(int, t)) for t in self.T], epsilon=0.0)
        self.zmax = float(self.V[:, 2].max()) + 50.0

    # ------------------------------------------------------------ plan
    def weld(self):
        self.fillets = []
        self.overlay()
        self.fillets = self.notches()
        if self.fillets:
            self.overlay()

    def notches(self):
        """The polygons that pave the notches: for each place the edge doubles back, the edge's own vertices out
        along both sides to where the two are FILLET apart (120 m at most)."""
        E = self.boundary()
        P = self.P2
        nxt, prv, n_out = {}, {}, {}
        for a, b in E:
            n_out[a] = n_out.get(a, 0) + 1
            nxt[int(a)], prv[int(b)] = int(b), int(a)

        def walk(v, step):
            pts, run = [P[v]], [0.0]
            while run[-1] < 120.0 and step.get(v) is not None and n_out.get(v, 0) == 1 and len(pts) < 400:
                v = step[v]
                run.append(run[-1] + float(np.linalg.norm(P[v] - pts[-1])))
                pts.append(P[v])
            return np.array(pts), np.array(run)
        out = []
        for v in list(nxt):
            if n_out.get(v, 0) != 1 or v not in prv:
                continue
            d_in, d_out = P[v] - P[prv[v]], P[nxt[v]] - P[v]
            li, lo = np.linalg.norm(d_in), np.linalg.norm(d_out)
            if li < 1e-6 or lo < 1e-6:
                continue
            d_in, d_out = d_in / li, d_out / lo
            if d_in[0] * d_out[1] - d_in[1] * d_out[0] >= 0 or d_in @ d_out > -math.cos(math.radians(NOTCH_DEG)):
                continue                        # not a turn to the right (the outside's side) of more than 180 - NOTCH_DEG
            (A, sa), (B, sb) = walk(v, nxt), walk(v, prv)
            top = min(sa[-1], sb[-1])
            if top < 2.0:
                continue
            ss = np.arange(1.0, top + 0.01, 1.0)
            pa = np.column_stack([np.interp(ss, sa, A[:, 0]), np.interp(ss, sa, A[:, 1])])
            pb = np.column_stack([np.interp(ss, sb, B[:, 0]), np.interp(ss, sb, B[:, 1])])
            wide = np.linalg.norm(pa - pb, axis=1) >= FILLET
            k = int(np.argmax(wide)) if wide.any() else len(ss) - 1
            end = ss[k]
            poly = [A[i] for i in range(len(A)) if sa[i] < end - 0.3] + [pa[k], pb[k]] + [B[i] for i in range(len(B) - 1, 0, -1) if sb[i] < end - 0.3]
            poly = np.array(poly)
            x, y = poly[:, 0], poly[:, 1]
            area = 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))
            if abs(area) < 0.5:
                continue
            out.append(dict(poly=poly if area > 0 else poly[::-1], tip=P[v].copy(), a=pa[k], b=pb[k], area=abs(area), length=float(end)))
        return out

    def overlay(self):
        verts, faces, owner = [], [], []        # owner: (class index, part index, step) for each input face

        def add(pts):
            b = len(verts)
            verts.extend(Vector((float(x), float(y))) for x, y in pts)
            return list(range(b, b + len(pts)))
        for pi, s in enumerate(self.strips):
            n = len(s.P)
            rings = [("runway", RUNWAY_HALF), ("shoulder", None)] if s.kind == "runway" else [("taxiway", None)]
            for cls, half in rings:
                L, R = add(s.edge(half, 1.0)), add(s.edge(half, -1.0))
                for i in range(n - 1):
                    faces.append([R[i], R[i + 1], L[i + 1], L[i]])
                    owner.append((CLASS.index(cls), pi, i))
            add(s.P)                              # the centre line's own points, so no triangle spans the whole width
        for qi, p in enumerate(self.pads):
            round_ = isinstance(p, Round)
            c = add(p.outline() if round_ else [(p.x0, p.y0), (p.x1, p.y0), (p.x1, p.y1), (p.x0, p.y1)])
            faces.append(c)
            owner.append((CLASS.index("pad"), len(self.strips) + qi, 0))
            nx, ny = max(2, int((p.x1 - p.x0) / 20.0)), max(2, int((p.y1 - p.y0) / 20.0))
            grid = [(p.x0 + (p.x1 - p.x0) * i / nx, p.y0 + (p.y1 - p.y0) * j / ny) for i in range(nx + 1) for j in range(ny + 1)]
            add([q for q in grid if not round_ or math.hypot(q[0] - p.x, q[1] - p.y) < p.radius - 3.0])
        for fl in self.fillets:
            faces.append(add(fl["poly"]))
            owner.append((CLASS.index("taxiway"), -1, 0))
        v, _e, f, _ov, _oe, of = delaunay_2d_cdt(verts, [], faces, 0, 1e-4, True)
        own = np.array(owner)
        P = np.array([(q.x, q.y) for q in v])
        tris, cls, part = [], [], []
        for t, ids in zip(f, of):
            if not ids or len(t) != 3:
                continue
            a, b, c = P[t[0]], P[t[1]], P[t[2]]
            area = 0.5 * ((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))
            # A sliver stays: where a vertex lies on another triangle's edge the overlay makes one, and it is what
            # closes the gap there (the vertex has its own height, the edge runs straight past it).
            best = max(ids, key=lambda k: (own[k, 0], -k))
            tris.append(t if area > 0 else (t[0], t[2], t[1]))
            cls.append(own[best, 0])
            part.append(own[best, 1])
        T = np.array(tris, int)
        used = np.unique(T)
        remap = -np.ones(len(P), int)
        remap[used] = np.arange(len(used))
        self.P2, self.T = P[used], remap[T]
        self.cls, self.part = np.array(cls), np.array(part)
        self.in_faces, self.in_owner = faces, own
        self.in_verts = np.array([(q.x, q.y) for q in verts])

    # ------------------------------------------------------------ height
    def field(self, Q):
        """The height of the pavement at plan points Q (m, 2). See the header: a runway's height rules where the
        point is well inside the runway, everything else shares by how deep the point is in each."""
        Q = np.asarray(Q, float)
        m = len(Q)
        rows, zz, ww, lv = [], [], [], []
        best_d, best_z = np.full(m, -1e9), np.zeros(m)
        for p in self.parts:
            inb = np.all((Q >= p.lo) & (Q <= p.hi), axis=1)
            idx = np.nonzero(inb)[0]
            for a in range(0, len(idx), 4000):
                ii = idx[a:a + 4000]
                z, depth = p.offer(Q[ii])
                w = smooth((depth + REACH_OUT) / (REACH_OUT + REACH_IN))
                keep = w > 0
                rows.append(ii[keep])
                zz.append(z[keep])
                ww.append(w[keep])
                lv.append(np.full(int(keep.sum()), 1 if p.kind == "runway" else 0))
                better = depth > best_d[ii]
                best_d[ii] = np.where(better, depth, best_d[ii])
                best_z[ii] = np.where(better, z, best_z[ii])
        rows, zz, ww, lv = (np.concatenate(v) if v else np.zeros(0) for v in (rows, zz, ww, lv))
        z0, top0 = self.share(m, rows[lv == 0].astype(int), zz[lv == 0], ww[lv == 0])      # taxiways and floors
        z1, top1 = self.share(m, rows[lv == 1].astype(int), zz[lv == 1], ww[lv == 1])      # runways
        w1 = top1
        w0 = top0 * (1.0 - w1)
        tot = w0 + w1
        return np.where(tot > 1e-9, (w0 * z0 + w1 * z1) / np.maximum(tot, 1e-12), best_z)

    @staticmethod
    def share(m, rows, z, w):
        """(height, greatest weight) at each of m points from offers (point, height, weight): the mean by weight,
        with offers that agree in height counted as one. Along taxiway A four strips lie on each other (the
        taxiway, a turn-off, a loop's end, a corner) and offer the same height; summed plainly they outvoted
        the one loop that closes on them 0.5 m higher and left a 3.2 % ramp at its edge. An offer's weight is
        cut by the share of the weight round it that agrees with it to within AGREE."""
        if not len(rows):
            return np.zeros(m), np.zeros(m)
        order = np.argsort(rows, kind="stable")
        r, z, w = rows[order], z[order], w[order]
        pos = np.arange(len(r)) - np.searchsorted(r, r, side="left")
        M = int(pos.max()) + 1
        Z, W = np.zeros((m, M)), np.zeros((m, M))
        Z[r, pos], W[r, pos] = z, w
        K = np.exp(-((Z[:, :, None] - Z[:, None, :]) / AGREE) ** 2)
        W2 = W * W / np.maximum((K * W[:, None, :]).sum(2), 1e-12)
        return (W2 * Z).sum(1) / np.maximum(W2.sum(1), 1e-12), W.max(1)

    def heights(self):
        self.V = np.column_stack([self.P2, self.field(self.P2)])

    def z(self, x, y):
        """The drawn pavement's height at a point, or None off it."""
        hit = self.tree.ray_cast(Vector((float(x), float(y), self.zmax)), Vector((0.0, 0.0, -1.0)))
        return None if hit[0] is None else float(hit[0].z)

    def zs(self, pts, default=None):
        """Heights for many points; off the pavement the height field's value (or `default`)."""
        pts = np.asarray(pts, float).reshape(-1, 2)
        out = np.empty(len(pts))
        miss = []
        for i, (x, y) in enumerate(pts):
            h = self.z(x, y)
            if h is None:
                miss.append(i)
            else:
                out[i] = h
        if miss:
            out[miss] = self.field(pts[miss]) if default is None else default
        return out

    def on(self, x, y):
        return self.z(x, y) is not None

    def which(self, x, y):
        """The class (CLASS index) of the pavement at a point, or -1 off it."""
        hit = self.tree.ray_cast(Vector((float(x), float(y), self.zmax)), Vector((0.0, 0.0, -1.0)))
        return -1 if hit[0] is None else int(self.cls[hit[2]])

    # ------------------------------------------------------------ edge and banks
    def boundary(self):
        """The pavement's outer edges as (a, b) vertex pairs, pavement on the left of a -> b."""
        T = self.T
        e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
        key = np.sort(e, axis=1)
        _u, inv, cnt = np.unique(key, axis=0, return_inverse=True, return_counts=True)
        return e[cnt[inv.ravel()] == 1]

    def banks(self):
        """(verts (n, 3), quads [(a, toe a, toe b, b)]): an earth bank from every outer edge down under the ground."""
        E = self.boundary()
        V = self.V
        d = V[E[:, 1], :2] - V[E[:, 0], :2]
        ln = np.linalg.norm(d, axis=1)
        out = np.column_stack([d[:, 1], -d[:, 0]]) / ln[:, None]
        nrm = np.zeros((len(V), 2))
        np.add.at(nrm, E[:, 0], out)
        np.add.at(nrm, E[:, 1], out)
        ids = np.unique(E)
        n = nrm[ids]
        size = np.linalg.norm(n, axis=1)
        n = np.where(size[:, None] > 1e-6, n / np.maximum(size, 1e-6)[:, None], 0.0)
        mitre = np.clip(2.0 / np.maximum(size, 0.7), 1.0, 2.5)         # a sharp outside corner: run further, so the bank keeps its slope
        p = V[ids]
        toe = np.zeros((len(ids), 3))
        done = np.zeros(len(ids), bool)
        for dist in np.arange(0.5, 60.1, 0.5):
            q = p[:, :2] + n * (dist * mitre)[:, None]
            zb = p[:, 2] - dist / BANK
            g = self.ground(q[:, 0], q[:, 1])
            hit = ~done & (zb <= g - BURY)
            toe[hit] = np.column_stack([q[hit], zb[hit]])
            done |= hit
        q = p[:, :2] + n * (60.0 * mitre)[:, None]
        toe[~done] = np.column_stack([q[~done], np.minimum(p[~done, 2] - 60.0 / BANK, self.ground(q[~done, 0], q[~done, 1]) - BURY)])
        where = -np.ones(len(V), int)
        where[ids] = np.arange(len(ids))
        verts = np.concatenate([p, toe])
        m = len(ids)
        quads = [(where[a], m + where[a], m + where[b], where[b]) for a, b in E]
        return verts, quads, float(np.linalg.norm(toe[:, :2] - p[:, :2], axis=1).max())

    # ------------------------------------------------------------ collision
    def fit(self, corners, out, kind, depth=0):
        """A box under a quad of plan corners (a0, a1 along one side; b0, b1 along the other, same direction)."""
        c = np.asarray(corners, float)
        a = (c[1] - c[0]) + (c[3] - c[2])
        la = np.linalg.norm(a)
        if la < 1e-6:
            return
        a /= la
        r = np.array([a[1], -a[0]])
        mid = c.mean(0)
        rel = c - mid
        ua, ur = rel @ a, rel @ r
        n = 5
        gu, gv = np.meshgrid(np.linspace(0.0, 1.0, n), np.linspace(0.0, 1.0, n))
        pts = ((1 - gu)[..., None] * (1 - gv)[..., None] * c[0] + gu[..., None] * (1 - gv)[..., None] * c[1]
               + (1 - gu)[..., None] * gv[..., None] * c[2] + gu[..., None] * gv[..., None] * c[3]).reshape(-1, 2)
        pts = mid + (pts - mid) * 0.98
        zz = np.array([self.z(x, y) if self.z(x, y) is not None else np.nan for x, y in pts])
        ok = ~np.isnan(zz)
        if ok.sum() < 6:
            return
        lx, ly = (pts[ok] - mid) @ a, (pts[ok] - mid) @ r
        A = np.column_stack([np.ones(ok.sum()), lx, ly])
        co, *_ = np.linalg.lstsq(A, zz[ok], rcond=None)
        res = np.abs(A @ co - zz[ok]).max()
        size_a, size_r = ua.max() - ua.min(), ur.max() - ur.min()
        if res > TOL and max(size_a, size_r) > 4.0 and depth < 6:
            if size_a >= size_r:
                m0, m1 = (c[0] + c[1]) / 2, (c[2] + c[3]) / 2
                self.fit([c[0], m0, c[2], m1], out, kind, depth + 1)
                self.fit([m0, c[1], m1, c[3]], out, kind, depth + 1)
            else:
                m0, m1 = (c[0] + c[2]) / 2, (c[1] + c[3]) / 2
                self.fit([c[0], c[1], m0, m1], out, kind, depth + 1)
                self.fit([m0, m1, c[2], c[3]], out, kind, depth + 1)
            return
        cu, cr = (ua.max() + ua.min()) / 2, (ur.max() + ur.min()) / 2
        centre = mid + a * cu + r * cr
        zc = co[0] + co[1] * cu + co[2] * cr
        va = np.array([a[0], a[1], co[1]])
        vr = np.array([r[0], r[1], co[2]])
        nrm = np.cross(vr, va)
        nrm /= np.linalg.norm(nrm)
        va /= np.linalg.norm(va)
        vr = np.cross(va, nrm)
        out.append(dict(c=[float(centre[0]), float(centre[1]), float(zc)], a=va.tolist(), r=vr.tolist(), n=nrm.tolist(),
                        length=float(size_a) + 0.3, width=float(size_r) + 0.3, kind=kind, miss=float(res)))

    def boxes(self):
        out = []
        for s in self.strips:
            L, R = s.edge(None, 1.0), s.edge(None, -1.0)
            for i in range(len(s.P) - 1):
                self.fit([R[i], R[i + 1], L[i], L[i + 1]], out, s.kind)
        rects = [q for q in self.pads if not isinstance(q, Round)]
        for p in self.pads:
            if isinstance(p, Round):
                # strips 4 m deep, each as wide as the disc is at its narrower side, left out where a rectangle
                # of floor already has boxes; what is left bare is under 4 m at the two far ends
                for y0 in np.arange(p.y - p.radius, p.y + p.radius - 0.01, 4.0):
                    hw = math.sqrt(max(0.0, p.radius ** 2 - max(abs(y0 - p.y), abs(y0 + 4.0 - p.y)) ** 2))
                    n = max(1, int(math.ceil(2 * hw / 40.0)))
                    for i in range(n):
                        xa, xb = p.x - hw + 2 * hw * i / n, p.x - hw + 2 * hw * (i + 1) / n
                        cx, cy = (xa + xb) / 2, y0 + 2.0
                        if hw > 1.0 and not any(q.x0 <= cx <= q.x1 and q.y0 <= cy <= q.y1 for q in rects):
                            self.fit([(xa, y0), (xb, y0), (xa, y0 + 4.0), (xb, y0 + 4.0)], out, "pad")
                continue
            nx, ny = max(1, int(round((p.x1 - p.x0) / 40.0))), max(1, int(round((p.y1 - p.y0) / 40.0)))
            xs, ys = np.linspace(p.x0, p.x1, nx + 1), np.linspace(p.y0, p.y1, ny + 1)
            for i in range(nx):
                for j in range(ny):
                    self.fit([(xs[i], ys[j]), (xs[i + 1], ys[j]), (xs[i], ys[j + 1]), (xs[i + 1], ys[j + 1])], out, "pad")
        for fl in self.fillets:                 # a box as long as the notch and as wide as its open end: what it overlaps beside the notch is pavement at the same height
            self.fit([fl["tip"], fl["a"], fl["tip"], fl["b"]], out, "fillet")
        return out

    def slopes(self):
        """Each triangle's slope (rise over run) and area."""
        V, T = self.V, self.T
        n = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
        return np.hypot(n[:, 0], n[:, 1]) / np.maximum(np.abs(n[:, 2]), 1e-12), np.abs(n[:, 2]) / 2
