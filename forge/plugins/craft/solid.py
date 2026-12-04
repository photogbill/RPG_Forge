"""SolidCraft (parametric 3D CAD) and FigCraft (interface design), driven by their command lines (BUILD 116, on the
owner's word of 2026-11-28: "tools that you may use from now on").

    craft_solid   a SolidCraft script (a JSON list of its commands; Claude writes it) -> .glb -> the forge's geometry
                  checks -> a new 3D try in Art -> Review & approve (kind prop or building), "made by <who> in SolidCraft"
    craft_fig     a FigCraft script or .figcraft file -> PNG (and SVG) of its frames, e.g. a menu panel or an icon sheet

Measured 2026-11-28 with SolidCraft 0.51.2: an open crate (extrude, shell, fillet) scripted and exported in 0.16 s; the
.glb comes in metres with UVs and passes level and loose-piece checks. A CAD body has no paint: the try says so, and the
forge's real-materials step (BUILD 104) is what dresses it. The script is kept beside the model, so a try can be made
again with one number changed.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
from datetime import datetime
from pathlib import Path

from forge.log import get
from . import apps

log = get("craft")


def _run(cmd, cwd, timeout=600):
    p = subprocess.run([str(c) for c in cmd], cwd=str(cwd), capture_output=True, text=True, timeout=timeout,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if p.returncode != 0:
        raise RuntimeError((p.stderr or p.stdout).strip()[-1000:] or f"exit {p.returncode}")
    return p.stdout


def _slug(s: str) -> str:
    return (re.sub(r"[^a-z0-9]+", "_", str(s or "").lower()).strip("_") or "thing")[:48]


def craft_solid(job: dict, ctx, out: Path) -> dict:
    from forge.jobs.common import write_prov
    from forge.threed import checks
    out = Path(out)
    exe = apps.cli(ctx.cfg, "solidcraft")
    if exe is None:
        raise FileNotFoundError("SolidCraft's command line is not here (forge/tools/registry.json -> solidcraft -> cli)")
    steps = job["script"]
    if not isinstance(steps, list) or not steps:
        raise ValueError("script: a JSON list of SolidCraft commands, e.g. [{\"command\": \"sketch.create\", ...}, ...]")
    if any(str((s or {}).get("command", "")).startswith(("file.", "plugin.", "pointcloud.")) for s in steps):
        raise ValueError("the script may not read or write files or run plug-ins itself: the forge exports the model")
    who = str(job.get("who") or "the forge")
    name = _slug(job.get("name") or "solid")
    glb = out / f"{name}.glb"
    script = list(steps) + [{"command": "file.export", "params": {"path": str(glb.resolve()), "format": "glb"}}]
    sp = out / f"{name}.solidcraft.json"
    sp.write_text(json.dumps(script, indent=1), encoding="utf-8")
    log_text = _run([exe, "run", str(sp.resolve()), "--results", "--quality", str(job.get("quality") or "fine")], out)
    (out / "solidcraft_answer.txt").write_text(log_text[-20000:], encoding="utf-8")
    if not glb.exists():
        raise RuntimeError("SolidCraft wrote no model: " + log_text[-500:])
    kind = "building" if job.get("kind") == "building" else "prop"
    res = checks.run(glb, None, kind, None, ctx.cfg, out_picture=out / "checks.png", only=("level", "loose"))
    version = apps.cli_version(ctx.cfg, "solidcraft")
    line = f"made by {who} in SolidCraft{(' ' + version) if version else ''}"
    tid = None
    if job.get("game"):
        tid = _to_review(ctx, job, glb, kind, line, res, version)
    write_prov(out, job, op="craft_solid", made_by=line, checks=res.get("lines"), try_id=tid,
               licences=[{"role": "outside_tool", "file": f"SolidCraft {version}".strip(), "license": "MIT OR Apache-2.0",
                          "commercial_ok": True}])
    return {"outputs": [glb.name, "checks.png", sp.name], "try": tid, "checks": res.get("lines"), "checks_ok": bool(res.get("ok"))}


def _to_review(ctx, job, glb: Path, kind: str, line: str, res: dict, version: str) -> str:
    """A new try in Art -> Review & approve -> 3D models, the same record the world queue writes."""
    from forge import config as cfgmod
    from forge.suite import threed
    gid = job["game"]
    who_slug = _slug(job.get("name") or "solid")
    tid = f"solid-{who_slug}-{datetime.now():%m%d%H%M%S}"
    root = Path(ctx.cfg.get("_root") or cfgmod.ROOT)
    rel = glb.resolve().relative_to(root.resolve()).as_posix() if str(glb.resolve()).startswith(str(root.resolve())) else str(glb)
    key = "tool:SolidCraft"                     # the register line covers every version (its licence is the same); the version is in the line
    t = {"id": tid, "who": who_slug, "who_name": job.get("title") or job.get("name") or who_slug, "kind": kind, "world_kind": kind,
         "look": job.get("why") or "", "from": "solidcraft", "created": datetime.now().isoformat(timespec="seconds"),
         "t_ns": time.time_ns(), "by": line, "steps": {"body": {"state": "done", "model": rel, "engine": "solidcraft"}},
         "licence_keys": [key], "checks": [line, "no paint of its own: the real-materials step dresses it"] + list(res.get("lines") or []),
         "check_picture": rel.replace(glb.name, "checks.png"),
         "review": {"state": "waiting", "by": line, "at": datetime.now().isoformat(timespec="seconds"),
                    "note": line + ("" if res.get("ok") else " — a check says something; look first")}}
    if job.get("real_size_m"):
        t["real_size_m"] = job["real_size_m"]
    threed._save_try(ctx.cfg, gid, t)
    return tid


def craft_fig(job: dict, ctx, out: Path) -> dict:
    from forge.jobs.common import write_prov
    out = Path(out)
    exe = apps.cli(ctx.cfg, "figcraft")
    if exe is None:
        raise FileNotFoundError("FigCraft's command line is not here (forge/tools/registry.json -> figcraft -> cli)")
    name = _slug(job.get("name") or "design")
    if job.get("script"):
        sp = out / f"{name}.figscript.json"
        sp.write_text(json.dumps(job["script"], indent=1), encoding="utf-8")
        doc = out / f"{name}.figcraft"
        _run([exe, "--no-system-fonts", "run", str(sp.resolve()), "--out", str(doc.resolve())], out)
    else:
        src = ctx.resolve(job["file"])
        doc = out / src.name
        shutil.copyfile(src, doc)
    scale = str(job.get("scale") or 2)
    png = out / f"{name}.png"
    _run([exe, "--no-system-fonts", "render", str(doc.resolve()), "-o", str(png.resolve()), "--scale", scale], out)
    outs = [png.name, doc.name]
    if job.get("svg", True):
        sd = out / "svg"
        sd.mkdir(exist_ok=True)
        try:
            _run([exe, "--no-system-fonts", "export", str(doc.resolve()), "-o", str(sd.resolve()), "--format", "svg"], out)
        except RuntimeError as e:
            log.warning("figcraft: svg export failed: %s", e)
    version = apps.cli_version(ctx.cfg, "figcraft")
    write_prov(out, job, op="craft_fig", made_by=f"made by {job.get('who') or 'the forge'} in FigCraft {version}".strip(),
               licences=[{"role": "outside_tool", "file": f"FigCraft {version}".strip(), "license": "MIT OR Apache-2.0",
                          "commercial_ok": True}], why=job.get("why"))
    return {"outputs": outs}


HANDLERS = {"craft_solid": craft_solid, "craft_fig": craft_fig}
