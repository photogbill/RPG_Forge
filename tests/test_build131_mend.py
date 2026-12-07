"""BUILD 131 Part 1 — mend before anyone looks: crumbs in the air taken off, near pieces closed onto the body, a real
part never touched; which way is up proposed by rule; the held list sorted by what each thing really waits for."""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from forge.threed import checks, meshio, mend
from forge.threed.meshio import Glb

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_world_build39 import box_mesh, save  # noqa: E402

HOUSE = box_mesh((3.0, 2.5, 3.0))


def _md5(p) -> str:
    return hashlib.md5(Path(p).read_bytes()).hexdigest()


def _loose(p) -> dict:
    return checks.run(p, None, "building", only=("loose",))["results"][0]


def test_crumbs_in_the_air_are_taken_off_and_the_model_as_made_is_kept(tmp_path):
    crumbs = [box_mesh((0.25, 0.25, 0.25), at=(x, 3.3, 0.0), sub=2) for x in (-0.8, 0.0, 0.8)]   # well clear of the roof
    src = save(tmp_path / "a.glb", [HOUSE, *crumbs])
    before = _md5(src)
    assert not _loose(src)["ok"]
    r = mend.mend_glb(src, tmp_path / "a__mended.glb")
    assert r["changed"] and r["ok"] and len(r["dropped"]) == 3 and not r["closed"] and not r["kept"]
    assert _md5(src) == before
    assert _loose(tmp_path / "a__mended.glb")["ok"]
    assert len(Glb.load(tmp_path / "a__mended.glb").mesh()["F"]) == len(HOUSE[1])
    assert r["words"][0].startswith("Mended: 3 crumbs removed")


def test_a_piece_a_hairs_breadth_off_the_body_is_closed_onto_it(tmp_path):
    sign = box_mesh((1.2, 0.8, 0.1), at=(0.0, 1.0, 1.5 + 0.05 + 0.18))      # a sign 18 cm off the wall (3.5% of the size)
    src = save(tmp_path / "b.glb", [HOUSE, sign])
    p = mend.plan_pieces(Glb.load(src).mesh(), mend.settings(None))
    assert [x["do"] for x in p["pieces"]] == ["close"]
    r = mend.mend_glb(src, tmp_path / "b__mended.glb")
    assert r["changed"] and r["ok"] and len(r["closed"]) == 1 and not r["dropped"]
    assert len(Glb.load(tmp_path / "b__mended.glb").mesh()["F"]) == len(HOUSE[1]) + len(sign[1])   # nothing taken off
    assert "closed onto the body" in r["words"][0]


def test_a_real_part_far_off_is_never_touched_and_nothing_is_written(tmp_path):
    handle = box_mesh((1.0, 1.0, 1.0), at=(0.0, 4.0, 0.0))                    # a big piece a metre over the roof
    src = save(tmp_path / "c.glb", [HOUSE, handle])
    r = mend.mend_glb(src, tmp_path / "c__mended.glb")
    assert not r["changed"] and not r["ok"] and len(r["kept"]) == 1
    assert not (tmp_path / "c__mended.glb").exists()
    assert r["words"][0].startswith("Not mended: a piece in the air") and "a real part" in r["words"][0]


def test_too_many_crumbs_together_are_left_for_a_person(tmp_path):
    crumbs = [box_mesh((0.22, 0.22, 0.22), at=(x, 3.3, z), sub=2) for x in (-1.0, -0.3, 0.4, 1.1) for z in (-1.0, 0.0, 1.0)]
    src = save(tmp_path / "d.glb", [HOUSE, *crumbs])
    s = mend.settings(None)
    p = mend.plan_pieces(Glb.load(src).mesh(), s)
    assert all(x["surface"] < s["mend_crumb_share"] for x in p["pieces"]) and p["too_many_crumbs"]
    assert all(x["do"] == "keep" for x in p["pieces"])


def _turned(parts, q):
    R = meshio.quat_matrix(q)
    return [(P @ R.T, F) for P, F in parts]


def test_up_a_thing_resting_on_its_edge_is_stood_on_its_base():
    crate = box_mesh((1.0, 0.6, 0.8))
    q = meshio.quat_between([0.0, 1.0, 0.0], [np.sin(np.radians(35)), np.cos(np.radians(35)), 0.0])
    (P, F), = _turned([crate], q)
    prop = mend.choose_up(P, F)
    R = meshio.quat_matrix(prop["rotation"])
    sc = mend.score_turn(P, F, R)
    assert sc["stable"] and sc["own_deg"] < 3 and sc["support"] > 0.9
    assert prop["why"][0].startswith("its centre of mass stands over")


def _tall_picture(tmp_path) -> Path:
    im = Image.new("RGB", (400, 400), (240, 240, 240))
    ImageDraw.Draw(im).rectangle([170, 40, 230, 360], fill=(60, 50, 40))       # a tall, narrow thing
    p = tmp_path / "pic.png"
    im.save(p)
    return p


def test_up_the_picture_breaks_a_tie_a_tall_thing_lying_down_is_stood_up(tmp_path):
    post = box_mesh((0.3, 1.6, 0.3))
    q = meshio.quat_between([0.0, 1.0, 0.0], [1.0, 0.0, 0.0])                   # lying on its side
    (P, F), = _turned([post], q)
    prop = mend.choose_up(P, F, _tall_picture(tmp_path))
    sc = mend.score_turn(P, F, meshio.quat_matrix(prop["rotation"]))
    assert sc["aspect"] > 3, prop["candidates"]
    assert prop["picture_aspect"] and prop["picture_aspect"] > 3


def _item(eid, kind="prop", **st):
    return {"id": eid, "kind": kind, "state": "held", "hold": False, "st": {"state": "held", **st}}


def test_the_held_list_says_what_each_thing_really_waits_for():
    loose = lambda rows: {"check": "loose", "ok": False, "loose": rows}  # noqa: E731
    items = [
        _item("bush", check_results=[loose([{"where": "in the air", "size": 0.15, "surface": 0.006}] * 3)], model_raw="x"),
        _item("pump", check_results=[loose([{"where": "in the air", "size": 0.3, "surface": 0.216}])], model_raw="x"),
        _item("doll", kind="body", check_results=[loose([{"where": "in the air", "size": 0.1, "surface": 0.004}])], model_raw="x"),
        _item("apple_tree", why=["Not looked at yet: the species sheet 'apple' has not been held beside its reference."]),
        _item("suv", check_results=[{"check": "size", "ok": False, "line": "Proportions: ..."}], model_raw="x"),
        _item("freezer", why=["This error means you ran out of memory on your GPU."]),
        _item("bike", check_results=[{"check": "thin", "ok": False, "line": "Thin parts: 23% ..."}], model_raw="x"),
        _item("mirror", check_results=[{"check": "glass", "ok": False, "line": "Blank glass: 34% ..."}], model_raw="x"),
        _item("scooter", check_results=[{"check": "level", "ok": False, "straighten": [0, 0, 0, 1],
                                         "line": "Sits level: which way is up isn't clear — it rests 26° off level"}], model_raw="x"),
    ]
    r = mend.sort_held(None, "g", items)
    g = r["groups"]
    assert g["crumbs"] == ["bush"] and g["part"] == ["pump", "doll"] and g["species"] == ["apple_tree"]
    assert g["size"] == ["suv"] and g["memory"] == ["freezer"] and g["up"] == ["scooter"]
    assert g["thin"] == ["bike"] and g["glass"] == ["mirror"] and not g["other"]
    assert "1 mend can put right" in r["line"] and "wait for their species look (not a fault)" in r["line"]


def test_mend_names_no_game():
    words = Path(mend.__file__).read_text(encoding="utf-8").lower()
    for w in ("turing", "linden", "sarah", "valkyrie"):
        assert w not in words


def test_a_big_piece_close_by_is_not_moved_a_person_looks(tmp_path):
    wing = box_mesh((3.0, 1.5, 3.0), at=(0.0, 0.8, 3.0 + 0.15))             # nearly as big as the house, 15 cm off it, in the air
    src = save(tmp_path / "e.glb", [HOUSE, wing])
    p = mend.plan_pieces(Glb.load(src).mesh(), mend.settings(None))
    assert p["pieces"] and all(r["do"] == "keep" for r in p["pieces"])


def test_a_second_pass_takes_what_the_first_one_loosened(tmp_path):
    # a crumb far over the roof makes the model look big; a speck just over the roof is then under the checks' "too small
    # to count" share of that size. Taking the crumb off shrinks the size, and the speck counts: the second pass takes it.
    crumb = box_mesh((0.25, 0.25, 0.25), at=(0.0, 8.0, 0.0), sub=2)
    speck = box_mesh((0.17, 0.17, 0.17), at=(0.6, 3.0, 0.6), sub=2)
    src = save(tmp_path / "f.glb", [HOUSE, crumb, speck])
    r = mend.mend_glb(src, tmp_path / "f__mended.glb")
    assert r["ok"] and r["changed"] and len(r["dropped"]) >= 2
    assert _loose(tmp_path / "f__mended.glb")["ok"]


def test_a_modelled_things_own_parts_are_never_held_nor_painted_orange(tmp_path):
    # a side panel a hair off the carcass, as a shelf model is built: image-to-3D's rule calls it a piece in the air
    panel = box_mesh((0.05, 2.0, 3.0), at=(1.6, 0.4, 0.0))
    src = save(tmp_path / "shelf.glb", [HOUSE, panel])
    as_made = checks.run(src, None, "prop", only=("loose",))["results"][0]
    by_hand = checks.run(src, None, "prop", only=("loose",), made_by_hand=True, out_picture=tmp_path / "c.png")["results"][0]
    assert not as_made["ok"]
    assert by_hand["ok"] and by_hand["made_by_hand"] and "not held" in by_hand["line"] and not by_hand.get("faces")


def test_the_picture_outline_stands_a_thing_up_that_the_widest_support_would_lay_down():
    """A table made upside down (top on the floor, legs in the air): its top is a wider support than its inset legs, so
    the support rules leave it upside down; its picture (top above, legs below) turns it over — and the picture wins."""
    parts = [box_mesh((1.0, 0.08, 0.6), at=(0.0, 0.0, 0.0))] + \
            [box_mesh((0.06, 0.7, 0.06), at=(x, 0.08, z)) for x in (-0.3, 0.3) for z in (-0.15, 0.15)]
    P = np.concatenate([q for q, _ in parts])
    F, base = [], 0
    for q, f in parts:
        F.append(f + base)
        base += len(q)
    F = np.concatenate(F)
    pic = Image.new("RGB", (400, 400), (235, 235, 235))
    d = ImageDraw.Draw(pic)
    d.rectangle([60, 110, 340, 132], fill=(60, 50, 40))                   # the top, seen from the side
    for x in (130, 262):
        d.rectangle([x, 132, x + 10, 330], fill=(60, 50, 40))             # the legs below it
    plain = mend.choose_up(P, F, None)
    seen = mend.choose_up(P, F, pic)
    assert plain["choice"] != "y-"                                        # the support rules alone leave it upside down
    assert seen["choice"] == "y-" and "outline" in seen["why"][0]
