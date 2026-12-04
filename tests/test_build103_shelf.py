"""BUILD 103 — props from the shelf. A world-list entry whose thing is already on the Libraries shelf (a photo-scanned,
real-scale, CC0 model) is taken from the shelf instead of painted and made on the card. Candidates come from words, then
size, then kind; the decision (a pick or no fit) is a person's or an assistant's look, kept in the game's own folder; a
pick goes through the queue with no picture and no picture-to-3D, is checked and placed like a made thing, and reaches
Review & approve saying where it came from, its licence line going on to the delivery record."""
from __future__ import annotations

import json
import os
import struct
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from forge.threed import licences, shelf_match, world
from forge.threed.meshio import Glb

REPO = Path(__file__).resolve().parents[1]
FIX = Path(__file__).resolve().parent / "fixtures" / "threed"
FAKE_BLENDER = [sys.executable, str(FIX / "fake_blender.py")]


@pytest.fixture(autouse=True)
def _pythonpath(monkeypatch):
    monkeypatch.setenv("PYTHONPATH", str(REPO) + os.pathsep + os.environ.get("PYTHONPATH", ""))


def _box(w, h, d, sub=4):
    P, F = [], []

    def face(o, u, v):
        b = len(P)
        for j in range(sub + 1):
            for i in range(sub + 1):
                P.append(np.asarray(o) + u * i / sub + v * j / sub)
        for j in range(sub):
            for i in range(sub):
                a = b + j * (sub + 1) + i
                F.extend([[a, a + 1, a + sub + 2], [a, a + sub + 2, a + sub + 1]])
    o = np.array([-w / 2, 0.0, -d / 2])
    X, Y, Z = np.array([w, 0, 0.0]), np.array([0, h, 0.0]), np.array([0, 0, d])
    face(o, X, Z), face(o + Y, Z, X), face(o, Y, X), face(o + Z, X, Y), face(o, Z, Y), face(o + X, Y, Z)
    return np.array(P, float), np.array(F, np.int64)


def write_gltf(folder: Path, name: str, size) -> Path:
    """A shelf model the way the shelf keeps one: <name>_2k.gltf + <name>.bin + textures/<name>_diff_2k.png."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "textures").mkdir(exist_ok=True)
    P, F = _box(*size)
    UV = np.c_[(P[:, 0] - P[:, 0].min()) / max(np.ptp(P[:, 0]), 1e-9), (P[:, 1] - P[:, 1].min()) / max(np.ptp(P[:, 1]), 1e-9)]
    pb, ub, fb = P.astype(np.float32).tobytes(), UV.astype(np.float32).tobytes(), F.astype(np.uint32).tobytes()
    (folder / f"{name}.bin").write_bytes(pb + ub + fb)
    tex = np.zeros((32, 32, 3), np.uint8)
    tex[:, :, 0] = 200
    Image.fromarray(tex).save(folder / "textures" / f"{name}_diff_2k.png")
    G = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0, "name": name}],
         "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "TEXCOORD_0": 1}, "indices": 2, "material": 0}]}],
         "materials": [{"pbrMetallicRoughness": {"baseColorTexture": {"index": 0}, "metallicFactor": 0, "roughnessFactor": 1}}],
         "textures": [{"source": 0}], "images": [{"uri": f"textures/{name}_diff_2k.png"}],
         "buffers": [{"uri": f"{name}.bin", "byteLength": len(pb) + len(ub) + len(fb)}],
         "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(pb)},
                         {"buffer": 0, "byteOffset": len(pb), "byteLength": len(ub)},
                         {"buffer": 0, "byteOffset": len(pb) + len(ub), "byteLength": len(fb)}],
         "accessors": [{"bufferView": 0, "componentType": 5126, "count": len(P), "type": "VEC3",
                        "min": P.min(0).tolist(), "max": P.max(0).tolist()},
                       {"bufferView": 1, "componentType": 5126, "count": len(P), "type": "VEC2"},
                       {"bufferView": 2, "componentType": 5125, "count": F.size, "type": "SCALAR"}]}
    p = folder / f"{name}_2k.gltf"
    p.write_text(json.dumps(G), encoding="utf-8")
    (folder / "LICENCE.txt").write_text(f"{name}\nLicence: CC0\n", encoding="utf-8")
    return p


SHELF = [  # id, name, tags, size (w, h, d) in metres
    ("CashRegister_01", "Cash Register 01", ["commercial", "store", "cash", "register", "retail"], (0.6, 0.62, 0.62)),
    ("cigarette_case", "Cigarette Case", ["cigarette", "metal tin", "case"], (0.32, 0.02, 0.1)),
    ("SchoolDesk_01", "School Desk 01", ["table", "school", "desk", "classroom"], (0.71, 0.88, 0.55)),
    ("metal_office_desk", "Metal Office Desk", ["office", "desk", "table", "metal"], (2.0, 0.79, 0.95)),
    ("planter_box_01", "Planter Box 01", ["planter", "garden", "wooden"], (0.91, 0.43, 0.41)),
    ("fir_tree_01", "Fir Tree 01", ["tree", "fir", "needles"], (18.0, 19.0, 6.5)),
]


@pytest.fixture
def shelf(tmp_path, monkeypatch):
    root = tmp_path / "library"
    assets = []
    for aid, name, tags, size in SHELF:
        g = write_gltf(root / "polyhaven" / aid, aid, size)
        assets.append({"id": aid, "name": name, "kind": "model", "source": "polyhaven", "licence": "CC0",
                       "source_url": f"https://polyhaven.com/a/{aid}", "tags": tags,
                       "files": [g.name, f"{aid}.bin", f"textures/{aid}_diff_2k.png"]})
    assets.append({"id": "kenney_pack", "name": "Furniture Kit", "kind": "model", "source": "kenney", "licence": "CC0",
                   "tags": ["desk", "register"], "files": ["x.glb"]})
    root.mkdir(parents=True, exist_ok=True)
    (root / "library.json").write_text(json.dumps({"assets": assets}), encoding="utf-8")
    from forge import library
    monkeypatch.setattr(library, "shelf_dir", lambda cfg=None: root)
    return root


def _cfg(tmp_path) -> dict:
    (tmp_path / "games" / "g1" / "wanted_3d").mkdir(parents=True, exist_ok=True)
    return {"_root": str(tmp_path), "comfy": {"url": "http://127.0.0.1:9"},
            "threed": {"out_root": str(tmp_path / "out3d"), "blender_python": FAKE_BLENDER}}


def _list(tmp_path, entries):
    (tmp_path / "games" / "g1" / "wanted_3d" / "list.json").write_text(json.dumps(entries), encoding="utf-8")


def test_the_right_model_ranks_first_and_a_word_accident_does_not(shelf):
    models = shelf_match.shelf_models(None)
    assert {m["id"] for m in models} >= {"CashRegister_01", "SchoolDesk_01"}
    assert not any(m["source"] == "kenney" for m in models)                    # packs skipped: only the API sources
    reg = {"id": "lm_dn_register", "kind": "prop", "words": "Fantastic Realism, Hyperrealistic. A single old cash register.",
           "real_size_m": {"height": 0.6}}
    c = shelf_match.candidates(reg, models)
    assert c and c[0]["id"] == "CashRegister_01" and c[0]["licence"] == "CC0"
    desk = {"id": "lm_ac_desk", "kind": "prop", "words": "A single school desk, wood top on a steel frame.",
            "real_size_m": {"width": 0.7}}
    assert shelf_match.candidates(desk, models)[0]["id"] == "SchoolDesk_01"
    trophy = {"id": "lm_ac_trophy_case", "kind": "prop", "words": "A single long school trophy case of oak and glass.",
              "real_size_m": {"width": 2.0}}
    assert "cigarette_case" not in [x["id"] for x in shelf_match.candidates(trophy, models)]


def test_a_model_far_off_the_size_is_not_a_candidate(shelf):
    models = shelf_match.shelf_models(None)
    huge = {"id": "lm_big_register", "kind": "prop", "words": "A single cash register.", "real_size_m": {"height": 2.5}}
    assert shelf_match.candidates(huge, models) == []                             # x4: never a pick by accident
    flat = {"id": "lm_hoa_clipboard", "kind": "prop", "words": "A single school desk lying flat.", "real_size_m": {"height": 0.75}}
    ids = [x["id"] for x in shelf_match.candidates(flat, models)]
    assert "SchoolDesk_01" in ids                                                 # one measure may be its longest side


def test_a_body_a_tree_a_building_or_an_animal_never_gets_one(shelf):
    models = shelf_match.shelf_models(None)
    for kind in ("body", "tree", "building"):
        assert shelf_match.candidates({"id": "x_desk", "kind": kind, "words": "a school desk", "real_size_m": {"width": 0.7}},
                                      models) == []
    assert shelf_match.candidates({"id": "x_fir", "kind": "body", "rig_kind": "animal", "words": "fir tree"}, models) == []


def test_pack_puts_everything_in_one_glb_and_leaves_the_shelf_alone(shelf, tmp_path):
    src = shelf / "polyhaven" / "CashRegister_01" / "CashRegister_01_2k.gltf"
    before = {p.name: p.read_bytes() for p in src.parent.rglob("*") if p.is_file()}
    r = shelf_match.pack(src, tmp_path / "x.glb")
    g = Glb.load(tmp_path / "x.glb")
    assert r["images"] == 1 and all("uri" not in b for b in g.j["buffers"]) and "uri" not in g.j["images"][0]
    lo, hi = g.bounds()
    assert np.allclose(hi - lo, (0.6, 0.62, 0.62), atol=1e-4)
    assert g.texture_image(g.j["materials"][0], "baseColorTexture").size == (32, 32)
    assert {p.name: p.read_bytes() for p in src.parent.rglob("*") if p.is_file()} == before
    assert shelf_match.render(src, 35, 22, 96).size == (96, 96)


def test_a_pick_goes_to_review_with_no_card_and_says_so(shelf, tmp_path, monkeypatch):
    cfg = _cfg(tmp_path)
    _list(tmp_path, [{"id": "lm_dn_register", "kind": "prop", "words": "A single old cash register.", "real_size_m": {"height": 0.62}},
                     {"id": "lm_ac_desk", "kind": "prop", "words": "A school desk.", "real_size_m": {"width": 0.9}},
                     {"id": "lm_planter", "kind": "prop", "words": "A square concrete planter.", "real_size_m": {"width": 1.0}}])
    (tmp_path / "games" / "g1" / "wanted_3d" / "_shelf_picks.json").write_text(json.dumps({
        "lm_dn_register": {"from_shelf": "polyhaven/CashRegister_01", "by": "test", "why": "it is the thing"},
        "lm_ac_desk": {"from_shelf": "polyhaven/SchoolDesk_01", "by": "test", "why": "it is the thing"},
        "lm_planter": {"no_fit": "a wooden box, not concrete"}}), encoding="utf-8")
    called = []
    monkeypatch.setattr(world, "_make_thing", lambda *a, **k: called.append(a) or {"state": "failed", "error": "card"})
    world.run(cfg, "g1", until_empty=True, poll=0.05, check_machine=False)
    reg = world.read_state(cfg, "g1", "lm_dn_register")
    assert reg["state"] == "made" and reg["engine"] == "shelf" and reg["from_shelf"] == "polyhaven/CashRegister_01"
    assert reg["shelf_scale"] == 1.0 and "own scale" in reg["shelf_size_note"]          # within 5%: kept as it is
    assert reg["checks"][0] == "From the shelf: Poly Haven — Cash Register 01 (CC0). Not made here."
    assert reg["picture"] and (Path(world.root_of(cfg)) / reg["picture"]).exists()          # the shelf model's own picture
    desk = world.read_state(cfg, "g1", "lm_ac_desk")
    assert desk["state"] == "made" and abs(desk["shelf_scale"] - 0.9 / 0.71) < 0.01 and "scaled ×1.27" in desk["shelf_size_note"]
    lo, hi = Glb.load(Path(world.root_of(cfg)) / desk["model"]).bounds()
    assert abs((hi - lo)[0] - 0.9) < 0.01 and abs(lo[1]) < 1e-6                         # its size, on the floor
    # the no-fit is made as before (here: by the stand-in route, which counts the call)
    assert len(called) == 1 and called[0][2]["id"] == "lm_planter"
    # Review & approve: the card line and the licence line
    tdir = tmp_path / "games" / "g1" / "threed" / "tries" / "lm_dn_register"
    tr = json.loads(next(tdir.glob("*.json")).read_text(encoding="utf-8"))
    assert tr["from_shelf"]["line"].startswith("From the shelf: Poly Haven — Cash Register 01 (CC0)")
    assert tr["review"]["state"] == "waiting" and "Not made here" in tr["review"]["note"]
    assert "shelf:polyhaven/CashRegister_01" in tr["licence_keys"] and "flux2_klein_4b" not in tr["licence_keys"]
    assert "trellis2" not in tr["licence_keys"]
    lines = licences.lines(tr["licence_keys"])
    assert lines[0] == "Cash Register 01 from Poly Haven (https://polyhaven.com/a/CashRegister_01): CC0"
    assert licences.all_ok(tr["licence_keys"])


def test_the_licence_line_reaches_the_delivery_record(shelf, tmp_path):
    from forge.suite import threed as sthreed
    t = {"licence_keys": ["shelf:polyhaven/SchoolDesk_01", "blender"]}
    ok, lines = sthreed._licence_check({}, t)
    assert ok and lines[0].startswith("School Desk 01 from Poly Haven") and lines[0].endswith(": CC0")
    assert not licences.all_ok(["shelf:polyhaven/not_on_the_shelf"])                  # unknown: never through Deliver


def test_held_and_failed_with_a_pick_go_back_in_line_and_made_things_are_never_swapped(shelf, tmp_path):
    cfg = _cfg(tmp_path)
    _list(tmp_path, [{"id": "a", "kind": "prop", "words": "a school desk"}, {"id": "b", "kind": "prop", "words": "a register"},
                     {"id": "c", "kind": "prop", "words": "a desk"}])
    (tmp_path / "games" / "g1" / "wanted_3d" / "_shelf_picks.json").write_text(json.dumps(
        {k: {"from_shelf": "polyhaven/SchoolDesk_01"} for k in "abc"}), encoding="utf-8")
    world.write_state(cfg, "g1", "a", {"state": "held", "tries": 1, "why": ["x"]})
    world.write_state(cfg, "g1", "b", {"state": "failed", "tries": 2})
    world.write_state(cfg, "g1", "c", {"state": "made", "tries": 1, "model": "m.glb"})
    r = shelf_match.release(cfg, "g1", "Claude Opus")
    assert sorted(r["released"]) == ["a", "b"] and r["left"] == [{"id": "c", "state": "made"}]
    assert world.read_state(cfg, "g1", "a")["state"] == "wanted" and world.read_state(cfg, "g1", "c")["state"] == "made"
    assert "shelf pick" in world.read_state(cfg, "g1", "b")["history"][-1]["by"]


def test_a_broken_picks_file_never_stops_the_queue(tmp_path):
    cfg = _cfg(tmp_path)
    _list(tmp_path, [{"id": "a", "kind": "prop", "words": "a desk"}])
    (tmp_path / "games" / "g1" / "wanted_3d" / "_shelf_picks.json").write_text("{half", encoding="utf-8")
    entries, problems = world.load(cfg, "g1")
    assert [e["id"] for e in entries] == ["a"] and not entries[0].get("from_shelf") and not problems


def test_the_shelf_code_names_no_game():
    words = [w.strip().lower() for w in (REPO / "games").glob("*/private_words.txt") for w in w.read_text().splitlines() if w.strip()]
    for p in (REPO / "forge" / "threed" / "shelf_match.py", REPO / "docs" / "SHELF_PICKS.md"):
        if p.exists():
            low = p.read_text(encoding="utf-8").lower()
            assert "turing" not in low and "linden" not in low and not [w for w in words if len(w) > 4 and w in low], p
