"""BUILD 116 Part 2 — the round trip: a picture, a texture or a model's colour map goes out as a working copy, the person's
save comes back as a NEW try beside the old one with "edited by <person> in <program>", nothing he saved is replaced,
the same bytes are never taken twice, a wrong shape is refused in plain words, and a model gets the map packed into a
copy of its .glb with the mesh unchanged. Everything in a temporary forge folder."""
import json
import os
import time
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from forge import roundtrip as rt

TOOL = {"key": "photoshop", "name": "Adobe Photoshop 2026", "exe": None, "verb": "edited",
        "licence_key": "Adobe Photoshop 2026"}


def _cfg(tmp):
    for d in ("jobs", "out", "games", "palettes", "logs", "models"):
        (tmp / d).mkdir(exist_ok=True)
    return {"_root": str(tmp), "allow_external_paths": True,
            "paths": {k: str(tmp / k) for k in ("jobs", "out", "games", "palettes", "logs", "models")}}


def _picture_job(cfg, tmp, jid="20261127-100000-crate-ab12", colour=(200, 40, 40)):
    out = tmp / "out" / jid
    out.mkdir(parents=True)
    Image.new("RGB", (64, 48), colour).save(out / "crate.png")
    (out / "prov.json").write_text(json.dumps({"licences": [{"role": "model", "file": "x", "commercial_ok": True}]}))
    for s in ("pending", "running", "done", "failed", "paused"):
        (tmp / "jobs" / s).mkdir(parents=True, exist_ok=True)
    (tmp / "jobs" / "done" / f"{jid}.json").write_text(json.dumps(
        {"id": jid, "type": "render", "name": "crate", "batch": "props", "_wanted": "prop/crate",
         "result": {"outputs": ["crate.png"]}}))
    return jid


def _save(p: Path, im, age=10.0):
    im.save(p)
    t = time.time() - age
    os.utime(p, (t, t))


def _run_inline(cfg):
    """run_job stand-in: the handler in this process, the job written as done (no queue, no worker)."""
    from forge.jobs.common import Context
    made = []

    def run(c, job):
        jid = f"rt-{len(made) + 1}"
        out = Path(cfg["paths"]["out"]) / jid
        out.mkdir(parents=True)
        res = rt.handle_in({**job, "id": jid}, Context(cfg=cfg, root=Path(cfg["_root"])), out)
        made.append((jid, job, res))
        return jid
    return run, made


def test_picture_out_and_back_is_a_new_try(tmp_path, monkeypatch):
    monkeypatch.setattr(rt, "person", lambda: "Pat")
    cfg = _cfg(tmp_path)
    jid = _picture_job(cfg, tmp_path)
    r = rt.hand_out(cfg, "g", "picture", jid, TOOL)
    work = Path(r["paths"][0])
    assert work.exists() and work.parent.name == "work"
    assert (tmp_path / "out" / jid / "crate.png").read_bytes() != b""        # the original stays where it was
    run, made = _run_inline(cfg)
    assert rt.take_back(cfg, r["id"], run)["taken"] == []                   # nothing saved yet: nothing taken
    _save(work, Image.new("RGB", (64, 48), (10, 200, 10)))
    rep = rt.take_back(cfg, r["id"], run)
    assert len(rep["taken"]) == 1 and not rep["errors"]
    jid2, job, res = made[0]
    prov = json.loads((tmp_path / "out" / jid2 / "prov.json").read_text())
    assert prov["edited"] == "edited by Pat in Adobe Photoshop 2026"
    assert job["_wanted"] == "prop/crate" and job["source_job"] == jid      # beside the old one, for the same wanted item
    assert prov["licences"][0]["commercial_ok"] is True and prov["licences"][-1]["role"] == "outside_tool"
    assert (tmp_path / "out" / jid2 / "crate.png").exists() and (tmp_path / "out" / jid2 / "contact.png").exists()
    # the same bytes are not taken twice; a later save is a second try; every save is kept
    assert rt.take_back(cfg, r["id"], run)["taken"] == []
    _save(work, Image.new("RGB", (64, 48), (10, 10, 200)))
    assert len(rt.take_back(cfg, r["id"], run)["taken"]) == 1
    assert len(made) == 2
    assert sorted(p.name for p in (tmp_path / "out" / "roundtrip" / r["id"] / "taken").iterdir()) == ["01_crate.png", "02_crate.png"]


def test_a_save_still_being_written_waits(tmp_path):
    cfg = _cfg(tmp_path)
    jid = _picture_job(cfg, tmp_path)
    r = rt.hand_out(cfg, "g", "picture", jid, TOOL)
    run, made = _run_inline(cfg)
    Image.new("RGB", (64, 48), (1, 2, 3)).save(r["paths"][0])               # just now: not settled
    assert rt.take_back(cfg, r["id"], run)["taken"] == []
    assert rt.take_back(cfg, r["id"], run, now=time.time() + rt.SETTLE + 1)["taken"]


def test_save_as_another_name_and_a_wrong_shape(tmp_path):
    cfg = _cfg(tmp_path)
    jid = _picture_job(cfg, tmp_path)
    r = rt.hand_out(cfg, "g", "picture", jid, TOOL)
    run, made = _run_inline(cfg)
    work = Path(r["paths"][0]).parent
    _save(work / "crate copy.png", Image.new("RGB", (128, 96), (9, 9, 9)))   # same shape, twice the size: scaled
    _save(work / "wide.png", Image.new("RGB", (200, 48), (9, 9, 9)))         # another shape: refused, said plainly
    rep = rt.take_back(cfg, r["id"], run)
    assert len(rep["taken"]) == 1 and len(rep["errors"]) == 1
    assert "different shape" in rep["errors"][0]
    rec = rt.load(cfg, r["id"])
    assert rec["state"] == "open"                                              # stays open for the next save


def test_texture_must_be_inside_the_forge(tmp_path):
    cfg = _cfg(tmp_path)
    p = tmp_path / "out" / "tex.png"
    Image.new("RGB", (8, 8)).save(p)
    assert rt.hand_out(cfg, "g", "texture", str(p), TOOL)["kind"] == "texture"
    other = tmp_path.parent / f"{tmp_path.name}_elsewhere.png"
    Image.new("RGB", (8, 8)).save(other)
    with pytest.raises(rt.RoundTripError, match="outside"):
        rt.hand_out(cfg, "g", "texture", str(other), TOOL)


def _glb(path, colour=(120, 120, 120)):
    from forge.threed.meshio import Glb
    g = Glb.new()
    ti = g.add_image(Image.new("RGB", (32, 32), colour))
    P = np.array([[0, 0, 0], [1, 0, 0], [1, 0, 1], [0, 0, 1]], float)
    F = np.array([[0, 1, 2], [0, 2, 3]])
    UV = np.array([[0, 0], [1, 0], [1, 1], [0, 1]], float)
    g.add_mesh_node(P, F, UV, {"pbrMetallicRoughness": {"baseColorTexture": {"index": ti}}}, "thing")
    g.save(path)
    return path


def test_model_colour_map_round_trip(tmp_path, monkeypatch):
    monkeypatch.setattr(rt, "person", lambda: "Pat")
    cfg = _cfg(tmp_path)
    model = _glb(tmp_path / "out" / "van.glb")
    tdir = tmp_path / "games" / "g" / "threed" / "tries" / "van"
    tdir.mkdir(parents=True)
    old = {"id": "world-van-1-1127", "who": "van", "who_name": "van", "kind": "prop", "licence_keys": ["trellis2"],
           "steps": {"body": {"state": "done", "model": "out/van.glb", "job": "x"}}, "review": {"state": "waiting"}}
    (tdir / "world-van-1-1127.json").write_text(json.dumps(old))
    r = rt.hand_out(cfg, "g", "model", "world-van-1-1127", TOOL)
    work = Path(r["paths"][0])
    assert work.name == "van__colour_1.png"
    im = Image.open(work).convert("RGB")
    im.paste((250, 0, 0), (0, 0, 16, 16))
    _save(work, im)
    rep = rt.take_back(cfg, r["id"])
    assert not rep["errors"], rep
    t = rep["taken"][0]
    new = json.loads(next(tdir.glob(f"{t['try']}.json")).read_text())
    assert new["parent"] == "world-van-1-1127" and new["review"]["state"] == "waiting"
    assert new["edited"] == "edited by Pat in Adobe Photoshop 2026"
    assert "job" not in new["steps"]["body"]                                     # nothing refreshes it back to the old file
    assert new["licence_keys"] == ["trellis2", "tool:Adobe Photoshop 2026"]
    from forge.threed.meshio import Glb
    g2 = Glb.load(tmp_path / new["steps"]["body"]["model"])
    px = g2.texture_image(g2.j["materials"][0], "baseColorTexture").convert("RGB").getpixel((2, 2))
    assert px == (250, 0, 0)
    g1 = Glb.load(model)                                                          # the old model is untouched
    assert g1.texture_image(g1.j["materials"][0], "baseColorTexture").convert("RGB").getpixel((2, 2)) == (120, 120, 120)
    assert json.loads((tdir / "world-van-1-1127.json").read_text()) == old       # and so is the old try


def test_nothing_in_the_roundtrip_names_a_game():
    import forge.roundtrip as m
    from forge.plugins import photoshop
    root = Path(m.__file__).parent
    words = ["turing", "linden", "sarah", "valkyrie", "william"]
    for f in [Path(m.__file__)] + sorted((root / "plugins" / "photoshop").glob("*.*")):
        low = f.read_text(encoding="utf-8").lower()
        for w in words:
            assert w not in low, f"{f.name} names {w}"


def test_through_the_forges_own_queue(tmp_path, monkeypatch):
    """The real path: the save becomes a job in jobs/, run in this process, finished in jobs/done with its result."""
    monkeypatch.setattr(rt, "person", lambda: "Pat")
    cfg = _cfg(tmp_path)
    jid = _picture_job(cfg, tmp_path)
    r = rt.hand_out(cfg, "g", "picture", jid, TOOL)
    _save(Path(r["paths"][0]), Image.new("RGB", (64, 48), (0, 0, 0)))
    rep = rt.scan(cfg)
    assert len(rep["taken"]) == 1, rep
    new = rep["taken"][0]["job"]
    done = json.loads((tmp_path / "jobs" / "done" / f"{new}.json").read_text())
    assert done["type"] == "roundtrip_in" and done["result"]["edited"] == "edited by Pat in Adobe Photoshop 2026"
    assert done["_wanted"] == "prop/crate"


def test_a_painted_model_carries_the_programs_licence_line():
    """Waiting package 2026-11-27_b116_f2_hand_edited_models: 'tool:<name version>' reads the person's tool register."""
    from forge.threed import licences as L
    if not hasattr(L, "_tool"):
        pytest.skip("the waiting package 2026-11-27_b116_f2_hand_edited_models is not put in yet")
    assert not L.all_ok(["tool:A program nobody recorded 1.0"])
    assert "not on file" in L.lines(["tool:A program nobody recorded 1.0"])[0]
