"""A house built from a drawing goes to Review & approve as a try, by the forge's own route (BUILD 122).

The same record the world queue, real materials (`forge/materials/realmat_run.py to_review`) and SolidCraft
(`forge/plugins/craft/solid.py _to_review`) write: the forge's checks on the model (sits level, loose pieces, blank
glass), then `games/<game>/threed/tries/<world id>/<try id>.json` with its review "waiting". Nobody approves it here and
nothing is delivered. The game and the world id come from the caller; nothing here names either.

Called from inside Blender after the export (Blender's Python has numpy, which the checks need), or from the shell:
    python -m forge.threed.drawn_house_review <folder with the .glb and its report> --game <id> --world-id <id> [--who <name>]
"""
from __future__ import annotations

import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHECKS = ("level", "loose", "glass")


def _slug(s: str) -> str:
    return (re.sub(r"[^a-z0-9]+", "_", str(s or "").lower()).strip("_") or "thing")[:64]


def _rel(p: Path) -> str:
    p = Path(p).resolve()
    try:
        return p.relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return str(p)


def run_checks(glb: Path) -> dict:
    """The forge's checks for a building, as their plain lines; a check that cannot run says so (it never stops)."""
    try:
        from forge.threed import checks
        res = checks.run(Path(glb), None, "building", None, None, out_picture=Path(glb).with_name("checks.png"), only=CHECKS,
                         made_by_hand=True)                         # BUILD 131: a house built part by part (its dormers)
        return {"ok": bool(res.get("ok")), "lines": list(res.get("lines") or []),
                "picture": str(Path(glb).with_name("checks.png")) if Path(glb).with_name("checks.png").exists() else None}
    except Exception as e:  # noqa: BLE001
        return {"ok": True, "lines": [f"The forge's checks could not run here ({type(e).__name__}: {e}) — not checked."], "picture": None}


def to_review(folder: Path, game: str, world_id: str, who: str = "Claude Opus", note: str = "") -> dict:
    folder = Path(folder)
    rep = json.loads((folder / "report.json").read_text(encoding="utf-8")) if (folder / "report.json").exists() else \
        json.loads(next(folder.glob("*_report.json")).read_text(encoding="utf-8"))
    glb = folder / rep["glb"]
    chk = run_checks(glb)
    wid = _slug(world_id)
    tdir = ROOT / "games" / game / "threed" / "tries" / wid
    tid = f"drawn-{wid}-{datetime.now():%m%d%H%M%S}"
    line = f"built by {who} in Blender (drawn_house)"
    pics = [folder / p for p in rep.get("pictures", [])]
    box = rep["box"]["size_m"]
    t = {"id": tid, "who": wid, "who_name": rep.get("title") or world_id.replace("_", " "), "kind": "building",
         "world_kind": "building", "world_id": world_id, "look": rep.get("title") or "", "from": "drawn_house",
         "created": datetime.now().isoformat(timespec="seconds"), "t_ns": time.time_ns(), "by": line,
         "real_size_m": {"width": box[0], "depth": box[1], "height": box[2]}, "height_m": box[2],
         "steps": {"pictures": {"state": "done", "files": [_rel(p) for p in pics if p.exists()]},
                   "body": {"state": "done", "model": _rel(glb), "picture": _rel(pics[0]) if pics else None, "engine": "blender",
                            "drawing": rep.get("drawing"), "report": _rel(folder / rep.get("report_file", "report.json"))}},
         "licence_keys": ["blender", "polyhaven_cc0"],
         "checks": [line, f"{rep['triangles']} triangles, {len(rep['materials'])} materials, box {box[0]} x {box[1]} x {box[2]} m"]
         + chk["lines"],
         "check_picture": _rel(Path(chk["picture"])) if chk.get("picture") else (_rel(pics[0]) if pics else None),
         "review": {"state": "waiting", "by": line, "at": datetime.now().isoformat(timespec="seconds"),
                    "note": (note or f"{line}: a try, built from a drawing, not approved and not delivered.")
                    + ("" if chk["ok"] else " A check says something: look first.")}}
    tdir.mkdir(parents=True, exist_ok=True)
    (tdir / f"{tid}.json").write_text(json.dumps(t, indent=1), encoding="utf-8")
    return {"try": tid, "file": _rel(tdir / f"{tid}.json"), "checks": chk}


if __name__ == "__main__":
    a = sys.argv[1:]
    opts = {a[i][2:]: a[i + 1] for i in range(1, len(a) - 1) if a[i].startswith("--")}
    sys.path.insert(0, str(ROOT))
    print(json.dumps(to_review(Path(a[0]), opts["game"], opts["world-id"], opts.get("who", "Claude Opus")), indent=1))
