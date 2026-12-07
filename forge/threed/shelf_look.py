"""The shelf is used before the card (BUILD 142 Part 2).

Every match saves a whole generation. find_first.plan (BUILD 108) names, for each unmade thing, the shelf models that
might be it; this module makes looking at them quick and keeps the queue from making what the shelf may hold.

    plan_line(cfg, gid)            one line for status: unmade things with a pick / a candidate to look at / nothing found
    later_ids(cfg, gid)            things with a candidate nobody has looked at: the queue makes them last, never holds them
    page(cfg, gid, n, per)         the candidates, a page at a time: the entry's words and size, up to four shelf models
                                   each with its picture, its size after one even fit, and its licence line
    pick(cfg, gid, items, who)     [{id, key | "none", why}]: the owner's conditions checked first (licence for a sold
                                   game with its credit line, scaled evenly within the shelf's span, never the game's own),
                                   then written to the picks file; "none" refuses that pairing for good
    report(cfg, gid)               picked, refused and why, and the hours taken off the world queue

Picks live in the game's wanted_3d/_shelf_picks.json (BUILD 103's file): {id: {from_shelf, scale?, by, at, why}} or
{id: {no_fit, by, at}}; a refused pairing adds {id: {refused: {<key>: {why, by, at}}}}. Nothing here names a game.
"""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

from ..log import get

log = get("shelf")

PLAN_STALE_H = 30               # a plan older than this is said to be stale
OPEN = ("wanted", "on hold", "held", "failed")


def _plan(cfg, gid) -> dict:
    from . import find_first, world
    p = world.list_dir(cfg, gid) / find_first.PLAN_FILE
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _picks_raw(cfg, gid) -> dict:
    from . import shelf_match
    p = shelf_match.picks_path(cfg, gid)
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write_picks(cfg, gid, d: dict) -> None:
    from . import shelf_match
    p = shelf_match.picks_path(cfg, gid)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".part")
    tmp.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


def refused_keys(rec: dict) -> set[str]:
    return set((rec or {}).get("refused") or {})


def open_candidates(row: dict, rec: dict) -> list[dict]:
    """A plan row's candidates still worth a look: not refused, and the entry not already picked or judged no fit."""
    if (rec or {}).get("from_shelf") or (rec or {}).get("no_fit"):
        return []
    gone = refused_keys(rec)
    return [c for c in row.get("candidates") or [] if c.get("key") not in gone]


def _entries(cfg, gid) -> dict:
    from . import world
    items, _ = world.merged(cfg, gid)
    return {e["id"]: e for e in items}


def own(e: dict) -> bool:
    """The game's own thing: never offered a shelf model (an entry's "own": true, and every body)."""
    return bool(e.get("own")) or e.get("kind") == "body"


def later_ids(cfg, gid, plan: dict | None = None, picks: dict | None = None) -> set[str]:
    plan = plan if plan is not None else _plan(cfg, gid)
    raw = picks if picks is not None else _picks_raw(cfg, gid)
    pk = raw.get("picks", raw) if isinstance(raw, dict) else {}
    out = set()
    for r in plan.get("rows") or []:
        if r.get("kind") == "body" or r.get("own"):
            continue
        if open_candidates(r, pk.get(r["id"]) or {}):
            out.add(r["id"])
    return out


def plan_line(cfg, gid) -> dict:
    plan = _plan(cfg, gid)
    if not plan:
        return {"line": "No shelf plan yet: the daily redo writes one (find_first plan).", "stale": True}
    raw = _picks_raw(cfg, gid)
    pk = raw.get("picks", raw) if isinstance(raw, dict) else {}
    picked = look = nothing = 0
    for r in plan.get("rows") or []:
        rec = pk.get(r["id"]) or {}
        if rec.get("from_shelf") and not rec.get("no_fit"):
            picked += 1
        elif open_candidates(r, rec):
            look += 1
        else:
            nothing += 1
    try:
        age_h = (datetime.now() - datetime.fromisoformat(plan.get("made"))).total_seconds() / 3600
    except (TypeError, ValueError):
        age_h = 1e9
    stale = age_h > PLAN_STALE_H
    line = (f"Shelf: of the unmade things, {picked} have a shelf pick, {look} a candidate to look at "
            f"(shelf.candidates), {nothing} nothing found — plan of {str(plan.get('made'))[:16].replace('T', ' ')}"
            + (" (stale: the daily redo writes a new one)" if stale else ""))
    return {"picked": picked, "to_look_at": look, "nothing": nothing, "plan_made": plan.get("made"), "stale": stale, "line": line}


def _picture(cfg, key: str, model_file: str | None) -> str | None:
    """The shelf model drawn from the front and three-quarters, once, kept under out/find_first/pictures/."""
    from . import shelf_match, world
    root = Path(world.root_of(cfg))
    dst = root / "out" / "find_first" / "pictures" / (key.replace("/", "__") + ".png")
    if dst.exists():
        return dst.relative_to(root).as_posix()
    if not model_file or not Path(model_file).exists():
        return None
    try:
        from PIL import Image
        a, b = shelf_match.render(Path(model_file), 0, 8, 256), shelf_match.render(Path(model_file), 35, 22, 256)
        both = Image.new("RGB", (512, 256), (236, 236, 232))
        both.paste(a, (0, 0))
        both.paste(b, (256, 0))
        dst.parent.mkdir(parents=True, exist_ok=True)
        both.save(dst)
        return dst.relative_to(root).as_posix()
    except Exception as ex:  # noqa: BLE001 — a model that won't draw is shown without a picture, and said
        log.warning("shelf: %s not drawn (%s)", key, ex)
        return None


def page(cfg, gid, n: int = 1, per: int = 10, pictures: bool = True, only: list[str] | None = None) -> dict:
    from . import shelf_match
    plan = _plan(cfg, gid)
    raw = _picks_raw(cfg, gid)
    pk = raw.get("picks", raw) if isinstance(raw, dict) else {}
    rows = [r for r in plan.get("rows") or [] if r.get("kind") != "body" and open_candidates(r, pk.get(r["id"]) or {})]
    if only:
        rows = [r for r in rows if r["id"] in set(only)]
    ents = _entries(cfg, gid) if rows else {}
    rows = [r for r in rows if not own(ents.get(r["id"]) or {})]
    total = len(rows)
    per = max(1, min(int(per or 10), 25))
    n = max(1, int(n or 1))
    files = {}
    if pictures and rows:
        files = {m["key"]: m.get("model_file") for m in _models(cfg)}
    out = []
    for r in rows[(n - 1) * per: n * per]:
        e = ents.get(r["id"]) or {}
        cands = []
        for c in open_candidates(r, pk.get(r["id"]) or {})[:4]:
            fit = [round(x * float(c.get("scale") or 1), 3) for x in c.get("own_size_m") or []]
            cands.append({"key": c["key"], "name": c.get("name"), "score": c.get("score"), "words_matched": c.get("hits"),
                          "even_fit": f"×{c.get('scale')} by its {c.get('by') or 'size'}", "size_after_fit_m": fit,
                          "licence": shelf_match.licence_line(cfg, c["key"]) if c.get("licence") is None else
                          f"{c.get('name')} ({c.get('source')}): {c.get('licence')}",
                          "picture": _picture(cfg, c["key"], files.get(c["key"])) if pictures else None})
        out.append({"id": r["id"], "words": e.get("words") or r.get("head"), "size_m": e.get("real_size_m"),
                    "tier": r.get("tier"), "where": r.get("where"), "candidates": cands})
    return {"page": n, "per": per, "pages": (total + per - 1) // per, "total": total, "rows": out,
            "how": "shelf.pick {items: [{id, key, why} or {id, key: \"none\", why}]} — many at once"}


_MODELS: dict = {"t": 0.0, "m": []}


def _models(cfg):
    import time
    if time.time() - _MODELS["t"] > 600:
        from . import find_first
        _MODELS.update(t=time.time(), m=find_first._shelf_models(cfg))
    return _MODELS["m"]


def check_pick(cfg, e: dict, key: str, cand: dict | None) -> str | None:
    """The owner's conditions (2026-12-04) checked before a pick is taken: None when it may be picked, else why not."""
    from .. import library
    from . import shelf_match
    if own(e):
        return "the game's own thing (a body, or an entry marked own): never offered a shelf model"
    a = shelf_match.asset_of(cfg, key)
    if not a:
        return f"{key} is not on the shelf"
    ok, why = library.licence_ok(str(a.get("licence") or ""))
    if not ok:
        return why
    line = shelf_match.licence_line(cfg, key)
    if "not recorded" in line:
        return f"{key}: its credit line is not recorded — a pick needs one"
    if cand is not None:
        k = float(cand.get("scale") or 1.0)
        if not (1 / shelf_match.SIZE_SPAN <= k <= shelf_match.SIZE_SPAN):
            return f"{key}: it would be scaled ×{k:.2f} — further than the shelf allows (×{shelf_match.SIZE_SPAN} either way)"
    return None


def pick(cfg, gid, items: list[dict], who: str, dry_run: bool = False) -> dict:
    """Many picks at once. Each item {id, key | "none", why}. The geometry checks (level, up, size, loose pieces) run
    when the queue takes the model from the shelf, before anything is delivered (world._from_shelf)."""
    if not who:
        raise ValueError("say who you are first")
    plan = _plan(cfg, gid)
    rows = {r["id"]: r for r in plan.get("rows") or []}
    ents = _entries(cfg, gid)
    raw = _picks_raw(cfg, gid)
    wrapped = isinstance(raw, dict) and "picks" in raw
    pk = dict(raw.get("picks") if wrapped else raw)
    now = datetime.now().isoformat(timespec="seconds")
    done, refused, skipped = [], [], []
    for it in items or []:
        eid, key, why = str(it.get("id") or ""), str(it.get("key") or ""), str(it.get("why") or "").strip()
        if not eid or not key:
            skipped.append({"id": eid, "why": "give id and key (or key \"none\")"})
            continue
        e = ents.get(eid)
        if not e:
            skipped.append({"id": eid, "why": "not on the world list"})
            continue
        rec = dict(pk.get(eid) or {})
        if key == "none":
            if not why:
                skipped.append({"id": eid, "why": "say why none fits (it is kept, and that pairing is never offered again)"})
                continue
            cands = (rows.get(eid) or {}).get("candidates") or []
            ref = dict(rec.get("refused") or {})
            for c in cands:
                ref[c["key"]] = {"why": why, "by": who, "at": now}
            rec["refused"] = ref
            pk[eid] = rec
            refused.append({"id": eid, "keys": [c["key"] for c in cands], "why": why})
            continue
        cand = next((c for c in (rows.get(eid) or {}).get("candidates") or [] if c.get("key") == key), None)
        bad = check_pick(cfg, e, key, cand)
        if bad:
            skipped.append({"id": eid, "key": key, "why": bad})
            continue
        rec.update(from_shelf=key, by=who, at=now, why=why or "looked at and picked")
        rec.pop("no_fit", None)
        pk[eid] = rec
        done.append({"id": eid, "key": key})
    if not dry_run and (done or refused):
        _write_picks(cfg, gid, {**raw, "picks": pk} if wrapped else pk)
        log.info("shelf.pick by %s: %d picked, %d refused, %d not taken", who, len(done), len(refused), len(skipped))
    return {"picked": done, "refused": refused, "not_taken": skipped, "written": bool(not dry_run and (done or refused)),
            "message": f"{len(done)} picked, {len(refused)} refused (never offered again), {len(skipped)} not taken"
                       + ("" if not dry_run else " — dry run, nothing written")}


def report(cfg, gid) -> dict:
    """How many picked, how many refused and why, and how many hours came off the world queue."""
    from . import world
    raw = _picks_raw(cfg, gid)
    pk = raw.get("picks", raw) if isinstance(raw, dict) else {}
    items, _ = world.merged(cfg, gid)
    by = {e["id"]: e for e in items}
    sp = world.speeds(cfg, gid, items)
    picked = [k for k, v in pk.items() if isinstance(v, dict) and v.get("from_shelf") and not v.get("no_fit")]
    refused = {k: v["refused"] for k, v in pk.items() if isinstance(v, dict) and v.get("refused")}
    nofit = [k for k, v in pk.items() if isinstance(v, dict) and v.get("no_fit")]
    secs = 0.0
    for k in picked:
        e = by.get(k)
        made_by_card = bool(e) and e["state"] == "made" and (e.get("st") or {}).get("engine") not in (None, "shelf")
        if e and not made_by_card:                       # a generation the card will not spend (or did not)
            kind = world.route_of({**e, "from_shelf": None, "adopt": None})
            secs += float((sp.get(kind) or {}).get("seconds") or 0)
    whys: dict[str, int] = {}
    for v in refused.values():
        for r in v.values():
            whys[r.get("why") or "?"] = whys.get(r.get("why") or "?", 0) + 1
    return {"picked": len(picked), "refused_entries": len(refused), "no_fit": len(nofit),
            "refused_why": sorted(whys.items(), key=lambda x: -x[1])[:20],
            "hours_off_world_queue": round(secs / 3600, 1),
            "line": f"{len(picked)} things from the shelf (≈{secs / 3600:.1f} h the card does not spend); "
                    f"{len(refused)} refused pairings, {len(nofit)} judged no fit."}
