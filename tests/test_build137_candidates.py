"""BUILD 137 Part 3 — material candidates for named surfaces: the jobs, finding what is made, the sets for the places,
the sheet, and the Material Maker graph for rock salt checked against the node library when it is installed.
No Filter Forge, no Material Maker, no Blender is started."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from forge.materials import candidates as C


def _cfg(tmp_path):
    for d in ("games", "out", "jobs/done", "jobs/pending"):
        (tmp_path / d).mkdir(parents=True, exist_ok=True)
    return {"_root": str(tmp_path), "paths": {"games": str(tmp_path / "games"), "out": str(tmp_path / "out"),
                                              "jobs": str(tmp_path / "jobs")}, "allow_external_paths": True}


SPEC = {"places": ["p1", "not_built"], "size": 64, "final_size": 128,
        "slots": {"stone_floor": {"tile_m": 2.0, "candidates": [{"ff": "100-1"}, {"mm": "rock", "setting": "wet"}]},
                  "stone_wall": {"tile_m": 3.0, "candidates": [{"ff": "200-1"}, {"mm": "rock", "setting": "wet"}]}},
        "picked": {}}


@pytest.fixture
def env(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path)
    p = tmp_path / "games" / "g1" / "materials" / "slot_candidates"
    p.mkdir(parents=True)
    (p / "s.json").write_text(json.dumps(SPEC), encoding="utf-8")
    monkeypatch.setattr(C, "_ff_record", lambda cfg, game, fid: {"path": f"C:/FF/Library_{fid}.ffxml", "seamless": [0],
                                                                  "palette_preset": 0, "name": f"filter {fid}", "kind": "texture"})
    return cfg


def _made(tmp_path, name, slot="material", jid="20261205-100000"):
    (tmp_path / "jobs" / "done" / f"{jid}-{name}-abcd.json").write_text(json.dumps({"slot_name": slot}), encoding="utf-8")
    o = tmp_path / "out" / f"{jid}-{name}-abcd"
    o.mkdir(parents=True)
    from PIL import Image
    for end, col in (("", (220, 220, 215)), ("_n", (128, 128, 255)), ("_rough", (180, 180, 180))):
        Image.new("RGB", (32, 32), col).save(o / f"{slot}{end}.png")


def test_one_job_a_candidate_and_a_shared_graph_once(env):
    spec = C.load(env, "g1", "s")
    js = C.jobs(env, "g1", "s", spec, 64)
    assert [j["type"] for j in js] == ["ff_channels", "mm_material", "ff_channels"]      # the wet graph is made once
    ff = js[0]
    assert ff["filter"].endswith("Library_100-1.ffxml") and ff["size"] == [64, 64] and ff["tileable"]
    assert all(j["batch"] == "materials/candidates_s" for j in js)
    assert js[1]["graph"] == "rock" and js[1]["setting"] == "wet"


def test_what_is_made_is_found_and_sets_follow_the_columns(env, tmp_path):
    spec = C.load(env, "g1", "s")
    assert C.made(env, "s", {"ff": "100-1"}, 64) is None
    _made(tmp_path, C.job_name("s", {"ff": "100-1"}, 64))
    _made(tmp_path, C.job_name("s", {"mm": "rock", "setting": "wet"}, 64), slot="rock_wet", jid="20261205-100001")
    m = C.made(env, "s", {"ff": "100-1"}, 64)
    assert m["colour"].endswith("material.png") and m["normal"].endswith("material_n.png")
    sets = C.sets_for(env, "s", spec, 64)
    assert [s["label"] for s in sets] == ["candidate 1", "candidate 2"]
    assert list(sets[0]["slots"]) == ["stone_floor"]                    # the wall's first candidate is not made yet
    assert set(sets[1]["slots"]) == {"stone_floor", "stone_wall"} and sets[1]["slots"]["stone_wall"]["tile_m"] == 3.0


def test_the_sheet_is_made_with_what_there_is(env, tmp_path):
    spec = C.load(env, "g1", "s")
    _made(tmp_path, C.job_name("s", {"ff": "100-1"}, 64))
    p = C.sheet(env, "g1", "s", spec, 64, places={})
    from PIL import Image
    assert p.exists() and Image.open(p).size[0] > 400


def test_places_not_built_are_left_out_and_nothing_made_shows_nothing(env):
    spec = C.load(env, "g1", "s")
    assert C.show_on_places(env, "g1", "s", spec, 64, say=lambda *a: None) == {}


def test_final_needs_picks(env):
    spec = C.load(env, "g1", "s")
    with pytest.raises(C.CandidatesError, match="nothing is picked"):
        C.make(env, "g1", "s", spec, 64, final=True, say=lambda *a: None)


def test_a_candidate_must_be_a_filter_or_a_graph():
    with pytest.raises(C.CandidatesError):
        C.key({"nothing": 1})


def test_the_rock_salt_graph_fits_the_installed_node_library():
    from forge.materials import mm, mmgraph
    lib_dir = Path(__file__).resolve().parents[1] / "engines" / "material_maker"
    lib = mm.node_library(lib_dir) if lib_dir.is_dir() else {}
    if not lib:
        pytest.skip("Material Maker is not installed here")
    g = mmgraph.halite()
    assert mm.lint(g.to_json(), lib) == []
    assert set(g.side["settings"]) == {"cut", "old", "wet"}
    side = {"parameters": g.side["parameters"], "settings": g.side["settings"]}
    states = []
    for st in ("cut", "old", "wet"):                 # one graph, three states, each still fits the library
        pg, sets = mm.patch(g.to_json(), side, mm.values_for(side, st, None), 0.2, 1024)
        assert sets and mm.lint(pg, lib) == [], st
        states.append(pg)
    assert states[0] != states[1] != states[2]


# ------------------------------------------------------------------ the forge's own recipe (Material Maker's export crashes)
def test_the_rock_salt_recipe_tiles_and_its_states_differ():
    import numpy as np
    from forge.materials import procedural as P
    a = {st: P.make("halite", st, 128, 3) for st in ("cut", "old", "wet")}
    c = a["cut"]["colour"]
    across = np.abs(c[:, 0] - c[:, -1]).mean()                 # the wrap edge is no harder than a step inside the tile
    inside = np.abs(c[:, 63] - c[:, 64]).mean()
    assert across < 3 * inside + 0.01
    assert a["wet"]["roughness"].mean() < a["cut"]["roughness"].mean() < a["old"]["roughness"].mean()
    assert a["wet"]["colour"].mean() < a["cut"]["colour"].mean()
    with pytest.raises(ValueError):
        P.make("nothing", "cut", 64)


def test_a_forge_candidate_is_made_here_and_found(env, tmp_path):
    c = {"forge": "halite", "setting": "old"}
    assert C.key(c) == "forge:halite:old" and C.made(env, "s", c, 64) is None
    assert all(j["type"] != "forge" for j in C.jobs(env, "g1", "s", {"slots": {"x": {"candidates": [c]}}}, 64))
    C.make_forge(env, c, 64)
    m = C.made(env, "s", c, 64)
    assert m and m["colour"].endswith("material.png") and m["normal"].endswith("material_n.png")
