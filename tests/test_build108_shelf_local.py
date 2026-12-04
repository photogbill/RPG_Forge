"""BUILD 108 Part 1: the local shelf — downloads that may not be redistributed are shelved beside the forge (never in
library/), each with its licence; no licence or a refused one leaves it off the shelf; zips unpack; only the first level
of detail is taken; rule-built things join the same shelf."""
from __future__ import annotations

import json
import os
import shutil
import zipfile
from pathlib import Path

import pytest

from forge.threed import rulekit, shelf_local

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def libs(monkeypatch):
    import uuid
    base = Path(os.environ.get("FORGE_TEST_TMP") or ROOT / "out" / "_selftest") / "b108_libs" / uuid.uuid4().hex[:10]
    base.mkdir(parents=True)                      # a fresh folder each time: nothing is deleted
    monkeypatch.setenv("FORGE_LOCAL_LIBRARIES", str(base))
    return base


def _glb(where: Path, family="crate") -> Path:
    rep = rulekit.make(family, where, name="m", seed=2, picture=False, px=32)
    return Path(rep["glb"])


def _fake_blender(model, dst, folder):
    shutil.copy2(_glb(Path(os.environ["FORGE_LOCAL_LIBRARIES"]) / "_made"), dst)
    return {"ok": True, "notes": ["fake Blender"]}


def test_megascans_downloads_are_shelved_with_the_fab_licence_and_only_lod0(libs):
    pack = libs / "megascans" / "Junkyard" / "Barrel_abc12345"
    pack.mkdir(parents=True)
    (pack / "barrel_abc12345_LOD0.fbx").write_bytes(b"fbx")
    (pack / "barrel_abc12345_LOD3.fbx").write_bytes(b"fbx")
    (pack.parent / "licence.json").write_text(json.dumps({"licence": "Fab Standard License (Quixel Megascans via Fab)"}))
    rep = shelf_local.shelve("megascans", who="test", runner=_fake_blender, log=lambda *_: None)
    assert len(rep["added"]) == 1 and not rep["refused"]
    m = shelf_local.models(sources=("megascans",))[0]
    assert m["licence"].startswith("Fab Standard License") and m["redistribute"] is False
    assert m["model_file"].exists() and m["size_m"]["height"] > 0
    assert "library" not in Path(m["folder"]).parts            # never on the public shelf
    again = shelf_local.shelve("megascans", who="test", runner=_fake_blender, log=lambda *_: None)
    assert again["skipped"] == 1 and not again["added"]


def test_a_zip_is_unpacked_and_a_glb_needs_no_blender(libs):
    src = libs / "megascans"
    src.mkdir(parents=True)
    g = _glb(libs / "_tmp")
    with zipfile.ZipFile(src / "rock_qwe98765_medium.zip", "w") as z:
        z.write(g, "rock_qwe98765.glb")
    (src / "licence.json").write_text(json.dumps({"licence": "Fab Standard License"}))
    rep = shelf_local.shelve("megascans", who="test", runner=None, log=lambda *_: None)
    assert len(rep["added"]) == 1


def test_a_fab_download_with_no_licence_looked_up_stays_off(libs):
    f = libs / "megascans" / "Some Seller Pack-1234abcd"
    f.mkdir(parents=True)
    shutil.copy2(_glb(libs / "_tmp"), f / "thing.glb")
    rep = shelf_local.shelve("megascans", who="test", log=lambda *_: None)
    assert not rep["added"] and "no licence" in rep["refused"][0]["why"]


def test_no_licence_or_a_refused_one_stays_off_the_shelf(libs):
    for name, lic in (("good", {"licence": "CC0", "name": "Old chair", "url": "https://example.org/x"}),
                      ("nc", {"licence": "CC-BY-NC 4.0"}), ("none", None)):
        f = libs / "sketchfab" / name
        f.mkdir(parents=True)
        shutil.copy2(_glb(libs / "_tmp" / name), f / "model.glb")
        if lic:
            (f / "licence.json").write_text(json.dumps(lic), encoding="utf-8")
    rep = shelf_local.shelve("sketchfab", who="test", log=lambda *_: None)
    assert rep["added"] == ["good_model"]
    why = {r["id"]: r["why"] for r in rep["refused"]}
    assert "not allowed" in why["nc_model"] and "no licence" in why["none_model"]
    assert shelf_local.models(sources=("sketchfab",))[0]["name"] == "Old chair"


def test_rule_built_things_join_the_local_shelf(libs):
    rep = rulekit.make("pallet", libs / "rulekit" / "x", name="x", seed=4, picture=False, px=32)
    e = shelf_local.add_built(rep, "pallet_test", who="test")
    m = [x for x in shelf_local.models() if x["key"] == "rulekit/pallet_test"][0]
    assert m["model_file"].exists() and "MIT" in e["licence"]


def test_the_local_shelf_is_git_ignored_and_names_no_game():
    gi = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "/local/" in gi
    src = Path(shelf_local.__file__).read_text(encoding="utf-8").lower()
    for word in ("turing", "linden", "sarah"):
        assert word not in src
