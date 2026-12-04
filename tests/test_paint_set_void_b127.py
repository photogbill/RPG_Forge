"""BUILD 127 Part 1: an interior's set says void where nothing is drawn (its background), and the forge's line-up check
takes void there as it takes sky; a pixel drawn as void where the depth is not empty is no fault either. Synthetic."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image

from forge.ops import paint_set

LEGEND = {"floor": [0, 140, 140], "sky_or_void": [0, 0, 0], "void": [60, 0, 90]}


def make_interior(d: Path, w: int = 64, h: int = 32, empty_as: list | None = None) -> Path:
    d.mkdir(parents=True, exist_ok=True)
    col = np.full((h, w, 3), [204, 214, 224], np.uint8)
    col[h // 2:] = [120, 90, 60]
    what = np.zeros((h, w, 3), np.uint8)
    what[: h // 2] = empty_as or [60, 0, 90]           # the empty top: void (an interior's background)
    what[h // 2:] = [0, 140, 140]
    what[h // 2:, :8] = [60, 0, 90]                    # drawn ground outside the room: void, with depth
    q = np.zeros((h, w), np.uint16)
    q[h // 2:] = 30000
    rg = np.zeros((h, w, 3), np.uint8)
    rg[..., 0] = q >> 8
    rg[..., 1] = q & 255
    Image.fromarray(col).save(d / "colour.png")
    Image.fromarray(what).save(d / "what.png")
    Image.fromarray(rg).save(d / "depth_rg.png")
    (d / "set.json").write_text(json.dumps({"place": "p", "set": d.name, "size": [w, h], "legend": LEGEND, "people_visible": 0,
                                            "camera": "walk", "view": "interior"}), encoding="utf-8")
    return d


def test_void_where_nothing_is_drawn_lines_up(tmp_path):
    c = paint_set.finish_set(make_interior(tmp_path / "p" / "walk_open_01"))
    assert c["ok"], c["problems"]
    assert c["lines_up"]["empty_depth_not_sky_in_what"] == 0


def test_floor_where_nothing_is_drawn_is_still_caught(tmp_path):
    c = paint_set.finish_set(make_interior(tmp_path / "p" / "walk_01", empty_as=[0, 140, 140]))
    assert not c["ok"]
