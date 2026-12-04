"""BUILD 108 Part 3: the rule kit — every family builds a real-size model on the processor, seeds vary it, faces point
the right way, glass is never the white mirror the checks hold, signs are lettered from words, and the plug-in loads."""
from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
import pytest

from forge.threed import rulekit
from forge.threed.meshio import Glb

ROOT = Path(__file__).resolve().parents[1]


def scratch(name: str) -> Path:
    base = Path(os.environ.get("FORGE_TEST_TMP") or ROOT / "out" / "_selftest")
    p = base / "b108" / name
    p.mkdir(parents=True, exist_ok=True)
    return p


@pytest.mark.parametrize("family", sorted(rulekit.FAMILIES))
def test_every_family_builds_on_the_floor_with_faces_the_right_way(family):
    b = rulekit.Build(5)
    rulekit.FAMILIES[family][0](b)
    assert b.parts, family
    for m, p in b.parts:
        q = rulekit.fix_winding(p)
        tri = q.P[q.F]
        fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        assert (np.sum(fn * q.N[q.F].sum(axis=1), axis=1) >= -1e-12).all(), f"{family}: a face points inwards"
    rep = rulekit.make(family, scratch("families"), name=family, seed=5, picture=False, px=128)
    lo, hi = Glb.load(rep["glb"]).bounds()
    assert lo[1] > -0.06, f"{family} sinks below the floor ({lo[1]:.3f} m)"
    assert 0.0 < float(hi[1] - lo[1]) < 12, family
    assert rep["triangles"] > 0 and rep["lines"][0].startswith("Built by rule")
    assert any("MIT" in ln for ln in rep["licence"])


def test_seeds_make_copies_that_do_not_match():
    a = rulekit.make("crate", scratch("seeds"), name="a", seed=1, picture=False, px=64)
    b = rulekit.make("crate", scratch("seeds"), name="b", seed=2, picture=False, px=64)
    assert a["size_m"] != b["size_m"]
    c = rulekit.make("crate", scratch("seeds"), name="c", seed=1, picture=False, px=64)
    assert a["size_m"] == c["size_m"]                      # the same seed builds the same thing


def test_glass_is_dark_and_clear_never_the_white_mirror():
    rep = rulekit.make("glass_case", scratch("glass"), name="case", seed=1, picture=False, px=64)
    g = Glb.load(rep["glb"])
    glass = [m for m in g.j["materials"] if m.get("name") == "glass"]
    assert glass
    pbr = glass[0]["pbrMetallicRoughness"]
    assert pbr["metallicFactor"] == 0.0 and pbr["roughnessFactor"] > 0.0
    assert glass[0]["alphaMode"] == "BLEND" and pbr["baseColorFactor"][3] < 0.5


def test_a_sign_is_lettered_from_words_and_blank_without():
    blank = rulekit.letter_board("", 1.0, 0.5)
    words = rulekit.letter_board("FRESH EGGS", 1.0, 0.5)
    a, w = np.asarray(blank, float), np.asarray(words, float)
    assert a.std() < w.std()                                # the words put dark ink on the board
    rep = rulekit.make("lettered_sign", scratch("sign"), name="s", params={"words": "OPEN"}, picture=False, px=64)
    assert "OPEN" in rep["lines"][0]


def test_sizes_follow_the_settings():
    rep = rulekit.make("jersey_barrier", scratch("sizes"), name="j", params={"length": 2.0}, picture=False, px=64)
    s = rep["size_m"]
    assert abs(max(s["width"], s["depth"]) - 2.0) < 0.02 and abs(s["height"] - 0.81) < 0.02
    rep = rulekit.make("pallet", scratch("sizes"), name="p", params={"width": 1.2, "depth": 1.0}, picture=False, px=64)
    assert abs(rep["size_m"]["width"] - 1.2) < 0.05


def test_the_plugin_loads_and_names_its_job():
    import importlib
    pl = importlib.import_module("forge.plugins.rulekit")
    assert "threed_rule" in pl.JOB_TYPES and "threed_rule" in pl.HANDLERS
    assert pl.JOB_TYPES["threed_rule"]["needs"] == "cpu"


def test_the_job_writes_its_model_picture_and_provenance():
    out = scratch("job")
    res = rulekit.job({"id": "t1", "type": "threed_rule", "family": "barrel", "seed": 3, "name": "drum", "tex_px": 64}, None, out)
    assert (out / "drum.glb").exists() and (out / "prov.json").exists()
    prov = json.loads((out / "prov.json").read_text(encoding="utf-8"))
    assert prov["family"] == "barrel" and prov["licence"]
    assert "drum.glb" in res["outputs"]


def test_the_kit_names_no_game():
    src = Path(rulekit.__file__).read_text(encoding="utf-8").lower()
    for word in ("turing", "linden", "sarah", "valkyrie"):
        assert word not in src
