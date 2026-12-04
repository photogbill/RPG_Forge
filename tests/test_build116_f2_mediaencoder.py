"""Media Encoder through a watch folder (a stand-in plays Media Encoder: it encodes whatever lands in the folder)."""
import threading
import time
from pathlib import Path

import pytest

from forge.jobs.common import Context
from forge.plugins.mediaencoder import jobs


def _cfg(tmp):
    return {"_root": str(tmp), "allow_external_paths": True, "paths": {k: str(tmp / k) for k in ("jobs", "out", "logs")}}


def test_watch_folder_round_trip(tmp_path, monkeypatch):
    monkeypatch.setattr(jobs, "TEST_WAIT", 0.05)
    cfg = _cfg(tmp_path)
    w = jobs.watch_root(cfg) / "h264_master"
    w.mkdir(parents=True)
    src = tmp_path / "scene.mov"
    src.write_bytes(b"video")

    def ame():                                            # the stand-in: encode what arrives into Output/
        for _ in range(100):
            got = [p for p in w.glob("*.mov")]
            if got:
                (w / "Output").mkdir(exist_ok=True)
                (w / "Output" / (got[0].stem + ".mp4")).write_bytes(b"encoded")
                return
            time.sleep(0.02)
    threading.Thread(target=ame, daemon=True).start()
    out = tmp_path / "out" / "j1"
    out.mkdir(parents=True)
    res = jobs.ame_encode({"type": "ame_encode", "id": "j1", "input": str(src)}, Context(cfg=cfg, root=tmp_path), out)
    assert res["outputs"] == ["scene.mp4"] and (out / "scene.mp4").read_bytes() == b"encoded"


def test_a_missing_watch_folder_says_what_to_do(tmp_path):
    cfg = _cfg(tmp_path)
    src = tmp_path / "a.mov"
    src.write_bytes(b"x")
    out = tmp_path / "o"
    out.mkdir()
    with pytest.raises(FileNotFoundError, match="MEDIA_ENCODER.md"):
        jobs.ame_encode({"type": "ame_encode", "input": str(src), "preset": "nope"}, Context(cfg=cfg, root=tmp_path), out)


def test_plugin_loads():
    from forge import plugins, schema
    assert {"ame_encode", "theora"} <= set(plugins.load(schema.JOB_TYPES))
