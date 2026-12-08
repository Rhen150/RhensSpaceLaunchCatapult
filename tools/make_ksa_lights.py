#!/usr/bin/env python3
"""
Writes src/LaunchCatapult/LaunchCatapultLights.txt: every modelled light of the site, for the mod's
light code (src/LaunchCatapult/Lights.cs) to make shine.

    python tools/make_ksa_lights.py --export export_kilimanjaro_ksa

Why a list at all: KSA's static-object shader never reads the emissive texture (docs/EXPORT.md,
"No glow"), so a lens is only a patch of colour. The mod draws a glow at each lens itself and gives
the floodlights and street lights real game lights. For that it needs to know where every lens is,
which way it faces and what it is.

Where the list comes from: the exported meshes, not the Blender scene. Every lens is modelled as a
closed little solid in one of the M_Light*, M_GuardLight*, M_Flash* and M_PAPI* materials, and the
export has one primitive per material (manifest.json lists them in order). This tool cuts those
primitives into their connected pieces, one piece per lens, and reads the kind of light from the
piece's shape, which blender/airfield.py and blender/details.py fix:

  12 triangles, a wedge        inset pavement light (airfield.inset): a lens window that faces along
                               the pavement, away from the fitting's middle. Its top is 30 mm shorter
                               than its bottom on the outer side, which gives the facing.
  12 triangles, a thin box     a lit panel. Tilted or level, it shines out of its lower face: a
                               floodlight (details.flood_unit), a street light or a walkway light.
                               Upright, it is a wall lamp or a signal face, and shines both ways.
  anything else                a dome, a ball or a block, seen from all round: elevated edge lights,
                               obstruction lights, the beacon.

Coordinates are the static object's own frame, as in the glb: x up, y east, z north, metres from the
object's anchor. The mod places a light with the same matrix as it places the object's mesh.

One line per light:

    object kind colour up east north dir_up dir_east dir_north size a b

  kind    omni   seen from all round
          dir    seen from the side it faces (inset lights)
          spot   lights the ground: a real light along dir, and a glow seen from in front
          lamp   lights its surroundings a little, all round (wall lamps, the hangar's door light)
          guard  runway guard light, a = 0 or 0.5: which half of the second it is lit
          flash  flasher, a = period in seconds, b = phase 0..1
          papi   approach-slope unit: red below a degrees of elevation, white above; b = the bearing
                 an approaching aircraft flies, degrees east of north
          beacon the aerodrome beacon
  colour  white red green yellow blue
  size    square root of the lit area in metres: how strong a light of its kind it is
"""
import argparse
import json
import os
import struct
import sys

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "src", "LaunchCatapult", "LaunchCatapultLights.txt")

COLOURS = {"M_LightWhite": "white", "M_LightRed": "red", "M_LightGreen": "green", "M_LightYellow": "yellow",
           "M_LightBlue": "blue"}
GUARD_PERIOD_S = 1.0        # ICAO Annex 14 5.3.23: 30 to 60 cycles a minute, the two lamps lit in turn


def primitives(path):
    """(positions, triangles) of each primitive of a glb, in file order."""
    with open(path, "rb") as f:
        magic, version, _ = struct.unpack("<4sII", f.read(12))
        assert magic == b"glTF" and version == 2, path
        n, kind = struct.unpack("<I4s", f.read(8))
        assert kind == b"JSON"
        js = json.loads(f.read(n))
        n, kind = struct.unpack("<I4s", f.read(8))
        assert kind == b"BIN\x00"
        blob = f.read(n)
    for node in js["nodes"]:
        assert not any(k in node for k in ("matrix", "translation", "rotation", "scale", "children")), (path, node)

    def read(i, comps):
        a = js["accessors"][i]
        bv = js["bufferViews"][a["bufferView"]]
        dt = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}[a["componentType"]]
        off = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        size = np.dtype(dt).itemsize * comps
        assert bv.get("byteStride", size) == size, (path, "interleaved buffers are not read")
        return np.frombuffer(blob, dt, a["count"] * comps, off).reshape(a["count"], comps)

    out = []
    for mesh in js["meshes"]:
        for prim in mesh["primitives"]:
            assert prim.get("mode", 4) == 4, (path, "only triangle lists")
            pos = read(prim["attributes"]["POSITION"], 3).astype(np.float64)
            idx = read(prim["indices"], 1).ravel().astype(np.int64) if "indices" in prim else np.arange(len(pos))
            out.append((pos, idx.reshape(-1, 3)))
    return out


def pieces(pos, tri):
    """The connected pieces of a primitive: a list of (corners, triangles as points). Vertices are
    welded by position first, because the export splits them at every hard edge."""
    key = np.round(pos * 1000.0).astype(np.int64)
    uniq, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.ravel()
    t = inv[tri]
    n = len(uniq)
    r = np.concatenate([t[:, 0], t[:, 1]])
    c = np.concatenate([t[:, 1], t[:, 2]])
    _, lab = connected_components(coo_matrix((np.ones(len(r)), (r, c)), shape=(n, n)), directed=False)
    welded = np.zeros((n, 3))
    welded[inv] = pos
    out = []
    for l in np.unique(lab[t[:, 0]]):
        sel = lab[t[:, 0]] == l
        out.append((welded[np.unique(t[sel])], pos[tri[sel]]))
    return out


def area_of(P):
    return float(np.linalg.norm(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]), axis=1).sum() * 0.5)


def describe(corners, P):
    """(shape, centre, direction, lit area) of one lens. Shape is 'wedge', 'panel', 'wall' or 'round'."""
    lo, hi = corners.min(0), corners.max(0)
    centre = (lo + hi) * 0.5
    if len(P) == 12 and len(corners) == 8:
        order = np.argsort(corners[:, 0])
        bottom, top = corners[order[:4]], corners[order[4:]]
        flat = np.ptp(bottom[:, 0]) < 0.004 and np.ptp(top[:, 0]) < 0.004       # both faces level
        shift = bottom.mean(0) - top.mean(0)
        shift[0] = 0.0
        if flat and 0.008 < np.linalg.norm(shift) < 0.03 and hi[0] - lo[0] < 0.05:
            d = shift / np.linalg.norm(shift)
            # the lit window is the sloped outer face
            return "wedge", centre, d, 0.14 * 0.04
        # a box: its three edge directions and lengths from the corners
        c = corners - corners.mean(0)
        _, s, vt = np.linalg.svd(c, full_matrices=False)
        ext = np.array([np.ptp(c @ v) for v in vt])
        k = np.argsort(ext)
        thin, mid, long_ = ext[k]
        if thin <= 0.3 * mid:
            nrm = vt[k[0]]
            face = mid * long_
            if abs(nrm[0]) >= 0.15:
                return "panel", centre, (-nrm if nrm[0] > 0 else nrm), face
            return "wall", centre, nrm, face
        return "round", centre, np.zeros(3), area_of(P) / 6.0 * 2.0
    # a ball or a dome: seen as a disc of about a quarter of its skin
    return "round", centre, np.zeros(3), area_of(P) * 0.25


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--export", required=True, help="export folder, with manifest.json")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()
    exp = a.export if os.path.isabs(a.export) else os.path.join(ROOT, a.export)
    man = json.load(open(os.path.join(exp, "manifest.json"), encoding="utf-8"))
    aids = man.get("visual_aids", {})
    papi = {(p["runway"], p["unit"]): p["setting_deg"] for p in aids.get("papi", [])}
    bearing = aids.get("approach_bearing_deg", {})
    flash = {f["runway"]: f for f in aids.get("threshold_flashers", [])}

    # The apron taxiway's end is moved onto the runway's edge in the mod's meshes after the export is written
    # (tools/open_taxiway_mouth.py, up to 0.5 m up or down). The export read here still has it level, so the
    # taxiway's lights are moved the same way, or their glow would hang off the lens.
    # The same for pavement lifted clear of the game's ground (tools/lift_over_ground.py keeps the lift it made).
    ground_lift = lift_frame = None
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import facility
        import lift_over_ground
        ground_lift = lift_over_ground.Field.load()
        if ground_lift is not None:
            lift_frame = facility.Frame()
    except Exception as e:
        print(f"the pavement's lift was not read ({e}): lights stay at their exported heights")
        ground_lift = None
    mouth = None
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import open_taxiway_mouth
        mouth = open_taxiway_mouth.Mouth()
        if mouth.ok:
            mouth.edge()
        else:
            mouth = None
    except (OSError, SystemExit, KeyError) as e:
        print(f"  the apron taxiway's lights are left where the export has them ({e})")
        mouth = None

    lines, count = [], {}
    for o in man["objects"]:
        prims = primitives(os.path.join(exp, o["glb"]))
        assert len(prims) == len(o["materials"]), (o["id"], "primitives and materials differ in number")
        for (pos, tri), mat in zip(prims, o["materials"]):
            if not (mat in COLOURS or mat.startswith(("M_GuardLight", "M_Flash", "M_PAPI"))):
                continue
            for corners, P in pieces(pos, tri):
                shape, c, d, lit = describe(corners, P)
                size = float(np.sqrt(lit))
                colour, kind, pa, pb = COLOURS.get(mat, "white"), "omni", 0.0, 0.0
                if mat.startswith("M_GuardLight"):
                    kind, colour, pa, d = "guard", "yellow", (0.0 if mat.endswith("A") else 0.5), np.zeros(3)
                elif mat.startswith("M_FlashThreshold_"):
                    f = flash.get(mat.rsplit("_", 1)[1], {})
                    kind, pa, pb, d = "flash", f.get("period_s", 0.75), f.get("phase", 0.0), np.zeros(3)
                elif mat.startswith("M_PAPI_"):
                    _, _, rwy, unit = mat.split("_")
                    assert (rwy, unit) in papi, (mat, "no setting angle in manifest.json visual_aids")
                    kind, pa, pb, d = "papi", papi[(rwy, unit)], float(bearing[rwy]), np.zeros(3)
                elif shape == "wedge":
                    kind = "dir"
                elif shape == "panel" and colour == "white":
                    kind = "spot"
                elif shape == "wall" and colour == "white":
                    kind, d = "lamp", np.zeros(3)
                elif colour == "white" and lit > 0.2:
                    kind, d = "lamp", np.zeros(3)            # the hangar's door light: a lit block
                elif colour == "green" and lit > 0.5:
                    kind = "beacon"
                else:
                    d = np.zeros(3)
                if mouth is not None and o["id"] == "LC_Airfield_Apron":
                    c = np.array(c, float)
                    c[0] += float(mouth.drop(o["id"], c[None, :])[0])
                if ground_lift is not None and o["id"] in lift_frame.t:
                    c = np.array(c, float)
                    c[0] += float(ground_lift.at(lift_frame.to_world(o["id"], c))[0])
                lines.append(f"{o['id']} {kind} {colour} {c[0]:.3f} {c[1]:.3f} {c[2]:.3f} "
                             f"{d[0]:.4f} {d[1]:.4f} {d[2]:.4f} {size:.3f} {pa:g} {pb:g}")
                group = o["id"].rstrip("0123456789").rstrip("_")
                count[(group, kind, colour)] = count.get((group, kind, colour), 0) + 1

    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        f.write("# object kind colour up east north dir_up dir_east dir_north size a b   (tools/make_ksa_lights.py)\n")
        f.write("\n".join(lines) + "\n")
    for k in sorted(count):
        print(f"  {k[0]:20s} {k[1]:6s} {k[2]:6s} {count[k]:5d}")
    print(f"{len(lines)} lights -> {os.path.relpath(a.out, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
