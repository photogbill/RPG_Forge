"""Plug-in: the Photoshop bridge and the round trip (BUILD 116 Part 2).

Job types (all CPU; Photoshop does the work, never the card):
  roundtrip_in  a picture the person edited by hand in an outside program, taken back as a new try (forge/roundtrip.py)
  ps_alpha, ps_fill, ps_action, ps_layers, ps_expand    Photoshop driven through COM (jobs.py) — each refuses while the
                switch is off, so none of them can run in an overnight queue unless the person has switched it on

Also here: driver.py (COM through Windows' own script host), page.py (the Workbench's buttons and the Home switch),
swatches.py (Adobe Color .ase in and out of palettes/), fonts.py (an Adobe font never goes into a delivery), proof.py
(photoshop_proof.bat), bridge.js (the Workbench's side). Nothing here names a game.
"""
from __future__ import annotations

DEPENDS = ("forge.plugins.photoshop.jobs", "forge.plugins.photoshop.driver", "forge.roundtrip")

_PIC = "a finished picture job's id (source_job) or a picture path (input)"
JOB_TYPES = {
    "roundtrip_in": {"needs": "cpu", "required": ["input"],
                     "optional": {"roundtrip": None, "n": 1, "tool": None, "line": None, "target": None, "source_job": None,
                                  "source_file": None, "_wanted": None},
                     "doc": "A picture the person edited by hand in an outside program, taken back by forge/roundtrip.py as a "
                            "new try beside the one it came from, with 'edited by <person> in <program>' on its record."},
    "studio_cutout": {"needs": "cpu", "required": ["source_job"], "optional": {"args": None},
                      "doc": "The free cut-out: the person's Photographic Studio cutout (its command line), filed beside "
                             "Photoshop's Select Subject so the better edge can be picked. Needs no switch."},
    "ps_edit": {"needs": "cpu", "required": ["steps"],
                "optional": {"input": None, "source_job": None, "roundtrip": None, "file": None, "who": None, "why": "",
                             "asked": None, "_wanted": None},
                "doc": "An edit recipe run in Photoshop on one picture (the forge drives it; only the listed ops, every value "
                       "checked): levels, curves-free adjustments, selections (rect, mask, subject), content-aware fill, "
                       "clear, fill colour, sharpen, blur, crop, resize, one of the person's Actions, generative fill (asks "
                       "first: credits). With roundtrip + file it goes back as a new try. Only while switched on."},
    "ps_alpha": {"needs": "cpu", "required": [], "optional": {"input": None, "source_job": None, "feather": 0},
                 "doc": "Photoshop Select Subject -> a clean RGBA cut-out (" + _PIC + "). Only while the bridge is switched on."},
    "ps_fill": {"needs": "cpu", "required": ["mask"], "optional": {"input": None, "source_job": None, "expand": 2},
                "doc": "Photoshop Content-Aware Fill under a mask (white = fill; a Mark-up mask). Only while switched on."},
    "ps_action": {"needs": "cpu", "required": ["folder", "set", "action"], "optional": {"max_files": 200},
                  "doc": "One of the person's recorded Photoshop Actions over copies of a folder's pictures. Only while switched on."},
    "ps_layers": {"needs": "cpu", "required": [], "optional": {"layers": None, "psd": None},
                  "doc": "A layered PSD from picture layers (bottom first), or a PSD's layers back as PNGs. Only while switched on."},
    "ps_expand": {"needs": "cpu", "required": ["asked"],
                  "optional": {"input": None, "source_job": None, "left": 0, "right": 0, "top": 0, "bottom": 0, "prompt": "",
                               "feature": "Generative Expand", "allow_beta": False},
                  "doc": "Photoshop Generative Expand (online, spends the person's generative credits): runs only on his yes "
                         "given just before (asked = {by, at, credits: true}); a feature marked beta is refused."},
}


def _lazy(name):
    def run(job, ctx, out):
        if name == "roundtrip_in":
            from forge import roundtrip
            return roundtrip.handle_in(job, ctx, out)
        from . import jobs
        return jobs.HANDLERS[name](job, ctx, out)
    run.__name__ = name
    return run


HANDLERS = {t: _lazy(t) for t in JOB_TYPES}
