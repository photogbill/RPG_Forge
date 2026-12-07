"""Connector operations for a hand prop's grip and a body made turned (BUILD 131 Part 1, c and d). Loaded by
forge/mcpserver/ops.py with every ops_*.py beside it.

    hold.write       change  every hand prop with a model (or these ids): where it is held and which way it points,
                             written beside the model as <model>.hold.json, with hold.png to glance at
    body.facing      read    which way one body faces, read from its shoulders, feet and face
    body.turn_back   change  a body made facing its side (or its back), turned back by rule — the same body, not made
                             again; the queue uses it again for the skeleton and the checks
"""
from __future__ import annotations


def _ids(raw) -> list[str]:
    if isinstance(raw, (list, tuple)):
        return [str(x) for x in raw if str(x).strip()]
    return [x for x in str(raw or "").replace(",", " ").split() if x]


def install(ns) -> None:
    op, done, error, refused = ns.op, ns.done, ns.error, ns.refused

    @op("hold.write", "change", "Where each hand prop is held and which way it points (all hand props with a model, or ids), "
        "worked out from its shape: a gun by its barrel and grip, a tool by its handle and head. Written beside the model "
        "as <model>.hold.json and in its state, with hold.png (grip circled red, direction in blue). A prop over 2 m long "
        "is said not to be at its real size. An entry's own 'hold' wins.", {"ids": "optional: only these"})
    def _hold(c, inp):
        from ..threed import hold
        r = hold.write_many(c.cfg, c.gid, _ids(inp.get("ids")) or None)
        return done(r, "each hand prop's hold.png shows the grip and the direction")

    @op("body.facing", "read", "Which way one body faces, read from its own shape: shoulders wider than the chest is deep, "
        "toes and nose forward. Says when it is not sure.", {"id": "required"})
    def _facing(c, inp):
        from ..threed import body_turn, world
        from ..threed.meshio import Glb
        eid = str(inp.get("id") or "")
        if not eid:
            return error("invalid_input", "no id", "give the body's id")
        m = world.item_dir(c.cfg, c.gid, eid) / "models" / f"{eid}__trellis2__as_made.glb"
        m = m if m.exists() else m.with_name(f"{eid}__trellis2.glb")
        if not m.exists():
            return refused(f"{eid} has no body as made here")
        return done(body_turn.facing(body_turn._surface(Glb.load(m).mesh())), "body.turn_back {id} turns it back")

    @op("body.turn_back", "change", "A body made facing its side or its back, turned back by rule from its shoulders, feet "
        "and face — the same body, not made again. The queue uses it again: the skeleton and the checks only. Refuses "
        "when the rule is not sure.", {"id": "required"})
    def _turn(c, inp):
        from ..threed import body_turn, world
        eid = str(inp.get("id") or "")
        if not eid:
            return error("invalid_input", "no id", "give the body's id")
        try:
            r = body_turn.turn_back(c.cfg, c.gid, eid, c.who)
        except world.WorldError as ex:
            return refused(str(ex))
        return done(r, "the queue picks it up as wanted")
