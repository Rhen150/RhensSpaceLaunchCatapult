"""
Puts the Cape airfield in the game: meshes, collision boxes, a launch site in each hangar and on each runway,
and the tree clearing.

    blender --background --factory-startup -t 2 --python blender/cape_airfield.py -- --dump export_cape_c
    python tools/make_cape_mod.py
    ./tools/deploy.sh

blender/cape_airfield.py builds the model and writes export_cape_c/model.npz (every triangle, by material, with
its normal and its texture coordinates in metres) and export_cape_c/model.json (collision boxes, launch sites,
clearing circles, each material's tile size). This file only cuts that into the game's pieces. docs/CAPE_AIRFIELD.md
has the owner's words and the design; docs/EXPORT.md, "A second site", has what the game needs of the files.

It writes into src/LaunchCatapult, beside the Kilimanjaro facility's files and touching none of them:

    Meshes/LC_Cape_<ix>_<iy>.glb      one per 400 m square of ground that has anything on it
    LaunchCatapultCape.xml            their static objects, and the launch sites' (listed in mod.toml)
    LaunchCatapultCapeSites.txt       where each stands (read by StaticSites.cs after LaunchCatapultSites.txt)
    LaunchCatapultCapeSpawns.txt      the launch sites and the way a craft faces on each (Cape.cs)
    LaunchCatapultCapeClear.txt       circles the game clears of trees and grass (Clutter.cs)
    Meshes/LC_Cape_<..>_Col.glb       convex hulls, only if export_cape_c/hulls.json is there (see "Hulls")

Why squares. The game collides a craft's body with one static object, the launch-pad landmark nearest to it
and within 300 m (EXPORT.md, "Into the game"). A 400 m square's corners are 283 m from its middle, and each
square carries every box within REACH of its middle, so whichever square is nearest has the pavement under
the craft. The launch sites are landmarks too and can be the nearest, so each carries the boxes round it.

The frame of a static object is x up, y east, z north, metres from its anchor. The layout is drawn on the
flat map the ground was sampled on (111,320 m to a degree), so horizontal distances are scaled by HS on the
way in, as blender/build_concept.py does for the Kilimanjaro facility.

The materials are the Kilimanjaro facility's own (LaunchCatapultAssets.xml): the build borrows them from
build_concept.py by name, and this file stops if the model uses one the game does not have. A texture repeats
every `tile` metres, the same figure the Kilimanjaro export divides by, so the asphalt here is the asphalt there.
Rerunning tools/make_ksa_mod.py keeps Meshes/LC_Cape_*.glb.

Hulls. tools/cape_hulls.py (CoACD) may leave export_cape_c/hulls.json: convex hulls for buildings, and the boxes
they stand in for. If the file is there and was made from this dump (its stamp), those boxes are left out and
each hull is written to every square and launch site it is within reach of, the way a box is: a
<ConvexHull> in the object's collider list, its corners in Meshes/<object>_Col.glb (a launch site's is
LC_Cape_Site_<id>_Col.glb), and a HostOnly MeshAtlas line, all as tools/hull_colliders.py writes them for
Kilimanjaro (its header has what the game reads). Every copy goes through the game's own physics library first
(tools/hullcheck); one it refuses is tried with fewer corners, and if it is still refused this stops before
anything is written. Delete hulls.json and run this again to have the boxes back.

A mesh is cut into parts of at most PART triangles so that every part's indices fit 16 bits, which is all the
placeholder proved the game reads from a file written here.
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
import cape_airfield_fit as F  # noqa: E402

ROOT = F.ROOT
MOD = os.path.join(ROOT, "src", "LaunchCatapult")
SRC = os.path.join(ROOT, "export_cape_c")
CELL = 400.0            # the squares' side, map m
REACH = 350.0           # a square carries the boxes this near its middle: 283 m to its corner, and the 60 m EXPORT.md found a neighbour needs
SITE_REACH = 250.0      # the same for a launch site
PART = 21845            # triangles to a mesh part: 65,535 vertices before any are shared
M_PER_DEG = 111320.0
HS = (6371000.0 + 10.0) * math.pi / 180.0 / M_PER_DEG       # true metres per map metre at the site's height
SPAWN_GAP = 0.5         # a new craft's reference point over the floor (as Runway.cs)


def latlon(x, y):
    return (F.PAD[0] + (F.CENTRE[1] + y) / M_PER_DEG, F.PAD[1] + (F.CENTRE[0] + x) / (M_PER_DEG * math.cos(math.radians(F.PAD[0]))))


def write_glb(path, meshes):
    """meshes: [(name, positions (n, 3), normals (n, 3), uvs (n, 2), indices (m,))]."""
    js = dict(asset=dict(generator="tools/make_cape_mod.py", version="2.0"), scene=0, scenes=[dict(name="Scene", nodes=list(range(len(meshes))))],
              nodes=[], meshes=[], accessors=[], bufferViews=[], buffers=[])
    blob = bytearray()

    def view(arr, target, **acc):
        data = arr.tobytes()
        js["bufferViews"].append(dict(buffer=0, byteLength=len(data), byteOffset=len(blob), target=target))
        blob.extend(data + b"\0" * (-len(data) % 4))
        js["accessors"].append(dict(bufferView=len(js["bufferViews"]) - 1, count=len(arr), **acc))
        return len(js["accessors"]) - 1
    for k, (name, pos, nor, uv, idx) in enumerate(meshes):
        pos, nor, uv, idx = pos.astype("<f4"), nor.astype("<f4"), uv.astype("<f4"), idx.astype("<u2")
        prim = dict(attributes=dict(POSITION=view(pos, 34962, componentType=5126, type="VEC3", min=pos.min(0).tolist(), max=pos.max(0).tolist()),
                                    NORMAL=view(nor, 34962, componentType=5126, type="VEC3"), TEXCOORD_0=view(uv, 34962, componentType=5126, type="VEC2")),
                    indices=view(idx, 34963, componentType=5123, type="SCALAR"))
        js["meshes"].append(dict(name=name, primitives=[prim]))
        js["nodes"].append(dict(name=name, mesh=k))
    js["buffers"].append(dict(byteLength=len(blob)))
    body = json.dumps(js, separators=(",", ":")).encode("utf-8")
    body += b" " * (-len(body) % 4)
    with open(path, "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(body) + 8 + len(blob)))
        f.write(struct.pack("<I4s", len(body), b"JSON") + body)
        f.write(struct.pack("<I4s", len(blob), b"BIN\0") + bytes(blob))


def share(pos, nor, uv):
    """Three vertices to a triangle in, shared vertices and their indices out."""
    rows = np.ascontiguousarray(np.column_stack([pos, nor, uv]).astype("<f4"))
    _u, first, inv = np.unique(rows.view([("", rows.dtype)] * rows.shape[1]), return_index=True, return_inverse=True)
    return pos[first], nor[first], uv[first], inv.ravel()


def box_xml(k, b, ax, ay, elev):
    """One box in a static object's frame. The box's own X is its normal, Y its right, Z its length."""
    c, a, r, n = (np.array(b[q], float) for q in "carn")
    c = c - n * (b["thick"] / 2)                                  # model.json gives the middle of the top face
    ksa = lambda v: np.array([v[2], v[0], v[1]])                    # (east, north, up) -> (up, east, north)
    e = Rotation.from_matrix(np.column_stack([ksa(n), ksa(r), ksa(a)])).as_euler("xyz")       # Blender's "XYZ", which is Collider2Asmb's order
    true = lambda v, ln: ln * float(np.linalg.norm([v[0] * HS, v[1] * HS, v[2]]))             # a map length along v, in true metres
    q = lambda v: f"{v:.4f}".rstrip("0").rstrip(".") if abs(v) > 5e-5 else "0"
    return [f'          <Box Key="Box{k}">',
            f'            <LocationAsmb X="{q(c[2] - elev)}" Y="{q((c[0] - ax) * HS)}" Z="{q((c[1] - ay) * HS)}" />',
            f'            <Collider2Asmb X="{q(e[0])}" Y="{q(e[1])}" Z="{q(e[2])}" />',
            f'            <LengthX M="{q(true(n, b["thick"]))}" />', f'            <LengthY M="{q(true(r, b["width"]))}" />', f'            <LengthZ M="{q(true(a, b["length"]))}" />', "          </Box>"]


def read_hulls(nboxes):
    """export_cape_c/hulls.json if it belongs to this dump: (hulls as map-frame corners, the boxes they replace)."""
    path = os.path.join(SRC, "hulls.json")
    if not os.path.exists(path):
        return [], set()
    import cape_hulls
    d = json.load(open(path))
    if d.get("stamp") != cape_hulls.stamp():
        print("make_cape_mod: export_cape_c/hulls.json was made from another dump of the model; NOT used (run tools/cape_hulls.py again)")
        return [], set()
    gone = set(d["gone"])
    if gone and max(gone) >= nboxes:
        raise SystemExit("make_cape_mod: hulls.json names boxes the model does not have")
    return [np.array(h, float) for h in d["hulls"]], gone


def hull_copies(hulls, anchors):
    """Every hull for every object it is in reach of, in that object's frame, and passed by the game's physics:
    {object id: [(mesh name, corners, triangles)]}. anchors: [(object id, x, y, height, reach)]."""
    if not hulls:
        return {}
    import hull_colliders as H
    per = {}
    for oid, ax, ay, elev, reach in anchors:
        for n, W in enumerate(hulls):
            if np.hypot(W[:, 0] - ax, W[:, 1] - ay).min() < reach:
                local = np.column_stack([W[:, 2] - elev, (W[:, 0] - ax) * HS, (W[:, 1] - ay) * HS])
                per.setdefault(oid, []).append([f"_ColMesh_{oid}__{n}", local, None])
    for most in (H.MOST_POINTS, 16, 8):
        todo = [c for cs in per.values() for c in cs if c[2] is None]
        for c in todo:
            got = H.hull_of(c[1], most)
            if got is None:
                raise SystemExit(f"make_cape_mod: {c[0]} is not a solid")
            c[1], c[2] = got
        bad = H.refused([(c[0], c[1]) for c in todo]) if todo else set()
        if not bad:
            break
        for c in todo:
            if c[0] in bad:
                print(f"make_cape_mod: {c[0]}: the game refuses it with {len(c[1])} corners" + ("; trying fewer" if most > 8 else ""))
                c[2] = None
    left = [c[0] for cs in per.values() for c in cs if c[2] is None]
    if left:
        raise SystemExit(f"make_cape_mod: the game refuses {len(left)} hulls at any corner count ({left[:5]}); nothing written. "
                         "Delete export_cape_c/hulls.json to go back to the boxes.")
    return {oid: [tuple(c) for c in cs] for oid, cs in per.items()}


def main():
    info = json.load(open(os.path.join(SRC, "model.json"), encoding="utf-8"))
    tri = np.load(os.path.join(SRC, "model.npz"))
    hulls, gone = read_hulls(len(info["boxes"]))
    have = set(re.findall(r'Material Id="LC_(M_\w+)"', open(os.path.join(MOD, "LaunchCatapultAssets.xml"), encoding="utf-8").read()))
    lacking = sorted({m.split("+")[0] for m in info["materials"]} - have)
    if lacking:
        raise SystemExit(f"make_cape_mod: LaunchCatapultAssets.xml has no material for {lacking}")
    g = F.Ground()
    os.makedirs(os.path.join(MOD, "Meshes"), exist_ok=True)

    # ---- the drawing, by square
    cells = {}
    # A material on a wide texture set (tools/make_wide_textures.py) has a texture K of its tiles across: the
    # baked textures' index says which, and the Kilimanjaro meshes are divided by the same K (tools/wide_uv.py).
    wide = {n: t.get("wide", 1) for n, t in json.load(open(os.path.join(MOD, "Textures", "index.json"))).items()}
    for mat, m in info["materials"].items():
        p, n, t = (tri[f"{mat}|{q}"].astype(np.float64) for q in "pnt")
        area = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1)
        keep = area > 1e-10
        p, n, t = p[keep], n[keep], t[keep] / (m["tile"] * wide.get(mat.split("+")[0], 1))
        key = np.floor(p.mean(1)[:, :2] / CELL).astype(int)
        for ix, iy in np.unique(key, axis=0):
            sel = (key[:, 0] == ix) & (key[:, 1] == iy)
            cells.setdefault((int(ix), int(iy)), {})[mat] = (p[sel], n[sel], t[sel])
    ix0, iy0 = min(k[0] for k in cells), min(k[1] for k in cells)
    all_boxes = info["boxes"]
    centres = np.array([b["c"][:2] for b in all_boxes])
    live = np.array([i not in gone for i in range(len(all_boxes))])
    site_file = lambda sid: f"LC_Cape_Site_{sid}"                  # a launch site's hull file: LC_Cape_ so that it is this tool's to delete
    anchors = [(sid, sx, sy, sz, SITE_REACH) for sid, sx, sy, sz, _ in info["sites"]]
    anchors += [(f"LC_Cape_{ix - ix0:02d}_{iy - iy0:02d}", (ix + 0.5) * CELL, (iy + 0.5) * CELL, round(float(g.at((ix + 0.5) * CELL, (iy + 0.5) * CELL)), 2), REACH)
                for ix, iy in sorted(cells)]
    copies = hull_copies(hulls, anchors)                           # stops here, before a file is touched, if the game refuses one
    for f in os.listdir(os.path.join(MOD, "Meshes")):
        if f.startswith("LC_Cape_"):
            os.remove(os.path.join(MOD, "Meshes", f))
    if copies:
        import hull_colliders as H
        for oid, cs in copies.items():
            stem = oid if oid.startswith("LC_Cape_") else site_file(oid)
            H.write_glb(os.path.join(MOD, "Meshes", stem + "_Col.glb"), cs)
    x = ['<?xml version="1.0" encoding="utf-8"?>', "<!-- Written by tools/make_cape_mod.py. Do not edit by hand. -->", "<Assets>"]
    objs, site_lines, nbox, ntri, nvert, most = [], [], 0, 0, 0, 0

    def colliders(oid, ax, ay, elev, reach):
        near = np.nonzero((np.hypot(centres[:, 0] - ax, centres[:, 1] - ay) < reach) & live)[0]
        mine = copies.get(oid, [])
        if not len(near) and not mine:
            return [], 0
        out = ["    <Colliders>", '      <Collider Key="Collider1">', "        <Colliders>"]
        for k, i in enumerate(near):
            out += box_xml(k + 1, all_boxes[i], ax, ay, elev)
        for k, (name, _, _) in enumerate(mine):
            out += [f'          <ConvexHull Key="Hull{k + 1}">', '            <LocationAsmb X="0" Y="0" Z="0" />', '            <Collider2Asmb X="0" Y="0" Z="0" />',
                    f'            <Mesh Ref="{name}" />', "          </ConvexHull>"]
        if mine:
            stem = oid if oid.startswith("LC_Cape_") else site_file(oid)
            x.append(f'  <MeshAtlas Id="{stem}_CollisionAtlas" Path="Meshes/{stem}_Col.glb" HostOnly="true" />')
        return out + ["        </Colliders>", "      </Collider>", "    </Colliders>"], len(near)
    spawns = info["sites"]
    for sid, sx, sy, sz, hd in spawns:                             # first: the first landmark whose footprint holds a point decides the spawn height
        col, k = colliders(sid, sx, sy, sz, SITE_REACH)
        nbox += k
        most = max(most, k)
        objs += [f'  <StaticObject Id="{sid}">'] + col + ['    <GroundOffset M="0" />', f'    <SurfaceHeight M="{SPAWN_GAP}" />', '    <FootprintRadius M="40" />', "  </StaticObject>"]
        la, lo = latlon(sx, sy)
        site_lines.append(f"{sid} {la:.9f} {lo:.9f} {sz:.2f}")
    for (ix, iy), mats in sorted(cells.items()):
        cid = f"LC_Cape_{ix - ix0:02d}_{iy - iy0:02d}"
        ax, ay = (ix + 0.5) * CELL, (iy + 0.5) * CELL
        elev = round(float(g.at(ax, ay)), 2)
        meshes, models = [], ["    <PartModels>"]
        for mat, (p, n, t) in sorted(mats.items()):
            t = t - np.round(t.mean(1))[:, None, :]              # whole repeats off each triangle: the same picture, small numbers
            # "M_Concrete+Banks" (the dump's name for what is concrete but not floor) is material M_Concrete in a
            # mesh named ..._Banks
            mat, tag = (mat.split("+") + [""])[:2]
            for part, a in enumerate(range(0, len(p), PART)):
                pp, nn, tt = (v[a:a + PART].reshape(-1, v.shape[2]) for v in (p, n, t))
                pos = np.column_stack([pp[:, 2] - elev, (pp[:, 0] - ax) * HS, (pp[:, 1] - ay) * HS])
                name = f"{cid}__{mat}" + (f"_{tag}" if tag else "") + (f"_{part + 1}" if part else "")
                mesh = share(pos, np.column_stack([nn[:, 2], nn[:, 0], nn[:, 1]]), tt)
                meshes.append((name, *mesh))
                models += [f'      <PartModel Key="{name}_Model">', f'        <Mesh Ref="{name}" />', f'        <Material Ref="LC_{mat}" />', "      </PartModel>"]
                nvert += len(mesh[0])
            ntri += len(p)
        write_glb(os.path.join(MOD, "Meshes", cid + ".glb"), meshes)
        x.append(f'  <MeshAtlas Id="{cid}_MeshAtlas" Path="Meshes/{cid}.glb" />')
        col, k = colliders(cid, ax, ay, elev, REACH)
        nbox += k
        most = max(most, k)
        objs += [f'  <StaticObject Id="{cid}">'] + models + ["    </PartModels>"] + col + ['    <GroundOffset M="0" />', '    <SurfaceHeight M="0" />', '    <FootprintRadius M="1" />', "  </StaticObject>"]
        la, lo = latlon(ax, ay)
        site_lines.append(f"{cid} {la:.9f} {lo:.9f} {elev:.2f}")
    put = lambda name, lines: open(os.path.join(MOD, name), "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")
    put("LaunchCatapultCape.xml", x + objs + ["</Assets>"])
    put("LaunchCatapultCapeSites.txt", ["# id latitude_deg longitude_deg origin_height_above_sea_level_m   (tools/make_cape_mod.py; the launch sites first)"] + site_lines)
    put("LaunchCatapultCapeSpawns.txt", ["# The Cape airfield's launch sites (tools/make_cape_mod.py; read by src/LaunchCatapult/Cape.cs).",
                                         "# id heading_deg: a new craft there is laid on its wheels facing this way, on the static object's origin, which is the floor."]
        + [f"{sid} {hd:.1f}" for sid, _, _, _, hd in spawns])
    lines = ["# Ground clutter clearing for the Cape airfield (tools/make_cape_mod.py; read by src/LaunchCatapult/Clutter.cs after LaunchCatapultClear.txt).",
             "# One circle per line: latitude_deg longitude_deg radius_m."]
    for cx, cy, r in info["clear"]:
        la, lo = latlon(cx, cy)
        lines.append(f"{la:.9f} {lo:.9f} {r:.1f}")
    put("LaunchCatapultCapeClear.txt", lines)
    size = sum(os.path.getsize(os.path.join(MOD, "Meshes", f)) for f in os.listdir(os.path.join(MOD, "Meshes")) if f.startswith("LC_Cape_"))
    print(f"make_cape_mod: {len(cells)} squares, {ntri} triangles on {nvert} vertices, {size / 1e6:.1f} MB; {len(spawns)} launch sites; "
          f"{int(live.sum())} boxes ({nbox} with the copies, {most} at most on one object); {len(info['clear'])} clearing circles")
    if hulls:
        print(f"make_cape_mod: {len(hulls)} convex hulls in place of {len(gone)} boxes ({sum(len(c) for c in copies.values())} with the copies, in {len(copies)} objects), from export_cape_c/hulls.json")
    print("wrote LaunchCatapultCape.xml, LaunchCatapultCapeSites.txt, LaunchCatapultCapeSpawns.txt, LaunchCatapultCapeClear.txt and Meshes/LC_Cape_*.glb in", os.path.relpath(MOD, ROOT))


if __name__ == "__main__":
    main()
