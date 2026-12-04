"""The story board checks itself (BUILD 131 Part 5), over whatever quests, places and beats a game's data holds.

A game's adapter hands over its story as plain beats (`story_beats()`); a game without one is read from its quests
(`quests()`, one beat each, optional). A beat:
    {"id", "title", "region": the path it is on (a mission, a region's main line), "order": its place on that path (None:
     not on a path), "kind": the game's word (fight, chase, dialogue, footage …), "words": what it is, "optional": bool,
     "unlocks": [gear | blueprint | world | music | story | skill], "tags": [adult …], "people": [ids], "place", "era"}
People's tags come from `story_people()` ({id: [child | child_presenting | …]}).

  pacing      along each path, more than two quiet beats in a row (dialogue, fragments, dates, skits, footage) with no
              fight, chase or infiltration between, or more than three loud ones with no rest
  rewards     every optional beat opens something: gear or a blueprint, a change in the world, music or radio, a story
              payoff, a fighting skill (experience alone is not something opened)
  the lock    a beat tagged adult that can start while someone tagged child or child-presenting is present
  eras        every place across its eras: its people and quests in each, and a person who is there in one era and not
              the next (an echo to plan, or a person who vanishes without a word)

`run(...)` writes out/story_checks/<game>/report.json and report.md and returns one line for each check (the Status
page shows them). Nothing here names a game, and nothing is changed in the game.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

LOUD = re.compile(r"\b(fight|fights|battle|combat|chase|escape|infiltrat\w*|sneak\w*|stealth|assault|boss|shoot\w*|ambush|"
                  r"destroy|defend|raid|duel|siege|strike|attack|race|run for|pursuit|hunt)\b", re.I)
QUIET = re.compile(r"\b(dialogue|talk|conversation|cutscene|footage|date|skit|fragment|letter|scene|walk|rest|camp|camping|"
                   r"memory|flashback|briefing|interlude|song|music|quiet|meal|dinner|visit|reading)\b", re.I)
UNLOCKS = ("gear", "blueprint", "world", "music", "story", "skill")
QUIET_RUN, LOUD_RUN = 2, 3


def loudness(b: dict) -> str:
    """loud | quiet | unknown, from the beat's kind first, then its words."""
    k = f"{b.get('kind') or ''} {b.get('controls') or ''}".strip()
    if k and LOUD.search(k):
        return "loud"
    if k and (QUIET.search(k) or k.lower() in ("none", "footage", "handoff")):
        return "quiet"
    w = f"{b.get('title') or ''} {b.get('words') or ''}"
    if LOUD.search(w):
        return "loud"
    if QUIET.search(w):
        return "quiet"
    return "unknown"


def pacing(beats: list[dict]) -> list[dict]:
    paths: dict[str, list[dict]] = {}
    for b in beats:
        if b.get("order") is not None:
            paths.setdefault(str(b.get("region") or "?"), []).append(b)
    flags = []
    for region, bs in paths.items():
        bs.sort(key=lambda x: float(x["order"]))
        run, kind = [], None
        for b in bs + [{"_end": True}]:
            lv = loudness(b) if not b.get("_end") else "end"
            if lv == "unknown":
                continue
            if lv != kind:
                lim = QUIET_RUN if kind == "quiet" else LOUD_RUN
                if kind in ("quiet", "loud") and len(run) > lim:
                    flags.append({"region": region, "kind": kind, "count": len(run), "beats": [x["id"] for x in run],
                                  "line": f"{region}: {len(run)} {kind} beats in a row ({run[0].get('title') or run[0]['id']} … "
                                          f"{run[-1].get('title') or run[-1]['id']}) — "
                                          + ("no fight, chase or infiltration between" if kind == "quiet" else "no rest between")})
                run, kind = [], lv
            run.append(b)
    return flags


def rewards(beats: list[dict]) -> list[dict]:
    out = []
    for b in beats:
        if b.get("optional") and not [u for u in b.get("unlocks") or [] if u in UNLOCKS]:
            out.append({"id": b["id"], "title": b.get("title"), "place": b.get("place"),
                        "line": f"{b.get('title') or b['id']}: opens nothing — no gear or blueprint, no change in the world, "
                                "no music or radio, no story payoff, no fighting skill"})
    return out


def lock(beats: list[dict], people_tags: dict) -> dict:
    young = {p for p, t in people_tags.items() if {"child", "child_presenting"} & set(t or [])}
    adult = [b for b in beats if "adult" in (b.get("tags") or [])]
    flags = []
    for b in adult:
        there = young & set(b.get("people") or [])
        if there:
            flags.append({"id": b["id"], "title": b.get("title"), "people": sorted(there),
                          "line": f"{b.get('title') or b['id']}: tagged adult, and can start with {', '.join(sorted(there))} present"})
    return {"flags": flags, "adult_beats": len(adult), "young": sorted(young)}


def eras(places: list[dict], beats: list[dict]) -> dict:
    """{place: {era: {"quests": [...], "people": [...]}}} and the people who are there in one era and gone in the next."""
    table, gone = {}, []
    for p in places:
        pid = p["id"]
        row = {e: {"quests": [], "people": set()} for e in p.get("eras") or []}
        for b in beats:
            if b.get("place") != pid:
                continue
            e = b.get("era")
            if e not in row:
                row.setdefault(e or "any", {"quests": [], "people": set()})
                e = e or "any"
            row[e]["quests"].append(b.get("title") or b["id"])
            row[e]["people"] |= set(b.get("people") or [])
        order = list(p.get("eras") or [])
        for i in range(len(order) - 1):
            a, nxt = order[i], order[i + 1]
            for who in sorted(row.get(a, {}).get("people", set()) - row.get(nxt, {}).get("people", set())):
                gone.append({"place": pid, "who": who, "from": a, "to": nxt,
                             "line": f"{p.get('name') or pid}: {who} is there in {a} and not in {nxt} — an echo to plan, or say "
                                     "where they went"})
        table[pid] = {e: {"quests": v["quests"], "people": sorted(v["people"])} for e, v in row.items()}
    return {"table": table, "gone": gone}


def _beats_of(adp) -> list[dict]:
    f = getattr(adp, "story_beats", None)
    if callable(f):
        return list(f())
    out = []
    for q in adp.quests():
        out.append({"id": q.id, "title": q.title, "region": q.place, "order": None, "kind": "", "words": " ".join(q.steps),
                    "optional": True, "unlocks": [], "tags": [], "people": [q.giver] if q.giver else [], "place": q.place,
                    "era": q.era})
    return out


def run(cfg, gid: str, adp=None, out_root: Path | None = None) -> dict:
    from . import games
    adp = adp or games.adapter(cfg, gid)
    beats = _beats_of(adp)
    tags = getattr(adp, "story_people", lambda: {})() or {}
    places = [{"id": p.id, "name": p.name, "eras": list(p.eras)} for p in adp.places() if not p.dev]
    pf, rw, lk, er = pacing(beats), rewards(beats), lock(beats, tags), eras(places, beats)
    on_path = sum(1 for b in beats if b.get("order") is not None)
    optional = sum(1 for b in beats if b.get("optional"))
    lines = {
        "pacing": (f"Pacing: {len(pf)} stretch{'es' if len(pf) != 1 else ''} too quiet or too loud along "
                   f"{len({b.get('region') for b in beats if b.get('order') is not None})} paths ({on_path} beats on a path)."
                   if on_path else "Pacing: no beats are on a path yet (no order in the data) — nothing to measure."),
        "rewards": f"Side quests: {len(rw)} of {optional} open nothing.",
        "lock": (f"The lock: {len(lk['flags'])} adult scene(s) can start with a child present."
                 if lk["adult_beats"] else
                 f"The lock: no scene is tagged adult yet, so nothing is watched ({len(lk['young'])} people tagged child or "
                 "child-presenting)."),
        "eras": f"Eras: {len(er['table'])} places across their eras; {len(er['gone'])} people there in one era and not the next.",
    }
    rep = {"at": datetime.now().isoformat(timespec="seconds"), "game": gid, "beats": len(beats), "lines": lines,
           "pacing": pf, "rewards": rw, "lock": lk, "eras": er}
    if out_root is None:
        from ..threed import world
        out_root = world.root_of(cfg) / "out"
    d = Path(out_root) / "story_checks" / gid
    d.mkdir(parents=True, exist_ok=True)
    (d / "report.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False), encoding="utf-8")
    md = [f"# The story board checks itself — {gid}", f"*{rep['at']} · {len(beats)} beats*", ""]
    for k, title, items in (("pacing", "Pacing", pf), ("rewards", "Every side quest opens something", rw),
                            ("lock", "The lock", lk["flags"]), ("eras", "People across the eras", er["gone"])):
        md += [f"## {title}", lines[k], ""] + [f"- {x['line']}" for x in items[:200]] + [""]
    md += ["## Places by era", ""]
    for pid, row in er["table"].items():
        md.append(f"- **{pid}**: " + " · ".join(f"{e}: {len(v['quests'])} quests, {len(v['people'])} people" for e, v in row.items()))
    (d / "report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    rep["files"] = [str(d / "report.json"), str(d / "report.md")]
    return rep
