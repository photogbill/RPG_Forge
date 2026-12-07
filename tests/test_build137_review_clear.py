"""BUILD 137 Part 5 — Review can be cleared.

Set aside (signed, undoable, the folder kept); older tries leave by themselves when a newer one is approved; a check
picture a try; refused twice for the same wrong shape leaves the words route; and the page says why a picture is missing.
No graphics card, nothing generated.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest


def _cfg(tmp_path, gid="g1"):
    (tmp_path / "games" / gid / "wanted_3d").mkdir(parents=True, exist_ok=True)
    return {"_root": str(tmp_path), "threed": {"out_root": str(tmp_path / "out" / "3d")},
            "paths": {"games": str(tmp_path / "games"), "out": str(tmp_path / "out"), "jobs": str(tmp_path / "jobs")},
            "allow_external_paths": True}


@pytest.fixture
def env(tmp_path, monkeypatch):
    from forge import config as cfgmod
    from forge.suite import settings, threed
    from forge.threed import motions
    monkeypatch.setattr(settings, "PATH", tmp_path / "local" / "suite.json")
    monkeypatch.setattr(cfgmod, "ROOT", tmp_path)
    monkeypatch.delenv("FORGE_IDENTITY", raising=False)
    monkeypatch.setattr(motions, "refuse_test_dances", lambda paths: None)
    monkeypatch.setattr(threed, "_sign", lambda *a, **k: None)
    cfg = _cfg(tmp_path)
    (tmp_path / "games" / "g1" / "approvals.json").write_text(json.dumps(
        {"assistant_may_approve": True, "assistants": ["Claude Fable"], "for": "William"}), encoding="utf-8")
    return cfg


def _try(tmp_path, who, n, stamp, state="waiting", pic=None):
    from forge.suite import threed
    model = tmp_path / "out" / "3d" / "world" / "g1" / who / f"{who}_{n}.glb"
    model.parent.mkdir(parents=True, exist_ok=True)
    model.write_bytes(b"glTF")
    tid = f"world-{who}-{n}-{stamp}"
    t = {"id": tid, "who": who, "kind": "prop", "from": "world", "world_id": who, "created": f"2026-12-0{n}T10:00:00",
         "t_ns": n * 10 ** 18, "licence_keys": ["forge_rulekit"], "urls": {},
         "steps": {"body": {"state": "done", "model": model.relative_to(tmp_path).as_posix()}},
         "check_picture": pic, "review": {"state": state, "by": "the world queue", "at": "2026-12-04T10:00:00"}}
    threed._write(threed.tdir({"paths": {"games": str(tmp_path / "games")}}, "g1") / "tries" / who / f"{tid}.json", t)
    return tid


def test_set_aside_takes_a_try_off_the_page_keeps_it_and_undoes(tmp_path, env):
    from forge.suite import approve_all, review_clear, threed
    tid = _try(tmp_path, "crate", 1, "1201100000")
    r = review_clear.set_aside(env, "g1", [tid], "a test of a tool", "Claude Fable")
    assert r["by"] == "Claude Fable, for William" and len(r["done"]) == 1
    t = threed.load_try(env, "g1", tid)
    assert t["review"]["state"] == "set_aside" and t["review"]["why"] == "a test of a tool"
    assert [x["id"] for x in threed.review_list(env, "g1")["waiting"]] == []          # off the page, still on disk
    with pytest.raises(threed.ThreeDRefused, match="set aside"):
        threed.decide(env, "g1", tid, "approve", "Claude Fable")
    u = approve_all.undo(env, "g1", r["done"][0]["uid"], "Claude Fable")
    assert u["ok"] and threed.load_try(env, "g1", tid)["review"]["state"] == "waiting"
    assert not approve_all.undo(env, "g1", r["done"][0]["uid"], "Claude Fable")["ok"]  # once only


def test_set_aside_needs_a_reason_and_an_approver(tmp_path, env):
    from forge.suite import approve_all, review_clear
    tid = _try(tmp_path, "crate", 1, "1201100000")
    with pytest.raises(approve_all.ApproveRefused):
        review_clear.set_aside(env, "g1", [tid], "", "Claude Fable")
    with pytest.raises(approve_all.ApproveRefused):
        review_clear.set_aside(env, "g1", [tid], "why", "Claude Opus")       # not named by the setting, no concurrence


def test_approving_a_newer_try_sets_the_older_aside_but_never_a_newer_one(tmp_path, env):
    from forge.suite import review_clear, threed
    old = _try(tmp_path, "lamp", 1, "1201100000")
    mid = _try(tmp_path, "lamp", 2, "1202100000")
    new = _try(tmp_path, "lamp", 3, "1203100000")
    r = threed.decide(env, "g1", mid, "approve", "Claude Fable")
    assert "1 older try of it set aside" in r["message"]
    assert threed.load_try(env, "g1", old)["review"]["state"] == "set_aside"
    assert threed.load_try(env, "g1", old)["review"]["why"] == f"superseded by {mid}"
    assert threed.load_try(env, "g1", new)["review"]["state"] == "waiting"           # newer: may be the better one
    assert review_clear.superseded(env, "g1") == []


def test_superseded_from_before_are_found_and_cleared(tmp_path, env):
    from forge.suite import review_clear, threed
    old = _try(tmp_path, "cup", 1, "1201100000")
    win = _try(tmp_path, "cup", 2, "1202100000", state="approved")
    threed._write(threed.tdir(env, "g1") / "approved.json", {"prop/cup": {"try": win, "files": [], "delivered": None}})
    rows = review_clear.superseded(env, "g1")
    assert rows == [{"id": old, "key": "prop/cup", "by_try": win}]
    r = review_clear.clear_superseded(env, "g1", "Claude Fable")
    assert [x["id"] for x in r["done"]] == [old]
    assert threed.load_try(env, "g1", old)["review"]["why"] == f"superseded by {win}"


def test_approve_everything_does_not_approve_an_older_try_over_the_newer(tmp_path, env):
    from forge.suite import approve_all, threed
    old = _try(tmp_path, "jug", 1, "1201100000")
    new = _try(tmp_path, "jug", 2, "1202100000")
    approve_all.review_approve_all(env, "g1", "Claude Fable")
    appr = threed._read(threed.tdir(env, "g1") / "approved.json", {})
    assert appr["prop/jug"]["try"] == new
    assert threed.load_try(env, "g1", old)["review"]["state"] == "set_aside"


def test_a_try_keeps_its_own_check_picture(tmp_path, env):
    from forge.suite import review_clear
    src = tmp_path / "out" / "3d" / "world" / "g1" / "lamp" / "checks.png"
    src.parent.mkdir(parents=True, exist_ok=True)
    src.write_bytes(b"first")
    a = review_clear.keep_check_picture(env, "g1", "lamp", "world-lamp-1-1201100000", "out/3d/world/g1/lamp/checks.png")
    src.write_bytes(b"second")                      # the next try writes over the thing's picture
    b = review_clear.keep_check_picture(env, "g1", "lamp", "world-lamp-2-1202100000", str(src))
    assert a != b and (tmp_path / a).read_bytes() == b"first" and (tmp_path / b).read_bytes() == b"second"
    assert "/_try_checks/lamp/" in a


def test_the_page_says_why_a_picture_is_missing_or_shared(tmp_path, env):
    from forge.suite import threed
    from forge.threed import world
    shared = "out/3d/world/g1/vase/checks.png"
    (tmp_path / shared).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / shared).write_bytes(b"png")
    a = _try(tmp_path, "vase", 1, "1201100000", pic=shared)
    b = _try(tmp_path, "vase", 2, "1202100000", pic=shared)
    gone = _try(tmp_path, "rug", 1, "1201100000", pic="out/3d/world/g1/rug/checks.png")
    world.write_state(env, "g1", "rug", {"state": "held", "tries": 3})
    (world.item_dir(env, "g1", "rug")).mkdir(parents=True, exist_ok=True)
    (world.item_dir(env, "g1", "rug") / "REPORT.txt").write_text(
        "rug (prop): HELD\n\nHeld back because:\n  - Route: it is glass.\n", encoding="utf-8")
    items = {x["id"]: x for x in threed.review_list(env, "g1")["waiting"]}
    assert "not this try's own" in items[a]["check_picture_note"] and "not this try's own" in items[b]["check_picture_note"]
    assert items[gone]["check_picture"] is None
    note = items[gone]["check_picture_note"]
    assert "made again after this try (now try 3" in note and "Route: it is glass" in note


def test_refused_twice_for_one_wrong_shape_leaves_the_words_route(tmp_path, env):
    from forge.suite import review_clear, threed
    from forge.threed import route, world
    t1 = _try(tmp_path, "rifle", 1, "1201100000")
    t2 = _try(tmp_path, "rifle", 2, "1202100000")
    r1 = review_clear.refuse_shape(env, "g1", t1, "an AK pattern", "Claude Fable")
    assert not r1["off_words"] and threed.load_try(env, "g1", t1)["review"]["state"] == "rejected"
    r2 = review_clear.refuse_shape(env, "g1", t2, "An AK-pattern", "Claude Fable")    # the same shape, worded loosely
    assert r2["off_words"] and r2["refusals_same_shape"] == 2
    (tmp_path / "games" / "g1" / "wanted_3d" / "list.json").write_text(json.dumps({"entries": [
        {"id": "rifle", "kind": "prop", "words": "A rifle on a plain background."},
        {"id": "pistol", "kind": "prop", "words": "A pistol on a plain background."}]}), encoding="utf-8")
    es = {e["id"]: e for e in world.load(env, "g1")[0]}
    assert es["rifle"]["route"] == "off_words" and es["pistol"]["route"] == "card"
    held = route.make(env, "g1", es["rifle"], tmp_path / "x")
    assert held["state"] == "held" and "Words won't fix the shape" in held["why"][0]
    assert route.preview(list(es.values()))["counts"]["off_words"] == 1


def test_a_shelf_pick_beats_off_words_and_a_list_can_be_marked(tmp_path, env):
    from forge.suite import review_clear
    from forge.threed import route, world
    r = review_clear.mark_off_words(env, "g1", [{"id": "dog", "next": "picture"}, "child"], "Claude Fable",
                                    "refused twice for the same wrong shape (a judged list)")
    assert r["done"] == ["dog", "child"]
    assert review_clear.off_words(env, "g1")["dog"]["next"] == "picture"
    e = world.normalise({"id": "dog", "kind": "body", "words": "A dog.", "off_words": review_clear.off_words(env, "g1")["dog"]})
    assert route.guess(e)["route"] == "off_words" and "a person's picture" in route.off_words_reason(e)[0]
    s = world.normalise({"id": "dog", "kind": "prop", "from_shelf": "k", "off_words": {"off_words": True}})
    assert route.guess(s)["route"] == "card"
    with pytest.raises(Exception):
        review_clear.mark_off_words(env, "g1", [{"id": "x", "next": "teleport"}], "Claude Fable", "why")
    review_clear.unmark_off_words(env, "g1", ["child"], "Claude Fable")
    assert "child" not in review_clear.off_words(env, "g1")
