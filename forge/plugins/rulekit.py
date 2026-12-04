"""The rule kit plug-in (find first, make last): `threed_rule` — a thing built by its family's rule on the processor (no
graphics card, no Blender), with real CC0 surfaces from the Libraries shelf. Code: forge/threed/rulekit.py (imported only
when a job runs, so this file loads without it)."""
from __future__ import annotations

DEPENDS = ("forge.threed.rulekit",)

THREED_RULE = {
    "needs": "cpu",
    "doc": "A prop built by rule (plug-in, forge/threed/rulekit.py; numpy on the processor, seconds, no card): `family` = "
           "crate, pallet, cardboard, barrel, fence, gate, railing, shelving, workbench, sign, pipes, cables, sandbags, "
           "jersey_barrier, roadblock, rubble, table, chair, bench, bookshelf, ivy, panel, lettered_sign, glass_case "
           "(`python -m forge.threed.rulekit families`). `params` = the family's settings (sizes in metres, `wear` 0..1, "
           "`colour`, words for a sign, a picture for a panel); `seed` makes each copy different. Outputs: <name>.glb "
           "(real size, on the floor), <name>_picture.png (front and three-quarter), <name>.report.json, prov.json with "
           "the licence lines of every surface used.",
    "required": ["family"],
    "optional": {"params": {}, "seed": 1, "name": None, "tex_px": 1024},
}
JOB_TYPES = {"threed_rule": THREED_RULE}


def threed_rule(job, ctx, out):
    from forge.threed import rulekit
    return rulekit.job(job, ctx, out)


HANDLERS = {"threed_rule": threed_rule}
