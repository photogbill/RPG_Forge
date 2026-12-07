"""BUILD 134: the overnight place builder's decisions (no Blender)."""
from forge import placesrun as pr


def reg(*rows):
    return {"places": [dict(r, order=i) for i, r in enumerate(rows)]}


def test_script_for_variant_first():
    kinds = {"underground": "u_v1.py", "underground:show_cave": "cave_v1.py"}
    assert pr.script_for({"kind": "underground", "params": {"variant": "show_cave"}}, kinds) == "cave_v1.py"
    assert pr.script_for({"kind": "underground", "params": {"variant": "silo"}}, kinds) == "u_v1.py"
    assert pr.script_for({"kind": "civic", "params": {}}, kinds) == ""


def test_todo_proofs_first_and_skips_built_and_failed():
    r = reg({"id": "a", "kind": "k", "build": True}, {"id": "b", "kind": "k", "build": True, "proof": True},
            {"id": "c", "kind": "k", "build": True}, {"id": "d", "kind": "k", "build": False},
            {"id": "e", "kind": "z", "build": True})
    built = {"c": {"state": "built"}}
    now, waiting = pr.todo(r, built, {"k": "k_v1.py"})
    assert [x["id"] for x in now] == ["b", "a"]
    assert [x["id"] for x in waiting] == ["e"]
    built["a"] = {"state": "failed"}
    assert [x["id"] for x in pr.todo(r, built, {"k": "k_v1.py"})[0]] == ["b"]
    assert [x["id"] for x in pr.todo(r, built, {"k": "k_v1.py"}, retry_failed=True)[0]] == ["b", "a"]


def test_recover_once_then_fail():
    built = {"a": {"state": "running", "pid": 999999, "attempts": 1}, "b": {"state": "running", "pid": 1, "attempts": 2}}
    moved = pr.recover(built, alive_fn=lambda pid: False)
    assert set(moved) == {"a", "b"}
    assert built["a"]["state"] == "todo" and built["b"]["state"] == "failed"


def test_lookalike():
    built = {"x": {"kind": "k", "state": "built", "signature": {"w": 10, "d": 8, "region": "brick"}},
             "y": {"kind": "k", "state": "built", "signature": {"w": 20, "d": 16, "region": "wood"}}}
    assert pr.nearest_lookalike("new", "k", {"w": 10.5, "d": 8, "region": "brick"}, built)[0] == "x"
    assert pr.signature_distance({"w": 1}, {"w": 1}) == 0


def test_rebuilt_once_with_a_newer_script():
    r = reg({"id": "a", "kind": "k", "build": True})
    built = {"a": {"state": "built", "failed_checks": ["walk"], "script": "k_v1.py"}}
    assert [x["id"] for x in pr.todo(r, built, {"k": "k_v1.py"})[0]] == []
    assert [x["id"] for x in pr.todo(r, built, {"k": "k_v2.py"})[0]] == ["a"]
    built["a"]["rebuilt"] = "k_v1.py -> k_v2.py"
    assert [x["id"] for x in pr.todo(r, built, {"k": "k_v3.py"})[0]] == []
