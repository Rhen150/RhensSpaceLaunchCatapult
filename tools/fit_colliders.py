"""
Lays the facility's collision boxes on what is drawn, and gives every piece the boxes a craft near it
can touch.

    python tools/fit_colliders.py [--report-only] [--no-structures]

Owner, 2026-12-04: "make sure all of the kilimanjaro facility has collisions set up", after finding he
could not roll from the runway to the hangars or onto the link road. It reads the generated files in
src/LaunchCatapult/ (LaunchCatapultAssets.xml, LaunchCatapultSites.txt, Meshes/) and rewrites the box
colliders in the assets file. tools/make_ksa_mod.py runs it last, after tools/crown_colliders.py and
tools/open_taxiway_mouth.py. Safe to run twice: its boxes carry its own keys (Fit, Cov, Bldg), and a file
that holds any is left as it is. tools/check_colliders.py measures the result.

What was wrong, each found by comparing the drawn meshes with the boxes on a half-metre grid:

1. Boxes off the drawn surface. A box was written from the design's numbers, not from the mesh, and
   in places the mesh had moved on: the link road's first 60 m (warped to meet the runway's sloping
   edge, up to 0.4 m above its boxes), the turn pads at the runway's ends (up to 1 m above theirs),
   the power plant's yard. A wheel stood that deep in the pavement, and a box edge made a step.
   Every floor box (never the track's) whose top is more than 4 cm off the drawn ground under it is
   laid on that ground again: a plane is fitted to the drawn surface under the box, and the box is
   cut in two wherever one plane does not fit within 3 cm.

2. Pavement with no box under it. The taxiway widens to 70 m at the runway and had a 30 m box; the
   road's mouth and the insides of its bends, and strips along the platforms' edges, had none.
   Drawn ground that joins ground already covered, without a step, is tiled with new boxes.

3. Hollow platforms. A platform (station, manoeuvring deck, power plant, SMES ring, control centre,
   apron) was one slab 0.6 m thick on walls up to 180 m tall that had no shape of their own: a
   craft flew through the wall and under the deck. The deck's box now reaches down to the lowest
   point of the piece's mesh.

4. Buildings with no shape. The station's hall and tanks, the power plant, the SMES ring, most of
   what stands on the platforms. Whatever stands more than 1.2 m above the collision surface under
   it, and is at least 2 m across, gets boxes stacked from that surface to its top, in 1 m steps of
   plan and height. Thin things (posts, rails, fences, pipes, parapets) get none, on purpose: an
   unseen snag on a lamp post is worse than flying through it. Nothing is added within 8 m of the
   track's own boxes: the sled's craft is put there by the mod, and a new box in its way would
   break it up. Nor within 30 m of the sled's path (LaunchCatapultTrack.txt), where the track has
   no boxes of its own: the station's hall stands over the start of the run.

5. The joints between pieces. KSA collides a craft with ONE static object: the launch-pad landmark
   nearest its centre, within 300 m (ConstraintSim.UpdateStaticObjectCollider). Each family carried
   its own boxes out to 250 m, but not its neighbours': on the taxiway's upper half the nearest
   anchor is the runway's, which had no taxiway box, so a craft's body met nothing there; the same
   at the road's mouth and all round the station. (ProcAeroParts' wheels were not affected: its gear
   casts rays at every pad in reach.) Now every box is given to each piece whose anchor is the
   nearest, or within 60 m of the nearest, anywhere on the box's top.

6. Objects with no shape (2026-12-05). The owner: "basically every mesh needs one unless it's a small
   object, for example the flood light can use a single cube for the pole and a single cube for the
   lights. most cylinders can be cubes." This takes back what 4 said of thin things. Every part of the
   drawn surface that no box holds yet (within 0.3 m) is grouped with what stands within a metre of
   it, and each group gets oriented boxes laid round it: tools/object_colliders.py. A group under 1 m
   in its largest size gets none. Two places are still left bare, for the sled's craft: within 8 m of
   the track's own boxes and within 30 m of the sled's path, except for what is drawn more than 4 m
   UNDER the path (piers, trusses and footings under the guideway: nothing riding the sled goes there).
   Before that, the decks of the runway and the link road are made as deep as they are drawn: each
   floor box reaches down to the underside most of it stands over (the middle one of the lowest
   undersides within 12 m, cell by cell). They stand on columns up to 100 m tall with open air
   between, and a box 1 m thick left the deck's own depth to be boxed piecemeal, 1,700 boxes for one
   runway piece. Pier caps and whatever hangs lower get boxes of their own. The platforms are solid
   to the ground already (3).
   `--objects` adds this pass to a file fitted before it existed; `--no-objects` leaves it out.

Frames and conventions are in tools/facility.py.
"""
import argparse
import os
import sys

import numpy as np
from scipy import ndimage

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import facility as F  # noqa: E402

GROUND = {"M_Apron": 0.0, "M_RunwayAsphalt": 0.0, "M_Concrete": 0.0, "M_ArrestorBed": 0.0,
          "M_PaintWhite": 0.03, "M_PaintYellow": 0.03, "M_Grating": 0.012}      # material: how far it stands above the pavement
PLATFORMS = ("LC_Station", "LC_Marshalling", "LC_PowerPlant", "LC_SMESRing", "LC_ControlCentre", "LC_Airfield_Apron")
SKIP = ("LC_Carrier", "LC_LaunchSite", "LC_RunwaySite")
FIT_TOL = 0.03          # a plane fits the drawn ground if 95 % of it is within this, m
OFF_TOL = 0.04          # a box is left alone if 95 % of its top is within this of the drawn ground, m
MIN_TILE = 2.5          # shortest piece a floor box is cut into, m
COVER_TOL = 0.08        # drawn ground counts as covered if a box top is within this of it, m
STRUCT_MIN = 1.2        # what stands less than this above the collision surface is not a structure (a parapet is 1.1 m)
TRACK_CLEAR = 8.0       # no structure box this near a box of the track, m
PATH_CLEAR = 30.0       # nor this near the sled's path in plan, at any height: a craft rides it at up to 650 m/s, wings and all
OBJ_TOL = 0.3           # drawn surface this near a box (inside it, or outside by no more) has its shape already, m
UNDER = 4.0             # what is drawn this far under the sled's path is out of its craft's way, m
DECK = 12.0             # a deck's girders, cross beams and pier caps are within this of its pavement, m
CORRIDOR_HALF = 18.0    # the sled's corridor, as tools/check_colliders.py tries it: half its width, m
CORRIDOR_UP = (4.0, 18.0)       # and its height over the path, m
# Materials of thin steel. Their pieces of mesh are members (a post, a rail, a brace), not objects: they are grouped
# by what stands together. Every other material's pieces are objects as they are.
LATTICE = {"M_Handrail", "M_SteelPainted", "M_SteelGalv", "M_Grating", "M_AnchorHead", "M_Bearing", "M_RefMarker", "M_Label"}
LATTICE_STEMS = ("M_Sign", "M_Light")
STEMS = {"structure": "Bldg", "fit": "Fit", "cover": "Cov", "object": "Obj"}     # a box this tool made says so in its key ("Fit12"), so a second run leaves it alone
REACH = 300.0           # the game's limit: no collision with a pad further than this from the craft
NEAR = 60.0             # a piece gets a box if its anchor is within this of being the nearest: a craft's centre is not its wing tip


class Box:
    """One box in the planet frame: centre, axes as columns (right-handed), half sizes; who has it."""
    __slots__ = ("c", "A", "h", "owners", "home", "kind")

    def __init__(self, c, A, h, owners=(), home=None, kind="old"):
        self.c, self.A, self.h = np.asarray(c, float), np.asarray(A, float), np.asarray(h, float)
        self.owners, self.home, self.kind = set(owners), home, kind

    def up_axis(self, up):
        """Which of the box's axes is its vertical one at this up direction, and how upright it is."""
        d = self.A.T @ up
        i = int(np.argmax(np.abs(d)))
        return i, float(abs(d[i]))


def is_track(k):
    return k.startswith("LC_Track_")


def merge(fr, boxes):
    """The same box held twice becomes one that both pieces own. Copies are told by their centres and sizes
    agreeing within 3 cm: each was written to four decimals in its own piece's frame, so they do not agree exactly."""
    from scipy.spatial import cKDTree
    if not boxes:
        return []
    C = np.array([b.c for b in boxes])
    S = np.array([np.sort(b.h) for b in boxes])
    first = np.arange(len(boxes))

    def find(i):
        while first[i] != i:
            first[i] = first[first[i]]
            i = first[i]
        return i
    for i, j in cKDTree(C).query_pairs(0.03):
        if np.abs(S[i] - S[j]).max() < 0.015:
            a, b = find(i), find(j)
            first[max(a, b)] = min(a, b)
    out = []
    for i, b in enumerate(boxes):
        r = find(i)
        if r == i:
            out.append(b)
        else:
            boxes[r].owners |= b.owners
    # A box's home is the piece it was made for: of its owners, the one whose anchor is nearest.
    for b in out:
        if b.home is None or b.home not in b.owners:
            b.home = min(sorted(b.owners), key=lambda k: np.linalg.norm(fr.t[k] - b.c)) if b.owners else b.home
    return out


def load(fr, boxes):
    """Every box once, however many pieces carry a copy."""
    rows = []
    for k, group in boxes.items():
        if k.startswith(SKIP) or k not in fr.R:
            continue
        for name, loc, eul, length in group:
            kind = next((kd for kd, stem in STEMS.items() if name.startswith(stem)), "old")
            rows.append(Box(fr.to_world(k, loc), fr.R[k] @ F.euler_matrix(eul), np.asarray(length, float) / 2, [k], None, kind))
    return merge(fr, rows)


class Piece:
    """A piece's drawn surfaces on its grid, and world points looked up on it."""

    def __init__(self, fr, k):
        self.k, self.fr = k, fr
        s = F.surfaces(k)
        self.x0, self.y0, self.step = float(s["x0"]), float(s["y0"]), float(s["step"])
        self.names = s["names"]
        self.anyt = s["anyt"].astype(np.float64)
        lift = np.array([GROUND.get(str(n), np.nan) for n in self.names] + [np.nan])
        self.ground = s["flat"].astype(np.float64) - lift[s["ftag"]]         # the pavement itself; nan where the top surface is not ground
        self.ny, self.nx = self.ground.shape

    def cells(self, P):
        """Grid indices of points of this piece's frame (x up, y east, z north), and which are on the grid."""
        i = np.rint((P[:, 1] - self.x0) / self.step).astype(int)
        j = np.rint((P[:, 2] - self.y0) / self.step).astype(int)
        return i, j, (i >= 0) & (i < self.nx) & (j >= 0) & (j < self.ny)

    def ground_at(self, W):
        """For world points: the drawn ground under each minus the point's own height (nan with no ground there)."""
        P = (W - self.fr.t[self.k]) @ self.fr.R[self.k]
        i, j, ok = self.cells(P)
        out = np.full(len(W), np.nan)
        out[ok] = self.ground[j[ok], i[ok]] - P[ok, 0]
        return out

    def local(self, b):
        """A box in this piece's plan frame: centre and axes as east, north, up."""
        R = self.fr.R[self.k]
        return (R.T @ (b.c - self.fr.t[self.k]))[[1, 2, 0]], (R.T @ b.A)[[1, 2, 0]], b.h

    def collision(self, boxes):
        top = np.full((self.ny, self.nx), np.nan)
        lo, hi = np.array([self.x0, self.y0]), np.array([self.x0 + self.nx * self.step, self.y0 + self.ny * self.step])
        near = []
        for b in boxes:
            c, A, h = self.local(b)
            r = np.linalg.norm(h)
            if np.all(c[:2] + r > lo) and np.all(c[:2] - r < hi):
                near.append((c, A, h))
        F.cast(near, self.x0, self.y0, self.step, top)
        return top

    def world(self, e, n, up):
        """World points from this piece's east, north, up."""
        return np.column_stack([up, e, n]) @ self.fr.R[self.k].T + self.fr.t[self.k]


class Facility:
    def __init__(self, xml=F.XML):
        self.st = F.sites()
        self.fr = F.Frame(self.st)
        self.text = open(xml, encoding="utf-8").read()
        self.before = F.read_boxes(self.text)
        self.boxes = load(self.fr, self.before)
        self.pieces = {}
        self.names = [k for k in self.before if not k.startswith(SKIP) and k in self.st and os.path.exists(os.path.join(F.MESHES, k + ".glb"))]
        self.log = []

    def piece(self, k):
        if k not in self.pieces:
            self.pieces[k] = Piece(self.fr, k)
        return self.pieces[k]

    def near(self, w, reach=700.0):
        return [k for k in self.names if not is_track(k) and np.linalg.norm(self.fr.t[k] - w) < reach]

    def say(self, s):
        self.log.append(s)
        print("fit_colliders: " + s, flush=True)

    # ------------------------------------------------------------ 3. platforms down to the ground
    def deepen(self):
        n = 0
        for k in PLATFORMS:
            if k not in self.names:
                continue
            up = self.fr.R[k][:, 0]
            floors = [b for b in self.boxes if b.home == k and b.up_axis(up)[1] > 0.95]
            if not floors:
                continue

            def area(b):
                i = b.up_axis(up)[0]
                return float(np.prod(np.delete(b.h, i))) * 4
            deck = max(floors, key=area)
            i, _ = deck.up_axis(up)
            if deck.h[i] > 2.5:
                continue                                            # already deep
            sgn = 1.0 if deck.A[:, i] @ up > 0 else -1.0
            top = deck.c + deck.A[:, i] * sgn * deck.h[i]
            low = min(float(V[:, 0].min()) for _, V, _ in F.triangles(k))        # the piece's lowest vertex, in its own up
            depth = float((top - self.fr.t[k]) @ up) - low
            if depth < 1.0:
                continue
            deck.h[i] = depth / 2
            deck.c = top - deck.A[:, i] * sgn * depth / 2
            deck.kind = "deck"
            n += 1
            self.say(f"{k}: the deck's box now reaches {depth:.0f} m down, to the foot of its walls")
        return n

    # ------------------------------------------------------------ 1. floor boxes on the drawn ground
    def footprint(self, b, up, step=0.5):
        """Sample points on a floor box's top, its two plan axes and its top's sign, or None if it is not a floor."""
        i, upright = b.up_axis(up)
        if upright < 0.95:
            return None
        ia, ib = [j for j in range(3) if j != i]
        sgn = 1.0 if b.A[:, i] @ up > 0 else -1.0
        na, nb = max(2, int(2 * b.h[ia] / step) + 1), max(2, int(2 * b.h[ib] / step) + 1)
        s, t = np.meshgrid(np.linspace(-b.h[ia], b.h[ia], na), np.linspace(-b.h[ib], b.h[ib], nb))
        s, t = s.ravel(), t.ravel()
        W = b.c + np.outer(s, b.A[:, ia]) + np.outer(t, b.A[:, ib]) + b.A[:, i] * sgn * b.h[i]
        return W, s, t, (i, ia, ib, sgn)

    def ground_under(self, W, at):
        """The drawn ground under world points, as a height above each point (nan where none within a metre)."""
        d = np.full(len(W), np.nan)
        for k in self.near(at):
            g = self.piece(k).ground_at(W)
            d = np.where(np.isnan(d), g, np.where(np.isnan(g), d, np.maximum(d, g)))
        d[np.abs(d) > 1.0] = np.nan
        return d

    def refit(self):
        out, changed, made = [], 0, 0
        for b in self.boxes:
            if is_track(b.home) or b.kind in STEMS:
                out.append(b)
                continue
            up = b.c / np.linalg.norm(b.c)
            fp = self.footprint(b, up)
            if fp is None:
                out.append(b)
                continue
            W, s, t, (i, ia, ib, sgn) = fp
            d = self.ground_under(W, b.c)
            ok = np.isfinite(d)
            if ok.mean() < 0.6 or np.percentile(np.abs(d[ok]), 95) <= OFF_TOL:
                out.append(b)
                continue
            # Plan axes for the new boxes: the old box's, levelled. Heights are along up from the old top's centre.
            ea = b.A[:, ia] - up * (b.A[:, ia] @ up)
            ea /= np.linalg.norm(ea)
            eb = np.cross(up, ea)
            if eb @ b.A[:, ib] < 0:
                eb = -eb
            o = b.c + b.A[:, i] * sgn * b.h[i]
            rel = W - o
            ps, pt, pz = rel @ ea, rel @ eb, rel @ up + d
            new = []

            def tile(s0, s1, t0, t1, parent):
                m = ok & (ps >= s0 - 1e-6) & (ps <= s1 + 1e-6) & (pt >= t0 - 1e-6) & (pt <= t1 + 1e-6)
                if m.sum() >= 6:
                    G = np.column_stack([np.ones(m.sum()), ps[m], pt[m]])
                    co, *_ = np.linalg.lstsq(G, pz[m], rcond=None)
                    res = np.percentile(np.abs(G @ co - pz[m]), 95)
                else:
                    co, res = parent, 0.0
                if co is None:
                    return
                ls, lt = s1 - s0, t1 - t0
                if res > FIT_TOL and max(ls, lt) >= 2 * MIN_TILE:
                    if ls >= lt:
                        tile(s0, (s0 + s1) / 2, t0, t1, co)
                        tile((s0 + s1) / 2, s1, t0, t1, co)
                    else:
                        tile(s0, s1, t0, (t0 + t1) / 2, co)
                        tile(s0, s1, (t0 + t1) / 2, t1, co)
                    return
                new.append(self.plane_box(o, ea, eb, up, co, s0, s1, t0, t1, 2 * b.h[i], b, "fit"))
            tile(-b.h[ia], b.h[ia], -b.h[ib], b.h[ib], None)
            if not new:
                out.append(b)
                continue
            changed += 1
            made += len(new)
            out += new
        self.boxes = out
        self.say(f"{changed} floor boxes were more than {OFF_TOL * 100:.0f} cm off the drawn ground; laid on it again as {made}")
        return changed

    @staticmethod
    def plane_box(o, ea, eb, up, co, s0, s1, t0, t1, thick, like, kind, lap=0.03):
        """A box under the plane z = co[0] + co[1] s + co[2] t (s along ea, t along eb, z along up, from o), over a plan rectangle."""
        a, bs, bt = co
        x = ea + up * bs
        lx = np.linalg.norm(x)
        x /= lx
        z = up - ea * bs - eb * bt
        z /= np.linalg.norm(z)
        y = np.cross(z, x)
        ly = 1.0 / abs(y @ eb)                                   # the box's length along y for one metre along eb in plan
        sm, tm = (s0 + s1) / 2, (t0 + t1) / 2
        top = o + ea * sm + eb * tm + up * (a + bs * sm + bt * tm)
        h = np.array([(s1 - s0) / 2 * lx + lap, (t1 - t0) / 2 * ly + lap, thick / 2])
        return Box(top - z * thick / 2, np.column_stack([x, y, z]), h, like.owners if like is not None else (), like.home if like is not None else None, kind)

    # ------------------------------------------------------------ 2. pavement with no box
    def cover(self):
        made = area = 0
        for k in self.names:
            if is_track(k):
                continue
            p = self.piece(k)
            C = p.collision(self.boxes)
            G = p.ground
            have = np.isfinite(G)
            covered = have & np.isfinite(C) & (np.abs(G - C) <= COVER_TOL)
            if not covered.any():
                continue
            # Ground that joins covered ground without a step: grown cell by cell, a cell joining a neighbour within 12 cm.
            grown = covered.copy()
            Gz = np.where(have, G, np.inf)
            for _ in range(4000):
                add = np.zeros_like(grown)
                for dj, di in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                    nb = np.roll(grown, (dj, di), (0, 1))
                    gz = np.roll(Gz, (dj, di), (0, 1))
                    with np.errstate(invalid="ignore"):
                        add |= nb & have & ~grown & (np.abs(Gz - gz) <= 0.12)
                add[0, :] = add[-1, :] = add[:, 0] = add[:, -1] = False
                if not add.any():
                    break
                grown |= add
            joined = grown & ~covered & (np.isnan(C) | (G - C > COVER_TOL))
            # Ground that stands on covered ground with a step: a pad under a tank, a plinth. Too low to be taken as
            # a building (STRUCT_MIN) and at least 2.5 m across, so a kerb's or a parapet's top is not taken for one.
            raised = have & ~grown & np.isfinite(C) & (G - C > COVER_TOL) & (G - C <= STRUCT_MIN)
            raised = ndimage.binary_opening(raised, structure=np.ones((5, 5), bool))
            up = self.fr.R[k][:, 0]
            east, north = self.fr.R[k][:, 1], self.fr.R[k][:, 2]
            floors = [b for b in self.boxes if b.up_axis(up)[1] > 0.95 and np.linalg.norm(b.c - self.fr.t[k]) < 900]
            new, found = [], 0.0
            for target, valid in ((joined, grown), (raised, raised)):
                lab, n = ndimage.label(target)
                if not n:
                    continue
                sizes = ndimage.sum(target, lab, np.arange(1, n + 1))
                for q in 1 + np.flatnonzero(sizes * p.step ** 2 >= 2.0):
                    jj, ii = np.nonzero(lab == q)
                    found += len(jj) * p.step ** 2
                    ce, cn = p.x0 + ii.mean() * p.step, p.y0 + jj.mean() * p.step
                    cw = p.world(np.array([ce]), np.array([cn]), np.array([float(np.nanmean(G[jj, ii]))]))[0]
                    # The tiles lie along the nearest floor box, so a road's new tiles run with the road.
                    ref = min(floors, key=lambda b: np.linalg.norm(b.c - cw)) if floors else None
                    if ref is not None:
                        i = ref.up_axis(up)[0]
                        ax = ref.A[:, [j for j in range(3) if j != i][int(np.argmax(np.delete(ref.h, i)))]]
                        ax = ax - up * (ax @ up)
                        ea = ax / np.linalg.norm(ax)
                    else:
                        ea = east
                    eb = np.cross(up, ea)
                    ca, sa = ea @ east, ea @ north                # the tile frame in the grid's: s = e ca + n sa, t = -e sa + n ca
                    e, nn = p.x0 + ii * p.step - ce, p.y0 + jj * p.step - cn
                    s, t = e * ca + nn * sa, -e * sa + nn * ca
                    top = 8.0
                    o = p.world(np.array([ce]), np.array([cn]), np.array([0.0]))[0]

                    def look(s0, t0, size):
                        """Samples of a tile and a margin round it: place, is it ground to fit to, is it to be covered,
                        its height, is it in the tile itself. The margin steadies the plane of a small tile at an edge."""
                        mg = max(1.0, size / 4)
                        m = max(4, int(round((size + 2 * mg) / p.step)))
                        lin = (np.arange(m) + 0.5) * (size + 2 * mg) / m - mg
                        ss, tt = np.meshgrid(s0 + lin, t0 + lin)
                        ss, tt = ss.ravel(), tt.ravel()
                        i2 = np.rint((ce + ss * ca - tt * sa - p.x0) / p.step).astype(int)
                        j2 = np.rint((cn + ss * sa + tt * ca - p.y0) / p.step).astype(int)
                        ok = (i2 >= 0) & (i2 < p.nx) & (j2 >= 0) & (j2 < p.ny)
                        i2, j2 = np.clip(i2, 0, p.nx - 1), np.clip(j2, 0, p.ny - 1)
                        inner = (ss >= s0) & (ss < s0 + size) & (tt >= t0) & (tt < t0 + size)
                        return ss, tt, ok & valid[j2, i2], ok & inner & (lab[j2, i2] == q), G[j2, i2], inner

                    def tile(s0, t0, size, parent):
                        ss, tt, g, tg, z, inner = look(s0, t0, size)
                        if not tg.any():
                            return
                        co, res = parent, 0.0
                        gi = g & inner
                        if g.sum() >= 8:
                            M = np.column_stack([np.ones(len(ss)), ss, tt])
                            co, *_ = np.linalg.lstsq(M[g], z[g], rcond=None)
                            if gi.any():
                                res = np.percentile(np.abs(M[gi] @ co - z[gi]), 95)
                        share = gi.sum() / max(1, inner.sum())
                        if size > 1.01 and (share < 0.97 or res > FIT_TOL):
                            for a in (0, 1):
                                for b2 in (0, 1):
                                    tile(s0 + a * size / 2, t0 + b2 * size / 2, size / 2, co)
                            return
                        if co is None or share < 0.3:
                            return
                        new.append(self.plane_box(o, ea, eb, up, co, s0, s0 + size, t0, t0 + size, 1.0, None, "cover"))
                        new[-1].home = k
                        new[-1].owners = {k}
                    for a in np.arange(np.floor(s.min() / top) * top, s.max() + 1e-6, top):
                        for b2 in np.arange(np.floor(t.min() / top) * top, t.max() + 1e-6, top):
                            tile(a, b2, top, None)
            if new:
                self.boxes += new
                made += len(new)
                area += found
                self.say(f"{k}: {found:.0f} m2 of pavement had no box under it; {len(new)} added")
        self.say(f"pavement with no box: {area:.0f} m2 in all, {made} boxes added")
        return made

    # ------------------------------------------------------------ 4. buildings
    def sled_path(self):
        """The sled's path as world points every 2 m, or none if the build has no track."""
        f = os.path.join(F.MOD, "LaunchCatapultTrack.txt")
        if not os.path.exists(f):
            return np.zeros((0, 3))
        rows = [ln.split() for ln in open(f, encoding="utf-8") if not ln.startswith("#")]
        pts = np.array([[float(x) for x in r] for r in rows if len(r) == 5 and r[0] != "unit"])
        if len(pts) < 2:
            return np.zeros((0, 3))
        W = np.array([F.basis(la, lo)[0] * (F.MEAN_RADIUS + h) for _, la, lo, h, _ in pts])
        out = []
        for a, b in zip(W, W[1:]):
            n = max(1, int(np.linalg.norm(b - a) / 2.0))
            out.append(a + np.outer(np.arange(n) / n, b - a))
        return np.vstack(out + [W[-1:]])

    def structures(self):
        made = 0
        track = [b for b in self.boxes if is_track(b.home)]
        path = self.sled_path()
        for k in self.names:
            if is_track(k):
                continue
            p = self.piece(k)
            C = p.collision(self.boxes)
            H = p.anyt - C
            solid = np.isfinite(H) & (H > STRUCT_MIN)
            if not solid.any():
                continue
            clear = np.isfinite(p.collision(track)) if track else np.zeros_like(solid)
            if clear.any():
                solid &= ndimage.distance_transform_edt(~clear) * p.step > TRACK_CLEAR
            if len(path):
                i, j, ok = p.cells((path - self.fr.t[k]) @ self.fr.R[k])
                if ok.any():
                    on = np.zeros_like(solid)
                    on[j[ok], i[ok]] = True
                    solid &= ndimage.distance_transform_edt(~on) * p.step > PATH_CLEAR
            solid = ndimage.binary_opening(solid, structure=np.ones((3, 3), bool), iterations=2)      # at least 2 m across
            if solid.sum() * p.step ** 2 < 4.0:
                continue
            up = self.fr.R[k][:, 0]
            east, north = self.fr.R[k][:, 1], self.fr.R[k][:, 2]
            floors = [b for b in self.boxes if b.home == k and b.up_axis(up)[1] > 0.95]
            ea = east
            if floors:
                ref = max(floors, key=lambda b: float(np.prod(np.delete(b.h, b.up_axis(up)[0]))))
                i = ref.up_axis(up)[0]
                ax = ref.A[:, [j for j in range(3) if j != i][0]]
                ax = ax - up * (ax @ up)
                ea = ax / np.linalg.norm(ax)
            eb = np.cross(up, ea)
            ca, sa = ea @ east, ea @ north
            jj, ii = np.nonzero(solid)
            e, nn = p.x0 + ii * p.step, p.y0 + jj * p.step
            s, t = e * ca + nn * sa, -e * sa + nn * ca
            s0, t0 = np.floor(s.min()) - 1, np.floor(t.min()) - 1
            ns, nt = int(s.max() - s0) + 3, int(t.max() - t0) + 3
            # A 1 m grid along the platform: each cell's top and base from the four half-metre cells in it.
            top = np.full((nt, ns), np.nan)
            base = np.full((nt, ns), np.nan)
            hits = np.zeros((nt, ns), int)
            for ds in (0.25, 0.75):
                for dt in (0.25, 0.75):
                    ss, tt = np.meshgrid(s0 + np.arange(ns) + ds, t0 + np.arange(nt) + dt)
                    ee, ne = ss * ca - tt * sa, ss * sa + tt * ca
                    i2 = np.rint((ee - p.x0) / p.step).astype(int)
                    j2 = np.rint((ne - p.y0) / p.step).astype(int)
                    ok = (i2 >= 0) & (i2 < p.nx) & (j2 >= 0) & (j2 < p.ny)
                    i2, j2 = np.clip(i2, 0, p.nx - 1), np.clip(j2, 0, p.ny - 1)
                    sol = ok & solid[j2, i2]
                    hits += sol
                    top = np.where(sol, np.fmax(top, p.anyt[j2, i2]), top)
                    base = np.where(sol, np.fmin(base, C[j2, i2]), base)
            cell = hits >= 2
            if not cell.any():
                continue
            zref = float(np.nanmedian(base[cell]))
            level = np.where(cell, np.ceil(top - zref - 0.3), 0).astype(int)      # whole metres above the platform, 0.3 m of grace
            level[level < 1] = 0
            cell &= level >= 1
            used = np.zeros_like(cell)
            n0 = made
            for j in range(nt):
                i = 0
                while i < ns:
                    if not cell[j, i] or used[j, i]:
                        i += 1
                        continue
                    lv = level[j, i]
                    i1 = i
                    while i1 + 1 < ns and cell[j, i1 + 1] and not used[j, i1 + 1] and level[j, i1 + 1] == lv:
                        i1 += 1
                    j1 = j
                    while j1 + 1 < nt and np.all(cell[j1 + 1, i:i1 + 1] & ~used[j1 + 1, i:i1 + 1] & (level[j1 + 1, i:i1 + 1] == lv)):
                        j1 += 1
                    used[j:j1 + 1, i:i1 + 1] = True
                    zb = float(np.nanmin(base[j:j1 + 1, i:i1 + 1])) - 0.3
                    zt = float(np.nanmax(top[j:j1 + 1, i:i1 + 1]))             # the highest drawn point over it: a flat roof gets its own level
                    sm, tm = s0 + (i + i1 + 1) / 2, t0 + (j + j1 + 1) / 2
                    c = p.world(np.array([sm * ca - tm * sa]), np.array([sm * sa + tm * ca]), np.array([(zb + zt) / 2]))[0]
                    self.boxes.append(Box(c, np.column_stack([ea, eb, up]), [(i1 - i + 1) / 2, (j1 - j + 1) / 2, (zt - zb) / 2], (), k, "structure"))
                    made += 1
                    i = i1 + 1
            self.say(f"{k}: {cell.sum()} m2 of buildings and plant had no shape; {made - n0} boxes, tallest {level.max()} m")
        self.say(f"structures: {made} boxes added")
        return made

    # ------------------------------------------------------------ 6. objects
    def within(self, W, boxes, tol):
        """Which world points are inside one of these boxes, or outside it by no more than tol."""
        out = np.zeros(len(W), bool)
        if not len(W) or not boxes:
            return out
        c0 = W.mean(axis=0)
        rad = float(np.linalg.norm(W - c0, axis=1).max())
        for b in boxes:
            r = float(np.linalg.norm(b.h)) + tol
            if np.linalg.norm(b.c - c0) > rad + r:
                continue
            m = ~out & (np.abs(W - b.c).max(axis=1) <= r)
            if m.any():
                idx = np.flatnonzero(m)
                out[idx[(np.abs((W[idx] - b.c) @ b.A) <= b.h + tol).all(axis=1)]] = True
        return out

    def decks(self, only=None):
        """The floor boxes of the runway and the link road, down to the lowest underside drawn beneath each."""
        import object_colliders as OC
        deepened = 0
        for k in self.names:
            if is_track(k) or k in PLATFORMS or (only and not any(k.startswith(o) for o in only)):
                continue
            parts = F.triangles(k)
            V = np.vstack([v for _, v, _ in parts])
            off = np.cumsum([0] + [len(v) for _, v, _ in parts])
            T = np.vstack([t + o for (_, _, t), o in zip(parts, off)])
            n = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
            down = n[:, 0] < -0.7 * np.linalg.norm(n, axis=1)
            if not down.any():
                continue
            P = np.vstack([OC.thin(pts, 0.5) for pts in OC.sample(V, T[down], 0.5)])
            W = P @ self.fr.R[k].T + self.fr.t[k]
            up = self.fr.R[k][:, 0]
            n0, most = deepened, 0.0
            for b in self.boxes:
                if b.home != k or b.kind == "structure":
                    continue
                i, upright = b.up_axis(up)
                if upright < 0.9:
                    continue
                L = (W - b.c) @ b.A
                sgn = 1.0 if b.A[:, i] @ up > 0 else -1.0
                ia, ib = [j for j in range(3) if j != i]
                depth = b.h[i] - L[:, i] * sgn                     # under the box's top
                m = (np.abs(L[:, ia]) <= b.h[ia]) & (np.abs(L[:, ib]) <= b.h[ib]) & (depth > 2 * b.h[i] + 0.05) & (depth < DECK)
                if not m.any():
                    continue
                # Plan cell by plan cell the lowest underside, and of those the middle one: the soffit most of the
                # box stands over. The first version took the lowest of all, which is a pier cap's: the runway's
                # boxes came out 9.7 m deep under a deck drawn 3.4 m deep, hanging 6 m under it between the piers.
                # The owner, 2026-12-05: "the bridge floor sections are a bit too tall, it's better to have too
                # little collision than too much generally speaking."
                ca = np.floor((L[m, ia] + b.h[ia]) / 0.5).astype(np.int64)
                cb = np.floor((L[m, ib] + b.h[ib]) / 0.5).astype(np.int64)
                key = ca * 100003 + cb
                order = np.argsort(key, kind="stable")
                first = np.r_[True, key[order][1:] != key[order][:-1]]
                lowest = np.maximum.reduceat(depth[m][order], np.flatnonzero(first))
                more = float(np.median(lowest)) + 0.05 - 2 * b.h[i]
                if more <= 0.05:
                    continue
                b.c = b.c - b.A[:, i] * sgn * more / 2
                b.h[i] += more / 2
                deepened += 1
                most = max(most, 2 * b.h[i])
            if deepened > n0:
                self.say(f"{k}: {deepened - n0} floor boxes made as deep as the girders under them, the deepest {most:.1f} m")
        return deepened

    def objects(self, only=None):
        import object_colliders as OC
        from scipy.sparse import coo_matrix
        from scipy.sparse.csgraph import connected_components
        from scipy.spatial import cKDTree
        have = list(self.boxes)
        track = [b for b in have if is_track(b.home)]
        path = self.sled_path()
        tree = cKDTree(path) if len(path) else None
        made = 0
        for k in self.names:
            if only and not any(k.startswith(o) for o in only):
                continue
            parts = F.triangles(k)
            V = np.vstack([v for _, v, _ in parts])
            off = np.cumsum([0] + [len(v) for _, v, _ in parts])
            T = np.vstack([t + o for (_, _, t), o in zip(parts, off)])
            if not len(T):
                continue
            light = np.concatenate([np.full(len(t), m in LATTICE or m.startswith(LATTICE_STEMS)) for m, _, t in parts])
            R, t0 = self.fr.R[k], self.fr.t[k]
            W = V[T].mean(axis=1) @ R.T + t0                      # each triangle's middle
            keep = ~self.within(W, have, OBJ_TOL)
            under = np.zeros(len(T), bool)
            if tree is not None and keep.any():
                idx = np.flatnonzero(keep)
                _, near = tree.query(W[idx])
                q = path[near]
                up = q / np.linalg.norm(q, axis=1)[:, None]
                d = W[idx] - q
                dz = np.einsum("ij,ij->i", d, up)
                plan = np.sqrt(np.maximum(np.einsum("ij,ij->i", d, d) - dz * dz, 0.0))
                under[idx] = (plan < PATH_CLEAR) & (dz < -UNDER)
                keep[idx[(plan < PATH_CLEAR) & (dz >= -UNDER)]] = False
            if track and keep.any():
                idx = np.flatnonzero(keep & ~under)
                keep[idx[self.within(W[idx], track, TRACK_CLEAR)]] = False
            if not keep.any():
                continue
            got = []

            def points(Tk):
                corners = V[np.unique(Tk)]
                rest = [OC.thin(pts) for pts in OC.sample(V, Tk)]
                return np.vstack([corners, OC.thin(np.vstack(rest))])     # every corner, and one point a cell of the rest

            # Solid things, each part of the mesh on its own: a column, a footing, a length of parapet, a wall.
            count = 0
            Ts = T[keep & ~light]
            if len(Ts):
                _, inv = np.unique(np.round(V * 1000).astype(np.int64), axis=0, return_inverse=True)
                inv = inv.ravel()
                Tw = inv[Ts]
                e = np.vstack([Tw[:, [0, 1]], Tw[:, [1, 2]]])
                n = int(inv.max()) + 1
                _, lab = connected_components(coo_matrix((np.ones(len(e), bool), (e[:, 0], e[:, 1])), shape=(n, n)), directed=False)
                tl = lab[Tw[:, 0]]
                order = np.argsort(tl, kind="stable")
                cuts = np.flatnonzero(np.r_[True, tl[order][1:] != tl[order][:-1], True])
                for a0, a1 in zip(cuts[:-1], cuts[1:]):
                    Tc = Ts[order[a0:a1]]
                    if np.ptp(V[np.unique(Tc)], axis=0).max() >= OC.SMALL:
                        got += OC.fit(points(Tc))
                        count += 1
            # Thin steel, by what stands together: a handrail's posts and rails, a truss's members, a lamp. Not what
            # the boxes just made hold already: a downpipe on a column is the column.
            sel = np.flatnonzero(keep & light)
            if len(sel) and got:
                mine = [Box(c3 @ R.T + t0, R @ A, h) for c3, A, h in got]
                sel = sel[~self.within(W[sel], mine, OBJ_TOL)]
            if len(sel):
                P = points(T[sel])
                lab, groups = OC.clusters(P)
                order = np.argsort(lab, kind="stable")
                ends = np.r_[0, np.cumsum(np.bincount(lab, minlength=groups))]
                for c in range(groups):
                    got += OC.fit(P[order[ends[c]:ends[c + 1]]])
                count += groups
            n1 = len(got)
            got = OC.merge(got)
            for c3, A, h in got:
                self.boxes.append(Box(c3 @ R.T + t0, R @ A, h, (), k, "object"))
            made += len(got)
            self.say(f"{k}: {count} objects had no shape; {n1} boxes, {len(got)} once those in a line are joined")
        self.say(f"objects: {made} boxes added")
        self.tidy()
        return made

    def tidy(self):
        """Two rules the objects' boxes are held to once they are all made. The first full run broke both.

        No box of theirs holds a point of the sled's corridor (36 m wide, 4 to 18 m over the path): a box round a
        truss 30 m long reached up into it. Such a box is taken out.

        None stands over open pavement, which is pavement more than 1 m from anything drawn above it. The link road
        runs on walled fill in places, and the box round the fill stood up to 2.4 m over the road for 100 m: a wall
        nobody can see. An upright box is lowered until it is under the pavement it covers; one that is not upright,
        or that has under half a metre left, is taken out."""
        from scipy import ndimage
        from scipy.spatial import cKDTree
        mine = [b for b in self.boxes if b.kind == "object"]
        drop = set()
        path = self.sled_path()
        if len(path) >= 2:
            d = np.gradient(path, axis=0)
            d /= np.linalg.norm(d, axis=1, keepdims=True)
            up = path / np.linalg.norm(path, axis=1, keepdims=True)
            left = np.cross(up, d)
            left /= np.linalg.norm(left, axis=1, keepdims=True)
            P = np.vstack([path + left * a + up * b for a in np.arange(-CORRIDOR_HALF, CORRIDOR_HALF + 0.1, 3.0)
                           for b in np.arange(CORRIDOR_UP[0] - 1.0, CORRIDOR_UP[1] + 0.1, 1.75)])
            tree = cKDTree(P)
            for b in mine:
                idx = tree.query_ball_point(b.c, float(np.linalg.norm(b.h)))
                if idx and (np.abs((P[idx] - b.c) @ b.A) <= b.h).all(axis=1).any():
                    drop.add(id(b))
        in_way = len(drop)
        lowered = 0
        homes = {}
        for b in mine:
            if id(b) not in drop:
                homes.setdefault(b.home, []).append(b)
        for k, bs in homes.items():
            p = self.piece(k)
            G = p.ground
            have = np.isfinite(G)
            if not have.any():
                continue
            stands = np.isfinite(p.anyt) & (~have | (p.anyt - G > 0.3))
            far = have & (ndimage.distance_transform_edt(~stands) * p.step > 1.0 if stands.any() else True)
            up = self.fr.R[k][:, 0]
            lowest = float(np.nanmin(G))
            for b in bs:
                c, A, h = p.local(b)
                if c[2] + np.abs(A[2]) @ h < lowest + 0.3:
                    continue                                      # wholly under every pavement of the piece
                C = p.collision([b])
                bad = far & np.isfinite(C) & (C - G > 0.3)
                if bad.sum() * p.step ** 2 <= 2.0:
                    continue
                i, upright = b.up_axis(up)
                sgn = 1.0 if b.A[:, i] @ up > 0 else -1.0
                cut = float((C - G)[bad].max()) + 0.05            # how far the top must come down
                if upright < 0.95 or 2 * b.h[i] - cut < 0.5:
                    drop.add(id(b))
                    continue
                b.c = b.c - b.A[:, i] * sgn * cut / 2
                b.h[i] -= cut / 2
                lowered += 1
        self.boxes = [b for b in self.boxes if id(b) not in drop]
        self.say(f"objects: {in_way} boxes taken out of the sled's corridor; {lowered} lowered under the pavement they stood over "
                 f"and {len(drop) - in_way} taken out for it")

    # ------------------------------------------------------------ 5. who carries what
    def share(self):
        ks = [k for k in self.names]
        anchors = np.array([self.fr.t[k] for k in ks])
        added = 0
        for b in self.boxes:
            up = b.c / np.linalg.norm(b.c)
            i, _ = b.up_axis(up)
            ia, ib = [j for j in range(3) if j != i]
            sgn = 1.0 if b.A[:, i] @ up > 0 else -1.0
            na, nb = max(2, int(2 * b.h[ia] / 8) + 2), max(2, int(2 * b.h[ib] / 8) + 2)
            s, t = np.meshgrid(np.linspace(-b.h[ia], b.h[ia], na), np.linspace(-b.h[ib], b.h[ib], nb))
            W = b.c + np.outer(s.ravel(), b.A[:, ia]) + np.outer(t.ravel(), b.A[:, ib]) + b.A[:, i] * sgn * b.h[i]
            D = np.linalg.norm(W[:, None, :] - anchors[None, :, :], axis=2)
            need = ((D <= D.min(axis=1, keepdims=True) + NEAR) & (D <= REACH + NEAR / 2)).any(axis=0)
            want = {ks[j] for j in np.flatnonzero(need)}
            if not b.owners and not want:
                want = {b.home}
            added += len(want - b.owners)
            b.owners |= want
        self.say(f"{added} copies of boxes given to neighbouring pieces, so a craft meets them whichever anchor is nearest")
        return added

    # ------------------------------------------------------------ out
    def write(self, path=F.XML):
        new = {k: [] for k in self.before if not k.startswith(SKIP) and k in self.st}
        for b in self.boxes:
            A = b.A if np.linalg.det(b.A) > 0 else b.A * np.array([1.0, 1.0, -1.0])
            for k in b.owners:
                if k in new:
                    Ak = self.fr.R[k].T @ A
                    new[k].append((self.fr.to_piece(k, b.c), F.euler_of(Ak), 2 * b.h, STEMS.get(b.kind, "Box")))
        new = {k: v for k, v in new.items() if v or self.before.get(k)}
        F.write_boxes(new, self.text, path)
        return sum(len(v) for v in new.values())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--report-only", action="store_true", help="work everything out, write nothing")
    ap.add_argument("--no-structures", action="store_true", help="leave buildings without shapes")
    ap.add_argument("--again", action="store_true", help="fit a file this tool has fitted before (it adds a few tiles each time)")
    ap.add_argument("--no-objects", action="store_true", help="leave posts, rails, piers and the like without shapes")
    ap.add_argument("--objects", action="store_true", help="only add the objects' boxes, to a file fitted before that pass existed")
    ap.add_argument("--tidy", action="store_true", help="only hold the objects' boxes in a fitted file to their two rules again")
    ap.add_argument("--only", default="", help="with --objects: only pieces whose names start so (comma separated), to try the pass out")
    ap.add_argument("--xml", default=F.XML, help="read this assets file instead of the mod's own")
    ap.add_argument("--out", default=None, help="write the assets file here instead of over the one read")
    a = ap.parse_args()
    if not os.path.exists(a.xml):
        raise SystemExit("fit_colliders: no " + a.xml)
    f = Facility(a.xml)
    if "<ConvexHull" in f.text and not a.report_only:
        raise SystemExit("fit_colliders: this file holds convex hulls (tools/hull_colliders.py). Writing it again would drop them, "
                         "and the boxes they replaced are gone. Start from a fresh make_ksa_mod.py, or from the file before the hulls.")
    n0 = sum(len(v) for v in f.before.values())
    f.say(f"{len(f.boxes)} different boxes in {len(f.names)} pieces ({n0} with the copies)")
    if a.tidy:
        f.tidy()
    elif a.objects:
        if any(b.kind == "object" for b in f.boxes):
            f.say("this file has the objects' boxes already; nothing to do")
            return
        if not any(b.kind in STEMS for b in f.boxes):
            raise SystemExit("fit_colliders: --objects is for a file this tool has fitted; run it without")
        f.decks(a.only.split(",") if a.only else None)
        f.objects(a.only.split(",") if a.only else None)
    else:
        if any(b.kind in STEMS for b in f.boxes) and not a.again:
            f.say("this file is fitted already (it holds boxes with this tool's keys: " + ", ".join(STEMS.values()) + "); nothing to do")
            return
        f.deepen()
        f.refit()
        if not a.no_structures:
            f.structures()              # before cover(): a flat roof is ground too, and cover() lays tiles where a building's box is short of it
        f.cover()
        f.boxes = merge(f.fr, f.boxes)
        if not a.no_objects:
            f.decks()
            f.objects()                 # last: whatever the passes above have given a shape is left alone
    f.share()
    kinds = {}
    for b in f.boxes:
        kinds[b.kind] = kinds.get(b.kind, 0) + 1
    if a.report_only:
        f.say(f"nothing written. {len(f.boxes)} different boxes: {kinds}")
        return
    n1 = f.write(a.out or a.xml)
    f.say(f"written: {len(f.boxes)} different boxes ({kinds}), {n1} with the copies (was {n0})")


if __name__ == "__main__":
    main()
