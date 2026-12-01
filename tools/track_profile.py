"""
The launch track's vertical profile, shared by tools/site_fit.py and blender/build_concept.py.
Pure Python, no Blender. Numbers are the reference case in docs/reports/Electromagnetic launch
assist structures.md: 7.5 m/s^2 along the track, pull-up normal load <= 0.7 g, release at 268 m/s
and 45 degrees after 4,790 m, then a decelerator braking at 2 g that pitches the empty carrier over
with up to 1 g of extra downforce, then a level platform.
"""
import math

G = 9.81
ACCEL = 7.5
YARD = 700.0
PULLUP_G = 0.7
THETA_MAX = math.radians(45)
S_RELEASE = 4790.0
BRAKE_G = 3.0       # empty carrier; report range 2-3 g
PITCHOVER_G = 2.0   # extra downforce the trough applies while pitching the empty carrier over (inferred)
PLATFORM = 120.0


class Profile:
    """Chainage s (metres along the track) -> horizontal distance x, height z, slope theta."""

    DS = 0.5

    def __init__(self):
        S, X, Z, T, V = [0.0], [0.0], [0.0], [0.0], [0.0]
        s = x = z = th = 0.0
        ds = self.DS
        while s < S_RELEASE - 1e-9:
            v = math.sqrt(2 * ACCEL * max(s, 1e-6))
            if s > YARD and th < THETA_MAX:
                th = min(THETA_MAX, th + PULLUP_G * G / (v * v) * ds)
            x += math.cos(th) * ds
            z += math.sin(th) * ds
            s += ds
            S.append(s); X.append(x); Z.append(z); T.append(th); V.append(v)
        self.release = (s, x, z, th, math.sqrt(2 * ACCEL * s))
        v = self.release[4]
        while v > 0.5:
            dec = BRAKE_G * G + G * math.sin(th)
            k = G * (math.cos(th) + PITCHOVER_G) / max(v * v, 1.0)
            th = max(0.0, th - k * ds)
            v = math.sqrt(max(v * v - 2 * dec * ds, 0.0))
            x += math.cos(th) * ds
            z += math.sin(th) * ds
            s += ds
            S.append(s); X.append(x); Z.append(z); T.append(th); V.append(v)
        self.stop = (s, x, z)
        for _ in range(int(PLATFORM / ds)):
            x += ds
            s += ds
            S.append(s); X.append(x); Z.append(z); T.append(0.0); V.append(0.0)
        self.S, self.X, self.Z, self.T, self.V = S, X, Z, T, V
        self.length = s

    def at(self, s):
        if s <= 0:
            return s, 0.0, 0.0
        if s >= self.length:
            return self.X[-1] + (s - self.length), self.Z[-1], 0.0
        f = s / self.DS
        i = int(f)
        u = f - i
        return (self.X[i] + (self.X[i + 1] - self.X[i]) * u,
                self.Z[i] + (self.Z[i + 1] - self.Z[i]) * u,
                self.T[i] + (self.T[i + 1] - self.T[i]) * u)

    def s_of_x(self, x):
        if x <= 0:
            return x
        if x >= self.X[-1]:
            return self.length + (x - self.X[-1])
        lo, hi = 0, len(self.X) - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if self.X[mid] <= x:
                lo = mid
            else:
                hi = mid
        u = (x - self.X[lo]) / max(self.X[hi] - self.X[lo], 1e-9)
        return self.S[lo] + u * self.DS

    def z_of_x(self, x):
        return self.at(self.s_of_x(x))[1]
