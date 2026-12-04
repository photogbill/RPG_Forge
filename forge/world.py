"""`python -m forge.world polish [--game <id>]` — the polish list (BUILD 108 Part 5). The world queue itself is
forge/threed/world.py; this is only the short command the build named."""
from __future__ import annotations

import sys


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    if a and a[0] == "polish":
        from .threed import polish
        return polish.main(["write"] + a[1:])
    print(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main())
