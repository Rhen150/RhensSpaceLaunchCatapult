"""
Opens the mouth of the apron taxiway on the runway: the parapet out of it, and the taxiway's end
brought to the runway's edge.

    python tools/open_taxiway_mouth.py

Two faults, both in the exported meshes, both mended here in src/LaunchCatapult/Meshes/ (and in
blender/airfield.py for a fresh export). Owner, 2026-12-04: "there's some walls that stop the player
from rolling off the runway into the hangar ... can you make it so the road is seamless between them?"

1. The parapet. Where the runway stands on columns its two edges carry a 1.1 m concrete parapet
   (airfield.py, deck_bay). The taxiway leaves the runway on such a stretch, and the parapet ran
   straight across it. It had no collision shape, so it only looked shut. Every triangle of the
   parapet (LC_Airfield_Runway_NN, material M_ConcreteFooting, 39.3 to 40.2 m from the centre line on
   the apron's side) is clipped to the outside of the mouth and the two cut ends are capped. The
   mouth is the taxiway's drawn width at the runway's edge, 35 m to each side of its centre line
   (TAXI_HALF + 20 in airfield.py), and the kerb's 0.3 m.

2. The step behind it. The taxiway's end was drawn level, at the height of the runway's edge on the
   taxiway's centre line. But the runway climbs along its length, 1.5 % here, so across a mouth 70 m
   wide its edge is 0.5 m lower at one end and 0.5 m higher at the other: a step, hidden until the
   parapet went. (The link road had the same fault at its own mouth; blender/road.py, zat.) Every
   vertex of the apron's mesh within BLEND of the runway's edge is moved up or down by the step at
   its place along the runway, all of it at the edge and none of it BLEND away. drop() is that
   movement; tools/make_ksa_lights.py moves the taxiway's lights by it too.

Safe to run twice: the second run finds no parapet inside the mouth and no step at the edge.
tools/fit_colliders.py, run after this, lays the taxiway's collision boxes on the new surface.
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import facility as F  # noqa: E402

MOUTH_HALF = 35.3           # taxiway half width at the runway edge, with its kerb (airfield.py: TAXI_HALF + 20.0, kerb 0.3)
TAXI_U, FIRST_MIDDLE_U, PIECE = -1320.0, -1950.0, 300.0     # the taxiway's station, the first piece's anchor and the
                                                            # pieces' spacing along the runway (Runway.cs has the same three)
EDGE = (39.3, 40.2)         # the parapet stands 39.5 to 40 m from the centre line (FORM - 0.5 .. FORM)
MATERIAL = "M_ConcreteFooting"
FORM = 40.0                 # the runway's formation edge, where the taxiway starts (airfield.py)
BLEND = 45.0                # the taxiway's flare, from the runway's edge: the step is taken out over this length
GROUND = ("M_Apron", "M_RunwayAsphalt", "M_Concrete", "M_ArrestorBed")


def clip(poly, f, keep_low, limit):
    """Sutherland-Hodgman against one plane: the part of the polygon (rows: every attribute of a corner) where
    f(row) <= limit (keep_low) or >= limit."""
    out = []
    for a, b in zip(poly, poly[1:] + poly[:1]):
        fa, fb = f(a) - limit, f(b) - limit
        ina, inb = (fa <= 0) if keep_low else (fa >= 0), (fb <= 0) if keep_low else (fb >= 0)
        if ina:
            out.append(a)
        if ina != inb:
            out.append(a + (b - a) * (fa / (fa - fb)))
    return out


class Mouth:
    """The taxiway's mouth in the frame of any piece: where a point is along the runway from the taxiway's centre
    line (u) and out from the runway's centre line towards the apron (v)."""

    def __init__(self, st=None):
        self.st = st = st if st is not None else F.sites()
        self.runway = sorted(k for k in st if k.startswith("LC_Airfield_Runway_"))
        self.ok = len(self.runway) >= 2 and "LC_Airfield_Apron" in st
        if not self.ok:
            return
        self.fr = fr = F.Frame(st)
        # The taxiway's centre on the runway's line, in the planet frame. The pieces' anchors stand PIECE apart on
        # the drawing and a little less in the game (the export's horizontal_scale), so the distance is taken in pieces.
        self.first, self.last = fr.t[self.runway[0]], fr.t[self.runway[-1]]
        self.centre = self.first + (self.last - self.first) * ((TAXI_U - FIRST_MIDDLE_U) / PIECE / (len(self.runway) - 1))
        self._edge = None

    def axes(self, piece):
        """In this piece's frame (x up, y east, z north): the runway's direction and its left normal in plan, the
        taxiway's centre on the runway's line, and which side of the line the apron is on."""
        fr = self.fr
        a, b = fr.to_piece(piece, self.first), fr.to_piece(piece, self.last)
        d = (b - a)[1:] / np.linalg.norm((b - a)[1:])
        n = np.array([-d[1], d[0]])
        c = fr.to_piece(piece, self.centre)[1:]
        side = 1.0 if (fr.to_piece(piece, fr.t["LC_Airfield_Apron"])[1:] - c) @ n > 0 else -1.0
        return d, n, c, side

    def uv(self, piece, P):
        d, n, c, side = self.axes(piece)
        return (P[:, 1:3] - c) @ d, side * ((P[:, 1:3] - c) @ n)

    def ground(self, piece, u, v):
        """The height (the piece's own x) of the piece's drawn pavement at these places, nan where it has none."""
        d, n, c, side = self.axes(piece)
        s = F.surfaces(piece)
        pts = c + np.outer(u, d) + np.outer(side * v, n)
        i = np.rint((pts[:, 0] - float(s["x0"])) / float(s["step"])).astype(int)
        j = np.rint((pts[:, 1] - float(s["y0"])) / float(s["step"])).astype(int)
        ok = (i >= 0) & (i < s["flat"].shape[1]) & (j >= 0) & (j < s["flat"].shape[0])
        z = np.full(len(u), np.nan)
        tag = s["ftag"][j[ok], i[ok]]
        good = np.isin(s["names"][np.maximum(tag, 0)], GROUND) & (tag >= 0)
        z[ok] = np.where(good, s["flat"][j[ok], i[ok]], np.nan)
        return z

    def edge(self):
        """The runway's surface at its formation edge, as heights above the taxiway's centre line there: (u, rise).
        Read from the runway's drawn pavement 1 and 2 m inside the edge (the parapet stands on the last half
        metre) and carried on to the edge along the crossfall."""
        if self._edge is None:
            u = np.arange(-MOUTH_HALF - 3.0, MOUTH_HALF + 3.01, 0.5)
            z = np.full(len(u), np.nan)
            for piece in self.runway:
                if not os.path.exists(os.path.join(F.MESHES, piece + ".glb")):
                    continue
                if np.linalg.norm(self.fr.t[piece] - self.centre) > PIECE / 2 + MOUTH_HALF + 60.0:
                    continue                                            # too far along the runway to reach the mouth
                M, o = self.fr.between(piece, "LC_Airfield_Apron")          # heights are compared in the apron's frame
                d, n, c, side = self.axes(piece)
                z1, z2 = self.ground(piece, u, np.full(len(u), FORM - 1.0)), self.ground(piece, u, np.full(len(u), FORM - 2.0))
                at = np.column_stack([2 * z1 - z2, c[0] + u * d[0] + side * FORM * n[0], c[1] + u * d[1] + side * FORM * n[1]])
                up = (at @ M.T + o)[:, 0]
                z = np.where(np.isnan(z), up, z)
            ok = np.isfinite(z)
            if ok.sum() < 10:
                raise SystemExit("open_taxiway_mouth: the runway's pavement was not found beside the taxiway")
            z = np.interp(u, u[ok], z[ok])
            self._edge = (u, z - np.interp(0.0, u, z), float(np.interp(0.0, u, z)))
        return self._edge

    def drop(self, piece, P):
        """How far to move points of the apron's piece up (its x) so the taxiway's end follows the runway's edge."""
        u, v = self.uv(piece, P)
        eu, rise, _ = self.edge()
        w = np.clip(1.0 - (v - FORM) / BLEND, 0.0, 1.0)
        zone = (np.abs(u) <= MOUTH_HALF + 2.0) & (v >= FORM - 0.3) & (v <= FORM + BLEND)
        return np.where(zone, np.interp(u, eu, rise) * w, 0.0)


def bring_to_edge(m):
    """Fault 2: the taxiway's end brought to the runway's edge. Returns the largest step found."""
    piece = "LC_Airfield_Apron"
    path = os.path.join(F.MESHES, piece + ".glb")
    if not os.path.exists(path):
        return 0.0
    eu, rise, e0 = m.edge()
    inner = np.abs(eu) <= MOUTH_HALF - 5.0
    now = m.ground(piece, eu, np.full(len(eu), FORM + 0.75))               # the taxiway, just off the runway
    step = np.nanmax(np.abs(now - (e0 + rise))[inner])
    if not step > 0.04:
        return 0.0
    g = F.Glb(path)
    for name, prim in g.meshes():
        i = prim["attributes"]["POSITION"]
        V = g.get(i).astype(np.float64)
        dz = m.drop(piece, V)
        if np.any(dz != 0.0):
            V[:, 0] += dz
            g.put(i, V.astype(np.float32))
    g.save()
    return float(step)


def main():
    m = Mouth()
    if not m.ok:
        print("open_taxiway_mouth: no runway or apron in this build, nothing to do")
        return
    st, fr, runway = m.st, m.fr, m.runway
    done = 0
    for piece in runway:
        if not os.path.exists(os.path.join(F.MESHES, piece + ".glb")):
            continue
        d, n, c, side = m.axes(piece)
        g = F.Glb(os.path.join(F.MESHES, piece + ".glb"))
        for name, prim in g.meshes():
            if not name.endswith("__" + MATERIAL):
                continue
            att = prim["attributes"]
            keys = [k for k in ("POSITION", "NORMAL", "TEXCOORD_0") if k in att]
            cols = [g.get(att[k]).astype(np.float64) for k in keys]
            V = np.concatenate(cols, axis=1)                       # one row per vertex: position, normal, uv
            tri = g.get(prim["indices"]).reshape(-1, 3).astype(np.int64)
            u = (V[:, 1:3] - c) @ d
            v = side * ((V[:, 1:3] - c) @ n)
            edge = (v > EDGE[0]) & (v < EDGE[1])
            para = edge[tri].all(axis=1)
            inside = para & (np.abs(u[tri]) < MOUTH_HALF - 0.01).any(axis=1)
            if not inside.any():
                continue

            def along(row):
                return (row[1:3] - c) @ d
            rows, cut = [], {-1: [], 1: []}
            for t in tri[inside]:
                poly = [V[i] for i in t]
                for sign in (-1, 1):                                # the part before the mouth, the part after it
                    part = clip(poly, along, sign < 0, sign * MOUTH_HALF)
                    if len(part) >= 3:
                        cut[sign] += [p for p in part if abs(along(p) - sign * MOUTH_HALF) < 1e-6]
                        for i in range(1, len(part) - 1):
                            rows += [part[0], part[i], part[i + 1]]
            # A cap on each cut end, facing into the mouth: the parapet's own section there.
            nu = V.shape[1]
            for sign, pts in cut.items():
                if len(pts) < 3:
                    continue
                pts = np.array(pts)
                vv = side * ((pts[:, 1:3] - c) @ n)
                lo, hi, bot, top = vv.min(), vv.max(), pts[:, 0].min(), pts[:, 0].max()
                if hi - lo < 0.05 or top - bot < 0.05:
                    continue
                normal = -sign * d                                  # towards the middle of the mouth
                corners = []
                for vq, xq in ((lo, bot), (hi, bot), (hi, top), (lo, top)):
                    row = np.zeros(nu)
                    row[0] = xq
                    row[1:3] = c + d * (sign * MOUTH_HALF) + n * (side * vq)
                    if "NORMAL" in keys:
                        row[3:6] = (0.0, normal[0], normal[1])
                    if "TEXCOORD_0" in keys:
                        row[-2:] = (vq - lo, top - xq)              # one texture tile is a few metres: the cap is half a metre
                    corners.append(row)
                quad = [corners[0], corners[1], corners[2], corners[0], corners[2], corners[3]]
                p0, p1, p2 = (q[:3] for q in quad[:3])
                if np.cross(p1 - p0, p2 - p0) @ np.array([0.0, normal[0], normal[1]]) < 0:
                    quad = [corners[0], corners[2], corners[1], corners[0], corners[3], corners[2]]
                rows += quad
            keep = tri[~inside]
            new = np.array(rows) if rows else np.zeros((0, nu))
            V2 = np.concatenate([V, new])
            idx = np.concatenate([keep.ravel(), len(V) + np.arange(len(new))])
            at = 0
            for k, col in zip(keys, cols):
                w = col.shape[1]
                g.put(att[k], V2[:, at:at + w].astype(np.float32))
                at += w
            g.put(prim["indices"], idx)
            g.save()
            done += int(inside.sum())
            print(f"open_taxiway_mouth: {piece}: {int(inside.sum())} parapet triangles cut at the taxiway, {len(new) // 3} put back outside it")
    if not done:
        print("open_taxiway_mouth: the parapet is already out of the taxiway's mouth")
    step = bring_to_edge(m)
    print(f"open_taxiway_mouth: the taxiway's end stood up to {step:.2f} m off the runway's edge; brought to it over {BLEND:.0f} m"
          if step else "open_taxiway_mouth: the taxiway's end is already on the runway's edge")


if __name__ == "__main__":
    main()
