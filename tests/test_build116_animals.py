"""BUILD 116 part 4 — the animals finished: sit and lie with the paws on the floor, the cat's own moves, tails and ears
alive at rest, graze_step, and the hen on a skeleton of the forge's own.

Quick tests need no Blender: the floor measure finds a body through the floor and a hovering paw; the merge copies new
clips into a moves file without touching the pack's clips; kinds map to the right rest moves. With a Python that has
bpy (FORGE_TEST_BPY_PYTHON) and a fitted animal and the hen's body on disk, the real thing is keyed and measured.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from forge.threed import animal_floor, animal_moves, animal_route
from forge.threed.meshio import Glb

REPO = Path(__file__).resolve().parents[1]
BPY = os.environ.get("FORGE_TEST_BPY_PYTHON", "")
PERSON_BONES = ("Hips", "Spine", "LeftArm", "RightArm", "LeftUpLeg", "RightUpLeg", "mixamorig", "pelvis", "thigh_l")


def _skinned(path: Path, clips: dict) -> Path:
    """A tiny skinned .glb: a box of 8 vertices on one bone `FrontFoot.L` under a root, and clips that move the root
    by a translation (name -> list of (t, y))."""
    g = Glb.new()
    P = np.array([[x, y, z] for x in (0, 1) for y in (0, 1) for z in (0, 1)], np.float32) * 0.2
    F = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1], [2, 3, 7], [2, 7, 6],
                  [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]], np.uint32)
    pa = g.add_accessor(P, "VEC3", minmax=True)
    ia = g.add_accessor(F.reshape(-1, 1), "SCALAR")
    j = g.add_accessor(np.tile(np.array([[1, 0, 0, 0]], np.uint16), (8, 1)), "VEC4")
    w = g.add_accessor(np.tile(np.array([[1, 0, 0, 0]], np.float32), (8, 1)), "VEC4")
    g.j["meshes"] = [{"primitives": [{"attributes": {"POSITION": pa, "JOINTS_0": j, "WEIGHTS_0": w}, "indices": ia}]}]
    g.j["nodes"] = [{"name": "Body", "children": [1]}, {"name": "FrontFoot.L"}, {"name": "m", "mesh": 0, "skin": 0}]
    ibm = g.add_accessor(np.tile(np.eye(4, dtype=np.float32).reshape(1, 16), (2, 1)), "MAT4")
    g.j["skins"] = [{"joints": [0, 1], "inverseBindMatrices": ibm}]
    g.j["scenes"] = [{"nodes": [0, 2]}]
    g.j["scene"] = 0
    anims = []
    for name, keys in clips.items():
        t = np.array([[k[0]] for k in keys], np.float32)
        v = np.array([[0, k[1], 0] for k in keys], np.float32)
        anims.append({"name": name, "samplers": [{"input": g.add_accessor(t, "SCALAR", minmax=True),
                                                  "output": g.add_accessor(v, "VEC3")}],
                      "channels": [{"sampler": 0, "target": {"node": 0, "path": "translation"}}]})
    g.j["animations"] = anims
    return g.save(path)


def test_the_floor_measure_finds_a_body_through_the_floor(tmp_path):
    p = _skinned(tmp_path / "a.glb", {"sit": [(0, 0.0), (1, -0.05)], "lie": [(0, 0.0), (1, 0.0)]})
    m = animal_floor.measure(p, clips=["sit", "lie"], shoulder=0.2, feet=("FrontFoot.L",), carry={"sit": (), "lie": ()})
    assert not m["clips"]["sit"]["ok"] and m["clips"]["sit"]["sink"] > 0.2      # 5 cm through a 20 cm animal
    assert m["clips"]["lie"]["ok"]


def test_a_carrying_paw_in_the_air_is_named(tmp_path):
    p = _skinned(tmp_path / "b.glb", {"sit": [(0, 0.0), (1, 0.02)]})
    m = animal_floor.measure(p, clips=["sit"], shoulder=0.2, feet=("FrontFoot.L",), carry={"sit": ("FrontFoot.L",)})
    assert m["clips"]["sit"]["hovering"] == ["FrontFoot.L"] and not m["clips"]["sit"]["ok"]


def test_merge_adds_new_clips_and_leaves_the_packs_own_alone(tmp_path):
    base = _skinned(tmp_path / "base.glb", {"walk": [(0, 0.0), (0.5, 0.01), (1, 0.0)], "stand": [(0, 0.0), (1, 0.0)]})
    add = _skinned(tmp_path / "add.glb", {"sit": [(0, 0.0), (1, 0.1)], "stand": [(0, 0.0), (2, 0.003)], "walk": [(0, 9.0)]})
    out = tmp_path / "out.glb"
    done = animal_moves.merge(base, add, ["sit", "stand"], out)
    assert sorted(done) == ["sit", "stand"]
    g, b = Glb.load(out), Glb.load(base)
    names = [a["name"] for a in g.j["animations"]]
    assert sorted(names) == ["sit", "stand", "walk"]
    walk = next(a for a in g.j["animations"] if a["name"] == "walk")
    walk0 = next(a for a in b.j["animations"] if a["name"] == "walk")
    assert np.allclose(g.accessor(walk["samplers"][0]["output"]), b.accessor(walk0["samplers"][0]["output"]))
    stand = next(a for a in g.j["animations"] if a["name"] == "stand")
    assert float(g.accessor(stand["samplers"][0]["input"]).max()) == pytest.approx(2.0)


def test_kinds_get_their_own_rest_moves():
    assert animal_moves.kind_for("cat") == "cat"
    assert animal_moves.kind_for("steer") == "cow"
    assert animal_moves.kind_for("doe") == "deer"
    assert animal_moves.kind_for("mule") == "horse"
    assert animal_moves.kind_for("dog") == "dog"
    assert "groom" in animal_moves.DEFAULT_MOVES["cat"] and "graze_step" in animal_moves.DEFAULT_MOVES["cow"]
    assert "sit" not in animal_moves.DEFAULT_MOVES["cow"]          # cattle lie; they do not sit


def test_a_hen_goes_to_the_bird_route_not_a_hold():
    assert "bird" in animal_route.BIRDS
    from forge.threed import animal_library
    assert animal_library.kind_of({"id": "lm_chicken_hen", "words": "a hen"}) == "bird"


# ------------------------------------------------------------------ with Blender (bpy) and real bodies
def _need(p: Path):
    if not BPY or not p.exists():
        pytest.skip("needs FORGE_TEST_BPY_PYTHON and the body on disk")


def test_the_hen_gets_two_legs_and_no_persons_bones(tmp_path):
    body = REPO / "out" / "3d" / "world" / "turing_accords" / "lm_chicken_hen" / "lm_chicken_hen.glb"
    _need(body)
    out = tmp_path / "hen.glb"
    r = subprocess.run([BPY, str(REPO / "forge/threed/blender/animal_bird.py"), "--body", str(body), "--out", str(out)],
                       capture_output=True, text=True, timeout=900)
    assert out.exists(), r.stdout[-800:]
    from forge.threed.skinned import Skinned
    s = Skinned.load(out)
    names = s.bone_names()
    assert {"Toe.L", "Toe.R", "Foot.L", "Foot.R"} <= set(names)
    assert not any(p in n for n in names for p in PERSON_BONES)
    assert {"stand", "peck", "walk", "run", "fall"} <= set(s.clips())
