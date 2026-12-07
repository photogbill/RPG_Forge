"""BUILD 135 Part 4: a place's look pictures run in a process of their own, one place at a time."""
import json
import subprocess
from pathlib import Path

from forge.suite import stills_run


def test_run_job_takes_each_look_and_says_how(tmp_path: Path):
    dest = tmp_path / "pics"
    dest.mkdir()
    job = tmp_path / "job.json"
    job.write_text(json.dumps({"place": "p", "dest": str(dest), "cwd": str(tmp_path),
                               "cmds": [["a", ["game", "a"]], ["b", ["game", "b"]], ["c", ["game", "c"]]]}))

    def fake(cmd, **kw):
        lk = cmd[1]
        if lk == "b":
            raise subprocess.TimeoutExpired(cmd, 600)
        (dest / f"look_{lk}.png").write_bytes(b"png")
        return subprocess.CompletedProcess(cmd, 0)

    st = stills_run.run_job(job, runner=fake)
    assert not (tmp_path / "_stills_queue.lock").exists()
    assert st["done"] == ["a", "c"]
    assert st["failed"][0]["look"] == "b" and "600" in st["failed"][0]["why"]
    saved = json.loads((dest / "_stills_status.json").read_text())
    assert saved["left"] == 0 and saved["finished"]


def test_an_old_picture_is_not_counted_as_new(tmp_path: Path):
    dest = tmp_path / "pics"
    dest.mkdir()
    (dest / "look_a.png").write_bytes(b"old")
    job = tmp_path / "job.json"
    job.write_text(json.dumps({"place": "p", "dest": str(dest), "cmds": [["a", ["game", "a"]]]}))
    st = stills_run.run_job(job, runner=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0))
    assert st["done"] == [] and "without a new picture" in st["failed"][0]["why"]


def test_one_run_at_a_time(tmp_path: Path, monkeypatch):
    lock = tmp_path / "_stills_queue.lock"
    lock.write_text("1")
    import os
    import time as t
    os.utime(lock, (t.time() - 2000, t.time() - 2000))          # a run that died long ago
    assert stills_run._take_turn(lock, wait_s=0.01, give_up_s=2)
    assert lock.exists()
    assert not stills_run._take_turn(lock, wait_s=0.01, give_up_s=0.05)   # held and fresh: wait, then give up
