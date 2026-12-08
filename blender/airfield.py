"""
Airfield modules for the LaunchCatapult concept, built by blender/build_concept.py (it imports this
file and calls build()). The layout comes from tools/airfield_fit.py
(data/sites/airfield_<site>.json): a runway sited on the real terrain so that it needs no cutting.

Same rules as the track:
  - The heightmap is never lowered. Pavement is at or above natural ground everywhere. Up to 15 m of
    fill is a concrete-faced embankment with 1:1 faces; deeper than that the runway is a deck on
    columns (Funchal, Madeira, carries its runway on 3 m columns up to about 60 m tall).
  - Open-facility rule: nothing tall inside the strip (150 m either side of the centreline). The
    buildings stand on the far side of the apron. The runway is 60 m wide for odd aircraft.
  - Five phases per module (docs/MODULE_PHASES.md): fit, surface, structure, fittings, game-ready.

Frame: everything here is modelled in the airfield frame, u along the runway (towards the heading
in the fit file), v to its left, z as in the main script (metres above the track underside at the
station). Objects are placed with the airfield origin and yaw, so mesh data stays in that frame.
"""
import json
import math
import os
from types import SimpleNamespace

import numpy as np

import bpy
from mathutils import Matrix, Vector

RWY_HALF = 30.0         # 60 m runway
SHOULDER = 37.5         # paved shoulder edge
FORM = 40.0             # formation edge (kerb)
CROWN = 0.015           # transverse fall from the centreline
PAVE = 0.4
DECK_BOT = 3.6          # deck underside below the centreline level
EMB_MAX = 15.0          # fill deeper than this becomes a deck on columns
SEG_BAYS = 10           # 300 m export segments (KSA collides a craft only within 300 m of a landmark)
EMAS = 90.0             # arrestor bed at each end, inside the paved length
TURN_PAD = (150.0, 85.0)    # length along the runway, outer edge from the centreline
APRON_NEAR = 190.0
APRON_SIZE = (420.0, 220.0)
TAXI_HALF = 15.0
TAXI_FLARE = (20.0, 45.0)   # the taxiway is this much wider (each side) at the runway's edge, narrowing over this length
TAXI_MOUTH = TAXI_HALF + TAXI_FLARE[0] + 0.3    # half the gap in the runway's parapet or kerb: the flare and its kerb
COLLIDER_REACH = 250.0

TDZ_GAUGE = 9.0         # half the 18 m between the inner sides of the aiming point and touchdown zone markings
AIM = 400.0             # aiming point marking and approach-slope lights, from the threshold (ICAO Table 5-1)
HOLD = 120.0            # runway-holding position on the taxiway, from the runway centreline: 90 m for a code 4
                        # precision runway plus 1 m per 100 m of elevation above 700 m (ICAO Table 3-2, note)

SEG7 = {"-": "g", "0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd",
        "6": "afgedc", "7": "abc", "8": "abcdefg", "9": "abcdfg"}


class Airfield:
    def __init__(self, g, asm, meshes):
        self.B = B = SimpleNamespace(**g)
        self.asm, self.meshes = asm, meshes
        T = B.SITE_T
        root = os.path.normpath(os.path.join(B.HERE, ".."))
        self.fit = r = json.load(open(os.path.join(root, "data", "sites", f"airfield_{B.SITE_KEY}.json")))[B.SITE_KEY][0]
        h = math.radians(r["heading_deg"])
        de, dn = r["centre_e"] - T.sx, r["centre_n"] - T.sy
        self.Xc, self.Yc = de * T.ex + dn * T.ey, -de * T.ey + dn * T.ex
        self.uX = math.sin(h) * T.ex + math.cos(h) * T.ey
        self.uY = -math.sin(h) * T.ey + math.cos(h) * T.ex
        self.yaw = math.atan2(self.uY, self.uX)
        self.L = float(r["length_m"])
        self.s = np.array(r["s"], float)
        self.z = np.array(r["z"], float) - T.z0
        self.nb = len(self.s) - 1
        self.nseg = int(math.ceil(self.nb / SEG_BAYS))
        ap = r["apron"]
        self.sd = float(ap["side"])
        self.uc = float(ap["u_centre"])
        self.alevel = float(ap["level_elev_m"]) - T.z0
        self.form, self.crown = FORM, CROWN        # for build_concept.write_layout (tools/road_fit.py)
        self.Mroot = Matrix.Translation((self.Xc, self.Yc, 0.0)) @ Matrix.Rotation(self.yaw, 4, "Z")
        self.coll = B.coll("Airfield", asm.root)
        self.c_rwy = B.coll("Airfield_Runway", self.coll)
        self.c_apron = B.coll("Airfield_Apron", self.coll)
        self.mbs = [B.MB() for _ in range(self.nseg)]
        self._sec = {}
        self._papi = {}
        self.cols = []          # (world matrix, local centre, half size, role, anchor-frame u, v)
        self.stats = {}
        self.thr_a, self.thr_b = -self.L / 2 + EMAS, self.L / 2 - EMAS
        hd = r["heading_deg"]
        na = int(hd / 10.0 + 0.5) % 36 or 36
        nb_ = (na + 18 - 1) % 36 + 1
        self.des_a, self.des_b = f"{na:02d}", f"{nb_:02d}"
        self.make_materials()

    # ------------------------------------------------------------ helpers
    def make_materials(self):
        B = self.B
        B.MAT.update(
            runway=B.tex_material("M_RunwayAsphalt", "Asphalt012", 5.0, gain=0.7),
            emas=B.tex_material("M_ArrestorBed", "Concrete034", 2.0, gain=1.2),
            paint_white=B.material("M_PaintWhite", (0.86, 0.86, 0.83), 0.6),
            paint_yellow=B.material("M_PaintYellow", (0.85, 0.62, 0.04), 0.6),
            light_green=B.material("M_LightGreen", (0.05, 0.8, 0.2), 0.4, emission=(0.05, 1.0, 0.25)),
            light_yellow=B.material("M_LightYellow", (0.9, 0.7, 0.05), 0.4, emission=(1.0, 0.75, 0.05)),
            sign_red=B.material("M_SignRed", (0.6, 0.04, 0.03), 0.5),
            light_blue=B.material("M_LightBlue", (0.05, 0.15, 0.9), 0.4, emission=(0.05, 0.2, 1.0)),
            avi_orange=B.material("M_AviationOrange", (0.9, 0.33, 0.04), 0.5),
        )
        # runway guard lights: two yellow lamps flashing in turn, once a second
        self.flash_material("wigwag_a", "M_GuardLightA", 1.0, 0.0, 0.5, (1.0, 0.75, 0.05))
        self.flash_material("wigwag_b", "M_GuardLightB", 1.0, 0.5, 0.5, (1.0, 0.75, 0.05))
        self.aids = dict(papi=[], flashers=[], threshold_flashers=[])

    def g(self, u, v):
        u, v = np.asarray(u, float), np.asarray(v, float)
        return self.B.SITE_T.natural(self.Xc + u * self.uX - v * self.uY, self.Yc + u * self.uY + v * self.uX)

    def g1(self, u, v):
        return float(self.g(np.array([u]), np.array([v]))[0])

    def zc(self, u):
        return float(np.interp(u, self.s, self.z))

    def zs(self, u, v):
        return self.zc(u) - CROWN * min(abs(v), FORM)

    def W(self, u, v, z):
        return (self.Xc + u * self.uX - v * self.uY, self.Yc + u * self.uY + v * self.uX, z)

    def seg_of(self, u):
        return min(self.nseg - 1, max(0, int((u + self.L / 2) // (SEG_BAYS * 30.0))))

    def mb_at(self, u):
        return self.mbs[self.seg_of(u)]

    def count(self, k, n=1):
        self.stats[k] = self.stats.get(k, 0) + n

    def strip(self, mb, u0, u1, v0, v1, top_off, bot, mat):
        """Hexahedron whose top follows the pavement surface plus top_off. bot is an offset from the
        surface, or a function of u giving an absolute height."""
        def zt(u, v):
            return self.zs(u, v) + top_off

        def zb(u, v):
            return bot(u) if callable(bot) else self.zs(u, v) + bot
        mb.hexa([(u0, v0, zb(u0, v0)), (u1, v0, zb(u1, v0)), (u1, v1, zb(u1, v1)), (u0, v1, zb(u0, v1)),
                 (u0, v0, zt(u0, v0)), (u1, v0, zt(u1, v0)), (u1, v1, zt(u1, v1)), (u0, v1, zt(u0, v1))], mat)

    def outside_mouth(self, u0, u1, v):
        """The parts of a bay's edge (u0 to u1, at v) that are not in the mouth of the apron taxiway. The runway's
        parapet and kerb stop there. They used to run straight across it: a wall between the runway and the hangars
        (owner, 2026-12-04). tools/open_taxiway_mouth.py makes the same cut in an export already written."""
        if v * self.sd <= 0:
            return [(u0, u1)]
        a, b = self.uc - TAXI_MOUTH, self.uc + TAXI_MOUTH
        return [(x0, x1) for x0, x1 in ((u0, min(u1, a)), (max(u0, b), u1)) if x1 - x0 > 0.01]

    def mark(self, u0, u1, v0, v1, mat="paint_white"):
        """Painted marking on the runway surface, split at stations and the crown so it lies flat."""
        if u0 > u1:
            u0, u1 = u1, u0
        if v0 > v1:
            v0, v1 = v1, v0
        us = [u0] + [float(x) for x in self.s if u0 + 0.01 < x < u1 - 0.01] + [u1]
        vs = [v0] + ([0.0] if v0 < -0.01 and v1 > 0.01 else []) + [v1]
        for ua, ub in zip(us, us[1:]):
            for va, vb in zip(vs, vs[1:]):
                self.strip(self.mb_at((ua + ub) / 2), ua, ub, va, vb, 0.03, 0.005, mat)

    def width(self, i):
        """Formation edges (v low, v high) of bay i; the turn pads widen it at both ends."""
        lo, hi = -FORM, FORM
        if i < int(TURN_PAD[0] / 30.0) or i >= self.nb - int(TURN_PAD[0] / 30.0):
            if self.sd > 0:
                hi = TURN_PAD[1]
            else:
                lo = -TURN_PAD[1]
        return lo, hi

    def toe(self, u, vedge, sgn, ze):
        d = 0.0
        while d < 90.0 and self.g1(u, vedge + sgn * d) < ze - d:
            d += 1.0
        return d

    def section(self, j, lo, hi):
        key = (j, lo, hi)
        if key not in self._sec:
            u = float(self.s[j])
            ze = self.zc(u) - CROWN * FORM
            dl, dr = self.toe(u, hi, 1.0, ze), self.toe(u, lo, -1.0, ze)
            vv = np.linspace(lo - dr, hi + dl, 15)
            zb = min(float(self.g(np.full(15, u), vv).min()), ze - max(dl, dr)) - 1.5 - self.B.BURY
            self._sec[key] = SimpleNamespace(u=u, ze=ze, dl=dl, dr=dr, zb=zb)
        return self._sec[key]

    # ------------------------------------------------------------ runway
    def classify(self):
        """Phase 1: each 30 m bay is an embankment or, where the fill is deep, a deck on columns."""
        fill = []
        for i in range(self.nb):
            lo, hi = self.width(i)
            uu = np.repeat(self.s[i:i + 2], 9)
            vv = np.tile(np.linspace(lo, hi, 9), 2)
            fill.append(float((np.repeat(self.z[i:i + 2], 9) - CROWN * FORM - self.g(uu, vv)).max()))
        kinds = ["deck" if f > EMB_MAX else "emb" for f in fill]
        i = 0
        while i < self.nb:          # an embankment shorter than three bays between two decks joins them
            if kinds[i] == "emb":
                j = i
                while j < self.nb and kinds[j] == "emb":
                    j += 1
                if 0 < i and j < self.nb and j - i < 3:
                    kinds[i:j] = ["deck"] * (j - i)
                i = j
            else:
                i += 1
        self.kinds, self.fill = kinds, fill
        self.count("runway embankment m", 30 * kinds.count("emb"))
        self.count("runway deck on columns m", 30 * kinds.count("deck"))
        self.count("runway deepest fill m", round(max(fill), 1))

    def pavement(self, mb, i, lo, hi):
        u0, u1 = float(self.s[i]), float(self.s[i + 1])
        um = (u0 + u1) / 2
        arrestor = um < self.thr_a or um > self.thr_b
        cand = (lo, hi, 0.0, -RWY_HALF, RWY_HALF, -SHOULDER, SHOULDER, -FORM, FORM)
        br = sorted({v for v in cand if lo - 1e-6 <= v <= hi + 1e-6})
        for va, vb in zip(br, br[1:]):
            vm = abs((va + vb) / 2)
            mat = ("emas" if arrestor else "runway") if vm < RWY_HALF else ("asphalt" if vm < SHOULDER or vm > FORM else "concrete")
            self.strip(mb, u0, u1, va, vb, 0.0, -PAVE, mat)
        return br

    def emb_bay(self, mb, i):
        lo, hi = self.width(i)
        a, b = self.section(i, lo, hi), self.section(i + 1, lo, hi)
        u0, u1 = a.u, b.u

        def zb(u):
            return a.zb + (b.zb - a.zb) * (u - u0) / (u1 - u0)
        br = self.pavement(mb, i, lo, hi)
        for va, vb in zip(br, br[1:]):
            self.strip(mb, u0, u1, va, vb, -PAVE, zb, "concrete")
        if a.dl > 0 or b.dl > 0:
            mb.hexa([(u0, hi, a.zb), (u1, hi, b.zb), (u1, hi + b.dl, b.zb), (u0, hi + a.dl, a.zb),
                     (u0, hi, a.ze), (u1, hi, b.ze), (u1, hi + b.dl, b.ze - b.dl), (u0, hi + a.dl, a.ze - a.dl)], "concrete")
        if a.dr > 0 or b.dr > 0:
            mb.hexa([(u0, lo - a.dr, a.zb), (u1, lo - b.dr, b.zb), (u1, lo, b.zb), (u0, lo, a.zb),
                     (u0, lo - a.dr, a.ze - a.dr), (u1, lo - b.dr, b.ze - b.dr), (u1, lo, b.ze), (u0, lo, a.ze)], "concrete")
        # phase 3: kerbs, a joint rib down each face at every station, a slot drain inside each kerb.
        # Where the link road (blender/road.py) leaves the formation edge the kerb and drain are left out.
        road = getattr(self.B, "ROAD", None)
        gap = road is not None and u0 < road["runway_gap_u"][1] and u1 > road["runway_gap_u"][0]
        open_hi, open_lo = gap and road["runway_gate"]["side"] > 0, gap and road["runway_gate"]["side"] < 0
        for va, vb, open_ in ((hi - 1.2, hi, open_hi), (lo, lo + 1.2, open_lo)):
            if not open_:
                for ua, ub in self.outside_mouth(u0, u1, va):
                    self.strip(mb, ua, ub, va, vb, 0.3, 0.0, "concrete_dark")
        for va, vb, open_ in ((hi - 1.9, hi - 1.3, open_hi), (lo + 1.3, lo + 1.9, open_lo)):
            if not open_:
                for ua, ub in self.outside_mouth(u0, u1, va):
                    self.strip(mb, ua, ub, va, vb, 0.012, 0.0, "grating")
        if a.dl > 3.0:
            mb.beam((u0, hi + 0.1, a.ze - 0.1), (u0, hi + a.dl, a.ze - a.dl), 0.6, 0.5, "concrete_dark")
        if a.dr > 3.0:
            mb.beam((u0, lo - 0.1, a.ze - 0.1), (u0, lo - a.dr, a.ze - a.dr), 0.6, 0.5, "concrete_dark")
        if self.B.FITTINGS and i % 4 == 2:      # phase 4: face drain outlets and inspection steps
            for edge, d, sg in ((hi, a.dl, 1.0), (lo, a.dr, -1.0)):
                if d > 4.0:
                    mb.cyl((u0 + 8.0, edge + sg * 2.0, a.ze - 2.0), (u0 + 8.0, edge + sg * 3.2, a.ze - 2.6), 0.2, "steel_light", seg=8)
                if d > 6.0 and i % 8 == 2:
                    for k in range(int(d / 0.6)):
                        t = k * 0.6
                        mb.box(u0 + 14.0, u0 + 15.2, min(edge + sg * t, edge + sg * (t + 0.6)), max(edge + sg * t, edge + sg * (t + 0.6)),
                               a.ze - t - 0.6, a.ze - t - 0.3, "concrete_dark")

    def deck_bay(self, mb, i):
        lo, hi = self.width(i)
        u0, u1 = float(self.s[i]), float(self.s[i + 1])
        br = self.pavement(mb, i, lo, hi)

        def zb(u):
            return self.zc(u) - DECK_BOT
        for va, vb in zip(br, br[1:]):
            self.strip(mb, u0 + 0.03, u1 - 0.03, va, vb, -PAVE, zb, "concrete")
        # phase 3: parapets, edge fascia, longitudinal webs under the slab
        for va, vb in ((hi - 0.5, hi), (lo, lo + 0.5)):
            for ua, ub in self.outside_mouth(u0, u1, va):
                self.strip(mb, ua, ub, va, vb, 1.1, 0.0, "concrete_dark")
        for vw in np.arange(lo + 8.0, hi - 7.9, 8.0):
            mb.hexa([(u0, vw - 0.5, self.zc(u0) - DECK_BOT - 1.4), (u1, vw - 0.5, self.zc(u1) - DECK_BOT - 1.4),
                     (u1, vw + 0.5, self.zc(u1) - DECK_BOT - 1.4), (u0, vw + 0.5, self.zc(u0) - DECK_BOT - 1.4),
                     (u0, vw - 0.5, self.zc(u0) - DECK_BOT), (u1, vw - 0.5, self.zc(u1) - DECK_BOT),
                     (u1, vw + 0.5, self.zc(u1) - DECK_BOT), (u0, vw + 0.5, self.zc(u0) - DECK_BOT)], "concrete")
        if self.B.FITTINGS:      # phase 4: inspection walkway slung under one edge
            vw = lo + 3.0
            z0, z1 = self.zc(u0) - DECK_BOT - 2.2, self.zc(u1) - DECK_BOT - 2.2
            mb.beam((u0, vw, z0), (u1, vw, z1), 1.2, 0.08, "grating")
            for off in (-0.6, 0.6):
                mb.beam((u0, vw + off, z0 + 1.0), (u1, vw + off, z1 + 1.0), 0.05, 0.05, "rail_yellow")
            for t in (0.25, 0.75):
                uu = u0 + (u1 - u0) * t
                zz = z0 + (z1 - z0) * t
                mb.beam((uu, vw, zz), (uu, vw, zz + 2.2), 0.08, 0.08, "steel_light")

    def pier_line(self, mb, j):
        lo, hi = self.width(min(j, self.nb - 1))
        if j > 0:
            lo2, hi2 = self.width(j - 1)
            lo, hi = min(lo, lo2), max(hi, hi2)
        u = float(self.s[j])
        top = self.zc(u) - DECK_BOT - 1.4
        cb = top - 2.6
        mb.box(u - 1.9, u + 1.9, lo + 2.0, hi - 2.0, cb, top, "concrete")
        cols = [-32.0, -12.0, 12.0, 32.0]
        if hi > FORM + 1:
            cols += [52.0, 72.0]
        if lo < -FORM - 1:
            cols += [-52.0, -72.0]
        tallest = 0.0
        for v in cols:
            gs = [self.g1(u + du, v + dv) for du in (-3.5, 3.5) for dv in (-3.5, 3.5)]
            gmin, gmax = min(gs), max(gs)
            # phase 3: bearing blocks between crosshead and webs
            mb.box(u - 1.0, u + 1.0, v - 1.0, v + 1.0, top, top + 0.02, "bearing")
            if gmax + 0.4 >= cb - 3.0:
                mb.box(u - 2.4, u + 2.4, v - 2.4, v + 2.4, gmin - 2.0 - self.B.BURY, cb, "concrete_dark")
                continue
            mb.box(u - 3.8, u + 3.8, v - 3.8, v + 3.8, gmin - 2.5 - self.B.BURY, gmax + 0.4, "concrete_dark")
            mb.cyl((u, v, gmax + 0.4), (u, v, cb - 2.2), 1.5, "concrete", seg=20)
            mb.cyl((u, v, cb - 2.2), (u, v, cb), 1.5, "concrete", r1=2.3, seg=20)
            tallest = max(tallest, cb - gmax)
            if self.B.FITTINGS and abs(v) > 30.0 and abs(v) < 34.0:      # phase 4: deck drainage downpipe
                sg = 1.0 if v > 0 else -1.0
                mb.cyl((u, v + sg * 1.62, gmax + 0.4), (u, v + sg * 1.62, cb - 2.2), 0.14, "steel_light", seg=8)
        self.count("runway pier lines")
        self.stats["runway tallest column m"] = round(max(self.stats.get("runway tallest column m", 0.0), tallest), 1)

    def abutment(self, mb, j, deck_side):
        """Phase 3: bearing shelf where a deck meets an embankment (deck_side = +1 if the deck is on +u)."""
        lo, hi = self.width(min(j, self.nb - 1))
        u = float(self.s[j])
        top = self.zc(u) - DECK_BOT
        mb.box(min(u, u + deck_side * 2.6), max(u, u + deck_side * 2.6), lo, hi, top - 2.0, top, "concrete_dark")
        for v in np.arange(lo + 8.0, hi - 7.9, 8.0):
            mb.box(min(u, u + deck_side * 2.0), max(u, u + deck_side * 2.0), v - 0.8, v + 0.8, top - 1.4 - 0.25, top - 1.4, "bearing")

    def runway(self):
        self.classify()
        for i in range(self.nb):
            mb = self.mbs[i // SEG_BAYS]
            (self.deck_bay if self.kinds[i] == "deck" else self.emb_bay)(mb, i)
            lo, hi = self.width(i)
            u0, u1 = float(self.s[i]), float(self.s[i + 1])
            um, zm = (u0 + u1) / 2, (self.zc(u0) + self.zc(u1)) / 2
            pitch = math.atan2(self.zc(u1) - self.zc(u0), u1 - u0)
            # The pavement is crowned, so the collider is two boxes per bay, one each side of the centre
            # line, tilted with the fall and with their tops on the pavement. One flat box at the crown's
            # mean height stood 0.3 m under the pavement on the centre line (owner, 2026-11-23: wheels
            # half sunk into the runway). tools/crown_colliders.py makes the same change to an export
            # already written.
            roll = math.atan(CROWN)
            for v0, v1 in ((0.0, hi), (lo, 0.0)):
                if v1 - v0 < 0.5:
                    continue
                vm, sgn = (v0 + v1) / 2, (1.0 if v1 > 0.0 else -1.0)
                M = (self.Mroot @ Matrix.Translation((um, vm, zm - CROWN * abs(vm))) @ Matrix.Rotation(-pitch, 4, "Y")
                     @ Matrix.Rotation(-sgn * roll, 4, "X") @ Matrix.Translation((0.0, 0.0, -0.5)))
                self.cols.append((M, (0, 0, 0), (15.0 / math.cos(pitch), (v1 - v0) / 2 / math.cos(roll), 0.5), "runway pavement", um, 0.0))
        for j in range(self.nb + 1):
            left = self.kinds[j - 1] if j > 0 else None
            right = self.kinds[j] if j < self.nb else None
            mb = self.mbs[min(j, self.nb - 1) // SEG_BAYS]
            if "deck" not in (left, right):
                continue
            if left in ("deck", None) and right in ("deck", None):
                self.pier_line(mb, j)
            else:
                self.abutment(mb, j, 1.0 if right == "deck" else -1.0)

    # ------------------------------------------------------------ markings and lights
    def digit(self, ch, t0, direction, a0, W=7.0, H=20.0, t=1.8):
        segs = dict(a=(0, W, H - t, H), g=(0, W, H / 2 - t / 2, H / 2 + t / 2), d=(0, W, 0, t), f=(0, t, H / 2, H),
                    b=(W - t, W, H / 2, H), e=(0, t, 0, H / 2), c=(W - t, W, 0, H / 2))
        for k in SEG7[ch]:
            a_lo, a_hi, b_lo, b_hi = segs[k]
            self.mark(t0 + direction * b_lo, t0 + direction * b_hi, -direction * (a0 + a_lo), -direction * (a0 + a_hi))

    def papi_site(self, thr, d):
        """Where the approach-slope lights go for a landing that crosses threshold `thr` heading d.
        The standard puts them on the left, abeam the aiming point (400 m in). The units stand on a
        bench built out from the formation edge, and the heightmap is never lowered, so the bench
        cannot go where the hillside beside the runway is higher than the runway edge. The search
        tries 400 m first, then 10 m steps either way out to 340 and 520 m, on the left; only if no
        place on the left is clear does it try the right (5.3.5.24: "on the left side of the runway
        unless it is physically impracticable"). The aiming point marking starts abeam the units
        wherever they end up (5.2.5.3). Returns (distance from threshold, v sign, bench top, lowest
        ground under the bench, on a deck bay?)."""
        key = (thr, d)
        if key not in self._papi:
            found = None
            for sg in (d, -d):
                for off in sorted(np.arange(340.0, 521.0, 10.0), key=lambda o: abs(o - AIM)):
                    up = thr + d * off
                    va, vb = sorted((sg * FORM, sg * (RWY_HALF + 45.5)))
                    top = self.zs(up, FORM)
                    gs = self.g(np.repeat([up - 4.0, up, up + 4.0], 9), np.tile(np.linspace(va, vb, 9), 3))
                    if float(gs.max()) <= top - 0.1:
                        deck = self.kinds[min(self.nb - 1, int((up + self.L / 2) // 30.0))] == "deck"
                        found = (float(off), sg, top, float(gs.min()), deck)
                        break
                if found:
                    break
            if found is None:
                print("WARNING: no clear place for the PAPI bench within 340 to 520 m of the threshold; left out")
            self._papi[key] = found
        return self._papi[key]

    def markings(self):
        """Phase 2 surface: paint, to ICAO Annex 14 Volume I (9th edition, 2022) section 5.2 for a 60 m
        wide precision approach runway with 2,400 m or more of landing distance:
          - threshold (5.2.4): a 1.8 m transverse stripe, because the threshold is displaced behind the
            arrestor bed, then 16 stripes for a 60 m width, 30 m long, starting 6 m in, reaching 27 m
            either side of the centreline, with a double gap at the centreline;
          - designation (5.2.2): the two-digit number 12 m beyond the stripes. The standard's minimum
            is 9 m tall; these are 20 m, in proportion to the width;
          - centre line (5.2.3): 30 m stripes and 20 m gaps (50 m in all, the minimum), 0.9 m wide;
          - aiming point (5.2.5, Table 5-1): two stripes 60 x 10 m starting 400 m from the threshold,
            18 m between their inner sides. The approach-slope lights stand abeam its start;
          - touchdown zone (5.2.6, pattern B): pairs every 150 m out to 900 m, coded 3, 3, 2, 2, 1, 1
            bars, each bar 22.5 x 1.8 m with 1.5 m between bars, same 18 m gauge. The pair at 450 m is
            left out because it falls within 50 m of the aiming point;
          - side stripes (5.2.7): 0.9 m, outer edge on the runway edge.
        Not in the standard: yellow chevrons on the arrestor beds (FAA practice for unusable pavement)."""
        pitch = (27.0 - 1.8 - 1.7) / 7.0
        lands = {self.thr_b: self.fit["end_b_clear"], self.thr_a: self.fit["end_a_clear"]}
        for t0, d, des in ((self.thr_a, 1.0, self.des_a), (self.thr_b, -1.0, self.des_b)):
            site = self.papi_site(t0, d) if lands[t0] else None
            aim = site[0] if site else AIM
            self.mark(t0, t0 + d * 1.8, -RWY_HALF, RWY_HALF)
            for k in range(8):
                for sg in (-1.0, 1.0):
                    self.mark(t0 + d * 6.0, t0 + d * 36.0, sg * (1.8 + k * pitch), sg * (3.5 + k * pitch))
            self.digit(des[0], t0 + d * 48.0, d, -9.5)
            self.digit(des[1], t0 + d * 48.0, d, 2.5)
            for dist, n in ((150.0, 3), (300.0, 3), (450.0, 2), (600.0, 2), (750.0, 1), (900.0, 1)):
                if dist < aim + 60.0 + 50.0 and dist + 22.5 > aim - 50.0:
                    continue                # within 50 m of the aiming point marking (5.2.6.4)
                for sg in (-1.0, 1.0):
                    for k in range(n):
                        self.mark(t0 + d * dist, t0 + d * (dist + 22.5), sg * (TDZ_GAUGE + k * 3.3), sg * (TDZ_GAUGE + 1.8 + k * 3.3))
            for sg in (-1.0, 1.0):
                self.mark(t0 + d * aim, t0 + d * (aim + 60.0), sg * TDZ_GAUGE, sg * (TDZ_GAUGE + 10.0))
            # arrestor bed: yellow chevrons
            for k in range(3):
                e0 = t0 - d * (12.0 + k * 26.0)
                for sg in (-1.0, 1.0):
                    for q in range(6):
                        self.mark(e0 - d * q * 3.0, e0 - d * (q * 3.0 + 1.0), sg * q * 4.5, sg * (q * 4.5 + 4.5), "paint_yellow")
        u = self.thr_a + 80.0
        while u + 30.0 < self.thr_b - 80.0:
            self.mark(u, u + 30.0, -0.45, 0.45)
            u += 50.0
        for sg in (-1.0, 1.0):
            self.mark(self.thr_a, self.thr_b, sg * 29.1, sg * 30.0)
        # turn pad guide line
        for t0, d in ((-self.L / 2, 1.0), (self.L / 2, -1.0)):
            self.mark(t0 + d * 40.0, t0 + d * 40.6, 0.0, self.sd * 62.0, "paint_yellow")

    # ------------------------------------------------------------ light fixtures and signs (phase 4)
    def view_angle_material(self, name, deg):
        """A material that works like a PAPI unit: red seen from below the setting angle, white from
        above it, with a 3 minute of arc transition (the figure the makers quote). The shader takes
        the direction from the lens to the viewer (Geometry > Incoming) and compares its height
        component with the sine of the setting, so the indication is right from any camera, in the
        viewport (Material Preview or Rendered) and in renders. glTF cannot carry this; the export
        writes the settings to manifest.json so the mod can do the same in game."""
        B = self.B
        B.MATINFO[name] = dict(kind="flat", color=[1.0, 1.0, 1.0], rough=0.4, metal=0.0, emission=[1.0, 0.95, 0.85],
                               view_angle=dict(setting_deg=round(deg, 4), below="red", above="white", transition_arcmin=3.0))
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        m.diffuse_color = (1.0, 0.5, 0.45, 1.0)
        nt = m.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        em = nt.nodes.new("ShaderNodeEmission")
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.clamp = True
        half = math.radians(1.5 / 60.0)
        mr.inputs["From Min"].default_value = math.sin(math.radians(deg) - half)
        mr.inputs["From Max"].default_value = math.sin(math.radians(deg) + half)
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.inputs[6].default_value = (1.0, 0.015, 0.01, 1.0)
        mix.inputs[7].default_value = (1.0, 0.96, 0.88, 1.0)
        em.inputs["Strength"].default_value = 12.0
        nt.links.new(geo.outputs["Incoming"], sep.inputs[0])
        nt.links.new(sep.outputs[2], mr.inputs["Value"])
        nt.links.new(mr.outputs[0], mix.inputs[0])
        nt.links.new(mix.outputs[2], em.inputs["Color"])
        nt.links.new(em.outputs[0], out.inputs["Surface"])
        B.MAT[name.replace("M_", "").lower()] = m
        return m

    def flash_material(self, key, name, period_s, phase, on_s=0.06, color=(1.0, 0.97, 0.9)):
        """A material that flashes: bright for on_s seconds every period_s, starting phase (0 to 1)
        of the way through the period. A driver on the emission strength reads the scene frame, so
        the lights run when the timeline plays. The export writes period and phase to manifest.json."""
        B = self.B
        B.MATINFO[name] = dict(kind="flat", color=list(color), rough=0.4, metal=0.0, emission=list(color),
                               flash=dict(period_s=period_s, phase=round(phase, 4), on_s=on_s))
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        m.diffuse_color = (*color, 1.0)
        nt = m.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Color"].default_value = (*color, 1.0)
        em.inputs["Strength"].default_value = 0.4
        nt.links.new(em.outputs[0], out.inputs["Surface"])
        fps = 24.0
        per, off, on = period_s * fps, phase * period_s * fps, max(on_s * fps, 1.0)
        fc = em.inputs["Strength"].driver_add("default_value")
        fc.driver.type = "SCRIPTED"
        fc.driver.expression = f"30.0 if ((frame + {per - off:.3f}) % {per:.3f}) < {on:.3f} else 0.4"
        B.MAT[key] = m
        return m

    def elevated(self, mb, u, v, mat, zoff=0.0, h=0.36, z=None):
        """Elevated light: base plate, frangible coupling, stem, yellow body and a glass dome under a cap."""
        z = (self.zs(u, v) if z is None else z) + zoff
        mb.cyl((u, v, z), (u, v, z + 0.03), 0.16, "concrete_dark", seg=8)
        mb.cyl((u, v, z + 0.03), (u, v, z + 0.10), 0.055, "anchor", seg=6, caps=False)
        mb.cyl((u, v, z + 0.10), (u, v, z + h - 0.14), 0.028, "steel_light", seg=6, caps=False)
        mb.cyl((u, v, z + h - 0.14), (u, v, z + h - 0.08), 0.045, "paint_yellow", r1=0.09, seg=8, caps=False)
        mb.cyl((u, v, z + h - 0.08), (u, v, z + h + 0.04), 0.09, mat, r1=0.06, seg=8)
        mb.cyl((u, v, z + h + 0.04), (u, v, z + h + 0.055), 0.068, "steel_light", seg=8)

    def inset(self, mb, u, v, low=None, high=None, z=None):
        """Inset light: a steel ring flush in the pavement with a lens window on the side facing -u
        (`low`, seen by traffic moving towards +u) and on the side facing +u (`high`)."""
        z = self.zs(u, v) if z is None else z
        mb.cyl((u, v, z), (u, v, z + 0.045), 0.15, "anchor", seg=8)
        for mat, sg in ((low, -1.0), (high, 1.0)):
            if mat:
                a, b = sorted((u + sg * 0.03, u + sg * 0.12))
                mb.hexa([(a, v - 0.07, z + 0.04), (b, v - 0.07, z + 0.04), (b, v + 0.07, z + 0.04), (a, v + 0.07, z + 0.04),
                         (a if sg > 0 else a + 0.03, v - 0.07, z + 0.065), (b - 0.03 if sg > 0 else b, v - 0.07, z + 0.065),
                         (b - 0.03 if sg > 0 else b, v + 0.07, z + 0.065), (a if sg > 0 else a + 0.03, v + 0.07, z + 0.065)], mat)

    def obox(self, mb, c, n, x0, x1, d0, d1, z0, z1, mat):
        """Box at plan point c = (u, v), turned to face the horizontal unit vector n: x runs to the right
        of someone reading the face (looking along -n), d runs out of the face along n."""
        r = (-n[1], n[0])

        def p(x, d, z):
            return (c[0] + r[0] * x + n[0] * d, c[1] + r[1] * x + n[1] * d, z)
        mb.hexa([p(x0, d0, z0), p(x1, d0, z0), p(x1, d1, z0), p(x0, d1, z0), p(x0, d0, z1), p(x1, d0, z1), p(x1, d1, z1), p(x0, d1, z1)], mat)

    def sign(self, mb, u, v, z, n, text, face="label", ink="paint_white", H=0.7):
        """Sign panel on two frangible legs, facing n, with seven-segment characters standing proud of it."""
        W, t, gap = 0.36, 0.09, 0.14
        tw = len(text) * W + (len(text) - 1) * gap
        w = tw + 0.4
        c = (u, v)
        for x in (-w / 2 + 0.2, w / 2 - 0.2):
            self.obox(mb, c, n, x - 0.04, x + 0.04, -0.04, 0.04, z, z + 0.32, "steel_light")
            self.obox(mb, c, n, x - 0.07, x + 0.07, -0.07, 0.07, z + 0.1, z + 0.14, "anchor")
        self.obox(mb, c, n, -w / 2 - 0.04, w / 2 + 0.04, -0.07, 0.05, z + 0.28, z + 0.3 + H + 0.34, "steel")
        self.obox(mb, c, n, -w / 2, w / 2, 0.05, 0.06, z + 0.32, z + 0.3 + H + 0.3, face)
        segs = dict(a=(0, W, H - t, H), g=(0, W, H / 2 - t / 2, H / 2 + t / 2), d=(0, W, 0, t), f=(0, t, H / 2, H),
                    b=(W - t, W, H / 2, H), e=(0, t, 0, H / 2), c=(W - t, W, 0, H / 2))
        for i, ch in enumerate(text):
            x0 = -tw / 2 + i * (W + gap)
            for k in SEG7[ch]:
                xa, xb, za, zb = segs[k]
                self.obox(mb, c, n, x0 + xa, x0 + xb, 0.06, 0.07, z + 0.47 + za, z + 0.47 + zb, ink)

    def guard_light(self, mb, u, v, z, n):
        """Runway guard light (ICAO 5.3.23, configuration A): two yellow lamps that flash in turn, in a
        black box with hoods on a frangible post, facing traffic that is about to enter the runway."""
        c = (u, v)
        self.obox(mb, c, n, -0.05, 0.05, -0.05, 0.05, z, z + 0.55, "steel_light")
        self.obox(mb, c, n, -0.09, 0.09, -0.09, 0.09, z + 0.1, z + 0.14, "anchor")
        self.obox(mb, c, n, -0.42, 0.42, -0.12, 0.1, z + 0.55, z + 0.95, "label")
        for x, mat in ((-0.2, "wigwag_a"), (0.2, "wigwag_b")):
            self.obox(mb, c, n, x - 0.13, x + 0.13, 0.1, 0.115, z + 0.62, z + 0.88, mat)
            self.obox(mb, c, n, x - 0.17, x + 0.17, 0.1, 0.3, z + 0.9, z + 0.92, "label")

    def fittings(self):
        """Phase 4: lights, signs and approach aids, to ICAO Annex 14 Volume I section 5.3 for a
        precision approach runway. Everything inside the strip is low and frangible.
          - edge lights (5.3.9): elevated, white, every 60 m, 1.5 m outside the runway edge; yellow
            over the last 600 m at each end;
          - threshold and runway end (5.3.10, 5.3.11): one row of inset lights 3 m apart, green
            towards the approach and red towards the runway, with a wing bar of five elevated green
            lights each side (8 m long, not the 10 m of 5.3.10.8, because the formation ends at 40 m);
          - centre line (5.3.12): inset, every 15 m, 0.6 m off the paint. Seen in the direction of
            travel they are white, then red and white in turn from 900 m to 300 m before the end,
            then red, so each fixture carries a lens for each direction;
          - touchdown zone (5.3.13), landing end only: pairs of three-light barrettes every 30 m for
            900 m, innermost lights on the touchdown zone marking's 18 m gauge;
          - approach-slope lights, PAPI (5.3.5.24 to .39, Figure 5-19), landing end only: four units
            on the left, abeam the start of the aiming point marking, the inner one 15 m from the
            runway edge and the rest 9 m apart, set to 3 deg 30', 3 deg 10', 2 deg 50' and 2 deg 30'
            from the runway outwards (a 3 degree slope). They work: see view_angle_material;
          - approach lights (5.3.4): barrettes of five lights every 30 m with a flashing light on
            each ("twice a second in sequence" towards the threshold, 5.3.4.18) and a 30 m crossbar
            at 300 m. A category I system is 900 m long; here the ground falls away, so it stops
            where the ground is more than 45 m below (5.3.4.5 allows a shorter system);
          - threshold identification lights (5.3.8): a flashing white light each side of the
            threshold, which the standard asks for where the approach lights are short;
          - distance-remaining signs: black panels, white figures in hundreds of metres, a set for
            each direction, 7.6 m outside the runway edge on the side away from the apron."""
        B = self.B
        if not B.FITTINGS:
            return
        # edge lights
        n = int(round((self.thr_b - self.thr_a) / 60.0))
        for k in range(1, n):
            u = self.thr_a + k * (self.thr_b - self.thr_a) / n
            caution = u < self.thr_a + 600.0 or u > self.thr_b - 600.0
            for sg in (-1.0, 1.0):
                self.elevated(self.mb_at(u), u, sg * 31.5, "light_yellow" if caution else "light_white")
        self.count("runway edge lights", 2 * (n - 1))
        # threshold / runway end row and wing bars
        for t0, d in ((self.thr_a, 1.0), (self.thr_b, -1.0)):
            mb = self.mb_at(t0)
            for k in range(-10, 11):
                self.inset(mb, t0 - d * 0.6, k * 3.0, *(("light_green", "light_red") if d > 0 else ("light_red", "light_green")))
            for sg in (-1.0, 1.0):
                for q in range(5):
                    self.elevated(mb, t0 - d * 0.6, sg * (31.5 + q * 1.6), "light_green")
        # centre line lights
        m = int(round((self.thr_b - self.thr_a) / 15.0))
        for k in range(1, m):
            u = self.thr_a + k * 15.0

            def code(rem):
                return "light_red" if rem <= 300.0 else ("light_red" if k % 2 else "light_white") if rem <= 900.0 else "light_white"
            self.inset(self.mb_at(u), u, 0.6, code(self.thr_b - u), code(u - self.thr_a))
        self.count("runway centre line lights", m - 1)
        # distance-remaining signs, one set for each direction of travel
        vs = -self.sd * 37.6
        for d, end in ((1.0, self.thr_b), (-1.0, self.thr_a)):
            for k in range(1, int((self.thr_b - self.thr_a) / 300.0) + 1):
                u = end - d * k * 300.0
                self.sign(self.mb_at(u), u, vs, self.zs(u, vs), (-d, 0.0), str(3 * k))
        # the clear end takes the approach
        clear = []
        if self.fit["end_b_clear"]:
            clear.append((self.thr_b, self.L / 2, -1.0, self.des_b))
        if self.fit["end_a_clear"]:
            clear.append((self.thr_a, -self.L / 2, 1.0, self.des_a))
        for thr, end, d, des in clear:
            # touchdown zone barrettes
            for k in range(1, 31):
                u = thr + d * k * 30.0
                for sg in (-1.0, 1.0):
                    for q in range(3):
                        self.inset(self.mb_at(u), u, sg * (TDZ_GAUGE + q * 1.5), *(("light_white", None) if d > 0 else (None, "light_white")))
            # threshold identification lights
            fl = self.flash_material(f"flash_thr_{des}", f"M_FlashThreshold_{des}", 0.75, 0.0)
            mb = self.mb_at(thr)
            for sg in (-1.0, 1.0):
                v = sg * 38.4
                z = self.zs(thr, v)
                c = (thr - d * 0.6, v)
                self.obox(mb, c, (-d, 0.0), -0.04, 0.04, -0.04, 0.04, z, z + 0.3, "steel_light")
                self.obox(mb, c, (-d, 0.0), -0.18, 0.18, -0.2, 0.12, z + 0.3, z + 0.62, "paint_yellow")
                self.obox(mb, c, (-d, 0.0), -0.13, 0.13, 0.12, 0.135, z + 0.34, z + 0.58, f"flash_thr_{des}")
                self.aids["threshold_flashers"].append(dict(uvz=(c[0], c[1], z + 0.46), period_s=0.75, phase=0.0, runway=des))
            # PAPI wing bar on a bench built out from the formation edge (see papi_site)
            site = self.papi_site(thr, d)
            if site is None:
                site = (AIM, d, self.zs(thr + d * AIM, FORM), 0.0, False)
            off, ps, top, glow, on_deck = site
            up = thr + d * off
            mb = self.mb_at(up)
            va, vb = sorted((ps * FORM, ps * (RWY_HALF + 15.0 + 27.0 + 3.5)))
            self.papi = dict(up=up, side=ps, top=top, runway=des)
            self.count("PAPI distance from threshold m", round(off))
            self.count("PAPI on the pilot's " + ("left" if ps == d else "right"))
            if on_deck:
                mb.box(up - 4.0, up + 4.0, va, vb, top - 1.2, top, "concrete")
                for vcol in (ps * (FORM + 9.0), ps * (FORM + 27.0)):
                    gz = self.g1(up, vcol)
                    mb.box(up - 2.2, up + 2.2, vcol - 2.2, vcol + 2.2, gz - 2.0, gz + 0.4, "concrete_dark")
                    mb.cyl((up, vcol, gz + 0.4), (up, vcol, top - 1.2), 1.0, "concrete", seg=16)
            else:
                mb.box(up - 4.0, up + 4.0, va, vb, glow - 1.5 - self.B.BURY, top, "concrete")
            mb.box(up - 4.0, up + 4.0, (vb - 0.3) if ps > 0 else va, vb if ps > 0 else (va + 0.3), top, top + 0.3, "concrete_dark")
            for ue in (up - 4.0, up + 3.7):
                mb.box(ue, ue + 0.3, min(ps * (FORM + 0.2), ps * 75.5), max(ps * (FORM + 0.2), ps * 75.5), top, top + 0.3, "concrete_dark")
            self.count("PAPI bench height m", round(top - glow, 1))
            for k, deg in enumerate((3.5, 3.0 + 1.0 / 6.0, 3.0 - 1.0 / 6.0, 2.5)):
                v = ps * (RWY_HALF + 15.0 + 9.0 * k)
                self.view_angle_material(f"M_PAPI_{des}_{'DCBA'[k]}", deg)
                c, nrm = (up, v), (-d, 0.0)
                self.obox(mb, c, nrm, -0.6, 0.6, -0.65, 0.65, top, top + 0.06, "concrete_dark")
                for x, dd in ((-0.3, 0.42), (0.3, 0.42), (0.0, -0.42)):
                    self.obox(mb, c, nrm, x - 0.025, x + 0.025, dd - 0.025, dd + 0.025, top + 0.06, top + 0.5, "steel_light")
                    self.obox(mb, c, nrm, x - 0.05, x + 0.05, dd - 0.05, dd + 0.05, top + 0.16, top + 0.2, "anchor")
                self.obox(mb, c, nrm, -0.42, 0.42, -0.5, 0.5, top + 0.5, top + 0.8, "paint_yellow")
                self.obox(mb, c, nrm, -0.44, 0.44, 0.3, 0.72, top + 0.8, top + 0.82, "paint_yellow")       # hood
                self.obox(mb, c, nrm, -0.38, 0.38, 0.5, 0.51, top + 0.54, top + 0.77, "label")             # bezel
                for x in (-0.19, 0.19):
                    self.obox(mb, c, nrm, x - 0.13, x + 0.13, 0.51, 0.52, top + 0.57, top + 0.74, f"papi_{des.lower()}_{'dcba'[k]}")
                self.aids["papi"].append(dict(uvz=(up - d * 0.5, v, top + 0.65), setting_deg=round(deg, 4), runway=des, unit="DCBA"[k]))
            # approach lights beyond the end
            mb = self.mb_at(end)
            zl = self.zc(end) + 0.4
            bars = []
            for k in range(1, 31):
                ua = end - d * k * 30.0
                gz = self.g1(ua, 0.0)
                if zl - gz > 45.0:      # the ground falls away: the system is cut short, not carried on towers
                    self.count("approach light bars left out (ground over 45 m below)", 31 - k)
                    break
                if gz <= zl - 0.5:
                    bars.append((k, ua, gz))
            tallest = 0.0
            for i, (k, ua, gz) in enumerate(reversed(bars)):
                cross = k == 10
                half = 15.0 if cross else 2.0
                tallest = max(tallest, zl - gz)
                mb.box(ua - 1.2, ua + 1.2, -1.2, 1.2, gz - 1.5 - self.B.BURY, gz + 0.4, "concrete_dark")
                mb.cyl((ua, 0.0, gz + 0.4), (ua, 0.0, zl - 0.3), 0.35 if zl - gz > 20 else 0.2, "steel_light", seg=10)
                mb.beam((ua, -half - 0.2, zl - 0.15), (ua, half + 0.2, zl - 0.15), 0.2, 0.2, "steel_light")
                if cross:
                    for sg in (-1.0, 1.0):
                        mb.beam((ua, sg * 4.0, zl - 0.25), (ua, sg * 15.0, zl - 0.25), 0.12, 0.3, "steel_light")
                        mb.beam((ua, sg * 15.0, zl - 0.3), (ua, sg * 1.5, zl - 3.0), 0.1, 0.1, "steel_light")
                vv = [q - 2.0 for q in range(5)] + ([sg * (4.5 + 1.5 * q) for sg in (-1.0, 1.0) for q in range(8)] if cross else [])
                for vq in vv:
                    mb.box(ua - 0.03, ua + 0.03, vq - 0.03, vq + 0.03, zl - 0.05, zl + 0.1, "steel_light")
                    mb.cyl((ua + d * 0.06, vq, zl + 0.13), (ua - d * 0.2, vq, zl + 0.17), 0.09, "steel", seg=8)
                    mb.cyl((ua - d * 0.2, vq, zl + 0.17), (ua - d * 0.215, vq, zl + 0.172), 0.08, "light_white", seg=8)
                if not cross:
                    key = f"flash_app_{des}_{i}"
                    self.flash_material(key, f"M_FlashApproach_{des}_{i:02d}", 0.5, i / max(len(bars), 1), 0.045)
                    mb.box(ua - 0.12, ua + 0.12, -0.14, 0.14, zl - 0.55, zl - 0.25, "label")
                    mb.box(ua - d * 0.12 - 0.008, ua - d * 0.12 + 0.008, -0.11, 0.11, zl - 0.52, zl - 0.28, key)
                    self.aids["flashers"].append(dict(uvz=(ua - d * 0.12, 0.0, zl - 0.4), period_s=0.5, phase=round(i / max(len(bars), 1), 4), runway=des))
                if zl - gz > 6.0:
                    B.ladder(mb, (ua + 0.36, 0.0, gz + 0.4), (ua + 0.36, 0.0, zl - 0.4), (1, 0, 0))
            self.count("approach light bars", len(bars))
            self.count("approach light piers, tallest m", round(tallest, 1))
            # glide-path mast and shelter, on its own pad at the strip edge
            ug, vg = thr + d * 300.0, -self.sd * 150.0
            gz = self.g1(ug, vg)
            mb = self.mb_at(ug)
            mb.box(ug - 4.0, ug + 4.0, vg - 3.0, vg + 3.0, gz - 2.0, gz + 0.6, "concrete_dark")
            mb.cyl((ug, vg, gz + 0.6), (ug, vg, gz + 15.6), 0.22, "steel_light", r1=0.12, seg=8)
            for zz in (5.0, 9.5, 14.0):
                mb.box(ug - 0.1, ug + 0.1, vg - 1.4, vg + 1.4, gz + zz, gz + zz + 0.5, "sign_red")
            mb.box(ug + 1.5, ug + 3.8, vg - 1.5, vg + 1.5, gz + 0.6, gz + 3.0, "building")
            mb.sphere((ug, vg, gz + 15.9), 0.25, "light_red", seg=10, rings=6)
            # localizer array beyond the far end
            far = -end
            ul = far + (70.0 if far > 0 else -70.0)
            gz = max(self.g1(ul, 0.0), self.g1(ul, -14.0), self.g1(ul, 14.0))
            mb = self.mb_at(far)
            mb.box(ul - 2.5, ul + 2.5, -17.0, 17.0, gz - 3.0, gz + 0.4, "concrete_dark")
            mb.beam((ul, -16.0, gz + 2.2), (ul, 16.0, gz + 2.2), 0.3, 0.3, "steel_light")
            for k in range(13):
                vq = -15.0 + k * 2.5
                mb.box(ul - 0.08, ul + 0.08, vq - 0.08, vq + 0.08, gz + 0.4, gz + 3.4, "sign_red")
                mb.box(ul - 1.4, ul + 1.4, vq - 0.04, vq + 0.04, gz + 2.6, gz + 3.2, "sign_red")
        # turn pad lights along the guide line (5.3.19): green, inset
        for t0, d in ((-self.L / 2, 1.0), (self.L / 2, -1.0)):
            for q in range(1, 9):
                v = self.sd * q * 7.5
                self.inset(self.mb_at(t0 + d * 40.3), t0 + d * 41.2, v, "light_green", "light_green")

    # ------------------------------------------------------------ apron
    def walls(self, mb, rect, level, gaps):
        """Steep precast border panels round a platform (the track station's design, in this frame).
        A panel whose middle lies in one of `gaps` has no parapet, so taxiway and ramp can cross."""
        x0, x1, y0, y1 = rect
        sides = [((x0, y0), (x1, y0), (0.0, -1.0)), ((x1, y0), (x1, y1), (1.0, 0.0)),
                 ((x1, y1), (x0, y1), (0.0, 1.0)), ((x0, y1), (x0, y0), (-1.0, 0.0))]
        tallest = 0.0
        for (ax, ay), (bx, by), (nx, ny) in sides:
            length = math.hypot(bx - ax, by - ay)
            n = max(1, int(math.ceil(length / 8.0)))
            ux, uy = (bx - ax) / length, (by - ay) / length
            for k in range(n):
                t0, t1 = k * length / n, (k + 1) * length / n - 0.04
                pa, pb = (ax + ux * t0, ay + uy * t0), (ax + ux * t1, ay + uy * t1)
                pm = ((pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2)
                toe = [self.g1(p[0] + nx * 2.0, p[1] + ny * 2.0) for p in (pa, pb, pm)]
                open_ = any(g0 <= pm[0] <= g1 and g2 <= pm[1] <= g3 for g0, g1, g2, g3 in gaps)
                bot = min(min(toe), level) - 1.5 - self.B.BURY
                top = level + (0.0 if open_ else 1.1)
                h = top - bot
                tallest = max(tallest, level - min(toe))
                tt, tb = 0.6, 0.6 + h * 0.1

                def q(pt, off, z):
                    return (pt[0] + nx * off, pt[1] + ny * off, z)
                mb.hexa([q(pa, 0.0, bot), q(pb, 0.0, bot), q(pb, tb, bot), q(pa, tb, bot),
                         q(pa, 0.0, top), q(pb, 0.0, top), q(pb, tt, top), q(pa, tt, top)], "concrete")
                tw = max(1.5, 0.35 * h)
                mb.hexa([q(pa, -1.0, bot - 0.8), q(pb, -1.0, bot - 0.8), q(pb, tb + tw, bot - 0.8), q(pa, tb + tw, bot - 0.8),
                         q(pa, -1.0, bot), q(pb, -1.0, bot), q(pb, tb + tw, bot), q(pa, tb + tw, bot)], "concrete_dark")
                if h > 4.0:
                    w = 0.4
                    ra, rb = (pa[0] - ux * w, pa[1] - uy * w), (pa[0] + ux * w, pa[1] + uy * w)
                    mb.hexa([q(ra, tb, bot), q(rb, tb, bot), q(rb, tb + 0.6 + h * 0.05, bot), q(ra, tb + 0.6 + h * 0.05, bot),
                             q(ra, tt, top - 0.3), q(rb, tt, top - 0.3), q(rb, tt + 0.3, top - 0.3), q(ra, tt + 0.3, top - 0.3)], "concrete")
                if not open_:
                    mb.hexa([q(pa, -0.1, top), q(pb, -0.1, top), q(pb, tt + 0.1, top), q(pa, tt + 0.1, top),
                             q(pa, -0.1, top + 0.15), q(pb, -0.1, top + 0.15), q(pb, tt + 0.1, top + 0.15), q(pa, tt + 0.1, top + 0.15)], "concrete_dark")
                if self.B.FITTINGS and k % 3 == 1 and h > 3.0:
                    mb.cyl(q(pm, 0.0, level - 0.9), q(pm, tt + 0.55, level - 0.9), 0.12, "steel_light", seg=8)
        return tallest

    def find_ramp(self, rect, level):
        """Road ramp at 10 % from an apron edge (never the runway side) down to natural ground."""
        x0, x1, y0, y1 = rect
        far = y1 if self.sd > 0 else y0
        best = None
        cands = [((x0 + (x1 - x0) * t, far), (0.0, self.sd)) for t in (0.1, 0.3, 0.5, 0.7, 0.9)]
        cands += [((xe, y0 + (y1 - y0) * t), (nx, 0.0)) for xe, nx in ((x0, -1.0), (x1, 1.0)) for t in (0.3, 0.5, 0.7, 0.9)]
        for (px, py), (nx, ny) in cands:
            d = 0.0
            while d <= 240.0 and self.g1(px + nx * d, py + ny * d) < level - 0.10 * d - 0.3:
                d += 4.0
            if d <= 240.0 and (best is None or d < best[0]):
                best = (d, px, py, nx, ny)
        return best

    def apron(self):
        B, sd, uc, lv = self.B, self.sd, self.uc, self.alevel
        al, aw = APRON_SIZE
        v0, v1 = sorted((sd * APRON_NEAR, sd * (APRON_NEAR + aw)))
        rect = (uc - al / 2, uc + al / 2, v0, v1)
        self.apron_rect = rect
        mb = B.MB()
        mb.box(rect[0], rect[1], v0, v1, lv - 0.6, lv, "asphalt")
        gu, gv = np.meshgrid(np.linspace(rect[0], rect[1], 30), np.linspace(v0, v1, 18))
        over = float((self.g(gu.ravel(), gv.ravel()) - lv).max())
        if over > 0.0:
            print(f"WARNING: ground stands {over:.1f} m above the apron deck")
        # stub taxiway from the runway edge, widening at the runway
        ze = self.zs(uc, FORM)

        def rise(u, vabs):
            """How far the taxiway stands above its own level section at (u, vabs from the centre line). Its end
            lies on the runway's edge, and that edge climbs with the runway (1.5 % at Kilimanjaro): 0.5 m from one
            side of a 70 m mouth to the other. Drawn level, the end stood that much off the edge, a step hidden
            behind the parapet (owner, 2026-12-04: "make it so the road is seamless"). The difference is taken
            out over the flare. tools/open_taxiway_mouth.py does the same to an export already written."""
            return (self.zs(u, FORM) - ze) * max(0.0, 1.0 - (vabs - FORM) / TAXI_FLARE[1])

        def T(u, y, t, off=0.0):
            return (u, y, t + rise(u, abs(y)) + off)
        n = 15
        secs = []
        worst = -1e9
        for k in range(n + 1):
            t = k / n
            v = sd * (FORM + (APRON_NEAR - FORM) * t)
            w = TAXI_HALF + TAXI_FLARE[0] * max(0.0, 1.0 - (APRON_NEAR - FORM) * t / TAXI_FLARE[1])
            top = ze + (lv - ze) * t
            gs = [self.g1(uc + o, v) for o in (-w, 0.0, w)]
            worst = max(worst, max(gs) - top)
            secs.append((v, w, top, min(min(gs), top) - 1.2 - self.B.BURY))
        if worst > 0.0:
            print(f"WARNING: ground stands {worst:.1f} m above the taxiway")
        for (va, wa, ta, ba), (vb, wb, tb, bb) in zip(secs, secs[1:]):
            lo, hi = ((va, wa, ta, ba), (vb, wb, tb, bb)) if va < vb else ((vb, wb, tb, bb), (va, wa, ta, ba))
            (ya, wa_, ta_, ba_), (yb, wb_, tb_, bb_) = lo, hi
            mb.hexa([(uc - wa_, ya, ba_), (uc + wa_, ya, ba_), (uc + wb_, yb, bb_), (uc - wb_, yb, bb_),
                     T(uc - wa_, ya, ta_, -0.06), T(uc + wa_, ya, ta_, -0.06), T(uc + wb_, yb, tb_, -0.06), T(uc - wb_, yb, tb_, -0.06)], "concrete")
            mb.hexa([T(uc - wa_, ya, ta_, -0.06), T(uc + wa_, ya, ta_, -0.06), T(uc + wb_, yb, tb_, -0.06), T(uc - wb_, yb, tb_, -0.06),
                     T(uc - wa_, ya, ta_), T(uc + wa_, ya, ta_), T(uc + wb_, yb, tb_), T(uc - wb_, yb, tb_)], "asphalt")
            mb.hexa([T(uc - 0.2, ya, ta_), T(uc + 0.2, ya, ta_), T(uc + 0.2, yb, tb_), T(uc - 0.2, yb, tb_),
                     T(uc - 0.2, ya, ta_, 0.03), T(uc + 0.2, ya, ta_, 0.03), T(uc + 0.2, yb, tb_, 0.03), T(uc - 0.2, yb, tb_, 0.03)], "paint_yellow")
            for sg in (-1.0, 1.0):          # phase 3: kerbs
                mb.hexa([T(uc + sg * wa_ - 0.3, ya, ta_), T(uc + sg * wa_ + 0.3, ya, ta_), T(uc + sg * wb_ + 0.3, yb, tb_), T(uc + sg * wb_ - 0.3, yb, tb_),
                         T(uc + sg * wa_ - 0.3, ya, ta_, 0.3), T(uc + sg * wa_ + 0.3, ya, ta_, 0.3), T(uc + sg * wb_ + 0.3, yb, tb_, 0.3), T(uc + sg * wb_ - 0.3, yb, tb_, 0.3)], "concrete_dark")
        # phase 2/4 on the stub taxiway (ICAO 5.2.10 pattern A, 5.3.17, 5.3.18, 5.3.23, 5.4.2)
        def taxi(vabs):         # half width and surface height at vabs from the runway centreline
            return (TAXI_HALF + TAXI_FLARE[0] * max(0.0, 1.0 - (vabs - FORM) / TAXI_FLARE[1]), ze + (lv - ze) * (vabs - FORM) / (APRON_NEAR - FORM))
        for j in range(4):      # holding position: two solid lines on the apron side, two broken on the runway side
            vabs = HOLD - j * 0.3
            w, zt = taxi(vabs)
            va, vb = sorted((sd * vabs, sd * (vabs - 0.15)))
            if j < 2:
                mb.box(uc - w + 0.5, uc + w - 0.5, va, vb, zt - 0.01, zt + 0.035, "paint_yellow")
            else:
                x = uc - w + 0.5
                while x + 0.9 <= uc + w - 0.5:
                    mb.box(x, x + 0.9, va, vb, zt - 0.01, zt + 0.035, "paint_yellow")
                    x += 1.8
        if B.FITTINGS:
            w, zt = taxi(HOLD + 3.0)
            for sg in (-1.0, 1.0):
                self.guard_light(mb, uc + sg * w, sd * (HOLD + 3.0), zt + 0.3, (0.0, sd))
            w, zt = taxi(HOLD + 1.0)
            # the sign stands on the pavement edge, clear of the guard light on the kerb beside it
            self.sign(mb, uc + sd * (w - 2.0), sd * (HOLD + 1.0), zt, (0.0, sd), self.des_a + "-" + self.des_b, face="sign_red")
            vabs = FORM + 7.5
            while vabs < APRON_NEAR - 5.0:
                w, zt = taxi(vabs)
                for sg in (-1.0, 1.0):
                    self.elevated(mb, uc + sg * w, sd * vabs, "light_blue", zoff=0.3, z=zt + rise(uc + sg * w, vabs))
                self.inset(mb, uc + 0.5, sd * vabs, "light_green", "light_green", z=zt + rise(uc + 0.5, vabs))
                vabs += 15.0
        slope = (lv - ze) / (APRON_NEAR - FORM)
        phi = math.atan(slope * sd)
        M = self.Mroot @ Matrix.Translation((uc, sd * (FORM + APRON_NEAR) / 2, (ze + lv) / 2 - 0.5)) @ Matrix.Rotation(phi, 4, "X")
        # One box down the taxiway's middle. It does not cover the flare or follow the end's twist: tools/fit_colliders.py,
        # which tools/make_ksa_mod.py runs, lays boxes on the drawn pavement where this one is off it or missing.
        self.cols.append((M, (0, 0, 0), (TAXI_HALF, (APRON_NEAR - FORM) / 2 / math.cos(phi), 0.5), "taxiway", None, None))
        self.count("taxiway slope %", round(100 * slope, 2))
        # road ramp down to natural ground
        gaps = [(uc - TAXI_HALF - 2, uc + TAXI_HALF + 2, sd * APRON_NEAR - 3, sd * APRON_NEAR + 3)]
        ramp = self.find_ramp(rect, lv)
        if ramp is not None:
            D, px, py, nx, ny = ramp
            tx, ty = -ny, nx
            gaps.append((px - 7 - abs(nx) * 3, px + 7 + abs(nx) * 3, py - 7 - abs(ny) * 3, py + 7 + abs(ny) * 3))
            rs = []
            for k in range(int(D / 4.0) + 2):
                d = k * 4.0
                cx, cy, top = px + nx * d, py + ny * d, lv - 0.10 * d
                a, b = (cx - tx * 4.0, cy - ty * 4.0), (cx + tx * 4.0, cy + ty * 4.0)
                rs.append((a, b, top, min(self.g1(*a), self.g1(*b), top) - 1.0))
            for (a0, b0, t0, z0), (a1, b1, t1, z1) in zip(rs, rs[1:]):
                mb.hexa([(*a0, z0), (*a1, z1), (*b1, z1), (*b0, z0), (*a0, t0), (*a1, t1), (*b1, t1), (*b0, t0)], "concrete")
                mb.hexa([(*a0, t0), (*a1, t1), (*b1, t1), (*b0, t0), (*a0, t0 + 0.06), (*a1, t1 + 0.06), (*b1, t1 + 0.06), (*b0, t0 + 0.06)], "asphalt")
            self.count("apron access ramp m", round(D))
        else:
            print("Airfield apron: no access ramp reaches the ground within 240 m")
        tallest = self.walls(mb, rect, lv, gaps)
        self.count("apron border, tallest m", round(tallest, 1))

        def A(a, d):            # apron coordinates: a along the runway from the apron centre, d from the near edge
            return uc + a, sd * (APRON_NEAR + d)

        def pm(a0, a1, d0, d1, mat="paint_yellow", h=0.03):
            (ua, va), (ub, vb) = A(a0, d0), A(a1, d1)
            mb.box(min(ua, ub), max(ua, ub), min(va, vb), max(va, vb), lv, lv + h, mat)
        # phase 2/4: apron paint. Taxilane, three stands, helipad
        pm(-0.2, 0.2, 0.0, 62.0)
        pm(-150.0, 150.0, 61.8, 62.2)
        for a in (-110.0, 0.0, 110.0):
            pm(a - 0.2, a + 0.2, 62.0, 100.0)
            pm(a - 6.0, a + 6.0, 99.6, 100.4)
        pm(165.0, 195.0, 30.0, 30.5, "paint_white")
        pm(165.0, 195.0, 59.5, 60.0, "paint_white")
        pm(165.0, 165.5, 30.0, 60.0, "paint_white")
        pm(194.5, 195.0, 30.0, 60.0, "paint_white")
        pm(174.0, 175.5, 38.0, 52.0, "paint_white")
        pm(184.5, 186.0, 38.0, 52.0, "paint_white")
        pm(174.0, 186.0, 44.2, 45.8, "paint_white")
        if B.FITTINGS:
            for a in np.arange(-195.0, 196.0, 30.0):        # flush edge lights along the near edge
                ua, va = A(a, 1.5)
                col = "light_blue" if abs(a) > TAXI_HALF + 5 else "light_green"
                self.inset(mb, ua, va, col, col, z=lv)
            for a in np.arange(-190.0, 191.0, 47.5):        # slot drains
                pm(a - 0.3, a + 0.3, 8.0, 210.0, "grating", 0.012)
            self.apron_details(mb, A, pm, lv, ramp)
        ob = B.place(mb.mesh("Airfield_ApronPlatform"), "Airfield_ApronPlatform", self.c_apron, (self.Xc, self.Yc, 0.0), 0.0, self.yaw)
        self.apron_objs = [ob]
        M = self.Mroot @ Matrix.Translation((uc, (v0 + v1) / 2, lv - 0.3))
        self.cols.append((M, (0, 0, 0), (al / 2, aw / 2, 0.3), "apron deck", None, None))

        # buildings along the far edge, well outside the strip
        byaw = self.yaw if sd > 0 else self.yaw + math.pi

        def put(me, name, a, d, boxes=()):
            u, v = A(a, d)
            o = B.place(me, name, self.c_apron, self.W(u, v, lv), 0.0, byaw)
            self.apron_objs.append(o)
            Mb = Matrix.Translation(self.W(u, v, lv)) @ Matrix.Rotation(byaw, 4, "Z")
            for c, half, role in boxes:
                self.cols.append((Mb, c, half, role, None, None))
            return o
        put(self.build_hangar(), "Airfield_Hangar", -95.0, 122.0,
            [((-60.3, 42.5, 15.0), (0.5, 42.5, 15.0), "hangar wall"), ((60.3, 42.5, 15.0), (0.5, 42.5, 15.0), "hangar wall"),
             ((0.0, 84.7, 15.0), (60.0, 0.5, 15.0), "hangar wall"), ((0.0, 42.5, 31.0), (61.0, 43.0, 1.5), "hangar roof")])
        put(self.build_terminal(), "Airfield_OperationsBuilding", 68.0, 165.0, [((0.0, 20.0, 4.5), (40.0, 20.0, 4.5), "operations building")])
        put(self.build_tower(), "Airfield_ControlTower", 125.0, 190.0, [((0.0, 0.0, 17.0), (3.6, 3.6, 17.0), "control tower")])
        put(self.build_fire_station(), "Airfield_FireStation", 172.0, 172.0, [((0.0, 15.0, 4.0), (22.0, 15.0, 4.0), "fire station")])
        put(self.build_fuel_farm(), "Airfield_FuelFarm", 180.0, 95.0, [((0.0, 0.0, 0.6), (17.0, 13.0, 0.6), "fuel bund")])
        if B.FITTINGS:
            for k, a in enumerate((-204.0, -20.0, 204.0)):
                u, v = A(a, aw - 2.5)
                o = B.place(self.meshes["flood_mast"], f"Airfield_FloodlightMast_{k}", self.c_apron, self.W(u, v, lv), 0.0, byaw + math.pi)
                self.apron_objs.append(o)

    def apron_details(self, mb, A, pm, lv, ramp):
        """Phase 4 on the apron (owner 2026-11-16, item 14): green lead-in lights and yellow stop
        lights on the three stands, painted stand numbers and equipment boxes, a stand sign each,
        a security fence round the landside half with a sliding gate and a
        gatehouse where the access ramp arrives. Nothing here stands on a stand or the taxilane."""
        D, sd, uc = self.B.details, self.sd, self.uc
        al, aw = APRON_SIZE
        segs = dict(a=(0, 2.4, 3.55, 4.0), g=(0, 2.4, 1.78, 2.22), d=(0, 2.4, 0, 0.45), f=(0, 0.45, 2.0, 4.0),
                    b=(1.95, 2.4, 2.0, 4.0), e=(0, 0.45, 0, 2.0), c=(1.95, 2.4, 0, 2.0))
        for k, a in enumerate((-110.0, 0.0, 110.0)):
            for d in np.arange(66.0, 99.0, 8.0):
                u, v = A(a, d)
                self.inset(mb, u, v, "light_green", "light_green", z=lv)
            for da in (-4.5, -1.5, 1.5, 4.5):
                u, v = A(a + da, 101.2)
                self.inset(mb, u, v, "light_yellow", "light_yellow", z=lv)
            for key in SEG7[str(k + 1)]:                    # stand number, read from the taxilane
                xa, xb, da_, db_ = segs[key]
                pm(a + sd * (8.0 + xa), a + sd * (8.0 + xb), 92.0 + da_, 92.0 + db_)
            a0, a1 = a + sd * 16.0, a + sd * 24.0           # ground equipment box
            for (p, q, r, s_) in ((a0, a1, 80.0, 80.3), (a0, a1, 91.7, 92.0), (a0, a0 + sd * 0.3, 80.0, 92.0), (a1 - sd * 0.3, a1, 80.0, 92.0)):
                pm(p, q, r, s_, "paint_white")
            for j in range(4):
                pm(a0 + sd * (1.0 + j * 1.8), a0 + sd * (1.4 + j * 1.8), 81.0, 91.0, "paint_white")
            u, v = A(a - sd * 9.0, 102.5)
            self.sign(mb, u, v, lv, (0.0, -sd), str(k + 1), face="paint_yellow", ink="label")
        # fence round the landside half, gate and gatehouse at the ramp
        uA, uB = uc - al / 2 + 0.9, uc + al / 2 - 0.9
        vn, vf = sd * (APRON_NEAR + 112.0), sd * (APRON_NEAR + aw - 0.9)
        runs = [[(uA, vn), (uA, vf)], [(uA, vf), (uB, vf)], [(uB, vf), (uB, vn)]]
        if ramp is not None:
            _, px, py, nx, ny = ramp
            if abs(ny) > 0.5:
                runs[1:2] = [[(uA, vf), (px - 7.0, vf)], [(px + 7.0, vf), (uB, vf)]]
                D.sliding_gate(mb, (px - 7.0, vf, lv), (px + 7.0, vf, lv))
                D.gatehouse(mb, (px + 6.8, vf - sd * 7.0, lv), math.pi / 2)
            elif abs(py) > abs(vn) + 8.0:
                i, ue = (0, uA) if nx < 0 else (2, uB)
                pieces = [[(ue, vn), (ue, py - sd * 7.0)], [(ue, py + sd * 7.0), (ue, vf)]]
                runs[i:i + 1] = pieces
                D.sliding_gate(mb, (ue, py - 7.0, lv), (ue, py + 7.0, lv))
                D.gatehouse(mb, (ue - nx * 7.0, py - 6.8, lv), 0.0)
        for run in runs:
            D.security_fence(mb, [(u, v, lv) for u, v in run])
        self.count("apron security fence m", round(sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in runs)))

    # ------------------------------------------------------------ buildings (own frame: x along the apron, y away from the runway)
    def build_hangar(self):
        B = self.B
        mb = B.MB()
        W2, D, H, DH, DW = 60.0, 85.0, 30.0, 24.0, 50.0
        # The floor and the door rail are flush with the apron (2 and 3 cm): they were 0.15 and 0.30 m, two steps in
        # the way of a craft rolling in (owner, 2026-12-04). tools/flush_hangar_door.py does the same to an export
        # already written and finds them by these heights, so change both together.
        mb.box(-W2, W2, 0.0, D, 0.0, 0.02, "concrete")
        mb.box(-W2, W2, D - 0.6, D, 0.0, H, "building")
        for sg in (-1.0, 1.0):
            mb.box(min(sg * W2, sg * (W2 - 0.6)), max(sg * W2, sg * (W2 - 0.6)), 0.0, D, 0.0, H, "building")
            mb.box(min(sg * DW, sg * W2), max(sg * DW, sg * W2), 0.0, 0.6, 0.0, DH, "building")
        mb.box(-W2, W2, 0.0, 0.6, DH, H, "building_dark")
        mb.box(-W2, W2, 0.0, D, H, H + 0.4, "roof")
        # shallow ridge so the roof reads as pitched
        mb.hexa([(-W2, 0.0, H + 0.4), (W2, 0.0, H + 0.4), (W2, D, H + 0.4), (-W2, D, H + 0.4),
                 (-3.0, 0.0, H + 3.2), (3.0, 0.0, H + 3.2), (3.0, D, H + 3.2), (-3.0, D, H + 3.2)], "roof")
        # phase 3: external portal frames, door header truss, door leaves parked clear of the opening
        for y in np.arange(0.5, D, 14.0):
            for sg in (-1.0, 1.0):
                mb.ibeam((sg * (W2 + 0.9), y, 0.0), (sg * (W2 + 0.9), y, H + 0.6), 0.8, 1.0, "steel")
                mb.ibeam((sg * (W2 + 0.9), y, H + 0.6), (0.0, y, H + 3.6), 0.6, 1.0, "steel")
        mb.box(-W2 - 54.0, W2 + 54.0, -1.9, -0.2, DH + 0.2, DH + 1.4, "steel")
        for sg in (-1.0, 1.0):
            for k in range(2):
                xa = sg * (W2 + 2.0 + k * 26.0)
                xb = sg * (W2 + 27.0 + k * 26.0)
                y0 = -0.9 - k * 0.7
                mb.box(min(xa, xb), max(xa, xb), y0 - 0.25, y0 + 0.25, 0.03, DH + 0.2, "building_dark")
            for xp in (W2 + 28.0, W2 + 53.5):
                mb.ibeam((sg * xp, -1.0, 0.0), (sg * xp, -1.0, DH + 0.2), 0.6, 0.6, "steel")
        mb.box(-W2 - 54.0, W2 + 54.0, -1.9, -0.3, 0.0, 0.03, "concrete_dark")
        if B.FITTINGS:          # phase 4: roof vents, side door, wall lights
            for y in np.arange(12.0, D - 5, 18.0):
                mb.box(-2.0, 2.0, y - 3.0, y + 3.0, H + 3.2, H + 4.4, "steel_light")
            for x in np.arange(-45.0, 46.0, 30.0):
                mb.box(x - 0.6, x + 0.6, -0.15, 0.0, DH + 2.0, DH + 2.4, "light_white")
            B.details.hangar_extras(mb, W2, D, H, DH)
        return mb.mesh("MOD_Airfield_Hangar")

    def build_terminal(self):
        B = self.B
        mb = B.MB()
        mb.box(-40.0, 40.0, 0.0, 40.0, 0.0, 9.0, "building")
        mb.box(-40.3, 40.3, -0.3, 40.3, 9.0, 9.5, "roof")
        mb.box(-38.0, 38.0, -0.12, 0.0, 1.2, 4.2, "glass")
        mb.box(-38.0, 38.0, -0.12, 0.0, 5.6, 8.0, "glass")
        for x in np.arange(-38.0, 38.1, 9.5):       # phase 3: pilasters and a canopy over the entrance
            mb.box(x - 0.3, x + 0.3, -0.35, 0.0, 0.0, 9.0, "building_dark")
        mb.box(-9.0, 9.0, -6.0, 0.0, 4.4, 4.8, "roof")
        for x in (-8.5, 8.5):
            mb.cyl((x, -5.5, 0.0), (x, -5.5, 4.4), 0.2, "steel_light", seg=10)
        if B.FITTINGS:
            for x in np.arange(-30.0, 31.0, 20.0):
                mb.box(x - 2.0, x + 2.0, 14.0, 18.0, 9.5, 11.0, "steel_light")
            mb.cyl((30.0, 30.0, 9.5), (30.0, 30.0, 17.5), 0.12, "steel_light", seg=8)
            mb.cyl((30.0, 30.0, 13.5), (30.0, 30.0, 14.5), 1.6, "paint_white", r1=0.2, seg=16)
            B.details.terminal_extras(mb)
        return mb.mesh("MOD_Airfield_OperationsBuilding")

    def build_tower(self):
        B = self.B
        mb = B.MB()
        mb.box(-5.0, 5.0, -5.0, 5.0, 0.0, 4.0, "building")
        mb.box(-3.5, 3.5, -3.5, 3.5, 4.0, 30.0, "concrete")
        mb.hexa([(-3.5, -3.5, 27.0), (3.5, -3.5, 27.0), (3.5, 3.5, 27.0), (-3.5, 3.5, 27.0),
                 (-6.0, -6.0, 30.0), (6.0, -6.0, 30.0), (6.0, 6.0, 30.0), (-6.0, 6.0, 30.0)], "concrete")
        mb.box(-6.4, 6.4, -6.4, 6.4, 30.0, 30.4, "concrete_dark")
        mb.hexa([(-5.2, -5.2, 30.4), (5.2, -5.2, 30.4), (5.2, 5.2, 30.4), (-5.2, 5.2, 30.4),
                 (-6.0, -6.0, 34.2), (6.0, -6.0, 34.2), (6.0, 6.0, 34.2), (-6.0, 6.0, 34.2)], "glass")
        mb.box(-6.6, 6.6, -6.6, 6.6, 34.2, 34.7, "roof")
        for sx in (-1, 1):                         # phase 3: cab mullions
            for sy in (-1, 1):
                mb.beam((sx * 5.2, sy * 5.2, 30.4), (sx * 6.0, sy * 6.0, 34.2), 0.2, 0.2, "steel")
        if B.FITTINGS:
            for sx in (-1.0, 1.0):
                mb.beam((sx * 6.4, -6.4, 31.5), (sx * 6.4, 6.4, 31.5), 0.05, 0.05, "rail_yellow")
                mb.beam((-6.4, sx * 6.4, 31.5), (6.4, sx * 6.4, 31.5), 0.05, 0.05, "rail_yellow")
            mb.cyl((0, 0, 34.7), (0, 0, 40.0), 0.1, "steel_light", seg=8)
            mb.sphere((0, 0, 40.2), 0.3, "light_red", seg=10, rings=6)
            mb.cyl((3.0, 3.0, 34.7), (3.0, 3.0, 36.0), 0.9, "paint_white", seg=14)
            B.details.tower_extras(mb)
        return mb.mesh("MOD_Airfield_ControlTower")

    def build_fire_station(self):
        B = self.B
        mb = B.MB()
        mb.box(-22.0, 22.0, 0.0, 30.0, 0.0, 8.0, "building")
        mb.box(-22.3, 22.3, -0.3, 30.3, 8.0, 8.4, "roof")
        for k in range(4):
            x = -18.0 + k * 9.5
            mb.box(x, x + 7.5, -0.1, 0.0, 0.0, 6.0, "sign_red")
            mb.box(x - 0.3, x, -0.25, 0.0, 0.0, 6.4, "building_dark")
        mb.box(-22.0, 22.0, -14.0, 0.0, 0.0, 0.06, "concrete")
        if B.FITTINGS:
            mb.cyl((19.0, 26.0, 8.4), (19.0, 26.0, 14.0), 0.1, "steel_light", seg=8)
            mb.box(17.5, 20.5, 25.0, 27.0, 8.4, 9.6, "steel_light")
            B.details.fire_station_extras(mb)
        return mb.mesh("MOD_Airfield_FireStation")

    def build_fuel_farm(self):
        B = self.B
        mb = B.MB()
        mb.box(-17.0, 17.0, -13.0, 13.0, 0.0, 0.2, "concrete")
        for x0, x1, y0, y1 in ((-17.0, 17.0, -13.0, -12.5), (-17.0, 17.0, 12.5, 13.0), (-17.0, -16.5, -13.0, 13.0), (16.5, 17.0, -13.0, 13.0)):
            mb.box(x0, x1, y0, y1, 0.2, 1.4, "concrete_dark")
        for k in range(3):
            y = -8.0 + k * 8.0
            mb.cyl((-12.0, y, 3.4), (12.0, y, 3.4), 2.4, "tank", seg=24)
            for x in (-8.0, 8.0):
                mb.box(x - 0.5, x + 0.5, y - 2.0, y + 2.0, 0.2, 2.2, "concrete")
            if B.FITTINGS:
                mb.cyl((12.0, y, 3.4), (15.0, y, 3.4), 0.15, "steel_light", seg=8)
                mb.cyl((15.0, y, 3.4), (15.0, y, 0.5), 0.15, "steel_light", seg=8)
        if B.FITTINGS:
            mb.beam((15.0, -8.0, 0.5), (15.0, 8.0, 0.5), 0.3, 0.3, "steel_light")
            B.fence(mb, -19.0, 19.0, -15.0, 15.0, 0.0, 2.2)
            B.details.fuel_farm_extras(mb)
        return mb.mesh("MOD_Airfield_FuelFarm")

    # ------------------------------------------------------------ terrain round the airfield
    def terrain(self):
        """The main terrain mesh only covers the track corridor. This adds the ground round the
        airfield (natural heightmap, untouched), fine under the airfield and coarse elsewhere."""
        B = self.B
        T = B.SITE_T
        cs = [self.W(u, v, 0.0) for u in (-self.L / 2 - 700.0, self.L / 2 + 700.0) for v in (-450.0, 450.0, self.sd * 700.0)]
        xa, xb = min(c[0] for c in cs), max(c[0] for c in cs)
        ya, yb = min(c[1] for c in cs), max(c[1] for c in cs)
        main_x0, main_y = -2600.0, 5000.0
        X0 = xa - 900.0
        X1 = xb + 900.0 if xb + 900.0 > main_x0 else main_x0     # reach the main terrain's edge
        Y0, Y1 = ya - 900.0, yb + 900.0

        def axis(a0, a1, f0, f1):
            out, x = [], a0
            while x < a1:
                out.append(x)
                x += 10.0 if f0 <= x <= f1 else 40.0
            out.append(a1)
            return np.array(out)
        xs, ys = axis(X0, X1, xa, xb), axis(Y0, Y1, ya, yb)
        X, Y = np.meshgrid(xs, ys, indexing="ij")
        Z = T.natural(X.ravel(), Y.ravel())
        nx, ny = len(xs), len(ys)
        verts = np.column_stack([X.ravel(), Y.ravel(), Z]).astype(np.float32)
        i, j = np.meshgrid(np.arange(nx - 1), np.arange(ny - 1), indexing="ij")
        # leave out cells the main terrain already covers
        cx, cy = (xs[:-1] + xs[1:])[:, None] / 2, (ys[:-1] + ys[1:])[None, :] / 2
        keep = ~((cx > main_x0) & (np.abs(cy) < main_y))
        a = (i * ny + j)[keep]
        quads = np.column_stack([a, a + ny, a + ny + 1, a + 1]).astype(np.int32)
        me = bpy.data.meshes.new("Terrain_" + B.SITE_KEY + "_Airfield")
        me.vertices.add(len(verts))
        me.vertices.foreach_set("co", verts.ravel())
        me.loops.add(quads.size)
        me.loops.foreach_set("vertex_index", quads.ravel())
        me.polygons.add(len(quads))
        me.polygons.foreach_set("loop_start", np.arange(0, quads.size, 4, dtype=np.int32))
        me.update(calc_edges=True)
        me.validate()
        uvl = me.uv_layers.new(name="UVMap")
        uvs = verts[quads.ravel(), :2].astype(np.float32).ravel()
        try:
            uvl.uv.foreach_set("vector", uvs)
        except Exception:
            uvl.data.foreach_set("uv", uvs)
        try:
            me.shade_smooth()
        except AttributeError:
            pass
        me.materials.append(B.MAT["terrain"])
        B.place(me, me.name, self.asm.c_terrain)
        print(f"airfield terrain: {len(verts)} verts")

    # ------------------------------------------------------------ assembly, export groups, review cameras
    def finish(self):
        B = self.B
        groups = {}
        for k, mb in enumerate(self.mbs):
            name = f"Airfield_Runway_{k:02d}"
            ob = B.place(mb.mesh(name), name, self.c_rwy, (self.Xc, self.Yc, 0.0), 0.0, self.yaw)
            um = -self.L / 2 + (k + 0.5) * SEG_BAYS * 30.0
            cols = [(M, c, h, role) for M, c, h, role, u, v in self.cols if u is not None and abs(u - um) <= COLLIDER_REACH]
            groups[f"LC_Airfield_Runway_{k:02d}"] = dict(objs=[ob], anchor=self.W(um, 0.0, 0.0)[:2], colliders=cols)
        r = self.apron_rect
        groups["LC_Airfield_Apron"] = dict(
            objs=list(self.apron_objs), anchor=self.W((r[0] + r[1]) / 2, (r[2] + r[3]) / 2, 0.0)[:2],
            colliders=[(M, c, h, role) for M, c, h, role, u, v in self.cols if u is None])
        self.asm.extra_groups = groups
        T = B.SITE_T
        # working lights, in the track frame, for export_ksa (manifest.json "visual_aids")
        va = {}
        for kind, items in self.aids.items():
            va[kind] = [dict({k: v for k, v in it.items() if k != "uvz"}, xyz=self.W(*it["uvz"])) for it in items]
        va["approach_bearing_deg"] = {self.des_a: self.fit["heading_deg"], self.des_b: (self.fit["heading_deg"] + 180.0) % 360.0}
        self.asm.visual_aids = va
        info = bpy.data.objects.new("AirfieldInfo", None)
        info.location = self.W(0.0, 0.0, self.zc(0.0))
        self.coll.objects.link(info)
        lat, lon = T.to_latlon(self.Xc, self.Yc)
        f = self.fit
        info["centre_lat_lon"] = f"{lat:.5f}, {lon:.5f}"
        info["runway"] = f"{self.des_a}/{self.des_b}, {self.L:.0f} x {2 * RWY_HALF:.0f} m, {self.thr_b - self.thr_a:.0f} m between thresholds"
        info["heading_deg"] = f["heading_deg"]
        info["elevation_m"] = round(f["elev_mean_m"])
        info["max_slope_pct"] = f["slope_max_pct"]
        info["approach_slope_lights"] = "PAPI, 3 degrees: 3 deg 30', 3 deg 10', 2 deg 50', 2 deg 30' from the runway outwards; red below, white above"
        info["flashing_lights"] = "press play: approach flashers run towards the threshold twice a second, guard lights alternate"
        info["clear_approach_end"] = "/".join(n for n, ok in ((self.des_a, f["end_a_clear"]), (self.des_b, f["end_b_clear"])) if ok)
        info["fill_volume_million_m3"] = f["fill_volume_mm3"]
        info["distance_from_station_km"] = f["dist_station_km"]
        for k, v in self.stats.items():
            self.asm.count("airfield " + k, v)
        print(f"airfield: runway {info['runway']} at {info['centre_lat_lon']}, {info['elevation_m']} m, heading {f['heading_deg']} deg")

    def check_shots(self):
        """Review cameras (name, camera, target, lens) in world coordinates."""
        L, sd, uc, lv = self.L, self.sd, self.uc, self.alevel
        zb, z0 = self.zc(L / 2), self.zc(0.0)
        deck = [i for i, k in enumerate(self.kinds) if k == "deck"]
        emb = [i for i, k in enumerate(self.kinds) if k == "emb" and 8.0 < self.fill[i] < 15.0 and int(TURN_PAD[0] / 30) < i < self.nb - 6]
        shots = [("a1_airfield_overview", self.W(L / 2 + 1500.0, -sd * 900.0, zb + 700.0), self.W(0.0, sd * 100.0, z0), 30),
                 ("a2_threshold", self.W(L / 2 - 20.0, -70.0, zb + 40.0), self.W(L / 2 - 260.0, 0.0, zb), 30),
                 ("a4_apron", self.W(uc - 380.0, sd * 60.0, lv + 110.0), self.W(uc + 20.0, sd * 320.0, lv), 28),
                 ("a6_buildings", self.W(uc + 40.0, sd * 215.0, lv + 22.0), self.W(uc + 30.0, sd * 380.0, lv + 10.0), 24),
                 ("a7_taxiway", self.W(uc + 150.0, sd * 70.0, lv + 30.0), self.W(uc, sd * 130.0, lv), 30)]
        d, thr = (-1.0, self.thr_b) if self.fit["end_b_clear"] else (1.0, self.thr_a)
        pp = getattr(self, "papi", None) or dict(up=thr + d * AIM, side=d, top=self.zs(thr + d * AIM, FORM))
        up, zt, ps = pp["up"], pp["top"], pp["side"]
        ue = thr + d * 180.0
        end = thr - d * EMAS

        def glide(deg):
            return self.W(up - d * 700.0, ps * 58.5, zt + 0.65 + 700.0 * math.tan(math.radians(deg)))
        shots += [("a8_papi_units", self.W(up - d * 13.0, ps * 42.0, zt + 2.6), self.W(up, ps * 60.0, zt + 0.5), 35),
                  ("a9_papi_from_3deg", glide(3.0), self.W(up, ps * 58.5, zt + 0.65), 700),
                  ("a9b_papi_from_2deg", glide(2.2), self.W(up, ps * 58.5, zt + 0.65), 700),
                  ("a9c_papi_from_4deg", glide(4.0), self.W(up, ps * 58.5, zt + 0.65), 700),
                  ("a9d_papi_from_3deg20", glide(3.0 + 1.0 / 3.0), self.W(up, ps * 58.5, zt + 0.65), 700),
                  ("a10_edge_light", self.W(ue - d * 2.2, 29.4, self.zs(ue, 30.0) + 0.75), self.W(ue, 31.5, self.zs(ue, 31.5) + 0.2), 40),
                  ("a11_threshold_lights", self.W(thr - d * 13.0, -22.0, self.zc(thr) + 4.5), self.W(thr + d * 4.0, -34.0, self.zc(thr)), 28),
                  ("a12_taxiway_hold", self.W(uc + 26.0, sd * (HOLD + 26.0), lv + 5.0), self.W(uc - 6.0, sd * HOLD, lv - 1.0), 30),
                  ("a13_approach_lights", self.W(end - d * 20.0, -38.0, self.zc(end) + 12.0), self.W(end - d * 150.0, 0.0, self.zc(end) - 3.0), 30),
                  ("a14_centre_line", self.W(thr + d * 250.0, 3.0, self.zc(thr) + 2.2), self.W(thr + d * 420.0, 2.0, self.zc(thr)), 35)]
        if deck:
            u = float(self.s[deck[len(deck) // 2]])
            shots.append(("a3_deck_columns", self.W(u + 130.0, -200.0, self.zc(u) - 6.0), self.W(u - 20.0, 0.0, self.zc(u) - 12.0), 30))
        if emb:
            u = float(self.s[emb[len(emb) // 2]])
            shots.append(("a5_embankment", self.W(u - 90.0, -110.0, self.zc(u) + 4.0), self.W(u + 40.0, -30.0, self.zc(u) - 6.0), 30))
        return shots


def build(g, asm, meshes):
    af = Airfield(g, asm, meshes)
    af.runway()
    af.markings()
    af.fittings()
    af.apron()
    af.terrain()
    af.finish()
    return af
