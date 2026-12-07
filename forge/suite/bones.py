"""3D -> Bones (BUILD 136 Part 3): every built place's bones on one page, for one bulk look -- Claude Opus, 2026-12-04.

    view(cfg, game)                      every place the overnight builder built, by kind: its contact sheet, its size
                                         walked at a walk, its doors, its mark, its nearest look-alike, its flag; the
                                         sameness count across the whole set; what was left out, and why, at the top
    flag(cfg, game, place, reason, who)  a one-line reason; flags are written to register_flags.json beside the register,
    unflag(cfg, game, place, who)        never into the register
    approve_all(cfg, game, who)          everything built and not flagged, approved as bones (signed), in one press
    take_in(cfg, game, ids)              the bones into the game again (forge/placestakein.py)

✦ William, 2026-11-18: "I would rather notice something wrong to fix later, than to go item by item which takes longer."
So the page is a wall of sheets and one button; a click on a sheet flags it. Approving bones approves a place's SHAPE as
the frame to fill in -- not its look, not its dressing, not its people. Everything on the page says greybox.

Sameness (BUILD 134 rule 7: no two towns get the same building): two places of one kind whose signatures are closer
than SAME (0.5 -- the gap in the run's own distances: 89 pairs below it, the rest above 0.5; 2026-12-04) are counted,
and a pair in two different towns is marked as breaking the rule. Nothing here names a game.
"""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

from .. import config as cfgmod

ROOT = Path(__file__).resolve().parents[2]
SAME = 0.5
WALK_MPS = 1.4                 # a walk (the game's walk clip: data/stage.json people.walk_max_mps is above this)


def _read(p: Path, default):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _write(p: Path, d) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + f".{os.getpid()}.writing")
    tmp.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


def _places_dir(game: str) -> Path:
    return ROOT / "games" / game / "places"


def flags_path(game: str) -> Path:
    return _places_dir(game) / "register_flags.json"


def _town(row: dict) -> str:
    t = (row.get("params") or {}).get("town") or ""
    if t:
        return str(t)
    pid = str(row.get("id", ""))
    if pid.startswith("sq_") or "_" not in pid:
        return pid                      # a side-quest place is a place of its own
    return pid.split("_")[0]            # else the id's first word: the register names a town's places town_<what>


def sameness(rows: dict, built: dict) -> list:
    """Pairs of built places of one kind closer than SAME: [{a, b, kind, distance, towns: [ta, tb], rule_broken}]."""
    from ..placesrun import signature_distance
    items = [(k, b) for k, b in built.items() if b.get("state") == "built" and b.get("signature")]
    out = []
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            (a, ba), (b, bb) = items[i], items[j]
            if ba.get("kind") != bb.get("kind"):
                continue
            d = signature_distance(ba["signature"], bb["signature"])
            if d < SAME:
                ta, tb = _town(rows.get(a, {"id": a})), _town(rows.get(b, {"id": b}))
                out.append({"a": a, "b": b, "kind": ba.get("kind"), "distance": d, "towns": [ta, tb],
                            "rule_broken": bool(ta and tb and ta != tb)})
    out.sort(key=lambda p: (not p["rule_broken"], p["distance"]))
    return out


LEFT_OUT_FIXED = [
    ("7 real towns' streets", "wait for real street maps (a real town never gets a rule-made street)"),
    ("El Paso bridge, Fort Irwin, Picacho (and the Canyon)", "wait for real ground: DTED Level 0 is in local/dted (BUILD 77), "
     "but at ~900 m a sample it cannot shape a bridge, a base or a pass; see the letter"),
    ("3 interludes and the scenario select", "Fable says whether they are walked places at all"),
    ("C9, C16, B14, C21, the fresh-fuel place, one unnamed industry row", "wait on William"),
]


def left_out(reg: dict) -> dict:
    rows = [r for r in reg.get("places", []) if not r.get("build")]
    by = {}
    for r in rows:
        why = r.get("why_not") or r.get("waits") or "not marked to build"
        by.setdefault(why, []).append({"id": r["id"], "name": r.get("name", r["id"]), "kind": r.get("kind", "")})
    groups = [{"why": k, "places": v} for k, v in sorted(by.items(), key=lambda kv: (-len(kv[1]), kv[0]))
              if not k.startswith(("already real", "a stage exists already"))]
    return {"fixed": [{"what": a, "why": b} for a, b in LEFT_OUT_FIXED], "groups": groups,
            "already": sum(len(v) for k, v in by.items() if k.startswith(("already real", "a stage exists already")))}


def view(cfg: dict, game: str) -> dict:
    pdir = _places_dir(game)
    reg = _read(pdir / "register.json", {"places": []})
    built = _read(pdir / "register_built.json", {})
    rows = {r["id"]: r for r in reg.get("places", [])}
    flags = _read(flags_path(game), {"flags": {}, "approved": {}})
    try:
        from ..placestakein import project_dir
        proj = project_dir(game)
        bones = _read(proj / "data" / "bones" / "_index.json", {"places": {}}).get("places", {}) if proj else {}
    except Exception:  # noqa: BLE001
        bones = {}
    base = ROOT / "out" / "places_run" / game
    kinds = {}
    for r in reg.get("places", []):
        if not r.get("build"):
            continue
        pid = r["id"]
        b = built.get(pid) or {}
        rep = _read(base / pid / "report.json", {})
        st = _read(base / pid / "stage.json", {})
        bn = bones.get(pid, {})
        across = bn.get("across_m")
        if across is None and rep.get("bounds"):
            bb = rep["bounds"]
            across = round(((bb[3] - bb[0]) ** 2 + (bb[4] - bb[1]) ** 2) ** 0.5, 1)
        la = rep.get("lookalike") or b.get("lookalike")
        line = {"id": pid, "name": r.get("name", pid), "kind": r.get("kind"), "town": _town(r), "state": b.get("state") or "to build",
                "mark": r.get("mark", ""), "script": b.get("script", ""), "failed_checks": rep.get("failed_checks", b.get("failed_checks", [])),
                "doors": len(st.get("doors", [])), "walkable_m2": rep.get("walkable_m2"), "across_m": across,
                "across_s": round(across / WALK_MPS) if across else None, "lookalike": la,
                "contact": (base / pid / "contact.png").exists(), "flag": flags.get("flags", {}).get(pid),
                "approved": flags.get("approved", {}).get(pid),
                "walked_in_game": bool(bn.get("walkable")), "not_walkable_why": "" if bn.get("walkable") else bn.get("why", "not taken in yet"),
                "left_out_m2": bn.get("left_out_m2", 0)}
        kinds.setdefault(line["kind"], []).append(line)
    same = sameness(rows, built)
    lines = [x for v in kinds.values() for x in v]
    return {"game": game, "written": datetime.now().isoformat(timespec="seconds"),
            "greybox": "greybox -- structure only, not the game",
            "counts": {"places": len(lines), "built": sum(1 for x in lines if x["state"] == "built"),
                       "flagged": sum(1 for x in lines if x["flag"]), "approved": sum(1 for x in lines if x["approved"]),
                       "walked_in_game": sum(1 for x in lines if x["walked_in_game"]),
                       "checks_failed": sum(1 for x in lines if x["failed_checks"]),
                       "same_pairs": len(same), "same_rule_broken": sum(1 for p in same if p["rule_broken"])},
            "kinds": [{"kind": k, "places": sorted(v, key=lambda x: x["id"])} for k, v in sorted(kinds.items())],
            "same": same, "same_threshold": SAME, "left_out": left_out(reg)}


def contact_file(game: str, pid: str) -> Path:
    p = (ROOT / "out" / "places_run" / game / pid / "contact.png").resolve()
    base = (ROOT / "out" / "places_run" / game).resolve()
    if base not in p.parents or not p.is_file():
        raise FileNotFoundError(pid)
    return p


def flag(cfg: dict, game: str, pid: str, reason: str, who: str) -> dict:
    reason = " ".join(str(reason or "").split())[:200]
    if not reason:
        return {"ok": False, "message": "A flag needs its one line: what is wrong."}
    d = _read(flags_path(game), {"flags": {}, "approved": {}})
    d.setdefault("flags", {})[pid] = {"reason": reason, "who": who, "at": datetime.now().isoformat(timespec="seconds")}
    d.setdefault("approved", {}).pop(pid, None)
    d["_about"] = ("BUILD 136: the Bones page's flags and approvals (3D -> Bones). Beside the register, never in it. "
                   "Approving bones approves a place's shape as the frame to fill in -- not its look, dressing or people.")
    _write(flags_path(game), d)
    return {"ok": True, "message": f"Flagged {pid}: {reason}"}


def unflag(cfg: dict, game: str, pid: str, who: str) -> dict:
    d = _read(flags_path(game), {"flags": {}, "approved": {}})
    if d.get("flags", {}).pop(pid, None) is None:
        return {"ok": False, "message": f"{pid} was not flagged."}
    _write(flags_path(game), d)
    return {"ok": True, "message": f"Flag taken off {pid} ({who})."}


def approve_all(cfg: dict, game: str, who: str) -> dict:
    v = view(cfg, game)
    d = _read(flags_path(game), {"flags": {}, "approved": {}})
    appr = d.setdefault("approved", {})
    now = datetime.now().isoformat(timespec="seconds")
    n, held = 0, []
    for k in v["kinds"]:
        for x in k["places"]:
            if x["state"] != "built" or x["flag"] or x["failed_checks"]:
                if x["state"] == "built" and not x["flag"]:
                    held.append(f"{x['id']} (a check failed: {', '.join(x['failed_checks'])})")
                continue
            if x["id"] not in appr:
                appr[x["id"]] = {"who": who, "at": now, "script": x["script"], "what": "the bones (shape), not the look"}
                n += 1
    d["_about"] = ("BUILD 136: the Bones page's flags and approvals (3D -> Bones). Beside the register, never in it. "
                   "Approving bones approves a place's shape as the frame to fill in -- not its look, dressing or people.")
    _write(flags_path(game), d)
    msg = f"Approved {n} places' bones, signed {who}." + (f" Held back (a check failed): {', '.join(held)}." if held else "")
    return {"ok": True, "message": msg, "approved": n, "held": held}


def take_in(cfg: dict, game: str, ids=None) -> dict:
    from ..placestakein import take_in_all
    idx = take_in_all(game, ids or None)
    return {"ok": True, "message": f"Bones taken in: {idx['walkable']} walkable of {idx['count']}."}
