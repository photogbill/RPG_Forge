"""BUILD 126: pictures to paint from — the forge's half. A set is finished (depth.png in 16 bits, what.png on the legend,
the checks); colour, depth and what that do not line up are caught; somebody in the picture is caught; a place's sets are
on one contact sheet, stamped greybox when the place is; places.paint_source refuses while another still has the card
and runs the game's command otherwise; a repaint that names a set starts from its colour, locked by its own depth as it
is, and says so in its provenance; a repaint needs init or set. Synthetic sets only — no engine, no card."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image

from forge import schema
from forge.ops import paint_set
from forge.suite import paint_source, places3d
from forge.suite.threed import ThreeDRefused

LEGEND = {"ground": [130, 90, 40], "road": [40, 40, 40], "growth": [40, 180, 40], "sky_or_void": [0, 0, 0]}
SKY = [204, 214, 224]


def make_set(d: Path, w: int = 64, h: int = 32, shift: int = 0, people: int = 0) -> Path:
    """Top half sky, bottom half road at 40000; `shift` moves what's boundary by rows (a set that does not line up)."""
    d.mkdir(parents=True, exist_ok=True)
    col = np.full((h, w, 3), SKY, np.uint8)
    col[h // 2:] = [90, 90, 95]
    what = np.zeros((h, w, 3), np.uint8)
    what[h // 2 + shift:] = [41, 39, 40]                 # a step off the legend's road: snapped, not refused
    q = np.zeros((h, w), np.uint16)
    q[h // 2:] = 40000
    rg = np.zeros((h, w, 3), np.uint8)
    rg[..., 0] = q >> 8
    rg[..., 1] = q & 255
    Image.fromarray(col).save(d / "colour.png")
    Image.fromarray(what).save(d / "what.png")
    Image.fromarray(rg).save(d / "depth_rg.png")
    (d / "set.json").write_text(json.dumps({"place": d.parent.name, "set": d.name, "size": [w, h], "legend": LEGEND,
                                            "people_visible": people, "camera": "walk", "game_commit": "abc"}), encoding="utf-8")
    return d


def test_a_set_is_finished_in_sixteen_bits_and_on_the_legend(tmp_path):
    s = make_set(tmp_path / "court" / "walk_01")
    c = paint_set.finish_set(s)
    assert c["ok"] and c["same_size"] and c["nobody"], c
    with Image.open(s / "depth.png") as im:
        assert im.mode.startswith("I") and im.size == (64, 32)
        a = np.asarray(im)
    assert int(a.max()) == 40000 and int(a.min()) == 0
    w = np.asarray(Image.open(s / "what.png").convert("RGB")).reshape(-1, 3)
    assert {tuple(x) for x in w} <= {tuple(v) for v in LEGEND.values()}
    assert c["what"]["snapped"] > 0 and c["what"]["off_legend"] == 0
    meta = json.loads((s / "set.json").read_text(encoding="utf-8"))
    assert meta["finished"] and meta["checks"]["ok"]


def test_sets_that_do_not_line_up_are_caught(tmp_path):
    s = make_set(tmp_path / "court" / "walk_02", shift=-3)     # what claims ground where the depth is empty
    c = paint_set.finish_set(s)
    assert not c["ok"] and any("line up" in p for p in c["problems"])


def test_somebody_in_the_picture_is_caught(tmp_path):
    s = make_set(tmp_path / "court" / "walk_03", people=2)
    c = paint_set.finish_set(s)
    assert not c["ok"] and not c["nobody"]


def test_the_contact_sheet_says_greybox(tmp_path):
    place = tmp_path / "court"
    make_set(place / "walk_01")
    make_set(place / "ground_01", w=48, h=48)
    (place / "GREYBOX.txt").write_text("greybox — stand-in art\n", encoding="utf-8")
    r = paint_set.finish_place(place)
    assert r["sets"] == 2 and r["ok"] == 2 and r["greybox"]
    with Image.open(place / "contact.png") as im:
        assert im.width > 200 and im.height > 150


def test_a_repaint_from_a_set_is_locked_by_its_own_depth(tmp_path):
    s = make_set(tmp_path / "court" / "ground_01")
    paint_set.finish_set(s)
    out = tmp_path / "job"
    j = paint_source.set_job({"type": "repaint", "prompt": "p", "set": str(s), "control": {"strength": 0.8}}, Path, out)
    assert j["init"] == str(s / "colour.png")
    assert j["control"]["type"] == "depth" and j["control"]["preprocessed"] is True and j["control"]["strength"] == 0.8
    assert Path(j["control"]["image"]).exists()
    assert j["_paint_source_set"]["name"] == "court/ground_01" and "not guessed" in j["_paint_source_set"]["depth"]


def test_a_repaint_needs_init_or_set():
    assert any("init" in p for p in schema.validate({"type": "repaint", "prompt": "p"}))
    assert not [p for p in schema.validate({"type": "repaint", "prompt": "p", "set": "out/x/walk_01"}) if "init" in p]
    assert not [p for p in schema.validate({"type": "repaint", "prompt": "p", "init": "a.png"}) if "init" in p]


class _Adp:
    root = Path(".")

    def __init__(self, calls):
        self.calls = calls

    def paint_source_command(self, map_id, cameras, out_dir):
        self.calls.append((map_id, cameras, out_dir))
        return ["game", map_id]


def test_paint_source_refuses_while_the_card_is_taken_and_runs_otherwise(tmp_path, monkeypatch):
    calls = []
    cfg = {"paths": {"out": str(tmp_path / "out")}}
    monkeypatch.setattr(places3d, "_adapter", lambda c, g: _Adp(calls))
    monkeypatch.setattr(places3d, "_stage_maps", lambda a: {"court": ["court_stage"]})
    monkeypatch.setattr(paint_source, "_sign", lambda *a, **k: None)
    monkeypatch.setattr(paint_source, "out_dir", lambda c, g: tmp_path / "out" / "paint_source" / g)
    monkeypatch.setattr(paint_source.world, "launcher_state", lambda c, g: {"running": False})
    places3d._TAKING[("g", "court")] = {"left": 2}
    try:
        try:
            paint_source.run(cfg, "g", "court", None, "Claude Opus", wait=True, runner=lambda *a, **k: None)
            raise AssertionError("it should have refused")
        except ThreeDRefused as e:
            assert "look pictures" in str(e)
    finally:
        places3d._TAKING.pop(("g", "court"), None)

    def fake_game(cmd, **k):                                 # the game writes one set and quits
        make_set(tmp_path / "out" / "paint_source" / "g" / "court" / "walk_01")
        return type("R", (), {"returncode": 0})()

    r = paint_source.run(cfg, "g", "court", ["walk"], "Claude Opus", wait=True, runner=fake_game)
    assert r["ok"] and calls == [("court_stage", ["walk"], str(tmp_path / "out" / "paint_source" / "g"))]
    assert r["result"]["sets"] == 1 and r["result"]["ok"] == 1
    assert (tmp_path / "out" / "paint_source" / "g" / "court" / "contact.png").exists()
    assert paint_source.busy(cfg, "g") is None or "card" in paint_source.busy(cfg, "g")


def test_nothing_in_the_new_forge_files_names_a_game():
    root = Path(paint_set.__file__).resolve().parents[1]
    for f in ("ops/paint_set.py", "suite/paint_source.py"):
        t = (root / f).read_text(encoding="utf-8").lower()
        for word in ("turing", "linden", "sarah", "accords"):
            assert word not in t, (f, word)
