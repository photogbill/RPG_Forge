"""BUILD 102 — animals that move.

Part 0: a still animal (made before it could be given a skeleton) approves and delivers as its one model file; an animal
straightened or let through stays an animal. Part 2: the landmarks of a four-legged body are found from its shape; a
skinned .glb is played without Blender; the animal check measures feet, skin and outline. With the real pack and a
Python with bpy (FORGE_TEST_BPY_PYTHON), an animal is fitted for real: no person's bone names, no helper bone in the
file, every required clip moves all four legs.
Nothing here touches a real game: the suite tests use the throwaway example world.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from forge.suite import threed
from forge.threed import animal_check, glb, world as wq
from forge.threed.meshio import Glb

from test_suite_build01 import REPO, world  # noqa: F401 — the shared throwaway world

sys.path.insert(0, str(REPO / "forge" / "threed" / "blender"))
import animal_shape  # noqa: E402

BILL, FABLE = "Bill", "Claude Fable"
BPY = os.environ.get("FORGE_TEST_BPY_PYTHON", "")
PACK = REPO / "local" / "libraries" / "quaternius_animals" / "glTF"
PERSON_BONES = ("Hips", "Spine", "LeftArm", "RightArm", "LeftUpLeg", "RightUpLeg", "mixamorig", "pelvis", "thigh_l", "clavicle")
HELPERS = ("PoleTarget", "IKFrontLeg", "IKBackLeg", "FF.", "FFB.")


# ================================================================================================ Part 0
def _animal_entry(eid="porch_dog", **kw):
    return {"id": eid, "kind": "body", "tier": "crowd", "rig_kind": "animal", "words": "a dog asleep on a porch",
            "real_size_m": {"height": 0.5}, "first": {"where": "the porch", "order": 1.0}, **kw}


def _made_still(cfg, eid="porch_dog"):
    wq.add_entry(cfg, "_example", _animal_entry(eid), who=BILL)
    e = next(x for x in wq.load(cfg, "_example")[0] if x["id"] == eid)
    out = wq.item_dir(cfg, "_example", eid)
    model = glb.box(out / f"{eid}.glb", (0.3, 0.5, 0.7))
    raw = glb.box(out / "models" / f"{eid}__trellis2.glb", (0.3, 0.5, 0.7))
    st = {"state": "made", "tries": 1, "engine": "trellis2", "picture": None, "model": wq._rel(cfg, model),
          "model_raw": wq._rel(cfg, raw), "moves": "none yet", "rig": "none", "motion_note": wq.ANIMAL_NOTE,
          "checks": ["Sits level: 0.0° off level — passes.", wq.ANIMAL_NOTE], "check_picture": None}
    st["try"] = wq.to_review(cfg, "_example", e, st)
    wq.write_state(cfg, "_example", eid, st)
    return e, st


def test_a_still_animal_has_exactly_one_deliverable_and_approves(world):  # noqa: F811
    cfg, a, tmp = world
    e, st = _made_still(cfg)
    rv = threed.review_list(cfg, "_example")
    item = next(x for x in rv["waiting"] if x["id"] == st["try"])
    assert item["files"] == [st["model"]]                               # the placed still figure, one file
    assert item["still"] == threed.STILL_NOTE == "a still figure: no skeleton yet"
    r = threed.decide(cfg, "_example", st["try"], "approve", BILL)
    assert r["ok"], r


def test_a_still_animal_made_before_part_0_finds_its_model_from_the_world_queue(world):  # noqa: F811
    cfg, a, tmp = world
    e, st = _made_still(cfg, "old_cow")
    p = next((Path(cfg["paths"]["games"]) / "_example" / "threed" / "tries" / "old_cow").glob("*.json"))
    t = json.loads(p.read_text(encoding="utf-8"))
    del t["steps"]["motions"]["still"]                                   # the 12 tries of 2026-11-22 had no "still"
    p.write_text(json.dumps(t), encoding="utf-8")
    assert threed._deliver_files(t) == []                                # without the world queue's record: nothing
    assert threed._deliver_files(t, cfg, "_example") == [st["model"]]     # with it: the still figure
    assert threed.decide(cfg, "_example", t["id"], "approve", BILL)["ok"]


def test_a_person_with_no_motions_still_has_nothing_to_deliver(world):  # noqa: F811
    t = {"kind": "body", "steps": {"motions": {"state": "waiting"}}}
    assert threed._deliver_files(t) == [] and not threed.is_still_animal(t)


def test_straightening_an_animal_keeps_it_an_animal(world, monkeypatch):  # noqa: F811
    cfg, a, tmp = world
    wq.add_entry(cfg, "_example", _animal_entry("leaning_hen"), who=BILL)
    out = wq.item_dir(cfg, "_example", "leaning_hen")
    raw = glb.box(out / "models" / "leaning_hen__trellis2.glb", (0.2, 0.4, 0.3))
    seen = {}

    def fake_run(model, pic, kind, tier, cfg_, out_picture=None, **kw):
        seen["kind"], seen["tier"] = kind, tier
        return {"ok": True, "lines": ["fine"], "results": []}
    monkeypatch.setattr(wq.checks, "run", fake_run)
    st = {"state": "held", "model_raw": wq._rel(cfg, raw), "picture": None,
          "check_results": [{"check": "level", "ok": False, "straighten": [0, 0, 0, 1], "tilt_deg": 4.0, "line": "leans"}]}
    wq.write_state(cfg, "_example", "leaning_hen", st)
    r = wq.straighten(cfg, "_example", "leaning_hen", BILL)
    st = wq.read_state(cfg, "_example", "leaning_hen")
    assert r["ok"] and seen == {"kind": "prop", "tier": wq.ANIMAL_TIER}  # checked as a thing, never as a person
    assert st["moves"] == "none yet" and st["motion_note"] == wq.ANIMAL_NOTE
    t = json.loads(next((Path(cfg["paths"]["games"]) / "_example" / "threed" / "tries" / "leaning_hen").glob("*.json")).read_text())
    assert t["steps"]["motions"]["state"] == "skipped" and t["steps"]["motions"]["still"] == st["model"]
    assert threed._deliver_files(t) == [st["model"]]


# ================================================================================================ Part 2: shapes
def _quadruped(head_y=-0.45, legs=4, tail=True, floor_contacts=True):
    """A boxy four-legged animal in Blender's frame (z up, the head toward -y), as vertices and triangles."""
    V, F = [], []

    def box(c, s):
        base = len(V)
        for dx in (-1, 1):
            for dy in (-1, 1):
                for dz in (-1, 1):
                    V.append([c[0] + dx * s[0] / 2, c[1] + dy * s[1] / 2, c[2] + dz * s[2] / 2])
        for q in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)):
            F.append([base + q[0], base + q[1], base + q[2]]); F.append([base + q[0], base + q[2], base + q[3]])

    def dense(c, s, n=6):                                   # a box filled with points so slices find something
        for x in np.linspace(-0.5, 0.5, n):
            for y in np.linspace(-0.5, 0.5, n):
                for z in np.linspace(-0.5, 0.5, n):
                    V.append([c[0] + x * s[0], c[1] + y * s[1], c[2] + z * s[2]])
    dense((0, 0, 0.45), (0.25, 0.7, 0.25), 9)                # trunk
    feet = [(-0.08, -0.28), (0.08, -0.28), (-0.08, 0.28), (0.08, 0.28)][:legs]
    for x, y in feet:
        dense((x, y, 0.17 if floor_contacts else 0.25), (0.06, 0.06, 0.34 if floor_contacts else 0.2), 7)
    dense((0, -0.40, 0.62), (0.12, 0.12, 0.25), 6)           # neck
    dense((0, head_y, 0.72), (0.12, 0.18, 0.12), 6)          # head
    if tail:
        dense((0, 0.42, 0.55), (0.03, 0.15, 0.03), 5)
    box((0, 0, 0.45), (0.25, 0.7, 0.25))
    return np.array(V, float), np.array(F, int)


def test_the_landmarks_of_a_four_legged_body_are_found_from_its_shape():
    V, _ = _quadruped()
    P = animal_shape.landmarks(V)
    for k in ("footFront.L", "footFront.R", "footBack.L", "footBack.R", "shoulder", "hip", "nose", "tail_tip", "kneeFront.L"):
        assert k in P, k
    assert P["footFront.L"][0] > 0 > P["footFront.R"][0]           # left is +x
    assert P["footFront.L"][1] < P["footBack.L"][1]                # the front pair toward the head (-y)
    assert P["nose"][1] < P["shoulder"][1] and P["tail_tip"][1] > P["hip"][1]


def test_a_body_without_four_feet_on_the_floor_is_held_with_the_reason():
    V, _ = _quadruped(legs=2)
    with pytest.raises(animal_shape.ShapeError, match="feet"):
        animal_shape.landmarks(V)


def test_the_thin_plate_warp_carries_landmarks_exactly():
    rng = np.random.default_rng(1)
    A = rng.normal(size=(12, 3))
    B = A * 0.3 + np.array([1, 2, 3]) + rng.normal(scale=0.02, size=(12, 3))
    f = animal_shape.tps_fit(A, B, reg=1e-9)
    assert np.abs(f(A) - B).max() < 1e-6


# ================================================================================================ the check, on a made file
def _skinned_box_glb(path: Path, legs_move=True):
    """A tiny skinned file: two triangles per 'foot', four foot joints, one clip that moves the feet back and forth."""
    g = Glb.new()
    j = g.j
    feet = [(0.1, 0.0, 0.2), (-0.1, 0.0, 0.2), (0.1, 0.0, -0.2), (-0.1, 0.0, -0.2)]
    P, F, J, W = [], [], [], []
    for k, (x, y, z) in enumerate(feet):
        b = len(P)
        P += [[x - .02, 0, z - .02], [x + .02, 0, z - .02], [x, 0.04, z + .02], [x, 0.0, z + .03]]
        F += [[b, b + 1, b + 2], [b, b + 2, b + 3]]
        J += [[k + 1, 0, 0, 0]] * 4
        W += [[1, 0, 0, 0]] * 4
    P = np.array(P, np.float32)
    names = ["Body", "FrontFoot.L", "FrontFoot.R", "BackFoot.L", "BackFoot.R"]
    j["nodes"] = [{"name": "Body", "children": [1, 2, 3, 4]}] + [{"name": n, "translation": [0, 0, 0]} for n in names[1:]]
    ibm = np.tile(np.eye(4, dtype=np.float32), (5, 1, 1))
    j["skins"] = [{"joints": [0, 1, 2, 3, 4], "inverseBindMatrices": g.add_accessor(ibm.reshape(-1, 16), "MAT4")}]
    prim = {"attributes": {"POSITION": g.add_accessor(P, "VEC3", minmax=True),
                           "JOINTS_0": g.add_accessor(np.array(J, np.uint16), "VEC4"),
                           "WEIGHTS_0": g.add_accessor(np.array(W, np.float32), "VEC4")},
            "indices": g.add_accessor(np.array(F, np.uint32).ravel(), "SCALAR")}
    j["meshes"] = [{"primitives": [prim]}]
    j["nodes"].append({"name": "mesh", "mesh": 0, "skin": 0})
    j["scenes"] = [{"nodes": [0, 5]}]
    j["scene"] = 0
    t = np.linspace(0, 1, 31, dtype=np.float32)
    chans, samps = [], []
    for k in range(4):
        tr = np.zeros((31, 3), np.float32)
        if legs_move:
            ph = 2 * np.pi * (t + 0.5 * (k % 2))
            tr[:, 2] = 0.05 * np.cos(ph)
            tr[:, 1] = np.maximum(0, 0.03 * np.sin(ph))
        samps.append({"input": g.add_accessor(t.reshape(-1, 1), "SCALAR", minmax=True),
                      "output": g.add_accessor(tr, "VEC3"), "interpolation": "LINEAR"})
        chans.append({"sampler": k, "target": {"node": k + 1, "path": "translation"}})
    j["animations"] = [{"name": "walk", "channels": chans, "samplers": samps}]
    g.save(path)
    return path


def test_a_skinned_file_plays_without_blender(tmp_path):
    from forge.threed.skinned import Skinned
    p = _skinned_box_glb(tmp_path / "m.glb")
    s = Skinned.load(p)
    assert s.clips() == {"walk": pytest.approx(1.0)}
    assert np.allclose(s.pose(None), s.P)
    assert not np.allclose(s.pose("walk", 0.25), s.P)


def test_the_check_names_its_measures_and_counts_the_legs_that_move(tmp_path):
    p = _skinned_box_glb(tmp_path / "m.glb")
    r = animal_check.measure(p, shoulder=0.3)
    c = r["clips"]["walk"]
    assert c["kind"] == "gait" and c["legs_moving"] == 4 and "slide" in c and "stretch_share" in c
    p2 = _skinned_box_glb(tmp_path / "still.glb", legs_move=False)
    assert animal_check.measure(p2, shoulder=0.3)["clips"]["walk"]["legs_moving"] == 0


def test_a_clip_is_judged_against_the_pack_animals_own_clip():
    base = {"lift": 0.05}
    assert animal_check._against(base, "lift", 0.02) == pytest.approx(0.05 * 1.25 + 0.01)
    assert animal_check._against({"lift": 0.001}, "lift", 0.02) == 0.02      # never looser than the floor
    assert animal_check._against(None, "lift", 0.02) == 0.02


def test_the_pack_table_names_kinds_never_a_games_ids():
    from forge.threed import animal_library as al
    assert al.source_for({"id": "x", "animal_kind": "cow"}) == ("Cow", None)
    assert al.source_for({"id": "porch_lab", "words": "a labrador"})[0] == "Husky"
    assert al.source_for({"id": "porch_cat", "words": "a calico cat"})[0] == "Fox"
    assert al.source_for({"id": "x", "motion_source": "Wolf"}) == ("Wolf", None)
    src, why = al.source_for({"id": "thing_42", "words": "an odd creature"})
    assert src is None and "kind" in why                                   # held, never guessed onto a cow
    src, why = al.source_for({"id": "feral_hog", "words": "a feral hog"})
    assert src is None and "no motion source" in why
    text = (REPO / "forge" / "threed" / "animal_library.py").read_text(encoding="utf-8").lower()
    assert all(w not in text for w in ("lm_", "linden", "_cat_", "_dog_"))


# ================================================================================================ for real (bpy + the pack)
needs_real = pytest.mark.skipif(not (BPY and (PACK / "Husky.gltf").exists()),
                                reason="needs FORGE_TEST_BPY_PYTHON and the animal pack in local/libraries/quaternius_animals")


def _write_body_glb(path: Path):
    """The boxy animal as a .glb, turned into glTF's frame (y up, the head toward +z)."""
    V, F = _quadruped()
    Vg = np.c_[V[:, 0], V[:, 2], -V[:, 1]]
    # only the surface boxes are triangles; the filled points need faces too: make a tiny tetra per point
    g = Glb.new()
    pts = Vg
    tri = []
    P = []
    for p in pts:
        b = len(P)
        P += [p, p + [0.004, 0, 0], p + [0, 0.004, 0]]
        tri.append([b, b + 1, b + 2])
    P = np.array(P, np.float32)
    UV = np.zeros((len(P), 2), np.float32)
    g.add_mesh_node(P, np.array(tri), UV, {"pbrMetallicRoughness": {"baseColorFactor": [0.6, 0.5, 0.4, 1]}}, "body")
    g.save(path)


@needs_real
def test_a_body_fitted_with_the_packs_skeleton_ships_no_person_or_helper_bones(tmp_path):
    from forge.threed.skinned import Skinned
    body = tmp_path / "body.glb"
    _write_body_glb(body)
    out = tmp_path / "moves.glb"
    r = subprocess.run([BPY, str(REPO / "forge" / "threed" / "blender" / "animal_rig.py"), "--pack", str(PACK / "Husky.gltf"),
                        "--body", str(body), "--out", str(out), "--weights", "pack", "--clips", "Idle,Walk,Gallop,Attack,Death"],
                       capture_output=True, text=True, timeout=600)
    assert "FITTED" in r.stdout, r.stdout[-2000:] + r.stderr[-2000:]
    s = Skinned.load(out)
    names = s.bone_names()
    assert not any(p in n for n in names for p in PERSON_BONES)
    assert not any(n.startswith(HELPERS) or any(h in n for h in HELPERS) for n in names)
    assert {"FrontFoot.L", "BackFoot.R", "FrontToe.L"} <= set(names)
    assert set(s.clips()) >= {"stand", "walk", "run", "strike", "fall"}
    m = animal_check.measure(out)
    for clip in ("walk", "run", "fall"):
        assert m["clips"][clip]["legs_moving"] == 4, (clip, m["clips"][clip])


@needs_real
def test_a_made_animal_is_given_motions_and_goes_to_review_beside_its_still_figure(world):  # noqa: F811
    from forge.threed import animal_route
    cfg, a, tmp = world
    cfg.setdefault("threed", {})["animal_library"] = str(PACK.parent)
    cfg["threed"]["blender_python"] = BPY
    e, st = _made_still(cfg, "porch_dog")
    body = Path(wq.root_of(cfg)) / st["model"]
    _write_body_glb(body)                                            # a body the shape can be read from
    r = animal_route.animals_move(cfg, "_example", ["porch_dog"], FABLE)
    st2 = wq.read_state(cfg, "_example", "porch_dog")
    assert r["moved"] or r["held"], r
    if r["moved"]:
        assert st2["rig"] == "pack:Husky" and st2["moves"] == "made" and st2["model_still"] == st["model"]
        sheet = json.loads((Path(wq.root_of(cfg)) / st2["sheet"]).read_text(encoding="utf-8"))
        assert sheet["credit"] == "Animal motions: Quaternius (CC0)" and "walk" in sheet["motions"]
        rv = threed.review_list(cfg, "_example")
        mine = [x for x in rv["waiting"] if x["who"] == "porch_dog"]
        assert len(mine) == 2                                        # the still figure and the moving one
        moving = next(x for x in mine if not x.get("still"))
        assert moving["files"] == [st2["model"], st2["sheet"]]
        assert any("Quaternius" in l for l in moving["licences"])
    else:
        assert st2["motion_hold"]["why"] and st2["moves"] == "none yet"   # held with numbers, still figure kept
