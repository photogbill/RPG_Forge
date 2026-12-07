"""The art queue is never left waiting on nobody (BUILD 142 Part 4).

    alive(cfg)                     is a pictures worker running on this PC? True / False / None (can't tell)
    waiting_line(cfg)              "17 jobs waiting and no art worker is running — double-click run_worker_pictures.bat"
    orphans(jobs_dir, ...)         jobs marked running whose worker (recorded in the job when it was claimed) is gone
    put_back(jobs_dir, ...)        each such job back in line once, said in the log; the second time it is failed in words
    code_mark(root) / changed(...) which of the forge's code a worker holds, and what changed on disk since it loaded it

Art around the clock keeps a pictures worker running beside the world queue (forge/around_the_clock.py); status says it
when jobs wait and nothing works them; a worker says at its start which code it holds and, between jobs, when code it
does not reload has changed (forge/queue.py). Nothing here names a game.
"""
from __future__ import annotations

import hashlib
import json
import os
import socket
import time
from datetime import datetime
from pathlib import Path

from .log import get

log = get("queue")

BAT = "run_worker_pictures.bat"
GONE_REASON = "its worker stopped while making it, and it had already been put back in line once"
# what a running worker reloads before each claim (forge/jobs/__init__.get_handlers(reload=True)): a change anywhere else
# needs the worker's window closed and opened again
RELOADED = ("forge/jobs/", "forge/engines/sdxl_graph.py", "forge/engines/flux1_graph.py", "forge/engines/flux2_graph.py",
            "forge/engines/graph_ops.py", "forge/engines/comfy.py", "forge/ops/edges.py", "forge/ops/lighting.py",
            "forge/ops/depth.py", "forge/ops/layers.py", "forge/bakeoff.py", "forge/pipeline.py")


def alive(cfg) -> tuple[bool | None, list[dict]]:
    """(True/False/None, the worker processes). A Filter Forge worker (… --skip … or ff_ only) still counts: it is a
    worker; the pictures worker is told apart by its command line where that matters."""
    try:
        from .suite import worker
        procs = worker.processes()
    except Exception:  # noqa: BLE001 — can't tell
        return None, []
    if procs is None:
        return None, []
    return bool(procs), procs


def pictures_workers(procs: list[dict]) -> list[dict]:
    """The workers that take picture jobs (not a Filter Forge-only one)."""
    out = []
    for p in procs or []:
        c = str(p.get("cmdline") or "")
        if "--gpu" in c and "--only ff_" not in c:
            out.append(p)
    return out


def _count(jobs_dir: Path, sub: str) -> int:
    try:
        return sum(1 for _ in (Path(jobs_dir) / sub).glob("*.json"))
    except OSError:
        return 0


def waiting_line(cfg, jobs_dir: Path | None = None, procs=...) -> dict:
    """{"waiting", "alive", "line"}: line is said only when jobs wait and no worker is alive."""
    from . import config as cfgmod
    jd = Path(jobs_dir or cfgmod.path_of(cfg, "jobs"))
    n = _count(jd, "pending")
    if procs is ...:
        a, procs = alive(cfg)
    else:
        a = None if procs is None else bool(pictures_workers(procs))
    pw = pictures_workers(procs or [])
    out = {"waiting": n, "alive": a, "pictures_workers": [p.get("pid") for p in pw]}
    if n and a is False:
        out["line"] = (f"{n} job{'s' if n != 1 else ''} waiting and no art worker is running — double-click {BAT} "
                       f"(art_around_the_clock.bat keeps one running for you).")
    elif n and a is None:
        out["line"] = f"{n} job{'s' if n != 1 else ''} waiting; whether an art worker is running can't be told from here."
    else:
        out["line"] = "" if not n else f"{n} job{'s' if n != 1 else ''} waiting; an art worker is running."
    return out


def _pid_alive(pid: int):
    from .threed.cardlock import _pid_alive as pa
    return pa(pid)


def orphans(jobs_dir: Path, host: str | None = None, pid_alive=None) -> list[dict]:
    """Jobs in running/ whose worker, recorded in the job when it was claimed, is gone (on this PC, told for certain)."""
    host = host or socket.gethostname()
    pid_alive = pid_alive or _pid_alive
    out = []
    for p in sorted((Path(jobs_dir) / "running").glob("*.json")):
        try:
            job = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        w = job.get("worker") or {}
        if job.get("tombstone") or not w.get("pid") or w.get("host") != host:
            continue
        if pid_alive(int(w["pid"])) is False:
            out.append({"path": p, "id": job.get("id", p.stem), "name": job.get("name"), "pid": w["pid"],
                        "started": job.get("started_at"), "again": int(job.get("put_back_gone") or 0), "job": job})
    return out


def put_back(jobs_dir: Path, host: str | None = None, pid_alive=None, dry_run: bool = False) -> dict:
    """Each job whose worker is gone goes back in line once (pending/, marked so); one that was already put back once is
    failed with the reason in words. Never deleted: rewritten in place, then renamed."""
    found = orphans(jobs_dir, host, pid_alive)
    back, failed = [], []
    for o in found:
        job = dict(o["job"])
        if o["again"] >= 1:
            job.update(error=GONE_REASON, finished_at=datetime.now().isoformat(timespec="seconds"))
            dest, bucket = Path(jobs_dir) / "failed" / o["path"].name, failed
        else:
            job.pop("started_at", None)
            job["put_back_gone"] = 1
            job["put_back_note"] = f"its worker (pid {o['pid']}) was gone; put back in line {datetime.now():%Y-%m-%d %H:%M}"
            dest, bucket = Path(jobs_dir) / "pending" / o["path"].name, back
        bucket.append(o["id"])
        if dry_run:
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = o["path"].with_suffix(".json.tmp")
        tmp.write_text(json.dumps(job, indent=1, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, o["path"])
        os.replace(o["path"], dest)
        if bucket is back:
            log.warning("job %s put back in line: its worker (pid %s) is gone (started %s)", o["id"], o["pid"], o["started"])
        else:
            log.warning("job %s failed: %s", o["id"], GONE_REASON)
    msg = []
    if back:
        msg.append(f"{len(back)} job(s) {'would be ' if dry_run else ''}put back in line — their worker had stopped")
    if failed:
        msg.append(f"{len(failed)} {'would be ' if dry_run else ''}failed — their worker stopped on them twice")
    return {"put_back": back, "failed": failed, "message": "; ".join(msg) or "No job is left marked running by a worker that is gone."}


def code_mark(root: Path) -> dict[str, float]:
    """{relative path: modified time} for every .py of the forge (cheap: a stat each)."""
    root = Path(root)
    out = {}
    for p in (root / "forge").rglob("*.py"):
        if "__pycache__" in p.parts:
            continue
        try:
            out[p.relative_to(root).as_posix()] = p.stat().st_mtime
        except OSError:
            pass
    return out


def fingerprint(mark: dict[str, float]) -> str:
    h = hashlib.sha1()
    for k in sorted(mark):
        h.update(f"{k}:{mark[k]:.0f};".encode())
    return h.hexdigest()[:10]


def changed(before: dict[str, float], now: dict[str, float]) -> dict[str, list[str]]:
    """What changed since a worker loaded its code: {"reloaded": [...], "held": [...]} — held means it takes effect only
    when the worker's window is closed and opened again."""
    diff = sorted(k for k in set(before) | set(now) if before.get(k) != now.get(k))
    re_ = [k for k in diff if k.startswith(RELOADED)]
    return {"reloaded": re_, "held": [k for k in diff if k not in re_]}


def start_line(root: Path, mark: dict[str, float]) -> str:
    newest = max(mark.values()) if mark else 0
    return (f"this worker holds the forge's code as of {datetime.fromtimestamp(newest):%Y-%m-%d %H:%M} (mark {fingerprint(mark)}): "
            "the picture job code is loaded fresh before each job; anything else (the 3D side, the plug-ins) takes effect "
            "when this window is closed and opened again — it will say so here when such a file changes")
