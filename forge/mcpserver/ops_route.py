"""Connector operations for the right route for each thing (BUILD 131 Part 2). Loaded with every ops_*.py.

    route.preview   read    what the routing says for the world list: flat, lettered, glass or the card, and why
    route.remake    change  held or failed things whose route is now by rule, put back in line (Make again)
    words.sheet     read    the "needs better words" list as contact sheets, each with its last picture, reason and words
"""
from __future__ import annotations


def _ids(raw) -> list[str]:
    if isinstance(raw, (list, tuple)):
        return [str(x) for x in raw if str(x).strip()]
    return [x for x in str(raw or "").replace(",", " ").split() if x]


def install(ns) -> None:
    op, done, refused = ns.op, ns.done, ns.refused

    @op("route.preview", "read", "What the routing says for every thing on the world list: flat (a panel carrying its "
        "picture), lettered (lettered by the forge), glass (a glass case built by rule) or the card, with the reason. Nothing "
        "glass, lettered or flat reaches the graphics card; an entry's own \"route\" overrules the guess.", {})
    def _preview(c, inp):
        from ..threed import route, world
        items = world.load(c.cfg, c.gid)[0]
        r = route.preview(items)
        return done(r, "route.remake puts held or failed ones back in line by their new route")

    def _remake_dry(c, inp):
        from ..threed import rewrite
        r = rewrite.reroute(c.cfg, c.gid, _ids(inp.get("ids")) or None, c.who or "dry run", dry_run=True)
        return {"status": "dry_run", "would": r["message"], "things": r["moved"], "left": r["left"], "files_written": 0}

    @op("route.remake", "change", "Held or failed things whose route is now flat, lettered or glass are put back in line "
        "(Make again: the old folder is kept, renamed) to be built by rule. All of them, or ids.", {"ids": "optional"},
        dry=_remake_dry)
    def _remake(c, inp):
        from ..threed import rewrite, world
        try:
            return done(rewrite.reroute(c.cfg, c.gid, _ids(inp.get("ids")) or None, c.who))
        except world.WorldError as ex:
            return refused(str(ex))

    @op("words.sheet", "read", "The daily redo's 'needs better words' list as contact sheets (12 a sheet): each thing still "
        "waiting with its last picture, why it keeps missing and its words now, so they can be rewritten in one sitting. "
        "Things since made or released are left off and counted.", {})
    def _sheet(c, inp):
        from ..threed import rewrite
        return done(rewrite.words_sheet(c.cfg, c.gid), "change the words on the world list, then Make again")
