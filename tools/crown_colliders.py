"""
Makes the runway's collision surface flush with its pavement.

The runway is crowned: it falls 1.5 % from the centre line to each side (blender/airfield.py, CROWN).
Its collider was one flat box per 30 m bay across the whole formation, its top at the crown's mean
height: 0.30 m under the pavement on the centre line and 0.30 m over it at the 40 m edge. A wheel on
the centre line stood 0.3 m into the visible runway (owner, 2026-11-23: "sometimes the roadwheels
submerge half a wheel diameter into the ground, is the collision surface flush with the visual
mesh?").

This rewrites those boxes in src/LaunchCatapult/LaunchCatapultAssets.xml: each becomes two, one per
side of the centre line, tilted with the crown, their tops on the pavement. blender/airfield.py now
writes the same pair on a fresh export; this tool brings an already exported mod up to date without
a Blender run. Safe to run twice: boxes it has already split are left alone, and so is a file that
tools/fit_colliders.py has fitted (that tool runs after this one and renames every box).

    python tools/crown_colliders.py
"""
import math
import os
import re

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
XML = os.path.join(REPO, "src", "LaunchCatapult", "LaunchCatapultAssets.xml")
CROWN = 0.015           # blender/airfield.py
FORM = 40.0             # formation half width the old box's height was averaged over


def quat(ex, ey, ez):
    """KSA's QuaternionEx.CreateFromXyzRadians: (x, y, z, w)."""
    c1, c2, c3 = math.cos(ex / 2), math.cos(ey / 2), math.cos(ez / 2)
    s1, s2, s3 = math.sin(ex / 2), math.sin(ey / 2), math.sin(ez / 2)
    return (-c1 * s2 * s3 + c2 * c3 * s1, c1 * c3 * s2 + s1 * c2 * s3, c1 * c2 * s3 - s1 * c3 * s2, c1 * c2 * c3 + s1 * s2 * s3)


def mul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz)


def rot(q, v):
    x, y, z, w = q
    p = mul(mul(q, (v[0], v[1], v[2], 0.0)), (-x, -y, -z, w))
    return (p[0], p[1], p[2])


def euler(q):
    """The angles quat() makes this quaternion from."""
    x, y, z, w = q
    return (math.atan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y)),
            math.asin(max(-1.0, min(1.0, 2 * (w * y - z * x)))),
            math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z)))


# a round trip, so a wrong convention cannot slip through
for e in ((1.5582, 0.698, 1.5512), (0.3, -0.2, 2.9), (-1.1, 0.4, -0.7)):
    q0, q1 = quat(*e), quat(*euler(quat(*e)))
    assert min(sum((a - b) ** 2 for a, b in zip(q0, q1)), sum((a + b) ** 2 for a, b in zip(q0, q1))) < 1e-18, e

BOX = re.compile(r'( *)<Box Key="([^"]+)">\s*<LocationAsmb X="([^"]+)" Y="([^"]+)" Z="([^"]+)" />\s*<Collider2Asmb X="([^"]+)" Y="([^"]+)" Z="([^"]+)" />\s*'
                 r'<LengthX M="([^"]+)" />\s*<LengthY M="([^"]+)" />\s*<LengthZ M="([^"]+)" />\s*</Box>\n')


def fmt(v):
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def split_object(body):
    boxes = [m for m in BOX.finditer(body)]
    pavement = [m for m in boxes if m.group(11) == "1" and abs(float(m.group(9)) - 30.0) < 0.1 and not m.group(2).endswith(("a", "b"))]
    plain = [m for m in pavement if abs(float(m.group(10)) - 2 * FORM) < 0.01]
    out, last, made = [], 0, 0
    for m in pavement:
        ind, key = m.group(1), m.group(2)
        c = tuple(float(m.group(i)) for i in (3, 4, 5))
        q = quat(*(float(m.group(i)) for i in (6, 7, 8)))
        lx, ly = float(m.group(9)), float(m.group(10))
        ax, ay, az = rot(q, (1, 0, 0)), rot(q, (0, 1, 0)), rot(q, (0, 0, 1))
        # Which of the box's faces is its top: the object's frame has X up.
        us = 1.0 if az[0] >= 0.0 else -1.0
        # Where the centre line crosses this box, along its own Y. A formation-wide box is centred on
        # it; a wider one (a turn pad) is not, and the nearest formation-wide bay shows where it runs.
        ycl = 0.0
        if abs(ly - 2 * FORM) > 0.01 and plain:
            n = min(plain, key=lambda p: sum((float(p.group(3 + i)) - c[i]) ** 2 for i in range(3)))
            d = tuple(float(n.group(3 + i)) - c[i] for i in range(3))
            ycl = sum(d[i] * ay[i] for i in range(3))
        text = ""
        for tag, sgn in (("a", 1.0), ("b", -1.0)):
            length = ly / 2 - sgn * ycl                      # from the centre line to this side's edge
            if length < 0.5:
                continue
            a = math.atan(CROWN)
            th = -sgn * us * a
            zl = (0.0, -math.sin(th), math.cos(th))           # the tilted box's Z in the old box's axes
            top = (0.0, ycl + sgn * length / 2, us * (0.5 + CROWN * FORM / 2 - CROWN * length / 2))
            ctr = tuple(top[i] - 0.5 * us * zl[i] for i in range(3))
            pos = tuple(c[i] + ax[i] * ctr[0] + ay[i] * ctr[1] + az[i] * ctr[2] for i in range(3))
            ex, ey, ez = euler(mul(q, (math.sin(th / 2), 0.0, 0.0, math.cos(th / 2))))
            text += (f'{ind}<Box Key="{key}{tag}">\n{ind}  <LocationAsmb X="{fmt(pos[0])}" Y="{fmt(pos[1])}" Z="{fmt(pos[2])}" />\n'
                     f'{ind}  <Collider2Asmb X="{fmt(ex)}" Y="{fmt(ey)}" Z="{fmt(ez)}" />\n{ind}  <LengthX M="{fmt(lx)}" />\n'
                     f'{ind}  <LengthY M="{fmt(length / math.cos(a))}" />\n{ind}  <LengthZ M="1" />\n{ind}</Box>\n')
            made += 1
        out.append(body[last:m.start()] + text)
        last = m.end()
    out.append(body[last:])
    return "".join(out), len(pavement), made


s = open(XML, encoding="utf-8").read()
total = made_all = 0
# tools/fit_colliders.py runs after this tool and writes every box again under a new key, so the "a"/"b" endings that
# mark a box as split are gone from a file it has fitted. Such a file is crowned already: splitting its halves once
# more would tilt them twice (it did, 2026-12-04, before this check). Its own boxes are keyed Fit, Cov and Bldg.
if re.search(r'<Box Key="(Fit|Cov|Bldg)\d', s):
    print("nothing to do: tools/fit_colliders.py has fitted this file, and that runs after the crowning")
    raise SystemExit(0)
# tools/lift_over_ground.py runs after this tool as well and also writes the boxes of the pieces it lifts under plain
# keys. It leaves a line in the file's head.
if "tools/lift_over_ground.py" in s:
    print("nothing to do: tools/lift_over_ground.py has lifted this file's boxes, and that runs after the crowning")
    raise SystemExit(0)


def one(m):
    global total, made_all
    body, n, made = split_object(m.group(2))
    total += n
    made_all += made
    return m.group(1) + body + m.group(3)


s2 = re.sub(r'(<StaticObject Id="LC_Airfield_Runway_\d+">)(.*?)(</StaticObject>)', one, s, flags=re.S)
if total:
    open(XML, "w", encoding="utf-8", newline="\n").write(s2)
print(f"{total} runway pavement boxes replaced by {made_all} crowned ones in {XML}" if total else "nothing to do: the runway's boxes are already crowned")
