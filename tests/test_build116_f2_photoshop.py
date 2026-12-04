"""BUILD 116 Part 2 — the Photoshop bridge against a stand-in for Photoshop (the COM call is replaced; the real run is
photoshop_proof.bat): nothing runs with the switch off, only the person switches it on, a script's error comes back in
Photoshop's words, Select Subject and an Action over a folder file their results with their record, the folder is never
touched, Generative Expand runs only on a fresh yes from the person and never for a beta feature, the connector refuses
Expand, swatches go in and out as .ase, and an Adobe Fonts file never passes the delivery check."""
import json
import os
import re
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from PIL import Image

from forge.jobs.common import Context
from forge.plugins.photoshop import driver, fonts, jobs, page, swatches


def _cfg(tmp):
    for d in ("jobs", "out", "games", "palettes", "logs", "models", "local"):
        (tmp / d).mkdir(exist_ok=True)
    return {"_root": str(tmp), "allow_external_paths": True,
            "paths": {k: str(tmp / k) for k in ("jobs", "out", "games", "palettes", "logs", "models")}}


def _args(cmd):
    js = Path(cmd[-1]).read_text(encoding="utf-8")
    return js, json.loads(re.search(r"^var ARGS = (.*);$", js, re.M).group(1))


def fake_photoshop(cmd, timeout):
    """Does what each script asks, on the files, the way Photoshop would."""
    js, A = _args(cmd)
    if "autoCutout" in js:
        im = Image.open(A["input"]).convert("RGBA")
        a = Image.new("L", im.size, 0)
        a.paste(255, (im.size[0] // 4, im.size[1] // 4, 3 * im.size[0] // 4, 3 * im.size[1] // 4))
        im.putalpha(a)
        im.save(A["output"])
        return 0, "OK" + json.dumps({"output": A["output"], "width": im.size[0], "height": im.size[1]}), ""
    if "app.doAction" in js:
        for s, d in zip(A["files"], A["outs"]):
            Image.open(s).convert("L").save(d)
        return 0, "OK" + json.dumps({"done": A["outs"], "failed": []}), ""
    if 'putIndex(cT("ASet")' in js:
        return 0, "OK" + json.dumps({"sets": [{"set": "Mine", "actions": ["Warm it", "Sharpen for web"]}]}), ""
    if "JS_EDIT" in js or "function rect(doc,r)" in js:
        Image.open(A["input"]).convert("RGB").save(A["output"])
        return 0, "OK" + json.dumps({"output": A["output"], "did": [s["op"] for s in A["steps"]], "width": 40, "height": 30}), ""
    if "syntheticFill" in js:
        im = Image.open(A["input"]).convert("RGBA")
        big = Image.new("RGBA", (int(im.size[0] * (1 + A["left"] + A["right"])), im.size[1]), (50, 50, 50, 255))
        big.paste(im, (int(im.size[0] * A["left"]), 0))
        big.save(A["output"])
        return 0, "OK" + json.dumps({"output": A["output"], "width": big.size[0], "height": big.size[1]}), ""
    return 0, "ERR" + json.dumps({"error": "Error 8800: General Photoshop error occurred.", "line": 3}), ""


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    c = _cfg(tmp_path)
    monkeypatch.setattr(jobs, "TEST_RUNNER", fake_photoshop)
    return c


def _ctx(cfg):
    return Context(cfg=cfg, root=Path(cfg["_root"]))


def _pic(cfg, name="a.png", size=(40, 30)):
    p = Path(cfg["_root"]) / "out" / "src" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, (180, 90, 30)).save(p)
    return p


def test_off_means_nothing_runs(cfg):
    with pytest.raises(driver.PhotoshopError, match="switched off"):
        driver.run(cfg, driver.JS_STATUS, {}, runner=fake_photoshop)
    out = Path(cfg["_root"]) / "out" / "j1"
    out.mkdir()
    with pytest.raises(driver.PhotoshopError, match="switched off"):
        jobs.ps_alpha({"type": "ps_alpha", "input": str(_pic(cfg))}, _ctx(cfg), out)
    assert not list(out.glob("*.png"))


def test_only_the_person_switches_it_on(cfg):
    with pytest.raises(driver.PhotoshopError, match="only the person"):
        driver.set_switch(cfg, True, "Claude Opus")
    driver.set_switch(cfg, True, "Pat")
    assert driver.is_on(cfg)
    driver.set_switch(cfg, False, "Claude Opus")              # an assistant may switch it off
    assert not driver.is_on(cfg)


def test_photoshops_own_words_come_back(cfg):
    driver.set_switch(cfg, True, "Pat")
    with pytest.raises(driver.PhotoshopError, match="General Photoshop error"):
        driver.run(cfg, "function main(A){return {}}", {}, runner=fake_photoshop)
    runs = list((Path(cfg["_root"]) / "out" / "photoshop" / "runs").iterdir())
    assert (runs[0] / "script.jsx").exists() and (runs[0] / "answer.txt").exists()   # every run is kept


def test_select_subject_files_a_clean_cutout(cfg):
    driver.set_switch(cfg, True, "Pat")
    out = Path(cfg["_root"]) / "out" / "j2"
    out.mkdir()
    res = jobs.ps_alpha({"type": "ps_alpha", "input": str(_pic(cfg))}, _ctx(cfg), out)
    im = Image.open(out / res["outputs"][0])
    assert im.mode == "RGBA" and im.getchannel("A").getextrema() == (0, 255)
    prov = json.loads((out / "prov.json").read_text())
    assert "Select Subject" in prov["made_by"] and prov["licences"][-1]["role"] == "outside_tool"


def test_an_action_over_copies_of_a_folder(cfg):
    driver.set_switch(cfg, True, "Pat")
    folder = Path(cfg["_root"]) / "out" / "src"
    for n in ("a.png", "b.png", "c.png"):
        _pic(cfg, n)
    before = {p.name: p.read_bytes() for p in folder.iterdir()}
    out = Path(cfg["_root"]) / "out" / "j3"
    out.mkdir()
    res = jobs.ps_action({"type": "ps_action", "folder": str(folder), "set": "Mine", "action": "Warm it"}, _ctx(cfg), out)
    assert sorted(res["outputs"]) == ["a_action.png", "b_action.png", "c_action.png", "contact.png"]
    assert {p.name: p.read_bytes() for p in folder.iterdir()} == before           # the folder is never touched
    assert driver.action_sets(cfg, runner=fake_photoshop)[0]["actions"] == ["Warm it", "Sharpen for web"]


def test_expand_asks_first_every_time(cfg):
    driver.set_switch(cfg, True, "Pat")
    out = Path(cfg["_root"]) / "out" / "j4"
    out.mkdir()
    job = {"type": "ps_expand", "input": str(_pic(cfg)), "left": 0.25, "right": 0.25}
    with pytest.raises(PermissionError, match="credits"):
        jobs.ps_expand(job, _ctx(cfg), out)
    with pytest.raises(PermissionError, match="credits"):
        jobs.ps_expand({**job, "asked": {"by": "Claude Opus", "at": datetime.now().isoformat(), "credits": True}}, _ctx(cfg), out)
    stale = (datetime.now() - timedelta(hours=2)).isoformat(timespec="seconds")
    with pytest.raises(PermissionError, match="ask again"):
        jobs.ps_expand({**job, "asked": {"by": "Pat", "at": stale, "credits": True}}, _ctx(cfg), out)
    fresh = {"by": "Pat", "at": datetime.now().isoformat(timespec="seconds"), "credits": True}
    cfg["tools"] = {"photoshop": {"beta_features": ["Generative Expand"]}}
    with pytest.raises(PermissionError, match="beta"):
        jobs.ps_expand({**job, "asked": fresh}, _ctx(cfg), out)
    cfg["tools"] = {}
    res = jobs.ps_expand({**job, "asked": fresh}, _ctx(cfg), out)
    prov = json.loads((out / "prov.json").read_text())
    gen = prov["licences"][-1]
    assert gen["role"] == "generative" and gen["feature"] == "Generative Expand" and gen["asked"]["by"] == "Pat"
    assert Image.open(out / res["outputs"][0]).size == (60, 30)


def test_the_page_refuses_with_the_switch_off_and_expand_needs_the_persons_yes(cfg, monkeypatch):
    r = page.act(cfg, "g", "bridge_run", {"type": "ps_alpha", "fields": {"input": "x.png"}}, "Pat")
    assert not r["ok"] and ("switched off" in r["message"] or "Windows only" in r["message"])
    monkeypatch.setattr(driver, "need_on", lambda cfg, any_os=False: None)
    r = page.act(cfg, "g", "bridge_run", {"type": "ps_expand", "fields": {"input": "x.png"}}, "Pat")
    assert not r["ok"] and "credits" in r["message"]
    r = page.act(cfg, "g", "bridge_run", {"type": "ps_expand", "credits_yes": True, "fields": {"input": "x.png"}}, "Claude Opus")
    assert not r["ok"] and "credits" in r["message"]
    job = page.build_job(cfg, "g", {"type": "ps_expand", "credits_yes": True, "fields": {"input": "x.png", "asked": "forged"}}, "Pat")
    assert job["asked"]["by"] == "Pat" and job["asked"]["credits"] is True          # the yes is the page's, never the caller's


def test_connector_ops_and_generative_work_needs_the_persons_yes(cfg, monkeypatch):
    from forge.mcpserver import ops
    assert {"photoshop.status", "photoshop.open", "photoshop.run", "photoshop.edit"} <= set(ops.OPS)
    monkeypatch.setattr(driver, "need_on", lambda cfg, any_os=False: None)
    r = page.build_job(cfg, "g", {"type": "ps_edit", "fields": {"input": "x.png", "steps": [{"op": "generative_fill", "prompt": "sky"}]}},
                       "Claude Opus")
    assert "ask him in chat" in r["message"]
    monkeypatch.setattr("forge.suite.settings.identity", lambda path=None: "Pat")
    job = page.build_job(cfg, "g", {"type": "ps_expand", "fields": {"input": "x.png"},
                                    "credits_yes": {"said": "yes, go ahead", "at": datetime.now().isoformat()}}, "Claude Opus")
    assert job["asked"]["by"] == "Pat" and job["asked"]["via"] == "Claude Opus" and job["asked"]["said"] == "yes, go ahead"
    jobs.check_asked(job, cfg)                                            # a fresh yes relayed from chat passes


def test_an_edit_recipe_is_checked_before_photoshop_sees_it(cfg):
    ctx = _ctx(cfg)
    with pytest.raises(ValueError, match="no op"):
        jobs.check_steps([{"op": "eval", "code": "x"}], ctx)
    with pytest.raises(ValueError, match="unknown field"):
        jobs.check_steps([{"op": "levels", "black": 0, "white": 255, "code": "x"}], ctx)
    with pytest.raises(ValueError, match="from"):
        jobs.check_steps([{"op": "unsharp", "amount": 9000}], ctx)
    s = jobs.check_steps([{"op": "select_rect", "x": 0.1, "y": 0.1, "w": 0.2, "h": 0.2, "fraction": True},
                          {"op": "content_aware_fill"}, {"op": "levels", "gamma": 1.1}], ctx)
    assert s[2] == {"op": "levels", "black": 0, "white": 255, "gamma": 1.1}


def test_the_forge_drives_an_edit_and_signs_it(cfg):
    driver.set_switch(cfg, True, "Pat")
    out = Path(cfg["_root"]) / "out" / "j9"
    out.mkdir()
    res = jobs.ps_edit({"type": "ps_edit", "input": str(_pic(cfg)), "who": "Claude Opus", "why": "the seam",
                        "steps": [{"op": "select_rect", "x": 2, "y": 2, "w": 10, "h": 10}, {"op": "content_aware_fill"}]}, _ctx(cfg), out)
    prov = json.loads((out / "prov.json").read_text())
    assert prov["made_by"].startswith("edited by Claude Opus in Adobe Photoshop") and prov["steps"][1]["op"] == "content_aware_fill"
    assert (out / res["outputs"][0]).exists()


def test_swatches_in_and_out(cfg):
    cols = [{"hex": "ff8000", "name": "orange"}, {"hex": "102030", "name": "night"}]
    data = swatches.write_ase(cols)
    back = swatches.read_ase(data)
    assert [c["hex"] for c in back] == ["ff8000", "102030"] and back[0]["name"] == "orange"
    p = Path(cfg["_root"]) / "x.ase"
    p.write_bytes(data)
    dst = swatches.ase_in(cfg, p, "mine")
    assert dst.read_text().split() == ["ff8000", "102030"]
    with pytest.raises(swatches.SwatchError):
        swatches.ase_in(cfg, p, "mine")                                              # never overwrites
    assert swatches.read_ase(swatches.ase_out(cfg, "mine").read_bytes())[1]["hex"] == "102030"


def test_adobe_fonts_never_ship(tmp_path):
    d = tmp_path / "Adobe" / "CoreSync" / "plugins" / "livetype" / ".r"
    d.mkdir(parents=True)
    f = d / ".12345.otf"
    f.write_bytes(b"\x00\x01\x00\x00" + b"\x00" * 40)
    assert not fonts.check(f)["ok"]
    with pytest.raises(fonts.FontRefused):
        fonts.refuse_in_delivery([f, tmp_path / "picture.png"])
    unknown = tmp_path / "x.ttf"
    unknown.write_bytes(b"\x00\x01\x00\x00" + b"\x00" * 40)
    assert not fonts.check(unknown)["ok"]                                            # no licence in it: not guessed


def test_plugin_loads_with_its_job_types():
    from forge import plugins, schema
    h = plugins.load(schema.JOB_TYPES)
    for t in ("roundtrip_in", "studio_cutout", "ps_alpha", "ps_fill", "ps_action", "ps_layers", "ps_expand"):
        assert t in h and t in schema.JOB_TYPES


def test_a_cutout_veil_is_taken_off_and_a_clean_one_left_alone():
    """Measured on the first real run: the Studio's cutout left alpha 18-21 over the whole background."""
    import numpy as np
    a = np.full((40, 40), 20, np.uint8)
    a[10:30, 15:25] = 255
    im = Image.new("RGBA", (40, 40), (200, 100, 50, 255))
    im.putalpha(Image.fromarray(a, "L"))
    out, floor = jobs.take_off_veil(im)
    assert floor == 20 and out.getchannel("A").getpixel((0, 0)) == 0 and out.getchannel("A").getpixel((20, 20)) == 255
    a[a == 20] = 0
    im.putalpha(Image.fromarray(a, "L"))
    assert jobs.take_off_veil(im)[1] == 0


def test_the_forge_edits_a_models_colour_map_into_a_new_try(cfg, monkeypatch):
    import numpy as np
    from forge import roundtrip as rt
    from forge.threed.meshio import Glb
    root = Path(cfg["_root"])
    g = Glb.new()
    ti = g.add_image(Image.new("RGB", (32, 32), (120, 120, 120)))
    g.add_mesh_node(np.array([[0, 0, 0], [1, 0, 0], [1, 0, 1], [0, 0, 1]], float), np.array([[0, 1, 2], [0, 2, 3]]),
                    np.array([[0, 0], [1, 0], [1, 1], [0, 1]], float), {"pbrMetallicRoughness": {"baseColorTexture": {"index": ti}}}, "t")
    g.save(root / "out" / "sign.glb")
    td = root / "games" / "g" / "threed" / "tries" / "sign"
    td.mkdir(parents=True)
    (td / "world-sign-1.json").write_text(json.dumps({"id": "world-sign-1", "who": "sign", "kind": "prop", "licence_keys": [],
                                                      "steps": {"body": {"model": "out/sign.glb"}}, "review": {"state": "waiting"}}))
    driver.set_switch(cfg, True, "Pat")
    tool = {"key": "photoshop", "name": "Adobe Photoshop 2026", "exe": None, "verb": "edited", "licence_key": "Adobe Photoshop 2026"}
    rec = rt.hand_out(cfg, "g", "model", "world-sign-1", tool, who="Claude Opus")

    def paint(cmd, timeout):                    # Photoshop's stand-in: the recipe turns the map red
        js, A = _args(cmd)
        Image.new("RGB", (32, 32), (200, 10, 10)).save(A["output"])
        return 0, "OK" + json.dumps({"output": A["output"], "did": ["fill_color"]}), ""
    monkeypatch.setattr(jobs, "TEST_RUNNER", paint)
    out = root / "out" / "jm"
    out.mkdir()
    res = jobs.ps_edit({"type": "ps_edit", "roundtrip": rec["id"], "file": "sign__colour_1.png", "who": "Claude Opus",
                        "steps": [{"op": "select_all"}, {"op": "fill_color", "rgb": [200, 10, 10]}]}, _ctx(cfg), out)
    tid = res["taken"][0]["try"]
    new = json.loads((td / f"{tid}.json").read_text())
    assert new["edited"] == "edited by Claude Opus in Adobe Photoshop 2026"
    g2 = Glb.load(root / new["steps"]["body"]["model"])
    assert g2.texture_image(g2.j["materials"][0], "baseColorTexture").convert("RGB").getpixel((5, 5)) == (200, 10, 10)


def test_a_standing_permission_covers_generative_and_beta(cfg, monkeypatch):
    monkeypatch.setattr(driver, "need_on", lambda cfg, any_os=False: None)
    (Path(cfg["_root"]) / "local" / "photoshop_permissions.json").write_text(json.dumps(
        {"generative": True, "beta": True, "by": "Pat", "said": "allow anything", "at": "2026-11-27T23:32:00"}))
    cfg["tools"] = {"photoshop": {"beta_features": ["Generative Expand"]}}
    job = page.build_job(cfg, "g", {"type": "ps_expand", "fields": {"input": "x.png"}}, "Claude Opus")
    assert job["asked"]["standing"] and job["allow_beta"] is True
    jobs.check_asked(job, cfg, now=datetime.now() + timedelta(days=30))           # standing: no 30-minute limit
