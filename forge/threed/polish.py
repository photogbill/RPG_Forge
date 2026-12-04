"""The polish list (find first, make last — BUILD 108 Part 5): every found model and every stand-in in a game, the 10% our
own art replaces last.

    python -m forge.threed.polish write --game <id>                         POLISH_LIST.md and .json in the game's folder
    python -m forge.threed.polish keep  --game <id> <entry id> [--who …]     keep the found one (it leaves the list)
    python -m forge.threed.polish priority --game <id> <entry id> <1-5> [--who …]
    (python -m forge.world polish --game <id> is the same as `write`)

A line is a thing the game shows today that is not the game's own made model:
* **found** — taken from a shelf (Poly Haven, ambientCG, Megascans, BlenderKit, Sketchfab, The Base Mesh, Smithsonian) by
  a pick (`wanted_3d/_shelf_picks.json`), whether it is waiting, in Review or delivered;
* **rule-built** — built by the rule kit (a pick of `rulekit/<id>`, proposed or real);
* **stand-in** — shown until the card makes the real one (`wanted_3d/_standins.json`).
Each line says what it is, where it first stands, how it stands now, its source and licence, and why ours would be
better. A line leaves the list when the thing's own made version is approved, or when the person (or Claude Fable, for
him) marks it "keep the found one". The person's choices — keep, and a priority 1 (first) to 5 — live in the .json and are
never lost when the list is written again; overnight generation works down the list in priority order.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

WHY = {
    "found": "a found model: it reads as the thing, but it is somebody else's — ours would match the look and the era",
    "rule-built": "built by rule: plain geometry with real surfaces — ours would carry the wear and the story",
    "stand-in": "a stand-in for the real thing — the card still makes it",
}
TIER_PRIORITY = {"hero": 1, "named": 1, "large_prop": 2, "building": 2, "small_prop": 3, "hand_prop": 4, "crowd": 4}


def _root(cfg, gid) -> Path:
    from ..suite import games
    return Path(games.game_root(cfg, gid))


def _read(p: Path, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _local_asset(cfg, key: str) -> dict:
    from . import shelf_local
    return next((m for m in shelf_local.models(cfg) if m["key"] == key), {})


def lines(cfg: dict | None, gid: str) -> list[dict]:
    from . import shelf_match, world
    from .find_first import PROPOSED_PICKS, head, standins
    items, _ = world.merged(cfg, gid)
    by_id = {e["id"]: e for e in items}
    picks = shelf_match.load_picks(cfg, gid)
    proposed = _read(world.list_dir(cfg, gid) / PROPOSED_PICKS, {})
    stand = standins(cfg, gid)
    out = []
    for eid, e in by_id.items():
        st = e.get("st") or {}
        key, how = None, None
        real = shelf_match.pick_of(picks, eid) or (proposed.get(eid) or {}).get("from_shelf")
        if st.get("engine") == "shelf" and st.get("from_shelf"):
            key = st["from_shelf"]
        elif real:
            key = real
        if key:
            how = "rule-built" if key.startswith("rulekit/") else "found"
        elif eid in stand:
            key, how = stand[eid]["model"], "stand-in"
            if e["shown"] in ("approved", "delivered") and st.get("engine") != "shelf":
                continue                                   # its own made version is in: the stand-in is done
        else:
            continue
        a = shelf_match.asset_of(cfg, key) or _local_asset(cfg, key)
        status = {"approved": "in the game (approved)", "delivered": "in the game", "made": "in Review",
                  "wanted": "waiting to be taken" if how != "stand-in" else "shown until the card makes it",
                  "on hold": "held for its town", "held": "held by a check", "failed": "failed"}.get(e["shown"], e["shown"])
        out.append({"id": eid, "what": head(e.get("words") or "")[:90] or eid, "where": (e.get("first") or {}).get("where") or "(no place yet)",
                    "how": how, "status": status, "source": key, "licence": a.get("licence") or st.get("shelf_licence") or
                    "recorded with the model", "credit": a.get("credit"), "why": WHY[how],
                    "tier": e.get("tier"), "default_priority": TIER_PRIORITY.get(e.get("tier") or "", 3)})
    return out


def write(cfg: dict | None, gid: str, log=print) -> dict:
    root = _root(cfg, gid)
    jp = root / "POLISH_LIST.json"
    old = _read(jp, {})
    choices = old.get("choices") or {}
    ls = lines(cfg, gid)
    active, kept = [], []
    for ln in ls:
        c = choices.get(ln["id"]) or {}
        ln["priority"] = int(c.get("priority") or ln["default_priority"])
        ln["keep"] = bool(c.get("keep"))
        (kept if ln["keep"] else active).append(ln)
    active.sort(key=lambda l: (l["priority"], l["where"], l["id"]))
    counts = {"found": sum(1 for l in active if l["how"] == "found"), "rule-built": sum(1 for l in active if l["how"] == "rule-built"),
              "stand-in": sum(1 for l in active if l["how"] == "stand-in"), "kept": len(kept)}
    data = {"_comment": "The polish list, written by the forge (python -m forge.threed.polish write). Edit 'choices' only — "
                        "keep (true: keep the found one) and priority (1 first … 5) — through the Workbench's Art → Polish "
                        "tab or `polish keep` / `polish priority`; the lines are written again from the world list.",
            "written": datetime.now().isoformat(timespec="seconds"), "counts": counts, "lines": active, "kept": kept,
            "choices": choices}
    jp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    md = ["# Polish list", "",
          f"*Written by the forge {data['written'][:16].replace('T', ' ')} (`python -m forge.threed.polish write`). "
          "Every thing the game shows that is not its own made model yet: the 10% our own art replaces last. "
          "Overnight generation works down it in priority order (1 first). Change a priority or mark \"keep the found one\" "
          "in the Workbench (Art → Polish) or by letter; this file is written again after every run.*", "",
          f"**{counts['found']} found · {counts['rule-built']} rule-built · {counts['stand-in']} stand-ins** "
          f"({counts['kept']} kept as found).", ""]
    by_place: dict = {}
    for ln in active:
        by_place.setdefault(ln["where"], []).append(ln)
    for place in sorted(by_place, key=lambda p: min(l["priority"] for l in by_place[p])):
        md += [f"## {place}", "", "| Pri | Thing | What | Stands as | Now | Source · licence | Why ours would be better | Keep the found one |",
               "|---|---|---|---|---|---|---|---|"]
        for ln in by_place[place]:
            src = f"`{ln['source']}` · {ln['licence']}" + (f" · credit: {ln['credit']}" if ln.get("credit") else "")
            md.append(f"| {ln['priority']} | `{ln['id']}` | {ln['what']} | {ln['how']} | {ln['status']} | {src} | {ln['why']} | |")
        md.append("")
    if kept:
        md += ["## Kept as found", ""] + [f"- `{l['id']}` — {l['what']} ({l['source']})" for l in kept] + [""]
    (root / "POLISH_LIST.md").write_text("\n".join(md), encoding="utf-8")
    log(f"polish list: {len(active)} lines ({counts}) → {root / 'POLISH_LIST.md'}")
    return data


def choose(cfg: dict | None, gid: str, eid: str, who: str, keep: bool | None = None, priority: int | None = None) -> dict:
    """The person's (or Fable's, for him) choice on one line; the list is written again at once."""
    if not who:
        raise ValueError("say who is choosing")
    root = _root(cfg, gid)
    jp = root / "POLISH_LIST.json"
    d = _read(jp, {})
    c = (d.setdefault("choices", {})).setdefault(eid, {})
    if keep is not None:
        c["keep"] = bool(keep)
    if priority is not None:
        if not 1 <= int(priority) <= 5:
            raise ValueError("a priority is 1 (first) to 5")
        c["priority"] = int(priority)
    c.update(by=who, at=datetime.now().isoformat(timespec="seconds"))
    jp.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
    write(cfg, gid, log=lambda *_: None)
    return c


def view(cfg: dict | None, gid: str) -> dict:
    """What the Workbench's Art → Polish tab shows."""
    root = _root(cfg, gid)
    d = _read(root / "POLISH_LIST.json", {})
    if not d:
        d = write(cfg, gid, log=lambda *_: None)
    return {"counts": d.get("counts"), "lines": d.get("lines") or [], "kept": d.get("kept") or [], "written": d.get("written")}


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    from .. import config
    import os
    cfg = config.load()
    gid = a[a.index("--game") + 1] if "--game" in a else config.default_game(cfg)
    who = a[a.index("--who") + 1] if "--who" in a else os.environ.get("FORGE_IDENTITY", "")
    rest = [x for i, x in enumerate(a[1:], 1) if not x.startswith("--") and a[i - 1] not in ("--game", "--who")]
    if a[0] == "write":
        write(cfg, gid)
    elif a[0] == "keep":
        print(choose(cfg, gid, rest[0], who, keep=True))
    elif a[0] == "priority":
        print(choose(cfg, gid, rest[0], who, priority=int(rest[1])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
