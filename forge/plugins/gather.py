"""`gather` - copy finished pictures into one flat folder, so a person can look through a whole run in one place.

Meant as the last step of a pipeline:
    {"type": "pipeline", "steps": [
        {"type": "repaint", ...},
        {"type": "gather", "inputs": ["$prev.outputs[0]"], "to": "out/PICK_HERE", "name": "place__model__lora__seed"}]}

`to` must be inside the forge's own out/ folder. The copy is named <name><suffix>; a second input gets _2, and so on.
A file of that name already there is kept and the new one gets _b, _c ... (nothing is ever overwritten).
The originals stay where they were made. Output: gathered.json (what went where).
"""
from __future__ import annotations
import json
import logging
import shutil
from pathlib import Path

log = logging.getLogger("forge.plugins.gather")
ROOT = Path(__file__).resolve().parents[2]


def _find(p: str, out_dir: Path) -> Path | None:
    cand = [Path(p), ROOT / p, out_dir / p, out_dir.parent / p]
    for c in cand:
        if c.is_file():
            return c
    return None


def _free(path: Path) -> Path:
    if not path.exists():
        return path
    for ch in "bcdefghijklmnopqrstuvwxyz":
        q = path.with_name(f"{path.stem}_{ch}{path.suffix}")
        if not q.exists():
            return q
    raise RuntimeError(f"gather: too many files named like {path.name}")


def gather(job: dict, ctx, out_dir) -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    to = (ROOT / str(job.get("to") or "out/gathered")).resolve()
    if (ROOT / "out").resolve() not in [to, *to.parents]:
        raise ValueError(f"gather: 'to' must be inside the forge's out/ folder, not {to}")
    to.mkdir(parents=True, exist_ok=True)
    stem = str(job.get("name") or "picture").replace("/", "_").replace("\\", "_")
    inputs = job.get("inputs") or []
    if isinstance(inputs, str):
        inputs = [inputs]
    done, missing = [], []
    for i, p in enumerate(inputs, 1):
        src = _find(str(p), out)
        if src is None:
            missing.append(str(p))
            log.warning("gather: input not found: %s", p)
            continue
        dst = _free(to / f"{stem}{'' if i == 1 else f'_{i}'}{src.suffix.lower()}")
        shutil.copy2(src, dst)
        done.append({"from": str(src), "to": str(dst)})
        log.info("gather: %s -> %s", src, dst)
    (out / "gathered.json").write_text(json.dumps({"copied": done, "missing": missing}, indent=1), encoding="utf-8")
    if not done:
        raise FileNotFoundError(f"gather: none of the inputs were found: {missing}")
    return {"outputs": ["gathered.json"], "copied": len(done), "missing": missing, "folder": str(to)}


JOB_TYPES = {
    "gather": {
        "needs": "cpu",
        "doc": "Copy finished pictures into one flat folder inside out/ (plug-in, forge/plugins/gather.py): `inputs` "
               "(paths, e.g. '$prev.outputs[0]' as a pipeline's last step), `to` (a folder under out/), `name` (the "
               "file stem). Never overwrites; the originals stay. Output: gathered.json.",
        "required": ["inputs"],
        "optional": {"to": "out/gathered", "name": "picture"},
    },
}
HANDLERS = {"gather": gather}
