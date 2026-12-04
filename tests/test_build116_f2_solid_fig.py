"""SolidCraft and FigCraft through their command lines: a script that tries to touch files is refused before anything
runs; with the real programs on this computer (their path in FORGE_SOLIDCRAFT_CLI / FORGE_FIGCRAFT_CLI) a crate becomes a
checked .glb and a new 3D try, and a panel renders to PNG. Without them those two are skipped."""
import json
import os
from pathlib import Path

import pytest

from forge.jobs.common import Context
from forge.plugins.craft import solid


def _cfg(tmp, **tools):
    for d in ("jobs", "out", "games", "logs"):
        (tmp / d).mkdir(exist_ok=True)
    return {"_root": str(tmp), "allow_external_paths": True, "paths": {k: str(tmp / k) for k in ("jobs", "out", "games", "logs")},
            "tools": {k: {"cli": v} for k, v in tools.items() if v}}


def test_a_script_may_not_touch_files(tmp_path, monkeypatch):
    monkeypatch.setattr(solid.apps, "cli", lambda cfg, app: Path("/bin/true"))
    with pytest.raises(ValueError, match="may not read or write files"):
        solid.craft_solid({"script": [{"command": "file.export", "params": {"path": "/x.glb"}}]},
                          Context(cfg=_cfg(tmp_path), root=tmp_path), tmp_path)


@pytest.mark.skipif(not os.environ.get("FORGE_SOLIDCRAFT_CLI"), reason="SolidCraft's command line not given")
def test_a_crate_becomes_a_checked_try(tmp_path):
    cfg = _cfg(tmp_path, solidcraft=os.environ["FORGE_SOLIDCRAFT_CLI"])
    out = tmp_path / "out" / "s"
    out.mkdir()
    script = [{"command": "sketch.create", "params": {"plane": "XY"}},
              {"command": "sketch.rectangle.center", "params": {"center": [0, 0], "corner": [300, 200]}},
              {"command": "sketch.finish", "params": {}}, {"command": "solid.extrude", "params": {"distance": 400}},
              {"command": "solid.shell", "params": {"faces": [[0, 0, 400]], "thickness": 18}}]
    r = solid.craft_solid({"script": script, "name": "crate", "who": "Claude Opus", "game": "g"}, Context(cfg=cfg, root=tmp_path), out)
    assert r["checks_ok"] and (out / "crate.glb").exists()
    t = json.loads(next((tmp_path / "games" / "g" / "threed" / "tries").glob("*/*.json")).read_text())
    assert t["review"]["state"] == "waiting" and t["licence_keys"] == ["tool:SolidCraft"]


@pytest.mark.skipif(not os.environ.get("FORGE_FIGCRAFT_CLI"), reason="FigCraft's command line not given")
def test_a_panel_renders(tmp_path):
    cfg = _cfg(tmp_path, figcraft=os.environ["FORGE_FIGCRAFT_CLI"])
    out = tmp_path / "out" / "f"
    out.mkdir()
    r = solid.craft_fig({"script": [{"command": "frame.create", "params": {"width": 100, "height": 50, "name": "P"}}], "name": "p"},
                        Context(cfg=cfg, root=tmp_path), out)
    assert (out / "p.png").exists() and r["outputs"][0] == "p.png"
