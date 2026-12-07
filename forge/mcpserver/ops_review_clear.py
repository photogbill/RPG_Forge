"""Connector operations for clearing Review & approve (BUILD 137 Part 5). Loaded with every ops_*.py.

    review.set_aside          change  tries leave the page with a reason; folders kept; Undo a thing puts them back
    review.superseded         read    waiting tries older than an approved try of the same thing
    review.clear_superseded   change  set every one of those aside, "superseded by <try>"
    review.refuse_shape       change  turn a try down for a wrong shape; twice the same shape and the thing leaves the words route
    review.off_words          change  put things off the words route directly (next: shelf | picture | hand | rule)
    review.off_words_list     read    what is off the words route, and why
"""
from __future__ import annotations


def _ids(raw) -> list[str]:
    if isinstance(raw, (list, tuple)):
        return [str(x) for x in raw if str(x).strip()]
    return [x for x in str(raw or "").replace(",", " ").split() if x]


def install(ns) -> None:
    op, done, error, refused, needs_approval = ns.op, ns.done, ns.error, ns.refused, ns.needs_approval
    WHERE = "Art -> Review & approve -> 3D models"

    def _may(c):
        from ..suite import approve_all
        return approve_all.may_approve(c.cfg, c.gid, c.who)

    def _set_aside_dry(c, inp):
        from ..suite import threed
        if not _may(c):
            return needs_approval(f"{c.who} may not set tries aside here", WHERE)
        ids = _ids(inp.get("ids"))
        rows = []
        for i in ids:
            try:
                t = threed.load_try(c.cfg, c.gid, i)
                rows.append(f"{i}: {(t.get('review') or {}).get('state') or 'not in review'}")
            except threed.ThreeDRefused as ex:
                rows.append(f"{i}: {ex}")
        return {"status": "dry_run", "would": f"set {len(ids)} tr{'y' if len(ids) == 1 else 'ies'} aside: {inp.get('why')}",
                "files_written": 0, "tries": rows}

    @op("review.set_aside", "change", "Take tries off Review & approve without approving or turning them down: the folder is "
        "kept, the reason recorded, and Undo a thing (approvals.undo) puts any back. For a try nobody is waiting on.",
        {"ids": "required: try ids", "why": "required: one line, kept on the record"}, dry=_set_aside_dry)
    def _set_aside(c, inp):
        from ..suite import approve_all, review_clear
        try:
            r = review_clear.set_aside(c.cfg, c.gid, _ids(inp.get("ids")), str(inp.get("why") or ""), c.who)
        except approve_all.ApproveRefused as ex:
            return refused(str(ex), WHERE)
        return done({k: v for k, v in r.items() if k != "ok"}, "approvals.undo {uid} puts one back")

    @op("review.superseded", "read", "Waiting tries older than an approved try of the same thing (they leave by themselves "
        "from now on, when a newer try is approved; this lists the ones from before).", {})
    def _superseded(c, inp):
        from ..suite import review_clear
        rows = review_clear.superseded(c.cfg, c.gid)
        return done({"count": len(rows), "rows": rows[:ns.RESULT_LIMIT]}, "review.clear_superseded sets them aside")

    def _clear_dry(c, inp):
        from ..suite import review_clear
        if not _may(c):
            return needs_approval(f"{c.who} may not set tries aside here", WHERE)
        rows = review_clear.superseded(c.cfg, c.gid)
        return {"status": "dry_run", "would": f"set {len(rows)} superseded tr{'y' if len(rows) == 1 else 'ies'} aside",
                "files_written": 0, "rows": [f"{r['id']} (superseded by {r['by_try']})" for r in rows[:ns.RESULT_LIMIT]]}

    @op("review.clear_superseded", "change", "Set aside every waiting try that is older than an approved try of the same "
        "thing, with the reason 'superseded by <try>'. Undoable one by one.", {}, dry=_clear_dry)
    def _clear(c, inp):
        from ..suite import approve_all, review_clear
        try:
            r = review_clear.clear_superseded(c.cfg, c.gid, c.who)
        except approve_all.ApproveRefused as ex:
            return refused(str(ex), WHERE)
        return done({k: v for k, v in r.items() if k != "ok"})

    @op("review.refuse_shape", "change", "Turn a try down because it came out the wrong shape ('an AK pattern', 'a doll', "
        "'a light helicopter'). Recorded against the thing; refused twice for the same wrong shape, the thing leaves the words "
        "route (held with the reason; next the shelf, a person's picture, or a build by hand or rule).",
        {"id": "required: the try id", "shape": "required: the wrong shape it came out as", "why": "optional"})
    def _refuse(c, inp):
        from ..suite import approve_all, review_clear, threed
        try:
            r = review_clear.refuse_shape(c.cfg, c.gid, str(inp["id"]), str(inp.get("shape") or ""), c.who,
                                          str(inp.get("why") or ""))
        except (approve_all.ApproveRefused, threed.ThreeDRefused) as ex:
            return refused(str(ex), WHERE)
        return done({k: v for k, v in r.items() if k != "ok"})

    def _off_dry(c, inp):
        if not _may(c):
            return needs_approval(f"{c.who} may not change routes here", WHERE)
        items = inp.get("items") or []
        return {"status": "dry_run", "would": f"put {len(items)} thing(s) off the words route: {inp.get('why')}",
                "files_written": 0}

    @op("review.off_words", "change", "Put things off the words route directly (a list already judged): each held with the "
        "reason and never sent to the card on words again. items: ids, or {id, next: shelf|picture|hand|rule, note}. "
        "back: true puts the listed ids back on the words route.",
        {"items": "required: ids or {id, next, note}", "why": "required unless back", "back": "optional: true"}, dry=_off_dry)
    def _off(c, inp):
        from ..suite import approve_all, review_clear
        try:
            if inp.get("back"):
                ids = [i if isinstance(i, str) else i.get("id") for i in inp.get("items") or []]
                return done(review_clear.unmark_off_words(c.cfg, c.gid, ids, c.who))
            return done(review_clear.mark_off_words(c.cfg, c.gid, inp.get("items") or [], c.who, str(inp.get("why") or "")))
        except approve_all.ApproveRefused as ex:
            return refused(str(ex), WHERE)

    @op("review.off_words_list", "read", "What is off the words route, why, and what is next for each.", {})
    def _off_list(c, inp):
        from ..suite import review_clear
        d = review_clear.off_words(c.cfg, c.gid)
        return done({"count": len(d), "items": d})
