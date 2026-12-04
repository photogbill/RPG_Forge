"""The add-ons installed 2026-11-23: each useful one sits in a profile, IKEA Browser in none (its models are IKEA's)."""
from __future__ import annotations

from forge import blenderrun

B = "bl_ext.blender_org."


def test_the_new_addons_are_in_their_profiles_and_ikea_is_in_none():
    p = blenderrun.load_profiles()["profiles"]
    want = {"sky": "easy_clouds", "terrain": "terrainmixer", "retopo_bake": "mesh_repair_tools",
            "materials": "material_library", "animals": "skinify_rig", "people": "iocgpoly_lip_sync",
            "lighting": "tri_lighting", "imports": "autodesk_3ds_format"}
    for prof, mod in want.items():
        assert B + mod in p[prof]["modules"], (prof, mod)
    assert B + "animall" in p["animals"]["modules"] and B + "animall" in p["people"]["modules"]
    assert not any("ikea" in m for v in p.values() for m in v["modules"])
    assert all(len(v["modules"]) == len(set(v["modules"])) for v in p.values())
