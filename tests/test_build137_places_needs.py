"""BUILD 137 Parts 1 and 2 — what each place needs, found first.

A built place's needs.json: fixtures with their sizes taken from the stage, dressing by floor area and era, an empty section
for a writer; then delivered first, the shelf second, proposals last (never queued). No Blender, no graphics card.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from forge import placesneeds as pn


def _place(tmp_path, pid, kind, params, rooms, marks=(), walkable=None, script="x_v1.py"):
    d = tmp_path / "out" / "places_run" / "g1" / pid
    d.mkdir(parents=True, exist_ok=True)
    (d / "spec.json").write_text(json.dumps({"id": pid, "kind": kind, "params": params, "script": script, "name": pid}))
    area = sum((r["rect"][2] - r["rect"][0]) * (r["rect"][3] - r["rect"][1]) for r in rooms)
    (d / "stage.json").write_text(json.dumps({"id": pid, "rooms": rooms, "marks": list(marks), "doors": [],
                                              "walkable_m2": walkable if walkable is not None else area, "state": "built"}))
    return d


def _cfg(tmp_path):
    (tmp_path / "games" / "g1" / "places").mkdir(parents=True, exist_ok=True)
    (tmp_path / "games" / "g1" / "wanted_3d").mkdir(parents=True, exist_ok=True)
    return {"_root": str(tmp_path), "paths": {"games": str(tmp_path / "games"), "out": str(tmp_path / "out"),
                                              "jobs": str(tmp_path / "jobs")}, "allow_external_paths": True}


def _room(name, x0, y0, x1, y1, h=3.0, kind="room"):
    return {"name": name, "rect": [x0, y0, x1, y1], "z": 0, "h": h, "kind": kind}


def test_fixtures_come_with_their_size_capped_by_the_room():
    rules = pn.load_rules()
    stage = {"rooms": [_room("front", 0, 0, 10, 8, h=1.9), _room("back", 0, 8, 10, 12), _room("restroom", 10, 0, 12, 4)],
             "marks": [{"what": "pump islands", "count": 2}]}
    fx, src = pn.fixtures(rules, "roadside_service", "gas_station", stage)
    by = {r["slot"]: r for r in fx}
    assert by["fuel_pump"]["count"] == 4                                  # two a pump island, two islands
    assert by["drinks_cooler"]["size_m"]["height"] == pytest.approx(1.6)  # 2.1 m asked, the room is 1.9 m: capped
    assert "capped" in by["drinks_cooler"]["fit"]
    assert by["shop_gondola"]["count"] == 4                              # 4 per 100 m² of an 80 m² front: 3.2 -> 4
    assert by["toilet"]["count"] == 1 and "rules roadside_service:gas_station" == src


def test_a_kind_script_may_declare_its_own_slots(tmp_path, monkeypatch):
    k = tmp_path / "kinds"
    k.mkdir()
    (k / "shed_v9.py").write_text('FIXTURES = {"*": [{"slot": "anvil", "what": "an anvil", "per": "place", "n": 2, '
                                  '"size": [0.8, 0.4, 0.8]}]}\nprint("never run")\n')
    monkeypatch.setattr(pn, "KINDS_DIR", k)
    fx, src = pn.fixtures(pn.load_rules(), "industry", "foundry", {"rooms": [], "marks": []}, "shed_v9.py")
    assert [r["slot"] for r in fx] == ["anvil"] and fx[0]["count"] == 2 and "shed_v9.py" in src


def test_dressing_follows_floor_area_and_era():
    rules = pn.load_rules()
    shop = {"rooms": [_room("front", 0, 0, 10, 6)], "walkable_m2": 60}
    hall = {"rooms": [_room("foundry hall", 0, 0, 160, 100, h=12, kind="hall")], "walkable_m2": 16000}
    a = pn.dressing(rules, "roadside_service", "general_store", shop, ["peace"])
    b = pn.dressing(rules, "industry", "foundry", hall, ["peace"])
    assert a["placements"]["peace"] < 40 < b["placements"]["peace"]       # a 60 m² shop and a 16,000 m² hall differ
    w = pn.dressing(rules, "industry", "foundry", hall, ["peace", "war", "after"])
    assert w["placements"]["war"] > w["placements"]["peace"]
    assert any(f["family"] == "ruin_debris" for f in w["families"])
    assert any(f["family"] == "war_kit" for f in w["families"])


def test_crossing_halls_are_counted_once():
    rooms = [_room("row 1", 0, 0, 100, 10), _room("line 1", 0, 0, 10, 100)]
    assert pn.union_m2(rooms) == pytest.approx(1900)                       # not 2000


def test_outdoor_ground_is_capped_by_its_class():
    rules = pn.load_rules()
    d = pn.dressing(rules, "roadside_service", "gas_station", {"rooms": [_room("front", 0, 0, 10, 10)], "walkable_m2": 5100},
                    ["peace"])
    fc = next(a for a in d["areas"] if a["class"] == "forecourt")
    assert fc["m2"] == 600 and fc["capped_from_m2"] == 5000


class _FakeFinder(pn.Finder):
    def __init__(self, delivered, shelf):
        from forge.threed import shelf_match
        self.sm, self.cfg, self.game, self.log = shelf_match, {}, "g1", print
        self.towns = {}

        def m(key, mid, size, name=None, **kw):
            return {"key": key, "id": mid, "name": name or mid.replace("_", " "), "size": size,
                    "_words": {"id": set(shelf_match.words_of(mid.replace("_", " "))), "tags": set()}, **kw}
        self.delivered = [m(f"delivered/{i}", i, s) for i, s in delivered]
        self.shelf = [m(f"shelf/{i}", i, s, licence="CC0", source="polyhaven") for i, s in shelf]


def test_find_first_delivered_then_shelf_then_propose():
    f = _FakeFinder([("lm_fuel_pump", {"height": 1.9}), ("theatre_seat_row", {"width": 5.0})],
                    [("steel_shelving_unit", {"width": 1.8, "height": 2.0})])
    a = pn.find_need(f, "a fuel pump on its island", "pump", {"width": 0.9, "depth": 0.6, "height": 1.9}, 3, 1.6, ["fuel", "pump"])
    assert a["route"] == "delivered" and a["models"][0]["id"] == "lm_fuel_pump"
    b = pn.find_need(f, "steel stock-room shelving", "shelving", {"width": 1.8, "depth": 0.6, "height": 2.0}, 3, 1.6,
                     ["stock", "shelving"])
    assert b["route"] == "propose"                      # 'stock' is not in the shelf model's name: never a guess
    b2 = pn.find_need(f, "steel shelving", "shelving", {"width": 1.8, "depth": 0.6, "height": 2.0}, 3, 1.6, ["shelving"])
    assert b2["route"] == "shelf" and b2["models"][0]["licence"] == "CC0"
    c = pn.find_need(f, "stool", "stool", {"width": 0.5, "depth": 0.5, "height": 0.6}, 1, 3.0, ["stool"])
    assert c["route"] == "propose"                      # a seat row is not a stool, whatever the synonyms say
    d = pn.find_need(f, "a fuel pump", "pump", {"height": 9.0}, 3, 1.6, ["fuel", "pump"])
    assert d["route"] == "propose"                      # the right name at the wrong size is not reused


def test_a_run_writes_needs_beside_each_place_and_queues_nothing(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path)
    _place(tmp_path, "town_gas", "roadside_service", {"template": "gas_station", "town": "town"},
           [_room("front", 0, 0, 10, 8), _room("back", 0, 8, 10, 12), _room("restroom", 10, 0, 12, 4)],
           marks=[{"what": "pump islands", "count": 2}], walkable=900)
    _place(tmp_path, "town_square", "civic", {"hall": "memorial_square"}, [], marks=[{"what": "plinth for the statue"}],
           walkable=2000)
    (tmp_path / "games" / "g1" / "places" / "register.json").write_text(json.dumps({"places": [
        {"id": "town_gas", "name": "Town — Gas station", "eras": ["Peace"], "real_place": "Town, Somestate", "source": "list"},
        {"id": "town_square", "name": "Town — the square with the statue", "eras": [], "real_place": "", "source": "list"}]}))
    monkeypatch.setattr(pn.Finder, "_delivered", lambda self: [])
    monkeypatch.setattr(pn.Finder, "_shelf", lambda self: [])
    rep = pn.run(cfg, "g1", log_=lambda *a: None)
    nd = json.loads((tmp_path / "out" / "places_run" / "g1" / "town_gas" / "needs.json").read_text())
    assert nd["fixtures"]["slots"] and nd["dressing"]["families"]
    t = nd["this_place_and_no_other"]
    assert t["things"] == [] and t["register_sentence"] == "Town — Gas station"
    sq = json.loads((tmp_path / "out" / "places_run" / "g1" / "town_square" / "needs.json").read_text())
    hero = next(r for r in sq["fixtures"]["slots"] if r["slot"] == "memorial_statue")
    assert hero["route"] == "for_writer"
    props = sorted(p.name for p in (tmp_path / "games" / "g1" / "wanted_3d").glob("_b137_proposals_*.json"))
    assert props == ["_b137_proposals_somestate.json", "_b137_proposals_town.json"]
    ents = json.loads((tmp_path / "games" / "g1" / "wanted_3d" / "_b137_proposals_somestate.json").read_text())["entries"]
    assert ents and all(e["id"].startswith("b137_") and e["_b137"]["draft"] for e in ents)
    assert not any("memorial_statue" in e["id"] for es in [ents] for e in es)       # a hero is never proposed
    from forge.threed import world
    assert world.load(cfg, "g1")[0] == []                                            # nothing reached the world list
    assert rep["proposals"] > 0 and rep["hours"] > 0
    assert (tmp_path / "out" / "places_needs" / "g1" / "REPORT.md").exists()
