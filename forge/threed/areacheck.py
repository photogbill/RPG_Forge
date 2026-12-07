"""Every area checked (BUILD 83 Part B) — the first two measured checks, 2026-11-19.

✦ William, 2026-11-19 04:44: "add the checklists to the build plan for every area, with the specification that Claude Fable
reviews and approves." ✦ 14:56: "What can you code, for real."

    areacheck.check(cfg, gid, place_id)   -> the report (and out/areas/<game>/<place>/report.json + report.md)

Built so far (Checklist A, BUILD 83 §B1):
  6  Repeats     — the same dressing model more than the limit in one map-camera view, or twice side by side
                   (forge/threed/areacheck_dressing.py; built by BUILD 97 Part 5 / BUILD 98, 2026-11-21)
  7  Dressing    — things per 100 m² a zone (kerb, front yard, back yard, porch, shop front, interior, open lot) against
                   its kind's target, and the largest empty stretch (the same file; targets in area_rules.json)
  8  Delivered   — every thing the place puts on the world list is delivered into the game; nothing is still a stand-in
  10 People      — the place's people are described (<game folder>/data/people/<place>.json, BUILD_RULES)
BUILD 131 Part 7 (forge/threed/areacheck_more.py): 1 scale, 2 stretch, 3 grounding, 4 clipping, 5 sharpness, 9 the look
(its pictures), 10 signature and music. What still can't be measured is listed, never as a pass. Nothing here names a game, and nothing is changed but
the report.
"""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

# BUILD 131 Part 7: checks 1-5, 9 and 10 are built (forge/threed/areacheck_more.py); what is still not measured is said here
NOT_BUILT = ["9 BUILD 79's look check on the pictures, and the frame rate", "3 the stage's own ground heights"]


def check_dressing_and_repeats(cfg, gid: str, pid: str, game_root=None) -> list[dict]:
    """Checks 6 and 7 (forge/threed/areacheck_dressing.py), from the place plan, the dresser's output beside it, the world
    lists' sizes and the game's area_rules.json. A failure is a line that says so, never a pass."""
    try:
        from ..suite import places3d
        from . import areacheck_dressing as ad, world
        gdir = places3d.places_dir(cfg, gid)
        rules = ad.load_rules(gdir.parent / "area_rules.json")
        if ad.place_rules(rules, pid).get("skip"):
            why = ad.place_rules(rules, pid).get("_why") or "skipped by the rules"
            return [{"id": "repeats", "ok": None, "line": f"Repeats: not an area to dress ({why})."},
                    {"id": "dressing", "ok": None, "line": f"Dressing: not an area to dress ({why})."}]
        stage = Path(game_root) / "project" / "data" / "stage.json" if game_root else None
        r = ad.check_place(gdir, pid, rules, ad.load_sizes(world.list_dir(cfg, gid)), ad.camera_view(stage, rules),
                           report_dir(cfg, gid, pid).parent, picture=True)
        return r["checks"]
    except Exception as ex:  # noqa: BLE001
        return [{"id": "repeats", "ok": None, "line": f"Repeats: could not be measured ({type(ex).__name__}: {ex})."},
                {"id": "dressing", "ok": None, "line": f"Dressing: could not be measured ({type(ex).__name__}: {ex})."}]


def _measured(cfg, gid: str, pid: str, game_root=None) -> list[dict]:
    """Checks 1-5, 9 and 10 (BUILD 131 Part 7). A failure to measure is a line that says so, never a pass."""
    try:
        from ..suite import places3d
        from . import areacheck_dressing as ad, areacheck_more as am, world
        gdir = places3d.places_dir(cfg, gid)
        rules = ad.load_rules(gdir.parent / "area_rules.json")
        plan, extra, look = ad.read_place(gdir, pid)
        things = ad.things_of(plan, extra, ad.load_sizes(world.list_dir(cfg, gid)), rules, look)
        stage = Path(game_root) / "project" / "data" / "stage.json" if game_root else None
        pics = places3d.pictures_dir(cfg, gid) / world.slug(pid)
        looks = sorted(str(x) for x in pics.glob("look_*.png")) if pics.is_dir() else []
        return am.measure(cfg, gid, pid, things, plan, game_root, looks, ad.camera_view(stage, rules))
    except Exception as ex:  # noqa: BLE001
        return [{"id": "measured", "ok": None, "line": f"Scale, stretch, grounding, clipping, sharpness, the look, finished: "
                 f"could not be measured ({type(ex).__name__}: {ex})."}]


def report_dir(cfg, gid: str, pid: str) -> Path:
    from .. import config as cfgmod
    return cfgmod.path_of(cfg, "out") / "areas" / gid / pid


def check_delivered(things: list[dict]) -> dict:
    left = [t for t in things if str(t.get("shown") or "") != "delivered"]
    if not things:
        return {"id": "delivered", "ok": None, "line": "Delivered: the place has no things on the world list yet (compile it)."}
    if not left:
        return {"id": "delivered", "ok": True, "line": f"Delivered: all {len(things)} things are in the game."}
    return {"id": "delivered", "ok": False,
            "line": f"Delivered: {len(left)} of {len(things)} not yet in the game — any picture of this area is greybox.",
            "flags": [{"id": t["id"], "kind": t.get("kind"), "now": t.get("shown"), "why": (t.get("why") or [None])[0]}
                      for t in left]}


def check_people(game_root, pid: str) -> dict:
    if not game_root:
        return {"id": "people", "ok": None, "line": "People: the game folder is not set on this computer — not measurable."}
    p = Path(game_root) / "data" / "people" / f"{pid}.json"
    if not p.exists():                       # BUILD 131: a game whose data lives in project/data (its Godot project)
        p = Path(game_root) / "project" / "data" / "people" / f"{pid}.json"
    if not p.exists():
        return {"id": "people", "ok": False, "line": f"People: not described yet — write data/people/{pid}.json (its prompts, "
                "a person a line, BUILD 70 part 3)."}
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        n = len(d) if isinstance(d, list) else len(d.get("people") or d.get("prompts") or [])
    except (OSError, ValueError) as ex:
        return {"id": "people", "ok": False, "line": f"People: data/people/{pid}.json could not be read ({ex})."}
    if not n:
        return {"id": "people", "ok": False, "line": f"People: data/people/{pid}.json has nobody in it."}
    return {"id": "people", "ok": True, "line": f"People: {n} described."}


def check_delivered_drawn(cfg, gid: str, pid: str) -> dict | None:
    """BUILD 135 Part 4: delivered as the stage sees it — every placed thing of the compiled stage whose model is in the game's
    models folder (beside its stages folder) is drawn as itself; the rest are grey boxes, found stand-ins or dressing that waits
    unseen. None when the place has no compiled stage (the world-list measure is used)."""
    try:
        from .areacheck_more import compiled_rows
        from .place import stage_dir
        rows = [r for r in compiled_rows(cfg, gid, pid).values() if r.get("model") and not r.get("plan_built")]
        sd = stage_dir(cfg, gid, pid)
        if not rows or sd is None:
            return None
        models = Path(sd).parent.parent / "models"
        have = {p.stem for p in models.rglob("*.glb")} if models.is_dir() else set()
    except Exception:  # noqa: BLE001
        return None
    left = [r for r in rows if str(r["model"]) not in have]
    if not left:
        return {"id": "delivered", "ok": True, "line": f"Delivered: all {len(rows)} placed things are in the game, each drawn as itself."}
    by = sorted({str(r["model"]) for r in left})
    return {"id": "delivered", "ok": False,
            "line": f"Delivered: {len(rows) - len(left)} of {len(rows)} placed things are in the game; {len(left)} are not "
                    f"({len(by)} models) — a grey box, a found stand-in or waiting unseen until each is delivered.",
            "flags": [{"id": r["id"], "kind": r.get("kind"), "now": "not delivered", "why": str(r["model"])} for r in left]}


def check(cfg, gid: str, pid: str, status: dict | None = None, game_root=None, write: bool = True) -> dict:
    from ..suite import games, places3d
    from . import world
    status = status if status is not None else world.status(cfg, gid)
    things = places3d.entries_for(status, pid)
    if game_root is None:
        try:
            game_root = games.game_root(cfg, gid)
        except Exception:  # noqa: BLE001
            game_root = None
    checks = check_dressing_and_repeats(cfg, gid, pid, game_root) + [check_delivered_drawn(cfg, gid, pid) or check_delivered(things),
                                                                      check_people(game_root, pid)]
    checks = _measured(cfg, gid, pid, game_root) + checks
    rep = {"place": pid, "game": gid, "at": datetime.now().isoformat(timespec="seconds"), "checks": checks,
           "passed": sum(1 for c in checks if c["ok"] is True), "flagged": sum(1 for c in checks if c["ok"] is False),
           "not_built_yet": NOT_BUILT, "fable_review": "Checklist B (Fable's eyes) and approval: BUILD 83 Part C"}
    if write:
        d = report_dir(cfg, gid, pid)
        d.mkdir(parents=True, exist_ok=True)
        tmp = d / "report.json.part"
        tmp.write_text(json.dumps(rep, indent=1, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, d / "report.json")
        md = [f"# Area check — {pid} ({rep['at']})", ""] + [("✔ " if c["ok"] else "✖ " if c["ok"] is False else "· ") + c["line"]
                                                             for c in checks]
        for c in checks:
            for f in c.get("flags") or []:
                if "now" in f:
                    md.append(f"    - {f['id']} ({f.get('kind')}): {f.get('now')}" + (f" — {f['why']}" if f.get("why") else ""))
                else:
                    md.append(f"    - {c['id']}: {f.get('why')}" + (f" at {f['at']}" if f.get("at") else ""))
        md += ["", "Not measured yet: " + ", ".join(NOT_BUILT) + ".", rep["fable_review"]]
        (d / "report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
        rep["report"] = str(d / "report.md")
    return rep
