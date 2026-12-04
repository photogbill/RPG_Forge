"""BUILD 116 Part 3 — the Craft apps: a download is unpacked only when it is the pinned release (sha256 and md5), the
licence line goes into the person's register as the release states it, the flipbook sheet is the forge's format, the
TextureCraft round trip prepares a project and takes a saved project back as a new try on a copy of the model (a
stand-in command line here; the real one was measured on a real model, docs/CRAFT_APPS.md)."""
import hashlib
import io
import json
import os
import stat
import sys
import time
import zipfile
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from forge.plugins.craft import apps, jobs


def _cfg(tmp):
    for d in ("jobs", "out", "games", "palettes", "logs", "models"):
        (tmp / d).mkdir(exist_ok=True)
    return {"_root": str(tmp), "allow_external_paths": True,
            "paths": {k: str(tmp / k) for k in ("jobs", "out", "games", "palettes", "logs", "models")}}


def test_only_the_pinned_release_is_unpacked(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("vectorcraft-0.24.1-windows-x64-portable/vectorcraft.exe", b"exe")
        z.writestr("vectorcraft-0.24.1-windows-x64-portable/portable.txt", b"portable")
        z.writestr("vectorcraft-0.24.1-windows-x64-portable/../evil.txt", b"no")
    data = buf.getvalue()
    pin = {**apps.PINS["vectorcraft"], "sha256": hashlib.sha256(data).hexdigest(), "md5": hashlib.md5(data).hexdigest()}
    monkeypatch.setattr(apps, "PINS", {"vectorcraft": pin})
    added = []
    monkeypatch.setattr(apps, "register_licence", lambda app: added.append(app) or app)
    rep = apps.get(cfg, say=lambda s: None, fetch=lambda url, dest: dest.write_bytes(b"something else"))
    assert "not the pinned release" in rep["vectorcraft"] and not apps.folder(cfg, "vectorcraft").exists()
    rep = apps.get(cfg, say=lambda s: None, fetch=lambda url, dest: dest.write_bytes(data))
    d = apps.folder(cfg, "vectorcraft")
    assert rep["vectorcraft"] == "unpacked" and (d / "vectorcraft.exe").exists() and (d / "portable.txt").exists()
    assert not (tmp_path / "engines" / "craft" / "vectorcraft" / "evil.txt").exists()
    assert json.loads((d / "PINNED.json").read_text())["commit"] == pin["commit"] and added == ["vectorcraft"]
    assert apps.get(cfg, say=lambda s: None, fetch=lambda *a: pytest.fail("fetched twice"))["vectorcraft"] == "here"


def test_pins_are_whole():
    for app, p in apps.PINS.items():
        assert len(p["sha256"]) == 64 and len(p["md5"]) == 32 and len(p["commit"]) == 40, app
        assert p["file"].startswith(f"{app}-{p['version']}-windows-x64-portable")
    assert "MIT OR Apache-2.0" in apps.LICENCE


def test_flipbook_sheet_is_the_forges_format(tmp_path):
    frames = []
    for i in range(5):
        p = tmp_path / f"f_{i:04d}.png"
        Image.new("RGBA", (8, 6), (i * 40, 0, 0, 255)).save(p)
        frames.append(p)
    meta = jobs.sheet(frames, tmp_path / "s.png")
    assert meta == {"frames": 5, "grid": 3, "frame_px": [8, 6]}
    im = Image.open(tmp_path / "s.png")
    assert im.size == (24, 18) and im.getpixel((8 + 1, 1))[0] == 40 and im.getpixel((1, 6 + 1))[0] == 120
    assert im.getpixel((23, 17))[3] == 0                                           # unused cells stay clear


FAKE_TC = r'''#!/usr/bin/env python3
import json, sys, shutil
from pathlib import Path
a = sys.argv[1:]
if a[0] == "batch":
    s = json.loads(Path(a[1]).read_text()); Path(s["save"]).write_text(json.dumps({"from": s["open"], "steps": s["steps"]}))
elif a[0] == "export":
    from PIL import Image
    p = json.loads(Path(a[1]).read_text()); col = p.get("paint", [120, 120, 120])
    Image.new("RGB", (int(a[a.index("--size") + 1]),) * 2, tuple(col)).save(Path(a[2]) / "mesh_Material_0_baseColor.png")
    Image.new("L", (4, 4)).save(Path(a[2]) / "mesh_Material_0_roughness.png")
'''


def _glb(path):
    from forge.threed.meshio import Glb
    g = Glb.new()
    ti = g.add_image(Image.new("RGB", (32, 32), (120, 120, 120)))
    P = np.array([[0, 0, 0], [1, 0, 0], [1, 0, 1], [0, 0, 1]], float)
    g.add_mesh_node(P, np.array([[0, 1, 2], [0, 2, 3]]), np.array([[0, 0], [1, 0], [1, 1], [0, 1]], float),
                    {"pbrMetallicRoughness": {"baseColorTexture": {"index": ti}}}, "thing")
    g.save(path)


@pytest.mark.skipif(os.name == "nt", reason="the stand-in command line is a Python script with a #! line")
def test_texturecraft_round_trip(tmp_path, monkeypatch):
    from forge import roundtrip as rt
    monkeypatch.setattr(rt, "person", lambda: "Pat")
    cfg = _cfg(tmp_path)
    fake = tmp_path / "tc-cli"
    fake.write_text(FAKE_TC.replace("#!/usr/bin/env python3", "#!" + sys.executable))
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    cfg["tools"] = {"texturecraft": {"cli": str(fake)}}
    _glb(tmp_path / "out" / "lamp.glb")
    td = tmp_path / "games" / "g" / "threed" / "tries" / "lamp"
    td.mkdir(parents=True)
    (td / "world-lamp-1.json").write_text(json.dumps({"id": "world-lamp-1", "who": "lamp", "kind": "prop", "licence_keys": [],
                                                      "steps": {"body": {"model": "out/lamp.glb"}}, "review": {"state": "waiting"}}))
    tool = {"key": "texturecraft", "name": "TextureCraft 0.6.1", "exe": None, "verb": "made", "licence_key": "TextureCraft 0.6.1",
            "hooks": "forge.plugins.craft.texturecraft", "back_exts": [".tcraft"]}
    r = rt.hand_out(cfg, "g", "model", "world-lamp-1", tool)
    tc = Path(r["paths"][0])
    assert tc.suffix == ".tcraft" and json.loads(tc.read_text())["steps"][2]["params"]["image"] == "lamp__colour_1.png"
    assert rt.take_back(cfg, r["id"])["taken"] == []                               # the prepared project, unsaved: nothing
    d = json.loads(tc.read_text())
    d["paint"] = [10, 200, 10]
    tc.write_text(json.dumps(d))
    t = time.time() - 10
    os.utime(tc, (t, t))
    rep = rt.take_back(cfg, r["id"])
    assert not rep["errors"], rep
    new = json.loads(next(td.glob(rep["taken"][0]["try"] + ".json")).read_text())
    assert new["edited"] == "made by Pat in TextureCraft 0.6.1" and new["licence_keys"] == ["tool:TextureCraft 0.6.1"]
    from forge.threed.meshio import Glb
    g = Glb.load(tmp_path / new["steps"]["body"]["model"])
    assert g.texture_image(g.j["materials"][0], "baseColorTexture").convert("RGB").getpixel((3, 3)) == (10, 200, 10)


def test_craft_plugin_loads():
    from forge import plugins, schema
    h = plugins.load(schema.JOB_TYPES)
    assert {"craft_icons", "craft_flipbook"} <= set(h)


def test_nothing_in_craft_names_a_game():
    root = Path(apps.__file__).parent
    for f in root.glob("*.py"):
        low = f.read_text(encoding="utf-8").lower()
        for w in ("turing", "linden", "sarah", "william"):
            assert w not in low, f"{f.name} names {w}"
