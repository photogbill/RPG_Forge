"""BUILD 135 Part 1 — the compiler fits a plan's thing by its height when its real size is a height."""
from __future__ import annotations

import json

from forge.threed import place as P


def _setup(tmp_path):
    places = tmp_path / "places"; places.mkdir()
    wanted = tmp_path / "wanted_3d"; wanted.mkdir()
    (wanted / "town.json").write_text(json.dumps({"entries": [
        {"id": "bins", "real_size_m": {"height": 1.1}}, {"id": "table", "real_size_m": {"width": 1.2}}]}), encoding="utf-8")
    pp = places / "town.place.json"
    return pp


def test_a_thing_whose_world_entry_is_a_height_is_fitted_by_height(tmp_path):
    pp = _setup(tmp_path)
    place = {"id": "town", "things": [
        {"id": "bins_1", "kind": "prop", "model": "bins", "at": [1, 1], "size_m": {"width": 0.7}},
        {"id": "table_1", "kind": "prop", "model": "table", "at": [2, 2], "size_m": {"width": 1.2}},
        {"id": "hoop", "kind": "prop", "model": "hoop_m", "at": [3, 3], "size_m": {"height": 3.0}},
        {"id": "van", "kind": "vehicle", "model": "bins", "at": [4, 4], "size_m": {"height": 1.8}},
        {"id": "pole", "kind": "prop", "model": "x", "at": [5, 5], "size_m": {"height": 9.0}, "fit": "body"}]}
    out = {t["id"]: t for t in P.with_height_fits(place, pp)["things"]}
    assert out["bins_1"]["fit"] == "height" and out["bins_1"]["size_m"]["height"] == 1.1      # its world entry: a height
    assert "fit" not in out["table_1"]                                                         # sized by its width
    assert out["hoop"]["fit"] == "height"                                                      # the plan: a height only
    assert "fit" not in out["van"]                                                             # never a vehicle
    assert out["pole"]["fit"] == "body"                                                        # a fit already set is kept
    assert P._box(out["bins_1"])[2] == 1.1 and place["things"][0].get("fit") is None           # the plan is not changed
