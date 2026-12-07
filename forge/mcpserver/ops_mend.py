"""Connector operations for mending before anyone looks (BUILD 131 Part 1). Loaded by forge/mcpserver/ops.py with every
ops_*.py beside it. Everything goes through forge/threed/mend.py.

    mend.sort      read    what each held thing is really waiting for (crumbs, a loose part, its size, its species look,
                           graphics memory, which way is up, colours, other)
    mend.loose     change  mend the held things with loose pieces: crumbs off, near pieces closed on, every check again;
                           what passes goes to Review marked "mended: ..." with a before and after picture
    mend.up        read    the forge's proposal for which way is up, with its picture and why
    mend.up_accept change  the one press: turned as proposed, checked again, on to Review if nothing else holds it
"""
from __future__ import annotations


def _ids(raw) -> list[str]:
    if isinstance(raw, (list, tuple)):
        return [str(x) for x in raw if str(x).strip()]
    return [x for x in str(raw or "").replace(",", " ").split() if x]


def install(ns) -> None:
    op, done, error, refused = ns.op, ns.done, ns.error, ns.refused

    @op("mend.sort", "read", "What each held thing on the world list is really waiting for: crumbs mend can take off, a "
        "bigger loose piece, its size against its words, its species look (a tree: not a fault), graphics memory, which "
        "way is up, colours, other. Read from disk; nothing is measured again.", {})
    def _sort(c, inp):
        from ..threed import mend
        r = mend.sort_held(c.cfg, c.gid)
        return done(r, "mend.loose {} mends the crumbs and the near pieces; mend.up {id} proposes which way is up")

    def _loose_dry(c, inp):
        from ..threed import mend
        r = mend.mend(c.cfg, c.gid, _ids(inp.get("ids")) or None, c.who or "dry run", dry_run=True)
        return {"status": "dry_run", "would": r["message"], "things": r["done"], "left": r["left"], "files_written": 0}

    @op("mend.loose", "change", "Mend the held things whose fault is loose pieces (all of them, or ids): a crumb in the air "
        "(under 1% of the surface, all of them under 3%) is taken off, a piece within 4% of the model's size is closed "
        "onto the body, a real part is never touched. Every check runs again; what passes goes to Art -> Review & approve "
        "marked 'mended: ...' with a before and after picture, and the model as made is kept. Never a body, never "
        "anything edited by hand. Uses Blender for the final placing, as the queue does.",
        {"ids": "optional: only these"}, dry=_loose_dry)
    def _loose(c, inp):
        from ..threed import mend, world
        try:
            r = mend.mend(c.cfg, c.gid, _ids(inp.get("ids")) or None, c.who)
        except world.WorldError as ex:
            return refused(str(ex))
        return done(r, "Art -> Review & approve shows each one marked 'mended'")

    @op("mend.up", "read", "The forge's proposal for which way is up for one held thing: each turn matched against its "
        "picture's outline from the picture's own view, the closest winning; near-ties (and things with no picture) by "
        "rule (centre of mass over its support, the widest support, level by its own walls). Drawn turned that way, "
        "with every candidate's numbers.", {"id": "required"})
    def _up(c, inp):
        from ..threed import mend, world
        eid = str(inp.get("id") or "")
        if not eid:
            return error("invalid_input", "no id", "mend.sort lists the ones that need which way is up")
        try:
            return done(mend.propose_up(c.cfg, c.gid, eid), "mend.up_accept {id} is the one press")
        except world.WorldError as ex:
            return refused(str(ex))

    @op("mend.up_accept", "change", "Accept the forge's proposal for which way is up (mend.up first): turned that way, "
        "every other check run again, and on to Review & approve if nothing else holds it.", {"id": "required"})
    def _up_accept(c, inp):
        from ..threed import mend, world
        eid = str(inp.get("id") or "")
        if not eid:
            return error("invalid_input", "no id")
        try:
            return done(mend.accept_up(c.cfg, c.gid, eid, c.who))
        except world.WorldError as ex:
            return refused(str(ex))
