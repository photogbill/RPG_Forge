"""BUILD 131 Part 1c — a hand prop's grip point and pointing direction, from its shape."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

from forge.threed import hold

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_world_build39 import box_mesh  # noqa: E402


def _pts(parts) -> np.ndarray:
    P = np.concatenate([p for p, _ in parts])
    F, base = [], 0
    for p, f in parts:
        F.append(f + base)
        base += len(p)
    return hold._area_points(P, np.concatenate(F))


def test_a_gun_points_down_its_barrel_and_is_held_by_the_grip_under_the_rear():
    barrel = box_mesh((0.6, 0.03, 0.03), at=(0.35, 0.10, 0.0))          # thin, along +x, the muzzle at x = 0.65
    receiver = box_mesh((0.30, 0.10, 0.06), at=(-0.05, 0.05, 0.0))
    stock = box_mesh((0.25, 0.12, 0.05), at=(-0.32, 0.04, 0.0))
    grip = box_mesh((0.05, 0.14, 0.04), at=(-0.12, -0.12, 0.0))         # hangs below the rear
    h = hold.measure_points(_pts([barrel, receiver, stock, grip]), gun=True)
    assert h["kind"] == "gun" and h["points"][0] > 0.9                  # towards +x, the muzzle
    assert h["grip"][0] < 0.0 and h["grip"][1] < 0.04                   # in the rear half, below the barrel line
    assert h["up"][1] > 0.5 and 0.8 < h["length_m"] < 1.2


def test_a_hammer_points_to_its_head_and_is_held_near_the_end_of_its_handle():
    handle = box_mesh((0.03, 0.30, 0.03), at=(0.0, 0.0, 0.0))           # thin, from y 0 to 0.30
    head = box_mesh((0.12, 0.04, 0.04), at=(0.0, 0.30, 0.0))
    h = hold.measure_points(_pts([handle, head]), gun=False)
    assert h["kind"] == "tool" and h["points"][1] > 0.9 and h["grip"][1] < 0.15


def test_a_violin_bow_is_not_a_gun_and_a_crossbow_is():
    assert not hold.GUN.search("violin with its bow") and not hold.GUN.search("rescue brick")
    assert hold.GUN.search("hunting crossbow") and hold.GUN.search("battle rifle")


def test_a_shotgun_with_no_pistol_grip_is_held_at_the_trigger_not_the_butt():
    barrel = box_mesh((0.6, 0.03, 0.03), at=(0.35, 0.10, 0.0))
    receiver = box_mesh((0.25, 0.07, 0.05), at=(-0.05, 0.08, 0.0))
    stock = box_mesh((0.30, 0.16, 0.05), at=(-0.33, 0.02, 0.0))         # the stock drops lowest; nothing hangs below
    h = hold.measure_points(_pts([barrel, receiver, stock]), gun=True)
    assert h["points"][0] > 0.9
    assert -0.35 < h["grip"][0] < 0.0                                   # in from the butt (x = -0.48), not on it


def test_a_hand_prop_given_only_a_width_is_sized_by_its_long_side():
    from forge.threed import world
    assert world.size_of({"tier": "hand_prop", "real_size_m": {"width": 0.86}}) == {"length": 0.86}
    assert world.size_of({"tier": "hand_prop", "real_size_m": {"height": 0.3}}) == {"height": 0.3}
    assert world.size_of({"tier": "large_prop", "real_size_m": {"width": 2.0}}) == {"width": 2.0}
