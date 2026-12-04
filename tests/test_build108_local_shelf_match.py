"""BUILD 108: the world queue's shelf reads the local shelf too (waiting package 2026-11-27_b108_local_shelf) — a rule-built
or downloaded model is found by its key, carries its own licence line (and credit), and the public shelf is unchanged."""
from __future__ import annotations

import os
import uuid
from pathlib import Path

import pytest

from forge.threed import rulekit, shelf_local, shelf_match

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not hasattr(shelf_match, "_site"),
                                reason="waits for the package 2026-11-27_b108_local_shelf (put_in_waiting_changes.bat)")


@pytest.fixture()
def libs(monkeypatch):
    base = Path(os.environ.get("FORGE_TEST_TMP") or ROOT / "out" / "_selftest") / "b108_match" / uuid.uuid4().hex[:10]
    base.mkdir(parents=True)
    monkeypatch.setenv("FORGE_LOCAL_LIBRARIES", str(base))
    return base


def test_a_rule_built_model_is_on_the_shelf_by_its_key(libs):
    rep = rulekit.make("crate", libs / "rulekit" / "c", name="c", seed=3, picture=False, px=32)
    shelf_local.add_built(rep, "test_crate", who="test")
    a = shelf_match.asset_of(None, "rulekit/test_crate")
    assert a and Path(a["model_file"]).exists()
    assert shelf_match.card_line(None, "rulekit/test_crate").startswith("Built by rule:")
    assert "MIT" in shelf_match.licence_line(None, "rulekit/test_crate")


def test_a_cc_by_model_carries_its_credit(libs):
    import json
    import shutil
    f = libs / "sketchfab" / "drum"
    f.mkdir(parents=True)
    g = rulekit.make("barrel", libs / "_tmp", name="b", seed=1, picture=False, px=32)
    shutil.copy2(g["glb"], f / "model.glb")
    (f / "licence.json").write_text(json.dumps({"licence": "CC-BY 4.0", "name": "Old drum", "author": "someone",
                                                "url": "https://example.org/drum", "credit": "\"Old drum\" by someone, CC BY 4.0"}))
    shelf_local.shelve("sketchfab", who="test", log=lambda *_: None)
    line = shelf_match.licence_line(None, "sketchfab/drum_model")
    assert "CC-BY 4.0" in line and "credit:" in line


def test_the_public_shelf_is_read_as_before():
    pub = shelf_match.shelf_models(None, sources=("polyhaven",))
    assert all(m["source"] == "polyhaven" for m in pub)
