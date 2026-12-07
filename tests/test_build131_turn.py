"""BUILD 131 Part 1d — a body made turned a quarter is turned back by rule from its shoulders, feet and face."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

from forge.threed import body_turn
from forge.threed.meshio import Glb

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_build131_hold import _pts  # noqa: E402
from test_world_build39 import box_mesh  # noqa: E402


def _person(front=(0, 0, 1)):
    """A blocky person, 1.7 m, facing +z: shoulders along x, toes and nose forward."""
    f = np.array(front, float)
    side = np.array([f[2], 0, -f[0]])                                  # along the shoulders
    def at(x, y, z):                                                   # x across, z forward, in the person's own frame
        return tuple(x * side + np.array([0, y, 0]) + z * f)
    def size(x, y, z):
        return tuple(abs(x * side) + np.array([0, y, 0]) + abs(z * f))
    parts = [box_mesh(size(0.44, 0.55, 0.22), at=at(0, 0.90, 0)),         # chest (each box stands on its y)
             box_mesh(size(0.36, 0.84, 0.18), at=at(0, 0.06, 0)),         # legs
             box_mesh(size(0.36, 0.06, 0.28), at=at(0, 0.00, 0.06)),      # feet, toes forward
             box_mesh(size(0.10, 0.08, 0.10), at=at(0, 1.45, 0)),         # neck
             box_mesh(size(0.18, 0.18, 0.20), at=at(0, 1.53, 0.02)),      # head
             box_mesh(size(0.04, 0.05, 0.05), at=at(0, 1.58, 0.13))]      # nose
    return _pts(parts)


def test_a_body_facing_the_front_is_left_alone():
    f = body_turn.facing(_person((0, 0, 1)))
    assert f["front"] == "+z" and f["turn_deg"] == 0


def test_a_body_turned_a_quarter_is_read_and_the_turn_brings_it_back():
    P = _person((1, 0, 0))                                               # its front is its side
    f = body_turn.facing(P)
    assert f["front"] == "+x" and f["turn_deg"] == -90 and f["sure"] > 0.5
    back = P @ body_turn._rot_y(f["turn_deg"]).T
    assert body_turn.facing(back)["front"] == "+z"
    assert body_turn.facing(_person((-1, 0, 0)))["turn_deg"] == 90


def test_a_coat_as_deep_as_it_is_wide_is_not_guessed():
    P = _pts([box_mesh((0.4, 1.7, 0.38), at=(0, 0.85, 0))])
    assert body_turn.facing(P)["front"] is None


def test_the_turn_is_baked_into_the_file(tmp_path):
    P = _person((1, 0, 0))
    g = Glb.new()
    F = np.arange(len(P) - len(P) % 3).reshape(-1, 3)
    g.add_mesh_node(P, F, np.zeros((len(P), 2)), {"name": "m"}, "body")
    src = tmp_path / "b.glb"
    g.save(src)
    body_turn.turn_glb(src, tmp_path / "t.glb", -90)
    Q = Glb.load(tmp_path / "t.glb").mesh()["P"]
    assert np.ptp(Q[:, 0]) > np.ptp(Q[:, 2])                             # shoulders along x now
