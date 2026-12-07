"""BUILD 137 Part 4 — plain boxes by rule: a chest freezer, an ice-cream chest, a bargain bin, a mop bucket.

Image-to-3D ran out of memory on these four even on the hybrid lane; they are boxes, so the rule kit builds them on the
processor in seconds, at the size asked. No Blender, no graphics card.
"""
from __future__ import annotations

import pytest

from forge.threed import rulekit


@pytest.mark.parametrize("family,params,axis,want", [
    ("chest", {"width": 1.1, "kind": "freezer"}, "width", 1.1),
    ("chest", {"width": 1.2, "kind": "ice_cream"}, "width", 1.2),
    ("display_bin", {"width": 1.0, "kind": "plywood"}, "width", 1.0),
    ("mop_bucket", {"height": 1.2}, "height", 1.2),
])
def test_the_box_families_build_at_the_size_asked(tmp_path, family, params, axis, want):
    rep = rulekit.make(family, tmp_path / family, name=family, seed=3, params=params, picture=False)
    assert (tmp_path / family / f"{family}.glb").exists()
    assert rep["size_m"][axis] == pytest.approx(want, rel=0.08)
    assert "Not generated" in rep["lines"][0]


def test_the_families_are_listed():
    for f in ("chest", "display_bin", "mop_bucket"):
        assert f in rulekit.FAMILIES


def test_an_ice_cream_chest_has_glass_lids_and_a_freezer_does_not(tmp_path):
    a = rulekit.make("chest", tmp_path / "a", name="a", seed=1, params={"kind": "ice_cream"}, picture=False)
    b = rulekit.make("chest", tmp_path / "b", name="b", seed=1, params={"kind": "freezer"}, picture=False)
    assert "glass" in a["lines"][0] and "glass" not in b["lines"][0]
