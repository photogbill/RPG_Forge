"""Review can be cleared (BUILD 137 Part 5).

The Review & approve page held tries nobody was waiting on: older tries of a thing whose newer try was approved, tries of
things that keep coming out the wrong shape, tries whose check picture had been written over by a later run. The page had no
way to say "this one is done with". Now it has:

  set_aside(cfg, gid, ids, why, who)      a signed op: the try leaves the page, its folder is kept, the reason recorded.
                                          Undoable like an approval (Undo a thing, out/approvals/<game>.jsonl).
  superseded(cfg, gid)                    which waiting tries are older than an approved try of the same thing
  clear_superseded(cfg, gid, who)         sets them aside, "superseded by <try>"
  after_approve(cfg, gid, t, who)         called by an approval: every older waiting try of the same thing leaves by itself
  keep_check_picture(cfg, gid, t, src)    a try keeps its OWN check picture (the thing's checks.png is written over by the
                                          next try, so two tries of one thing used to show the same picture)
  annotate(cfg, gid, items)               on the page: why a try has no check picture, or that its picture is the thing's
                                          newest and not its own (tries made before they kept their own)

  refuse_shape(cfg, gid, tid, shape, ...) turn a try down for a wrong shape, written in the game's refused_shapes.json;
                                          the same wrong shape twice and the thing leaves the words route
  mark_off_words(cfg, gid, ids, ...)      put things off the words route directly (a list someone has already judged)
  off_words(cfg, gid)                     the things off the words route: {id: record}. The world list marks them; the
                                          router holds them with the reason and they never reach the card on words again.
                                          What is next for them is the shelf, a person's picture, or a build by hand or rule.

Nothing is ever deleted: a set-aside try stays on disk with its state "set_aside". Nothing here names a game.
"""
from __future__ import annotations

import json
import re
import secrets
import shutil
from datetime import datetime
from pathlib import Path

from ..log import get

log = get("suite")

SET_ASIDE = "set_aside"
WHAT = "Set aside (3D model)"
OFF_WORDS_FILE = "refused_shapes.json"
SHAPE_TIMES = 2          # refused this many times for the same wrong shape: off the words route
NEXT_ROUTES = ("shelf", "picture", "hand", "rule")
NEXT_WORDS = {"shelf": "the shelf first (a collected model whose licence allows a game that is sold), else a person's picture",
              "picture": "a person's picture of exactly the view needed (a flat side profile for a long thing)",
              "hand": "built by hand in Blender from its concept",
              "rule": "built by rule (a plain block with the right materials), not generated"}


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


# ------------------------------------------------------------------------------------------------ reading tries
def _tries(cfg: dict, gid: str) -> list[dict]:
    from . import threed
    out = []
    for p in sorted((threed.tdir(cfg, gid) / "tries").glob("*/*.json")):
        t = threed._read(p, None)
        if isinstance(t, dict) and t.get("id"):
            out.append(t)
    return out


def _stamp(t: dict) -> float:
    """When a try was made, as a number to compare: t_ns, else created, else the stamp at the end of its id."""
    if t.get("t_ns"):
        try:
            return float(t["t_ns"]) / 1e9
        except (TypeError, ValueError):
            pass
    for k in ("created",):
        if t.get(k):
            try:
                return datetime.fromisoformat(str(t[k])).timestamp()
            except ValueError:
                pass
    m = re.search(r"-(\d{10})(?:-\d+)?$", str(t.get("id") or ""))
    if m:
        s = m.group(1)                      # MMDDHHMMSS: order within a year is enough to compare two tries of one thing
        return float(int(s[:2]) * 2678400 + int(s[2:4]) * 86400 + int(s[4:6]) * 3600 + int(s[6:8]) * 60 + int(s[8:10]))
    return 0.0


def _waiting(t: dict) -> bool:
    return (t.get("review") or {}).get("state") == "waiting"


# ------------------------------------------------------------------------------------------------ set aside
def set_aside(cfg: dict, gid: str, ids: list[str], why: str, who: str | None, batch: str | None = None,
              signed: str | None = None) -> dict:
    """Take waiting tries off the page. The folder is kept and the reason recorded; Undo a thing puts it back.
    Anyone who may approve may set aside (an assistant under the person's setting signs '<assistant>, for <person>')."""
    from . import approve_all, threed
    why = str(why or "").strip()
    if not why:
        raise approve_all.ApproveRefused("say why it is set aside (one line: it is kept on the record)")
    by = signed or approve_all.signer(cfg, gid, who, "setting a try aside")
    batch = batch or f"{datetime.now():%m%d%H%M%S}-{secrets.token_hex(2)}"
    done, skipped = [], []
    for tid in [str(i) for i in ids or [] if str(i).strip()]:
        try:
            t = threed.load_try(cfg, gid, tid)
        except threed.ThreeDRefused as ex:
            skipped.append({"id": tid, "why": str(ex)})
            continue
        r = dict(t.get("review") or {})
        if r.get("state") != "waiting":
            skipped.append({"id": tid, "why": f"not waiting ({r.get('state') or 'never sent to review'})"})
            continue
        t["review"] = {**r, "state": SET_ASIDE, "set_aside_by": by, "set_aside_at": _now(), "why": why,
                       "before": {k: v for k, v in r.items() if k != "before"}}
        threed._save_try(cfg, gid, t)
        rec = approve_all._append(cfg, gid, {"kind": "set_aside", "page": "review", "what": WHAT, "batch": batch, "id": tid,
                                             "key": f"{t.get('kind')}/{t.get('who')}", "why": why, "by": by})
        threed._sign(cfg, gid, by, "review", f"3d:{t.get('who')}", note=f"set try {tid} aside: {why}")
        done.append({"id": tid, "uid": rec["uid"], "why": why})
    if done:
        log.info("review: %s set %d tr%s aside (%s)", by, len(done), "y" if len(done) == 1 else "ies", why[:80])
    msg = (f"{len(done)} set aside, signed {by}; their folders are kept and Undo a thing puts any back." if done
           else "Nothing was set aside.") + (" Not: " + "; ".join(f"{x['id']} ({x['why']})" for x in skipped[:8]) if skipped else "")
    return {"ok": bool(done) or not skipped, "done": done, "skipped": skipped, "batch": batch, "by": by, "message": msg}


def undo_set_aside(cfg: dict, gid: str, rec: dict, by: str) -> dict:
    """Undo a thing, for a set-aside: back to waiting, while it is still set aside."""
    from . import threed
    try:
        t = threed.load_try(cfg, gid, rec["id"])
    except threed.ThreeDRefused:
        return {"ok": False, "message": f"{rec['id']} is not on disk any more — nothing undone."}
    r = t.get("review") or {}
    if r.get("state") != SET_ASIDE:
        return {"ok": False, "message": f"{rec['id']} is {r.get('state')} now, not set aside — nothing undone."}
    before = dict(r.get("before") or {"state": "waiting"})
    before.update(state="waiting", undone_by=by, undone_at=_now())
    t["review"] = before
    threed._save_try(cfg, gid, t)
    threed._sign(cfg, gid, by, "review", f"3d:{t.get('who')}", note=f"put try {rec['id']} back in Review & approve")
    return {"ok": True, "message": f"{rec['id']} is waiting in Review & approve again."}


# ------------------------------------------------------------------------------------------------ superseded
def superseded(cfg: dict, gid: str) -> list[dict]:
    """Every waiting try older than the approved try of the same thing: [{"id", "key", "by_try"}]."""
    from . import threed
    appr = threed._read(threed.tdir(cfg, gid) / "approved.json", {})
    tries = _tries(cfg, gid)
    by_id = {t["id"]: t for t in tries}
    out = []
    for t in tries:
        if not _waiting(t):
            continue
        key = f"{t.get('kind')}/{t.get('who')}"
        a = appr.get(key) or {}
        win = a.get("try")
        if not win or win == t["id"]:
            continue
        w = by_id.get(win)
        if w is None or _stamp(t) < _stamp(w):
            out.append({"id": t["id"], "key": key, "by_try": win})
    return out


def clear_superseded(cfg: dict, gid: str, who: str | None, dry: bool = False) -> dict:
    rows = superseded(cfg, gid)
    if dry:
        return {"ok": True, "dry": True, "count": len(rows), "rows": rows}
    groups: dict[str, list[str]] = {}
    for r in rows:
        groups.setdefault(r["by_try"], []).append(r["id"])
    batch = f"{datetime.now():%m%d%H%M%S}-{secrets.token_hex(2)}"
    done, skipped, by = [], [], None
    for win, ids in groups.items():
        res = set_aside(cfg, gid, ids, f"superseded by {win}", who, batch=batch, signed=by)
        by = res["by"]
        done += res["done"]
        skipped += res["skipped"]
    return {"ok": not skipped, "done": done, "skipped": skipped, "batch": batch, "by": by,
            "message": f"{len(done)} older tr{'y' if len(done) == 1 else 'ies'} set aside as superseded." if done else
            "No waiting try is older than an approved one."}


def after_approve(cfg: dict, gid: str, t: dict, who: str) -> dict | None:
    """An approval of try `t`: every older waiting try of the same thing leaves the page by itself, 'superseded by <t>'.
    A newer waiting try is left (it may be the better one). Never raises: an approval is never undone by this."""
    try:
        older = [x["id"] for x in _tries(cfg, gid) if x.get("who") == t.get("who") and x.get("kind") == t.get("kind")
                 and x["id"] != t["id"] and _waiting(x) and _stamp(x) < _stamp(t)]
        if not older:
            return None
        return set_aside(cfg, gid, older, f"superseded by {t['id']}", who, signed=who)
    except Exception as ex:  # noqa: BLE001
        log.warning("review: older tries of %s not set aside after its approval (%s)", t.get("who"), ex)
        return None


# ------------------------------------------------------------------------------------------------ a check picture a try
def try_checks_dir(cfg: dict, gid: str) -> Path:
    from ..threed import world
    return world.world_dir(cfg, gid) / "_try_checks"


def keep_check_picture(cfg: dict, gid: str, who_slug: str, tid: str, src: str | Path | None) -> str | None:
    """Copy the thing's check picture to the try's own name, so the next try of the same thing can't write over it.
    Returns the copy's path (relative to the forge), or the source as it was when it can't be copied."""
    from ..threed import world
    if not src:
        return None
    sp = Path(src)
    if not sp.is_absolute():
        sp = world.root_of(cfg) / sp
    if not sp.is_file():
        return str(src)
    dst = try_checks_dir(cfg, gid) / who_slug / f"{tid}.png"
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(sp, dst)
    except OSError as ex:
        log.warning("review: the check picture of %s was not kept for the try (%s)", tid, ex)
        return str(src)
    return world._rel(cfg, dst)


def _try_number(tid: str) -> int | None:
    m = re.match(r"world-.+?-(\d+)-\d{10}(?:-\d+)?$", str(tid))
    return int(m.group(1)) if m else None


def no_picture_reason(cfg: dict, gid: str, t: dict) -> str:
    """Why a waiting try has no check picture to show, in one line from what the forge kept."""
    from ..threed import world
    eid = t.get("world_id") or t.get("who")
    if t.get("from") != "world" or not eid:
        return "No check picture: this try came from outside the world queue and was sent without one."
    st = world.read_state(cfg, gid, world.slug(eid))
    n, now_n = _try_number(t.get("id", "")), int(st.get("tries") or 0)
    rep = world.item_dir(cfg, gid, world.slug(eid)) / "REPORT.txt"
    reason = ""
    if rep.exists():
        lines = [ln.strip(" -") for ln in rep.read_text(encoding="utf-8", errors="replace").splitlines()]
        try:
            i = next(k for k, ln in enumerate(lines) if ln.lower().startswith("held back because"))
            reason = next((ln for ln in lines[i + 1:] if ln), "")
        except StopIteration:
            reason = ""
    if n and now_n and now_n > n:
        s = (f"No check picture: the thing was made again after this try (now try {now_n}, {st.get('state') or 'state unknown'}"
             f"{', ' + str(st.get('updated'))[:16] if st.get('updated') else ''}), and that run cleared the folder its picture was in")
        return s + (f". The later run: {reason[:220]}" if reason else ".")
    return "No check picture: the thing's folder was cleaned after this try was sent, and the picture was in it" + \
           (f". Its folder's report now: {reason[:220]}" if reason else ".")


def annotate(cfg: dict, gid: str, items: list[dict]) -> list[dict]:
    """Add "check_picture_note" to review items that need one. Items are review_list's (they carry the try's id and the
    picture's url); the try files are read again for the raw path."""
    from . import threed
    from .. import config as cfgmod
    if not items:
        return items
    raw = {}
    base = threed.tdir(cfg, gid) / "tries"
    for it in items:                         # by its own folder: a search of every thing's folder is slow on a big list
        p = base / str(it.get("who") or "") / f"{it['id']}.json"
        t = threed._read(p, None) if it.get("who") else None
        if t is None:
            try:
                t = threed.load_try(cfg, gid, it["id"])
            except Exception:  # noqa: BLE001
                continue
        raw[it["id"]] = t
    seen: dict[str, list[str]] = {}
    for tid, t in raw.items():
        cp = t.get("check_picture")
        if cp and "/_try_checks/" not in str(cp).replace("\\", "/"):
            seen.setdefault(str(cp), []).append(tid)
    root = Path(cfg.get("_root") or cfgmod.ROOT)
    for it in items:
        t = raw.get(it["id"])
        if not t:
            continue
        cp = t.get("check_picture")
        if not cp or not (root / cp).exists():
            it["check_picture_note"] = no_picture_reason(cfg, gid, t)
            it["check_picture"] = None
        elif len(seen.get(str(cp), [])) > 1:
            it["check_picture_note"] = ("This picture is the thing's newest check, not this try's own: tries sent before "
                                        "each kept its own picture share one. Compare by the model, or set the older aside.")
    return items


# ------------------------------------------------------------------------------------------------ off the words route
def _ledger_path(cfg: dict, gid: str) -> Path:
    from . import threed
    return threed.tdir(cfg, gid) / OFF_WORDS_FILE


def ledger(cfg: dict, gid: str) -> dict:
    from . import threed
    d = threed._read(_ledger_path(cfg, gid), {})
    if not isinstance(d, dict):
        d = {}
    d.setdefault("_about", "Things refused for a wrong shape (BUILD 137). The same wrong shape twice and a thing leaves the words "
                           "route: the world queue holds it with the reason and never sends it to the card on words again. "
                           "Written by review.refuse_shape and review.off_words; read by the world list.")
    d.setdefault("items", {})
    return d


def off_words(cfg: dict, gid: str) -> dict:
    """{id: record} for every thing off the words route."""
    return {k: v for k, v in (ledger(cfg, gid).get("items") or {}).items() if isinstance(v, dict) and v.get("off_words")}


def _shape_key(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(s or "").lower()).strip()


def refuse_shape(cfg: dict, gid: str, tid: str, shape: str, who: str | None, why: str = "") -> dict:
    """Turn a try down because it came out the wrong shape ("an AK pattern", "a doll"). Recorded against the thing; the same
    wrong shape twice and the thing leaves the words route."""
    from . import approve_all, threed
    from ..threed import world
    shape = str(shape or "").strip()
    if not shape:
        raise approve_all.ApproveRefused("say what wrong shape it came out as (e.g. 'an AK pattern')")
    t = threed.load_try(cfg, gid, tid)
    eid = world.slug(t.get("world_id") or t.get("who"))
    by = approve_all.signer(cfg, gid, who, "turning a model down")
    if _waiting(t):
        threed.decide(cfg, gid, tid, "reject", by, note=f"wrong shape: {shape}" + (f" — {why}" if why else ""))
    d = ledger(cfg, gid)
    rec = d["items"].setdefault(eid, {"refusals": []})
    rec.setdefault("refusals", []).append({"shape": shape, "try": tid, "at": _now(), "by": by, "why": why})
    same = [r for r in rec["refusals"] if _shape_key(r["shape"]) == _shape_key(shape)]
    if len(same) >= SHAPE_TIMES and not rec.get("off_words"):
        rec.update(off_words=True, since=_now(), why=f"refused {len(same)} times for the same wrong shape ({shape})",
                   next=rec.get("next") or "shelf")
    threed._write(_ledger_path(cfg, gid), d)
    threed._sign(cfg, gid, by, "review", f"3d:{eid}", note=f"turned down {tid}: wrong shape ({shape})"
                 + ("; off the words route" if rec.get("off_words") else ""))
    return {"ok": True, "id": eid, "refusals_same_shape": len(same), "off_words": bool(rec.get("off_words")),
            "message": (f"{eid} is off the words route: {rec['why']}. Next: {NEXT_WORDS.get(rec.get('next'), rec.get('next'))}."
                        if rec.get("off_words") else f"Turned down; {eid} has been refused {len(same)} time(s) as {shape}.")}


def mark_off_words(cfg: dict, gid: str, items: list, who: str | None, why: str) -> dict:
    """Put things off the words route directly. items: ids, or {"id", "next": shelf|picture|hand|rule, "note"}."""
    from . import approve_all, threed
    from ..threed import world
    why = str(why or "").strip()
    if not why:
        raise approve_all.ApproveRefused("say why (one line: it is kept on the record)")
    by = approve_all.signer(cfg, gid, who, "putting a thing off the words route")
    d = ledger(cfg, gid)
    done = []
    for it in items or []:
        it = {"id": it} if isinstance(it, str) else dict(it)
        eid = world.slug(it.get("id") or "")
        if not eid:
            continue
        nxt = str(it.get("next") or "shelf")
        if nxt not in NEXT_ROUTES:
            raise approve_all.ApproveRefused(f"{eid}: next is one of {', '.join(NEXT_ROUTES)} (not {nxt!r})")
        rec = d["items"].setdefault(eid, {"refusals": []})
        rec.update(off_words=True, since=rec.get("since") or _now(), why=why, next=nxt, by=by)
        if it.get("note"):
            rec["note"] = str(it["note"])
        done.append(eid)
    threed._write(_ledger_path(cfg, gid), d)
    if done:
        threed._sign(cfg, gid, by, "review", "3d:off-words", note=f"{len(done)} thing(s) off the words route: {why}")
    return {"ok": True, "done": done, "by": by, "message": f"{len(done)} thing(s) off the words route, signed {by}."}


def unmark_off_words(cfg: dict, gid: str, ids: list[str], who: str | None) -> dict:
    from . import approve_all, threed
    from ..threed import world
    by = approve_all.signer(cfg, gid, who, "putting a thing back on the words route")
    d = ledger(cfg, gid)
    back = []
    for i in ids or []:
        rec = d["items"].get(world.slug(i))
        if rec and rec.get("off_words"):
            rec.update(off_words=False, back_at=_now(), back_by=by)
            back.append(world.slug(i))
    threed._write(_ledger_path(cfg, gid), d)
    return {"ok": True, "done": back, "message": f"{len(back)} back on the words route."}


def held_reason(rec: dict) -> list[str]:
    """The words the world queue holds an off-words thing with."""
    nxt = rec.get("next") or "shelf"
    s = (f"Off the words route: {rec.get('why') or 'refused twice for the same wrong shape'}. Words won't fix the shape, so it "
         f"is not sent to the card again. Next: {NEXT_WORDS.get(nxt, nxt)}.")
    if rec.get("note"):
        s += f" ({rec['note']})"
    return [s]
