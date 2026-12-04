"""Real footprints (BUILD 100, from William's court still of 2026-11-22 13:22: "lm_utility_pole stands inside
lm_brick_wall_low"). A delivered model is fitted on the stage by its larger ground side (the game's Stage._fit: a thing is
scaled so max(width, depth) of its model matches max(width, depth) of its box; a tree or a body by its height), so a model
that came out chunkier than its plan box covers more ground than the plan says. This works out what each placed thing
really covers once its model is in, and which two overlap.

    python -m forge.threed.footprints overlaps <stage things.json> --models <game>/project/assets/models [--cache <json>]

Pure reading: model bounds come from the delivered .glb files (cached by size and time); nothing is changed. The dresser and
the interior dresser can take `real_box()` in place of a plan box. Nothing here names a game.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np

from . import areacheck_dressing as ad


def model_bounds(glb: Path, cache: dict | None = None) -> list[float] | None:
    """[x, y, z] size of a model's mesh (y up), cached by path, size and mtime."""
    glb = Path(glb)
    if not glb.exists():
        return None
    key = f"{glb}|{glb.stat().st_size}|{int(glb.stat().st_mtime)}"
    if cache is not None and key in cache:
        return cache[key]
    from .meshio import Glb
    P = np.asarray(Glb.load(glb).mesh()["P"], dtype=np.float64)
    size = [float(v) for v in (P.max(0) - P.min(0))]
    if cache is not None:
        cache[key] = size
    return size


def real_box(box_m, kind: str, bounds) -> tuple[float, float]:
    """(width, depth) on the ground once the model is fitted the game's way."""
    w, d = float(box_m[0]), float(box_m[1])
    h = float(box_m[2]) if len(box_m) > 2 else 1.0
    if not bounds:
        return w, d
    bx, by, bz = bounds
    if kind in ("tree", "body"):
        k = h / max(by, 1e-4)
    else:
        k = max(w, d) / max(bx, bz, 1e-4)
    return bx * k, bz * k


def overlaps(things: list[dict], models_dir: Path, cache: dict | None = None, min_m2: float = 0.04) -> list[dict]:
    """Pairs of placed things whose real footprints overlap (plan-built things and trees' crowns left out)."""
    found = {p.stem: p for p in Path(models_dir).rglob("*.glb")}
    rows = []
    for t in things:
        if t.get("plan_built") or not t.get("model") or t.get("kind") == "tree":
            continue
        b = model_bounds(found[t["model"]], cache) if t["model"] in found else None
        w, d = real_box(t.get("box_m") or [1, 1, 1], str(t.get("kind") or "prop"), b)
        rows.append({"id": t["id"], "model": t["model"], "at": t["at"], "turn": float(t.get("turn") or 0), "w": w, "d": d,
                     "delivered": b is not None, "plan": list((t.get("box_m") or [1, 1])[:2])})
    out = []
    for i, a in enumerate(rows):
        pa = ad.corners(a["at"], a["w"], a["d"], a["turn"])
        for b in rows[i + 1:]:
            if not (a["delivered"] or b["delivered"]):
                continue
            if math.hypot(a["at"][0] - b["at"][0], a["at"][1] - b["at"][1]) > (max(a["w"], a["d"]) + max(b["w"], b["d"])) / 2:
                continue
            area = _poly_overlap(pa, ad.corners(b["at"], b["w"], b["d"], b["turn"]))
            if area >= min_m2:
                out.append({"a": a["id"], "b": b["id"], "models": [a["model"], b["model"]], "m2": round(area, 2),
                            "a_real": [round(a["w"], 2), round(a["d"], 2)], "a_plan": a["plan"],
                            "b_real": [round(b["w"], 2), round(b["d"], 2)], "b_plan": b["plan"]})
    return sorted(out, key=lambda r: -r["m2"])


def _poly_overlap(p, q) -> float:
    """Area of two convex polygons' intersection (Sutherland–Hodgman)."""
    def clip(subject, a, b):
        out = []
        for i in range(len(subject)):
            cur, prev = subject[i], subject[i - 1]
            ic = (b[0] - a[0]) * (cur[1] - a[1]) - (b[1] - a[1]) * (cur[0] - a[0]) >= 0
            ip = (b[0] - a[0]) * (prev[1] - a[1]) - (b[1] - a[1]) * (prev[0] - a[0]) >= 0
            if ic:
                if not ip:
                    out.append(_cross(prev, cur, a, b))
                out.append(cur)
            elif ip:
                out.append(_cross(prev, cur, a, b))
        return out
    def area(poly):
        return abs(sum(poly[i][0] * poly[i - 1][1] - poly[i - 1][0] * poly[i][1] for i in range(len(poly)))) / 2
    if area(q) and sum(q[i][0] * q[i - 1][1] - q[i - 1][0] * q[i][1] for i in range(len(q))) < 0:
        q = q[::-1]
    r = list(p)
    for i in range(len(q)):
        if not r:
            break
        r = clip(r, q[i - 1], q[i])
    return area(r) if len(r) >= 3 else 0.0


def _cross(p1, p2, a, b):
    x1, y1, x2, y2 = p1[0], p1[1], p2[0], p2[1]
    x3, y3, x4, y4 = a[0], a[1], b[0], b[1]
    den = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4) or 1e-12
    t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / den
    return (x1 + t * (x2 - x1), y1 + t * (y2 - y1))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Real footprints (BUILD 100)")
    sub = ap.add_subparsers(dest="cmd")
    a = sub.add_parser("overlaps")
    a.add_argument("things")
    a.add_argument("--models", required=True)
    a.add_argument("--cache", default="")
    ns = ap.parse_args(argv)
    if ns.cmd != "overlaps":
        ap.print_help()
        return 1
    cache = {}
    if ns.cache and Path(ns.cache).exists():
        cache = json.loads(Path(ns.cache).read_text())
    things = json.loads(Path(ns.things).read_text(encoding="utf-8"))["things"]
    res = overlaps(things, Path(ns.models), cache)
    if ns.cache:
        Path(ns.cache).write_text(json.dumps(cache))
    for r in res:
        print(f"{r['m2']:5.2f} m²  {r['a']} ({r['models'][0]}: real {r['a_real']} vs plan {r['a_plan']})  ×  {r['b']} "
              f"({r['models'][1]}: real {r['b_real']} vs plan {r['b_plan']})")
    print(f"{len(res)} overlapping pairs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
