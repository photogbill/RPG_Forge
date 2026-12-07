"""What is left of a bad route or bad words, put in front of whoever can fix it (BUILD 131 Part 2).

  words_sheet(cfg, gid)          the redo's "needs better words" list as contact sheets: each thing still waiting, its last
                                 picture, why it keeps missing and its words now — one sitting, not forty-one files
  reroute(cfg, gid, ids, who)    held or failed things whose route is now flat, lettered or glass put back in line (Make
                                 again), so they are built by rule instead of failing the card the same way again

Nothing here names a game.
"""
from __future__ import annotations

import json
import re
import textwrap
from pathlib import Path

from ..log import get

log = get("rewrite")


PLAIN = str.maketrans({"\u2014": "-", "\u2013": "-", "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u00b0": " deg",
                       "\u2026": "..."})


def needs_words(cfg, gid: str) -> list[dict]:
    """The rows of NEEDS_BETTER_WORDS.md (the daily redo writes it), as dicts."""
    from . import world
    p = world.world_dir(cfg, gid) / "NEEDS_BETTER_WORDS.md"
    if not p.exists():
        return []
    rows, text = [], p.read_text(encoding="utf-8")
    for ln in re.split(r"\n(?=\| )", text):
        if not ln.startswith("| ") or ln.startswith("| Thing") or ln.startswith("|---"):
            continue
        cells = [c.strip() for c in ln.strip().strip("|").split(" | ")]
        if len(cells) >= 6:
            rows.append({"id": cells[0], "kind": cells[1], "times": cells[2], "held_for": cells[3],
                         "why": re.sub(r"\s+", " ", cells[4]), "words": re.sub(r"\s+", " ", " | ".join(cells[5:]))})
    return rows


def words_sheet(cfg, gid: str, per: int = 12, size: int = 230) -> dict:
    """Contact sheets of what still needs better words (skips what has since been made or released)."""
    from PIL import Image, ImageDraw
    from . import world
    rows, done = [], []
    full = {e["id"]: e.get("words") or "" for e in world.load(cfg, gid)[0]}     # the redo's file keeps 160 characters
    off = world._off_words(cfg, gid)
    for r in needs_words(cfg, gid):
        r["words"] = full.get(r["id"]) or r["words"]
        st = world.read_state(cfg, gid, r["id"])
        if st.get("state") in ("made", "approved", "delivered") or st.get("superseded_by") or r["id"] in off:
            done.append(r["id"])          # BUILD 137: a thing off the words route needs no better words
            continue
        d = world.item_dir(cfg, gid, r["id"])
        pics = sorted((d / "pictures").glob(f"{r['id']}*.png"), key=lambda p: p.stat().st_mtime) if (d / "pictures").exists() else []
        pics = [p for p in pics if "__gate" not in p.name and "__lift" not in p.name]
        r["picture"] = str(pics[-1]) if pics else None
        r["state"] = st.get("state")
        rows.append(r)
    out = world.world_dir(cfg, gid)
    sheets = []
    W, H = size + 470, size + 8
    for n in range(0, len(rows), per):
        part = rows[n: n + per]
        sheet = Image.new("RGB", (W * 2, H * ((len(part) + 1) // 2)), (250, 250, 248))
        dr = ImageDraw.Draw(sheet)
        for i, r in enumerate(part):
            x, y = (i % 2) * W, (i // 2) * H
            if r["picture"]:
                try:
                    im = Image.open(r["picture"]).convert("RGB")
                    im.thumbnail((size, size))
                    sheet.paste(im, (x + 4, y + 4))
                except OSError:
                    pass
            txt = [f"{n + i + 1}. {r['id']} ({r['kind']}, {r['state']})", f"held for: {r['held_for'][:60]}"]
            txt += textwrap.wrap("why: " + r["why"], 74)[:4] + textwrap.wrap("words: " + r["words"], 74)[:9]
            txt = [t.translate(PLAIN) for t in txt]
            for k, t in enumerate(txt):
                dr.text((x + size + 12, y + 6 + 14 * k), t, fill=(20, 20, 20) if k else (120, 20, 20))
        f = out / f"needs_words_sheet_{n // per + 1}.png"
        sheet.save(f)
        sheets.append(str(f))
    (out / "needs_words_sheet.json").write_text(json.dumps({"rows": rows, "since_done": done}, indent=1), encoding="utf-8")
    return {"sheets": sheets, "waiting": len(rows), "since_done": done,
            "line": f"{len(rows)} still need better words ({len(done)} on the list have since been made or put right)."}


def reroute(cfg, gid: str, ids: list[str] | None, who: str, dry_run: bool = False) -> dict:
    """Held or failed things whose route is now flat, lettered or glass: put back in line to be built by rule."""
    from . import route, world
    entries = {e["id"]: e for e in world.load(cfg, gid)[0]}
    want = ids or [eid for eid in entries]
    moved, left = [], []
    for eid in want:
        e = entries.get(eid)
        if e is None:
            left.append({"id": eid, "why": "not in the list"})
            continue
        g = route.guess(e)
        st = world.read_state(cfg, gid, eid)
        if g["route"] == "card":
            if ids:
                left.append({"id": eid, "why": "its route is still the card"})
            continue
        if st.get("state") not in ("held", "failed") and not (ids and st.get("state") == "made"):
            if ids:
                left.append({"id": eid, "why": f"{st.get('state') or 'wanted'}: nothing to re-route"})
            continue
        if st.get("engine") == "forge_rulekit":
            left.append({"id": eid, "why": "already built by rule"})
            continue
        if not dry_run:
            if st.get("state") == "made" and st.get("try"):
                try:                                     # the card's try stops waiting in Review: the rule-built one replaces it
                    world.withdraw_try(cfg, gid, eid, st["try"], who, f"re-routed: {g['why']}")
                except Exception as ex:  # noqa: BLE001 — a try that can't be withdrawn just waits beside the new one
                    log.warning("reroute %s: its try %s was not withdrawn (%s)", eid, st["try"], ex)
            world.make_again(cfg, gid, eid, who=who)
        moved.append({"id": eid, "route": g["route"], "why": g["why"]})
    msg = f"{'Would put' if dry_run else 'Put'} {len(moved)} back in line by their new route" + \
          (f"; {len(left)} left as they were" if left else "") + "."
    log.info("reroute %s by %s: %s", gid, who or "dry run", msg)
    return {"moved": moved, "left": left, "message": msg}
