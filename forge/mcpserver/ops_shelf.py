"""Connector operations for the shelf (BUILD 142 Part 2). Loaded by forge/mcpserver/ops.py with every ops_*.py beside it.

    shelf.candidates  read    the unmade things a shelf model might be, a page at a time, with pictures and licence lines
    shelf.pick        change  many picks at once: {id, key, why} or {id, key: "none", why}
    shelf.report      read    picked, refused and why, hours taken off the world queue
    shelf.plan        change  write the route plan again now (find_first plan; the daily redo does it every day)
"""
from __future__ import annotations


def install(ns) -> None:
    op, done, error, refused = ns.op, ns.done, ns.error, ns.refused

    @op("shelf.candidates", "read", "The unmade things a shelf model might be, a page at a time: each thing's words and "
        "size, and up to four shelf models with a picture (front and three-quarters; look with forge_pictures), its size "
        "after one even fit and its licence line. Things already picked, judged no fit, refused for that model, bodies "
        "and the game's own (\"own\": true) are left out.",
        {"page": "optional (1)", "per": "optional (10, at most 25)", "only": "optional: ids", "pictures": "optional: false skips drawing"})
    def _cands(c, inp):
        from ..threed import shelf_look
        only = inp.get("only")
        only = [str(x) for x in only] if isinstance(only, list) else ([str(only)] if only else None)
        return done(shelf_look.page(c.cfg, c.gid, int(inp.get("page") or 1), int(inp.get("per") or 10),
                                    inp.get("pictures") is not False, only), "shelf.pick takes a list")

    def _pick_dry(c, inp):
        from ..threed import shelf_look
        r = shelf_look.pick(c.cfg, c.gid, list(inp.get("items") or []), c.who or "a dry run", dry_run=True)
        return {"status": "dry_run", "would": r["message"], "files_written": 0, "plan": r}

    @op("shelf.pick", "change", "Many shelf picks at once. items: [{id, key, why}] picks that shelf model for the thing; "
        "[{id, key: \"none\", why}] refuses every candidate it was shown, for good (never offered again). Checked first: "
        "the licence allows a game we sell and its credit line is written, it is scaled evenly within the shelf's span, "
        "and the thing is not the game's own (a body, or \"own\": true). The queue then takes it from the shelf and runs "
        "the checks (level, up, size) before anything is delivered.",
        {"items": "required: [{id, key | \"none\", why}]"}, dry=_pick_dry, needs_who=True)
    def _pick(c, inp):
        from ..threed import shelf_look
        items = inp.get("items")
        if not isinstance(items, list) or not items:
            return error("invalid_input", "no items", "items: [{id, key, why}]")
        try:
            return done(shelf_look.pick(c.cfg, c.gid, items, c.who), "the world queue takes a picked thing from the shelf next")
        except ValueError as ex:
            return refused(str(ex))

    @op("shelf.report", "read", "The shelf so far: how many things picked, how many refused and why, and the hours of the "
        "world queue they take off; with the status line.")
    def _report(c, inp):
        from ..threed import shelf_look
        return done({**shelf_look.report(c.cfg, c.gid), "plan": shelf_look.plan_line(c.cfg, c.gid)})

    @op("shelf.plan", "change", "Write the route plan again now (find_first plan): every unmade thing matched against the "
        "shelf. The daily redo does it every day and a list taken in does it too. Nothing is queued or picked.",
        {}, needs_who=True)
    def _plan(c, inp):
        from ..threed import find_first, shelf_look
        r = find_first.plan(c.cfg, c.gid, who=c.who, log=lambda *a: None)
        return done({"counts": r.get("counts"), "line": shelf_look.plan_line(c.cfg, c.gid)["line"]})
