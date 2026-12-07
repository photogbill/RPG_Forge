"""The game's look pictures of a place, taken by a process of their own (BUILD 135 Part 4).

The forge's connector answers each call in a process that ends with the answer, so a picture run started in a thread
of that process died with it after the first picture. `places3d.take_pictures` writes the run here as a small job file
and starts this module on its own; it takes the pictures one after another and writes how each went beside them.

    python -m forge.suite.stills_run <job.json>
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path


STALE_S = 900          # a queue lock not touched for this long belongs to a run that died


def _take_turn(lock: Path, wait_s: float = 5.0, give_up_s: float = 4 * 3600) -> bool:
    """One picture run on the graphics card at a time: wait for the game's queue lock, then hold it."""
    import os
    t0 = time.time()
    while time.time() - t0 < give_up_s:
        try:
            fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            return True
        except FileExistsError:
            try:
                if time.time() - lock.stat().st_mtime > STALE_S:
                    lock.unlink()
                    continue
            except OSError:
                pass
            time.sleep(wait_s)
        except OSError:
            return False          # no lock to be had here: take the pictures anyway
    return False


def run_job(job_path: Path, runner=subprocess.run, queue: bool = True) -> dict:
    job = json.loads(Path(job_path).read_text(encoding="utf-8"))
    dest = Path(job["dest"])
    lock = dest.parent / "_stills_queue.lock"
    held = False
    if queue:
        try:
            (dest / job.get("status", "_stills_status.json")).write_text(json.dumps(
                {"place": job.get("place"), "waiting": True, "left": len(job["cmds"]),
                 "looks": [lk for lk, _ in job["cmds"]]}), encoding="utf-8")
        except OSError:
            pass
        held = _take_turn(lock)
    try:
        return _run(job, dest, runner, lock if held else None)
    finally:
        if held:
            try:
                lock.unlink()
            except OSError:
                pass


def _run(job: dict, dest: Path, runner, lock) -> dict:
    status = dest / job.get("status", "_stills_status.json")
    state = {"place": job.get("place"), "started": time.strftime("%Y-%m-%d %H:%M:%S"), "left": len(job["cmds"]),
             "looks": [lk for lk, _ in job["cmds"]], "done": [], "failed": [], "pid": None}
    try:
        import os
        state["pid"] = os.getpid()
    except Exception:  # noqa: BLE001
        pass

    def save():
        try:
            status.write_text(json.dumps(state, indent=1), encoding="utf-8")
        except OSError:
            pass

    save()
    for lk, cmd in job["cmds"]:
        png = dest / f"look_{lk}.png"
        before = png.stat().st_mtime if png.exists() else 0.0
        why = ""
        try:
            r = runner(cmd, cwd=job.get("cwd") or None, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       stdin=subprocess.DEVNULL, timeout=int(job.get("timeout", 600)))
            ok = png.exists() and png.stat().st_mtime > before
            if not ok:
                why = f"the game ended (exit {getattr(r, 'returncode', '?')}) without a new picture"
        except subprocess.TimeoutExpired:
            ok, why = png.exists() and png.stat().st_mtime > before, f"the game ran past {job.get('timeout', 600)} s and was closed"
        except Exception as e:  # noqa: BLE001 — one look failing doesn't stop the rest
            ok, why = False, str(e)
        if ok:
            state["done"].append(lk)
        else:
            state["failed"].append({"look": lk, "why": why})
        state["left"] -= 1
        save()
        if lock is not None:
            try:
                lock.touch()
            except OSError:
                pass
    state["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    save()
    return state


def main(argv: list | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        print(__doc__)
        return 2
    st = run_job(Path(argv[0]))
    return 0 if not st["failed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
