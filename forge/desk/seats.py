"""Seats at a game's desk, and the game's folder — stdlib only, so the desk's connector (venv_mcp) can import it.

A game's seats: <game_root>/desk/seats.json  {"seats": [{"id": "<lowercase id>", "name": "<shown name>"}]}
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SEAT_ID = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")


class DeskError(Exception):
    """A refusal, in words the caller can show."""


def game_root(game_id: str, forge_root: Path | None = None) -> Path | None:
    """The game's folder: FORGE_GAME_ROOTS, then local/suite.json game_roots, then games/<id>/forge.game.json game_root."""
    fr = Path(forge_root or ROOT)
    env = os.environ.get("FORGE_GAME_ROOTS")
    if env:
        try:
            v = json.loads(env).get(game_id)
            if v:
                return Path(v)
        except (ValueError, AttributeError):
            pass
    try:
        v = (json.loads((fr / "local" / "suite.json").read_text(encoding="utf-8")).get("game_roots") or {}).get(game_id)
        if v:
            return Path(v)
    except (OSError, ValueError):
        pass
    try:
        raw = json.loads((fr / "games" / game_id / "forge.game.json").read_text(encoding="utf-8-sig")).get("game_root")
    except (OSError, ValueError):
        return None
    if not raw:
        return None
    p = Path(str(raw))
    if not p.is_absolute() and not (len(str(raw)) > 1 and str(raw)[1] == ":"):
        p = fr / "games" / game_id / p
    return p


def default_game(forge_root: Path | None = None) -> str:
    fr = Path(forge_root or ROOT)
    try:
        import sys
        sys.path.insert(0, str(fr))
        from forge import config as cfgmod                       # stdlib only
        return cfgmod.default_game(cfgmod.load())
    except Exception:                                            # noqa: BLE001
        return ""


def desk_dir(root: Path) -> Path:
    return Path(root) / "desk"


def seats(root: Path) -> list[dict]:
    p = desk_dir(root) / "seats.json"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out = []
    for s in d.get("seats") or []:
        sid = str(s.get("id") or "")
        if SEAT_ID.match(sid):
            out.append({"id": sid, "name": str(s.get("name") or sid), "note": str(s.get("note") or "")})
    return out


def seat_ids(root: Path) -> list[str]:
    return [s["id"] for s in seats(root)]


def check_seat(root: Path, seat: str) -> str:
    seat = str(seat or "")
    if not SEAT_ID.match(seat):
        raise DeskError(f"not a seat id: {seat!r}")
    if seat not in seat_ids(root):
        raise DeskError(f"the game has no seat {seat!r} at its desk (desk/seats.json lists {seat_ids(root) or 'none'})")
    return seat


def seat_names(root: Path) -> set[str]:
    """Every name a seat goes by, lower-case: a seat may never sign a decision."""
    out = set()
    for s in seats(root):
        out.add(s["id"].lower())
        out.add(s["name"].lower())
    return out
