"""A model's colour maps made sharper by an upscale model, the mesh untouched (BUILD 135 Part 2).

The area check's sharpness (check 5) asks for: "upscale the texture, then re-texture, then remake". This is the first:

    extract(cfg, gid, world_id)   -> its colour maps as PNGs in out/texup/<game>/<id>/in/ and a manifest beside them
    (queue one `upscale` art job with those PNGs as inputs; it runs on the graphics card in the art queue's turn)
    take(cfg, gid, world_id, job_out_dir, who) -> each upscaled map packed into a copy of the model, the geometry checks run,
                                                  and a new try filed in Art -> Review & approve beside the one it came from

The texture coordinates are fractions of the picture, so a bigger picture fits the same mesh. Nothing replaces the model in
the game until a person (or Claude Fable, while William's setting allows) approves and delivers the new try. The upscale
model's licence travels with the try. Nothing here names a game.
"""
from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path


def _dir(cfg: dict, gid: str, wid: str) -> Path:
    from .. import config as cfgmod
    return cfgmod.path_of(cfg, "out") / "texup" / gid / wid


def colour_maps(g) -> list[int]:
    """The texture indices any material uses as its colour map, each once."""
    out = []
    for mat in g.j.get("materials") or []:
        t = ((mat.get("pbrMetallicRoughness") or {}).get("baseColorTexture") or {}).get("index")
        if t is not None and int(t) not in out:
            out.append(int(t))
    return out


def extract(cfg: dict, gid: str, wid: str) -> dict:
    from .meshio import Glb
    from . import world
    st = world.read_state(cfg, gid, world.slug(wid))
    if not st.get("model"):
        raise ValueError(f"{wid}: no model made yet")
    glb = world.root_of(cfg) / st["model"]
    g = Glb.load(glb)
    d = _dir(cfg, gid, wid)
    (d / "in").mkdir(parents=True, exist_ok=True)
    maps = []
    for ti in colour_maps(g):
        mat = next(m for m in g.j["materials"]
                   if int(((m.get("pbrMetallicRoughness") or {}).get("baseColorTexture") or {}).get("index", -1)) == ti)
        im = g.texture_image(mat, "baseColorTexture")
        if im is None:
            continue
        f = d / "in" / f"{wid}_t{ti}.png"
        im.save(f)
        maps.append({"texture": ti, "file": f.name, "size": list(im.size), "mode": im.mode})
    if not maps:
        raise ValueError(f"{wid}: its model has no colour map")
    man = {"id": wid, "game": gid, "model": st["model"], "try": st.get("try"), "maps": maps, "at": datetime.now().isoformat(timespec="seconds")}
    (d / "manifest.json").write_text(json.dumps(man, indent=1), encoding="utf-8")
    return {**man, "inputs": [str(d / "in" / m["file"]) for m in maps]}


def pack(glb_in: Path, glb_out: Path, pictures: dict, factor_min: float = 1.5) -> list[str]:
    """Put each new picture (texture index -> PIL image) behind its texture in a copy of the model. A picture that is not
    bigger, or not the same shape, is left out and said. Returns the notes; raises if the mesh changed."""
    from .meshio import Glb
    g = Glb.load(glb_in)
    before = g.mesh()
    notes = []
    for ti, im in pictures.items():
        old = None
        for m in g.j.get("materials") or []:
            if int(((m.get("pbrMetallicRoughness") or {}).get("baseColorTexture") or {}).get("index", -1)) == ti:
                old = g.texture_image(m, "baseColorTexture")
                break
        if old is None:
            notes.append(f"texture {ti}: not a colour map in this model — left out")
            continue
        if im.size[0] < old.size[0] * factor_min or abs(im.size[0] / im.size[1] - old.size[0] / old.size[1]) > 0.01:
            notes.append(f"texture {ti}: {im.size[0]}x{im.size[1]} is not a bigger copy of {old.size[0]}x{old.size[1]} — left out")
            continue
        g.replace_image(ti, im.convert(old.mode if old.mode in ("RGB", "RGBA") else "RGB"))
        notes.append(f"texture {ti}: {old.size[0]}x{old.size[1]} -> {im.size[0]}x{im.size[1]}")
    glb_out.parent.mkdir(parents=True, exist_ok=True)
    g.save(glb_out)
    after = Glb.load(glb_out).mesh()
    if len(after["P"]) != len(before["P"]) or len(after["F"]) != len(before["F"]):
        raise ValueError(f"{glb_out.name}: the mesh changed while the maps were packed in — not filed")
    return notes


def take(cfg: dict, gid: str, wid: str, job_out: Path, who: str, upscaler: str = "RealESRGAN_x4plus (BSD-3-Clause)") -> dict:
    """Pack the upscale job's pictures into a copy of the model and file it as a new try for review."""
    from PIL import Image
    from . import checks, world
    from ..suite import threed
    d = _dir(cfg, gid, wid)
    man = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    pics = {}
    for m in man["maps"]:
        p = Path(job_out) / m["file"]
        if p.exists():
            pics[m["texture"]] = Image.open(p).copy()
    if not pics:
        raise ValueError(f"{wid}: none of its maps is in {job_out}")
    src = world.root_of(cfg) / man["model"]
    n = len(list(d.glob("*__upscaled_*.glb"))) + 1
    dst = d / f"{Path(man['model']).stem}__upscaled_{n}.glb"
    notes = pack(src, dst, pics)
    line = f"colour maps upscaled by {upscaler}, packed by {who}; the mesh is the same"
    res = checks.run(dst, None, "prop", None, cfg, out_picture=d / f"checks_{n}.png", only=("level", "loose", "glass"))
    t = threed.load_try(cfg, gid, man["try"]) if man.get("try") else {}
    new = json.loads(json.dumps(t)) if t else {"who": wid, "kind": "prop"}
    tid = f"texup-{wid[:40]}-{n}-{datetime.now():%m%d%H%M%S}"
    from .. import config as cfgmod
    rel = str(dst.relative_to(cfgmod.ROOT)).replace("\\", "/") if str(dst).startswith(str(cfgmod.ROOT)) else str(dst)
    new.update({"id": tid, "parent": man.get("try"), "from": "texup", "created": datetime.now().isoformat(timespec="seconds"),
                "t_ns": time.time_ns(), "by": line, "edited": line, "checks": [line] + notes + list(res.get("lines") or []),
                "check_picture": str((d / f"checks_{n}.png")),
                "review": {"state": "waiting", "by": line, "at": datetime.now().isoformat(timespec="seconds"),
                           "note": line + ("" if res.get("ok", True) else " — a geometry check says something; look first")}})
    for step in (new.get("steps") or {}).values():
        if isinstance(step, dict):
            step.pop("job", None)
            if step.get("model"):
                step["model"] = rel
    keys = list(new.get("licence_keys") or [])
    if "tool:upscale_model" not in keys:
        new["licence_keys"] = keys + ["tool:upscale_model"]
    new.pop("stage", None)
    new.pop("urls", None)
    threed._save_try(cfg, gid, new)
    return {"try": tid, "model": rel, "notes": notes, "checks_ok": bool(res.get("ok", True))}


def take_job(cfg: dict, gid: str, job_id: str, who: str) -> list[dict]:
    """Every model whose maps an upscale job made: packed and filed (see take). The job's pictures are in out/<job id>/."""
    from .. import config as cfgmod
    out = cfgmod.path_of(cfg, "out")
    job_out = next((p for p in (out / job_id, out / "jobs" / job_id) if p.is_dir()), None)
    if job_out is None:
        hits = [p for p in out.glob(f"*{job_id}*") if p.is_dir()]
        job_out = hits[0] if hits else None
    if job_out is None:
        raise ValueError(f"job {job_id}: no folder of its pictures yet (has the art worker run it?)")
    done = []
    for man in sorted((out / "texup" / gid).glob("*/manifest.json")):
        m = json.loads(man.read_text(encoding="utf-8"))
        if any((job_out / x["file"]).exists() for x in m["maps"]):
            try:
                done.append({"id": m["id"], **take(cfg, gid, m["id"], job_out, who)})
            except Exception as ex:  # noqa: BLE001 — one model's fault is said, the others go on
                done.append({"id": m["id"], "error": f"{type(ex).__name__}: {ex}"})
    return done


def main(argv=None) -> int:
    import argparse
    from .. import config as cfgmod
    from ..log import get
    log = get("texup")
    ap = argparse.ArgumentParser(prog="python -m forge.threed.texup")
    ap.add_argument("what", choices=["take"])
    ap.add_argument("job")
    ap.add_argument("--game", default=None)
    ap.add_argument("--who", default="the forge")
    a = ap.parse_args(argv)
    cfg = cfgmod.load()
    games = [a.game] if a.game else sorted(p.name for p in (cfgmod.path_of(cfg, "out") / "texup").glob("*") if p.is_dir())
    for gid in games:                       # the manifests say which game each model is for
        for r in take_job(cfg, gid, a.job, a.who):
            log.info("texup: %s %s", gid, r)
            print(gid, r)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
