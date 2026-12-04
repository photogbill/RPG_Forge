"""The licence line of every tool the 3D workshop puts into a model — written into each model's provenance, so a
model that reaches a game can be traced to what made it and on what terms (the same rule as every picture's prov.json).

A tool's terms are recorded as read when it was brought in; `commercial_ok` False (or unknown) keeps a model out of
Deliver, exactly as approve does for pictures. Nothing non-commercial is ever registered here as a default.
"""
from __future__ import annotations

TOOLS: dict[str, dict] = {
    "flux2_klein_4b": {"name": "FLUX.2 [klein] 4B (Black Forest Labs) — paints the picture", "licence": "Apache-2.0",
                       "commercial_ok": True},
    "trellis2": {"name": "TRELLIS.2 (Microsoft) — picture to 3D model, through ComfyUI's own nodes", "licence": "MIT",
                 "commercial_ok": True},
    "pixal3d": {"name": "Pixal3D — picture to 3D model (buildings), through ComfyUI's own nodes", "licence": "MIT",
                "commercial_ok": True, "note": "its licence was MIT when it was brought in (2026-11-12)"},
    "comfy_template": {"name": "ComfyUI workflow template 3d_pixal3d_trellis2_image_to_model (Comfy-Org workflow_templates)",
                       "licence": "MIT", "commercial_ok": True},
    "mia": {"name": "Make-It-Animatable, in the ComfyUI-UniRig node pack — puts a skeleton into a person",
            "licence": "as published by its authors; recorded with the install",
            "commercial_ok": True, "note": "use accepted by the owner of the games (2026-11-12): the training data is its makers' "
                                           "exposure, not the user's"},
    "unirig": {"name": "UniRig (VAST-AI), in the ComfyUI-UniRig node pack — puts a skeleton into an animal or a thing",
               "licence": "MIT", "commercial_ok": True},
    "comfyui_unirig": {"name": "ComfyUI-UniRig node pack (the nodes around both riggers)", "licence": "GPL-3.0 (the licence "
                       "file on this computer). A tool the forge runs, not code that ships in a game; what it makes is not its "
                       "code (BUILD 102)", "commercial_ok": True},
    "quaternius_animals": {"name": "Quaternius, Ultimate Animated Animals (July 2021) — the animals' skeletons and motions, "
                           "fitted to a body. Credit: \"Animal motions: Quaternius (CC0)\"", "licence": "CC0-1.0",
                           "commercial_ok": True},
    "quaternius_ual": {"name": "Quaternius Universal Animation Library — the motions fitted to a body", "licence": "CC0-1.0",
                       "commercial_ok": True},
    "blender": {"name": "Blender (as a Python module or a program) — fits motions, tidies models, grows trees", "licence": "GPL-3.0 "
                "(the program; what it makes belongs to whoever makes it)", "commercial_ok": True},
    "forge_rulekit": {"name": "the forge's rule kit (forge/threed/rulekit.py) — builds flat, lettered and glass things on the "
                      "processor (BUILD 131)", "licence": "the forge's own (MIT); its surfaces are CC0 sets from the Libraries shelf",
                      "commercial_ok": True},
    "forge_tree": {"name": "the forge's tree grower (space colonisation, pipe rule) — grows a tree from a species sheet",
                   "licence": "the forge's own (MIT)", "commercial_ok": True},
    "filter_forge": {"name": "Filter Forge 15 Professional — renders a cut-out panel's texture (the filter is used from its own "
                             "folder and never copied)",
                     "licence": "commercial licence held by the owner of the games; rendered results may be used "
                                "commercially, the filters themselves are never redistributed (Filter Forge EULA)",
                     "commercial_ok": True,
                     "note": "William, 2026-11-14: the licence is installed on Filter Forge 15, which also renders the "
                             "Filter Forge 9 library it imported"},
    # BUILD 104: real materials on made models — a shelf set's channels laid onto a model's own atlas
    "forge_real_materials": {"name": "the forge's real-materials step (forge/materials/realmat.py) — puts a shelf material's "
                                     "normal, roughness and occlusion onto a made model's own pictures; the geometry is not changed",
                             "licence": "the forge's own (MIT)", "commercial_ok": True},
    "polyhaven_cc0": {"name": "Poly Haven textures on the Libraries shelf (the set named in the model's notes)",
                      "licence": "CC0 1.0 (Poly Haven asks for a credit; the credits list carries it)", "commercial_ok": True},
    "ambientcg_cc0": {"name": "ambientCG materials on the Libraries shelf (the set named in the model's notes)",
                      "licence": "CC0 1.0", "commercial_ok": True},
    # the rigging pack ships Mixamo test dances for its own tests: never in a game (see motions.TEST_DANCES)
    "mixamo_test_dances": {"name": "the rigging pack's Mixamo test dances", "licence": "Adobe Mixamo terms — test only, never shipped",
                           "commercial_ok": False},
}


def _shelf(key: str) -> tuple[str, bool]:
    """BUILD 103: a model taken from the Libraries shelf ('shelf:<source>/<id>') carries the shelf's own licence line."""
    from . import shelf_match
    from .. import library
    line = shelf_match.licence_line(None, key)
    a = shelf_match.asset_of(None, key)
    return line, bool(a) and library.licence_ok(str(a.get("licence") or ""))[0]


def _tool(key: str) -> tuple[str, bool]:
    """BUILD 116: a model painted by hand in an outside program ('tool:<name version>') carries that program's line from
    the person's own tool register (models/licences.json, handoff_tool_add.bat). Not on file: not commercial-OK yet."""
    from .. import handoff
    t = handoff.load_tools().get(key)
    if not t:
        return f"{key}: licence not on file — record it with handoff_tool_add.bat", False
    return f"{key} (the person's own hand): {t.get('license')}", t.get("commercial_ok") is True


def lines(keys) -> list[str]:
    out = []
    for k in keys:
        if not k:
            continue
        if str(k).startswith("shelf:"):
            out.append(_shelf(str(k)[6:])[0])
            continue
        if str(k).startswith("tool:"):
            out.append(_tool(str(k)[5:])[0])
            continue
        t = TOOLS.get(k)
        out.append(f"{t['name']}: {t['licence']}" + (f" ({t['note']})" if t.get("note") else "") if t else f"{k}: not recorded")
    return out


def all_ok(keys) -> bool:
    return all((_shelf(str(k)[6:])[1] if str(k).startswith("shelf:") else
                _tool(str(k)[5:])[1] if str(k).startswith("tool:") else TOOLS.get(k, {}).get("commercial_ok") is True)
               for k in keys if k)
