"""BUILD 103 — props from the shelf (forge/threed/shelf_match.py), as forge commands:

    python -m forge shelf candidates --game <id> [--ids a,b] [--json out.json]
    python -m forge shelf sheet --game <id> --candidates out.json --out sheet.png
    python -m forge shelf picks --game <id>
    python -m forge shelf release --game <id> --who "<name>"
    python -m forge shelf pack <model.gltf> <out.glb>
"""
from __future__ import annotations


def cmd_shelf(cfg, rest) -> int:
    from .threed import shelf_match
    args = list(rest)
    if args and args[0] in ("candidates", "sheet", "picks", "release") and "--game" not in args:
        from . import config as cfgmod
        args += ["--game", cfgmod.default_game(cfg)]
    return shelf_match.main(args)


COMMANDS = {"shelf": cmd_shelf}
