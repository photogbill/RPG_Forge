"""BUILD 131 Part 3 — review by the sheet: flags read from the checks, a page as sheets, everything except a few, and the
owner's "safe to approve unseen" setting (off by default, his alone)."""
from __future__ import annotations

from PIL import Image

import pytest

from forge.suite import approve_all, reviewsheet as rs

GOOD = ["Sits level: 0.0° off level — passes (the limit is 2°).",
        "Colours hold: 105% of its picture's brightness, 62% of its contrast — passes."]


def test_flags_say_what_a_person_should_glance_at():
    f = dict(rs.flags({"checks": ["Mended: 3 crumbs removed (0.6% of the surface). The model as made is kept beside it."] + GOOD}))
    assert any(k.startswith("3 crumbs removed") and v for k, v in f.items())
    assert f["level 0.0°"] is False and f["colour 105%"] is False
    f = dict(rs.flags({"checks": ["Colours hold: 45% as bright as its picture in the middle — held back."], "commercial_ok": False}))
    assert f["colour 45%"] and f["licence?"]
    f = dict(rs.flags({"checks": ["Route: “menu board” carries lettering — built by rule (lettered_sign)"]}))
    assert f["built by rule"] is False


def test_a_page_is_drawn_numbered_with_its_flags(tmp_path):
    pic = tmp_path / "c.png"
    Image.new("RGB", (300, 200), (120, 90, 60)).save(pic)
    rows = [{"n": i + 1, "id": f"t{i}", "label": f"thing_{i}", "picture": str(pic) if i % 2 else None,
             "flags": [("colour 99%", False), ("mended", True)]} for i in range(7)]
    out = rs.draw(rows, tmp_path / "s.jpg", "review: 1-7 of 7")
    im = Image.open(out)
    assert im.size[0] == 6 * 220 and im.size[1] > 2 * 220


def test_everything_except_a_few(monkeypatch):
    monkeypatch.setattr(approve_all, "review_plan", lambda cfg, gid, state=None: {"models": ["a", "b", "c", "d"]})
    assert rs.resolve_ids({}, "g", "review", None, ["b", "d"]) == ["a", "c"]
    assert rs.resolve_ids({}, "g", "review", ["a", "b"], ["b"]) == ["a"]
    assert rs.resolve_ids({}, "g", "review", None, None) is None


def test_safe_unseen_is_off_by_default_and_only_the_owner_may_switch_it(tmp_path, monkeypatch):
    from forge.threed import world
    monkeypatch.setattr(world, "games_dir", lambda cfg: tmp_path)
    (tmp_path / "g").mkdir()
    monkeypatch.setattr(approve_all, "setting", lambda cfg, gid: {"for": "Owner", "on": True})
    assert rs.safe_setting({}, "g")["on"] is False
    rows = [{"id": "x", "tier": "small_prop", "flags": [("colour 99%", False)], "checks": GOOD}]
    assert rs.safe_ids({}, "g", rows) == []
    with pytest.raises(approve_all.ApproveRefused):
        rs.set_safe({}, "g", True, "Claude Fable")
    rs.set_safe({}, "g", True, "Owner")
    assert rs.safe_ids({}, "g", rows) == ["x"]
    rows.append({"id": "y", "tier": "small_prop", "flags": [("mended", True)], "checks": ["Mended: 1 crumb removed."] + GOOD})
    rows.append({"id": "z", "tier": "building", "flags": [], "checks": GOOD})
    assert rs.safe_ids({}, "g", rows) == ["x"]
