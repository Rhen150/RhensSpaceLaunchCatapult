"""
What the collision tools share: the mod's generated files (src/LaunchCatapult/) read into one frame.

    sites()            every piece's anchor: latitude, longitude, origin height
    Frame              any piece's own frame (x up, y east, z north, as KSA places a static object) to
                       and from one planet-fixed frame, so boxes and meshes of different pieces can be
                       compared and a box can be copied from one piece into another
    read_boxes()       each StaticObject's box colliders
    write_boxes()      puts a new set of boxes into each StaticObject
    Glb                a .glb read for editing: accessors out as arrays, new ones appended
    raster(), cast()   highest drawn surface and highest box top on a plan grid
    surfaces()         a piece's drawn surfaces on a grid, kept in a cache beside the meshes' export

The planet frame: the game puts a landmark at MeanRadius + its terrain height along the direction of
its latitude and longitude, and StaticSites.cs sets GroundOffset so the object's origin is at the
modelled height. Earth's MeanRadius is 6,371 km, so an anchor is at (6,371,000 + origin height) m
along its direction, with x up, y east, z north there. (The export's horizontal_scale, 0.9995, is the
same radius seen from the flat map the model was drawn on: 6,374,650 / 6,378,137.)
"""
import json
import math
import os
import re
import struct

import numpy as np

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
MOD = os.path.join(ROOT, "src", "LaunchCatapult")
XML = os.path.join(MOD, "LaunchCatapultAssets.xml")
SITES = os.path.join(MOD, "LaunchCatapultSites.txt")
MESHES = os.path.join(MOD, "Meshes")
MEAN_RADIUS = 6371000.0


# ---------------------------------------------------------------- rotations (KSA's Collider2Asmb)
def quat(ex, ey, ez):
    """KSA's QuaternionEx.CreateFromXyzRadians: (x, y, z, w). X first, then Y, then Z, as Blender's "XYZ"."""
    c1, c2, c3 = math.cos(ex / 2), math.cos(ey / 2), math.cos(ez / 2)
    s1, s2, s3 = math.sin(ex / 2), math.sin(ey / 2), math.sin(ez / 2)
    return (-c1 * s2 * s3 + c2 * c3 * s1, c1 * c3 * s2 + s1 * c2 * s3, c1 * c2 * s3 - s1 * c3 * s2, c1 * c2 * c3 + s1 * s2 * s3)


def rotm(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def euler_matrix(e):
    return rotm(quat(*e))


def euler_of(R):
    """The X, Y, Z angles euler_matrix() builds this rotation from (R = Rz Ry Rx)."""
    return (math.atan2(R[2, 1], R[2, 2]), math.asin(max(-1.0, min(1.0, -R[2, 0]))), math.atan2(R[1, 0], R[0, 0]))


# a round trip, so a wrong convention cannot slip through
for _e in ((1.5582, 0.698, 1.5512), (0.3, -0.2, 2.9), (-1.1, 0.4, -0.7), (1.5708, -0.3142, 1.5708)):
    assert np.allclose(euler_matrix(euler_of(euler_matrix(_e))), euler_matrix(_e), atol=1e-9), _e


# ---------------------------------------------------------------- places
def sites(path=SITES):
    out = {}
    for line in open(path, encoding="utf-8"):
        if line.startswith("#") or not line.strip():
            continue
        k, la, lo, h = line.split()[:4]
        out[k] = (float(la), float(lo), float(h))
    return out


def basis(lat, lon):
    la, lo = math.radians(lat), math.radians(lon)
    up = np.array([math.cos(la) * math.cos(lo), math.cos(la) * math.sin(lo), math.sin(la)])
    east = np.array([-math.sin(lo), math.cos(lo), 0.0])
    return up, east, np.cross(up, east)


class Frame:
    """Each piece's object frame against the planet frame: world = R[k] @ p + t[k]."""

    def __init__(self, st=None):
        self.st = st if st is not None else sites()
        self.R, self.t = {}, {}
        for k, (la, lo, h) in self.st.items():
            up, east, north = basis(la, lo)
            self.R[k] = np.stack([up, east, north], axis=1)
            self.t[k] = up * (MEAN_RADIUS + h)

    def to_world(self, k, p):
        return self.R[k] @ np.asarray(p, float) + self.t[k]

    def to_piece(self, k, w):
        return self.R[k].T @ (np.asarray(w, float) - self.t[k])

    def between(self, a, b):
        """Rotation and offset that take a point of piece a's frame into piece b's: p_b = M @ p_a + o."""
        M = self.R[b].T @ self.R[a]
        return M, self.R[b].T @ (self.t[a] - self.t[b])


# ---------------------------------------------------------------- the boxes in the assets file
_OBJ = re.compile(r'(<StaticObject Id="([^"]+)">)(.*?)(</StaticObject>)', re.S)
_BOX = re.compile(r'<Box Key="([^"]*)">(.*?)</Box>', re.S)
_COLLIDERS = re.compile(r'[ \t]*<Colliders>\s*<Collider Key=.*?</Collider>\s*</Colliders>\n', re.S)


def _v3(tag, s):
    t = re.search(r'<%s X="([^"]+)" Y="([^"]+)" Z="([^"]+)"' % tag, s)
    return [float(t.group(i)) for i in (1, 2, 3)] if t else [0.0, 0.0, 0.0]


def read_boxes(text=None):
    """{piece: [(key, location(3), euler(3), length(3))]}, each in the piece's own frame."""
    text = text if text is not None else open(XML, encoding="utf-8").read()
    out = {}
    for m in _OBJ.finditer(text):
        out[m.group(2)] = [(b.group(1), _v3("LocationAsmb", b.group(2)), _v3("Collider2Asmb", b.group(2)),
                            [float(re.search(r'<Length%s M="([^"]+)"' % a, b.group(2)).group(1)) for a in "XYZ"])
                           for b in _BOX.finditer(m.group(3))]
    return out


def _fmt(v):
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def write_boxes(new, text=None, path=XML):
    """Replaces the box colliders of every piece named in `new` ({piece: [(location, euler, length[, key stem])]}).
    A piece that had no Colliders block gets one, before its GroundOffset. Returns the new text and
    writes it when a path is given."""
    text = text if text is not None else open(XML, encoding="utf-8").read()

    def one(m):
        k, body = m.group(2), m.group(3)
        if k not in new:
            return m.group(0)
        rows = ["    <Colliders>\n      <Collider Key=\"Collider1\">\n        <Colliders>\n"]
        for i, row in enumerate(new[k], 1):
            loc, eul, length = row[:3]
            name = row[3] if len(row) > 3 else "Box"          # the key's stem: a tool may mark the boxes it made
            rows.append(f'          <Box Key="{name}{i}">\n'
                        f'            <LocationAsmb X="{_fmt(loc[0])}" Y="{_fmt(loc[1])}" Z="{_fmt(loc[2])}" />\n'
                        f'            <Collider2Asmb X="{_fmt(eul[0])}" Y="{_fmt(eul[1])}" Z="{_fmt(eul[2])}" />\n'
                        f'            <LengthX M="{_fmt(length[0])}" />\n            <LengthY M="{_fmt(length[1])}" />\n'
                        f'            <LengthZ M="{_fmt(length[2])}" />\n          </Box>\n')
        rows.append("        </Colliders>\n      </Collider>\n    </Colliders>\n")
        block = "".join(rows) if new[k] else ""
        if _COLLIDERS.search(body):
            body = _COLLIDERS.sub(lambda _: block, body, count=1)
        else:
            at = body.index("    <GroundOffset")
            body = body[:at] + block + body[at:]
        return m.group(1) + body + m.group(4)
    out = _OBJ.sub(one, text)
    if path:
        open(path, "w", encoding="utf-8", newline="\n").write(out)
    return out


# ---------------------------------------------------------------- mesh files
_DT = {5126: "<f4", 5125: "<u4", 5123: "<u2", 5121: "u1"}
_N = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


class Glb:
    """A binary glTF with one buffer. Accessors come out as arrays; a changed one is appended to the
    buffer as a new view (the old bytes stay in the file, unused: these edits are small)."""

    def __init__(self, path):
        b = open(path, "rb").read()
        assert b[:4] == b"glTF", path
        n = struct.unpack_from("<I", b, 12)[0]
        self.j = json.loads(b[20:20 + n])
        m = struct.unpack_from("<I", b, 20 + n)[0]
        self.bin = bytearray(b[28 + n:28 + n + m])
        self.path = path

    def get(self, i):
        a = self.j["accessors"][i]
        v = self.j["bufferViews"][a["bufferView"]]
        assert not v.get("byteStride"), "interleaved views are not handled"
        off = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        k = _N[a["type"]]
        return np.frombuffer(self.bin, _DT[a["componentType"]], a["count"] * k, off).reshape(a["count"], k).copy()

    def put(self, i, array):
        """Points accessor i at new values (same type, any count)."""
        a = self.j["accessors"][i]
        k = _N[a["type"]]
        if a["componentType"] == 5123 and array.max(initial=0) > 65535:
            a["componentType"] = 5125
        data = np.ascontiguousarray(array.reshape(-1, k), _DT[a["componentType"]]).tobytes()
        while len(self.bin) % 4:
            self.bin.append(0)
        old = self.j["bufferViews"][a["bufferView"]]
        view = {"buffer": 0, "byteOffset": len(self.bin), "byteLength": len(data)}
        if "target" in old:
            view["target"] = old["target"]
        self.bin += data
        self.j["bufferViews"].append(view)
        a["bufferView"], a["count"] = len(self.j["bufferViews"]) - 1, len(array.reshape(-1, k))
        a.pop("byteOffset", None)
        if "min" in a:
            a["min"], a["max"] = array.reshape(-1, k).min(0).tolist(), array.reshape(-1, k).max(0).tolist()

    def save(self, path=None):
        while len(self.bin) % 4:
            self.bin.append(0)
        self.j["buffers"][0]["byteLength"] = len(self.bin)
        js = json.dumps(self.j, separators=(",", ":")).encode("utf-8")
        js += b" " * (-len(js) % 4)
        total = 12 + 8 + len(js) + 8 + len(self.bin)
        with open(path or self.path, "wb") as f:
            f.write(b"glTF" + struct.pack("<II", 2, total) + struct.pack("<I", len(js)) + b"JSON" + js
                    + struct.pack("<I", len(self.bin)) + b"BIN\0" + bytes(self.bin))

    def meshes(self):
        """(mesh name, primitive) for every primitive."""
        return [(m.get("name", ""), p) for m in self.j["meshes"] for p in m["primitives"]]


def triangles(piece):
    """[(material name, vertices (n, 3) in the piece's frame, triangles (m, 3))] of a piece's mesh file."""
    g = Glb(os.path.join(MESHES, piece + ".glb"))
    return [(name.split("__")[-1], g.get(p["attributes"]["POSITION"]).astype(np.float64), g.get(p["indices"]).reshape(-1, 3).astype(np.int64))
            for name, p in g.meshes()]


# ---------------------------------------------------------------- plan grids
def raster(tris, x0, y0, nx, ny, step, top, tag=None, tag_value=0):
    """The highest point of the triangles ((n, 3, 3): east, north, up) in each grid cell, into `top`."""
    if not len(tris):
        return
    size = np.maximum(np.linalg.norm(tris[:, 1, :2] - tris[:, 0, :2], axis=1), np.linalg.norm(tris[:, 2, :2] - tris[:, 0, :2], axis=1))
    for lo, hi, k in ((0, 0.6, 2), (0.6, 2.5, 8), (2.5, 10, 30), (10, 40, 120), (40, 160, 480), (160, 1e9, 2000)):
        sel = tris[(size >= lo * step) & (size < hi * step)]
        if not len(sel):
            continue
        a, b = np.meshgrid(np.linspace(0, 1, k + 1), np.linspace(0, 1, k + 1))
        m = a + b <= 1.0001
        a, b = a[m], b[m]
        chunk = max(1, 4000000 // len(a))
        for s in range(0, len(sel), chunk):
            t = sel[s:s + chunk]
            P = (t[:, None, 0, :] + a[None, :, None] * (t[:, None, 1, :] - t[:, None, 0, :]) + b[None, :, None] * (t[:, None, 2, :] - t[:, None, 0, :])).reshape(-1, 3)
            ix = np.rint((P[:, 0] - x0) / step).astype(int)
            iy = np.rint((P[:, 1] - y0) / step).astype(int)
            ok = (ix >= 0) & (ix < nx) & (iy >= 0) & (iy < ny)
            flat, z = iy[ok] * nx + ix[ok], P[ok, 2]
            order = np.argsort(z)
            flat, z = flat[order], z[order]
            cur = top.ravel()
            better = np.isnan(cur[flat]) | (z > cur[flat])
            cur[flat[better]] = z[better]
            if tag is not None:
                tag.ravel()[flat[better]] = tag_value


def cast(boxes, x0, y0, step, top):
    """The highest box top in each grid cell, into `top`. boxes: [(centre(3), axes as columns (3, 3), half(3))]
    with east, north, up coordinates."""
    ny, nx = top.shape
    d = np.array([0.0, 0.0, -1.0])
    big = 1e5
    for c, A, h in boxes:
        r = float(np.linalg.norm(h))
        i0, i1 = max(0, int((c[0] - r - x0) / step)), min(nx, int((c[0] + r - x0) / step) + 2)
        j0, j1 = max(0, int((c[1] - r - y0) / step)), min(ny, int((c[1] + r - y0) / step) + 2)
        if i0 >= i1 or j0 >= j1:
            continue
        xs, ys = np.meshgrid(x0 + step * np.arange(i0, i1), y0 + step * np.arange(j0, j1))
        o = np.stack([xs.ravel() - c[0], ys.ravel() - c[1], np.full(xs.size, big - c[2])], axis=1)
        ol, dl = o @ A, d @ A
        t0 = np.full(len(o), -np.inf)
        t1 = np.full(len(o), np.inf)
        ok = np.ones(len(o), bool)
        for i in range(3):
            if abs(dl[i]) < 1e-9:
                ok &= np.abs(ol[:, i]) <= h[i]
            else:
                a, b = (-h[i] - ol[:, i]) / dl[i], (h[i] - ol[:, i]) / dl[i]
                t0 = np.maximum(t0, np.minimum(a, b))
                t1 = np.minimum(t1, np.maximum(a, b))
        ok &= t0 <= t1
        z = np.where(ok, big - t0, np.nan).reshape(xs.shape)
        cur = top[j0:j1, i0:i1]
        top[j0:j1, i0:i1] = np.where(np.isnan(cur), z, np.where(np.isnan(z), cur, np.maximum(cur, z)))


STEP = 0.5


def surfaces(piece, cache_dir=None, step=STEP):
    """A piece's drawn surfaces on a plan grid in its own frame (east = y, north = z, up = x):
        x0, y0, step   the grid: cell (j, i) is at east x0 + i * step, north y0 + j * step
        flat, ftag     highest surface that faces up (within 25 degrees), and which material it is
        anyt, atag     highest surface of any kind, and its material
        names          the material names the tags index
    Kept as <cache_dir>/<piece>.npz and made again when the mesh file is newer."""
    src = os.path.join(MESHES, piece + ".glb")
    cache_dir = cache_dir or os.path.join(ROOT, "export_cache", "surfaces")
    os.makedirs(cache_dir, exist_ok=True)
    dst = os.path.join(cache_dir, piece + ".npz")
    if os.path.exists(dst) and os.path.getmtime(dst) > os.path.getmtime(src):
        a = np.load(dst)
        if float(a["step"]) == step:
            return {k: a[k] for k in a.files}
    meshes = triangles(piece)
    allv = np.concatenate([V for _, V, _ in meshes])
    x0, x1, y0, y1 = allv[:, 1].min() - 5, allv[:, 1].max() + 5, allv[:, 2].min() - 5, allv[:, 2].max() + 5
    nx, ny = int((x1 - x0) / step) + 1, int((y1 - y0) / step) + 1
    flat = np.full((ny, nx), np.nan)
    anyt = np.full((ny, nx), np.nan)
    ftag = np.full((ny, nx), -1, np.int16)
    atag = np.full((ny, nx), -1, np.int16)
    names = []
    for name, V, tri in meshes:
        t = V[:, [1, 2, 0]][tri]
        n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        ln = np.linalg.norm(n, axis=1)
        nz = np.divide(n[:, 2], ln, out=np.zeros(len(t)), where=ln > 1e-12)
        names.append(name)
        raster(t, x0, y0, nx, ny, step, anyt, atag, len(names) - 1)
        raster(t[nz > 0.9], x0, y0, nx, ny, step, flat, ftag, len(names) - 1)
    out = dict(x0=np.float64(x0), y0=np.float64(y0), step=np.float64(step), flat=flat.astype(np.float32), ftag=ftag,
               anyt=anyt.astype(np.float32), atag=atag, names=np.array(names))
    np.savez_compressed(dst, **out)
    return out
