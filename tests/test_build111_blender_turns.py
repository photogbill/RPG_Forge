"""BUILD 111 A7: Blender takes turns (forge/blenderrun.py). No Blender is started: the turns are tested on their own.

The scratch folder is beside the forge (out/_selftest/, or FORGE_TEST_TMP if set), never the system temp on C:."""
import os
import shutil
import time
from pathlib import Path

import pytest

from forge import blenderrun

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def base():
    d = Path(os.environ.get("FORGE_TEST_TMP") or (ROOT / "out" / "_selftest")) / f"turns_{os.getpid()}_{time.time_ns()}"
    d.mkdir(parents=True)
    yield d
    shutil.rmtree(d, ignore_errors=True)


def test_two_at_once_then_the_third_waits_and_says_so(base):
    said = []
    alive = lambda pid: pid in (101, 102)                     # noqa: E731
    blenderrun.take_turn(base, "a", "lane 02", limit=2, say=said.append, alive=alive)
    blenderrun._set_turn(base, "a", 101)
    blenderrun.take_turn(base, "b", "lane 03", limit=2, say=said.append, alive=alive)
    blenderrun._set_turn(base, "b", 102)
    with pytest.raises(blenderrun.RunError, match="no Blender turn came free"):
        blenderrun.take_turn(base, "c", "lane 05", limit=2, wait_minutes=0.0005, poll=0.01, say=said.append, alive=alive)
    assert any("2 Blender run(s) already going" in s and "lane 02" in s for s in said)


def test_a_finished_blender_frees_its_turn(base):
    alive = lambda pid: pid == 201                           # noqa: E731
    blenderrun.take_turn(base, "a", limit=2, alive=alive)
    blenderrun._set_turn(base, "a", 201)
    blenderrun.take_turn(base, "b", limit=2, alive=alive)
    blenderrun._set_turn(base, "b", 999)                     # this one has ended
    blenderrun.take_turn(base, "c", limit=2, wait_minutes=0.001, poll=0.01, alive=alive, say=lambda m: None)
    ids = [t["id"] for t in blenderrun._live(blenderrun._read_turns(base), alive)]
    assert ids == ["a", "c"]
    blenderrun._set_turn(base, "a", None)
    assert [t["id"] for t in blenderrun._read_turns(base)] == ["c"]


def test_a_reserved_turn_counts_until_it_gets_a_process(base):
    blenderrun.take_turn(base, "a", limit=1, alive=lambda p: False)
    with pytest.raises(blenderrun.RunError):
        blenderrun.take_turn(base, "b", limit=1, wait_minutes=0.0005, poll=0.01, alive=lambda p: False, say=lambda m: None)


def test_at_once_reads_forge_json_lanes():
    assert blenderrun.at_once({"lanes": {"blender_at_once": 3}}) == 3
    assert blenderrun.at_once({"lanes": {}}) == 2
    assert blenderrun.at_once({"lanes": {"blender_at_once": "x"}}) == 2
    assert blenderrun.at_once({"lanes": {"blender_at_once": 0}}) == 1
