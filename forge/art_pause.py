"""Pause the art so William can use the card, and carry on afterwards (BUILD 99 part 4).

    pause_art.bat            the thing in hand is finished first (a model takes up to about 15 minutes), then the card is free
    pause_art.bat now        the thing in hand is parked at once (ComfyUI interrupted; no try is spent; it is first next time)
    resume_art.bat           carries on where it left off (starts art_around_the_clock if it is not running)
    python -m forge.art_pause pause|resume|status [--game <id>] [now]

Pausing writes PAUSED (with who and when) beside the world queue's heartbeat and asks the queue to stop after the thing in
hand; art around the clock sees PAUSED and waits instead of stopping itself or starting anything; once the queue has
stopped, ComfyUI is asked to put its models away and free the card's memory. The heartbeat records "paused by William".
Closing the windows still works — this is just kinder to a half-made model. Nothing here names a game.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

WIN = sys.platform == "win32"


def _paths(cfg, gid):
    from .threed import world
    wd = world.world_dir(cfg, gid)
    wd.mkdir(parents=True, exist_ok=True)
    return world, wd


def pause(cfg, gid: str, now: bool = False, who: str = "William", wait_minutes: float = 25, say=print) -> dict:
    from .threed import comfyapi
    world, wd = _paths(cfg, gid)
    (wd / "PAUSED").write_text(f"{'now' if now else 'after the thing in hand'}\nby {who} at "
                               f"{datetime.now().isoformat(timespec='seconds')}\n", encoding="utf-8")
    world.ask_stop(cfg, gid, who=f"{who} (pause_art)")
    url = ((cfg or {}).get("comfy") or {}).get("url") or "http://127.0.0.1:8188"
    st = world.launcher_state(cfg, gid)
    if st.get("running"):
        say(f"Pausing: the world queue is on {st.get('item') or 'its next thing'} ({st.get('step')}).")
        if now:
            try:
                comfyapi.post(url, "/interrupt", {})
                say("ComfyUI was asked to stop the thing in hand now; it is parked and taken up first next time.")
            except Exception as ex:  # noqa: BLE001
                say(f"ComfyUI did not answer the interrupt ({ex}); the queue stops after the thing in hand.")
        else:
            say("It finishes the thing in hand first (up to about 15 minutes for a model), then stops.")
        t0 = time.time()
        while world.launcher_state(cfg, gid).get("running") and time.time() - t0 < wait_minutes * 60:
            time.sleep(5)
    freed = False
    try:
        if comfyapi.is_up(url, timeout=3):
            comfyapi.post(url, "/free", {"unload_models": True, "free_memory": True})
            freed = True
    except Exception:  # noqa: BLE001
        pass
    still = world.launcher_state(cfg, gid).get("running")
    msg = ("The art is paused" + (" and the card is free (ComfyUI put its models away)." if freed else ".") +
           (" The queue is still finishing its thing; it stops by itself." if still else "") +
           " Run resume_art.bat to carry on.")
    say(msg)
    return {"ok": True, "paused": True, "card_freed": freed, "queue_running": bool(still), "message": msg}


def resume(cfg, gid: str, who: str = "William", say=print, start_launcher: bool = True) -> dict:
    world, wd = _paths(cfg, gid)
    p = wd / "PAUSED"
    if p.exists():
        os.replace(p, p.with_name("PAUSED.done"))
    world._clear_stop(cfg, gid)
    hp = wd / "_around_the_clock.json"
    alive = False
    try:
        import json
        d = json.loads(hp.read_text(encoding="utf-8"))
        alive = d.get("step") != "stopped" and time.time() - float(d.get("beat") or 0) < 120
    except Exception:  # noqa: BLE001
        pass
    started = False
    if not alive and start_launcher and WIN:
        root = Path(__file__).resolve().parents[1]
        subprocess.Popen(f'cmd /c start "Art around the clock" "{root / "art_around_the_clock.bat"}"', cwd=str(root))
        started = True
    msg = ("Resumed: " + ("art around the clock is starting in its own window." if started else
                          "art around the clock carries on within half a minute.") +
           " The thing that was in hand is taken up first.")
    say(msg)
    return {"ok": True, "resumed": True, "launcher_started": started, "message": msg}


def status(cfg, gid: str) -> dict:
    world, wd = _paths(cfg, gid)
    p = wd / "PAUSED"
    st = world.launcher_state(cfg, gid)
    return {"paused": p.exists(), "how": p.read_text(encoding="utf-8").strip() if p.exists() else "",
            "queue_running": bool(st.get("running")), "last_stop": st.get("last_stop")}


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] not in ("pause", "resume", "status"):
        print(__doc__)
        return 2
    from . import config as cfgmod
    cfg = cfgmod.load()
    gid = argv[argv.index("--game") + 1] if "--game" in argv else cfgmod.default_game(cfg)
    if argv[0] == "pause":
        pause(cfg, gid, now="now" in argv[1:])
    elif argv[0] == "resume":
        resume(cfg, gid)
    else:
        import json
        print(json.dumps(status(cfg, gid), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
