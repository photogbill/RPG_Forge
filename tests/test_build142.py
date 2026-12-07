"""BUILD 142: a face painted from its picture (Part 1), the size a thing is made at by tier and the 512 request (Part 3).
No card, no ComfyUI, no Blender: synthetic meshes and the saved stand-in node list."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from forge.threed import face_paint as fp, template, world

REPO = Path(__file__).resolve().parents[1]


# ------------------------------------------------------------------------------------------------ Part 1
def test_facing_weight_is_full_ahead_and_nothing_by_sixty_degrees():
    nz = np.cos(np.radians([0, fp.FULL_DEG, 45, fp.FEATHER_DEG, 80]))
    w = fp.facing_weight(nz)
    assert w[0] == 1 and w[1] == pytest.approx(1) and 0 < w[2] < 1 and w[3] == pytest.approx(0) and w[4] == 0
    assert np.all(np.diff(w) <= 1e-12)


def test_the_measurement_decides_in_place_or_the_heads_own_map():
    assert fp.choose_mode({"face_proper": {"texels_per_px": 2.84}}) == "in_place"
    assert fp.choose_mode({"face_proper": {"texels_per_px": 0.97}}) == "own_map"
    assert fp.choose_mode({}) == "own_map"


def _grid_head(n=24):
    """A standing slab with a dome for a head, facing +z: enough for head_faces and split_head."""
    ys = np.linspace(0, 1, n)
    xs = np.linspace(-0.15, 0.15, n // 2)
    P, UV = [], []
    for y in ys:
        for x in xs:
            z = 0.05 + (0.06 * np.sqrt(max(0.0, 1 - (x / 0.15) ** 2)) if y > 6 / 7 else 0.0)
            P.append([x, y, z])
            UV.append([(x + 0.15) / 0.3, 1 - y])
    P, UV = np.array(P), np.array(UV)
    w = len(xs)
    F = []
    for j in range(n - 1):
        for i in range(w - 1):
            a, b, c, d = j * w + i, j * w + i + 1, (j + 1) * w + i, (j + 1) * w + i + 1
            F += [[a, c, b], [b, c, d]]
    return {"P": P, "F": np.array(F), "UV": UV, "N": None, "materials": [{}]}


def test_the_head_is_the_top_seventh_and_faces_the_front():
    m = _grid_head()
    head, nz = fp.head_faces(m)
    yc = m["P"][m["F"], 1].mean(1)
    assert head.any() and yc[head].min() >= 1 - 1 / 7 - 1e-9 and not head[yc < 0.8].any()
    assert (np.abs(nz) > 0.5).mean() > 0.5


def test_vertex_facing_is_smooth_where_face_normals_are_noisy():
    m = _grid_head()
    rng = np.random.default_rng(1)
    m["P"] = m["P"] + np.c_[np.zeros(len(m["P"])), np.zeros(len(m["P"])), rng.normal(0, 0.002, len(m["P"]))]
    vz = fp.vertex_facing(m)
    assert vz.std() < 0.2


def test_a_heads_own_map_shares_every_vertex_and_keeps_the_shape(tmp_path):
    from PIL import Image
    from forge.threed.meshio import Glb
    from forge.threed.face_try import _same_shape
    m = _grid_head()
    g = Glb.new()
    tex = Image.new("RGB", (64, 64), (200, 150, 120))
    g.add_mesh_node(m["P"], m["F"], m["UV"], {"name": "body"}, "body")
    if not (g.j["materials"][0].get("pbrMetallicRoughness") or {}).get("baseColorTexture"):
        ti = g.add_image(tex)
        g.j["materials"][0].setdefault("pbrMetallicRoughness", {})["baseColorTexture"] = {"index": ti}
    src = tmp_path / "a.glb"
    g.save(src)
    g = Glb.load(src)
    before = g.mesh()
    head, _ = fp.head_faces(before)
    uv = np.zeros((len(before["P"]), 2))
    r = fp.split_head(g, head, uv, Image.new("RGB", (32, 32), (1, 2, 3)))
    dst = tmp_path / "b.glb"
    g.save(dst)
    after = Glb.load(dst)
    am = after.mesh()
    assert r["head_faces"] == int(head.sum()) and r["head_faces"] + r["body_faces"] == len(before["F"])
    assert _same_shape(before, am)
    prims = after.j["meshes"][0]["primitives"]
    assert len(prims) == 2 and prims[0]["attributes"]["POSITION"] == prims[1]["attributes"]["POSITION"]
    assert prims[0]["attributes"]["TEXCOORD_0"] != prims[1]["attributes"]["TEXCOORD_0"]
    assert prims[1]["material"] == len(after.j["materials"]) - 1


def test_two_surfaces_are_refused_in_words():
    from forge.threed.meshio import Glb
    from PIL import Image
    m = _grid_head(8)
    g = Glb.new()
    g.add_mesh_node(m["P"], m["F"], m["UV"], {"name": "a"}, "a")
    g.add_mesh_node(m["P"], m["F"], m["UV"], {"name": "b"}, "b")
    with pytest.raises(ValueError, match="one surface"):
        fp.split_head(g, np.zeros(len(m["F"]), bool), np.zeros((len(m["P"]), 2)), Image.new("RGB", (4, 4)))


def test_a_blank_picture_is_held_with_words():
    from PIL import Image
    r = fp.fit(_grid_head(), Image.new("RGB", (128, 128), (190, 190, 190)))
    assert r["score"] == 0.0 and "no figure" in r["why"]


def test_the_seam_moves_the_old_skin_not_the_hair():
    old = np.full((40, 40, 3), 200.0)
    old[:, :10] = (20, 20, 25)                               # hair at the left
    patch = old.copy()
    patch[:, 10:] = (215, 190, 170)                          # the picture's skin is warmer
    w = np.zeros((40, 40))
    w[:, 20:30] = np.linspace(0.1, 0.9, 10)[None, :]
    out = fp.seam_match(old, patch, w, ring_px=8)
    assert np.allclose(out[:, :10], old[:, :10])             # the hair is left alone
    assert out[:, 25].mean() != pytest.approx(200.0)         # the skin under the patch is moved toward it


# ------------------------------------------------------------------------------------------------ Part 3
def _e(**k):
    e = {"id": "x", "kind": "prop", "tier": "small_prop", "words": "a wooden crate", "real_size_m": {"height": 0.5}}
    e.update(k)
    return e


def test_every_tier_carries_a_resolution_and_it_is_1024_for_now():
    t = world.tiers(None)
    assert all(v["resolution"] == 1024 for v in t.values())


def test_a_tier_or_an_entry_sets_the_size(monkeypatch):
    base = world.tiers(None)
    monkeypatch.setattr(world, "tiers", lambda cfg, gid=None: {**base, "small_prop": {**base["small_prop"], "resolution": 512}})
    assert world.resolution_for(None, "g", _e())[0] == 512
    assert world.resolution_for(None, "g", _e(resolution=1536))[0] == 1536
    assert world.resolution_for(None, "g", _e(tier="large_prop"))[0] == 1024


def test_people_and_lettering_are_never_made_below_1024():
    r, line = world.resolution_for(None, "g", _e(kind="body", tier="crowd", resolution=512))
    assert r == 1024 and "person" in line
    for words, rule in (("a shop sign", "lettered"), ("a pressure gauge with a dial", "markings"), ("a row of book spines", "markings"),
                        ("a tv screen", "flat-picture"), ("a jar with a paper label", "markings")):
        r, line = world.resolution_for(None, "g", _e(words=words, resolution=512))
        assert r == 1024 and rule in line, (words, line)
    assert world.resolution_for(None, "g", _e(resolution=512))[0] == 512


def _tpl():
    tpl = template.load()
    info = json.loads((REPO / "forge" / "threed" / "standin_info_art.json").read_text(encoding="utf-8"))
    return tpl, info


def _types(api):
    return {i: n["class_type"] for i, n in api.items()}


def test_skip_upsample_leaves_no_upsample_and_no_second_shape_pass():
    tpl, info = _tpl()
    a1024 = template.build_prompt(tpl, info, "x.png", "trellis2", 1024, 15000, 1024, "p", 1001)
    a512 = template.build_prompt(tpl, info, "x.png", "trellis2", 512, 15000, 1024, "p", 1001)
    t1, t5 = _types(a1024), _types(a512)
    assert "Trellis2UpsampleStage" in t1.values() and "Trellis2UpsampleStage" not in t5.values()
    assert list(t5.values()).count("KSampler") == list(t1.values()).count("KSampler") - 1
    shape = next(i for i, c in t5.items() if c == "Trellis2ShapeStage")
    first = next(i for i, n in a512.items() if n["class_type"] == "KSampler" and n["inputs"]["latent_image"][0] == shape)
    tex = next(n for n in a512.values() if n["class_type"] == "Trellis2TextureStage")
    dec = next(n for n in a512.values() if n["class_type"] == "VaeDecodeShapeTrellis")
    assert tex["inputs"]["shape_latent"][0] == first and dec["inputs"]["samples"][0] == first
    assert tex["inputs"]["positive"][0] == shape and tex["inputs"]["negative"][0] == shape


def test_keep_conditioning_reads_the_upsample_stage_at_1024_with_the_512_shape():
    tpl, info = _tpl()
    a = template.build_prompt(tpl, info, "x.png", "trellis2", 512, 15000, 1024, "p", 1001, texture_conditioning="upsample")
    t = _types(a)
    up = next(i for i, c in t.items() if c == "Trellis2UpsampleStage")
    assert a[up]["inputs"]["target_resolution"] == 1024
    assert not any(n["class_type"] == "KSampler" and n["inputs"]["latent_image"][0] == up for n in a.values())
    shape = next(i for i, c in t.items() if c == "Trellis2ShapeStage")
    first = next(i for i, n in a.items() if n["class_type"] == "KSampler" and n["inputs"]["latent_image"][0] == shape)
    tex = next(n for n in a.values() if n["class_type"] == "Trellis2TextureStage")
    assert tex["inputs"]["positive"][0] == up and tex["inputs"]["shape_latent"][0] == first


def test_a_template_wired_differently_is_refused_in_words():
    tpl, info = _tpl()
    api = template.resolve_switches(template.to_api(tpl, info))
    for n in api.values():
        if n["class_type"] == "Trellis2UpsampleStage":
            n["inputs"].pop("shape_latent", None)
    with pytest.raises(RuntimeError, match="not wired"):
        template.skip_upsample(api)
    bare = {k: v for k, v in api.items() if v["class_type"] != "Trellis2UpsampleStage"}
    with pytest.raises(RuntimeError, match="no Trellis2UpsampleStage"):
        template.skip_upsample(bare)
    with pytest.raises(ValueError, match="texture_conditioning"):
        template.build_prompt(tpl, info, "x.png", "trellis2", 512, 1, 1, "p", texture_conditioning="pixels")


# ------------------------------------------------------------------------------------------------ Part 4
def _job(jobs, sub, jid, **k):
    d = jobs / sub
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{jid}.json").write_text(json.dumps({"id": jid, "type": "concept", **k}), encoding="utf-8")


def test_a_job_whose_worker_is_gone_is_put_back_once_then_failed(tmp_path):
    from forge import art_worker
    jobs = tmp_path / "jobs"
    _job(jobs, "running", "a", worker={"pid": 11, "host": "pc"}, started_at="2026-11-29T17:00:00")
    _job(jobs, "running", "b", worker={"pid": 12, "host": "pc"})                       # its worker is alive
    _job(jobs, "running", "c", worker={"pid": 13, "host": "other"})                    # another PC: can't tell
    _job(jobs, "running", "d")                                                          # no worker recorded
    dead = lambda pid: pid == 12                       # pid_alive: only 12 is alive          # noqa: E731
    dry = art_worker.put_back(jobs, "pc", dead, dry_run=True)
    assert dry["put_back"] == ["a"] and (jobs / "running" / "a.json").exists()
    r = art_worker.put_back(jobs, "pc", dead)
    assert r["put_back"] == ["a"] and (jobs / "pending" / "a.json").exists() and "put back" in r["message"]
    job = json.loads((jobs / "pending" / "a.json").read_text(encoding="utf-8"))
    assert job["put_back_gone"] == 1 and "started_at" not in job
    for x in "bcd":
        assert (jobs / "running" / f"{x}.json").exists()
    # claimed again, and its worker dies again: failed in words, not put back a second time
    (jobs / "pending" / "a.json").rename(jobs / "running" / "a.json")
    r = art_worker.put_back(jobs, "pc", dead)
    assert r["failed"] == ["a"] and "stopped" in json.loads((jobs / "failed" / "a.json").read_text(encoding="utf-8"))["error"]


def test_status_says_when_jobs_wait_and_nobody_works_them(tmp_path):
    from forge import art_worker
    jobs = tmp_path / "jobs"
    for i in range(17):
        _job(jobs, "pending", f"p{i}")
    r = art_worker.waiting_line(None, jobs, procs=[])
    assert r["line"].startswith("17 jobs waiting and no art worker is running") and "run_worker_pictures.bat" in r["line"]
    r = art_worker.waiting_line(None, jobs, procs=[{"pid": 5, "cmdline": "python -m forge worker --gpu --skip ff_"}])
    assert r["alive"] and "is running" in r["line"]
    r = art_worker.waiting_line(None, jobs, procs=None)
    assert r["alive"] is None and "can't be told" in r["line"]
    assert art_worker.waiting_line(None, tmp_path / "none", procs=[])["line"] == ""


def test_a_worker_says_which_code_it_holds_and_what_it_does_not_reload(tmp_path):
    from forge import art_worker
    before = {"forge/jobs/gpu.py": 1.0, "forge/threed/world.py": 1.0}
    now = {"forge/jobs/gpu.py": 2.0, "forge/threed/world.py": 2.0, "forge/new.py": 3.0}
    ch = art_worker.changed(before, now)
    assert ch["reloaded"] == ["forge/jobs/gpu.py"] and ch["held"] == ["forge/new.py", "forge/threed/world.py"]
    assert "closed and opened again" in art_worker.start_line(tmp_path, before)


class _PM:
    """A machine with a worker side, for the pictures worker."""
    def __init__(self, procs=()):
        self.procs, self.started, self.cfg = (None if procs is None else list(procs)), [], None

    def workers(self):
        return (None, []) if self.procs is None else (bool(self.procs), self.procs)

    def start_pictures_worker(self):
        p = _Proc()
        self.started.append(p)
        return p

    def put_back_orphans(self):
        return {"put_back": [], "failed": [], "message": ""}

    def pending_jobs(self):
        return 3


class _Proc:
    def __init__(self):
        self.code = None

    def poll(self):
        return self.code

    def terminate(self):
        self.code = -1


def _clock(m):
    from forge import around_the_clock as atc
    t = {"now": 10_000.0}
    said = []
    c = atc.Clock(m, "g", now=lambda: t["now"], sleep=lambda s: None, out=said.append)
    c._paused = lambda: False
    return c, t, said


def test_around_the_clock_starts_a_pictures_worker_and_starts_it_again():
    m = _PM([])
    c, t, said = _clock(m)
    c._pictures(t["now"])
    assert len(m.started) == 1 and any("Started the pictures worker" in s for s in said)
    c._pictures(t["now"] + 5)
    assert len(m.started) == 1                                     # ours is working: nothing doubled
    m.started[0].code = 1                                          # it stops by itself
    t["now"] += 10
    c._pictures(t["now"])
    assert any("stopped by itself" in s for s in said)
    c._pictures(t["now"] + 30)
    assert len(m.started) == 1                                     # waits its minute
    t["now"] += 61
    c._pictures(t["now"])
    assert len(m.started) == 2


def test_a_worker_already_running_is_watched_and_none_started_when_it_cant_be_told():
    m = _PM([{"pid": 9, "cmdline": "python -m forge worker --gpu --skip ff_"}])
    c, t, said = _clock(m)
    c._pictures(t["now"])
    assert not m.started and any("already running" in s for s in said)
    m2 = _PM(None)
    c2, t2, said2 = _clock(m2)
    c2._pictures(t2["now"])
    assert not m2.started and any("can't be told" in s for s in said2)


# ------------------------------------------------------------------------------------------------ Part 2
def _shelf_world(monkeypatch, tmp_path, plan_rows, picks=None, entries=None):
    from forge.threed import shelf_look, shelf_match
    state = {"picks": dict(picks or {})}
    monkeypatch.setattr(shelf_look, "_plan", lambda cfg, gid: {"made": "2026-12-06T14:00:00", "rows": plan_rows})
    monkeypatch.setattr(shelf_look, "_picks_raw", lambda cfg, gid: dict(state["picks"]))
    monkeypatch.setattr(shelf_look, "_write_picks", lambda cfg, gid, d: state.update(picks=d))
    ents = entries or {r["id"]: {"id": r["id"], "kind": r.get("kind", "prop"), "words": r["id"], "state": "wanted"} for r in plan_rows}
    monkeypatch.setattr(shelf_look, "_entries", lambda cfg, gid: ents)
    monkeypatch.setattr(shelf_match, "asset_of", lambda cfg, key: {"id": key, "licence": "CC0", "source": "polyhaven"}
                        if not key.endswith("_nc") else {"id": key, "licence": "CC BY-NC", "source": "x"})
    monkeypatch.setattr(shelf_match, "licence_line", lambda cfg, key: f"{key} from Poly Haven: CC0")
    return state


def _c(key, scale=1.0):
    return {"key": key, "name": key, "scale": scale, "by": "height", "own_size_m": [1, 1, 1], "licence": "CC0", "source": "polyhaven"}


def test_unlooked_candidates_go_last_and_a_refused_pairing_is_never_offered_again(monkeypatch, tmp_path):
    from forge.threed import shelf_look
    rows = [{"id": "chair", "kind": "prop", "candidates": [_c("polyhaven/chair_a"), _c("polyhaven/chair_b")]},
            {"id": "lamp", "kind": "prop", "candidates": [_c("polyhaven/lamp_a")]},
            {"id": "crate", "kind": "prop"}]
    st = _shelf_world(monkeypatch, tmp_path, rows)
    assert shelf_look.later_ids(None, "g") == {"chair", "lamp"}
    r = shelf_look.pick(None, "g", [{"id": "chair", "key": "none", "why": "office chairs, not folding ones"},
                                   {"id": "lamp", "key": "polyhaven/lamp_a", "why": "the same lamp"}], "Claude Fable")
    assert len(r["picked"]) == 1 and len(r["refused"]) == 1 and r["written"]
    assert set(st["picks"]["chair"]["refused"]) == {"polyhaven/chair_a", "polyhaven/chair_b"}
    assert st["picks"]["lamp"]["from_shelf"] == "polyhaven/lamp_a"
    assert shelf_look.later_ids(None, "g") == set()
    line = shelf_look.plan_line(None, "g")
    assert line["picked"] == 1 and line["to_look_at"] == 0 and line["nothing"] == 2


def test_the_owners_conditions_are_checked_before_a_pick_is_taken(monkeypatch, tmp_path):
    from forge.threed import shelf_look
    rows = [{"id": "jar", "kind": "prop", "candidates": [_c("polyhaven/jar_nc"), _c("polyhaven/jar_big", 2.5), _c("polyhaven/jar")]},
            {"id": "hero_sign", "kind": "prop", "candidates": [_c("polyhaven/sign")]},
            {"id": "sarah", "kind": "body", "candidates": [_c("polyhaven/mannequin")]}]
    ents = {"jar": {"id": "jar", "kind": "prop"}, "hero_sign": {"id": "hero_sign", "kind": "prop", "own": True},
            "sarah": {"id": "sarah", "kind": "body"}}
    _shelf_world(monkeypatch, tmp_path, rows, entries=ents)
    r = shelf_look.pick(None, "g", [{"id": "jar", "key": "polyhaven/jar_nc"}, {"id": "jar", "key": "polyhaven/jar_big"},
                                   {"id": "hero_sign", "key": "polyhaven/sign"}, {"id": "sarah", "key": "polyhaven/mannequin"},
                                   {"id": "jar", "key": "none"}], "Claude Fable", dry_run=True)
    whys = [x["why"] for x in r["not_taken"]]
    assert any("refused" in w for w in whys) and any("scaled ×2.50" in w for w in whys)
    assert sum("game's own" in w for w in whys) == 2 and any("say why" in w for w in whys)
    assert not r["picked"] and not r["written"]
    assert shelf_look.later_ids(None, "g") == {"jar", "hero_sign"}      # bodies are never offered
    assert [x["id"] for x in shelf_look.page(None, "g", pictures=False)["rows"]] == ["jar"]


def test_the_queue_makes_things_with_an_unlooked_candidate_last_but_still_makes_them():
    from forge.threed import world
    items = [{"id": i, "state": "wanted", "hold": False, "st": {}} for i in ("chair", "lamp", "crate")]
    assert world.next_item(items, {"chair"})["id"] == "lamp"
    assert world.next_item(items, {"chair", "lamp", "crate"})["id"] == "chair"   # nothing else left: made, not held
    assert world.next_item(items)["id"] == "chair"
