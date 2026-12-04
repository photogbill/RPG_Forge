"""BUILD 116 Part 1 (F1): the Filter Forge palette as a forge command — renders found from the queue's file names and
never made again, failed ones left out, the newest render winning, the game's places from its adapter, a ticked filter
queued as one ff_channels try (signed, priority below everything); the newest installed Filter Forge chosen from
forge.json and the registry's paths; every result's prov.json carrying the version and its licence line."""
import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from forge import config as cfgmod
from forge.materials import ffpalette as P
from forge.night3b import ffdriver as ff
from test_filter_forge import fake_renderer, fixture_filter
from test_scene import ctx_with

ROOT = Path(__file__).resolve().parents[1]
# the driver's half is in the waiting package 2026-11-27_b116_f1_ff_version_and_licence until put_in_waiting_changes.bat
WAITING = pytest.mark.skipif(not hasattr(ff, "provenance_fields"),
                             reason="waiting package 2026-11-27_b116_f1_ff_version_and_licence is not in yet")


def _exe(path: Path, version: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"MZ " + "ProductName".encode("utf-16-le") + b"\0\0" + "Filter Forge".encode("utf-16-le") + b"\0\0\0\0"
                     + "ProductVersion".encode("utf-16-le") + b"\0\0" + version.encode("utf-16-le") + b"\0\0")
    return path


@WAITING
def test_newest_installed_filter_forge_is_used(tmp_path, monkeypatch):
    ff9 = _exe(tmp_path / "Filter Forge 9" / "Bin" / "FFXCmdRenderer-x64.exe", "9.006")
    ff15 = _exe(tmp_path / "Filter Forge 15" / "Bin" / "FFXCmdRenderer-x64.exe", "15.001")
    missing = tmp_path / "Filter Forge 16" / "Bin" / "FFXCmdRenderer-x64.exe"
    monkeypatch.setattr(ff, "_registry_paths", lambda: [str(missing), str(ff15), str(ff9)])
    monkeypatch.setattr(ff, "tool_cfg", lambda cfg=None: {"exe": str(ff9)})
    assert ff.exe_path({}) == ff15                                    # forge.json names 9; 15 is installed too: 15
    monkeypatch.setattr(ff, "tool_cfg", lambda cfg=None: {"exe": str(ff9), "pin": True})
    assert ff.exe_path({}) == ff9                                     # pinned
    monkeypatch.setattr(ff, "tool_cfg", lambda cfg=None: {})
    monkeypatch.setattr(ff, "_registry_paths", lambda: [str(missing), str(ff9)])
    assert ff.exe_path({}) == ff9                                     # a machine with only 9 still works
    monkeypatch.setattr(ff, "_registry_paths", lambda: [str(missing)])
    assert ff.exe_path({}) is None                                    # nothing installed: "not set up"
    assert ff.version_number(missing) == (16,)                         # no version resource: the folder's number


def test_registry_lists_15_then_9():
    reg = json.loads((ROOT / "forge" / "tools" / "registry.json").read_text(encoding="utf-8"))["tools"]
    paths = next(t for t in reg if t["id"] == "filter_forge")["paths"]
    assert "Filter Forge 15" in paths[0] and "Filter Forge 9" in paths[1]


class _Ctx:
    def __init__(self, root):
        self.root = Path(root)
        self.cfg = None


@WAITING
def test_licence_line_exact_then_covered_by_major(tmp_path):
    (tmp_path / "models").mkdir()
    (tmp_path / "models" / "licences.json").write_text(json.dumps({"Filter Forge 15.001": {
        "kind": "outside tool", "tool": "Filter Forge", "version": "15.001", "covers_major": "15",
        "license": "a commercial licence for rendered results", "commercial_ok": True, "checked": "2026-11-14"}}), encoding="utf-8")
    c = _Ctx(tmp_path)
    exact = ff.licence_line(c, "Filter Forge 15.001")
    assert exact["commercial_ok"] is True and "covered_by" not in exact
    later = ff.licence_line(c, "Filter Forge 15.002")
    assert later["commercial_ok"] is True and "15.x" in later["covered_by"]
    nine = ff.licence_line(c, "Filter Forge 9.006")
    assert nine["commercial_ok"] is None                              # FF9 is not covered by the FF15 licence
    assert "commercial use: yes" in ff.licence_words(later) and "not on file" in ff.licence_words(nine)


def test_the_real_licence_table_covers_filter_forge_15():
    t = json.loads((ROOT / "models" / "licences.json").read_text(encoding="utf-8"))
    rec = t["Filter Forge 15.001"]
    assert rec["commercial_ok"] is True and rec.get("covers_major") == "15"


@WAITING
def test_every_result_says_its_version_and_licence(tmp_path, monkeypatch):
    exe = _exe(tmp_path / "FF15" / "Bin" / "FFXCmdRenderer-x64.exe", "15.001")
    monkeypatch.setattr(ff, "tool_cfg", lambda cfg=None: {"exe": str(exe), "pin": True})
    f = fixture_filter(tmp_path)
    out = tmp_path / "out" / "FFV"
    out.mkdir(parents=True)
    job = {"id": "FFV", "type": "filter_forge", "name": "ffv", "filter": str(f), "size": [64, 64], "channels": ["final"]}
    res = ff.render(job, ctx_with(None), out, runner=fake_renderer())
    prov = json.loads((out / "prov.json").read_text())
    assert prov["tool"] == "Filter Forge 15.001" and prov["filter_forge_version"] == "15.001"
    assert prov["filter_forge_exe"] == str(exe)
    assert prov["licence_line"].startswith("Filter Forge 15.001 — ") and res["licence_line"] == prov["licence_line"]


# ------------------------------------------------------------------ the palette on a little forge of its own
LISTING = """install folder (bundled filters): C:\\FF\\Library  (4 filters)
  Library_100-1.ffxml          texture    3 presets  seamless: [1, 2]  Brick Wall
  Library_200-1.ffxml          texture    2 presets  seamless: -  Rusty Plate
  Library_300-1.ffxml          texture    1 presets  seamless: -  Slow Planet
  Library_400-1.ffxml          effect     4 presets  seamless: -  Oil Paint
  Library_500-1.ffxml          texture    1 presets  seamless: [0]  Fresh Moss
"""


def little_forge(tmp_path):
    for d in ("jobs/done", "jobs/pending", "jobs/running", "jobs/failed", "jobs/paused", "out", "logs", "games/g", "palettes"):
        (tmp_path / d).mkdir(parents=True, exist_ok=True)
    cfg = {"paths": {k: str(tmp_path / k) for k in ("jobs", "out", "logs", "games", "palettes", "models")},
           "allow_external_paths": True}
    (tmp_path / "out" / "filter_forge_list.txt").write_text(LISTING, encoding="utf-8")
    (tmp_path / "games" / "g" / "ff_palette.py").write_text(
        'PALETTE = {"out": "ref/pal", "batch": "pal/all", "try_batch": "pal/try", "size": 64}\n'
        'if __name__ == "__main__":\n    raise SystemExit("never run by the forge")\n', encoding="utf-8")

    def done(stamp, fid, tool, batch="pal/all", colour=(200, 80, 40)):
        stem = f"{stamp}-ffp_{fid}-ab12"
        (tmp_path / "out" / stem).mkdir()
        Image.new("RGB", (64, 64), colour).save(tmp_path / "out" / stem / "texture_final.png")
        (tmp_path / "jobs" / "done" / f"{stem}.json").write_text(json.dumps({
            "id": stem, "name": f"ffp_{fid}", "batch": batch, "type": "filter_forge", "finished_at": stamp,
            "result": {"outputs": ["texture_final.png", "contact.png"], "tool": tool}}), encoding="utf-8")
        return stem
    done("20261112-180510", "100-1", "Filter Forge 9.006", colour=(10, 10, 10))
    newest = done("20261113-181035", "100-1", "Filter Forge 15.001")
    done("20261113-181036", "200-1", "Filter Forge 15.001")
    (tmp_path / "jobs" / "failed" / "20261113-181040-ffp_300-1-cd34.json").write_text("{}", encoding="utf-8")
    return cfg, newest


def test_plan_finds_what_is_made_and_makes_only_the_rest(tmp_path):
    cfg, newest = little_forge(tmp_path)
    rep = P.plan(cfg, "g", files=lambda name: [])
    assert rep["texture_with_preset"] == 4 and rep["rendered_already"] == 2
    assert [x["id"] for x in rep["failed_left_out"]] == ["300-1"]
    batch = json.loads((tmp_path / "games" / "g" / "batches" / "ff_palette_all.json").read_text())
    assert [j["name"] for j in batch["jobs"]] == ["ffp_500-1"]           # only the one never made
    j = batch["jobs"][0]
    assert j["batch"] == "pal/all" and j["size"] == [64, 64] and j["game"] == "g" and j["seamless"] is True
    lib = json.loads((tmp_path / "games" / "g" / "ref" / "pal" / "library.json").read_text())["filters"]
    assert {r["id"]: r["path"] for r in lib}["100-1"] == "C:\\FF\\Library\\Library_100-1.ffxml"
    have = P.found(cfg, P.places(cfg, "g"))
    assert have["100-1"]["job"] == newest and have["100-1"]["tool"] == "Filter Forge 15.001"    # the newest wins
    cache = json.loads((tmp_path / "games" / "g" / "ref" / "pal" / "found.json").read_text())
    assert len(cache) == 3
    again = P.plan(cfg, "g", retry_failed=True, files=lambda name: [])
    assert again["to_render"] == 2
    batch = json.loads((tmp_path / "games" / "g" / "batches" / "ff_palette_all.json").read_text())
    assert {j["name"]: j.get("timeout_sec") for j in batch["jobs"]} == {"ffp_300-1": P.RETRY_TIMEOUT_SEC, "ffp_500-1": None}


def test_found_reads_a_job_only_once(tmp_path, monkeypatch):
    cfg, _ = little_forge(tmp_path)
    pl = P.places(cfg, "g")
    P.found(cfg, pl)
    opened = []
    real = Path.read_text

    def spy(self, *a, **k):
        if self.parent.name == "done":
            opened.append(self.name)
        return real(self, *a, **k)
    monkeypatch.setattr(Path, "read_text", spy)
    assert len(P.found(cfg, pl)) == 2 and opened == []


def test_sheets_view_and_tick_to_try(tmp_path):
    cfg, _ = little_forge(tmp_path)
    P.plan(cfg, "g", files=lambda name: [])
    rep = P.sheets(cfg, "g")
    assert rep["thumbnails"] == 2 and rep["rendered_by"] == {"Filter Forge 15.001": 2}
    page = (tmp_path / "games" / "g" / "ref" / "pal" / "all" / "index.html").read_text(encoding="utf-8")
    assert "Rendered by Filter Forge 15.001" in page and "#100-1" in page
    thumb = Image.open(P.thumb_file(cfg, "g", "100-1"))
    assert thumb.getpixel((5, 5))[0] > 150                             # the FF15 render, not FF9's black one
    assert P.thumb_file(cfg, "g", "../x") is None
    v = P.view(cfg, "g", "brick")
    assert [r["id"] for r in v["filters"]] == ["100-1"] and v["filters"][0]["try"] == "none"
    with pytest.raises(P.PaletteError):
        P.try_filters(cfg, "g", ["100-1"], "")                          # unsigned: refused
    r = P.try_filters(cfg, "g", ["#100-1", "Library_400-1", "999-9"], "Claude Opus")
    assert [x["id"] for x in r["queued"]] == ["100-1"] and r["unknown"] == ["999-9"]
    assert r["skipped"][0]["id"] == "400-1"                              # an effect needs a picture: not a material
    job = json.loads(next((tmp_path / "jobs" / "pending").glob("*fftry_100-1*.json")).read_text())
    assert job["type"] == "ff_channels" and job["batch"] == "pal/try" and job["priority"] == -10
    assert job["size"] == [1024, 1024] and job["preset"] == 1 and job["tileable"] is True
    assert job["filter"].endswith("Library_100-1.ffxml") and job["meta"]["ticked_by"] == "Claude Opus"
    assert P.try_filters(cfg, "g", ["100-1"], "Claude Opus")["skipped"][0]["why"].startswith("its try is waiting")
    assert P.view(cfg, "g", "brick")["filters"][0]["try"] == "waiting"
    ticks = (tmp_path / "games" / "g" / "ref" / "pal" / "ticked.jsonl").read_text().splitlines()
    assert json.loads(ticks[0])["who"] == "Claude Opus"


def test_try_runs_in_its_own_batch_only(tmp_path):
    cfg, _ = little_forge(tmp_path)
    P.plan(cfg, "g", files=lambda name: [])
    P.try_filters(cfg, "g", ["200-1"], "Claude Opus")
    other = tmp_path / "jobs" / "pending" / "20261127-000000-someone_else-ffff.json"
    other.write_text(json.dumps({"id": other.stem, "type": "ff_channels", "name": "someone_else", "batch": "theirs",
                                 "filter": "x.ffxml", "priority": 50}), encoding="utf-8")
    seen = []

    def fake(job, ctx, out):
        seen.append(job["name"])
        Path(out).mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (8, 8)).save(Path(out) / "material.png")
        return {"outputs": ["material.png", "material_n.png"], "tool": "Filter Forge 15.001",
                "licence_line": "Filter Forge 15.001 — x — commercial use: yes", "true_channels": ["normal"]}
    rows = P.run_batch(cfg, [], "pal/try", handlers={"ff_channels": fake}, say=lambda m: None)
    assert seen == ["fftry_200-1"] and rows[0]["ok"] and other.exists()  # someone else's job is left where it was
    v = P.view(cfg, "g", "rusty")["filters"][0]
    assert v["try"] == "done" and v["try_version"] == "Filter Forge 15.001" and "commercial use: yes" in v["try_licence"]


def test_the_game_file_is_a_thin_caller_and_the_forge_names_no_game():
    src = (ROOT / "forge" / "materials" / "ffpalette.py").read_text(encoding="utf-8").lower()
    games = [p.name for p in (ROOT / "games").iterdir() if p.is_dir() and not p.name.startswith("_")]
    for g in games:
        assert g.lower() not in src
    for g in games:
        f = ROOT / "games" / g / "ff_palette.py"
        if f.exists():
            text = f.read_text(encoding="utf-8")
            assert "PALETTE" in text and "def plan" not in text and len(text.splitlines()) < 60
