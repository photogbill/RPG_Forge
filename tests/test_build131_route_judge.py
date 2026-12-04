"""BUILD 131 Part 2 — the right route for each thing, and a picture judged before the card."""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw

from forge.threed import gate, judge, route, world


def _e(words, kind="prop", tier="small_prop", **kw):
    return {"id": "x", "kind": kind, "tier": tier, "words": words, **kw}


# ------------------------------------------------------------------------------------------------ routes
def test_flat_lettered_and_glass_are_read_from_the_noun_not_any_word():
    assert route.guess(_e("a faded concert poster, sun-bleached"))["route"] == "flat"
    assert route.guess(_e("a framed photograph of a lake"))["route"] == "flat"
    assert route.guess(_e("a diner specials board, chalk on black"))["route"] == "lettered"
    assert route.guess(_e("a glass display case with old knives"))["route"] == "glass"
    assert route.guess(_e("a convenience store's cooler doors"))["route"] == "glass"
    assert route.guess(_e("a painting easel with a canvas on it"))["route"] == "card"      # an easel, not a painting
    assert route.guess(_e("a wooden cutting board"))["route"] == "card"                   # not every board is lettered
    assert route.guess(_e("a tall man", kind="body", tier="named"))["route"] == "card"


def test_the_style_opening_is_not_the_noun_and_glass_fronts_and_paper_notes_are_caught():
    assert route.guess(_e("Fantastic realism, hyperrealistic, high definition, highly detailed. A glass pitcher of lemonade "
                          "with two tall glasses on a tray"))["route"] == "glass"
    assert route.guess(_e("Fantastic Realism. A single glass-fronted steel display cabinet holding gloves"))["route"] == "glass"
    assert route.guess(_e("Fantastic Realism. A single small glass-topped display pedestal of dark steel"))["route"] == "glass"
    assert route.guess(_e("Fantastic Realism. A single sheet of lined paper taped to a steel door, a handwritten list"))["route"] == "lettered"
    assert route.guess(_e("Fantastic Realism. A single walk-in shower with a clear glass screen"))["route"] == "glass"
    assert route.guess(_e("Fantastic Realism. A single steel tool cabinet"))["route"] == "card"


def test_a_poster_pinned_to_a_wall_is_the_poster_and_signage_the_card_makes_is_asked_blank():
    assert route.guess(_e("Fantastic Realism. A single concert poster pinned to a painted wall with brass thumbtacks"))["route"] == "flat"
    assert route.guess(_e("Fantastic Realism. A single rock band poster held to a painted wall with blue tape"))["route"] == "flat"
    w, notes = judge.words_fix("an end-cap display of charcoal under a hand-lettered sign", _e(""))
    assert "no lettering" in w and notes
    w, _ = judge.words_fix("a shop sign", _e("", lettering="baked"))
    assert "no lettering" not in w


def test_the_entry_overrules_the_guess_and_baked_lettering_keeps_the_card():
    assert route.guess(_e("a faded poster", route="card"))["by"] == "entry"
    assert route.guess(_e("a menu board", lettering="baked"))["route"] == "card"


def test_normalise_says_the_route_and_the_colour_plan_out_loud():
    e = world.normalise({"id": "case_1", "kind": "prop", "words": "a glass display case"})
    assert e["route"] == "glass" and "glass" in e["route_why"]
    d = world.normalise({"id": "box_1", "kind": "prop", "words": "a black metal ammunition box"})
    assert d["lift_stop"] == 1 and d["match_colours"] and d["colour_plan_why"]
    s = world.normalise({"id": "sh_1", "kind": "prop", "words": "a grocery shelf of canned goods"})
    assert s["match_colours"] and not s["lift_stop"]
    k = world.normalise({"id": "box_2", "kind": "prop", "words": "a black box", "lift_stop": 0})
    assert k["lift_stop"] == 0


# ------------------------------------------------------------------------------------------------ words
def test_a_body_loses_busy_hands_walking_and_what_stands_beside_it():
    w, notes = judge.words_fix("a police deputy holding a rifle, walking, standing beside a patrol car, brown uniform",
                               _e("", kind="body", tier="named"))
    low = w.lower()
    assert "holding" not in low and "rifle" not in low and "walking" not in low and "patrol car" not in low
    assert "empty hands" in low and "both feet on the ground" in low and "brown uniform" in low
    assert len(notes) == 3


def test_an_entry_may_keep_its_hands_busy_and_a_cane_is_never_taken():
    w, _ = judge.words_fix("an old man with a cane", _e("", kind="body", tier="named"))
    assert "cane" in w
    w, _ = judge.words_fix("a woman holding a tray", _e("", kind="body", tier="named", hands="busy"))
    assert "holding a tray" in w


def test_a_hand_prop_loses_its_sling_and_black_is_asked_as_charcoal():
    w, notes = judge.words_fix("a black bolt-action rifle with a sling, side view", _e("", tier="hand_prop"))
    low = w.lower()
    assert "with a sling" not in low and "no sling" in low and "charcoal grey" in low and "evenly lit" in low
    assert notes


# ------------------------------------------------------------------------------------------------ the picture
def _pic(draw) -> Image.Image:
    im = Image.new("RGB", (320, 320), (240, 240, 240))
    draw(ImageDraw.Draw(im))
    return im


def test_one_thing_whole_passes_two_things_or_cut_off_is_made_again():
    one = _pic(lambda d: d.rectangle([110, 60, 210, 260], fill=(90, 60, 40)))
    assert judge.picture(one, _e("a crate"))["ok"]
    two = _pic(lambda d: (d.rectangle([30, 80, 130, 260], fill=(90, 60, 40)), d.rectangle([190, 80, 290, 260], fill=(90, 60, 40))))
    r = judge.picture(two, _e("a crate"))
    assert not r["ok"] and any("alone" in ln and "Made again" in ln for ln in r["lines"])
    assert judge.picture(two, _e("a pair of crates"))["ok"]                     # the words ask for two
    cut = _pic(lambda d: d.rectangle([0, 0, 200, 260], fill=(90, 60, 40)))
    assert not judge.picture(cut, _e("a crate"))["ok"]


def _figure(feet_apart: int) -> Image.Image:
    def draw(d):
        d.ellipse([145, 30, 175, 60], fill=(60, 50, 45))
        d.rectangle([140, 60, 180, 170], fill=(60, 50, 45))
        d.line([(150, 170), (160 - feet_apart // 2, 290)], fill=(60, 50, 45), width=14)
        d.line([(170, 170), (160 + feet_apart // 2, 290)], fill=(60, 50, 45), width=14)
    return _pic(draw)


def test_a_body_mid_stride_is_made_again_and_one_standing_passes():
    body = _e("a man", kind="body", tier="named")
    assert judge.picture(_figure(30), body)["ok"]
    r = judge.picture(_figure(150), body)
    assert not r["ok"] and r["measures"]["stride"] > 0.3
    assert judge.picture(_figure(150), {**body, "pose": "walking"})["ok"]


def test_the_gate_judges_a_thing_with_the_judge_alone():
    two = _pic(lambda d: (d.rectangle([30, 80, 130, 260], fill=(90, 60, 40)), d.rectangle([190, 80, 290, 260], fill=(90, 60, 40))))
    j = gate.judge(two, {"id": "x", "kind": "prop", "words": "a crate"})
    assert not j["ok"] and j["expects"] == {} and any("Made again" in ln for ln in j["lines"])


def test_lift_brightens_the_thing_and_leaves_the_background(tmp_path):
    src = tmp_path / "d.png"
    _pic(lambda d: d.rectangle([100, 100, 220, 220], fill=(30, 30, 30))).save(src)
    judge.lift(src, tmp_path / "l.png", 1.0)
    a = np.asarray(Image.open(tmp_path / "l.png"))
    assert 42 <= a[160, 160, 0] <= 48 and tuple(a[10, 10]) == (240, 240, 240)     # one stop: sRGB 30 -> 45


def test_route_and_judge_name_no_game():
    from pathlib import Path
    for m in (route, judge):
        low = Path(m.__file__).read_text(encoding="utf-8").lower()
        assert not any(w in low for w in ("turing", "linden", "sarah", "valkyrie"))


def test_what_a_glass_case_holds_is_read_from_its_words():
    assert route.contents_words("Fantastic Realism. A single short glass display case of rifle scopes, binoculars and "
                                "red-dot sights, each set on a small felt riser") == "rifle scopes, binoculars and red-dot sights"
    assert "stun gloves" in route.contents_words("A single glass-fronted steel display cabinet holding prototype stun gloves")
    assert route.contents_words("A single empty glass display case") is None
