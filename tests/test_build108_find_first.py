"""BUILD 108 Parts 2, 4 and 5: the route for a thing (found → rule → generate), read from its words; a stand-in is never a
pick; the polish list keeps the person's choices when it is written again."""
from __future__ import annotations

import json
import os
import uuid
from pathlib import Path

import pytest

from forge.threed import find_first, polish

ROOT = Path(__file__).resolve().parents[1]


def e(words, kind="prop", tier="small_prop", size=None, eid="t"):
    return {"id": eid, "kind": kind, "tier": tier, "words": "Fantastic Realism, Hyperrealistic. " + words,
            "real_size_m": size or {}}


@pytest.mark.parametrize("words,family,standin", [
    ("A single stack of five weathered wooden shipping pallets leaning against nothing, grey with age.", "pallet", True),
    ("A single run of low residential chain-link fence, chest high, galvanised wire mesh.", "fence", False),
    ("A single yellow radiation warning placard with the black trefoil on a steel post, bent.", "sign", False),
    ("A single kitchen rack of black cast-iron cookware: skillets from tiny to huge.", "shelving", True),
    ("A single old wooden bar stool with a round seat worn pale.", "chair", False),
    ("A single 1950s steel shell-back lawn chair, turquoise paint worn to bare metal.", "chair", True),
    ("A single school science lab bench with a black resin top, a gooseneck tap over a small sink, a rack of test tubes.",
     "bench", True),
])
def test_the_family_and_whether_it_is_only_a_stand_in(words, family, standin):
    r = find_first.rule_for(e(words))
    assert r and r[0] == family
    assert bool(r[2]) is standin, r[2]


@pytest.mark.parametrize("words", [
    "A single old table radio in a rounded walnut case with a cloth speaker front.",
    "A single rough fence-line boulder of pale desert granite with a small brass marker.",
    "A single old bar pool table on heavy carved legs, the green felt worn pale.",
    "A single row of three coin-operated newspaper vending boxes in faded blue, red and yellow.",
])
def test_a_word_inside_the_name_is_not_the_thing(words):
    r = find_first.rule_for(e(words))
    assert r is None or r[0] not in ("table", "fence", "cardboard"), r


def test_people_and_buildings_are_never_rule_built():
    assert find_first.rule_for(e("A single wooden crate.", kind="body")) is None
    assert find_first.rule_for(e("A single wooden shed.", kind="building")) is None


def test_measures_become_settings():
    p = find_first.params_for(e("A single concrete jersey barrier.", size={"width": 2.0}), "jersey_barrier", {})
    assert p["length"] == 2.0
    p = find_first.params_for(e("A single yellow warning placard on a steel post, weathered.", size={"height": 2.1}), "sign", {})
    assert p["ground"] == [232, 196, 40] and abs(p["height"] + p["post_height"] - 2.1) < 1e-6 and p["wear"] > 0.5


def test_the_polish_list_keeps_the_persons_choices(monkeypatch):
    root = Path(os.environ.get("FORGE_TEST_TMP") or ROOT / "out" / "_selftest") / "b108_polish" / uuid.uuid4().hex[:8]
    root.mkdir(parents=True)
    monkeypatch.setattr(polish, "_root", lambda cfg, gid: root)
    rows = [{"id": "a", "what": "a crate", "where": "a town", "how": "stand-in", "status": "shown", "source": "rulekit/a",
             "licence": "MIT", "credit": None, "why": polish.WHY["stand-in"], "tier": "small_prop", "default_priority": 3},
            {"id": "b", "what": "a drum", "where": "a town", "how": "found", "status": "in the game", "source": "polyhaven/b",
             "licence": "CC0", "credit": None, "why": polish.WHY["found"], "tier": "small_prop", "default_priority": 3}]
    monkeypatch.setattr(polish, "lines", lambda cfg, gid: [dict(r) for r in rows])
    polish.write(None, "g", log=lambda *_: None)
    polish.choose(None, "g", "a", "William", priority=1)
    polish.choose(None, "g", "b", "William", keep=True)
    d = json.loads((root / "POLISH_LIST.json").read_text(encoding="utf-8"))
    assert [l["id"] for l in d["lines"]] == ["a"] and d["lines"][0]["priority"] == 1
    assert [l["id"] for l in d["kept"]] == ["b"]
    polish.write(None, "g", log=lambda *_: None)                     # written again: the choices stay
    d = json.loads((root / "POLISH_LIST.json").read_text(encoding="utf-8"))
    assert d["lines"][0]["priority"] == 1 and d["kept"][0]["id"] == "b"
    assert "Polish list" in (root / "POLISH_LIST.md").read_text(encoding="utf-8")
    with pytest.raises(ValueError):
        polish.choose(None, "g", "a", "William", priority=9)
    with pytest.raises(ValueError):
        polish.choose(None, "g", "a", "", priority=2)


def test_nothing_new_names_a_game():
    for mod in (find_first, polish):
        src = Path(mod.__file__).read_text(encoding="utf-8").lower()
        for word in ("turing", "linden", "sarah", "valkyrie"):
            assert word not in src, (mod.__name__, word)
