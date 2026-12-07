"""BUILD 135 Part 0 — the scale check measured as the stage draws a thing, and a kind read from whole words."""
from __future__ import annotations

import json
from pathlib import Path

from forge.threed import areacheck_more as A

RULES = json.loads((Path(__file__).resolve().parents[1] / "forge" / "threed" / "area_rules.json").read_text(encoding="utf-8"))["measured"]
EVEN = {**RULES, "stage_fit": "even", "reference_height_m": 1.75}
RANGES = RULES["scale_ranges_m"]


def _k(i, label="", model=None):
    return A.kind_of({"id": i, "model": model or i, "label": label}, RANGES, RULES)


def test_a_cart_is_not_a_car_and_cardboard_is_not_a_car():
    assert _k("in_011_lm_hs_tea_cart") is None
    assert _k("dz_010_lm_back_cardboard") is None
    assert _k("buick_car") == "car"


def test_next_door_flower_beds_and_bike_racks_are_not_doors_beds_or_bikes():
    assert _k("bins_next_door", "the next-door bins", "lm_wheeled_bins") is None
    assert _k("bed_next_door", "a flower bed", "linden_mills_court_flower_bed") is None
    assert _k("dz_046_lm_raised_beds") is None
    assert _k("dz_167_lm_civic_bike_rack") is None
    assert _k("back_door", "the back door") == "door"


def test_a_modifier_word_and_a_kind_of_two_words():
    assert _k("in_023_lm_gx_counter_rack") is None                 # a rack on the counter
    assert _k("in_019_lm_uw_stool_fan") is None                    # a fan on a stool
    assert _k("in_010_lm_ac_lab_bench") == "workbench"
    assert _k("kids_bike", "a kid's bike", "linden_mills_court_kids_bike") == "kids bike"
    assert _k("mailboxes", "the court's cluster mailbox", "lm_mailbox_cluster") == "cluster mailbox"
    assert _k("rifle_wall", "the rifle wall on the back wall behind the counter", "lm_rifle_wall") is None


def _row(i, model_whd, box, plan=None, real=None, kind="prop", fit=None, label=""):
    w, d, h = model_whd
    dims = {"w": max(w, d), "d": min(w, d), "h": h, "min_y": 0.0, "area": 1.0, "tex_px": 0}
    srow = {"id": i, "kind": kind, "box_m": list(box), **({"fit": fit} if fit else {})}
    return {"id": i, "model": i, "label": label, "at": (0, 0), "w": box[0], "d": box[1], "turn": 0, "src": "plan",
            "box": (box[0], box[1], 0), "dims": dims, "placed": A.placed_dims(dims, srow, EVEN),
            "plan_size": plan or {}, "real_size": real, "box_given": False}


def test_placed_like_the_stage_evenly_by_the_longest_ground_side_or_by_height():
    p = A.placed_dims({"w": 2.63, "d": 1.2, "h": 2.07}, {"box_m": [1.2, 1.2, 1.0], "kind": "prop"}, EVEN)
    assert abs(p["w"] - 1.2) < 1e-6 and abs(p["h"] - 2.07 * 1.2 / 2.63) < 1e-6 and p["by"] == "ground"
    t = A.placed_dims({"w": 4.0, "d": 4.0, "h": 8.0}, {"box_m": [4, 4, 12.0], "kind": "tree"}, EVEN)
    assert abs(t["h"] - 12.0) < 1e-6
    assert A.placed_dims({"w": 1, "d": 1, "h": 1}, {"box_m": [1, 1, 1]}, RULES) is None       # a game that did not say


def test_the_kids_bike_drawn_right_passes_and_the_bins_drawn_half_height_fail():
    bike = _row("kids_bike", (2.63, 1.2, 2.07), (1.2, 1.2, 1.0), label="a kid's bike")       # its own box 2 m high: drawn 0.94
    bins = _row("bins_next_door", (1.34, 1.09, 1.1), (0.66, 0.66, 1.1), plan={"height": 1.1})  # drawn 0.54 m high
    r = A.check_scale([bike, bins], EVEN)
    assert [f["id"] for f in r["flags"]] == ["bins_next_door"]
    assert "drawn 0.54 m high, the plan says 1.10 m" in r["flags"][0]["why"]
    assert r["line"].startswith("Scale: 2 things measured as the stage draws them; 1 out of range")


def test_a_world_entry_height_is_a_ruler_when_the_plan_gives_none():
    sign = _row("dz_071_lm_stop_sign", (1.09, 0.46, 2.6), (0.4, 0.3, 1.0), real={"height": 2.6})
    r = A.check_scale([sign], EVEN)
    assert r["ok"] is False and "its world entry says 2.60 m" in r["flags"][0]["why"]


def test_stretch_on_an_even_stage_is_standing_out_of_a_box_the_plan_gave():
    fence = _row("dz_059_court_privacy", (2.4, 1.36, 1.4), (2.4, 0.15, 1.0))
    fence["box_given"] = True
    guess = _row("picket_a1", (2.4, 0.1, 1.0), (2.4, 2.4, 1.0))         # square box: its depth is a guess, not measured
    r = A.check_stretch([fence, guess], EVEN)
    assert [f["id"] for f in r["flags"]] == ["dz_059_court_privacy"] and r["line"].startswith("Stretch: none — the stage fits")


def test_a_coffee_table_and_a_drafting_stool_have_their_own_heights():
    assert _k("in_014_lm_bh_coffee_table") == "coffee table"
    assert _k("in_014_lm_sw_drafting_stool") == "tall stool"
    assert _k("in_024_lm_bh_kitchen_table") == "table"


def _crow(i, at, dims, box, kind="prop", room="", turn=0.0):
    srow = {"id": i, "kind": kind, "box_m": list(box)}
    return {"id": i, "at": at, "w": box[0], "d": box[1], "turn": turn, "src": "plan", "room": room, "kind": kind, "stage": srow,
            "dims": dims, "placed": A.placed_dims(dims, srow, EVEN)}


def _dims(x, z, h, base=None):
    b = base or [-x / 2, x / 2, -z / 2, z / 2]
    return {"w": max(x, z), "d": min(x, z), "h": h, "min_y": 0, "area": 1, "tex_px": 0, "x": x, "z": z, "base": b}


def test_clipping_is_measured_on_what_stands_on_the_ground():
    # a tree's crown over a bench is not clipping; its trunk would be
    tree = _crow("tree", (0.0, 0.0), _dims(4, 4, 8, base=[-0.3, 0.3, -0.3, 0.3]), (4, 4, 8), kind="tree")
    bench = _crow("bench", (1.2, 0.0), _dims(1.5, 0.5, 0.9), (1.5, 0.5, 0.9))
    rug = _crow("rug", (0.0, 3.0), _dims(2, 1.5, 0.05), (2, 1.5, 0.05))
    table = _crow("table", (0.0, 3.0), _dims(1.2, 0.6, 0.45), (1.2, 0.6, 0.45))
    r = A.check_clipping(A.drawn_footprints([tree, bench, rug, table]), EVEN)
    assert r["ok"] is True and "as drawn" in r["line"]


def test_a_model_deeper_than_its_box_clips_and_a_wall_between_rooms_does_not():
    van = _crow("van", (0.0, 0.0), _dims(2.0, 5.0, 1.8), (2.0, 5.0, 1.8))
    pole = _crow("pole", (0.9, 0.0), _dims(0.4, 0.4, 9.0), (0.4, 0.4, 9.0))
    inside = _crow("cabinet", (5.0, 0.0), _dims(1.0, 0.5, 1.9), (1.0, 0.5, 1.9), room="classroom")
    outside = _crow("bike_rack", (5.2, 0.0), _dims(1.8, 0.5, 1.0), (1.8, 0.5, 1.0))
    r = A.check_clipping(A.drawn_footprints([van, pole, inside, outside]), EVEN)
    assert [(f["id"], f["with"]) for f in r["flags"]] == [("van", "pole")]
