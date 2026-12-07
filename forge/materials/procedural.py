"""Surfaces made by the forge itself, in numpy (BUILD 137): for when no outside program can make them.

Material Maker's command-line export crashes inside the program on this install (any graph, any target, any renderer —
its own shipped examples included), so the rock-salt recipe of forge/materials/mmgraph.py is written here a second time,
in numpy, to give the same surface with no outside program: wavy grey-white bands, thin darker seams, cubic grains, in
three states — cut (glassy), old (frosted) and wet (dark, mirror-smooth).

Every noise is made periodic (filtered in the frequency domain, or on a wrapped grid), so the set tiles with no seam.
`make(name, setting, size, seed)` returns {"colour", "normal", "height", "roughness", "ambient_occlusion"} as float arrays;
`save_set(arrs, folder, slot)` writes them with the forge's usual names (<slot>.png, _n, _height, _rough, _ao), the same
names a Filter Forge or Material Maker set has. Pure numpy and Pillow. Nothing here names a game.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

SETTINGS = {"halite": {"cut": {"seams": 0.6, "frost": 0.1, "wet": 0.0},
                       "old": {"seams": 0.45, "frost": 0.9, "wet": 0.0},
                       "wet": {"seams": 0.6, "frost": 0.0, "wet": 0.9}}}


def _norm(a: np.ndarray) -> np.ndarray:
    lo, hi = float(a.min()), float(a.max())
    return (a - lo) / (hi - lo + 1e-9)


def fractal(n: int, rng, fx: float, fy: float, falloff: float = 1.6) -> np.ndarray:
    """Periodic fractal noise: white noise shaped in the frequency domain. fx, fy: the frequency (cycles a tile) where
    the spectrum turns over along x and y — a small fy against fx stretches it into bands along x."""
    kx = np.fft.fftfreq(n) * n
    ky = np.fft.rfftfreq(n) * n
    KY, KX = np.meshgrid(kx, ky, indexing="ij")
    r = np.sqrt((KX / max(fx, 1e-3)) ** 2 + (KY / max(fy, 1e-3)) ** 2)
    amp = 1.0 / (1.0 + r) ** falloff
    amp[0, 0] = 0.0
    spec = (rng.standard_normal(amp.shape) + 1j * rng.standard_normal(amp.shape)) * amp
    return _norm(np.fft.irfft2(spec, s=(n, n)))


def warp(a: np.ndarray, dx: np.ndarray, dy: np.ndarray) -> np.ndarray:
    """Sample a at (x + dx, y + dy) pixels, wrapped, bilinear."""
    n = a.shape[0]
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    x, y = (xx + dx) % n, (yy + dy) % n
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = x - x0, y - y0
    x1, y1 = (x0 + 1) % n, (y0 + 1) % n
    return (a[y0, x0] * (1 - fx) * (1 - fy) + a[y0, x1] * fx * (1 - fy) + a[y1, x0] * (1 - fx) * fy + a[y1, x1] * fx * fy)


def cells(n: int, rng, count: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Periodic Worley cells on a count x count grid: (F1, F2 - F1, the cell's own random value), all 0..1."""
    g = count
    pts = rng.random((g, g, 2))
    val = rng.random((g, g))
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32) * (g / n)
    cx, cy = np.floor(xx).astype(int), np.floor(yy).astype(int)
    f1 = np.full((n, n), 9.0, np.float32)
    f2 = np.full((n, n), 9.0, np.float32)
    own = np.zeros((n, n), np.float32)
    for oy in (-1, 0, 1):
        for ox in (-1, 0, 1):
            gx, gy = (cx + ox) % g, (cy + oy) % g
            px = cx + ox + pts[gy, gx, 0]
            py = cy + oy + pts[gy, gx, 1]
            d = np.sqrt((xx - px) ** 2 + (yy - py) ** 2)
            closer = d < f1
            f2 = np.where(closer, f1, np.minimum(f2, d))
            own = np.where(closer, val[gy, gx], own)
            f1 = np.where(closer, d, f1)
    return np.clip(f1, 0, 1), np.clip(f2 - f1, 0, 1), own


def normal_from(height: np.ndarray, strength: float) -> np.ndarray:
    """A tangent-space normal map (OpenGL, green up) from a height map, with wrapped slopes."""
    gx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) * 0.5
    gy = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) * 0.5
    nx, ny, nz = -gx * strength, gy * strength, np.ones_like(height)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz)
    return np.stack([nx / ln, ny / ln, nz / ln], -1) * 0.5 + 0.5


def occlusion(height: np.ndarray, radius: int = 6) -> np.ndarray:
    """A soft cavity term: how far a point sits below the average of its wrapped neighbourhood."""
    acc = np.zeros_like(height)
    k = 0
    for dy in range(-radius, radius + 1, 3):
        for dx in range(-radius, radius + 1, 3):
            acc += np.roll(np.roll(height, dy, 0), dx, 1)
            k += 1
    return np.clip(1.0 - np.maximum(0.0, acc / k - height) * 3.0, 0.55, 1.0)


def _ramp(t: np.ndarray, stops: list) -> np.ndarray:
    xs = [s[0] for s in stops]
    out = np.zeros(t.shape + (3,), np.float32)
    for c in range(3):
        out[..., c] = np.interp(t, xs, [s[1][c] for s in stops])
    return out


def halite(size: int = 1024, setting: str = "cut", seed: int = 7) -> dict:
    v = SETTINGS["halite"][setting]
    rng = np.random.default_rng(seed)
    n = int(size)
    wave = fractal(n, rng, 2, 2, 2.4)
    wave2 = fractal(n, rng, 2, 2, 2.4)
    amp = n * 0.07
    dx, dy = (wave - 0.5) * amp, (wave2 - 0.5) * amp * 0.5
    broad = warp(fractal(n, rng, 0.6, 4, 2.8), dx, dy)                                 # a few broad, wavy strata
    fine = warp(fractal(n, rng, 1.0, 16, 2.0), dx, dy)
    bands = _norm(0.82 * broad + 0.18 * fine)
    seam_src = warp(fractal(n, rng, 0.6, 6, 2.8), dx, dy)
    seam = np.clip(np.abs(seam_src - 0.5) / 0.018, 0, 1)                           # 0 on the seam line, 1 away from it
    seam = 1.0 - v["seams"] * (1.0 - seam)
    f1, edge, own = cells(n, rng, 10)
    grain_lit = 0.80 + 0.20 * own                                                     # each crystal its own tone
    facet = 0.93 + 0.07 * np.clip(edge / 0.04, 0, 1)                                  # a fine line where two crystals meet
    height = (0.62 * bands + 0.38 * (1.0 - f1)) * (1.0 - 0.7 * (1.0 - seam)) * (0.92 + 0.08 * np.clip(edge * 6, 0, 1))
    height = _norm(height)
    colour = _ramp(bands, [(0.0, (0.60, 0.60, 0.59)), (0.35, (0.79, 0.79, 0.78)), (0.7, (0.89, 0.89, 0.87)),
                           (1.0, (0.95, 0.94, 0.92))])
    colour *= (0.55 + 0.45 * grain_lit)[..., None] * facet[..., None]
    colour *= (0.4 + 0.6 * seam)[..., None]                                           # the seams, darker grey
    frost_mask = np.clip((fractal(n, rng, 6, 6, 1.5) - 0.35) / 0.35, 0, 1)
    fa = 0.75 * v["frost"] * frost_mask
    colour = colour * (1 - fa[..., None]) + np.array([0.96, 0.96, 0.95]) * fa[..., None]
    colour *= (1.0 - 0.85 * v["wet"] * (1.0 - np.array([0.55, 0.56, 0.58])))
    rough = 0.10 + 0.18 * own
    frosted = 0.72 + 0.22 * fractal(n, rng, 9, 9, 1.4)
    rough = rough * (1 - 0.95 * v["frost"]) + frosted * 0.95 * v["frost"]
    rough = rough * (1 - 0.9 * v["wet"]) + 0.04 * 0.9 * v["wet"]
    return {"colour": np.clip(colour, 0, 1), "normal": normal_from(height, 6.0 * (1.0 - 0.5 * v["frost"])),
            "height": height, "roughness": np.clip(rough, 0, 1), "ambient_occlusion": occlusion(height)}


RECIPES = {"halite": halite}


def make(name: str, setting: str, size: int = 1024, seed: int = 7) -> dict:
    if name not in RECIPES:
        raise ValueError(f"no forge recipe {name!r}; the recipes are {', '.join(RECIPES)}")
    return RECIPES[name](size, setting, seed)


def save_set(arrs: dict, folder: Path, slot: str) -> dict:
    from . import look
    folder = Path(folder)
    files = {"colour": folder / f"{slot}.png", "normal": folder / f"{slot}_n.png", "height": folder / f"{slot}_height.png",
             "rough": folder / f"{slot}_rough.png", "ao": folder / f"{slot}_ao.png"}
    look.save(arrs["colour"], files["colour"])
    look.save(arrs["normal"], files["normal"])
    look.save(arrs["height"], files["height"], 16)
    look.save(arrs["roughness"], files["rough"])
    look.save(arrs["ambient_occlusion"], files["ao"])
    return {k: str(v) for k, v in files.items()}
