"""BUILD 123 — a house drawn at any angle, the forge's half: a `poly` solid (an upright prism over any polygon, its top
level or sloped by `tops`) passes the plan's check, a bad one is named; the compiler names the shape only where a plan
names it (an older plan never meets it); and, where a real Blender's Python is on this machine, a ring of angled wall
segments and a sloped ceiling compile into the stage model. Game-neutral."""
from __future__ import annotations

import json
import math
import os
import subprocess
from pathlib import Path

import pytest

from forge.threed import place

REPO = Path(__file__).resolve().parents[1]
BUILD_STAGE = REPO / "forge" / "threed" / "blender" / "build_stage.py"


def _segment(cx, cy, ri, ro, a0, a1):
    p = lambda r, a: [round(cx + r * math.cos(math.radians(a)), 4), round(cy + r * math.sin(math.radians(a)), 4)]
    return [p(ri, a0), p(ro, a0), p(ro, a1), p(ri, a1)]


def wing() -> dict:
    solids = []
    for i in range(10):                                   # ten straight segments of a curved wing
        a0, a1 = 150 + i * 6, 156 + i * 6
        solids.append({"id": f"wall_out_{i}", "mat": "stone", "poly": _segment(16, 0, 14.0, 14.5, a0, a1), "h": 2.4})
        solids.append({"id": f"ceiling_{i}", "mat": "timber", "poly": _segment(16, 0, 9.0, 14.5, a0, a1),
                       "z": 3.0, "tops": [3.2, 5.4, 5.4, 3.2]})
    solids.append({"id": "point", "mat": "stone", "poly": [[0, 0], [4, 0], [4, 6], [2, 9], [0, 6]], "h": 3.0,
                   "building": "house", "show": "inside"})
    return {"id": "drawn_wing", "name": "A drawn wing", "size": [30, 30],
            "solids": solids, "things": [{"id": "house", "kind": "building", "at": [2, 4], "enter": "plan-built"}],
            "anchors": {"start": [5, 5]}}


def test_polys_pass_the_check():
    assert place.check(wing()) == []


def test_a_bad_poly_is_named():
    p = wing()
    p["solids"] += [{"id": "two_corners", "mat": "stone", "poly": [[0, 0], [1, 0]], "h": 1},
                    {"id": "wrong_tops", "mat": "stone", "poly": [[0, 0], [1, 0], [1, 1]], "tops": [1, 2]},
                    {"id": "no_height", "mat": "stone", "poly": [[0, 0], [1, 0], [1, 1]]}]
    probs = place.check(p)
    assert any("two_corners" in x and "three or more" in x for x in probs)
    assert any("wrong_tops" in x and "one height per corner" in x for x in probs)
    assert any("no_height" in x and "height" in x for x in probs)


def test_the_shape_is_named_only_where_a_plan_names_it():
    src = BUILD_STAGE.read_text(encoding="utf-8")
    assert 'if "poly" in s:' in src and "def poly_prism(" in src
    assert src.index('if "poly" in s:') < src.index("cx, cy = centre(s)")     # before anything that reads a rect


def _blender_python():
    for p in (os.environ.get("FORGE_BPY"), "/home/claude/bpyenv/bin/python"):
        if p and Path(p).exists():
            try:
                subprocess.run([p, "-c", "import bpy"], check=True, capture_output=True, timeout=120)
                return p
            except Exception:
                continue
    return None


@pytest.mark.skipif(_blender_python() is None, reason="no Blender Python (bpy) on this machine")
def test_a_drawn_wing_compiles(tmp_path):
    py = _blender_python()
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps(wing()), encoding="utf-8")
    out = tmp_path / "wing.glb"
    r = subprocess.run([py, str(BUILD_STAGE), "--plan", str(plan), "--out", str(out)], capture_output=True, text=True, timeout=600)
    line = next((ln for ln in r.stdout.splitlines() if ln.startswith("STAGE ")), None)
    assert line is not None, r.stderr[-2000:]
    rep = json.loads(line[6:])
    assert out.exists() and rep["solids"] == 21 and rep["faces"] >= 21 * 6
