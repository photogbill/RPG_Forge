"""Rest moves for an animal that already moves (BUILD 116 part 4): sit, lie, graze_step, the cat's own moves, tails and
ears alive at rest - keyed in Blender by blender/animal_rest.py, measured against the floor on every frame
(animal_floor), and put into the animal's moves file only when they pass.

    python -m forge.threed.animal_moves <moves.glb> --kind dog|cat|cow|deer|horse --id <seed> [--out <file>]
        [--shoulder <m>] [--moves sit,lie] [--baseline <pack.json>]

The pack's own clips are never sent through Blender again (a round trip resamples them and their feet move): the new
and the re-keyed clips are copied into the original file at the glTF level, matched by bone name. A re-keyed stand or
walk (the cat's tail, the tails and ears at rest) replaces the pack's one only when it measures as well as it did
(animal_check); a rest move goes in only when animal_floor passes it. What failed is named, with its numbers.
"""
from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import numpy as np

from . import animal_check, animal_floor
from .meshio import Glb

log = logging.getLogger("forge.threed.animal_moves")
REST_FAMILIES = ("sit", "lie", "groom", "graze_step")
DEFAULT_MOVES = {"dog": "sit,lie", "cat": "sit,lie,groom", "cow": "lie,graze_step", "deer": "graze_step,lie",
                 "horse": "graze_step"}


def kind_for(animal_kind: str) -> str:
    """The rest-move family of an animal kind (animal_library's kinds)."""
    k = (animal_kind or "").lower()
    if k in ("cat",):
        return "cat"
    if k in ("cow", "bull", "steer"):
        return "cow"
    if k in ("deer", "doe", "stag"):
        return "deer"
    if k in ("horse", "mustang", "mule", "donkey", "alpaca", "llama"):
        return "horse"
    return "dog"


def _family(name: str) -> str:
    return name[:-5] if name.endswith(("_down")) else name[:-3] if name.endswith("_up") else name


def merge(base_glb, add_glb, names, out) -> list[str]:
    """Copy the animations `names` from add_glb into base_glb (replacing any of the same name), channels matched by the
    target node's name. Returns the names copied."""
    b, a = Glb.load(base_glb), Glb.load(add_glb)
    bidx = {n.get("name"): i for i, n in enumerate(b.j.get("nodes", []))}
    anames = [n.get("name") for n in a.j.get("nodes", [])]
    keep = [x for x in b.j.get("animations", []) if x.get("name") not in names]
    done = []
    for an in a.j.get("animations", []):
        if an.get("name") not in names:
            continue
        samplers, channels = [], []
        for ch in an.get("channels", []):
            tgt = ch.get("target", {})
            node = anames[tgt.get("node")] if tgt.get("node") is not None else None
            if node not in bidx:
                continue
            s = an["samplers"][ch["sampler"]]
            t = np.asarray(a.accessor(s["input"]), dtype=np.float32).reshape(-1)
            v = np.asarray(a.accessor(s["output"]), dtype=np.float32)
            kind = {"translation": "VEC3", "scale": "VEC3", "rotation": "VEC4"}.get(tgt.get("path"), "VEC3")
            if v.ndim == 1:
                v = v.reshape(len(t), -1)
            ii = b.add_accessor(t.reshape(-1, 1), "SCALAR", minmax=True)
            oo = b.add_accessor(v, kind)
            samplers.append({"input": ii, "output": oo, "interpolation": s.get("interpolation", "LINEAR")})
            channels.append({"sampler": len(samplers) - 1, "target": {"node": bidx[node], "path": tgt.get("path")}})
        if channels:
            keep.append({"name": an["name"], "samplers": samplers, "channels": channels})
            done.append(an["name"])
    b.j["animations"] = keep
    b.save(out)
    return done


def judge(rest_glb, base_glb, baseline: dict | None, shoulder: float | None) -> dict:
    """Which of the new clips may go in: rest moves by the floor measure, re-keyed pack clips by animal_check against
    the pack clip as it was (never worse than before)."""
    from .skinned import Skinned
    clips = Skinned.load(rest_glb).clips()
    have = Skinned.load(base_glb).clips()
    rest = [c for c in clips if _family(c) in REST_FAMILIES]
    fm = animal_floor.measure(rest_glb, clips=rest, shoulder=shoulder)
    fam_ok = {}
    for c in rest:
        fam_ok.setdefault(_family(c), []).append(fm["clips"][c]["ok"])
    take, left = [], {}
    for c in rest:                                    # a move goes in with its way down and up, or not at all
        if all(fam_ok[_family(c)]):
            take.append(c)
        else:
            left[c] = fm["clips"][c]["why"] or "its way in or out failed"
    rj = Path(str(rest_glb)[:-4] + ".rest.json")
    said = json.loads(rj.read_text(encoding="utf-8")).get("moves", {}) if rj.exists() else {}
    re_keyed = [c for c, v in said.items() if isinstance(v, dict) and v.get("re_keyed") and c in clips and c in have]
    if re_keyed:
        new = animal_check.measure(rest_glb, shoulder=shoulder, baseline=baseline)["clips"]
        old = animal_check.measure(base_glb, shoulder=shoulder, baseline=baseline)["clips"]
        for c in re_keyed:
            n, o = new.get(c) or {}, old.get(c) or {}
            if n.get("ok") or (not o.get("ok") and (n.get("stretch_share") or 1) <= (o.get("stretch_share") or 0) + 0.002):
                take.append(c)
            else:
                left[c] = f"the re-keyed {c} measured worse than the pack's (stretch {(n.get('stretch_share') or 0)*100:.1f}%)"
    return {"take": take, "left_out": left, "floor": fm}


def add_rest_moves(env, moves_glb: Path, out: Path, kind: str, seed: str, shoulder: float | None = None,
                   baseline: dict | None = None, moves: str | None = None, python=None) -> dict:
    """Key, measure and merge. Never raises; returns {"ok", "took", "left_out", "file"}."""
    from .env import run_blender
    moves_glb, out = Path(moves_glb), Path(out)
    tmp = out.with_name(out.stem + "_keyed.glb")
    args = ["--glb", str(moves_glb), "--out", str(tmp), "--kind", kind, "--seed", seed]
    if shoulder:
        args += ["--shoulder", f"{shoulder}"]
    if moves:
        args += ["--moves", moves]
    code, lines = run_blender(env, "animal_rest.py", args, 20, log=log, python=python)
    if not tmp.exists():
        return {"ok": False, "took": [], "left_out": {}, "why": f"exit {code}: " + " / ".join(lines[-3:])[:400]}
    if shoulder:
        tmp.with_name(tmp.stem + ".fit.json").write_text(json.dumps({"shoulder_m": shoulder}), encoding="utf-8")
    j = judge(tmp, moves_glb, baseline, shoulder)
    took = merge(moves_glb, tmp, j["take"], out) if j["take"] else []
    rep = {"ok": bool(took), "took": took, "left_out": j["left_out"], "file": str(out) if took else None,
           "floor": {c: {k: v for k, v in m.items() if k in ("ok", "sink", "hovering", "stretch_share", "why")}
                     for c, m in j["floor"]["clips"].items()}}
    out.with_name(out.stem + ".rest_moves.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    return rep


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    if not a or a[0].startswith("-"):
        print(__doc__); return 2
    opt = {a[i]: a[i + 1] for i in range(1, len(a) - 1, 2)}
    from .. import config as cfgmod
    from .env import from_cfg
    cfg = cfgmod.load() if hasattr(cfgmod, "load") else {}
    src = Path(a[0])
    out = Path(opt.get("--out") or src.with_name(src.stem + "_rest.glb"))
    base = json.loads(Path(opt["--baseline"]).read_text(encoding="utf-8")) if "--baseline" in opt else None
    r = add_rest_moves(from_cfg(cfg), src, out, opt.get("--kind", "dog"), opt.get("--id", src.stem),
                       float(opt["--shoulder"]) if "--shoulder" in opt else None, base, opt.get("--moves"))
    print(json.dumps(r, indent=1))
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
