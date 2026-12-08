"""
Measures the Cape airfield's game files against the Kilimanjaro runway's, material by material.

    python tools/compare_cape_kilimanjaro.py

Both are read from src/LaunchCatapult as the game reads them: the mesh files and the two assets files that say
which material each mesh takes. For every material the two share it prints

  - metres of surface to one repeat of the texture (from each triangle's area on the surface and in the
    texture, weighted by area): the same figure means the same texture at the same size in the game;
  - how much of each site is in that material, in triangles and square metres.

and for the runways themselves: triangles per kilometre of runway, and how far normals stand off their
triangles (flat or smooth shading). It is a check that the Cape was built with the Kilimanjaro runway's
materials at its scale. It does not look at a picture.
"""
import os
import re
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_cape_mod as C  # noqa: E402

MOD = C.MOD


def site(xml_name, pick):
    xml = open(os.path.join(MOD, xml_name), encoding="utf-8").read()
    out = {}
    for obj in re.finditer(r'<StaticObject Id="([^"]+)">(.*?)</StaticObject>', xml, re.S):
        if not pick(obj.group(1)):
            continue
        path = os.path.join(MOD, "Meshes", obj.group(1) + ".glb")
        if not os.path.exists(path):
            continue
        meshes = C.read_glb(path)
        for name, mat in re.findall(r'<Mesh Ref="([^"]+)" />\s*<Material Ref="LC_(M_\w+)" />', obj.group(2)):
            if name not in meshes:
                continue
            pos, nor, uv, idx = meshes[name]
            t = idx.reshape(-1, 3)
            p, q = pos[t].astype(np.float64), uv[t].astype(np.float64)
            fn = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
            area = np.linalg.norm(fn, axis=1) / 2
            ta = np.abs((q[:, 1, 0] - q[:, 0, 0]) * (q[:, 2, 1] - q[:, 0, 1]) - (q[:, 1, 1] - q[:, 0, 1]) * (q[:, 2, 0] - q[:, 0, 0])) / 2
            ok = (area > 1e-6) & (ta > 1e-12)
            off = 1.0 - np.abs((fn[ok] / (2 * area[ok, None]) * nor[t[ok, 0]]).sum(1))
            e = out.setdefault(mat, dict(area=0.0, tris=0, m=[], w=[], off=[]))
            e["area"] += float(area.sum())
            e["tris"] += len(t)
            e["m"].append(np.sqrt(area[ok] / ta[ok]))
            e["w"].append(area[ok])
            e["off"].append(off)
    for e in out.values():
        m, w = np.concatenate(e["m"]), np.concatenate(e["w"])
        order = np.argsort(m)
        e["metres"] = float(m[order][np.searchsorted(np.cumsum(w[order]), w.sum() / 2)])
        e["smooth"] = float((np.concatenate(e["off"]) > 1e-4).mean())
    return out


def main():
    kili = site("LaunchCatapultAssets.xml", lambda i: i.startswith(("LC_Airfield_Runway", "LC_Airfield_Apron")))
    cape = site("LaunchCatapultCape.xml", lambda i: i.startswith("LC_Cape_"))
    import json
    tiles = json.load(open(os.path.join(C.M.SRC, "model.json"), encoding="utf-8"))["materials"]
    textured = {m for m, v in tiles.items() if v["tile"] != 1.0} | {"M_Grating", "M_Handrail", "M_DoorSteel"}      # the last three are textured at 1 m
    print(f"{'material':20s} {'Kilimanjaro':>34s}   {'Cape':>34s}")
    print(f"{'':20s} {'m per repeat':>12s} {'triangles':>10s} {'m2':>10s}   {'m per repeat':>12s} {'triangles':>10s} {'m2':>10s}")
    worst = 0.0
    for mat in sorted(set(kili) | set(cape)):
        k, c = kili.get(mat), cape.get(mat)
        f = lambda e: f"{e['metres']:12.2f} {e['tris']:10d} {e['area']:10.0f}" if e else f"{'-':>12s} {'-':>10s} {'-':>10s}"
        note = ""
        if k and c:
            d = abs(c["metres"] / k["metres"] - 1.0)
            if mat in textured:
                worst = max(worst, d)
            note = "" if d < 0.02 else f"   <- {d * 100:.0f} % apart" + ("" if mat in textured else " (a flat colour: no picture to scale)")
        print(f"{mat:20s} {f(k)}   {f(c)}{note}")
    only = sorted(set(cape) - set(kili))
    print(f"\nmaterials the Cape uses that the runway and apron at Kilimanjaro do not: {only or 'none'}")
    for name, s, km in (("Kilimanjaro", kili, 4.2), ("Cape", cape, 10.9)):
        rw = s.get("M_RunwayAsphalt")
        print(f"{name}: {sum(e['tris'] for e in s.values())} triangles in all; runway asphalt {rw['area'] / 1e3:.0f} thousand m2, "
              f"{rw['smooth'] * 100:.0f} % of its triangles smooth shaded")
    # 5 %: on a tube of six or eight flat faces the box projection stretches the texture a little, at both sites
    print("SAME SCALE: every textured material within 5 %" if worst < 0.05 else f"SCALE DIFFERS by up to {worst * 100:.0f} %")


if __name__ == "__main__":
    main()
