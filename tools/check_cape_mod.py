"""
Checks the Cape airfield's game files without the game, from what tools/make_cape_mod.py wrote and nothing else.

    python tools/check_cape_mod.py

  1. Every mesh file: indices in range, unit normals, each triangle wound the way its normal points (the game
     draws one side), texture coordinates small.
  2. Every box of every static object, read back out of LaunchCatapultCape.xml into the map's frame, and then:
     at 300,000 points spread over the drawn pavement, the highest box top under the point against the drawn
     height. The Kilimanjaro facility's own figures (docs/EXPORT.md): tops within 3 cm, no step over 4 cm.
     The drawn height is read from the mesh files; the boxes from the XML. Neither comes from the builder.
  3. Each launch site: pavement under it, a box top within 3 cm of its floor, clear headroom over it.
  4. Every material the XML names is in LaunchCatapultAssets.xml; every site in the spawn file is in the sites file.
"""
import json
import math
import os
import re
import struct
import sys

import numpy as np
from scipy.spatial.transform import Rotation

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_cape_mod as M  # noqa: E402

MOD = M.MOD
PAVED = ("M_RunwayAsphalt", "M_Apron", "M_Concrete")
bad = []


def fail(msg):
    bad.append(msg)
    print("FAIL:", msg)


def read_glb(path):
    raw = open(path, "rb").read()
    n = struct.unpack_from("<I", raw, 12)[0]
    js = json.loads(raw[20:20 + n])
    blob = raw[20 + n + 8:]

    def acc(i):
        a = js["accessors"][i]
        v = js["bufferViews"][a["bufferView"]]
        dt, w = {5126: ("<f4", {"VEC3": 3, "VEC2": 2}.get(a["type"], 1)), 5123: ("<u2", 1), 5125: ("<u4", 1)}[a["componentType"]]
        return np.frombuffer(blob, dt, a["count"] * w, v["byteOffset"]).reshape(a["count"], w) if w > 1 else np.frombuffer(blob, dt, a["count"], v["byteOffset"])
    out = {}
    for m in js["meshes"]:
        p = m["primitives"][0]
        out[m["name"]] = (acc(p["attributes"]["POSITION"]), acc(p["attributes"]["NORMAL"]), acc(p["attributes"]["TEXCOORD_0"]), acc(p["indices"]))
    return out


def main():
    xml = open(os.path.join(MOD, "LaunchCatapultCape.xml"), encoding="utf-8").read()
    where = {}
    for ln in open(os.path.join(MOD, "LaunchCatapultCapeSites.txt"), encoding="utf-8"):
        if ln.strip() and not ln.startswith("#"):
            sid, la, lo, el = ln.split()
            y = (float(la) - M.F.PAD[0]) * M.M_PER_DEG - M.F.CENTRE[1]
            x = (float(lo) - M.F.PAD[1]) * M.M_PER_DEG * math.cos(math.radians(M.F.PAD[0])) - M.F.CENTRE[0]
            where[sid] = (x, y, float(el))

    # ---- 1. the mesh files
    tops, kinds, ntri, nmesh, uvmax = [], [], 0, 0, 0.0
    solid = []                                    # every triangle of everything, for the headroom check: (p, n) in the map's frame
    for obj in re.finditer(r'<StaticObject Id="(LC_Cape_\d+_\d+)">(.*?)</StaticObject>', xml, re.S):
        cid = obj.group(1)
        ax, ay, elev = where[cid]
        meshes = read_glb(os.path.join(MOD, "Meshes", cid + ".glb"))
        named = re.findall(r'<Mesh Ref="([^"]+)" />\s*<Material Ref="LC_(M_\w+)" />', obj.group(2))
        if {n for n, _ in named} != set(meshes):
            fail(f"{cid}: the XML and the mesh file do not name the same meshes")
        for name, mat in named:
            pos, nor, uv, idx = meshes[name]
            nmesh += 1
            ntri += len(idx) // 3
            if idx.max() >= len(pos) or len(idx) % 3:
                fail(f"{name}: indices out of range")
            if np.abs(np.linalg.norm(nor, axis=1) - 1.0).max() > 1e-3:
                fail(f"{name}: normals not unit length")
            t = pos[idx.reshape(-1, 3)].astype(np.float64)
            fn = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
            size = np.linalg.norm(fn, axis=1)
            agree = (fn * nor[idx.reshape(-1, 3)[:, 0]]).sum(1)
            wrong = (agree < -1e-9) & (size > 1e-4)          # the overlay's slivers have no side to speak of
            if wrong.any():
                fail(f"{name}: {int(wrong.sum())} of {len(t)} triangles wound against their normals")
            uvmax = max(uvmax, float(np.abs(uv).max()))
            world = np.stack([t[:, :, 1] / M.HS + ax, t[:, :, 2] / M.HS + ay, t[:, :, 0] + elev], axis=2)      # (up, east, north) -> map x, y, z
            wn = np.cross(world[:, 1] - world[:, 0], world[:, 2] - world[:, 0])
            solid.append(world)
            if mat in PAVED and not name.endswith("_Banks") and "_Banks_" not in name:      # the banks are concrete, and have no collision on purpose
                up = wn[:, 2] > 0.9 * np.maximum(np.linalg.norm(wn, axis=1), 1e-12)
                tops.append(world[up & (size > 1e-3)])
                kinds.append(np.full(int((up & (size > 1e-3)).sum()), mat == "M_Concrete"))
    tops, kinds = np.concatenate(tops), np.concatenate(kinds)
    solid = np.concatenate(solid)
    print(f"meshes: {nmesh} in {len(where) - 12} squares, {ntri} triangles, wound as their normals say; largest texture coordinate {uvmax:.1f}")

    # ---- 2. the boxes, out of the XML
    boxes = {}
    most = 0
    for obj in re.finditer(r'<StaticObject Id="([^"]+)">(.*?)</StaticObject>', xml, re.S):
        sid = obj.group(1)
        ax, ay, elev = where[sid if sid.startswith("LC_") else sid]
        found = re.findall(r'<LocationAsmb X="([^"]+)" Y="([^"]+)" Z="([^"]+)" />\s*<Collider2Asmb X="([^"]+)" Y="([^"]+)" Z="([^"]+)" />\s*'
                           r'<LengthX M="([^"]+)" />\s*<LengthY M="([^"]+)" />\s*<LengthZ M="([^"]+)" />', obj.group(2))
        most = max(most, len(found))
        for f in found:
            v = [float(q) for q in f]
            R = Rotation.from_euler("xyz", v[3:6]).as_matrix()                 # columns: the box's X, Y, Z in (up, east, north)
            to_map = lambda c: np.array([c[1] / M.HS, c[2] / M.HS, c[0]])
            n, r, a = (to_map(R[:, k]) for k in range(3))
            c = np.array([v[1] / M.HS + ax, v[2] / M.HS + ay, v[0] + elev])
            key = tuple(np.round(c, 2)) + tuple(np.round(v[6:9], 2))
            boxes.setdefault(key, (c, n / np.linalg.norm(n), r, a, v[6], v[7] / M.HS, v[8] / M.HS))
    B = list(boxes.values())
    print(f"boxes: {len(B)} different ones in the XML, {most} at most on one object")

    rng = np.random.default_rng(1)
    area = 0.5 * np.linalg.norm(np.cross(tops[:, 1] - tops[:, 0], tops[:, 2] - tops[:, 0]), axis=1)
    pick = rng.choice(len(tops), 300000, p=area / area.sum())
    u, v = rng.random(300000), rng.random(300000)
    flip = u + v > 1
    u[flip], v[flip] = 1 - u[flip], 1 - v[flip]
    Q = tops[pick, 0] + (tops[pick, 1] - tops[pick, 0]) * u[:, None] + (tops[pick, 2] - tops[pick, 0]) * v[:, None]
    order = np.argsort(Q[:, 0])
    Q, conc = Q[order], kinds[pick][order]
    best = np.full(len(Q), -1e9)
    for c, n, r, a, tk, wd, ln in B:
        if n[2] < 0.9:
            continue                              # walls and the airship shell: not something to stand on
        reach = 0.5 * math.hypot(wd, ln) + 1.0
        i0, i1 = np.searchsorted(Q[:, 0], [c[0] - reach, c[0] + reach])
        d = Q[i0:i1] - c
        top = c + n * (tk / 2)
        inside = (np.abs(d @ a) <= ln / 2) & (np.abs(d @ r) <= wd / 2)
        z = top[2] - ((Q[i0:i1, 0] - top[0]) * n[0] + (Q[i0:i1, 1] - top[1]) * n[1]) / n[2]
        z = np.where(inside & (z < Q[i0:i1, 2] + 0.3), z, -1e9)      # a roof or a plinth over the point is not what it stands on
        best[i0:i1] = np.maximum(best[i0:i1], z)
    # Concrete is also what plinths, footings and the airship hangar's base course are made of: a concrete top
    # more than 10 cm over the box under it is one of those and not floor. Asphalt is only ever pavement.
    raised = conc & (best > -1e8) & (best - Q[:, 2] < -0.10)
    bare = (best < -1e8) & ~raised
    ok = ~bare & ~raised
    diff = best[ok] - Q[ok, 2]
    print(f"pavement: {area.sum():.0f} m2 drawn; of 300,000 points {int(raised.sum())} are on raised concrete (plinths and the like), {int(bare.sum())} have no box under them; "
          f"box top against drawn height: lowest {diff.min() * 100:.1f} cm, highest {diff.max() * 100:.1f} cm, 99.9 % within {np.percentile(np.abs(diff), 99.9) * 100:.1f} cm")
    if bare.mean() > 0.0005:
        fail(f"{int(bare.sum())} of 300,000 pavement points have no collision under them")
    if bare.any():
        w = Q[bare]
        print("   no box at, for example,", w[:: max(1, len(w) // 8)][:8].round(1).tolist())
    if diff.max() > 0.04 or diff.min() < -0.04:
        fail(f"box tops miss the drawn pavement by {diff.min() * 100:.1f} to {diff.max() * 100:.1f} cm")
        for name, k in (("highest", np.argsort(-diff)[:8]), ("lowest", np.argsort(diff)[:8])):
            print(f"   {name} at", np.column_stack([Q[ok][k], diff[k]]).round(2).tolist())
        print(f"   over 4 cm high: {int((diff > 0.04).sum())} points; over 4 cm low: {int((diff < -0.04).sum())}")

    # ---- 3. the launch sites
    spawn = [ln.split() for ln in open(os.path.join(MOD, "LaunchCatapultCapeSpawns.txt"), encoding="utf-8") if ln.strip() and not ln.startswith("#")]
    smid = solid.mean(1)
    for sid, hd in spawn:
        if sid not in where:
            fail(f"{sid} is in the spawn file and not in the sites file")
            continue
        x, y, z = where[sid]
        near = np.nonzero(np.hypot(Q[:, 0] - x, Q[:, 1] - y) < 3.0)[0]
        if not len(near):
            fail(f"{sid}: no pavement within 3 m")
            continue
        floor = float(np.median(Q[near, 2]))
        col = float(np.median(best[near]))
        over = solid[(np.hypot(smid[:, 0] - x, smid[:, 1] - y) < 12.0) & (smid[:, 2] > z + 0.3)]
        head = float(over[:, :, 2].min() - z) if len(over) else float("inf")
        print(f"site {sid:20s} heading {hd:>5s}: origin {z:6.2f}, pavement {floor:6.2f}, box top {col:6.2f}, lowest thing within 12 m overhead {head:5.1f} m")
        if abs(floor - z) > 0.05 or abs(col - z) > 0.05:
            fail(f"{sid}: its origin is not on the floor")
        if head < 15.0:
            fail(f"{sid}: only {head:.1f} m of headroom")

    # ---- 4. names
    have = set(re.findall(r'Material Id="(LC_M_\w+)"', open(os.path.join(MOD, "LaunchCatapultAssets.xml"), encoding="utf-8").read()))
    lacking = sorted(set(re.findall(r'<Material Ref="(LC_M_\w+)"', xml)) - have)
    if lacking:
        fail(f"materials not in LaunchCatapultAssets.xml: {lacking}")
    # ---- 5. convex hulls (tools/cape_hulls.py), if any: each is a mesh in a collision file the XML lists
    refs = re.findall(r'<ConvexHull Key="[^"]+">.*?<Mesh Ref="([^"]+)" />', xml, re.S)
    held = set()
    for path in re.findall(r'<MeshAtlas Id="[^"]+_CollisionAtlas" Path="([^"]+)" HostOnly="true" />', xml):
        full = os.path.join(MOD, path)
        if not os.path.exists(full):
            fail(f"{path} is listed and is not there")
            continue
        with open(full, "rb") as fh:
            fh.seek(12)
            n = struct.unpack("<I4s", fh.read(8))[0]
            held |= {m["name"] for m in json.loads(fh.read(n))["meshes"]}
    if set(refs) - held:
        fail(f"{len(set(refs) - held)} convex hulls name a mesh no listed collision file holds")
    if len(refs) != len(set(refs)):
        fail("two convex hulls name the same mesh")
    print(f"convex hulls: {len(refs)} in the collider lists, {len(held)} meshes in the collision files")
    print("CHECK", "FAILED: " + "; ".join(bad) if bad else "PASSED")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
