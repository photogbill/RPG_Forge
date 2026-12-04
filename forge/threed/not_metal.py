"""False metal put right (BUILD 100, found while dressing Linden Mills indoors).

The image-to-3D step marks some plainly non-metal things as metal over almost all their surface: a corduroy couch at 97%, a
pine coffee table at 96%, a black cat at 99%, an Angus cow at 88%, a man in a suit at 81% (the world list's colour check reads
the share and, past 85%, skips the colour check altogether because "a metal's brightness comes from what it reflects"). In the
game a fully metal fur or fabric reflects the sky like dark chrome. This takes the metal off a model whose own words name no
metal: every material's metalness (the metallicRoughness texture's blue channel, or metallicFactor) goes to 0; roughness is
kept. A thing whose words do name a metal (brass, steel, iron, chrome …) is left alone — a person decides those.

    python -m forge.threed.not_metal scan  [--state <wanted_3d/_state>] [--min 0.5]   which made models look falsely metal
    python -m forge.threed.not_metal fix <src.glb> <dst.glb> --words "<the item's words>"   one model, written beside

Nothing here changes the world list, its state or a delivered model: the queue's own step (world._put_right, after the glass
fix) is where it belongs, and it writes `<id>__not_metal.glb` beside the model as made, as the glass fix does.
Nothing here names a game.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import numpy as np

from .meshio import Glb

METAL_WORDS = ("metal", "steel", "iron", "brass", "bronze", "copper", "chrome", "chromed", "aluminium", "aluminum", "tin ",
               "tinned", "pewter", "silver", "gold", "golden", "nickel", "zinc", "galvanised", "galvanized", "stainless",
               "cast-iron", "wrought", "foil", "mirror", "armour", "armor", "gun", "rifle", "pistol", "blade", "knife", "sword",
               "engine", "machine", "robot", "server", "rack", "drone", "car", "truck", "motorcycle", "bicycle", "trumpet",
               "cornet", "horn", "clarinet", "saxophone", "tuba", "lantern", "pump", "can ", "cans", "kettle", "pot ")


def names_metal(words: str) -> list[str]:
    """The metal words an item's own words use (a thing that names one is left for a person)."""
    if not str(words or "").strip():
        return ["(no words to go by)"]                       # nothing to judge by: a person decides
    low = str(words).lower()
    w = " " + re.sub(r"[^a-z ]", " ", low) + " "             # wrought-aluminium -> wrought aluminium
    wh = " " + re.sub(r"[^a-z\- ]", " ", low) + " "         # cast-iron kept whole too
    return [m for m in METAL_WORDS if (" " + m.strip() + " ") in w or (" " + m.strip() + " ") in wh]


def metal_share(g: Glb, m: dict | None = None, from_: float = 0.8) -> float:
    """Share of texels (all materials' metallicRoughness, blue x metallicFactor) at or above `from_`."""
    tot, hit = 0, 0
    for mat in (m or g.mesh())["materials"] or []:
        pbr = mat.get("pbrMetallicRoughness") or {}
        f = float(pbr.get("metallicFactor", 1.0))
        img = g.texture_image(mat, "metallicRoughnessTexture")
        if img is None:
            tot += 1
            hit += int(f >= from_)
            continue
        a = np.asarray(img.convert("RGB"))[:, :, 2].astype(np.float32) / 255.0 * f
        tot += a.size
        hit += int((a >= from_).sum())
    return hit / tot if tot else 0.0


def fix(src: Path, dst: Path, words: str = "", force: bool = False) -> dict:
    from PIL import Image
    named = names_metal(words)
    if named and not force:
        return {"ok": True, "changed": False, "why": f"its words name metal ({', '.join(named[:4])}): left for a person"}
    g = Glb.load(src)
    m = g.mesh()
    before = metal_share(g, m)
    done = set()
    for mat in m["materials"] or []:
        pbr = mat.get("pbrMetallicRoughness")
        if pbr is None:
            continue
        ref = pbr.get("metallicRoughnessTexture")
        if ref and int(ref["index"]) not in done:
            img = g.texture_image(mat, "metallicRoughnessTexture")
            a = np.asarray(img.convert("RGBA" if "A" in img.mode else "RGB")).copy()
            a[:, :, 2] = 0                                   # glTF: G = roughness (kept), B = metalness
            g.replace_image(int(ref["index"]), Image.fromarray(a, "RGBA" if a.shape[2] == 4 else "RGB"))
            done.add(int(ref["index"]))
        pbr["metallicFactor"] = 0.0
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    g.save(dst)
    after = metal_share(Glb.load(dst))
    return {"ok": True, "changed": True, "before": round(before, 3), "after": round(after, 3)}


def scan(state_dir: Path, wanted_dir: Path | None = None, min_share: float = 0.5) -> list[dict]:
    """Made models whose colour check found them mostly metal, with whether their words name a metal."""
    words = {}
    if wanted_dir and Path(wanted_dir).exists():
        for f in Path(wanted_dir).glob("*.json"):
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            for e in (d.get("entries") if isinstance(d, dict) else d) or []:
                if isinstance(e, dict) and e.get("id"):
                    words.setdefault(e["id"], e.get("words") or "")
    out = []
    for f in sorted(Path(state_dir).glob("*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for c in d.get("check_results") or []:
            if c.get("check") == "colour" and float(c.get("metal_share") or 0) >= min_share:
                w = words.get(f.stem) or d.get("words_used") or ""
                out.append({"id": f.stem, "state": d.get("state"), "kind": d.get("kind"), "metal_share": c["metal_share"],
                            "names_metal": names_metal(w), "model": d.get("model") or d.get("model_raw")})
    return sorted(out, key=lambda r: -r["metal_share"])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="False metal put right (BUILD 100)")
    sub = ap.add_subparsers(dest="cmd")
    a = sub.add_parser("scan")
    a.add_argument("--state", required=True)
    a.add_argument("--wanted", default="")
    a.add_argument("--min", type=float, default=0.5)
    b = sub.add_parser("fix")
    b.add_argument("src")
    b.add_argument("dst")
    b.add_argument("--words", default="")
    b.add_argument("--force", action="store_true")
    ns = ap.parse_args(argv)
    if ns.cmd == "scan":
        for r in scan(Path(ns.state), Path(ns.wanted) if ns.wanted else None, ns.min):
            flag = ("left for a person: " + ", ".join(r["names_metal"][:3])) if r["names_metal"] else "FALSE METAL: fix"
            print(f"{r['id']:34s} {r['state']:8s} {r['kind']:6s} {r['metal_share'] * 100:4.0f}%  {flag}")
        return 0
    if ns.cmd == "fix":
        print(json.dumps(fix(Path(ns.src), Path(ns.dst), ns.words, ns.force)))
        return 0
    ap.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
