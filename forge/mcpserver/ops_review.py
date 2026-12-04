"""Connector operations for review by the sheet (BUILD 131 Part 3). Loaded with every ops_*.py.

    approvals.sheet     read    a page (review | world) as numbered contact sheets, 24 a sheet, each thing's id and flags
    approvals.safe      read    the owner's "safe to approve unseen" setting, and which things on the page it covers
    approvals.safe_set  change  switch it — only the person the approvals are for (never an assistant)

Approving is still approvals.all, now with `except`: look at the sheets, name the few that are wrong, approve the rest.
"""
from __future__ import annotations


def install(ns) -> None:
    op, done, error, refused = ns.op, ns.done, ns.error, ns.refused

    @op("approvals.sheet", "read", "A page as contact sheets (24 a sheet): each thing numbered, its check picture, its id and "
        "its measured flags (colour, level, size, mended, put right, licence; red is worth a glance). Then approvals.all "
        "{page, except: [ids]} approves the rest in one call.", {"page": "optional: review (default) | world"})
    def _sheet(c, inp):
        from ..suite import reviewsheet
        page = str(inp.get("page") or "review")
        if page not in ("review", "world"):
            return error("invalid_input", "page is review or world")
        r = reviewsheet.sheets(c.cfg, c.gid, page)
        return done({**r, "sheets": [c.rel(__import__("pathlib").Path(f)) for f in r["sheets"]]},
                    "approvals.all {page, except: [the ids that are wrong]}")

    @op("approvals.safe", "read", "The owner's 'safe to approve unseen' setting (off unless he switched it on) and the "
        "classes it covers.", {})
    def _safe(c, inp):
        from ..suite import reviewsheet
        return done(reviewsheet.safe_setting(c.cfg, c.gid))

    def _safe_dry(c, inp):
        return {"status": "dry_run", "would": f"switch 'safe to approve unseen' {'on' if inp.get('on') else 'off'}",
                "files_written": 0}

    @op("approvals.safe_set", "change", "Switch 'safe to approve unseen' on or off for classes of thing (default: small "
        "props that pass every measured check with nothing put right). Only the person the approvals are for may.",
        {"on": "required: true | false", "classes": "optional: tiers, e.g. ['small_prop']"}, dry=_safe_dry)
    def _safe_set(c, inp):
        from ..suite import approve_all, reviewsheet
        try:
            return done(reviewsheet.set_safe(c.cfg, c.gid, bool(inp.get("on")), c.who, inp.get("classes")))
        except approve_all.ApproveRefused as ex:
            return refused(str(ex), "Settings -> Approvals")
