"""TextureCraft in the round trip (BUILD 116 Part 3): the forge prepares the project, the person paints, the forge takes the
paint back on a copy of the model.

prepare: `texturecraft-cli batch` opens the model's .glb, imports the model's own colour map as an image, makes it a fill
layer ("As made") and puts an empty paint layer on top ("Your paint"), and saves <who>.tcraft in the round trip's work
folder. A project made from a .glb starts blank — measured 2026-11-27 on a real made model: its colour map is not
carried in — so the fill layer is what keeps the model looking like itself while he paints.
convert: `texturecraft-cli export <saved .tcraft> --size <the map's size>` and the base colour picture is taken back under
the name of the colour map it replaces. Measured on the same model: every texel the model uses came back identical when
nothing was painted (only the unused gutters differ, by the export's padding).
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from forge.log import get
from . import apps

log = get("craft")

BACK_EXTS = (".tcraft",)


def _run(cmd, cwd, timeout=600):
    p = subprocess.run([str(c) for c in cmd], cwd=str(cwd), capture_output=True, text=True, timeout=timeout,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if p.returncode != 0:
        raise RuntimeError(f"TextureCraft said: {(p.stderr or p.stdout).strip()[-600:] or 'exit %d' % p.returncode}")
    return p.stdout


def prepare(cfg: dict, rec: dict, work: Path, files: list[Path]) -> list[Path]:
    """Only for a model; returns what to open (the project)."""
    if rec["kind"] != "model":
        return files
    exe = apps.cli(cfg, "texturecraft")
    if exe is None:
        raise RuntimeError("TextureCraft's command line is not here — run get_craft_apps.bat")
    from forge.roundtrip import _abs
    glb = _abs(cfg, rec["source"]["glbs"][0]).resolve()
    m = rec["source"]["maps"][0]
    colour = (work / m["file"]).resolve()
    tc = (work / f"{Path(m['file']).stem.split('__')[0]}.tcraft").resolve()
    steps = [{"id": "resource.import", "params": {"path": str(colour)}},
             {"id": "layer.add.fill", "params": {"name": "As made"}},
             {"id": "layer.fill.set", "params": {"channel": "baseColor", "image": colour.name}},
             {"id": "layer.add.paint", "params": {"name": "Your paint"}}]
    script = work.parent / "texturecraft_prepare.json"
    script.write_text(json.dumps({"open": str(glb), "steps": steps, "save": str(tc)}, indent=1), encoding="utf-8")
    out = _run([exe, "batch", script], work)
    (work.parent / "texturecraft_prepare.log").write_text(out, encoding="utf-8")
    if not tc.exists():
        raise RuntimeError("TextureCraft made no project: " + out[-400:])
    if len(rec["source"]["maps"]) > 1:
        log.warning("craft: %s has %d colour maps; the TextureCraft project fills the first", rec["id"], len(rec["source"]["maps"]))
    return [tc]


def convert(cfg: dict, rec: dict, saved: Path, out: Path) -> list[Path]:
    """A saved .tcraft -> the colour map picture(s) it paints, named as they went out."""
    exe = apps.cli(cfg, "texturecraft")
    if exe is None:
        raise RuntimeError("TextureCraft's command line is not here — run get_craft_apps.bat")
    m = rec["source"]["maps"][0]
    out.mkdir(parents=True, exist_ok=True)
    _run([exe, "export", saved.resolve(), out.resolve(), "--size", str(max(m["size"]))], out)
    got = sorted(out.glob("*baseColor*.png"))
    if not got:
        raise RuntimeError(f"TextureCraft exported no base colour from {saved.name}")
    dst = out / m["file"]
    got[0].replace(dst)
    return [dst]
