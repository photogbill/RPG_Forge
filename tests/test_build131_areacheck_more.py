"""BUILD 131 Part 7 — every area checked: scale, stretch, grounding, clipping, sharpness, the look, finished."""
from __future__ import annotations

from forge.threed import areacheck_more as A

R = {"reference_height_m": 1.7, "scale_ranges_m": {"door": {"height": [1.95, 2.6]}, "chair": {"height": [0.7, 1.15]},
                                                    "car": {"length": [3.4, 5.8]}},
     "stretch_max": 1.35, "ground_tol_share": 0.03, "sink_ok": ["rock"], "clip_tol_share": 0.15,
     "sharp_soft_of_median": 0.4, "screen_px_wide": 3840, "uv_use": 0.7}


def _row(i, label, w=1.0, d=1.0, h=1.0, box=None, min_y=0.0, tex=1024 * 1024, area=4.0, at=(0.0, 0.0), turn=0.0):
    return {"id": i, "label": label, "model": i, "at": at, "w": box[0] if box else w, "d": box[1] if box else d, "turn": turn,
            "box": box or (0, 0, 0), "dims": {"w": max(w, d), "d": min(w, d), "h": h, "min_y": min_y, "area": area, "tex_px": tex}}


def test_scale_flags_a_chair_at_the_waist_and_a_door_a_person_ducks_through():
    r = A.check_scale([_row("chair_1", "a chair", h=1.6), _row("door_1", "a door", h=1.6), _row("car_1", "a car", w=4.5, d=1.8)], R)
    ids = sorted(f["id"] for f in r["flags"])
    # BUILD 135 Part 0: one flag a thing (the door misses its range and a person ducks: one flag, both reasons)
    assert ids == ["chair_1", "door_1"] and r["ok"] is False
    assert "ducks" in next(f["why"] for f in r["flags"] if f["id"] == "door_1")


def test_stretch_flags_a_model_fitted_unevenly_to_its_box():
    ok = _row("a", "crate", w=1.0, d=1.0, h=1.0, box=(1.05, 0.98, 1.0))
    bad = _row("b", "crate", w=1.0, d=1.0, h=1.0, box=(2.0, 1.0, 1.0))
    r = A.check_stretch([ok, bad], R)
    assert [f["id"] for f in r["flags"]] == ["b"]


def test_grounding_floating_and_sunk_but_a_rock_may_sink():
    r = A.check_grounding([_row("crate", "crate", min_y=0.2), _row("box", "box", min_y=-0.2), _row("rock", "rock", min_y=-0.2),
                           _row("fine", "fine", min_y=0.0)], R)
    assert sorted(f["id"] for f in r["flags"]) == ["box", "crate"]


def test_clipping_two_things_standing_inside_each_other():
    a = {"id": "a", "at": (0.0, 0.0), "w": 2.0, "d": 2.0, "turn": 0.0}
    b = {"id": "b", "at": (0.5, 0.0), "w": 1.0, "d": 1.0, "turn": 30.0}
    c = {"id": "c", "at": (5.0, 0.0), "w": 1.0, "d": 1.0, "turn": 0.0}
    r = A.check_clipping([a, b, c], R)
    assert [(f["id"], f["with"]) for f in r["flags"]] == [("a", "b")]


def test_sharpness_flags_a_model_much_softer_than_its_neighbours():
    rows = [_row(f"n{i}", "crate", tex=1024 * 1024, area=4.0) for i in range(5)] + [_row("soft", "crate", tex=128 * 128, area=4.0)]
    r = A.check_sharpness(rows, R, 20.0)
    assert [f["id"] for f in r["flags"]] == ["soft"] and r["median_px_m"] > 0


def test_the_look_and_finished_say_what_is_missing_and_what_is_not_measured():
    r = A.check_look(["x/look_dusk.png"], ["dusk", "night"])
    assert r["ok"] is False and "1 of 2" in r["line"] and "not measured" in r["line"]
    assert A.check_look([], None)["ok"] is None
    f = A.check_finished(None, [{"file_exists": True}])
    assert f["ok"] is False and "no signature" in f["line"]
    assert A.check_finished("sig", [{"file_exists": True}])["ok"] is True


def test_scale_is_measured_as_placed_and_a_label_does_not_decide_the_kind():
    bike = _row("bike_1", "the bike", w=7.4, d=2.0, h=4.0, box=(2.2, 0.9, 1.2))      # a model out of the forge at any size
    fire = {**_row("aug_campfire", "the fire of the tent city", h=0.9), "box": (1.0, 1.0, 0.9)}
    r = A.check_scale([bike, fire], {**R, "scale_ranges_m": {**R["scale_ranges_m"], "bike": {"height": [0.6, 1.3]},
                                                              "tent": {"height": [1.2, 3.8]}}})
    assert r["ok"] is True and r["line"].startswith("Scale: 1 things")
