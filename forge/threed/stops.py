"""BUILD 99 part 4 — knowing why the art stopped.

William, 2026-11-22 12:50: the 00:42–03:52 gap in the art "was me" — he closed it to play video games. Nothing was wrong,
but nothing in the log said so. So there is no watchdog (one would start the art again on top of his games); instead the
world queue's heartbeat (out/3d/world/<game>/_launcher.json) says why it stopped, and `status` shows the last stop and how
long the gap was:

  stopped_how  {"at", "how", "item"}   written as it goes: "ended", "ctrl+c", "stop asked by <who>", "paused by William",
                                       "put in waiting changes", "window closed" (Windows tells a console program its window
                                       is closing; it has a moment to write this), "crashed: <error>"
  last_stop    {"at", "how", "gap_minutes", "until"}   the stop before this run: what it wrote, or — when it wrote nothing
                                       (killed, the power, a window closed too fast) — "killed or closed without a word",
                                       from its last heartbeat; with how long nothing ran
  slept        [{"from", "to", "minutes"}]   heartbeat gaps with the process alive: the computer was asleep

`pause_art.bat` / `resume_art.bat` (forge/art_pause.py) write PAUSED: the queue stops after the thing in hand (or parks it
at once with "now", spending no try), ComfyUI puts its models away so the card is free, and the launcher waits instead of
stopping or starting anything. Nothing here names a game.
"""
from __future__ import annotations

import sys
import time
from datetime import datetime
from pathlib import Path

WIN = sys.platform == "win32"
_HANDLERS: list = []                      # kept alive: Windows calls them from its own thread


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def record(how: str, item=None) -> dict:
    return {"at": _now(), "how": str(how), **({"item": item} if item else {})}


def _ts(s) -> float | None:
    try:
        return datetime.fromisoformat(str(s)).timestamp()
    except (TypeError, ValueError):
        return None


def read_previous(path: Path, d: dict | None) -> dict | None:
    """The last stop, from the heartbeat the previous run left (read as this run starts)."""
    if not d:
        return None
    if d.get("stopped_how"):
        sh = dict(d["stopped_how"])
        at = _ts(sh.get("at")) or float(d.get("beat") or 0)
    else:
        at = float(d.get("beat") or 0)
        sh = {"at": datetime.fromtimestamp(at).isoformat(timespec="seconds") if at else None,
              "how": "killed or closed without a word (its last heartbeat)", "item": d.get("item")}
    gap = (time.time() - at) / 60 if at else None
    return {**sh, "gap_minutes": round(gap) if gap is not None else None, "until": _now()}


def slept(prev, last: float, now: float) -> list:
    out = list(prev or [])[-9:]
    out.append({"from": datetime.fromtimestamp(last).isoformat(timespec="seconds"),
                "to": datetime.fromtimestamp(now).isoformat(timespec="seconds"), "minutes": round((now - last) / 60)})
    return out


def last_stop(d: dict, alive: bool) -> dict | None:
    """For status: while it runs, the stop before this run (and its gap); while stopped, this stop and the gap so far."""
    if alive:
        return d.get("last_stop")
    sh = d.get("stopped_how")
    if sh:
        at = _ts(sh.get("at"))
        return {**sh, "gap_minutes": round((time.time() - at) / 60) if at else None, "until": "still stopped"}
    at = float(d.get("beat") or 0)
    if not at:
        return None
    return {"at": datetime.fromtimestamp(at).isoformat(timespec="seconds"),
            "how": "killed or closed without a word (its last heartbeat)", "gap_minutes": round((time.time() - at) / 60),
            "until": "still stopped"}


def asked_how(wd: Path) -> str:
    """Why a Stop was asked: a pause for William, a put-in of waiting changes, or someone's Stop (with who, from STOP)."""
    if (Path(wd) / "PAUSED").exists():
        return "paused by William"
    if (Path(wd) / "PUT_IN").exists():
        return "put in waiting changes"
    try:
        said = (Path(wd) / "STOP").read_text(encoding="utf-8").strip()
    except OSError:
        said = ""
    return "stop " + said if said else "stop asked"


def parked(wd: Path, error) -> bool:
    """A failure that is only the art being paused at once (pause_art.bat now interrupts ComfyUI): no try is spent."""
    p = Path(wd) / "PAUSED"
    if not p.exists():
        return False
    try:
        now_asked = "now" in p.read_text(encoding="utf-8").split("\n", 1)[0].lower()
    except OSError:
        now_asked = False
    t = str(error or "").lower()
    return now_asked and ("interrupt" in t or "no answer after" in t or "cancel" in t)


def on_window_close(fn) -> bool:
    """Windows: call fn() when the console window is closed (or the user logs off / shuts down). True if set."""
    if not WIN:
        return False
    try:
        import ctypes
        from ctypes import wintypes

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)
        def handler(event):                 # 2 close, 5 logoff, 6 shutdown
            if event in (2, 5, 6):
                try:
                    fn()
                except Exception:  # noqa: BLE001
                    pass
            return False                    # let Windows go on closing
        _HANDLERS.append(handler)
        return bool(ctypes.windll.kernel32.SetConsoleCtrlHandler(handler, True))
    except Exception:  # noqa: BLE001
        return False
