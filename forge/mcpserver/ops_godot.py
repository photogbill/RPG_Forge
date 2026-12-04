"""Connector operations for a game's Godot project (BUILD 118, Claude Opus, forge chat, 2026-11-28).

    godot.import          change  bring the game's Godot project up to date with its files (new models, pictures, sounds
                                  are imported); in the background, one at a time; through forge/godotops.py, as
                                  godot_import.bat does.
    godot.import_status   read    one import run (or the last 20): running or done, its exit, errors, how long.

The one rule of ops.py holds: every change goes through a forge function the person's own .bat uses.
"""
from __future__ import annotations


def install(ns) -> None:
    op, done, error, refused = ns.op, ns.done, ns.error, ns.refused

    def _dry(c, inp):
        from .. import godotops
        try:
            cmd = godotops.command(c.cfg, c.gid)
        except godotops.GodotError as ex:
            return error("refused", str(ex), "the game's adapter needs an import_command")
        return {"status": "dry_run", "would": "run " + " ".join(cmd), "files_written": 0}

    @op("godot.import", "change", "Bring the open game's Godot project up to date with its files: every new or changed model, "
        "picture and sound is imported, so the game can load it (until then a new model is a grey stand-in). Runs Godot "
        "headless on this computer in the background (a minute or more on a big project); one at a time. wait: true answers "
        "when it is done.", {"wait": "optional: true waits for it (up to 30 minutes)"}, dry=_dry)
    def _import(c, inp):
        from .. import godotops
        try:
            r = godotops.start(c.cfg, c.gid, c.who, wait=bool(inp.get("wait")))
        except godotops.GodotError as ex:
            return error("refused", str(ex), "the game's adapter needs an import_command")
        if r.get("folder"):
            r["folder"] = c.rel(r["folder"])
        return done(r, "godot.import_status with this id")

    @op("godot.import_status", "read", "One Godot import run (or the last 20): running or done, Godot's exit code, the error "
        "lines it printed, how long it took.", {"id": "optional: the run id"})
    def _status(c, inp):
        from .. import godotops
        try:
            return done(godotops.status(c.cfg, str(inp.get("id") or "")))
        except godotops.GodotError as ex:
            return error("not_found", str(ex), "godot.import_status with no id lists the runs")
