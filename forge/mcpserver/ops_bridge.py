"""Connector operations for the Photoshop bridge and the round trip (BUILD 116 Part 2; the Craft apps use the round trip).

    photoshop.status   read    the switch, Photoshop found or not, every round trip (open ones are checked for new saves)
    photoshop.open     change  hand a picture / texture / model's colour map out for editing by hand (the round trip)
    craft.status       read    the Craft apps: pinned version, here or not, licence (BUILD 116 Part 3)
    craft.icons        change  VectorCraft's command line: vector sources -> PNG at the sizes asked
    craft.flipbook     change  EffectCraft's command line: a composition -> a flipbook sheet + .json
    photoshop.edit     change  Claude drives Photoshop: an edit recipe on a picture or a model's colour map -> a new try
    photoshop.run      change  one Photoshop job (ps_alpha, ps_fill, ps_action, ps_layers, ps_expand, ps_edit). Only while the
                               person has the bridge switched on; generative work only on his yes, asked in chat first.

The one rule of ops.py holds: every change goes through the functions the Workbench uses (forge/plugins/photoshop/page.py).
"""
from __future__ import annotations


def install(ns) -> None:
    op, done, error, refused = ns.op, ns.done, ns.error, ns.refused

    @op("photoshop.status", "read", "The Photoshop bridge: is it switched on (only the person switches it on; while off the "
        "forge never drives Photoshop), is Photoshop installed, the round trips out for editing by hand and what came back "
        "(a save in a round trip's work folder is taken back as a new try in Review & approve when this or the Workbench "
        "looks), his Actions as last read.")
    def _status(c, inp):
        from ..plugins.photoshop import page
        return done(page.get(c.cfg, c.gid))

    @op("photoshop.open", "change", "The round trip: a working copy of a finished picture (kind 'picture', ref = its job id), "
        "any picture file in the forge's folder ('texture', ref = its path) or a 3D try's colour map ('model', ref = the try "
        "id) goes into out/roundtrip/<id>/work/ for the person to edit by hand; every save there comes back as a new try with "
        "'edited by <the person> in <program>'. tool: photoshop (default) or a Craft app. open: true also opens it in the "
        "program on his screen — only when he asked for it.",
        {"kind": "required: picture | texture | model", "ref": "required", "tool": "optional (photoshop)",
         "open": "optional: true opens the program on his screen"}, needs_who=True)
    def _open(c, inp):
        from .. import roundtrip
        try:
            tool = roundtrip.tool_record(c.cfg, str(inp.get("tool") or "photoshop"))
            r = roundtrip.hand_out(c.cfg, c.gid, str(inp["kind"]), str(inp["ref"]), tool)
        except roundtrip.RoundTripError as ex:
            return refused(str(ex))
        said = roundtrip.open_in(c.cfg, tool["key"], r["paths"]) if inp.get("open") is True else \
            "Not opened on his screen (open: true does). The working copy is ready."
        return done({"roundtrip": r["id"], "work": r["work"], "files": r["files"], "said": said},
                    "photoshop.status shows what came back; nothing is taken until he saves")

    @op("photoshop.run", "change", "One Photoshop job, run inside this call: ps_alpha (Select Subject -> RGBA), ps_fill "
        "(Content-Aware Fill under a mask), ps_action (one of the person's recorded Actions over copies of a folder: set, action, "
        "folder), ps_layers (layers -> PSD, or psd -> layers), ps_expand (Generative Expand), ps_edit (prefer photoshop.edit). "
        "Refused while the bridge is switched off. Anything generative spends the person's credits: ask him in chat first and "
        "pass credits_yes = {\"said\": <his words>, \"at\": <when>}.",
        {"type": "required", "fields": "required: the job's fields, e.g. {\"source_job\": ...}", "credits_yes": "only for generative work"},
        needs_who=True)
    def _run(c, inp):
        from ..plugins.photoshop import page, driver
        from .. import roundtrip
        try:
            job = page.build_job(c.cfg, c.gid, {"type": inp["type"], "fields": inp.get("fields") or {},
                                                "credits_yes": inp.get("credits_yes")}, c.who)
            if "message" in job:
                return refused(job["message"])
            jid = roundtrip.run_own_job(c.cfg, job, wait=1800)       # one call a process: the job runs inside this call
        except (driver.PhotoshopError, roundtrip.RoundTripError, FileNotFoundError, ValueError, PermissionError) as ex:
            return refused(str(ex))
        return done({"job": jid}, "the result is in Art -> Review & approve (out/<job>/); look at it with forge_pictures")

    @op("photoshop.edit", "change", "Claude drives Photoshop: an edit recipe run on one picture, and the result goes to "
        "Review & approve as a new try beside the old one, signed 'edited by <who> in Adobe Photoshop'. source: a finished "
        "picture job id, a 3D try id (its colour map is edited and packed into a copy of the model, the mesh unchanged, the "
        "checks run), or a picture file inside the forge. steps: a list of {op, ...}; ops: auto_tone, auto_contrast, levels "
        "{black, white, gamma}, brightness_contrast {brightness, contrast}, hue_saturation {hue, saturation, lightness}, "
        "unsharp {amount, radius, threshold}, gaussian_blur {radius}, median {radius}, select_all, select_rect {x, y, w, h, "
        "fraction?, add?}, select_mask {mask: a white-on-black PNG in the forge}, select_subject, invert, deselect, feather "
        "{px}, expand {px}, contract {px}, content_aware_fill, fill_color {rgb}, clear, crop {x, y, w, h, fraction?}, resize "
        "{w, h}, action {set, action}, generative_fill {prompt} (spends credits: ask the person in chat first and pass "
        "credits_yes). A model's colour map must keep its size (no crop/resize). Only while the person has the bridge switched on.",
        {"source": "required: a job id, a 3D try id, or a file path", "steps": "required", "why": "optional: one line, kept on the record",
         "credits_yes": "only with generative_fill: {\"said\": <the person's words>, \"at\": <when>}"}, needs_who=True)
    def _edit(c, inp):
        from ..plugins.photoshop import page, driver
        from .. import roundtrip
        from .. import config as cfgmod
        src = str(inp["source"])
        base = {"steps": inp["steps"], "why": str(inp.get("why") or "")[:300]}
        try:
            import re
            is_try = bool(re.match(r"^[A-Za-z0-9_\-]+$", src)) and \
                any((cfgmod.path_of(c.cfg, "games") / c.gid / "threed" / "tries").glob(f"*/{src}.json"))
            if is_try:
                tool = roundtrip.tool_record(c.cfg, "photoshop")
                rec = roundtrip.hand_out(c.cfg, c.gid, "model", src, tool, who=c.who)
                taken = []
                for f in rec["source"]["maps"]:
                    job = page.build_job(c.cfg, c.gid, {"type": "ps_edit", "credits_yes": inp.get("credits_yes"),
                                                        "fields": {**base, "roundtrip": rec["id"], "file": f["file"]}}, c.who)
                    if "message" in job:
                        return refused(job["message"])
                    jid = roundtrip.run_own_job(c.cfg, job, wait=1800)
                    taken.append(jid)
                r = roundtrip.load(c.cfg, rec["id"])
                return done({"roundtrip": rec["id"], "jobs": taken, "new_tries": [t.get("try") for t in r.get("taken") or [] if t.get("try")],
                             "errors": [t.get("error") for t in r.get("taken") or [] if t.get("error")]},
                            "the new try is in Review & approve -> 3D models; its check picture is beside it")
            fields = {**base, **({"source_job": src} if (cfgmod.path_of(c.cfg, "jobs") / "done" / f"{src}.json").exists() else {"input": src})}
            job = page.build_job(c.cfg, c.gid, {"type": "ps_edit", "fields": fields, "credits_yes": inp.get("credits_yes"),
                                                "name": f"{src.rsplit('/', 1)[-1][:40]}_ps_edit"}, c.who)
            if "message" in job:
                return refused(job["message"])
            jid = roundtrip.run_own_job(c.cfg, job, wait=1800)
        except (driver.PhotoshopError, roundtrip.RoundTripError, FileNotFoundError, ValueError, PermissionError, RuntimeError) as ex:
            return refused(str(ex))
        return done({"job": jid}, "the new try is in Review & approve beside the old one; look with forge_pictures before saying it is better")

    # ------------------------------------------------------------------------------------- the Craft apps (Part 3)
    @op("craft.status", "read", "The Craft apps (TextureCraft, EffectCraft, VectorCraft): the pinned version, whether it is "
        "here (get_craft_apps.bat fetches it), its command line, its licence (MIT OR Apache-2.0 as the release says).")
    def _craft_status(c, inp):
        from ..plugins.craft import apps
        return done({"apps": apps.status(c.cfg)})

    def _craft_job(c, job):
        from .. import roundtrip
        from ..plugins.craft import apps
        app = {"craft_icons": "vectorcraft", "craft_flipbook": "effectcraft", "craft_solid": "solidcraft", "craft_fig": "figcraft"}[job["type"]]
        if apps.cli(c.cfg, app) is None:
            return refused(f"{app} is not here yet (forge/tools/registry.json, or get_craft_apps.bat for the pinned three)")
        import re
        job = {**job, "title": job.get("name"), "name": re.sub(r"[^A-Za-z0-9._-]+", "_", str(job.get("name") or job["type"])).strip("_")[:60]}
        try:
            jid = roundtrip.run_own_job(c.cfg, {**job, "game": c.gid, "batch": f"craft/{job['type']}"}, wait=1800)
        except Exception as ex:  # noqa: BLE001 — the job's own failure, in its words
            return refused(f"{type(ex).__name__}: {ex}")
        return done({"job": jid}, "the result is in Art -> Review & approve")

    @op("craft.icons", "change", "VectorCraft (its command line): vector sources (.svg .vectorcraft .pdf .ai; files or a "
        "folder, inside the forge) -> PNG at each size (the long side in pixels); the sources are kept with the pictures.",
        {"inputs": "required: a list of paths", "sizes": "optional: e.g. [32, 64, 128]", "name": "optional"}, needs_who=True)
    def _craft_icons(c, inp):
        return _craft_job(c, {"type": "craft_icons", "inputs": list(inp["inputs"]), "sizes": inp.get("sizes") or [64],
                              "name": str(inp.get("name") or "icons")})

    @op("craft.flipbook", "change", "EffectCraft (its command line): one composition of an .ecproj -> PNG frames with alpha "
        "-> a flipbook sheet + .json in the forge's flipbook format (grid x grid from the top left).",
        {"project": "required", "comp": "optional", "start": "optional seconds", "end": "optional seconds",
         "fps": "optional (20)", "name": "optional"}, needs_who=True)
    def _craft_flipbook(c, inp):
        return _craft_job(c, {"type": "craft_flipbook", **{k: inp[k] for k in ("project", "comp", "start", "end", "fps", "name",
                                                                              "grid", "resolution", "loops", "what") if k in inp}})

    # ------------------------------------------------------------------------------------- SolidCraft and FigCraft (2026-11-28)
    @op("craft.solid", "change", "SolidCraft (parametric 3D CAD; the owner installed it for Claude to use): a script of its "
        "commands -> .glb (metres, with UVs) -> the forge's level and loose-piece checks -> a new 3D try in Review & approve "
        "signed 'made by <who> in SolidCraft'. script: a list of {command, params}, e.g. sketch.create {plane: XY}, "
        "sketch.rectangle.center {center, corner} (mm), sketch.finish, solid.extrude {distance}, solid.shell {faces, "
        "thickness}, solid.fillet {edges, radius}; `solidcraft-cli commands` lists all 950. The forge does the export; a "
        "script may not use file.*, plugin.* or pointcloud.*. kind: prop (default) or building. No paint: the real-materials "
        "step dresses it.",
        {"script": "required", "name": "required: what it is, e.g. 'open crate'", "kind": "optional", "why": "optional",
         "real_size_m": "optional"}, needs_who=True)
    def _craft_solid(c, inp):
        return _craft_job(c, {"type": "craft_solid", "script": inp["script"], "name": str(inp["name"])[:60],
                              "kind": inp.get("kind") or "prop", "why": str(inp.get("why") or "")[:300], "who": c.who,
                              **({"real_size_m": inp["real_size_m"]} if inp.get("real_size_m") else {})})

    @op("craft.fig", "change", "FigCraft (interface design; the owner installed it for Claude to use): a script of its "
        "commands (frame.create, text.create, node.create, node.set, …; `figcraft-cli commands`) or a .figcraft file in the "
        "forge -> PNG at `scale` (default 2) and SVG of its frames. For menu, HUD and icon-sheet proposals: the look is the "
        "owner's to judge.", {"script": "optional", "file": "optional", "name": "optional", "scale": "optional", "why": "optional"},
        needs_who=True)
    def _craft_fig(c, inp):
        if not inp.get("script") and not inp.get("file"):
            return error("invalid_input", "craft.fig needs a script or a file", "pass script: [...] or file: <path>")
        return _craft_job(c, {"type": "craft_fig", **{k: inp[k] for k in ("script", "file", "scale", "why") if inp.get(k)},
                              "name": str(inp.get("name") or "design")[:60], "who": c.who})
