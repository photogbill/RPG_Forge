"""BUILD 131 Part 5 — the story board checks itself: pacing, every side quest opens something, the lock, places by era."""
from __future__ import annotations

from forge.suite import storycheck as S


def _b(i, kind, region="r", **kw):
    return {"id": f"b{i}", "title": f"beat {i}", "region": region, "order": i, "kind": kind, "words": "", **kw}


def test_three_quiet_beats_in_a_row_and_four_loud_are_flagged_two_and_three_are_not():
    ok = [_b(0, "dialogue"), _b(1, "dialogue"), _b(2, "fight"), _b(3, "fight"), _b(4, "chase"), _b(5, "date")]
    assert S.pacing(ok) == []
    bad = [_b(0, "dialogue"), _b(1, "skit"), _b(2, "footage"), _b(3, "fight"), _b(4, "fight"), _b(5, "chase"), _b(6, "boss")]
    f = S.pacing(bad)
    assert [(x["kind"], x["count"]) for x in f] == [("quiet", 3), ("loud", 4)]


def test_beats_with_no_order_are_not_on_a_path():
    assert S.pacing([{**_b(i, "dialogue"), "order": None} for i in range(6)]) == []


def test_a_side_quest_must_open_something_and_experience_alone_is_not_something():
    f = S.rewards([{"id": "q1", "title": "Fetch", "optional": True, "unlocks": []},
                   {"id": "q2", "title": "Gift", "optional": True, "unlocks": ["gear"]},
                   {"id": "m1", "title": "Main", "optional": False, "unlocks": []}])
    assert [x["id"] for x in f] == ["q1"]


def test_the_lock_flags_an_adult_scene_that_can_start_with_a_child_present():
    beats = [{"id": "s1", "title": "late", "tags": ["adult"], "people": ["a", "kid"]},
             {"id": "s2", "title": "later", "tags": ["adult"], "people": ["a"]}]
    r = S.lock(beats, {"kid": ["child"], "minx": ["child_presenting"]})
    assert [x["id"] for x in r["flags"]] == ["s1"] and r["adult_beats"] == 2 and r["young"] == ["kid", "minx"]


def test_a_person_there_in_one_era_and_not_the_next_is_named():
    places = [{"id": "town", "name": "Town", "eras": ["peace", "war"]}]
    beats = [{"id": "q1", "place": "town", "era": "peace", "people": ["ann", "bo"]},
             {"id": "q2", "place": "town", "era": "war", "people": ["bo"]}]
    r = S.eras(places, beats)
    assert [g["who"] for g in r["gone"]] == ["ann"] and r["table"]["town"]["war"]["people"] == ["bo"]


def test_storycheck_names_no_game():
    from pathlib import Path
    low = Path(S.__file__).read_text(encoding="utf-8").lower()
    assert not any(w in low for w in ("turing", "linden", "sarah", "valkyrie"))
