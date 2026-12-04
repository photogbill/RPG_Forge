"""The Craft apps' batch jobs (BUILD 116 Part 3), through each app's own command line (no window, nothing written to a
user-profile folder: VECTORCRAFT_NO_PREFS for VectorCraft; EffectCraft's command line keeps no settings).

    craft_icons      VectorCraft: vector sources (.svg, .vectorcraft, .pdf, .ai) -> PNG at each size asked; the sources kept
    craft_flipbook   EffectCraft: one composition of an .ecproj -> a PNG sequence -> a flipbook sheet + its .json, in the
                     forge's flipbook format (grid x grid frames from the top left; forge/threed/blender/flipbook_bake.py)
"""
from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
from pathlib import Path

from forge.log import get
from . import apps

log = get("craft")

VECTOR_IN = (".svg", ".svgz", ".vectorcraft", ".pdf", ".ai", ".eps")


def _cli(ctx, app):
    exe = apps.cli(ctx.cfg, app)
    if exe is None:
        raise FileNotFoundError(f"{apps.PINS[app]['name']}'s command line is not here — run get_craft_apps.bat")
    return exe


def _run(cmd, cwd, env=None, timeout=900):
    p = subprocess.run([str(c) for c in cmd], cwd=str(cwd), capture_output=True, text=True, timeout=timeout,
                       env={**os.environ, **(env or {})}, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if p.returncode != 0:
        raise RuntimeError((p.stderr or p.stdout).strip()[-800:] or f"exit {p.returncode}")
    return p.stdout


def _licence(app):
    return {"role": "outside_tool", "file": apps.tool_key(app), "license": apps.LICENCE, "commercial_ok": True}


def craft_icons(job: dict, ctx, out: Path) -> dict:
    from PIL import Image
    from forge.jobs.common import write_prov
    out = Path(out)
    exe = _cli(ctx, "vectorcraft")
    srcs = []
    for s in job["inputs"]:
        p = ctx.resolve(s)
        srcs += sorted(q for q in p.iterdir() if q.suffix.lower() in VECTOR_IN) if p.is_dir() else [p]
    if not srcs:
        raise FileNotFoundError("no vector sources (.svg .vectorcraft .pdf .ai .eps) in " + ", ".join(job["inputs"]))
    sizes = sorted({int(x) for x in (job.get("sizes") or [64])})
    (out / "sources").mkdir(exist_ok=True)
    env = {"VECTORCRAFT_NO_PREFS": "1"}
    made = []
    for src in srcs:
        shutil.copyfile(src, out / "sources" / src.name)              # the vector source is kept with its pictures
        probe = out / f"_{src.stem}_probe.png"
        _run([exe, "run", "--in", src, "--export", probe, "--scale", "1"], out, env)
        with Image.open(probe) as im:
            w, h = im.size
        probe.unlink()
        for px in sizes:
            dst = out / f"{src.stem}_{px}.png"
            _run([exe, "run", "--in", src, "--export", dst, "--scale", f"{px / max(w, h):.6f}"], out, env)
            with Image.open(dst) as im:
                if max(im.size) != px:                                # rounding: the long side is made exact
                    im.resize((round(im.size[0] * px / max(im.size)), round(im.size[1] * px / max(im.size))),
                              Image.LANCZOS).save(dst)
            made.append(dst.name)
    write_prov(out, job, op="craft_icons", made_by=f"{apps.tool_key('vectorcraft')} (its command line)", sizes=sizes,
               sources=[s.name for s in srcs], licences=[_licence("vectorcraft")], commercial_ok=True)
    return {"outputs": made, "sizes": sizes, "sources": [s.name for s in srcs]}


def sheet(frames: list[Path], out_png: Path, grid: int | None = None) -> dict:
    from PIL import Image
    ims = [Image.open(f).convert("RGBA") for f in frames]
    fw, fh = ims[0].size
    g = grid or math.ceil(math.sqrt(len(ims)))
    s = Image.new("RGBA", (fw * g, fh * g), (0, 0, 0, 0))
    for i, im in enumerate(ims[: g * g]):
        gy, gx = divmod(i, g)
        s.paste(im, (gx * fw, gy * fh))
    s.save(out_png)
    return {"frames": min(len(ims), g * g), "grid": g, "frame_px": [fw, fh]}


def craft_flipbook(job: dict, ctx, out: Path) -> dict:
    from forge.jobs.common import write_prov
    out = Path(out)
    exe = _cli(ctx, "effectcraft")
    proj = ctx.resolve(job["project"])
    if not proj.exists():
        raise FileNotFoundError(f"no EffectCraft project at {proj}")
    fdir = out / "frames"
    fdir.mkdir(exist_ok=True)
    fps = int(job.get("fps") or 20)
    cmd = [exe, "render", "--project", proj, "--out", fdir / "f_####.png", "--format", "png", "--channels", "rgba",
           "--fps", str(fps), "--quality", "best"]
    if job.get("comp"):
        cmd += ["--comp", str(job["comp"])]
    if job.get("start") is not None:
        cmd += ["--start", str(job["start"])]
    if job.get("end") is not None:
        cmd += ["--end", str(job["end"])]
    if job.get("resolution"):
        cmd += ["--resolution", str(job["resolution"])]
    log_text = _run(cmd, out)
    frames = sorted(fdir.glob("f_*.png"))
    if not frames:
        raise RuntimeError("EffectCraft rendered no frames: " + log_text[-400:])
    name = str(job.get("name") or proj.stem)
    meta = sheet(frames, out / f"{name}_flipbook.png", job.get("grid"))
    meta.update({"kind": name, "fps": fps, "loops": bool(job.get("loops", False)), "what": job.get("what") or "",
                 "made": f"{apps.tool_key('effectcraft')} (its command line), {proj.name}" + (f" comp {job['comp']}" if job.get("comp") else ""),
                 "licence": "made with EffectCraft — " + apps.LICENCE})
    (out / f"{name}_flipbook.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    shutil.copyfile(proj, out / proj.name)                              # the project is kept beside what it made
    write_prov(out, job, op="craft_flipbook", made_by=meta["made"], licences=[_licence("effectcraft")], commercial_ok=True,
               flipbook=meta)
    return {"outputs": [f"{name}_flipbook.png", f"{name}_flipbook.json"], "frames": meta["frames"], "grid": meta["grid"]}


HANDLERS = {"craft_icons": craft_icons, "craft_flipbook": craft_flipbook}
