"""BUILD 99 part 1 — trees that look like their species.

2026-11-22: the 20 trees BUILD 98 grew all came out "the same rounded broadleaf mass of leaf cards on a short trunk" — the
grower knew one crown. A sheet may now say crown_shape; the free room is sampled inside that outline and the wood follows
it. A sheet without one grows exactly as before. Blossom, fruit and autumn by season; a gate: a tree whose sheet nobody has
looked at beside its reference is held. Where this Python has no Blender, the grower's pure parts are run with a stand-in
bpy (they are numpy), and the world queue grows against the stand-in Blender.
"""
from __future__ import annotations

import importlib.util
import json
import sys
import types
from pathlib import Path

import numpy as np
import pytest

from forge.threed import dresser, trees, world
from forge.threed.env import RigEnv

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_world_build39 import FAKE_BLENDER, _cfg, _list  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
BL = REPO / "forge" / "threed" / "blender"
TF = trees.tree_form()

# what the grower made before BUILD 99 for three sheets it does not touch, seed 11 (measured 2026-11-23 with the grower
# as it was): nodes, wood vertices, leaf cards, and the sums of the vertices' sizes
BEFORE = {"live_oak": (1913, 12952, 7622, 141607.679, 364775.223), "mesquite": (697, 4204, 2098, 22367.352, 50465.163),
          "pin_oak": (1867, 12312, 7002, 139426.148, 343506.024)}


def _grower():
    """grow_tree.py with a stand-in bpy, for its numpy parts."""
    for m in ("bpy", "mathutils"):
        if m not in sys.modules:
            mod = types.ModuleType(m)
            if m == "mathutils":
                mod.Vector = lambda it: tuple(it)
            sys.modules[m] = mod
    spec = importlib.util.spec_from_file_location("grow_tree_b99_test", BL / "grow_tree.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _numbers(name: str) -> dict:
    s = next(s for s in trees.sheets() if s["name"] == name)
    return dict(s["numbers"])


def test_a_sheet_with_no_crown_shape_grows_the_same_as_before():
    g = _grower()
    for name, (n_nodes, n_verts, n_cards, wood, leaf) in BEFORE.items():
        sp = g.species(str(BL.parent / "species" / f"{name}.json"))
        assert sp["crown_shape"] == "ellipsoid" and TF.shape_of(sp) == "ellipsoid"
        rng = np.random.default_rng(11)
        nodes, par, masses = g.grow(sp, rng)
        r, kids = g.thickness(nodes, par, sp)
        runs = g.chains(par, r, kids)
        V, F, UV = g.wood_mesh(nodes, r, runs, rng, float(sp.get("flare", 0.85)), float(sp.get("flare_height", 0.55)))
        LV, LF, *_ = g.leaf_cards(nodes, par, r, kids, sp, rng, masses)
        assert (len(nodes), len(V), len(LF)) == (n_nodes, n_verts, n_cards), name
        assert abs(float(np.abs(V).sum()) - wood) < 1e-3 * wood and abs(float(np.abs(LV).sum()) - leaf) < 1e-3 * leaf


@pytest.mark.parametrize("shape", ["cone", "columnar", "vase", "round_spreading", "weeping", "multi_stem"])
def test_each_shapes_outline_holds_its_free_room(shape):
    sp = {**_numbers("yoshino_cherry"), "crown_shape": shape, "foliage": "masses", "height": 10.0, "crown_floor": 1.5,
          "crown_radius": 3.0}
    rng = np.random.default_rng(3)
    masses = TF.leaf_masses(sp, rng)
    att = TF.attractors(sp, rng, masses)
    assert len(att) > 500 and TF.inside(sp, att, slack=1.0001).all()
    assert all(TF.inside(sp, np.array([m[0]]), slack=1.25)[0] for m in masses[:-1])   # masses sit in the outline (the top tuft aside)
    # the outlines differ where it matters: a cone is widest low, a vase widest high, a column narrow everywhere
    lo, hi = TF.radius_at(sp, np.array([2.5]))[0], TF.radius_at(sp, np.array([9.0]))[0]
    if shape == "cone":
        assert lo > 2.5 * hi
    if shape == "vase":
        assert hi > 1.2 * lo
    if shape == "columnar":
        assert TF.radius_at(sp, np.array([5.75]))[0] <= 3.0 + 1e-9


def test_tiers_give_level_limbs_with_sky_between_the_whorls():
    sp = _numbers("white_pine")
    assert sp["crown_shape"] == "tiers" and sp["leaf"] == "needle"
    nodes, par, masses, limbs = TF.grow_shaped(sp, np.random.default_rng(11), TF.nearest_numpy)
    tilts = [TF.limb_tilt_from_level(nodes, run) for run in limbs if len(run) > 2]
    assert len(tilts) >= 20 and float(np.mean(tilts)) < 10.0
    hs = TF.whorl_heights(sp)
    z = nodes[:, 2][nodes[:, 2] > sp["crown_floor"]]
    gap = float(hs[1] - hs[0])
    near = np.min(np.abs(z[:, None] - hs[None, :]), axis=1)
    assert float(np.mean(near < 0.45 * gap)) > 0.7          # the wood is in the tiers, not between them


def test_cone_species_are_cones_and_broad_ones_spread():
    sp = _numbers("arborvitae")                                  # a narrow spire, one plant of a privacy row
    nodes, *_ = TF.grow_shaped(sp, np.random.default_rng(5), TF.nearest_numpy)
    assert sp["crown_shape"] == "cone" and nodes[:, 2].max() > 2.5 * 2 * np.percentile(np.hypot(nodes[:, 0], nodes[:, 1]), 98)
    for name in ("dawn_redwood", "coast_redwood", "eastern_red_cedar", "american_holly"):
        sp = _numbers(name)
        assert sp["crown_shape"] == "cone", name
        nodes, *_ = TF.grow_shaped(sp, np.random.default_rng(5), TF.nearest_numpy)
        low = nodes[(nodes[:, 2] > sp["crown_floor"]) & (nodes[:, 2] < sp["height"] * 0.35)]
        high = nodes[nodes[:, 2] > sp["height"] * 0.7]
        assert np.percentile(np.hypot(low[:, 0], low[:, 1]), 90) > 1.4 * np.percentile(np.hypot(high[:, 0], high[:, 1]), 90), name
    sp = _numbers("yoshino_cherry")
    nodes, *_ = TF.grow_shaped(sp, np.random.default_rng(5), TF.nearest_numpy)
    wide = 2 * np.percentile(np.hypot(nodes[:, 0], nodes[:, 1]), 98)
    assert wide > 0.9 * (nodes[:, 2].max() - sp["crown_floor"])
    for name in ("river_birch", "crepe_myrtle"):                # several trunks from the ground
        sp = _numbers(name)
        pos, par, _ = TF.scaffold(sp, np.random.default_rng(2))
        assert sum(1 for i, p in enumerate(par) if p == 0) == int(sp["stems"]), name


def test_a_weeping_crown_hangs_and_a_fluted_foot_has_grooves():
    sp = {**_numbers("broadleaf"), "crown_shape": "weeping", "weep": 2.5, "crown_floor": 1.0, "height": 9.0, "crown_radius": 4.0,
          "attractors": 2500}
    nodes, par, *_ = TF.grow_shaped(sp, np.random.default_rng(4), TF.nearest_numpy)
    hanging = [i for i, p in enumerate(par) if p >= 0 and nodes[i, 2] < nodes[p, 2] - 0.8 * sp["step"]]
    assert len(hanging) > 300
    fl = {"fluting": 0.32, "flutes": 11, "flute_height": 2.2}
    vals = [TF.trunk_radius_factor(fl, 0.2, a, 0.0) for a in np.linspace(0, 2 * np.pi, 200)]
    assert min(vals) < 0.8 and max(vals) > 0.99
    assert TF.trunk_radius_factor({}, 0.2, 1.0, 0.0) == 1.0 and TF.trunk_radius_factor(fl, 30.0, 1.0, 0.0) > 0.999
    birch = _numbers("river_birch")
    cols = {TF.bark_peel_colour(birch, al, a, 0.2, birch["bark"]) for al in np.linspace(0, 3, 30) for a in np.linspace(0, 6, 30)}
    assert len(cols) > 20 and tuple(birch["bark"]) in cols   # cream with curls of another colour


def test_seasons_put_blossom_autumn_and_bare_wood_on_the_tree(tmp_path):
    sheet = next(s for s in trees.sheets() if s["name"] == "yoshino_cherry")
    assert trees.seasons(sheet) == ["spring", "summer", "autumn", "winter"]
    n, look = TF.for_season(sheet, "spring")
    assert look["blossom"] == "yoshino" and look["blossom_share"] > 0.8 and look["leaf_share"] < 0.2
    assert TF.for_season(sheet, "winter")[1]["bare"] is True
    assert TF.for_season(next(s for s in trees.sheets() if s["name"] == "white_pine"), "winter")[1]["bare"] is False  # evergreen
    cards = trees.paint_cards(sheet, *TF.for_season(sheet, "spring"), tmp_path, "y_spring")
    assert Path(cards["blossom"]).exists()
    cards = trees.paint_cards(sheet, *TF.for_season(sheet, "autumn"), tmp_path, "y_autumn")
    from PIL import Image
    a = np.asarray(Image.open(cards["leaf"]).convert("RGBA"), float)
    lit = a[a[..., 3] > 200]
    assert len(lit) > 1000 and lit[:, 0].mean() > 1.3 * lit[:, 1].mean()                      # autumn is red-orange
    pine = next(s for s in trees.sheets() if s["name"] == "white_pine")
    assert Path(trees.paint_cards(pine, *TF.for_season(pine, "summer"), tmp_path, "p")["leaf"]).exists()   # needles


def test_the_grower_knows_every_new_number():
    src = (BL / "grow_tree.py").read_text(encoding="utf-8")
    for s in trees.sheets():
        for k in s.get("numbers") or {}:
            assert f'"{k}":' in src, (s["name"], k)
    assert "export_draco_mesh_compression_enable=False" in src
    low = src.lower() + (BL / "tree_form.py").read_text(encoding="utf-8").lower()
    assert not [w for w in ("turing", "sarah", "valkyrie", "linden mills") if w in low]


def _gate_game(tmp_path, gate=True, seasons=None):
    d = tmp_path / "games" / "g1" / "threed"
    d.mkdir(parents=True, exist_ok=True)
    (d / "trees.json").write_text(json.dumps({"gate": gate, **({"seasons": seasons} if seasons else {})}), encoding="utf-8")


def test_the_gate_holds_a_tree_whose_sheet_nobody_looked_at_and_marking_it_sends_it_on(tmp_path):
    cfg = _cfg(tmp_path)
    _gate_game(tmp_path, seasons=["summer", "spring"])
    _list(tmp_path, [{"id": "t_cherry", "kind": "tree", "species": "yoshino_cherry", "seed": 4, "real_size_m": {"height": 7.0}},
                     {"id": "t_pine", "kind": "tree", "species": "white_pine", "seed": 5, "real_size_m": {"height": 18.0}}])
    env = RigEnv(root=tmp_path, rig=tmp_path / "rig")
    for e in world.load(cfg, "g1")[0]:
        st = world.make(cfg, "g1", e, env=env, blender_python=FAKE_BLENDER)
        assert st["state"] == "held" and st["held_by"] == "species sheet" and "Not looked at yet" in st["why"][0], st
        assert st["model"] and (tmp_path / st["model"]).exists()
    cherry = world.read_state(cfg, "g1", "t_cherry")
    assert cherry["season"] == "summer" and "spring" in (cherry.get("seasons") or {})        # spring kept beside it
    assert "spring" not in (world.read_state(cfg, "g1", "t_pine").get("seasons") or {})       # a pine has no spring look
    with pytest.raises(ValueError):
        trees.mark_looked_at(tmp_path / "games" / "g1", "yoshino_cherry", "")
    r = world.sheet_looked_at(cfg, "g1", "yoshino_cherry", "Claude Fable")
    assert r["sent_on"] == ["t_cherry"]
    assert world.read_state(cfg, "g1", "t_cherry")["state"] == "made"
    assert world.read_state(cfg, "g1", "t_pine")["state"] == "held"
    marked = json.loads((tmp_path / "games" / "g1" / "threed" / "species" / "yoshino_cherry.json").read_text(encoding="utf-8"))
    assert marked["looked_at"]["by"] == "Claude Fable" and trees.looked_at(marked)
    assert next(s for s in trees.sheets(tmp_path / "games" / "g1") if s["name"] == "yoshino_cherry")["where"] == "game"
    # once marked, the next tree of that species is made and goes straight on
    _list(tmp_path, [{"id": "t_cherry2", "kind": "tree", "species": "yoshino_cherry", "seed": 9}], name="more.json")
    e = next(x for x in world.load(cfg, "g1")[0] if x["id"] == "t_cherry2")
    assert world.make(cfg, "g1", e, env=env, blender_python=FAKE_BLENDER)["state"] == "made"


def test_without_the_games_word_the_gate_is_off_and_old_sheets_grow_as_before(tmp_path):
    cfg = _cfg(tmp_path)
    _list(tmp_path, [{"id": "t_oak", "kind": "tree", "species": "live_oak", "seed": 3}])
    e = world.load(cfg, "g1")[0][0]
    st = world.make(cfg, "g1", e, env=RigEnv(root=tmp_path, rig=tmp_path / "rig"), blender_python=FAKE_BLENDER)
    assert st["state"] == "made" and "season" not in st


def test_the_sheet_picture_puts_every_season_beside_the_reference(tmp_path):
    from PIL import Image
    sheet = next(s for s in trees.sheets() if s["name"] == "dawn_redwood")
    pics = []
    for k in range(3):
        p = tmp_path / f"p{k}.png"
        Image.new("RGB", (64, 64), (40, 120 + k * 30, 40)).save(p)
        pics.append(p)
    ref = tmp_path / "ref.jpg"
    Image.new("RGB", (80, 120), (90, 60, 40)).save(ref)
    out = trees.compose_sheet(sheet, [("spring", pics), ("summer", pics), ("autumn", pics), ("winter", [pics[0], tmp_path / "x.png"])],
                              tmp_path / "s.png", ref, cell=120)
    im = Image.open(out)
    assert im.width == 120 * 4 + 20 and im.height == 120 * 4 + 90


def test_rows_are_made_one_plant_at_a_time():
    v = {"id": "yard_arborvitae_row", "family": "boundary", "role": "lot_line_back", "box_m": [3.0, 1.0], "kind": "prop",
         "tier": "small_prop", "real_size_m": {"width": 3.0},
         "words": "Fantastic Realism, Hyperrealistic. A single row of three tall narrow green arborvitae shrubs planted close as "
                  "a privacy screen, one browned a little on its lower side, pine-bark mulch at their feet."}
    assert dresser.is_row(v) and not dresser.is_row({**v, "whole_row": True}) and not dresser.is_row({"id": "yard_fence", "words": "a fence"})
    one = dresser.single_of(v)
    assert one["id"] == "yard_arborvitae_one" and one["box_m"] == [1.0, 1.0] and one["real_size_m"] == {"width": 1.0}
    import re
    assert not re.search(r"\brow\b", one["words"].lower()) and "a single tall narrow green arborvitae shrub" in one["words"].lower()
    assert one["jitter"]["turn"] > 0 and one["one_of"] == "yard_arborvitae_row"
    hedge = dresser.single_of({"id": "privet_hedge", "box_m": [5.0, 0.8], "words": "a hedge of five privet bushes"})
    assert hedge["id"] == "privet_one" and hedge["box_m"][0] == 1.0 and "privet bush" in hedge["words"]


def test_a_kit_with_a_row_dresses_its_lot_lines_with_single_plants_turned_and_sized(tmp_path):
    kit = {"town": "t", "era": "e", "variants": [
        {"id": "x_arborvitae_row", "family": "boundary", "role": "lot_line_back", "box_m": [3.0, 1.0],
         "words": "A row of three arborvitae shrubs."},
        {"id": "x_fence", "family": "boundary", "role": "lot_line", "box_m": [2.4, 0.2], "words": "a fence panel"}]}
    p = tmp_path / "kit.json"
    p.write_text(json.dumps(kit), encoding="utf-8")
    k = dresser.load_kit(p)
    assert [v["id"] for v in k["variants"]] == ["x_arborvitae_one", "x_fence"]
    wl = dresser.kit_world_list(k)
    assert {e["id"] for e in wl["entries"]} == {"x_arborvitae_one", "x_fence"}
