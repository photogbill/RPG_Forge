"""A model built by rule in Blender (blender.run) goes to Art -> Review & approve as a new 3D try (BUILD 143).

    python -m forge.threed.rule_review --game <gid> --glb <file.glb> --id <world id> --who "<name>" [--title ..]
        [--why ..] [--size '{"width": .., "depth": .., "height": ..}'] [--script <the Blender script that made it>]

The same record the world queue and the SolidCraft bridge write: the forge's level and loose-piece checks are run and drawn
(checks.png beside the model), the try waits in Review signed "built by rule in Blender by <who>", with the script that
made it named, so it can be made again. Nothing is approved or delivered here. Game-neutral.
"""
from __future__ import annotations

import argparse
import json
import logging
import shutil
import time
from datetime import datetime
from pathlib import Path

log = logging.getLogger("forge.threed")


def to_review(cfg: dict, gid: str, glb: Path, wid: str, who: str, title: str = "", why: str = "", real_size_m: dict | None = None,
              script: str = "", kind: str = "prop", licence_keys: list | None = None) -> dict:
    from forge import config as cfgmod
    from forge.suite import threed
    from forge.threed import checks
    root = Path(cfg.get("_root") or cfgmod.ROOT)
    glb = Path(glb)
    dst = root / "out" / "rule_models" / gid / wid / datetime.now().strftime("%Y%m%d-%H%M%S")
    dst.mkdir(parents=True, exist_ok=True)
    model = dst / f"{wid}.glb"
    shutil.copyfile(glb, model)
    res = checks.run(model, None, kind, None, cfg, out_picture=dst / "checks.png", only=("level", "loose"))
    line = f"built by rule in Blender by {who}"
    rel = model.resolve().relative_to(root.resolve()).as_posix()
    tid = f"rule-{wid}-{datetime.now():%m%d%H%M%S}"
    t = {"id": tid, "who": wid, "who_name": title or wid, "kind": kind, "world_kind": kind, "look": why,
         "from": "blender_rule", "created": datetime.now().isoformat(timespec="seconds"), "t_ns": time.time_ns(), "by": line,
         "steps": {"body": {"state": "done", "model": rel, "engine": "blender (by rule)"}},
         "licence_keys": ["blender"] + list(licence_keys or []),
         "checks": [line, f"made by {script}" if script else "made by a Blender script"] + list(res.get("lines") or []),
         "check_picture": rel.replace(model.name, "checks.png"),
         "review": {"state": "waiting", "by": line, "at": datetime.now().isoformat(timespec="seconds"),
                    "note": line + ("" if res.get("ok") else " — a check says something; look first")}}
    if real_size_m:
        t["real_size_m"] = real_size_m
    threed._save_try(cfg, gid, t)
    (dst / "prov.json").write_text(json.dumps({"made_by": line, "script": script, "try": tid, "checks": res.get("lines"),
                                               "at": t["created"]}, indent=1), encoding="utf-8")
    log.info("rule model %s -> Review as try %s (%s)", wid, tid, "checks ok" if res.get("ok") else "a check says something")
    return {"try": tid, "model": rel, "checks_ok": bool(res.get("ok")), "checks": res.get("lines")}


def main() -> int:
    from forge import config as cfgmod
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", required=True)
    ap.add_argument("--glb", required=True)
    ap.add_argument("--id", required=True)
    ap.add_argument("--who", required=True)
    ap.add_argument("--title", default="")
    ap.add_argument("--why", default="")
    ap.add_argument("--size", default="")
    ap.add_argument("--script", default="")
    ap.add_argument("--kind", default="prop")
    ap.add_argument("--licence", action="append", default=[], help="a licence key for what the model carries (e.g. polyhaven_cc0)")
    a = ap.parse_args()
    cfg = cfgmod.load() if hasattr(cfgmod, "load") else {}
    r = to_review(cfg, a.game, Path(a.glb), a.id, a.who, a.title, a.why, json.loads(a.size) if a.size else None, a.script, a.kind, a.licence)
    print(json.dumps(r, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
