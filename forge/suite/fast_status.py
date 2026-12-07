"""Status in seconds, and an honest clock (BUILD 131 Part 6).

Measured 2026-12-03: asking for status took 68 to 111 seconds, 37 to 102 of them counting approvals and 28 reading the
world list again. Neither changes unless an item's state, a try in Review, the world list's files or an approval changes,
so they are kept with a fingerprint of exactly those (a directory scan: names, sizes and times, no file opened) and worked
out again only when it differs.

  cached(cfg, gid, key, compute)    a part of the status, recomputed only when the fingerprint changes
  engine_line(running, answering)   "running" only while its engine answers; otherwise waiting for the engine, said so
  stop_line(last_stop, running)     who or what stopped the world queue, in plain words, and the one file to double-click
  playable(cfg, gid, adp)           minutes playable from the title in real art with no stand-in: the game's adapter
                                    gives its places in story order with whether each (and all on it) is real, and minutes
                                    where it knows them; a place without minutes counts as `minutes_per_place` (said so)

Nothing here names a game.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from datetime import datetime
from pathlib import Path

from ..log import get

log = get("fast_status")
MINUTES_PER_PLACE = 5.0


def _root(cfg) -> Path:
    from ..threed import world
    return world.root_of(cfg)


def fingerprint(paths: list[Path]) -> str:
    """Names, sizes and modification times of every file under these folders (one level of sub-folders), hashed.
    Reads no file."""
    h = hashlib.sha1()
    n = 0
    for p in paths:
        p = Path(p)
        if p.is_file():
            st = p.stat()
            h.update(f"{p.name}|{st.st_size}|{st.st_mtime_ns};".encode())
            n += 1
            continue
        if not p.is_dir():
            continue
        stack = [(p, 0)]
        while stack:
            d, depth = stack.pop()
            try:
                with os.scandir(d) as it:
                    for e in sorted(it, key=lambda x: x.name):
                        if e.is_dir(follow_symlinks=False):
                            if depth < 1:
                                stack.append((Path(e.path), depth + 1))
                            continue
                        st = e.stat(follow_symlinks=False)
                        h.update(f"{e.name}|{st.st_size}|{st.st_mtime_ns};".encode())
                        n += 1
            except OSError:
                continue
    return f"{n}:{h.hexdigest()[:16]}"


def watched(cfg, gid: str) -> list[Path]:
    from ..threed import world
    from . import approve_all, threed
    # the world list's folder holds the states (_state, one level down), so it is scanned once, not twice
    return [world.list_dir(cfg, gid), threed.tdir(cfg, gid) / "tries", approve_all._log_path(cfg, gid)]


def _cache_file(cfg, gid: str, key: str) -> Path:
    d = _root(cfg) / "out" / "status_cache" / gid
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{key}.json"


def cached(cfg, gid: str, key: str, compute, fp: str | None = None) -> tuple[object, dict]:
    """(value, {"cached": bool, "seconds": …, "fingerprint_seconds": …})."""
    t0 = time.time()
    fp = fp or fingerprint(watched(cfg, gid))
    t1 = time.time()
    f = _cache_file(cfg, gid, key)
    try:
        hit = json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
    except (OSError, ValueError):
        hit = None
    if hit and hit.get("fp") == fp:
        return hit["value"], {"cached": True, "fingerprint_seconds": round(t1 - t0, 2), "at": hit.get("at")}
    v = compute()
    try:
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps({"fp": fp, "at": datetime.now().isoformat(timespec="seconds"), "value": v},
                                  default=str), encoding="utf-8")
        tmp.replace(f)
    except OSError as ex:
        log.warning("status cache %s not written (%s)", key, ex)
    return v, {"cached": False, "fingerprint_seconds": round(t1 - t0, 2), "seconds": round(time.time() - t1, 2)}


def engine_line(running: int, answering: bool) -> dict:
    """A picture job is running only while its engine answers."""
    if not running:
        return {"running": 0, "waiting_for_engine": 0, "line": ""}
    if answering:
        return {"running": running, "waiting_for_engine": 0, "line": f"{running} picture job(s) running."}
    return {"running": 0, "waiting_for_engine": running,
            "line": f"{running} picture job(s) waiting for the engine — ComfyUI is not answering, so nothing is being made. "
                    "art_around_the_clock.bat starts it (or run_worker.bat)."}


HOW = {"window closed": "the window was closed by the person", "stopped": "it was asked to stop",
       "finished": "it finished everything in its list", "crashed": "it stopped with an error",
       "paused": "it was paused for a change to be put in"}


def stop_line(ls: dict) -> str:
    """Who or what stopped the world queue, in plain words — a stop by the person is not a fault — and what to double-click."""
    if ls.get("running"):
        return ""
    st = ls.get("last_stop") or {}
    how = str(st.get("how") or ls.get("step") or "stopped")
    at = str(st.get("at") or ls.get("stopped") or "")[11:16]
    words = HOW.get(how, how)
    fault = how in ("crashed",)
    gap = st.get("gap_minutes")
    return (f"The world queue is stopped{' since ' + at if at else ''}: {words}"
            + ("" if fault else " (not a fault)") + (f", {int(gap)} minutes ago" if gap else "")
            + ". To start it: double-click make_what_we_need.bat (or art_around_the_clock.bat to keep it going).")


def playable(cfg, gid: str, adp=None) -> dict:
    """{"minutes", "places", "of", "stops_at", "why", "estimated", "line"} — 0 when the game's adapter can't say."""
    from . import games
    try:
        adp = adp or games.adapter(cfg, gid)
    except Exception:  # noqa: BLE001
        adp = None
    f = getattr(adp, "playable_places", None)
    if not callable(f):
        return {"minutes": None, "line": "Playable minutes: this game's adapter doesn't say yet (playable_places)."}
    try:
        places, since = f()
    except Exception as ex:  # noqa: BLE001
        return {"minutes": None, "line": f"Playable minutes: could not be read ({ex})."}
    # BUILD 138 Part 2: a place may say how long it plays ("minutes", with "how": measured | estimated by the game's own
    # rule); a place that says nothing is counted at MINUTES_PER_PLACE ("defaulted").
    mins, n, est, meas, gest = 0.0, 0, 0, 0, 0
    meas_min = 0.0
    stop = None
    for p in sorted(places, key=lambda x: float(x.get("order") or 0)):
        if not p.get("real"):
            stop = p
            break
        m = p.get("minutes")
        if m is None:
            m, est = MINUTES_PER_PLACE, est + 1
        elif p.get("how") == "measured":
            meas, meas_min = meas + 1, meas_min + float(m)
        else:
            gest += 1
        mins += float(m)
        n += 1
    name = (f"{stop.get('name')} (`{stop['id']}`)" if stop and stop.get("name") and stop.get("name") != stop["id"] else (stop["id"] if stop else ""))
    why = (f"stops at {name}: " + "; ".join(stop.get("why") or ["not real yet"])[:200]) if stop else "every place is real"
    how = []
    if meas:
        how.append(f"{meas_min:.0f} minutes measured in {meas}")
    if gest:
        how.append(f"{gest} estimated by the game's rule")
    if est:
        how.append(f"{est} counted at {MINUTES_PER_PLACE:.0f} minutes each until the game says how long they play")
    line = (f"Playable: {mins:.0f} minutes from the title in real art ({n} of {len(places)} places"
            + (("; " + ", ".join(how)) if how else "")
            + f") — {why}." + (f" (from the game's ledger of {since})" if since else ""))
    # BUILD 138 Part 3: the board — what stops the minutes, the next ten stops, if the game's adapter keeps one
    board = []
    fb = getattr(adp, "playable_board", None)
    if callable(fb):
        try:
            board = list(fb() or [])[:10]
        except Exception:  # noqa: BLE001
            board = []
    return {"minutes": round(mins), "places": n, "of": len(places), "stops_at": stop["id"] if stop else None,
            "board": board,
            "why": stop.get("why") if stop else [], "estimated": est, "measured": meas, "game_estimated": gest,
            "measured_minutes": round(meas_min, 1), "since": since, "line": line}
