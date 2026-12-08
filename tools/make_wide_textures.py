"""
Makes the "wide" texture sets: a CC0 set laid out over K x K of its own tiles so that no part of the result is
a copy of another part, with a little broad variation on top.

    python tools/make_wide_textures.py [--only Asphalt012,Concrete034] [--size 2048] [--sheet FOLDER]

Why (owner, 2026-12-05, of the Cape airfield in Blender: "the textures look very tiled, any way to reduce
that?"): the game's static-object shader takes one colour, one normal and one roughness texture per material,
texture coordinates, and nothing else (StaticObjectRenderer: position, normal, one UV; a repeating sampler).
No vertex colours, no second texture, no noise. So the only place the repeat can be taken out is the texture
itself. A 1K asphalt set over 5 m repeated 400 times along a runway, and its cracks made the repeat plain.

Reads   assets/textures/cc0/<Set>/<Set>_1K-JPG_{Color,NormalGL,Roughness}.jpg
Writes  assets/textures/wide/<Set>_{Color,NormalGL,Roughness}.png      twice the source's pixels each way
        assets/textures/wide.json                                    {set: K}: the result covers K tiles each way

Everything that uses a set reads wide.json: the Blender materials (build_concept.py `_image`, `tex_material`),
the game's textures (tools/make_export_textures.py) and the two exporters, which scale texture coordinates by
1/K (tools/wide_uv.py). A set not in wide.json is used as it came.

How. Two kinds of set:

  grain   asphalt, concrete, ground, rock: no structure, only grain. The result is a weave of patches of the
          source, each taken from a random place in it, mirrored at random, blended into its neighbours across
          a bent boundary. A plain blend of two patches is flatter than either (the grain averages out), so the
          blend is scaled back up to the source's contrast: mean + sum(w (x - mean)) / sqrt(sum(w^2)), the
          variance-preserving blend of Heitz and Neyret's "High-Performance By-Example Noise" (2018), without
          their histogram step. Cracks and stains come out as pieces that do not line up, which is the point.
  ribbed  corrugated sheet: the ribs must stay exactly where they are. The set is split into its ribs (the
          mean along them, a profile across the sheet) and what is left (stains, scratches). Only what is left
          is woven, in patches moved along the ribs by any amount and across them by whole ribs, and the
          profile is put back.

Colour, roughness and normal of a set are woven with the same patches, so they still agree. Then colour and
roughness get a broad variation (waves of 3 to 20 m, a few per cent). The result repeats every K tiles and
wraps, as the source does.

At K = 4 and twice the pixels, a wide texture has half the source's pixels per metre: asphalt is 102 pixels a
metre where it was 205. That is the price; K = 3 would be 137 and a 15 m repeat.
"""
import argparse
import json
import os
import zlib

import numpy as np
from PIL import Image

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SRC = os.path.join(ROOT, "assets", "textures", "cc0")
OUT = os.path.join(ROOT, "assets", "textures", "wide")
INDEX = os.path.join(ROOT, "assets", "textures", "wide.json")

# k: tiles each way. pitch: a patch's size in tiles (across, along for ribbed). macro: the broad variation of
# the colour, as its standard deviation. rough: the same for roughness.
SETS = {
    "Asphalt012": dict(k=4, kind="grain", pitch=0.42, macro=0.035, rough=0.02),
    "Concrete034": dict(k=4, kind="grain", pitch=0.5, macro=0.03, rough=0.02),
    "Ground037": dict(k=4, kind="grain", pitch=0.5, macro=0.06, rough=0.0),
    "Rock030": dict(k=4, kind="grain", pitch=0.5, macro=0.06, rough=0.0),
    "CorrugatedSteel005": dict(k=4, kind="ribbed", pitch=(0.5, 1.0), macro=0.03, rough=0.02),
}


def waves(rng, h, w, kmin, kmax, slope=1.2, stretch=(1.0, 1.0)):
    """Noise that wraps, standard deviation 1: random waves of kmin to kmax cycles across the picture, the long
    ones strongest. stretch (x, y) over 1 makes it longer that way."""
    ky = np.fft.fftfreq(h, 1.0 / h)[:, None] * stretch[1]
    kx = np.fft.fftfreq(w, 1.0 / w)[None, :] * stretch[0]
    k = np.hypot(kx, ky)
    amp = np.where((k >= kmin) & (k <= kmax), 1.0 / np.maximum(k, 1e-6) ** slope, 0.0)
    f = np.fft.ifft2(amp * np.exp(2j * np.pi * rng.random((h, w)))).real
    return (f / f.std()).astype(np.float32)


def weave(rng, layers, K, G, mean, flip=(True, True), step_x=1, sharp=3.0, bend=0.3):
    """layers: [(array (ny, nx, c), is_normal)], all one tile, woven with the same patches into (ny K, nx K, c).
    G: patches across and up the result. mean: per layer, what the blend is taken about (None: its own mean).
    step_x: patches are moved across by whole multiples of this many pixels."""
    ny, nx = layers[0][0].shape[:2]
    H, W = ny * K, nx * K
    Gx, Gy = G
    yy, xx = np.mgrid[0:H, 0:W]
    u = xx / W * Gx + bend * waves(rng, H, W, 1, max(Gx, Gy))
    v = yy / H * Gy + bend * waves(rng, H, W, 1, max(Gx, Gy))
    i0, j0 = np.floor(u).astype(np.int64), np.floor(v).astype(np.int64)
    fu, fv = (u - i0).astype(np.float32), (v - j0).astype(np.float32)

    def ease(t):
        a, b = t ** sharp, (1.0 - t) ** sharp
        return a / (a + b)
    wu, wv = ease(fu), ease(fv)
    ox = rng.integers(0, max(nx // step_x, 1), (Gy, Gx)) * step_x
    oy = rng.integers(0, ny, (Gy, Gx))
    fx = rng.integers(0, 2, (Gy, Gx)).astype(bool) & flip[0]
    fy = rng.integers(0, 2, (Gy, Gx)).astype(bool) & flip[1]
    means = [(a.reshape(-1, a.shape[2]).mean(0) if m is None else m) for (a, _), m in zip(layers, mean)]
    acc = [np.zeros((H, W, a.shape[2]), np.float32) for a, _ in layers]
    w2 = np.zeros((H, W), np.float32)
    for a in (0, 1):
        for b in (0, 1):
            w = (wu if a else 1.0 - wu) * (wv if b else 1.0 - wv)
            ii, jj = (i0 + a) % Gx, (j0 + b) % Gy
            mx, my = fx[jj, ii], fy[jj, ii]
            sx = (xx + ox[jj, ii]) % nx
            sy = (yy + oy[jj, ii]) % ny
            sx = np.where(mx, nx - 1 - sx, sx)
            sy = np.where(my, ny - 1 - sy, sy)
            for n, (arr, is_normal) in enumerate(layers):
                s = arr[sy, sx] - means[n]
                if is_normal:                           # a mirrored patch leans the other way
                    s[..., 0] = np.where(mx, -s[..., 0], s[..., 0])
                    s[..., 1] = np.where(my, -s[..., 1], s[..., 1])
                acc[n] += w[..., None] * s
            w2 += w * w
    gain = 1.0 / np.sqrt(w2)[..., None]
    return [m + a * gain for a, m in zip(acc, means)]


def load(name, kind, size):
    im = Image.open(os.path.join(SRC, name, f"{name}_1K-JPG_{kind}.jpg")).convert("RGB" if kind != "Roughness" else "L")
    im = im.resize(size, Image.LANCZOS)
    a = np.asarray(im, dtype=np.float32) / 255.0
    return a[..., None] if a.ndim == 2 else a


def make(name, spec, size):
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    K = spec["k"]
    w0, h0 = Image.open(os.path.join(SRC, name, f"{name}_1K-JPG_Color.jpg")).size
    W = size
    H = size * h0 // w0
    nx, ny = W // K, H // K
    col, rgh, nrm = load(name, "Color", (nx, ny)), load(name, "Roughness", (nx, ny)), load(name, "NormalGL", (nx, ny))
    nrm = nrm * 2.0 - 1.0
    layers = [(col, False), (rgh, False), (nrm, True)]
    if spec["kind"] == "grain":
        G = (max(int(round(K / spec["pitch"])), 2),) * 2
        zero = np.array([0.0, 0.0, float(nrm[..., 2].mean())], np.float32)
        col, rgh, nrm = weave(rng, layers, K, G, [None, None, zero])
        stretch = (1.0, 1.0)
    else:
        lean = nrm[..., 0]                                      # the ribs are in the normal map: its lean to the side
        if lean.mean(0).std() < nrm[..., 1].mean(1).std():
            raise SystemExit(f"{name}: the ribs run across the picture; this expects them up it")
        spectrum = np.abs(np.fft.rfft(lean.mean(0)))
        ribs = int(np.argmax(spectrum[1:]) + 1)                # ribs across one tile
        step = max(int(round(nx / ribs)), 1)

        def rib_part(a):
            """The mean across the sheet, less everything that does not come round once a rib: a broad band
            down the sheet is a stain, and would be a stripe every tile if it were kept with the ribs."""
            f = np.fft.rfft(a.mean(0), axis=0)
            f[np.arange(len(f)) % ribs != 0] = 0.0
            return np.fft.irfft(f, n=a.shape[1], axis=0).astype(np.float32)[None]
        prof = [rib_part(a) for a, _ in layers]                # the ribs: a profile across the sheet
        rest = [(a - p, n) for (a, n), p in zip(layers, prof)]
        px, py = spec["pitch"]
        G = (max(int(round(K / px)), 2), max(int(round(K / py)), 2))
        woven = weave(rng, rest, K, G, [None, None, None], flip=(False, True), step_x=step, bend=0.15)
        col, rgh, nrm = [np.tile(p, (H, K, 1)) + r for p, r in zip(prof, woven)]
        stretch = (1.0, 4.0)                                    # stains run down the sheet
        print(f"  {name}: {ribs} ribs a tile, patches moved across by {step} px")
    # broad variation: waves of a twentieth of the picture and longer
    col = col * (1.0 + spec["macro"] * np.clip(waves(rng, H, W, 1, 7, stretch=stretch), -2.5, 2.5)[..., None])
    if spec.get("rough"):
        rgh = rgh + spec["rough"] * np.clip(waves(rng, H, W, 1, 7, stretch=stretch), -2.5, 2.5)[..., None]
    ln = np.sqrt((nrm[..., :2] ** 2).sum(-1, keepdims=True))
    nrm[..., :2] *= np.minimum(1.0, 0.97 / np.maximum(ln, 1e-6))
    nrm[..., 2] = np.sqrt(np.maximum(1.0 - (nrm[..., :2] ** 2).sum(-1), 0.0))
    os.makedirs(OUT, exist_ok=True)

    def save(a, kind):
        a = (np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)
        Image.fromarray(a[..., 0] if a.shape[2] == 1 else a).save(os.path.join(OUT, f"{name}_{kind}.png"))
    save(col, "Color")
    save(rgh, "Roughness")
    save(nrm * 0.5 + 0.5, "NormalGL")
    return (W, H)


def sheet(folder, names):
    """For looking at: each set as it was (the source tiled K times) beside the wide one, at a quarter size."""
    os.makedirs(folder, exist_ok=True)
    for name in names:
        K = SETS[name]["k"]
        wide = Image.open(os.path.join(OUT, f"{name}_Color.png"))
        W, H = wide.size
        src = Image.open(os.path.join(SRC, name, f"{name}_1K-JPG_Color.jpg")).convert("RGB").resize((W // K, H // K), Image.LANCZOS)
        old = Image.new("RGB", (W, H))
        for i in range(K):
            for j in range(K):
                old.paste(src, (i * W // K, j * H // K))
        both = Image.new("RGB", (W * 2 + 16, H), (255, 255, 255))
        both.paste(old, (0, 0))
        both.paste(wide, (W + 16, 0))
        both.resize((both.size[0] // 2, both.size[1] // 2), Image.LANCZOS).save(os.path.join(folder, f"{name}_before_after.png"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--size", type=int, default=2048, help="width of a wide texture in pixels")
    ap.add_argument("--sheet", default="", help="folder for before-and-after pictures")
    a = ap.parse_args()
    names = [n for n in SETS if not a.only or n in a.only.split(",")]
    for n in names:
        w, h = make(n, SETS[n], a.size)
        print(f"{n}: {w} x {h} px over {SETS[n]['k']} x {SETS[n]['k']} tiles")
    index = json.load(open(INDEX)) if os.path.exists(INDEX) else {}
    index.update({n: SETS[n]["k"] for n in names})
    json.dump(index, open(INDEX, "w"), indent=1, sort_keys=True)
    if a.sheet:
        sheet(a.sheet, names)


if __name__ == "__main__":
    main()
