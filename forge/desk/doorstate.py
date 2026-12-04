"""Is the desk's internet door open? (BUILD 112 Part 3) Stdlib only, so the suite can show it without the MCP library.

local/desk_door/state.json is written by forge/deskserver/door.py with a heartbeat every 10 s. The door counts as open
only while that heartbeat is fresh, so a closed window or a restart reads as shut. The secret address is never shown.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from .seats import ROOT

DOOR = ROOT / "local" / "desk_door"
STALE_S = 35


def state(door: Path | None = None) -> dict:
    d = Path(door or DOOR)
    try:
        s = json.loads((d / "state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"open": False, "why": "never opened"}
    age = time.time() - float(s.get("beat") or 0)
    s["beat_age_s"] = round(age)
    was = bool(s.get("open"))
    s["open"] = was and age < STALE_S
    if was and not s["open"]:
        s["why"] = "its window was closed or the PC restarted"
    s.pop("address", None)
    return s
