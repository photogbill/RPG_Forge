"""The ground of one real place, from DTED and shaped so what stands there fits (BUILD 136 follow-up) -- Claude Opus,
2026-12-05. ✦ William 2026-12-05 10:01: "go ahead and adjust the elevation so that things fit and look natural".

DTED Level 0 has one height every ~900 m, so across a place a few hundred metres wide it gives the true height above sea
and the true fall of the land, and nothing finer. The rest is made here, in the open, and the provenance says so:
  1. the real heights: DTED, bilinear, at every post of the place (rotated to the place's own axes); where the spec gives
     max_regional_slope and DTED's fall across the place is steeper (a peak one post away leaking into a flat), the slope
     is eased to it, keeping the height and the direction the land falls (the provenance gives both numbers);
  2. relief below DTED's scale: seeded value noise (forge.terrain.bake.detail_noise), sized by the spec -- a desert
     floor's swells, a bajada's rolls -- and, where asked, washes: shallow channels that run downhill;
  3. the land meets what stands on it: pads levelled and feathered back, roads laid at no more than their grade
     (their line follows the ground, smoothed), a river's channel cut with its banks; then the edges blended out.
A spec (JSON, a game's own file) says where: lat, lon, rotate_deg (the place's +x as a compass bearing, 90 = east),
size_m [W, D], post_m, and the shaping lists. Coordinates are the kinds' own: metres from the place's centre, x along
the place's +x, y along its +y ("north" in the place). Writes <out>/<id>.npy (rows from the place's north edge),
<out>/<id>.ground.json (where, the range, the provenance) and <out>/<id>.relief.png (a shaded picture, stamped greybox).
Pure numpy; no graphics card; nothing of the DTED data itself is written beyond this place's grid.

    python -m forge.terrain.place_ground <spec.json> [--out out/places_ground/<game>]
"""
from __future__ import annotations

import argparse
import json
import math
from datetime import datetime
from pathlib import Path

import numpy as np

from .bake import CREDIT, DISCLAIMER, SOURCE, detail_noise, hillshade
from .dted import M_PER_DEG_LAT, M_PER_DEG_LON_EQ, Library

ROOT = Path(__file__).resolve().parents[2]


def _seg_dist(X, Y, line):
    """Distance from every post to a polyline, and the position along it (metres from its start)."""
    best = np.full(X.shape, np.inf)
    along = np.zeros(X.shape)
    run = 0.0
    for (ax, ay), (bx, by) in zip(line[:-1], line[1:]):
        dx, dy = bx - ax, by - ay
        L2 = dx * dx + dy * dy or 1e-9
        t = np.clip(((X - ax) * dx + (Y - ay) * dy) / L2, 0, 1)
        d = np.hypot(X - (ax + t * dx), Y - (ay + t * dy))
        m = d < best
        best = np.where(m, d, best)
        along = np.where(m, run + t * math.sqrt(L2), along)
        run += math.sqrt(L2)
    return best, along


def _smooth1d(v, k):
    if k < 2:
        return v
    c = np.convolve(np.pad(v, k, mode="edge"), np.ones(2 * k + 1) / (2 * k + 1), mode="same")
    return c[k:-k]


def _ease(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def make(spec: dict, lib: Library) -> dict:
    W, D = [float(v) for v in spec["size_m"]]
    post = float(spec.get("post_m", 2.0))
    nx, ny = int(round(W / post)) + 1, int(round(D / post)) + 1
    xs = np.linspace(-W / 2, W / 2, nx)
    ys = np.linspace(D / 2, -D / 2, ny)                    # rows from the place's north edge
    X, Y = np.meshgrid(xs, ys)
    # 1. the real heights
    lat0, lon0 = float(spec["lat"]), float(spec["lon"])
    a = math.radians(float(spec.get("rotate_deg", 90.0)) - 90.0)   # the place's +x as a bearing; 90 = east
    E = X * math.cos(a) + Y * math.sin(a)                   # metres east (a clockwise turn of the place)
    N = -X * math.sin(a) + Y * math.cos(a)                  # metres north
    LAT = lat0 + N / M_PER_DEG_LAT
    LON = lon0 + E / (M_PER_DEG_LON_EQ * math.cos(math.radians(lat0)))
    H = np.zeros(X.shape)
    missing = 0
    for j in range(ny):
        for i in range(nx):
            h, _ = lib.height_at(float(LAT[j, i]), float(LON[j, i]))
            if h is None:
                missing += 1
                h = 0.0
            H[j, i] = h
    real = H.copy()
    # the regional slope: DTED's posts are ~900 m apart, so a peak one post away leaks its flank into the flat between
    # (Picacho: 10.6 % where the land by the interstate is a gentle bajada). Keep the height and the way the land falls;
    # ease the slope to the spec's natural most (max_regional_slope), and say so.
    A = np.c_[X.ravel(), Y.ravel(), np.ones(X.size)]
    (gx, gy, c0), *_ = np.linalg.lstsq(A, H.ravel(), rcond=None)
    slope0 = math.hypot(gx, gy)
    cap = spec.get("max_regional_slope")
    eased = None
    if cap is not None and slope0 > float(cap):
        k = float(cap) / slope0
        H = c0 + k * (gx * X + gy * Y) + (H - (c0 + gx * X + gy * Y))
        eased = [round(slope0 * 100, 2), round(float(cap) * 100, 2)]
    # 2. relief below the data's scale
    det = spec.get("detail") or {}
    if det.get("amplitude_m"):
        H = H + detail_noise(H.shape, float(det["amplitude_m"]), int(det.get("seed", 1)), int(det.get("octaves", 4)))
    for w_ in spec.get("washes", []):
        d, _ = _seg_dist(X, Y, w_["line"])
        H = H - float(w_.get("depth", 0.8)) * (1 - _ease(d / float(w_.get("width", 6.0))))
    for b in spec.get("rises", []):                         # a low rocky rise, a swell
        r = np.hypot(X - b["at"][0], Y - b["at"][1]) / float(b["radius"])
        H = H + float(b["height"]) * (1 - _ease(r))
    # 3. the land meets what stands on it
    for c in spec.get("channels", []):                      # a river's channel: a flat bed, sloped banks, the bank top
        d, _ = _seg_dist(X, Y, c["line"])
        half, bank, depth = float(c["width"]) / 2, float(c.get("bank_m", 6.0)), float(c["depth"])
        top = float(np.median(H[d < half + bank + 30])) if (d < half + bank + 30).any() else float(H.mean())
        bed = top - depth
        inside = d <= half
        slope = (d > half) & (d < half + bank)
        H = np.where(inside, bed, H)
        H = np.where(slope, bed + depth * _ease((d - half) / bank), H)
        near = (d >= half + bank) & (d < half + bank + 20)        # the banks levelled into the land
        w = 1 - _ease((d - half - bank) / 20)
        H = np.where(near, H * (1 - w) + top * w, H)
    for p in spec.get("pads", []):
        x0, y0, x1, y1 = p["rect"]
        dx = np.maximum(np.maximum(x0 - X, X - x1), 0)
        dy = np.maximum(np.maximum(y0 - Y, Y - y1), 0)
        d = np.hypot(dx, dy)
        inside = d == 0
        level = float(p["at"]) if isinstance(p.get("at"), (int, float)) else float(H[inside].mean()) if inside.any() else float(H.mean())
        p["_level"] = level
        f = float(p.get("falloff_m", 12.0))
        w = 1 - _ease(d / f)
        H = H * (1 - w) + level * w
    for rd in spec.get("roads", []):
        line = rd["line"]
        d, along = _seg_dist(X, Y, line)
        half, fall = float(rd["width"]) / 2, float(rd.get("falloff_m", 8.0))
        Ltot = sum(math.hypot(b[0] - a_[0], b[1] - a_[1]) for a_, b in zip(line[:-1], line[1:]))
        n = max(2, int(Ltot / post) + 1)
        prof_s = np.linspace(0, Ltot, n)
        # the ground's height along the road's line, smoothed, then held to the road's grade
        on = d < half
        prof = np.interp(prof_s, along[on].ravel(), H[on].ravel()) if on.any() else np.full(n, float(H.mean()))
        order = np.argsort(along[on].ravel()) if on.any() else None
        if on.any():
            sa = along[on].ravel()[order]
            sh = H[on].ravel()[order]
            prof = np.interp(prof_s, sa, sh)
        prof = _smooth1d(prof, max(2, int(float(rd.get("smooth_m", 40.0)) / post)))
        g = float(rd.get("max_grade", 0.05)) * (Ltot / (n - 1))
        for k in range(1, n):
            prof[k] = np.clip(prof[k], prof[k - 1] - g, prof[k - 1] + g)
        if rd.get("level"):
            prof[:] = prof.mean()
        roadh = np.interp(along, prof_s, prof)
        w = 1 - _ease((d - half) / fall)
        w = np.where(d <= half, 1.0, w)
        H = H * (1 - w) + roadh * w
        rd["_profile"] = [round(float(v), 2) for v in prof[:: max(1, n // 20)]]
    lo, hi = float(H.min()), float(H.max())
    meta = {"id": spec["id"], "lat": lat0, "lon": lon0, "rotate_deg": float(spec.get("rotate_deg", 90.0)),
            "size_m": [W, D], "post_m": post, "pixels": [nx, ny], "range_m": [round(lo, 3), round(hi, 3)],
            "real_range_m": [round(float(real.min()), 2), round(float(real.max()), 2)], "missing_posts": missing,
            "regional_slope_pct": round(slope0 * 100, 2), "slope_eased_pct": eased,
            "pads": [{"rect": p["rect"], "level_m": round(p["_level"], 2)} for p in spec.get("pads", [])],
            "roads": [{"line": r["line"], "width": r["width"], "profile_m": r.get("_profile")} for r in spec.get("roads", [])],
            "source": SOURCE, "credit": CREDIT, "disclaimer": DISCLAIMER,
            "made": ("the place's height above sea and the fall of its land are DTED Level 0's (one post every ~900 m); "
                     "everything finer is made here: seeded relief, washes and rises as the spec names them, pads levelled, "
                     "roads held to their grade, channels cut. Not survey data."),
            "written": datetime.now().isoformat(timespec="seconds"), "by": "forge/terrain/place_ground.py (BUILD 136 follow-up)"}
    return {"h": H.astype(np.float32), "meta": meta}


def write(spec: dict, out: Path, lib: Library) -> dict:
    r = make(spec, lib)
    out.mkdir(parents=True, exist_ok=True)
    np.save(out / f"{spec['id']}.npy", r["h"])
    (out / f"{spec['id']}.ground.json").write_text(json.dumps(r["meta"], indent=1), encoding="utf-8")
    try:
        from PIL import Image, ImageDraw
        sh = hillshade(r["h"].astype(float), float(spec.get("post_m", 2.0)))
        img = Image.fromarray((np.clip(sh, 0, 1) * 255).astype(np.uint8)).convert("RGB")
        k = max(1, 900 // max(img.size))
        img = img.resize((img.width * k, img.height * k))
        d = ImageDraw.Draw(img)
        d.rectangle([0, 0, img.width, 18], fill=(150, 40, 30))
        lo, hi = r["meta"]["range_m"]
        d.text((4, 3), f"greybox -- {spec['id']}: {lo:.1f}-{hi:.1f} m above sea (DTED L0 + made relief)", fill=(255, 255, 255))
        img.save(out / f"{spec['id']}.relief.png")
    except Exception:  # noqa: BLE001
        pass
    return r["meta"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m forge.terrain.place_ground")
    ap.add_argument("specs", nargs="+")
    ap.add_argument("--out", default="")
    ap.add_argument("--dted", default=str(ROOT / "local" / "dted"))
    a = ap.parse_args(argv)
    lib = Library.open(a.dted)
    for sp in a.specs:
        spec = json.loads(Path(sp).read_text(encoding="utf-8"))
        out = Path(a.out) if a.out else ROOT / "out" / "places_ground" / spec.get("game", "game")
        m = write(spec, out, lib)
        print(spec["id"], "range", m["range_m"], "real", m["real_range_m"], "missing", m["missing_posts"], "->", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
