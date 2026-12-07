"""Connector operations for a body's face (BUILD 142 Part 1). Loaded by forge/mcpserver/ops.py with every ops_*.py beside it.

    body.face_measure       read    how much texture the front of a body's head has against its picture's face (Part 1a)
    body.face_from_picture  change  the picture's face put back on the body's texture -> a new try in Review & approve
"""
from __future__ import annotations


def install(ns) -> None:
    op, done, error, refused = ns.op, ns.done, ns.error, ns.refused

    def _plan(c, eid):
        from ..threed import face_try
        return face_try.plan(c.cfg, c.gid, eid)

    @op("body.face_measure", "read", "How many texture texels cover a body's face against how many pixels the face has in "
        "its picture (the picture lined up with the model, refined on the head). Says which way the face would be painted: "
        "into the body's own texture, or onto a head colour map of its own. Changes nothing.", {"id": "required"})
    def _measure(c, inp):
        from ..threed import face_try
        eid = str(inp.get("id") or "")
        if not eid:
            return error("invalid_input", "no id", "give the body's id")
        try:
            return done(_plan(c, eid), "body.face_from_picture {id} paints it")
        except face_try.FaceRefused as ex:
            return refused(str(ex))

    def _dry(c, inp):
        from ..threed import face_try
        eid = str(inp.get("id") or "")
        try:
            r = face_try.run(c.cfg, c.gid, eid, c.who or "a dry run", dry_run=True)
        except face_try.FaceRefused as ex:
            return {"status": "refused", "message": str(ex), "files_written": 0}
        return {"status": "dry_run", "would": r.get("would") or r.get("line"), "files_written": 0, "plan": r}

    @op("body.face_from_picture", "change", "A body's face put back from the front picture it was made from: the picture "
        "is lined up with the model (held, nothing changed, when the head outlines overlap too little), projected onto the "
        "front of the head weighted by how squarely the surface faces the camera and feathered to nothing by 60 degrees "
        "off, never onto hair the picture does not show there; the old texture's colour is matched to the patch at the "
        "seam. Painted into the body's own texture when it has room for the face, else onto a head colour map of its own "
        "(a second material; positions, normals and skin weights untouched). A copy of every form of the body takes it; "
        "the geometry checks must answer as before. The result is a new try waiting in Review & approve beside the old "
        "one, signed 'face from its picture, by <who>', with a before-and-after sheet. Processor only, no card. Refused "
        "when which way the body faces is not sure.", {"id": "required"}, dry=_dry, needs_who=True)
    def _paint(c, inp):
        from ..threed import face_try
        eid = str(inp.get("id") or "")
        if not eid:
            return error("invalid_input", "no id", "give the body's id")
        try:
            r = face_try.run(c.cfg, c.gid, eid, c.who)
        except face_try.FaceRefused as ex:
            return refused(str(ex))
        return done(r, "look at the sheet with forge_pictures; the new try waits in Art -> Review & approve")
