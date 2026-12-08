"""
The "wide" texture sets (tools/make_wide_textures.py) cover K of a set's tiles each way, so every mesh that
wears one needs its texture coordinates divided by K. This is that step, for mesh files already written.

    python tools/wide_uv.py            the Kilimanjaro meshes in src/LaunchCatapult/Meshes, in place, and its
                                       textures: for a change of textures without a new export
                                       (tools/make_ksa_mod.py does the same itself on every run)

Both exports divide coordinates by a material's own tile size (blender/build_concept.py --export, and
blender/cape_airfield.py --dump with tools/make_cape_mod.py). That stays as it is, and K is applied after:
here for the files make_ksa_mod.py writes, in make_cape_mod.py for the Cape.

A mesh file remembers what was done to it (asset.extras.lc_wide_uv, {material: K}), so running this twice, or
after K has changed, leaves the coordinates right. A mesh's material is read from its name, which
make_ksa_mod.split_glb writes as <object>__<material>. Collision hulls (*_Col.glb) have no such names and
are not touched, and neither is LaunchCatapultAssets.xml: the textures keep their file names.
"""
import json
import os
import struct
import sys

import numpy as np

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
MOD = os.path.join(ROOT, "src", "LaunchCatapult")
INDEX = os.path.join(ROOT, "assets", "textures", "wide.json")


def wide_sets():
    """{texture set: K}"""
    return json.load(open(INDEX)) if os.path.exists(INDEX) else {}


def factors(materials_json):
    """{material: K} for the materials of an export's materials.json that are built on a wide set."""
    sets = wide_sets()
    info = json.load(open(materials_json))
    return {n: sets[m["set"]] for n, m in info.items() if m["kind"] == "tex" and m["set"] in sets}


def apply(path, want):
    """Brings the texture coordinates of one mesh file to `want` ({material: K}). Returns the materials changed."""
    with open(path, "rb") as f:
        magic, version, _ = struct.unpack("<4sII", f.read(12))
        assert magic == b"glTF" and version == 2, path
        n, kind = struct.unpack("<I4s", f.read(8))
        assert kind == b"JSON", path
        js = json.loads(f.read(n))
        head = f.read(8)
        data = bytearray(f.read())
    done = js.setdefault("asset", {}).setdefault("extras", {}).setdefault("lc_wide_uv", {})
    seen, changed = {}, []
    for mesh in js["meshes"]:
        if "__" not in mesh.get("name", ""):
            continue
        mat = mesh["name"].split("__", 1)[1]
        k = want.get(mat, 1)
        scale = done.get(mat, 1) / k
        for prim in mesh["primitives"]:
            a = prim["attributes"].get("TEXCOORD_0")
            if a is None:
                continue
            assert seen.setdefault(a, mat) == mat, (path, "two materials share texture coordinates", seen[a], mat)
            if scale == 1.0 or (a, "done") in seen:
                continue
            seen[(a, "done")] = True
            acc = js["accessors"][a]
            view = js["bufferViews"][acc["bufferView"]]
            assert acc["componentType"] == 5126 and acc["type"] == "VEC2", (path, acc)
            start = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
            stride = view.get("byteStride", 8)
            uv = np.ndarray((acc["count"], 2), "<f4", data, start, (stride, 4))
            uv *= scale
            for key in ("min", "max"):
                if key in acc:
                    acc[key] = [float(v) * scale for v in acc[key]]
        if scale != 1.0:
            changed.append(mat)
        if k == 1:
            done.pop(mat, None)
        else:
            done[mat] = k
    if changed:
        body = json.dumps(js, separators=(",", ":")).encode("utf-8")
        body += b" " * (-len(body) % 4)
        tmp = path + ".tmp"
        with open(tmp, "wb") as f:
            f.write(struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(body) + 8 + len(data)))
            f.write(struct.pack("<I4s", len(body), b"JSON"))
            f.write(body)
            f.write(head)
            f.write(data)
        os.replace(tmp, path)
    return changed


def apply_all(want, folder=None):
    """Every mesh file make_ksa_mod.py writes: all of Meshes but the Cape's (make_cape_mod.py) and the hulls."""
    folder = folder or os.path.join(MOD, "Meshes")
    n = 0
    for f in sorted(os.listdir(folder)):
        if f.endswith(".glb") and not f.startswith("LC_Cape_") and not f.endswith("_Col.glb"):
            n += bool(apply(os.path.join(folder, f), want))
    return n


def main():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import make_export_textures
    exp = os.path.join(ROOT, "export_kilimanjaro_ksa", "materials.json")
    tex = os.path.join(MOD, "Textures")
    old = json.load(open(os.path.join(tex, "index.json")))
    index = make_export_textures.bake(exp, tex, only=list(old), size=1024)
    assert set(index) == set(old), "the textures folder would lose or gain a material; run tools/make_ksa_mod.py"
    for name, t in index.items():
        assert all(t[k] == old[name][k] for k in ("color", "normal", "ao_rough_metal")), name     # the assets file names these
    print(f"textures: {len(index)} materials baked again, {sum(1 for t in index.values() if t.get('wide', 1) > 1)} of them on a wide set")
    print(f"meshes: texture coordinates changed in {apply_all(factors(exp))} files")


if __name__ == "__main__":
    main()
