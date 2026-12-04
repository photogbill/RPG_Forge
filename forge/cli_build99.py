"""BUILD 99's commands (2026-11-23): trees by species with a gate, the hybrid lane, William's measured textures.

    python -m forge trees list|sheet <species>|mark <species> --who "<name>" [--game <id>]
    python -m forge world-again make-again|to-hybrid|hold|unhold <id> [<id> …] [--game <id>] [--who "<name>"]
    python -m forge world-again supersede <id> <by-id>
    python -m forge scans-studio <folder> [--who "<name>"]        shelve the Studio's surfaces and leaf sets under a folder
    python -m forge art pause [now]|resume|status                  (pause_art.bat / resume_art.bat)
"""
from __future__ import annotations

import json
import os
from pathlib import Path


def _opt(rest, flag, default=None):
    return rest[rest.index(flag) + 1] if flag in rest and rest.index(flag) + 1 < len(rest) else default


def _gid(cfg, rest):
    from . import config as cfgmod
    return _opt(rest, "--game") or cfgmod.default_game(cfg)


def _plain(rest):
    out, skip = [], False
    for a in rest:
        if skip:
            skip = False
            continue
        if a in ("--game", "--who"):
            skip = True
            continue
        out.append(a)
    return out


def cmd_trees(cfg, rest) -> int:
    from .threed import trees
    args = [*rest]
    if "--game" not in args:
        args += ["--game", _gid(cfg, rest)]
    return trees.main(args)


def cmd_world_again(cfg, rest) -> int:
    from .threed import world
    gid = _gid(cfg, rest)
    who = _opt(rest, "--who") or os.environ.get("FORGE_IDENTITY") or "the forge"
    args = _plain(rest)
    if not args or args[0] not in ("make-again", "to-hybrid", "hold", "unhold", "supersede"):
        print(__doc__)
        return 2
    ids = args[1:]
    if args[0] in ("hold", "unhold"):
        for eid in ids:
            world.set_fields(cfg, gid, eid, {"hold": args[0] == "hold"})
            print(f"{eid}: {'held' if args[0] == 'hold' else 'off hold'}")
        return 0
    if args[0] == "supersede":                           # supersede <id> <by>
        print(json.dumps(world.supersede(cfg, gid, ids[0], ids[1], who), indent=1))
        return 0
    if args[0] == "to-hybrid":
        print(json.dumps(world.to_hybrid(cfg, gid, ids, who), indent=1))
        return 0
    n = 0
    for eid in ids:
        r = world.make_again(cfg, gid, eid, who)
        print(r.get("message"))
        n += bool(r.get("ok"))
    return 0 if n == len(ids) else 1


def cmd_scans_studio(cfg, rest) -> int:
    from . import scans
    args = _plain(rest)
    if not args:
        print(__doc__)
        return 2
    who = _opt(rest, "--who") or os.environ.get("FORGE_IDENTITY") or "William"
    r = scans.shelve_studio(Path(args[0]), cfg, who)
    print(json.dumps(r, indent=1))
    return 0 if r and not any(x.get("error") for x in r) else 1


def cmd_art(cfg, rest) -> int:
    from . import art_pause
    return art_pause.main(rest)


COMMANDS = {"trees": cmd_trees, "world-again": cmd_world_again, "scans-studio": cmd_scans_studio, "art": cmd_art}
