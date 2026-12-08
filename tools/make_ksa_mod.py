"""
Turns a Blender export (blender/build_concept.py --export) into the files KSA loads, inside the
mod's source folder src/LaunchCatapult/:

    Meshes/<object>.glb          one glTF mesh per material, named <object>__<material>
    Textures/                    per material: colour, normal, and AO/roughness/metal packed as KSA wants
    LaunchCatapultAssets.xml     MeshAtlas, PbrMaterial and StaticObject entries
    LaunchCatapultSites.txt      id, latitude, longitude, origin height: the mod adds one launch-pad
                                 Landmark per line to Earth (src/LaunchCatapult/StaticSites.cs)
    LaunchCatapultTrack.txt      the path the sled runs and its numbers (src/LaunchCatapult/Sled.cs)
    LaunchCatapultSledGhost.txt  the sled as one mesh in its own axes, drawn see-through in the vehicle
                                 editor (src/LaunchCatapult/EditorGhost.cs)
    LaunchCatapultClear.txt      where the game's ground clutter (trees, shrubs, grass) must not grow:
                                 circles covering every object's plan footprint plus a margin
                                 (src/LaunchCatapult/Clutter.cs)

The sled's three units (LC_Carrier_0..2) are written as StaticObjects with no landmark, so the game loads its meshes
and materials and draws nothing; the mod draws it where the sled is.

    python tools/make_ksa_mod.py --export export_kilimanjaro_ksa [--only LC_Station,LC_Track_00] [--tex 1024]

Why it is shaped this way (KSA build 2026.9, read from the game's code and its own launch pad):
- KSA draws only the first primitive of a glTF mesh, and a PartModel holds one mesh and one
  material. Blender writes one mesh with a primitive per material, so each primitive is moved into
  a mesh of its own here (the binary part of the file is left as it is).
- Mesh ids are the glTF mesh names and are global across all mods, hence the long names.
- A StaticObject may hold any number of PartModels and Colliders directly; sub-objects are not needed.
- Only a Landmark with IsLaunchPad="true" draws its static object, and Landmarks live inside the
  Earth entry of the game's own Astronomicals.xml, which a mod cannot extend from XML. So the
  Landmarks are added in code from LaunchCatapultSites.txt.
"""
import argparse
import json
import math
import os
import shutil
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_export_textures  # noqa: E402
import wide_uv  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
MOD = os.path.join(ROOT, "src", "LaunchCatapult")

# Ground clutter clearing (LaunchCatapultClear.txt). The plan of every object is rasterized on a
# CLEAR_GRID_M grid; each occupied grid cell becomes one circle through the cell's corners, widened by
# CLEAR_MARGIN_M so no tree stands against a wall or leans over the track.
CLEAR_GRID_M = 10.0
CLEAR_MARGIN_M = 15.0
M_PER_DEG = 111320.0        # the flat map the model was drawn on (blender/build_concept.py, site_fit.py)


def glb_triangles(path):
    """Every triangle of a glb as an (n, 3, 3) float array in the file's own frame (here the KSA
    static-object frame: x up, y east, z north). The export has one node with no transform, which is
    asserted, so the accessor values are the object-frame coordinates."""
    with open(path, "rb") as f:
        magic, version, _ = struct.unpack("<4sII", f.read(12))
        assert magic == b"glTF" and version == 2, path
        n, kind = struct.unpack("<I4s", f.read(8))
        assert kind == b"JSON"
        js = json.loads(f.read(n))
        n, kind = struct.unpack("<I4s", f.read(8))
        assert kind == b"BIN\x00"
        bin_ = f.read(n)
    for node in js["nodes"]:
        assert not any(k in node for k in ("matrix", "translation", "rotation", "scale", "children")), (path, node)

    def read(i, comps):
        a = js["accessors"][i]
        bv = js["bufferViews"][a["bufferView"]]
        dt = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}[a["componentType"]]
        off = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        size = np.dtype(dt).itemsize * comps
        stride = bv.get("byteStride", size)
        if stride == size:
            return np.frombuffer(bin_, dt, a["count"] * comps, off).reshape(a["count"], comps)
        raw = np.frombuffer(bin_, np.uint8, (a["count"] - 1) * stride + size, off)
        return np.stack([raw[k * stride:k * stride + size].view(dt) for k in range(a["count"])])

    tris = []
    for mesh in js["meshes"]:
        for prim in mesh["primitives"]:
            assert prim.get("mode", 4) == 4, (path, "only triangle lists")
            pos = read(prim["attributes"]["POSITION"], 3).astype(np.float64)
            idx = read(prim["indices"], 1).ravel() if "indices" in prim else np.arange(len(pos))
            tris.append(pos[idx.reshape(-1, 3)])
    return np.concatenate(tris) if tris else np.zeros((0, 3, 3))


def plan_cells(tris, grid):
    """The grid cells (i east, j north; cell i spans i*grid..(i+1)*grid meters) that the plan view of
    the triangles touches. Vertices alone are not enough: a deck slab or a rail is a few long
    triangles with no vertex for hundreds of meters. So every edge is sampled at under half a cell,
    which catches walls (a wall is a line in plan) and thin strips, and every triangle wider than a
    cell is filled by testing the centers of the cells in its bounding box."""
    p = tris[:, :, 1:3]                                   # (n, 3, 2): east, north
    cells = set()
    a = p.reshape(-1, 2)                                  # edges 0-1, 1-2, 2-0 of every triangle
    b = p[:, [1, 2, 0], :].reshape(-1, 2)
    length = np.linalg.norm(b - a, axis=1)
    k = np.ceil(length / (0.4 * grid)).astype(np.int64) + 1
    rep = np.repeat(np.arange(len(a)), k)
    t = (np.arange(len(rep)) - np.repeat(np.cumsum(k) - k, k)) / np.repeat(np.maximum(k - 1, 1), k)
    pts = a[rep] + (b[rep] - a[rep]) * t[:, None]
    ij = np.floor(pts / grid).astype(np.int64)
    cells.update(map(tuple, np.unique(ij, axis=0).tolist()))
    # A cell no edge sample reached but whose center is inside a triangle lies wholly inside it, so
    # only triangles that can hold a whole cell need the fill: area of at least a cell, and a bounding
    # box that crosses a cell boundary both ways.
    lo, hi = np.floor(p.min(axis=1) / grid).astype(np.int64), np.floor(p.max(axis=1) / grid).astype(np.int64)
    e1, e2 = p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]
    area = 0.5 * np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0])
    for q in np.nonzero(((hi - lo) >= 1).all(axis=1) & (area >= grid * grid))[0]:
        gi, gj = np.meshgrid(np.arange(lo[q, 0], hi[q, 0] + 1), np.arange(lo[q, 1], hi[q, 1] + 1), indexing="ij")
        c = (np.stack([gi.ravel(), gj.ravel()], axis=1) + 0.5) * grid
        v0, v1, v2 = p[q]
        d = (v1[1] - v2[1]) * (v0[0] - v2[0]) + (v2[0] - v1[0]) * (v0[1] - v2[1])
        w0 = ((v1[1] - v2[1]) * (c[:, 0] - v2[0]) + (v2[0] - v1[0]) * (c[:, 1] - v2[1])) / d
        w1 = ((v2[1] - v0[1]) * (c[:, 0] - v2[0]) + (v0[0] - v2[0]) * (c[:, 1] - v2[1])) / d
        inside = (w0 >= 0) & (w1 >= 0) & (w0 + w1 <= 1)
        cells.update(zip(gi.ravel()[inside].tolist(), gj.ravel()[inside].tolist()))
    return sorted(cells)


def write_clear(path, exp, objs, hscale):
    """LaunchCatapultClear.txt, see the header written below."""
    radius = CLEAR_GRID_M * math.sqrt(0.5) + CLEAR_MARGIN_M
    total = 0
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("# Ground clutter clearing (tools/make_ksa_mod.py; read by src/LaunchCatapult/Clutter.cs).\n"
                "# One circle per line: latitude_deg longitude_deg radius_m. The game removes every tree, shrub,\n"
                "# rock and tuft of grass whose position lies inside any circle.\n"
                f"# Each object's plan (its glb seen from above) is rasterized on a {CLEAR_GRID_M:g} m grid; every\n"
                f"# occupied cell gives one circle through the cell's corners plus a {CLEAR_MARGIN_M:g} m margin.\n"
                "# Object-frame meters become degrees on the model's flat map, 111,320 m per degree of\n"
                "# latitude (and that times cos(anchor latitude) per degree of longitude), from the object's\n"
                f"# anchor; the glb is already scaled by horizontal_scale ({hscale}) from that map to the\n"
                "# game's sphere, so its meters are divided by that first. Lines starting with # are comments;\n"
                "# each object's circles follow a '# <id> <count>' line.\n")
        for o in objs:
            cells = plan_cells(glb_triangles(os.path.join(exp, o["glb"])), CLEAR_GRID_M)
            cos0 = math.cos(math.radians(o["lat"]))
            f.write(f'# {o["id"]} {len(cells)}\n')
            for i, j in cells:
                e, n = (i + 0.5) * CLEAR_GRID_M / hscale, (j + 0.5) * CLEAR_GRID_M / hscale
                f.write(f'{o["lat"] + n / M_PER_DEG:.9f} {o["lon"] + e / (M_PER_DEG * cos0):.9f} {radius:.2f}\n')
            total += len(cells)
    return total


GHOST_CREASE_DEG = 35.0     # an edge between two faces bent more than this is drawn in the editor's sled ghost


def write_sled_ghost(path, exp, car):
    """LaunchCatapultSledGhost.txt: the whole sled as one welded triangle mesh plus its outline edges,
    for the see-through sled the mod draws in the vehicle editor (src/LaunchCatapult/EditorGhost.cs).
    Coordinates are the sled's own: x forward, y left, z up, metres, origin on the guideway underside
    under the middle unit's middle, which is the point the craft's centre of mass rides over. Each
    unit's glb is already in those axes about its own middle (manifest "carrier"/"axes"), so a unit
    only moves forward by its offset. Edges are the ones a viewer reads as the shape: open edges and
    creases sharper than GHOST_CREASE_DEG; the diagonals that split flat quads are left out."""
    parts = []
    for u in car["units"]:
        t = glb_triangles(os.path.join(exp, u["glb"])).astype(np.float64)
        t[:, :, 0] += u["offset_m"]
        parts.append(t)
    tris = np.concatenate(parts)
    key = np.round(tris.reshape(-1, 3) * 1000.0).astype(np.int64)           # weld at 1 mm
    uniq, inv = np.unique(key, axis=0, return_inverse=True)
    verts = uniq / 1000.0
    idx = inv.reshape(-1, 3)
    keep = (idx[:, 0] != idx[:, 1]) & (idx[:, 1] != idx[:, 2]) & (idx[:, 2] != idx[:, 0])
    idx = idx[keep]
    a, b, c = verts[idx[:, 0]], verts[idx[:, 1]], verts[idx[:, 2]]
    nrm = np.cross(b - a, c - a)
    area = np.linalg.norm(nrm, axis=1)
    idx, nrm = idx[area > 1e-9], nrm[area > 1e-9] / area[area > 1e-9, None]
    faces = {}
    for f, (i, j, k) in enumerate(idx.tolist()):
        for e in ((i, j), (j, k), (k, i)):
            faces.setdefault((min(e), max(e)), []).append(f)
    cos_crease = math.cos(math.radians(GHOST_CREASE_DEG))
    edges = [e for e, fs in faces.items()
             if len(fs) != 2 or abs(float(np.dot(nrm[fs[0]], nrm[fs[1]]))) < cos_crease]
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("# The sled for the vehicle editor's see-through view (tools/make_ksa_mod.py; read by\n"
                "# src/LaunchCatapult/EditorGhost.cs). Sled axes: x forward, y left, z up, metres, origin on the\n"
                "# guideway underside under the middle unit's middle. 'v x y z', 't i j k' (0-based), 'e i j'.\n")
        f.write(f'deck_top_m {car["deck"]["top_z_m"]}\n')
        f.write(f'deck_length_m {car["deck"]["length_m"]}\n')
        f.write(f'deck_width_m {car["deck"]["width_m"]}\n')
        for v in verts:
            f.write(f"v {v[0]:.3f} {v[1]:.3f} {v[2]:.3f}\n")
        for i, j, k in idx.tolist():
            f.write(f"t {i} {j} {k}\n")
        for i, j in edges:
            f.write(f"e {i} {j}\n")
    return len(verts), len(idx), len(edges)


def split_glb(src, dst, gid, mats):
    """One mesh per primitive. Returns {material name: mesh name}. Blender's placeholder-material
    export writes no material names; it writes one primitive per used material slot, in slot order,
    and `mats` (the manifest's list) is that order."""
    with open(src, "rb") as f:
        magic, version, _ = struct.unpack("<4sII", f.read(12))
        assert magic == b"glTF" and version == 2, src
        n, kind = struct.unpack("<I4s", f.read(8))
        assert kind == b"JSON"
        js = json.loads(f.read(n))
        rest = f.read()                       # the BIN chunk, header included
    meshes, names = [], {}
    for mesh in js["meshes"]:
        assert len(js["meshes"]) == 1 and len(mesh["primitives"]) == len(mats), (gid, len(mesh["primitives"]), len(mats))
        for prim, mat in zip(mesh["primitives"], mats):
            assert mat not in names, (gid, mat)
            names[mat] = f"{gid}__{mat}"
            p = {k: v for k, v in prim.items() if k != "material"}
            p["attributes"] = {k: v for k, v in p["attributes"].items() if k in ("POSITION", "NORMAL", "TEXCOORD_0")}
            meshes.append(dict(name=names[mat], primitives=[p]))
    js["meshes"] = meshes
    js["nodes"] = [dict(name=m["name"], mesh=i) for i, m in enumerate(meshes)]
    js["scenes"] = [dict(name="Scene", nodes=list(range(len(meshes))))]
    js["scene"] = 0
    for k in ("materials", "textures", "images", "samplers", "extensionsUsed", "extensionsRequired"):
        js.pop(k, None)
    body = json.dumps(js, separators=(",", ":")).encode("utf-8")
    body += b" " * (-len(body) % 4)
    with open(dst, "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(body) + len(rest)))
        f.write(struct.pack("<I4s", len(body), b"JSON"))
        f.write(body)
        f.write(rest)
    return names


# The release stretch of the track has no colliders. Measured in KSA 2026-11-19 with a probe in the
# mod (src/LaunchCatapult/ContactProbe.cs): the game places the trough boxes exactly where they are
# drawn, and the released craft starts exactly where the mod puts it, its lowest side 1.1 m over the
# wall tops. One physics step later it had turned 24 degrees nose down, with no overlap anywhere; the
# step after, its nose tip was in the right wall 20 m on, and the parts broke. The turn comes from the
# physics engine's speculative contacts. Bepu makes a contact for every box within the vehicle's
# speculative margin, which KSA leaves uncapped (CollidableDescription(shape): 0 to float.MaxValue),
# so at 650 m/s it reaches about 11 m in a 1/60 s step. Each such contact is a straight-line guess:
# the top edge at the rear of the next 6.2 m wall box ahead looks like a wall in the craft's path, and
# the solver pushes the craft's lower side back. That twists the nose down. The same contacts set
# the game's terrain-contact flag (ConstraintSim.DetectTerrainContact checks no depth), which is why
# a craft riding 5 m higher in the 2026-11-17 tests flew on with "ground contact" for 60 to 100 m.
# The craft only gets more than that margin clear of the boxes about 350 m past the release (18 m
# over the deck line after 446 m in the crewed run of 2026-11-17). Before the release the craft is
# held "landed", which the game does not collide, so boxes there cost nothing. The stretch runs from
# RELEASE_GAP_BEFORE before the release point (the craft's tail plus the margin) to RELEASE_GAP_AFTER
# past it. A craft that comes down on that stretch later passes through the trough there.
RELEASE_GAP_BEFORE = 40.0
RELEASE_GAP_AFTER = 700.0
RELEASE_SEARCH = 600.0      # as Sled.ReleaseSearch: the steepest point this far past the end of the acceleration


def release_chainage(track):
    """Where the mod lets the craft go: the steepest point within RELEASE_SEARCH after the end of the
    acceleration (src/LaunchCatapult/Sled.cs, from the same points; it measures along the chord
    between the middle unit's bogies, which moves the point by a metre or two)."""
    pts = track["points"]
    a0 = track["release_chainage_m"]
    a1 = min(a0 + RELEASE_SEARCH, track["stop_chainage_m"] - 500.0)
    best = max((p for p in pts if a0 <= p[0] <= a1), key=lambda p: p[4])
    return best[0]


def drop_release_colliders(manifest, objs):
    """Removes the track boxes whose centre lies on the release stretch. Returns (removed, kept, from, to)."""
    track = manifest["track"]
    rel = release_chainage(track)
    lo, hi = rel - RELEASE_GAP_BEFORE, rel + RELEASE_GAP_AFTER
    hscale = manifest.get("horizontal_scale", 1.0)
    pts = track["points"]
    ch = [p[0] for p in pts]
    cut = kept = 0
    for o in objs:
        if not o.get("chainage_m"):
            continue
        c0, c1 = o["chainage_m"]
        if c1 < lo - 400 or c0 > hi + 400:
            kept += len(o["colliders"])
            continue
        # the track points on the object's flat map: metres east and north of its anchor (the inverse
        # of write_clear), so each box centre finds its chainage from the nearest point
        cos0 = math.cos(math.radians(o["lat"]))
        near = [(p[0], (p[2] - o["lon"]) * M_PER_DEG * cos0 * hscale, (p[1] - o["lat"]) * M_PER_DEG * hscale)
                for p in pts if c0 - 300 <= p[0] <= c1 + 300]
        keep = []
        for c in o["colliders"]:
            e, n = c["center"][1], c["center"][2]
            s = min(near, key=lambda q: (q[1] - e) ** 2 + (q[2] - n) ** 2)[0]
            if lo <= s <= hi:
                cut += 1
            else:
                keep.append(c)
        kept += len(keep)
        o["colliders"] = keep
    assert ch[0] <= lo and hi <= ch[-1], "release stretch runs off the track"
    return cut, kept, lo, hi


def num(v):
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--export", default="export_kilimanjaro_ksa", help="export folder, relative to the repository")
    ap.add_argument("--only", default="", help="comma-separated object ids; default is every object")
    ap.add_argument("--tex", type=int, default=1024, help="texture size in pixels")
    ap.add_argument("--no-fixes", action="store_true",
                    help="stop after writing the export as it is: no crown_colliders, open_taxiway_mouth, flush_hangar_door, lift_over_ground or fit_colliders")
    ap.add_argument("--no-track-colliders", action="store_true",
                    help="leave out every box collider of the track pieces (by default only the release stretch goes, see below)")
    a = ap.parse_args()
    exp = os.path.join(ROOT, a.export)
    manifest = json.load(open(os.path.join(exp, "manifest.json")))
    only = {s for s in a.only.split(",") if s}
    objs = [o for o in manifest["objects"] if not only or o["id"] in only]
    assert objs, "no objects selected"
    if a.no_track_colliders:
        for o in objs:
            if o.get("chainage_m"):
                o["colliders"] = []
    else:
        cut, kept, lo, hi = drop_release_colliders(manifest, objs)
        print(f"track colliders: {cut} boxes left out between chainage {lo:.0f} and {hi:.0f} m (the release stretch), {kept} kept")

    for sub in ("Meshes", "Textures"):                    # all of it but the Cape airfield's meshes, which tools/make_cape_mod.py writes
        os.makedirs(os.path.join(MOD, sub), exist_ok=True)
        for f in os.listdir(os.path.join(MOD, sub)):
            if not f.startswith("LC_Cape_"):
                os.remove(os.path.join(MOD, sub, f))

    used = []
    for o in objs:
        o["mesh_names"] = split_glb(os.path.join(exp, o["glb"]), os.path.join(MOD, "Meshes", o["glb"]), o["id"], o["materials"])
        used += [m for m in o["mesh_names"] if m not in used]
    car = manifest.get("carrier")
    if car and "units" in car:
        for u in car["units"]:
            u["mesh_names"] = split_glb(os.path.join(exp, u["glb"]), os.path.join(MOD, "Meshes", u["glb"]), u["id"], u["materials"])
            used += [m for m in u["mesh_names"] if m not in used]
    else:
        car = None
    index = make_export_textures.bake(os.path.join(exp, "materials.json"), os.path.join(MOD, "Textures"), only=used, size=a.tex)
    # a material on a wide texture set: its texture covers K tiles each way, so its coordinates are divided by K
    wide_uv.apply_all({n: t["wide"] for n, t in index.items() if t.get("wide", 1) > 1})

    # KSA 2026.11 asset XML (read from the game's own CoreLaunchPadAAssets.xml of build 5901; the
    # 2026.9 form had Path= on the material's maps, Id= on PartModel/Collider/Box and no wrappers):
    # MeshAtlas and Texture carry an Id, a material's maps are Ref= to Texture ids, PartModel and the
    # colliders carry Key=, and a StaticObject wraps its models in PartModels and its colliders in
    # Colliders/Collider/Colliders.
    def models(names):
        out = ["    <PartModels>"]
        for mat, mesh in names.items():
            out += [f'      <PartModel Key="{mesh}_Model">', f'        <Mesh Ref="{mesh}" />', f'        <Material Ref="LC_{mat}" />',
                    "      </PartModel>"]
        return out + ["    </PartModels>"]

    x = ['<?xml version="1.0" encoding="utf-8"?>',
         "<!-- Written by tools/make_ksa_mod.py. Do not edit by hand. -->", "<Assets>"]
    for g in ([u for u in car["units"]] if car else []) + objs:
        x.append(f'  <MeshAtlas Id="{g["id"]}_MeshAtlas" Path="Meshes/{g["glb"]}" />')
    tex = []
    for m in used:
        for f in (index[m]["color"], index[m]["normal"], index[m]["ao_rough_metal"]):
            if f not in tex:
                tex.append(f)
    tid = {f: "LC_Tex_" + os.path.splitext(f)[0] for f in tex}
    for f in tex:
        x.append(f'  <Texture Id="{tid[f]}" Path="Textures/{f}" Category="Vessel" />')
    for m in used:
        t = index[m]
        x += [f'  <PbrMaterial Id="LC_{m}">',
              f'    <Diffuse Ref="{tid[t["color"]]}" />',
              f'    <Normal Ref="{tid[t["normal"]]}" />',
              f'    <AoRoughMetal Ref="{tid[t["ao_rough_metal"]]}" />',
              "  </PbrMaterial>"]
    boxes = 0
    if car:
        for u in car["units"]:
            x.append(f'  <StaticObject Id="{u["id"]}">')
            x += models(u["mesh_names"])
            x += ['    <GroundOffset M="0" />', '    <SurfaceHeight M="0" />', '    <FootprintRadius M="0" />', "  </StaticObject>"]
    # The launch site's own static object: nothing to draw and nothing to hit. It exists so the game
    # spawns a craft on the sled's deck: the spawn height is the ground plus the SurfaceHeight of the
    # first launch pad whose FootprintRadius holds the point (Vehicle.GetLaunchPadHeightAtDirCcf), and
    # the mod sets that height once it knows the game's ground there (Sled.cs).
    x += ['  <StaticObject Id="LC_LaunchSite">', '    <GroundOffset M="0" />', '    <SurfaceHeight M="0" />',
          '    <FootprintRadius M="40" />', "  </StaticObject>"]
    # The same for the runway's launch site (Runway.cs): the deck there stands on fill over the raw ground.
    x += ['  <StaticObject Id="LC_RunwaySite">', '    <GroundOffset M="0" />', '    <SurfaceHeight M="0" />',
          '    <FootprintRadius M="40" />', "  </StaticObject>"]
    for o in objs:
        x.append(f'  <StaticObject Id="{o["id"]}">')
        x += models(o["mesh_names"])
        if o["colliders"]:
            x += ["    <Colliders>", '      <Collider Key="Collider1">', "        <Colliders>"]
            for k, c in enumerate(o["colliders"]):
                ce, e, h = c["center"], c["euler_xyz"], c["half"]
                x += [f'          <Box Key="Box{k + 1}">',
                      f'            <LocationAsmb X="{num(ce[0])}" Y="{num(ce[1])}" Z="{num(ce[2])}" />',
                      f'            <Collider2Asmb X="{num(e[0])}" Y="{num(e[1])}" Z="{num(e[2])}" />',
                      f'            <LengthX M="{num(2 * h[0])}" />', f'            <LengthY M="{num(2 * h[1])}" />',
                      f'            <LengthZ M="{num(2 * h[2])}" />', "          </Box>"]
            x += ["        </Colliders>", "      </Collider>", "    </Colliders>"]
            boxes += len(o["colliders"])
        x += [f'    <GroundOffset M="{num(o["ground_offset_m"])}" />', '    <SurfaceHeight M="0" />',
              f'    <FootprintRadius M="{num(o["footprint_radius_m"])}" />', "  </StaticObject>"]
    x.append("</Assets>")
    open(os.path.join(MOD, "LaunchCatapultAssets.xml"), "w", encoding="utf-8", newline="\n").write("\n".join(x) + "\n")

    with open(os.path.join(MOD, "LaunchCatapultSites.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write("# id latitude_deg longitude_deg origin_height_above_sea_level_m   (tools/make_ksa_mod.py)\n")
        for o in objs:
            f.write(f'{o["id"]} {o["lat"]:.9f} {o["lon"]:.9f} {o["origin_elev_m"]:.2f}\n')

    circles = write_clear(os.path.join(MOD, "LaunchCatapultClear.txt"), exp, objs, manifest.get("horizontal_scale", 1.0))

    tr = manifest.get("track")
    if tr and car:
        with open(os.path.join(MOD, "LaunchCatapultTrack.txt"), "w", encoding="utf-8", newline="\n") as f:
            f.write("# The sled's path (tools/make_ksa_mod.py). Lines 'key value', then one row per point:\n")
            f.write("# chainage_m latitude_deg longitude_deg height_above_sea_level_m pitch_deg   (guideway underside, centreline)\n")
            for k in ("release_chainage_m", "release_speed_mps", "accel_mps2", "stop_chainage_m", "heading_deg"):
                f.write(f"{k} {tr[k]}\n")
            f.write(f'deck_top_m {car["deck"]["top_z_m"]}\n')
            f.write(f'deck_length_m {car["deck"]["length_m"]}\n')
            f.write("# unit <static object id> <middle, m ahead of the sled's middle> <rear bogie> <front bogie, m from the unit's middle>\n")
            for u in car["units"]:
                f.write(f'unit {u["id"]} {u["offset_m"]} {u["bogies_m"][0]} {u["bogies_m"][1]}\n')
            for pt in tr["points"]:
                f.write(f"{pt[0]:.2f} {pt[1]:.9f} {pt[2]:.9f} {pt[3]:.3f} {pt[4]:.4f}\n")
    if car:
        gv, gt, ge = write_sled_ghost(os.path.join(MOD, "LaunchCatapultSledGhost.txt"), exp, car)
        print(f"sled ghost for the vehicle editor: {gv} vertices, {gt} triangles, {ge} outline edges")

    mb = sum(os.path.getsize(os.path.join(MOD, d, f)) for d in ("Meshes", "Textures") for f in os.listdir(os.path.join(MOD, d))) / 1e6
    print(f"{len(objs)} static objects, {sum(len(o['mesh_names']) for o in objs)} meshes, {len(used)} materials, "
          f"{boxes} box colliders, {sum(o['triangles'] for o in objs):,} triangles, {mb:.0f} MB of meshes and textures, "
          f"{circles} clutter-clearing circles -> {os.path.relpath(MOD, ROOT)}")

    # What an export from Blender does not yet have right, mended in the files just written. Each is safe to run
    # on files it has already mended, and each says in its own header what it does and why:
    #   crown_colliders.py       the runway's boxes follow its crown
    #   open_taxiway_mouth.py    no parapet across the apron taxiway, and its end on the runway's edge
    #   flush_hangar_door.py     the hangar's floor and door rail level with the apron
    #   lift_over_ground.py      pavement lifted where the game's ground stands above it (needs the ground read
    #                            from the game once: tools/terrain_clearance.py; without it this does nothing)
    #   fit_colliders.py         every box on the drawn surface, pavement and buildings that had none, and each
    #                            piece given its neighbours' boxes (must be last: it reads the meshes the others leave)
    if not a.no_fixes:
        import subprocess
        for tool in ("crown_colliders.py", "open_taxiway_mouth.py", "flush_hangar_door.py", "lift_over_ground.py", "fit_colliders.py"):
            subprocess.run([sys.executable, os.path.join(ROOT, "tools", tool)], check=True)
        print("the taxiway's lights moved with its end, and lights on lifted pavement with it: run tools/make_ksa_lights.py --export <the same folder> as well")


if __name__ == "__main__":
    main()
