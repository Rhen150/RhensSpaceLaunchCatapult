"""
Makes the hangar's doorway flush with the apron, in the mod's exported mesh.

    python tools/flush_hangar_door.py

Owner, 2026-12-04: "there's some walls that stop the player from rolling off the runway into the hanger
... can you make it so the road is seamless". With the runway's parapet out of the taxiway's mouth
(tools/open_taxiway_mouth.py) two steps were left on the way in, both drawn by blender/airfield.py
(build_hangar):

  the hangar's floor slab stood 0.15 m above the apron;
  the door leaves' bottom rail, a concrete strip 1.6 m wide across the whole front, stood 0.30 m.

Neither had a collision box, so a wheel rolled through them. tools/fit_colliders.py then gives a raised
floor a box of its own, which would have made the 0.15 m a real kerb. Here the slab's top goes down to
0.02 m and the rail's to 0.03 m (the leaves' bottoms with it), so the apron's own box carries a craft
straight in. blender/airfield.py draws them so on a fresh export.

The hangar is found from its collision boxes in LaunchCatapultAssets.xml (the roof, 122 x 86 x 3 m, and the
back wall, 120 x 1 x 30 m), which give its place and its axes on the apron's piece. Run it before
tools/fit_colliders.py; tools/make_ksa_mod.py does. Safe to run twice: a second run finds nothing standing
at the old heights.
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import facility as F  # noqa: E402

PIECE = "LC_Airfield_Apron"
ROOF, BACK = (3.0, 86.0, 122.0), (1.0, 30.0, 120.0)        # the boxes' sizes, sorted (blender/airfield.py, the hangar's put())
ROOF_AT = (42.5, 31.0)                                     # the roof box's middle: m back from the door line, m above the apron
HALF_W, DEPTH = 60.0, 85.0                                 # build_hangar: W2, D
FLOOR = (0.15, 0.02)                                       # the slab's top: was, becomes
RAIL = (0.30, 0.03)                                        # the door rail's top and the leaves' bottoms
RAIL_ZONE = (-2.0, -0.15, 114.5)                           # the rail: from, to (m in front of the door line is negative), half length


def find(rows, sizes):
    for _, loc, eul, length in rows:
        if np.abs(np.sort(length) - np.array(sizes)).max() < 0.1:
            return np.array(loc), F.euler_matrix(eul), np.array(length)
    return None


def main():
    path = os.path.join(F.MESHES, PIECE + ".glb")
    if not (os.path.exists(path) and os.path.exists(F.XML)):
        print("flush_hangar_door: no apron in this build")
        return
    rows = F.read_boxes().get(PIECE, [])
    roof, back = find(rows, ROOF), find(rows, BACK)
    if roof is None or back is None:
        print("flush_hangar_door: the hangar's roof and back wall boxes were not found; nothing done")
        return
    c, A, length = roof
    width = A[:, int(np.argmin(np.abs(length - ROOF[2])))]
    depth = A[:, int(np.argmin(np.abs(length - ROOF[1])))]
    up = A[:, int(np.argmin(np.abs(length - ROOF[0])))]
    if up[0] < 0:
        up = -up                                            # a piece's own X is up
    if (back[0] - c) @ depth < 0:
        depth = -depth                                      # from the door to the back wall
    o = c - depth * ROOF_AT[0] - up * ROOF_AT[1]            # the middle of the door line, on the apron

    g = F.Glb(path)
    floor = rail = 0
    for _, prim in g.meshes():
        i = prim["attributes"]["POSITION"]
        V = g.get(i).astype(np.float64)
        x, y, z = (V - o) @ width, (V - o) @ depth, (V - o) @ up
        f = (np.abs(x) <= HALF_W + 0.05) & (y >= -0.05) & (y <= DEPTH + 0.05) & (np.abs(z - FLOOR[0]) < 0.02)
        r = (np.abs(x) <= RAIL_ZONE[2]) & (y >= RAIL_ZONE[0]) & (y <= RAIL_ZONE[1]) & (np.abs(z - RAIL[0]) < 0.02)
        if f.any() or r.any():
            V[f] += np.outer(FLOOR[1] - z[f], up)
            V[r] += np.outer(RAIL[1] - z[r], up)
            g.put(i, V.astype(np.float32))
            floor += int(f.sum())
            rail += int(r.sum())
    if not (floor or rail):
        print("flush_hangar_door: the hangar's floor and door rail are already flush with the apron")
        return
    g.save()
    print(f"flush_hangar_door: the hangar's floor ({floor} points) brought from {FLOOR[0]} to {FLOOR[1]} m above the apron, "
          f"its door rail ({rail} points) from {RAIL[0]} to {RAIL[1]} m")


if __name__ == "__main__":
    main()
