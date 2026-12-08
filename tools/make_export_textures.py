"""
Bakes the per-material textures for KSA from an export's materials.json (written by
blender/build_concept.py --export) and the CC0 sets in assets/textures/cc0/.

    python tools/make_export_textures.py [--export export_kilimanjaro_ksa] [--out <folder>] [--size 1024]

tools/make_ksa_mod.py calls bake() itself; running this file alone writes <export>/textures/.

For every material it writes:
    <Material>_Color.png           tint and gain applied, same maths as the Blender node graph
    <Material>_AoRoughMetal.png    R ambient occlusion (1.0), G roughness, B metallic: KSA's packing
                                   (its PbrMaterial element is named AoRoughMetal, and the game's own
                                   launch pad texture follows that order)
and one <Set>_Normal.png per CC0 set, shared by every material built on it, plus Flat_Normal.png
for the flat-colour materials (8 x 8 pixels each). The large-scale noise the Blender materials add
to hide tiling is not baked. A set that tools/make_wide_textures.py has made "wide" (assets/textures/wide.json:
it covers K of its tiles each way, with no part a copy of another) is read from assets/textures/wide/ and written
at twice the size; the meshes' texture coordinates are divided by K to match (tools/wide_uv.py).

KSA's static-object shader declares an emissive texture but never reads it, so a light's lens gets
its glow colour as its plain colour and nothing more.
"""
import argparse
import json
import os

import numpy as np
from PIL import Image

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SRC = os.path.join(ROOT, "assets", "textures", "cc0")
WIDE = os.path.join(ROOT, "assets", "textures", "wide")
WIDE_INDEX = os.path.join(ROOT, "assets", "textures", "wide.json")


def to_linear(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def to_srgb(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def bake(materials_json, out, only=None, size=1024):
    """Writes the textures into `out` and returns {material: {color, normal, ao_rough_metal, tile_m, wide}}.
    tile_m is the metres one repeat of the written texture covers; wide is K (1 for a set used as it came)."""
    os.makedirs(out, exist_ok=True)
    info = json.load(open(materials_json))
    index = {}
    normals = set()
    wide = json.load(open(WIDE_INDEX)) if os.path.exists(WIDE_INDEX) else {}

    def fit(im, width):
        return im if im.size[0] == width else im.resize((width, width * im.size[1] // im.size[0]), Image.LANCZOS)

    def save(arr, name, full=0):
        im = Image.fromarray((np.clip(arr, 0, 1) * 255 + 0.5).astype(np.uint8))
        (fit(im, full) if full else im).save(os.path.join(out, name))

    for name, m in info.items():
        if only is not None and name not in only:
            continue
        if m["kind"] == "flat":
            col = np.ones((8, 8, 3)) * np.array(m.get("emission") or m["color"])
            save(to_srgb(col), f"{name}_Color.png")
            save(np.ones((8, 8, 3)) * np.array([1.0, m["rough"], m["metal"]]), f"{name}_AoRoughMetal.png")
            if "flat" not in normals:
                save(np.ones((8, 8, 3)) * np.array([0.5, 0.5, 1.0]), "Flat_Normal.png")
                normals.add("flat")
            index[name] = dict(color=f"{name}_Color.png", ao_rough_metal=f"{name}_AoRoughMetal.png",
                               normal="Flat_Normal.png", tile_m=None)
            continue
        s = m["set"]
        k = wide.get(s, 1)
        base, ext, width = (os.path.join(WIDE, f"{s}_"), ".png", size * 2) if k > 1 else (os.path.join(SRC, s, f"{s}_1K-JPG_"), ".jpg", size)
        col = to_linear(np.asarray(Image.open(base + "Color" + ext).convert("RGB"), dtype=np.float64) / 255.0)
        if m["tint"]:
            lum = col @ np.array([0.2126, 0.7152, 0.0722])
            col = (0.55 + 0.9 * lum)[..., None] * np.array(m["tint"]) * m["gain"]
        else:
            col = col * m["gain"]
        save(to_srgb(col), f"{name}_Color.png", full=width)
        rough = np.asarray(Image.open(base + "Roughness" + ext).convert("L"), dtype=np.float64) / 255.0
        arm = np.stack([np.ones_like(rough), np.clip(rough * m["rough_mul"], 0, 1), np.full_like(rough, m["metal"])], axis=-1)
        save(arm, f"{name}_AoRoughMetal.png", full=width)
        if s not in normals:
            fit(Image.open(base + "NormalGL" + ext).convert("RGB"), width).save(os.path.join(out, f"{s}_Normal.png"))
            normals.add(s)
        index[name] = dict(color=f"{name}_Color.png", ao_rough_metal=f"{name}_AoRoughMetal.png",
                           normal=f"{s}_Normal.png", tile_m=m["tile"] * k, wide=k)
    json.dump(index, open(os.path.join(out, "index.json"), "w"), indent=1)
    return index


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--export", default="export_kilimanjaro_ksa")
    ap.add_argument("--out", default=None)
    ap.add_argument("--size", type=int, default=1024)
    a = ap.parse_args()
    exp = os.path.join(ROOT, a.export)
    out = a.out or os.path.join(exp, "textures")
    index = bake(os.path.join(exp, "materials.json"), out, size=a.size)
    print(f"{len(index)} materials -> {os.path.relpath(out, ROOT)}")


if __name__ == "__main__":
    main()
