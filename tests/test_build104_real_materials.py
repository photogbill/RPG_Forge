"""BUILD 104 — real materials on made models: classes from words, both routes, the guard, resume, Review."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from forge.materials import realmat, realmat_run
from forge.threed.meshio import Glb

ROOT = Path(__file__).resolve().parents[1]


# ------------------------------------------------------------------------------------------------ a model and a shelf
def _box_model(path: Path, colour=(0.92, 0.92, 0.9), metal=1.0, size=64) -> Path:
    """A 1 m upright slab (front and back faces) with its own colour, a flat normal map and ORM saying metal."""
    P = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [0, 0, -0.1], [1, 0, -0.1], [1, 1, -0.1], [0, 1, -0.1]], float)
    F = np.array([[0, 1, 2], [0, 2, 3], [5, 4, 7], [5, 7, 6]])
    UV = np.array([[0.02, 0.48], [0.48, 0.48], [0.48, 0.02], [0.02, 0.02], [0.52, 0.98], [0.98, 0.98], [0.98, 0.52], [0.52, 0.52]])
    N = np.array([[0, 0, 1]] * 4 + [[0, 0, -1]] * 4, float)
    g = Glb.new()
    rng = np.random.default_rng(1)
    col = np.clip(np.array(colour)[None, None, :] + rng.normal(0, 0.01, (size, size, 3)), 0, 1)
    ci = g.add_image(Image.fromarray((col * 255).astype(np.uint8)))
    ni = g.add_image(Image.fromarray(np.full((size, size, 3), (128, 128, 255), np.uint8)))
    oi = g.add_image(Image.fromarray(np.dstack([np.full((size, size), 230), np.full((size, size), 250),
                                                np.full((size, size), int(metal * 255))]).astype(np.uint8)))
    mat = {"pbrMetallicRoughness": {"baseColorTexture": {"index": ci}, "metallicRoughnessTexture": {"index": oi}},
           "normalTexture": {"index": ni}, "occlusionTexture": {"index": oi}}
    g.add_mesh_node(P, F, UV, mat, "slab", normals=N)
    return g.save(path)


def _shelf(lib: Path, aid="test_planks", size=64) -> str:
    d = lib / "polyhaven" / aid
    d.mkdir(parents=True, exist_ok=True)
    y = np.arange(size)[:, None] * np.ones((1, size))
    stripes = (np.sin(y / size * 2 * np.pi * 8) > 0).astype(float)
    h = stripes * 0.5 + 0.25
    gy = np.gradient(h, axis=0) * 6
    n = np.dstack([np.zeros_like(h), -gy, np.ones_like(h)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    Image.fromarray(((n * 0.5 + 0.5) * 255).astype(np.uint8)).save(d / f"{aid}_normal_2k.png")
    Image.fromarray((np.dstack([h * 0.6 + 0.2] * 3) * 255).astype(np.uint8)).save(d / f"{aid}_colour_2k.png")
    Image.fromarray(((0.4 + 0.3 * stripes) * 255).astype(np.uint8)).save(d / f"{aid}_roughness_2k.png")
    Image.fromarray(((0.8 + 0.2 * stripes) * 255).astype(np.uint8)).save(d / f"{aid}_ao_2k.png")
    return f"p:{aid}"


@pytest.fixture()
def shelf_env(tmp_path, monkeypatch):
    lib = tmp_path / "library"
    sid = _shelf(lib)
    monkeypatch.setenv("FORGE_LIBRARY", str(lib))
    ch = realmat.choices(None)
    for c in ch["classes"].values():
        c["set"] = sid
        c["tile_m"] = 0.5
    return ch


# ------------------------------------------------------------------------------------------------ classes from words
def test_class_read_from_words_and_mixed_marked():
    h = realmat.classes_of("Fantastic Realism, Hyperrealistic. A newer two-storey American suburban family house with horizontal "
                           "vinyl siding, pale grey siding, a dark asphalt shingle roof, white window trim.", "building")
    assert h["dominant"] == "siding" and h["mixed"] and "roofing" in h["classes"] and "plastic" not in h["classes"]
    t = realmat.classes_of("Hyperrealistic. A single weathered grey cedar picnic table with attached benches.")
    assert t == {"classes": ["wood"], "dominant": "wood", "mixed": False, "clutter": False}
    f = realmat.classes_of("Hyperrealistic. A single dented four-drawer olive-green steel filing cabinet, its drawer open.")
    assert f["dominant"] == "painted_metal"                 # a colour on steel is paint, not bare metal
    w = realmat.classes_of("Hyperrealistic. A single detached workshop as one building: grey board-and-batten walls, a "
                           "low-pitched metal roof.", "building")
    assert w["classes"] == ["painted_wood", "metal_roof"]
    c = realmat.classes_of("Hyperrealistic. A single tall pine bookcase painted green, its shelves crowded with books.")
    assert c["clutter"]
    v = realmat.classes_of("Hyperrealistic. A single family minivan in dark blue, a roof box.")
    assert v["dominant"] == "painted_metal" and "roofing" not in v["classes"]


# ------------------------------------------------------------------------------------------------ the routes
def test_route_a_keeps_colour_adds_channels_never_adds_triangles(tmp_path, shelf_env):
    src = _box_model(tmp_path / "slab.glb")
    mdl = realmat.read_model(src)
    before = realmat.measure(mdl)
    info = realmat.classes_of("Hyperrealistic. A single white-painted wooden board.")
    res = realmat.apply(mdl, info, "A", shelf_env, realmat.Shelf(size=64), "prop")
    cmp = realmat.compare(mdl, res["pics"], res["ras"])
    assert cmp["delta_e_mean"] <= realmat.LIMITS["delta_e_mean"] and cmp["delta_e_p95"] <= realmat.LIMITS["delta_e_p95"]
    assert abs(cmp["lightness_shift"]) < 2.0                 # a white thing stays white
    out = realmat.write_model(mdl, res["pics"], tmp_path / "slab_A.glb", ["test (CC0)"], "route A")
    geo = realmat.same_geometry(src, out)
    assert geo["same"] and geo["tris_after"] == geo["tris_before"] == 4
    after = realmat.read_model(out)
    assert after["pics"]["normal"] is not None and after["pics"]["orm"] is not None
    assert cmp["normal_fine_deg"] > before["normal_fine_deg"] + 0.3      # the normal map now carries detail
    assert cmp["rough_spread"] > before["rough_spread"]                   # roughness varies
    assert cmp["metal_mean"] < 0.05 and before["metal_mean"] > 0.9        # painted wood is not metal
    j = after["glb"].j
    assert j["asset"]["extras"]["real_materials"]["licences"] == ["test (CC0)"]
    assert len(out.read_bytes()) < len(src.read_bytes()) * 3              # the old pictures don't ride along


def test_route_b_tints_shelf_to_the_models_own_colour(tmp_path, shelf_env):
    src = _box_model(tmp_path / "slab.glb", colour=(0.93, 0.93, 0.92))
    mdl = realmat.read_model(src)
    info = realmat.classes_of("Hyperrealistic. A wall of horizontal vinyl siding, pale grey siding.")
    res = realmat.apply(mdl, info, "B", shelf_env, realmat.Shelf(size=64), "prop")
    cmp = realmat.compare(mdl, res["pics"], res["ras"])
    assert cmp["delta_e_mean"] <= realmat.LIMITS["delta_e_mean"]
    assert abs(cmp["lightness_shift"]) < 4.0


def test_the_guard_refuses_a_colour_moved_or_geometry_changed():
    ok = {"delta_e_mean": 1, "delta_e_p95": 3, "lightness_shift": 0, "normal_fine_deg": 6}
    same = {"same": True, "tris_before": 10, "tris_after": 10}
    assert realmat_run.judge({"normal_fine_deg": 2}, ok, same, 1, 1, {"wood": "p:x"})[0] == "ok"
    assert realmat_run.judge({"normal_fine_deg": 2}, {**ok, "delta_e_mean": 9}, same, 1, 1, {"wood": "p:x"})[0] == "refused"
    assert realmat_run.judge({"normal_fine_deg": 2}, {**ok, "lightness_shift": -6}, same, 1, 1, {"wood": "p:x"})[0] == "refused"
    assert realmat_run.judge({"normal_fine_deg": 2}, ok, {"same": False, "tris_before": 10, "tris_after": 12}, 1, 1,
                             {"wood": "p:x"})[0] == "refused"
    assert realmat_run.judge({"normal_fine_deg": 2}, ok, same, 1, 9, {"wood": "p:x"})[0] == "refused"   # a seam opened
    assert realmat_run.judge({"normal_fine_deg": 5.9}, ok, same, 1, 1, {"wood": "p:x"})[0] == "refused"  # adds nothing


# ------------------------------------------------------------------------------------------------ the run
def _fake_items(tmp_path):
    out = []
    for i in ("thing_a", "thing_b"):
        p = _box_model(tmp_path / f"{i}.glb")
        out.append({"id": i, "kind": "prop", "words": "Hyperrealistic. A single cedar bench.", "where": "a town",
                    "model": p, "review": "delivered",
                    "entry": {"id": i, "kind": "prop", "tier": "small_prop", "real_size_m": {"height": 1}, "words": "a bench",
                              "st": {"model": str(p), "try": f"world-{i}-1-0101", "engine": "trellis2", "tidy": {}}}})
    return out


def test_a_resumed_run_skips_what_is_done(tmp_path, monkeypatch, shelf_env):
    items = _fake_items(tmp_path)
    calls = []
    monkeypatch.setattr(realmat_run, "select", lambda cfg, gid, only=None: items)
    monkeypatch.setattr(realmat_run, "game_spec", lambda cfg, gid: {})
    monkeypatch.setattr(realmat_run, "item_dir", lambda cfg, gid, eid: tmp_path / "out" / eid)
    monkeypatch.setattr(realmat, "choices", lambda f=None: shelf_env)

    def fake_do(cfg, gid, it, route, plan, ch, shelf, od, tag=""):
        calls.append(it["id"])
        return {"verdict": "ok", "why": "", "glb": str(it["model"]), "route": route, "used": {"wood": "p:test_planks"},
                "after": {"delta_e_mean": 0.5}, "at": "now", "note": "route A"}
    monkeypatch.setattr(realmat_run, "do_model", fake_do)
    monkeypatch.setattr(realmat_run, "render_strips", lambda *a, **k: tmp_path)
    monkeypatch.setattr(realmat_run, "compose", lambda *a, **k: tmp_path / "c.png")
    monkeypatch.setattr(realmat_run, "to_review", lambda cfg, gid, it, r, png: f"realmat-{it['id']}")
    rep = tmp_path / "rep"
    (rep).mkdir()
    (rep / "STOP").write_text("")
    r0 = realmat_run.run({}, "g", report=str(rep))
    assert calls == [] and r0["counts"] == {}                 # STOP: nothing done
    (rep / "STOP").unlink()
    realmat_run.run({}, "g", report=str(rep))
    assert calls == ["thing_a", "thing_b"]
    realmat_run.run({}, "g", report=str(rep))
    assert calls == ["thing_a", "thing_b"]                    # the second run skipped both
    led = json.loads((rep / "RUN.json").read_text(encoding="utf-8"))
    assert {v["state"] for v in led.values()} == {"in review"}


def test_the_new_try_lands_in_review_with_the_old_kept(tmp_path, monkeypatch):
    from forge.threed import world
    games = tmp_path / "games"
    monkeypatch.setattr(world, "games_dir", lambda cfg: games)
    monkeypatch.setattr(world, "root_of", lambda cfg: tmp_path)
    it = _fake_items(tmp_path)[0]
    old = games / "g" / "threed" / "tries" / "thing_a" / "world-thing_a-1-0101.json"
    old.parent.mkdir(parents=True)
    old.write_text(json.dumps({"id": "world-thing_a-1-0101", "review": {"state": "approved"}}), encoding="utf-8")
    before = old.read_bytes()
    new_glb = tmp_path / "out" / "thing_a__realmat.glb"
    new_glb.parent.mkdir(parents=True)
    new_glb.write_bytes(b"x")
    r = {"glb": str(new_glb), "route": "A", "used": {"wood": "p:wood_table_worn"}, "licences": ["Poly Haven 'wood_table_worn' (CC0)"],
         "before": {"rough_spread": 0, "normal_fine_deg": 2, "metal_mean": 1}, "geometry": {"tris_after": 4},
         "after": {"delta_e_mean": 0.4, "delta_e_p95": 1.1, "rough_spread": 0.2, "normal_fine_deg": 5, "metal_mean": 0}}
    tid = realmat_run.to_review({}, "g", it, r, tmp_path / "out" / "compare.png")
    t = json.loads((old.parent / f"{tid}.json").read_text(encoding="utf-8"))
    assert t["review"]["state"] == "waiting" and t["from"] == "real_materials"
    assert t["steps"]["body"]["model"] == "out/thing_a__realmat.glb"
    assert t["replaces_try"] == "world-thing_a-1-0101"
    assert "polyhaven_cc0" in t["licence_keys"] and "forge_real_materials" in t["licence_keys"]
    assert t["review"]["note"].startswith("Real materials: wood from p:wood_table_worn (CC0)")
    assert old.read_bytes() == before                         # the old try is not touched
    assert "decided_by" not in t["review"]                    # nothing approved


def test_forge_code_names_no_game():
    words = ["turing", "linden", "sarah", "valkyrie", "accords"]
    for f in ("forge/materials/realmat.py", "forge/materials/realmat_run.py", "forge/threed/blender/strip_light.py"):
        low = (ROOT / f).read_text(encoding="utf-8").lower()
        assert not [w for w in words if w in low], f
