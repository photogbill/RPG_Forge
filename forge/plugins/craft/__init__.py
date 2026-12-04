"""Plug-in: the Craft apps — TextureCraft, EffectCraft, VectorCraft (BUILD 116 Part 3).

apps.py pins and fetches them (get_craft_apps.bat); jobs.py runs EffectCraft and VectorCraft from their command lines;
texturecraft.py prepares a model for painting and takes the paint back (the round trip, forge/roundtrip.py). Every app is
also reachable by hand through the round trip ("Open in <app>"). Nothing here names a game.
"""
from __future__ import annotations

DEPENDS = ("forge.plugins.craft.jobs", "forge.plugins.craft.apps", "forge.plugins.craft.solid")

JOB_TYPES = {
    "craft_solid": {"needs": "cpu", "required": ["script"],
                    "optional": {"name": "solid", "kind": "prop", "why": "", "who": None, "quality": "fine", "real_size_m": None},
                    "doc": "SolidCraft (its command line): a script of its CAD commands -> .glb -> the forge's geometry checks -> a "
                           "new 3D try in Review & approve. The forge does the export; a script may not touch files itself."},
    "craft_fig": {"needs": "cpu", "required": [],
                  "optional": {"script": None, "file": None, "name": "design", "scale": 2, "svg": True, "who": None, "why": ""},
                  "doc": "FigCraft (its command line): a script of its commands or a .figcraft file -> PNG (and SVG) of its frames."},
    "craft_icons": {"needs": "cpu", "required": ["inputs"], "optional": {"sizes": [64]},
                    "doc": "VectorCraft (command line): vector sources (.svg .vectorcraft .pdf .ai) -> PNG at each size "
                           "(the long side, in pixels); the sources are kept with the pictures."},
    "craft_flipbook": {"needs": "cpu", "required": ["project"],
                       "optional": {"comp": None, "start": None, "end": None, "fps": 20, "grid": None, "resolution": None,
                                    "loops": False, "what": ""},
                       "doc": "EffectCraft (command line): one composition -> PNG frames with alpha -> a flipbook sheet and its "
                              ".json in the forge's flipbook format."},
}


def _lazy(name):
    def run(job, ctx, out):
        from . import jobs, solid
        return {**jobs.HANDLERS, **solid.HANDLERS}[name](job, ctx, out)
    run.__name__ = name
    return run


HANDLERS = {t: _lazy(t) for t in JOB_TYPES}
