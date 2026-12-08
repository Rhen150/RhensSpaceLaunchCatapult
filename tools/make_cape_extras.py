#!/usr/bin/env python3
"""
Writes two small files for the Cape airfield, beside the ones tools/make_cape_mod.py writes:

    python tools/make_cape_extras.py

src/LaunchCatapult/LaunchCatapultCapeRunways.txt
    The three runways' centre lines, end to end, for ProcAeroParts' automatic landing (owner, 2026-12-08: the
    autolander did not know the Cape runways). Read by src/LaunchCatapult/Cape.cs, handed out as Runway.Strips.
    One line per runway: name lat_a lon_a height_a lat_b lon_b height_b (degrees, metres above sea level),
    from data/sites/layout_cape_c.json, the fitted heights at each end.

src/LaunchCatapult/LaunchCatapultCapeLights.txt
    Every light fixture of the Cape model, in the format of LaunchCatapultLights.txt (tools/make_ksa_lights.py
    has the columns), so src/LaunchCatapult/Lights.cs makes them shine at night (owner, 2026-12-08: "before we
    commit we need lights on the cape runway"). The Kilimanjaro list is read out of the exported meshes; the
    Cape's export already lists each lens as (x, y, z, material) in plan coordinates (export_cape_c/model.json,
    "lights", written by blender/cape_airfield.py), without its facing or its kind. Those are read from where
    each lens stands:
      - on a runway (within its length and 45 m of its centre line): inset if within 30 m of the line (size
        0.075, the Kilimanjaro inset's), elevated beyond (0.15). A green inset at a runway end is the threshold
        bar, which shows green to a craft landing and red to one rolling out (ICAO Annex 14, 5.3.10 and 5.3.11):
        it becomes two lights facing each way. The rest are seen from all round. All carry the class "runway",
        so they reach as far as the Kilimanjaro runway's.
      - wigwag_a: runway guard lights, alternating within each pair (a = 0 and 0.5).
      - white off the runways: the floodlights on the hangar masts, shining down.
      - red off the runways: obstruction lights (airship hangar, mooring mast).
      - blue and green off the runways: taxiway edge (0.15) and centre line (0.075) lights.
    Each light goes to the 400 m square object that holds it (LC_Cape_<ix>_<iy>), in that object's frame: up,
    east, north from its anchor, horizontal distances scaled by HS as make_cape_mod.py scales the meshes.
"""
import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MOD = os.path.join(ROOT, "src", "LaunchCatapult")
sys.path.insert(0, os.path.join(ROOT, "tools"))
import cape_airfield_fit as F  # noqa: E402

M_PER_DEG = 111320.0
HS = (6371000.0 + 10.0) * math.pi / 180.0 / M_PER_DEG     # as make_cape_mod.py
COS = math.cos(math.radians(F.PAD[0]))


def latlon(x, y):
    return (F.PAD[0] + (F.CENTRE[1] + y) / M_PER_DEG, F.PAD[1] + (F.CENTRE[0] + x) / (M_PER_DEG * COS))


def plan(lat, lon):
    return ((lon - F.PAD[1]) * M_PER_DEG * COS - F.CENTRE[0], (lat - F.PAD[0]) * M_PER_DEG - F.CENTRE[1])


def main():
    layout = json.load(open(os.path.join(ROOT, "data", "sites", "layout_cape_c.json"), encoding="utf-8"))
    model = json.load(open(os.path.join(ROOT, "export_cape_c", "model.json"), encoding="utf-8"))

    # ---- runways
    runways, lines = [], ["# The Cape airfield's runways, end to end (tools/make_cape_extras.py; read by src/LaunchCatapult/Cape.cs).",
                          "# name lat_a lon_a height_a lat_b lon_b height_b   (degrees; metres above sea level, the fitted centre line)"]
    for r in layout["runways"]:
        a, b = r["pts"][0], r["pts"][-1]
        la, lo = latlon(a[0], a[1])
        lb, lob = latlon(b[0], b[1])
        lines.append(f"Cape_{r['name'].replace('/', '_')} {la:.9f} {lo:.9f} {a[2]:.2f} {lb:.9f} {lob:.9f} {b[2]:.2f}")
        ux, uy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(ux, uy)
        runways.append((a[0], a[1], ux / length, uy / length, length))
    put("LaunchCatapultCapeRunways.txt", lines)

    # ---- the squares' anchors, from the sites file make_cape_mod.py wrote
    squares = []
    for raw in open(os.path.join(MOD, "LaunchCatapultCapeSites.txt"), encoding="utf-8"):
        p = raw.split()
        if not p or p[0].startswith("#") or not p[0].startswith("LC_Cape_"):
            continue
        x, y = plan(float(p[1]), float(p[2]))
        squares.append((p[0], x, y, float(p[3])))
    if not squares:
        sys.exit("make_cape_extras: no LC_Cape_ squares in LaunchCatapultCapeSites.txt (run tools/make_cape_mod.py first)")

    def square_of(x, y):
        return min(squares, key=lambda s: max(abs(s[1] - x), abs(s[2] - y)))

    def on_runway(x, y):
        for ax, ay, ux, uy, length in runways:
            u = (x - ax) * ux + (y - ay) * uy
            v = -(x - ax) * uy + (y - ay) * ux
            if -30.0 <= u <= length + 30.0 and abs(v) <= 45.0:
                end = -1 if u < 12.0 else 1 if u > length - 12.0 else 0
                return (ux, uy), v, end
        return None

    out = ["# object kind colour up east north dir_up dir_east dir_north size a b [class]   (tools/make_cape_extras.py, from export_cape_c/model.json)"]
    counts = {}
    guard = 0
    for x, y, z, mat in model["lights"]:
        sid, sx, sy, elev = square_of(x, y)
        up, east, north = z - elev, (x - sx) * HS, (y - sy) * HS
        colour = mat.replace("light_", "") if mat.startswith("light_") else "yellow"

        def emit(kind, size, d=(0.0, 0.0, 0.0), a=0.0, b=0.0, cls="", col=None):
            out.append(f"{sid} {kind} {col or colour} {up:.3f} {east:.3f} {north:.3f} "
                       f"{d[0]:.4f} {d[1]:.4f} {d[2]:.4f} {size:.3f} {a:g} {b:g}{(' ' + cls) if cls else ''}")
            counts[(kind, cls or "-")] = counts.get((kind, cls or "-"), 0) + 1

        if mat == "wigwag_a":
            emit("guard", 0.26, a=0.5 * (guard % 2))
            guard += 1
            continue
        rw = on_runway(x, y)
        if rw is not None:
            (ux, uy), v, end = rw
            if abs(v) < 30.0:
                if colour == "green" and end != 0:
                    out_dir = (0.0, -ux * (1 if end < 0 else -1), -uy * (1 if end < 0 else -1))   # away from the runway: to a craft landing
                    emit("dir", 0.075, out_dir, cls="runway")
                    emit("dir", 0.075, (0.0, -out_dir[1], -out_dir[2]), cls="runway", col="red")
                else:
                    emit("omni", 0.075, cls="runway")
            else:
                emit("omni", 0.15, cls="runway")
            continue
        if colour == "white":
            emit("spot", 0.473, (-1.0, 0.0, 0.0))
        elif colour == "red":
            emit("omni", 0.3)
        elif colour == "blue":
            emit("omni", 0.15)
        else:
            emit("omni", 0.075)
    put("LaunchCatapultCapeLights.txt", out)
    print(f"make_cape_extras: {len(runways)} runways; {len(out) - 1} lights on {len({l.split()[0] for l in out[1:]})} squares: "
          + ", ".join(f"{k[0]}/{k[1]} {n}" for k, n in sorted(counts.items())))


def put(name, lines):
    with open(os.path.join(MOD, name), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
