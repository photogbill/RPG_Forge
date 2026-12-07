"""BUILD 136 (Claude Opus, 2026-12-04): the bones walked -- the walk grid, the take-in's pure parts, the Bones board.
Nothing here touches the real register or a game folder: every file is in a temp folder."""
import json
from pathlib import Path

import numpy as np
import pytest

from forge import placestakein as TI
from forge import placeswalk as W


def box(x0, y0, z0, x1, y1, z1):
    """A closed box as triangles (plan space: x east, y north, z up), outward faces."""
    v = np.array([[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0], [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]], float)
    f = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)]
    return v[np.array(f)]


def room_with_wall(door=True):
    """A 10 x 6 m slab with a 0.12 m wall across it at x = 5, a 1 m doorway in it (or none)."""
    T = [box(0, 0, -0.2, 10, 6, 0.0)]
    if door:
        T += [box(4.94, 0, 0, 5.06, 2.5, 2.8), box(4.94, 3.5, 0, 5.06, 6, 2.8), box(4.94, 2.5, 2.1, 5.06, 3.5, 2.8)]
    else:
        T += [box(4.94, 0, 0, 5.06, 6, 2.8)]
    return np.concatenate(T)


BOUNDS = (-0.5, -0.5, -0.2, 10.5, 6.5, 2.8)


def test_a_thin_wall_stops_a_walker_and_a_door_lets_her_through():
    st = {"entrances": [[1.0, 3.0, 0.0]], "spawns": [[9.0, 3.0, 0.0]]}
    assert W.reach(W.grid(room_with_wall(True), BOUNDS), st)["ok"]
    r = W.reach(W.grid(room_with_wall(False), BOUNDS), st)
    assert not r["ok"] and not r["points"][1]["on_main"]


def test_a_stair_is_climbed_and_the_ground_under_its_steps_is_not_a_floor():
    T = [box(0, 0, -0.2, 6, 4, 0.0)]
    for i in range(5):                                   # five steps of 0.17 m, 0.28 m deep, each a box from the ground
        T.append(box(2 + i * 0.28, 1, 0, 2 + (i + 1) * 0.28, 2, 0.17 * (i + 1)))
    T.append(box(3.4, 0, 0, 6, 4, 0.85))                 # a landing at the top
    g = W.grid(np.concatenate(T), (-0.5, -0.5, -0.2, 6.5, 4.5, 0.85))
    r = W.reach(g, {"entrances": [[0.5, 1.5, 0.0]], "spawns": [[5.0, 2.0, 0.85]]})
    assert r["ok"]
    s = TI.storey(g, [0.5, 1.5, 0.0])
    i, j = int((2.1 - g["x0"]) / g["cell"]), int((1.5 - g["y0"]) / g["cell"])
    assert abs(s["z"][i, j] - 0.17) < 0.02            # the step's top, not the ground inside it


def test_storey_keeps_one_floor_and_counts_what_is_left_out():
    T = [box(0, 0, -0.2, 8, 8, 0.0), box(0, 0, 2.8, 8, 8, 3.0)]   # a floor and a slab over it (an upper storey, no stair)
    g = W.grid(np.concatenate(T), (-0.5, -0.5, -0.2, 8.5, 8.5, 3.0))
    s = TI.storey(g, [1, 1, 0])
    assert s["walk"].sum() > 0 and np.nanmax(s["z"][s["walk"]]) < 0.1


def test_rects_cover_exactly_the_cells():
    m = np.zeros((7, 5), bool)
    m[1:4, 1:3] = True
    m[5, 0:5] = True
    got = np.zeros_like(m)
    for i0, j0, i1, j1, _ in TI.rects(m):
        assert not got[i0:i1, j0:j1].any()
        got[i0:i1, j0:j1] = True
    assert (got == m).all() and len(TI.rects(m)) == 2


def test_plan_space_is_y_south_from_the_north_west_corner():
    g = {"x0": -10.0, "y0": -5.0, "cell": 0.5, "nx": 40, "ny": 20}
    assert TI.to_plan((-10.0, 5.0), g) == [0.0, 0.0]
    assert TI.to_plan((0.0, -5.0), g) == [10.0, 10.0]
    assert TI.plan_rect(0, 19, 1, 20, g) == [0.0, 0.0, 0.5, 0.5]


def test_salt_words_stay_slots_and_others_get_the_game_s_nearest_word():
    for w in ("salt_floor", "salt_pillar", "salt_ceiling", "salt_block", "salt_wall"):
        assert TI.word_of(f"halite__{w}") == w
    assert TI.word_of("concrete_wall") == "concrete" and TI.word_of("floor_tile") == "tile"


def test_walls_are_cut_at_the_height_and_nothing_is_lost():
    Pt = np.array([[[0, 0, 0], [1, 3, 0], [0, 3, 0]]], float)            # one triangle from 0 to 3 m up (+Y)
    UV = np.zeros((1, 3, 2)); N = np.zeros((1, 3, 3))
    lo, hi = TI.clip_at(Pt, UV, N, np.array([2.4]), np.array(["plaster"]))
    assert lo["P"][:, :, 1].max() <= 2.4 + 1e-9 and hi["P"][:, :, 1].min() >= 2.4 - 1e-9
    area = lambda P: sum(0.5 * np.linalg.norm(np.cross(t[1] - t[0], t[2] - t[0])) for t in P)
    assert abs(area(lo["P"]) + area(hi["P"]) - area(Pt)) < 1e-9


@pytest.fixture
def board(tmp_path, monkeypatch):
    from forge.suite import bones
    places = tmp_path / "games" / "g" / "places"
    places.mkdir(parents=True)
    rows = [{"id": "a_inn", "kind": "roadside_service", "name": "A inn", "build": True, "params": {}},
            {"id": "b_inn", "kind": "roadside_service", "name": "B inn", "build": True, "params": {}},
            {"id": "c_hall", "kind": "civic", "name": "C hall", "build": True, "params": {}},
            {"id": "d_street", "kind": "town_street", "name": "D street", "build": False, "why_not": "a real town's street"}]
    (places / "register.json").write_text(json.dumps({"places": rows}))
    sig = {"template": "inn", "w": 10.0}
    (places / "register_built.json").write_text(json.dumps({
        "a_inn": {"state": "built", "kind": "roadside_service", "signature": sig, "failed_checks": []},
        "b_inn": {"state": "built", "kind": "roadside_service", "signature": dict(sig, w=10.2), "failed_checks": []},
        "c_hall": {"state": "built", "kind": "civic", "signature": {"x": 1}, "failed_checks": ["walk"]}}))
    monkeypatch.setattr(bones, "ROOT", tmp_path)
    monkeypatch.setattr(TI, "project_dir", lambda game: None)
    return bones


def test_the_board_counts_sameness_and_the_left_out(board):
    v = board.view({}, "g")
    assert v["counts"]["places"] == 3 and v["counts"]["checks_failed"] == 1
    assert v["counts"]["same_pairs"] == 1 and v["same"][0]["rule_broken"]          # two inns in two places, all but alike
    assert any(g["why"].startswith("a real town") for g in v["left_out"]["groups"])


def test_flags_go_beside_the_register_and_approve_all_skips_flagged_and_failed(board, tmp_path):
    reg_before = (tmp_path / "games/g/places/register.json").read_text()
    assert not board.flag({}, "g", "a_inn", "", "Claude Opus")["ok"]              # a flag needs its line
    assert board.flag({}, "g", "a_inn", "door faces the wall", "Claude Opus")["ok"]
    r = board.approve_all({}, "g", "Claude Opus")
    d = json.loads((tmp_path / "games/g/places/register_flags.json").read_text())
    assert set(d["approved"]) == {"b_inn"} and "a_inn" in d["flags"] and r["held"]
    assert (tmp_path / "games/g/places/register.json").read_text() == reg_before  # never into the register
    assert board.unflag({}, "g", "a_inn", "Claude Opus")["ok"]
