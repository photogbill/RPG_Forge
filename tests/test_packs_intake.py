"""Packs fetched by hand: read for their licence, unpacked safely onto the shelf, the rest held with a reason."""
from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import pytest

from forge import library, packs_intake as pi


def _zip(path: Path, files: dict) -> Path:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for n, data in files.items():
            z.writestr(n, data)
    path.write_bytes(b.getvalue())
    return path


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    monkeypatch.setattr(pi, "ROOT", tmp_path)
    (tmp_path / "local" / "downloads_in").mkdir(parents=True)
    return {"paths": {"library": str(tmp_path / "library")}}


def test_licence_words():
    assert pi.read_licence("License (Creative Commons Zero, CC0)")[0] == "ok"
    assert pi.read_licence("Attribution-NonCommercial 4.0")[0] == "held"
    assert pi.read_licence("CC BY 4.0 - credit the author")[1].startswith("CC-BY")
    assert pi.read_licence("You may use this for anything you like")[0] == "held"


def test_packs_are_shelved_or_held_and_nothing_is_deleted(cfg, tmp_path):
    drop = tmp_path / "local" / "downloads_in"
    _zip(drop / "kenney_furniture-kit.zip", {"License.txt": "Creative Commons Zero, CC0", "Models/GLB/chair.glb": b"g"})
    _zip(drop / "Farm Animal Pack.zip", {"FBX/Pig.fbx": b"f", "readme.txt": "Thanks for downloading"})   # Quaternius? no name
    _zip(drop / "quaternius_farm.zip", {"FBX/Sheep.fbx": b"f", "readme.txt": "Made by Quaternius"})
    _zip(drop / "nc_pack.zip", {"LICENSE.txt": "CC BY-NC 4.0", "a.png": b"p"})
    _zip(drop / "evil.zip", {"License.txt": "CC0", "../../outside.txt": b"x"})
    rows = {Path(r["item"]).name: r for r in pi.run(who="test", cfg=cfg, say=lambda *a: None)}
    assert rows["kenney_furniture-kit.zip"]["shelf"].endswith("kenney/kenney_furniture_kit")
    assert (Path(rows["kenney_furniture-kit.zip"]["shelf"]) / "Models/GLB/chair.glb").exists()
    assert rows["quaternius_farm.zip"]["source"] == "quaternius" and rows["quaternius_farm.zip"].get("shelf")
    assert "shelf" not in rows["Farm Animal Pack.zip"]                      # no licence, unknown site: held
    assert "forbids" in rows["nc_pack.zip"]["licence"] and "shelf" not in rows["nc_pack.zip"]
    assert rows["evil.zip"]["verdict"] == "failed" and not (tmp_path / "outside.txt").exists()
    held = drop / "_held"
    assert (held / "nc_pack.zip").exists() and (held / "nc_pack.zip.WHY.txt").exists()
    assert (drop / "_done" / "kenney_furniture-kit.zip").exists()
    ids = {(a["source"], a["id"]): a for a in library.load(cfg)["assets"]}
    assert ids[("kenney", "kenney_furniture_kit")]["licence"].startswith("CC0")
    assert (tmp_path / "out" / "reports" / "PACKS_INTAKE.md").exists()


def test_an_unpacked_folder_is_taken_too_and_list_changes_nothing(cfg, tmp_path, capsys):
    f = tmp_path / "local" / "downloads_in" / "texture.ninja bricks"
    f.mkdir()
    (f / "brick_01.jpg").write_bytes(b"j")
    assert pi.main(["list"]) == 0
    assert json.loads(capsys.readouterr().out.strip())["verdict"] == "ok" and f.exists()
    r = pi.run(who="t", cfg=cfg, say=lambda *a: None)[0]
    assert r["source"] == "texture_ninja" and r["kind"] == "texture" and Path(r["shelf"], "brick_01.jpg").exists()


def test_the_intake_names_no_game():
    t = Path(pi.__file__).read_text(encoding="utf-8").lower()
    assert all(w not in t for w in ("turing", "linden", "sarah"))
