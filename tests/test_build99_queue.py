"""BUILD 99 parts 2–4 — a queue that does not stall, a log that only says ERROR when something failed, and knowing why the
art stopped.

a row of shrubs failed three times running at VaeDecodeShapeTrellis (CUDA out of memory), 935 s each, and the daily redo
put it back each time. Out of memory is now its own kind of failure: never retried on the card alone, moved to the hybrid
lane at full resolution, held for a person if it fails there too. The redo never puts back a thing that failed twice
running for the same reason. The art down from 00:42 to 03:52 was William playing games: the heartbeat now says why it
stopped, and pause_art.bat frees the card kindly.
"""
from __future__ import annotations

import importlib.util
import json
import logging
import sys
import types
from pathlib import Path

import pytest

from forge.threed import hybrid, redo, stops, world
from forge.threed.env import RigEnv, run_blender

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_world_build39 import _cfg, _list  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
OOM = ("no 3D model was made: ComfyUI reported an error:\nVaeDecodeShapeTrellis (node 92): torch.OutOfMemoryError: Allocation "
       "on device 0 would exceed allowed memory. (out of memory)\nCurrently allocated     : 11.27 GiB\nRequested               : "
       "3.91 GiB\nDevice limit            : 16.00 GiB")


def test_out_of_memory_is_its_own_kind_of_failure():
    assert hybrid.is_oom(OOM) and hybrid.step_of(OOM) == "VaeDecodeShapeTrellis"
    assert hybrid.kind_of(OOM) == "oom at VaeDecodeShapeTrellis"
    assert not hybrid.is_oom("no 3D model was made: ComfyUI reported an error:\nKSampler (node 3): bad seed")
    assert hybrid.kind_of("TimeoutError: no answer after 60 minutes") == "timeout"
    a = hybrid.after_failure({}, {"state": "failed", "error": OOM}, hybrid_run=False)
    assert a["state"] == hybrid.STATE and a["hybrid"] and "never tried again on the card alone" in a["why"][0]
    b = hybrid.after_failure({}, {"state": "failed", "error": OOM}, hybrid_run=True)
    assert b["state"] == "held" and b["held_by"] == "hybrid lane" and hybrid.HELD_WHY in b["why"][0]
    c = hybrid.after_failure({}, {"state": "failed", "error": "something else"}, hybrid_run=False)
    assert c["state"] == "failed"


def test_the_hybrid_lane_takes_its_turn_one_thing_at_a_time():
    items = [{"id": "a", "state": "wanted", "hold": False}, {"id": "h", "state": hybrid.STATE, "hold": False},
             {"id": "h2", "state": hybrid.STATE, "hold": True}]
    assert hybrid.pick(items, 0, None, None)["id"] == "h"                  # the normal list is empty
    assert hybrid.pick(items, 2, None, items[0]) is None                   # normal things first …
    assert hybrid.pick(items, 6, None, items[0])["id"] == "h"              # … then one hybrid thing after six
    assert hybrid.pick(items, 6, {"threed": {"hybrid": {"every": 10}}}, items[0]) is None
    assert hybrid.pick(items, 6, None, None, ready=False) is None          # ComfyUI has not loaded the hybrid decoders
    s = hybrid.summary(items, None, ready=False)
    assert s["waiting"] == ["h"] and s["line"].startswith("hybrid: 1 waiting, ~2 h") and "next start" in s["line"]


def test_the_hybrid_request_swaps_only_the_decoders_and_keeps_full_resolution():
    prompt = {"92": {"class_type": "VaeDecodeShapeTrellis", "inputs": {"samples": ["90", 0], "vae": ["4", 0]}},
              "93": {"class_type": "VaeDecodeTextureTrellis", "inputs": {"samples": ["91", 0], "vae": ["4", 0],
                                                                          "shape_subdivides": ["92", 1]}},
              "80": {"class_type": "Trellis2ShapeStage", "inputs": {"resolution": 1024}}}
    out, swapped = hybrid.swap(prompt, {"VaeDecodeShapeTrellisHybrid": {}, "VaeDecodeTextureTrellisHybrid": {}})
    assert out["92"]["class_type"] == "VaeDecodeShapeTrellisHybrid" and out["92"]["inputs"]["offload"] == "gpu_then_cpu"
    assert out["93"]["inputs"]["shape_subdivides"] == ["92", 1] and out["80"] == prompt["80"] and len(swapped) == 2
    assert prompt["92"]["class_type"] == "VaeDecodeShapeTrellis"           # the template is never changed
    assert hybrid.swap(prompt, {})[1] == [] and not hybrid.nodes_ready({"VaeDecodeShapeTrellisHybrid": {}})


def test_the_world_queue_never_loops_an_out_of_memory_thing(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path)
    _list(tmp_path, [{"id": "hedge", "kind": "prop", "tier": "small_prop", "words": "a row of shrubs", "real_size_m": {"width": 3}},
                     {"id": "chair", "kind": "prop", "tier": "small_prop", "words": "a chair", "real_size_m": {"width": 1}}])
    seen = []

    def fake(cfg_, gid, e, out, hybrid=False, **kw):
        seen.append((e["id"], hybrid))
        return {"state": "failed", "error": OOM}
    monkeypatch.setattr(world, "_make_thing", fake)
    e = next(x for x in world.merged(cfg, "g1")[0] if x["id"] == "hedge")
    st = world.make(cfg, "g1", e)
    assert st["state"] == hybrid.STATE and st.get("retry_after", 0) == 0
    items = world.merged(cfg, "g1")[0]
    assert world.next_item(items)["id"] == "chair"                          # never the card-alone path again
    h = world._hybrid_turn(cfg, items, None, 0, {"at": 1e18, "ok": True})
    assert h["id"] == "hedge"
    world._start_hybrid(cfg, "g1", h)
    st = world.make(cfg, "g1", next(x for x in world.merged(cfg, "g1")[0] if x["id"] == "hedge"))
    assert seen[-1] == ("hedge", True) and st["state"] == "held" and hybrid.HELD_WHY in st["why"][0]
    assert world.next_item(world.merged(cfg, "g1")[0])["id"] == "chair"


def test_the_redo_moves_out_of_memory_to_the_hybrid_lane_and_stops_putting_back_a_repeated_failure(tmp_path):
    cfg = _cfg(tmp_path)
    _list(tmp_path, [{"id": "row", "kind": "prop", "tier": "small_prop", "words": "a row", "real_size_m": {"width": 3}},
                     {"id": "lamp", "kind": "prop", "tier": "small_prop", "words": "a lamp", "real_size_m": {"width": 1}}])
    world.write_state(cfg, "g1", "row", {"state": "failed", "error": OOM, "tries": 2})
    bad = "no 3D model was made: ComfyUI reported an error:\nKSampler (node 3): something broke"
    world.write_state(cfg, "g1", "lamp", {"state": "failed", "error": bad, "tries": 1})
    p = redo.plan(cfg, "g1")
    assert p["to_hybrid"] == ["row"] and p["again"] == ["lamp"]
    r = redo.do(cfg, "g1", releases=False)
    assert r["to_hybrid"] == ["row"] and world.read_state(cfg, "g1", "row")["state"] == hybrid.STATE
    world.write_state(cfg, "g1", "lamp", {"state": "failed", "error": bad, "tries": 2})   # it failed again, the same way
    p2 = redo.plan(cfg, "g1")
    assert p2["again"] == [] and [t["id"] for t in p2["tired"]] == ["lamp"] and p2["tired"][0]["twice"]


def test_a_stop_leaves_its_reason_behind(tmp_path):
    p = tmp_path / "_launcher.json"
    prev = stops.read_previous(p, {"beat": 1.0e9, "step": "making", "item": "x"})
    assert prev["how"].startswith("killed or closed without a word") and prev["item"] == "x" and prev["gap_minutes"] > 0
    said = stops.read_previous(p, {"beat": 1.0e9, "stopped_how": {"at": "2026-11-22T00:42:00", "how": "window closed"}})
    assert said["how"] == "window closed"
    assert stops.asked_how(tmp_path) == "stop asked"
    (tmp_path / "STOP").write_text("asked by Claude Opus at now\n", encoding="utf-8")
    assert stops.asked_how(tmp_path) == "stop asked by Claude Opus at now"
    (tmp_path / "PAUSED").write_text("now\nby William\n", encoding="utf-8")
    assert stops.asked_how(tmp_path) == "paused by William"
    assert stops.parked(tmp_path, "ComfyUI reported an error: Processing interrupted") and not stops.parked(tmp_path, OOM)
    ls = stops.last_stop({"stopped_how": {"at": "2026-11-22T00:42:00", "how": "paused by William"}}, alive=False)
    assert ls["how"] == "paused by William" and ls["until"] == "still stopped"


def test_the_queue_writes_why_it_stopped(tmp_path):
    import threading
    import time as _t
    cfg = _cfg(tmp_path)
    world.run(cfg, "g1", until_empty=True, poll=0.01, check_machine=False)
    d = json.loads((world.world_dir(cfg, "g1") / "_launcher.json").read_text(encoding="utf-8"))
    assert d["step"] == "stopped" and d["stopped_how"]["how"] == "ended"
    th = threading.Thread(target=world.run, args=(cfg, "g1"), kwargs={"poll": 0.05, "check_machine": False}, daemon=True)
    th.start()
    _t.sleep(0.6)
    world.ask_stop(cfg, "g1", who="the test")
    th.join(20)
    assert not th.is_alive()
    d = json.loads((world.world_dir(cfg, "g1") / "_launcher.json").read_text(encoding="utf-8"))
    assert d["stopped_how"]["how"].startswith("stop asked by the test") and d["last_stop"]["how"] == "ended"
    assert world.launcher_state(cfg, "g1")["last_stop"]["how"].startswith("stop asked by the test")


def test_pause_and_resume_for_williams_games(tmp_path):
    from forge import art_pause
    from forge.around_the_clock import Clock
    cfg = {**_cfg(tmp_path), "comfy": {"url": "http://127.0.0.1:9"}}
    said = []
    r = art_pause.pause(cfg, "g1", now=True, who="William", wait_minutes=0.01, say=said.append)
    wd = world.world_dir(cfg, "g1")
    assert r["paused"] and (wd / "PAUSED").exists() and (wd / "STOP").exists() and "resume_art.bat" in said[-1]
    assert art_pause.status(cfg, "g1")["paused"]

    class M:                                    # the launcher's machine, as far as a pause is concerned
        def __init__(self):
            self.wd, self.started = wd, 0

        def comfy_up(self):
            raise AssertionError("ComfyUI is left alone while paused")

        def queue_state(self):
            return {"running": False}

        def start_queue(self):
            raise AssertionError("nothing is started while paused")

        def stop_marks(self):
            return 1e12

        def put_in_marks(self):
            return 0.0, False

        def heart_path(self):
            return wd / "_around_the_clock.json"
    c = Clock(M(), "g1", redo=False, out=lambda s: None)
    c.started = 0
    assert c._queue(100.0) is None and c.step.startswith("paused by William")
    c._comfy(100.0)
    r = art_pause.resume(cfg, "g1", say=said.append, start_launcher=False)
    assert r["resumed"] and not (wd / "PAUSED").exists() and not (wd / "STOP").exists()
    assert (REPO / "pause_art.bat").exists() and (REPO / "resume_art.bat").exists()
    assert "forge.art_pause pause" in (REPO / "pause_art.bat").read_text(encoding="utf-8")


def test_the_draco_line_is_not_an_error_any_more(tmp_path, caplog):
    script = tmp_path / "say.py"
    script.write_text("print('ERROR Draco mesh compression is not available because library could not be found at X')\n"
                      "print('ERROR Draco mesh compression is not available because library could not be found at X')\n"
                      "print('a real line')\n", encoding="utf-8")
    import forge.threed.env as envmod
    old = envmod.BLENDER_SCRIPTS
    envmod.BLENDER_SCRIPTS = tmp_path
    try:
        lg = logging.getLogger("b99.draco")
        with caplog.at_level(logging.INFO, logger="b99.draco"):
            code, lines = run_blender(RigEnv(root=tmp_path, rig=tmp_path / "rig"), "say.py", [], 1, log=lg, python=sys.executable)
    finally:
        envmod.BLENDER_SCRIPTS = old
    text = caplog.text
    assert code == 0 and "ERROR" not in text and "a real line" in text and text.count("Draco") == 1
    for f in ("cloth_pin", "house_kit", "merge_libraries", "join_head", "build_stage", "fit_motions", "tidy_model", "keyed_moves",
              "grow_tree"):
        src = (REPO / "forge" / "threed" / "blender" / f"{f}.py").read_text(encoding="utf-8")
        assert src.count("bpy.ops.export_scene.gltf(") == src.count("export_draco_mesh_compression_enable=False"), f


def _fake_comfy(monkeypatch, oom_on_gpu: bool):
    torch = types.ModuleType("torch")

    class OOM(RuntimeError):
        pass
    torch.OutOfMemoryError = OOM
    torch.float32 = "float32"
    torch.device = lambda name: f"dev:{name}"

    class _IM:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    torch.inference_mode = lambda: _IM()
    mm = types.ModuleType("comfy.model_management")
    mm.calls = []
    mm.unload_all_models = lambda: mm.calls.append("unload")
    mm.soft_empty_cache = lambda: mm.calls.append("empty")
    mm.get_torch_device = lambda: "dev:cuda"
    mm.intermediate_device = lambda: "dev:cpu"
    comfy = types.ModuleType("comfy")
    comfy.model_management, comfy.utils, comfy.latent_formats = mm, types.ModuleType("u"), types.ModuleType("l")
    for k, v in {"torch": torch, "comfy": comfy, "comfy.model_management": mm}.items():
        monkeypatch.setitem(sys.modules, k, v)
    t2 = types.ModuleType("nodes_trellis2")
    t2.comfy = comfy

    class Model:
        def to(self, *a):
            self.moved = a
            return self

        def eval(self):
            return self
    vae = types.SimpleNamespace(first_stage_model=Model(), vae_dtype="bf16", prepare_decode=lambda *a, **k: None)

    def decode(v):                               # ComfyUI's own decoder, as far as devices go
        dev = t2.comfy.model_management.get_torch_device()
        if dev == "dev:cuda" and oom_on_gpu:
            raise OOM("CUDA out of memory")
        return ("mesh", dev, v.vae_dtype)
    return t2, vae, decode, mm


def _node_module():
    p = REPO / "forge" / "threed" / "comfy_nodes" / "forge_hybrid_decode.py"
    spec = importlib.util.spec_from_file_location("forge_hybrid_decode", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_hybrid_decoders_are_put_where_comfyui_loads_them(tmp_path):
    comfy = tmp_path / "engines" / "ComfyUI"
    (comfy / "custom_nodes").mkdir(parents=True)
    r = hybrid.install_node({"_root": str(tmp_path)})
    dst = comfy / "custom_nodes" / "forge_hybrid_decode.py"
    assert r["installed"] and dst.read_bytes() == (REPO / "forge" / "threed" / "comfy_nodes" / "forge_hybrid_decode.py").read_bytes()
    assert hybrid.install_node({"_root": str(tmp_path)})["installed"] is False        # already there: left alone
    assert hybrid.install_node({"_root": str(tmp_path / "nowhere")})["installed"] is False


def test_the_hybrid_decoder_tries_the_card_alone_then_the_processor(monkeypatch):
    node = _node_module()
    t2, vae, decode, mm = _fake_comfy(monkeypatch, oom_on_gpu=False)
    assert node.run_hybrid(decode, vae, "gpu_then_cpu", t2) == ("mesh", "dev:cuda", "bf16") and mm.calls[:2] == ["unload", "empty"]
    t2, vae, decode, mm = _fake_comfy(monkeypatch, oom_on_gpu=True)
    real = t2.comfy
    out = node.run_hybrid(decode, vae, "gpu_then_cpu", t2)
    assert out == ("mesh", "dev:cpu", "float32") and t2.comfy is real        # ComfyUI's own module is given back as it was
    with pytest.raises(Exception):
        node.run_hybrid(decode, vae, "gpu", t2)                               # card only: the failure is said, not hidden
    assert node.run_hybrid(decode, vae, "cpu", t2)[1] == "dev:cpu"
