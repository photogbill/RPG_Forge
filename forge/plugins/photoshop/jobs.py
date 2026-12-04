"""The Photoshop job types (BUILD 116 Part 2). Each one refuses while the bridge is switched off, runs one script in
Photoshop (driver.py), and files its result as a finished picture job beside where it came from, with its record.

    ps_alpha    Select Subject → a clean RGBA cut-out                         {"input" | "source_job", "feather"}
    ps_fill     Content-Aware Fill under a mask (white = fill)                {"input" | "source_job", "mask", "expand"}
    ps_action   one of the person's recorded Actions over a folder            {"folder", "set", "action"}
    ps_layers   a layered PSD out of picture layers, or a PSD's layers back   {"layers": [{"name","file"}] | "psd"}
    ps_expand   Generative Expand (online; spends generative credits)         {"input" | "source_job", "left","right","top",
                                                                                "bottom", "prompt", "asked"}

ps_expand runs only with `asked` = {"by": <the person>, "at": <when>, "credits": true}, given at most ASK_FRESH seconds
before, and never for a feature listed as beta in forge.json → tools → photoshop → beta_features unless the job says
allow_beta (his word). The folder an Action runs over is copied first; the Action works on the copies.
"""
from __future__ import annotations

import json
import os
import shutil
from datetime import datetime
from pathlib import Path

from forge.log import get
from . import driver

log = get("photoshop")

ASK_FRESH = 30 * 60
TEST_RUNNER = None                 # tests put a stand-in for Photoshop here


def _src(job: dict, ctx, out: Path) -> tuple[Path, dict, Path | None]:
    """The picture a job works on, the source job's prov.json, and the source job's folder."""
    from forge.handoff import find_main
    if job.get("source_job"):
        sd = Path(out).parent / str(job["source_job"])
        main = find_main(sd)
        if main is None:
            raise FileNotFoundError(f"job {job['source_job']} has no picture")
        try:
            prov = json.loads((sd / "prov.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            prov = {}
        return main, prov, sd
    p = ctx.resolve(job["input"])
    if not p.exists():
        raise FileNotFoundError(f"no picture at {p}")
    return p, {}, None


def _version(cfg) -> str:
    from forge import roundtrip
    try:
        return roundtrip.tool_record(cfg, "photoshop")["name"]
    except Exception:  # noqa: BLE001
        return "Adobe Photoshop"


def _licences(cfg, src_prov: dict, extra: list | None = None) -> tuple[list, bool]:
    from forge import roundtrip
    tool = roundtrip.tool_record(cfg, "photoshop")
    lines = list(src_prov.get("licences") or []) + [roundtrip._tool_licence(tool)] + list(extra or [])
    return lines, all(r.get("commercial_ok") is True for r in lines)


def _finish(job, ctx, out: Path, outputs: list[Path], src: Path | None, src_prov: dict, what: str, extra_lic=None, **rec):
    from forge.jobs.common import write_prov
    from forge.roundtrip import _side
    from PIL import Image
    lic, ok = _licences(ctx.cfg, src_prov, extra_lic)
    if outputs:
        with Image.open(outputs[0]) as im:
            _side(src, im.convert("RGBA"), out, what)
    write_prov(out, job, op=job["type"], made_by=what, tool=_version(ctx.cfg), licences=lic, commercial_ok=ok,
               inputs=[str(src)] if src else [], source_job=job.get("source_job"), **rec)
    names = [p.name for p in outputs] + (["contact.png"] if (out / "contact.png").exists() else [])
    return {"outputs": names, "commercial_ok": ok, "made_by": what}


def ps_alpha(job: dict, ctx, out: Path) -> dict:
    out = Path(out)
    src, prov, _ = _src(job, ctx, out)
    dst = out / f"{src.stem}_alpha.png"
    driver.run(ctx.cfg, driver.JS_ALPHA, {"input": driver._p(src), "output": driver._p(dst),
                                          "feather": float(job.get("feather") or 0)}, runner=TEST_RUNNER)
    if not dst.exists():
        raise driver.PhotoshopError("Photoshop said it was done but wrote no picture")
    from PIL import Image
    with Image.open(dst) as im:
        a = im.convert("RGBA").getchannel("A")
        lo, hi = a.getextrema()
    if hi == 0 or lo == 255:
        raise driver.PhotoshopError("Select Subject found " + ("nothing" if hi == 0 else "everything") + " — no cut-out made")
    return _finish(job, ctx, out, [dst], src, prov, f"cut out by Select Subject in {_version(ctx.cfg)}")


def ps_fill(job: dict, ctx, out: Path) -> dict:
    out = Path(out)
    src, prov, _ = _src(job, ctx, out)
    mask = ctx.resolve(job["mask"])
    if not mask.exists():
        raise FileNotFoundError(f"no mask at {mask}")
    dst = out / f"{src.stem}_filled.png"
    driver.run(ctx.cfg, driver.JS_FILL, {"input": driver._p(src), "mask": driver._p(mask), "output": driver._p(dst),
                                         "expand": int(job.get("expand") or 2)}, runner=TEST_RUNNER)
    return _finish(job, ctx, out, [dst], src, prov, f"Content-Aware Fill in {_version(ctx.cfg)}", mask=str(job["mask"]))


PICS = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".psd", ".webp", ".bmp")


def ps_action(job: dict, ctx, out: Path) -> dict:
    out = Path(out)
    folder = ctx.resolve(job["folder"])
    files = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in PICS) if folder.is_dir() else []
    if not files:
        raise FileNotFoundError(f"no pictures in {folder}")
    if len(files) > int(job.get("max_files") or 200):
        raise ValueError(f"{len(files)} pictures — more than {job.get('max_files') or 200}; say max_files to run them all")
    copies = out / "originals"                       # the Action works on copies; the folder is never touched
    copies.mkdir(exist_ok=True)
    ins = []
    for p in files:
        shutil.copyfile(p, copies / p.name)
        ins.append(copies / p.name)
    outs = [out / f"{p.stem}_action.png" for p in ins]
    r = driver.run(ctx.cfg, driver.JS_ACTION_FOLDER, {"files": [driver._p(p) for p in ins], "outs": [driver._p(p) for p in outs],
                                                      "set": str(job["set"]), "action": str(job["action"]), "close_all": True},
                   timeout=max(600, 120 * len(ins)), runner=TEST_RUNNER)
    made = [p for p in outs if p.exists()]
    if not made:
        raise driver.PhotoshopError("the Action ran but no picture came out: " + json.dumps(r.get("failed"))[:600])
    what = f"his Action \"{job['action']}\" ({job['set']}) in {_version(ctx.cfg)}"
    res = _finish(job, ctx, out, made, ins[0], {}, what, folder=str(job["folder"]), failed=r.get("failed") or [],
                  originals=[p.name for p in ins])
    res["failed"] = r.get("failed") or []
    return res


def ps_layers(job: dict, ctx, out: Path) -> dict:
    out = Path(out)
    if job.get("psd"):                                  # back: every layer of a PSD as a PNG
        psd = ctx.resolve(job["psd"])
        d = out / "layers"
        d.mkdir(exist_ok=True)
        r = driver.run(ctx.cfg, driver.JS_LAYERS_BACK, {"input": driver._p(psd), "folder": driver._p(d)}, runner=TEST_RUNNER)
        made = [Path(x["file"]) for x in r.get("layers") or []]
        made = [out / "layers" / p.name for p in made if (out / "layers" / p.name).exists()]
        for p in made:
            shutil.copyfile(p, out / p.name)
        made = [out / p.name for p in made]
        return _finish(job, ctx, out, made, psd, {}, f"layers taken out of a PSD in {_version(ctx.cfg)}",
                       layers=[x.get("name") for x in r.get("layers") or []])
    layers = job.get("layers") or []
    if len(layers) < 2:
        raise ValueError("a layered PSD needs two layers or more: [{\"name\": ..., \"file\": ...}, ...] (first is the bottom)")
    files = [ctx.resolve(x["file"]) for x in layers]
    for f in files:
        if not f.exists():
            raise FileNotFoundError(f"no layer picture at {f}")
    dst = out / f"{job.get('name') or 'layers'}.psd"
    driver.run(ctx.cfg, driver.JS_LAYERS_OUT, {"layers": [{"name": str(x.get("name") or Path(x["file"]).stem), "file": driver._p(f)}
                                                          for x, f in zip(layers, files)], "output": driver._p(dst)},
               runner=TEST_RUNNER)
    from forge.jobs.common import write_prov
    write_prov(out, job, op="ps_layers", made_by=f"layered PSD made in {_version(ctx.cfg)}", inputs=[str(f) for f in files])
    shutil.copyfile(files[-1], out / "top_layer.png")
    return {"outputs": ["top_layer.png", dst.name], "psd": dst.name}


def beta_features(cfg) -> list[str]:
    return [str(x).lower() for x in ((((cfg or {}).get("tools") or {}).get("photoshop") or {}).get("beta_features") or [])]


def standing(cfg) -> dict:
    """The person's standing permission for Photoshop's generative and beta features, if he gave one:
    local/photoshop_permissions.json {"generative": true, "beta": true, "by", "said", "at"}."""
    from forge import config as cfgmod
    try:
        return json.loads((Path(cfg.get("_root") or cfgmod.ROOT) / "local" / "photoshop_permissions.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def check_asked(job: dict, cfg, now: datetime | None = None) -> None:
    """ps_expand spends the person's generative credits: it runs only on his yes, given just before."""
    from forge.suite import settings
    a = job.get("asked") or {}
    if a.get("standing") and a.get("by") and not settings.is_assistant(a.get("by")):
        return                                     # the person's standing yes (local/photoshop_permissions.json)
    if not a.get("credits") or not a.get("by") or settings.is_assistant(a.get("by")):
        raise PermissionError("Generative Expand spends your Adobe generative credits, so it asks you first, every run — "
                              "it was not asked (the Workbench's Expand button asks; so does photoshop_proof.bat)")
    try:
        at = datetime.fromisoformat(str(a.get("at")))
    except ValueError:
        raise PermissionError("the yes for this Generative Expand has no time on it — ask again")
    if ((now or datetime.now()) - at).total_seconds() > ASK_FRESH:
        raise PermissionError(f"the yes for this Generative Expand was given at {at:%H:%M}, more than {ASK_FRESH // 60} minutes "
                              "ago — ask again")
    feat = str(job.get("feature") or "Generative Expand")
    if feat.lower() in beta_features(cfg) and not job.get("allow_beta"):
        raise PermissionError(f"{feat} is marked beta (forge.json tools.photoshop.beta_features): Adobe's terms do not cover "
                              "commercial use of beta output, so it is refused unless you say otherwise (allow_beta)")


def ps_expand(job: dict, ctx, out: Path) -> dict:
    out = Path(out)
    check_asked(job, ctx.cfg)
    src, prov, _ = _src(job, ctx, out)
    dst = out / f"{src.stem}_expanded.png"
    sides = {k: max(0.0, min(1.0, float(job.get(k) or 0))) for k in ("left", "right", "top", "bottom")}
    if not any(sides.values()):
        raise ValueError("say how far to widen it: left / right / top / bottom, each a share of the picture (0.25 = a quarter)")
    r = driver.run(ctx.cfg, driver.JS_EXPAND, {"input": driver._p(src), "output": driver._p(dst), "prompt": str(job.get("prompt") or ""),
                                               **sides}, timeout=900, runner=TEST_RUNNER)
    feat = str(job.get("feature") or "Generative Expand")
    gen = {"role": "generative", "model": f"Adobe Firefly ({feat}) in {_version(ctx.cfg)}", "feature": feat,
           "date": datetime.now().date().isoformat(), "asked": job.get("asked"),
           "license": "Adobe General Terms of Use and Generative AI terms: output of generative features not marked beta may be "
                      "used commercially (feature, date and the person's yes recorded here)", "commercial_ok": True}
    return _finish(job, ctx, out, [dst], src, prov, f"{feat} (Firefly, online) in {_version(ctx.cfg)}", extra_lic=[gen],
                   prompt=job.get("prompt"), sides=sides, size=[r.get("width"), r.get("height")])


def take_off_veil(im):
    """A cut-out whose whole background is left faintly opaque (measured 2026-11-27: the Studio's cutout left alpha 18 of
    255 over the entire background of a full-length figure) gets that floor taken off: alpha' = (alpha - floor) scaled
    back to 0..255. Only when one low value covers most of the picture; otherwise the picture is left as it is.
    Returns (picture, the floor taken off or 0)."""
    import numpy as np
    from PIL import Image
    a = np.asarray(im.getchannel("A")).astype(np.int32)
    hist = np.bincount(a.ravel(), minlength=256)
    floor = int(np.argmax(hist[:64]))
    if floor == 0 or hist[max(0, floor - 2):floor + 3].sum() < 0.3 * a.size:
        return im, 0
    a2 = np.clip((a - floor - 2) * 255.0 / (255 - floor - 2), 0, 255).astype(np.uint8)
    out = im.copy()
    out.putalpha(Image.fromarray(a2, "L"))
    log.info("studio cutout: a veil of alpha %d over %.0f%% of the picture taken off", floor, 100 * hist[floor] / a.size)
    return out, floor


def studio_cutout(job: dict, ctx, out: Path) -> dict:
    """The free cut-out, beside Photoshop's: the person's own Photographic Studio through its command line (a separate
    program, never imported). Needs no switch."""
    import subprocess
    from forge import toolsreg
    from PIL import Image
    out = Path(out)
    src, prov, _ = _src(job, ctx, out)
    t = next((x for x in toolsreg.load() if x["id"] == "photographic_studio"), None)
    cli = toolsreg.find(t, ctx.cfg) if t else None
    if cli is None:
        raise FileNotFoundError("the Studio's command line is not where forge/tools/registry.json looks (photographic_studio)")
    d = out / "studio"
    d.mkdir(exist_ok=True)
    args = [str(a) for a in (job.get("args") or ["--person", "person"])]
    cmd = ([os.environ.get("ComSpec", "cmd.exe"), "/c"] if str(cli).lower().endswith(".bat") else []) + \
          [str(cli), "cutout", str(src), *args, "--format", "png", "--out", str(d), "--json"]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=1200)
    (out / "studio_answer.txt").write_text(f"{' '.join(cmd)}\nexit {p.returncode}\n{p.stdout}\n{p.stderr}", encoding="utf-8")
    made = sorted(d.glob("*.png"), key=lambda q: q.stat().st_mtime)
    if p.returncode != 0 or not made:
        raise RuntimeError("the Studio's cutout made nothing: " + ((p.stderr or p.stdout or "").strip()[-600:] or f"exit {p.returncode}"))
    dst = out / f"{src.stem}_studio_cutout.png"
    with Image.open(made[-1]) as im:
        rgba, veil = take_off_veil(im.convert("RGBA"))
        rgba.save(dst)
    lic = list(prov.get("licences") or []) + [{"role": "outside_tool", "file": "Photographic Studio (cutout)",
                                               "license": t.get("licence"), "commercial_ok": True}]
    from forge.jobs.common import write_prov
    from forge.roundtrip import _side
    with Image.open(dst) as im:
        _side(src, im.convert("RGBA"), out, "cut out by the Studio (" + " ".join(args) + ")")
    write_prov(out, job, op="studio_cutout", made_by="the Studio's cutout " + " ".join(args), licences=lic, veil_taken_off=veil,
               commercial_ok=all(r.get("commercial_ok") is True for r in lic), inputs=[str(src)], source_job=job.get("source_job"))
    return {"outputs": [dst.name, "contact.png"], "made_by": "the Studio's cutout"}


# ------------------------------------------------------------------------------------------------ ps_edit: the forge drives
# Each op: {field: (kind, low, high)}. Nothing else is accepted; every value is checked before a script is written.
EDIT_OPS = {
    "auto_tone": {}, "auto_contrast": {}, "select_all": {}, "select_subject": {}, "invert": {}, "deselect": {},
    "content_aware_fill": {}, "clear": {},
    "levels": {"black": ("int", 0, 253), "white": ("int", 2, 255), "gamma": ("num", 0.1, 9.99)},
    "brightness_contrast": {"brightness": ("int", -150, 150), "contrast": ("int", -50, 100)},
    "hue_saturation": {"hue": ("int", -180, 180), "saturation": ("int", -100, 100), "lightness": ("int", -100, 100)},
    "unsharp": {"amount": ("int", 1, 500), "radius": ("num", 0.1, 250), "threshold": ("int", 0, 255)},
    "gaussian_blur": {"radius": ("num", 0.1, 250)}, "median": {"radius": ("int", 1, 100)},
    "select_rect": {"x": ("num", 0, 1e5), "y": ("num", 0, 1e5), "w": ("num", 0, 1e5), "h": ("num", 0, 1e5),
                    "fraction": ("bool",), "add": ("bool",)},
    "select_mask": {"mask": ("path",)},
    "feather": {"px": ("num", 0.1, 250)}, "expand": {"px": ("int", 1, 100)}, "contract": {"px": ("int", 1, 100)},
    "fill_color": {"rgb": ("rgb",)},
    "generative_fill": {"prompt": ("text",)},
    "crop": {"x": ("num", 0, 1e5), "y": ("num", 0, 1e5), "w": ("num", 1, 1e5), "h": ("num", 1, 1e5), "fraction": ("bool",)},
    "resize": {"w": ("int", 1, 16384), "h": ("int", 1, 16384)},
    "action": {"set": ("text",), "action": ("text",)},
}
DEFAULTS = {"levels": {"black": 0, "white": 255, "gamma": 1.0}, "brightness_contrast": {"brightness": 0, "contrast": 0},
            "hue_saturation": {"hue": 0, "saturation": 0, "lightness": 0}, "unsharp": {"amount": 80, "radius": 1.0, "threshold": 2},
            "select_rect": {"fraction": False, "add": False}, "crop": {"fraction": False}}
SPENDS_CREDITS = ("generative_fill",)


def check_steps(steps, ctx) -> list[dict]:
    """The recipe, checked and filled in; a ValueError in plain words for anything not allowed."""
    if not isinstance(steps, list) or not steps:
        raise ValueError("steps: a list of {\"op\": ...}, at least one — " + ", ".join(sorted(EDIT_OPS)))
    out = []
    for i, st in enumerate(steps, 1):
        op = (st or {}).get("op")
        if op not in EDIT_OPS:
            raise ValueError(f"step {i}: no op {op!r} — the ops are " + ", ".join(sorted(EDIT_OPS)))
        spec = EDIT_OPS[op]
        extra = set(st) - set(spec) - {"op", "why"}
        if extra:
            raise ValueError(f"step {i} ({op}): unknown field(s) {sorted(extra)}")
        clean = {"op": op, **DEFAULTS.get(op, {})}
        for k, rule in spec.items():
            if k not in st:
                if k in clean:
                    continue
                raise ValueError(f"step {i} ({op}): needs {k}")
            v = st[k]
            kind = rule[0]
            if kind in ("int", "num"):
                if isinstance(v, bool) or not isinstance(v, (int, float)) or not rule[1] <= v <= rule[2]:
                    raise ValueError(f"step {i} ({op}): {k} must be a number from {rule[1]} to {rule[2]}")
                v = int(round(v)) if kind == "int" else float(v)
            elif kind == "bool":
                v = bool(v)
            elif kind == "rgb":
                if not (isinstance(v, list) and len(v) == 3 and all(isinstance(x, int) and 0 <= x <= 255 for x in v)):
                    raise ValueError(f"step {i} ({op}): rgb is [r, g, b], 0-255")
            elif kind == "text":
                v = str(v)[:400]
            elif kind == "path":
                q = ctx.resolve(v)
                if not q.exists():
                    raise ValueError(f"step {i} ({op}): no file at {q}")
                v = driver._p(q)
            clean[k] = v
        if op == "levels" and clean["black"] >= clean["white"]:
            raise ValueError(f"step {i} (levels): black must be below white")
        out.append(clean)
    return out


def ps_edit(job: dict, ctx, out: Path) -> dict:
    """An edit recipe written by an assistant (or anyone), run in Photoshop on one picture. With `roundtrip` and `file`,
    the result is saved over that round trip's working copy and taken back at once as a new try, signed `who`."""
    import time
    out = Path(out)
    steps = check_steps(job.get("steps"), ctx)
    if any(s["op"] in SPENDS_CREDITS for s in steps):
        check_asked(job, ctx.cfg)
    who = str(job.get("who") or "the forge")
    if job.get("roundtrip"):
        from forge import roundtrip
        rec = roundtrip.load(ctx.cfg, str(job["roundtrip"]))
        work = roundtrip._abs(ctx.cfg, rec["work"])
        src = work / Path(str(job["file"])).name
        if not src.exists():
            raise FileNotFoundError(f"round trip {job['roundtrip']} has no working file {job['file']}")
        prov = {}
        dst = out / f"{src.stem}_edit.png"
    else:
        src, prov, _ = _src(job, ctx, out)
        dst = out / f"{src.stem}_edit.png"
    r = driver.run(ctx.cfg, driver.JS_EDIT, {"input": driver._p(src), "output": driver._p(dst), "steps": steps},
                   timeout=900, runner=TEST_RUNNER)
    if not dst.exists():
        raise driver.PhotoshopError("Photoshop said it was done but wrote no picture")
    extra = []
    if any(s["op"] in SPENDS_CREDITS for s in steps):
        extra = [{"role": "generative", "model": f"Adobe Firefly (Generative Fill) in {_version(ctx.cfg)}", "feature": "Generative Fill",
                  "date": datetime.now().date().isoformat(), "asked": job.get("asked"), "commercial_ok": True,
                  "license": "Adobe terms: output of generative features not marked beta may be used commercially"}]
    what = f"edited by {who} in {_version(ctx.cfg)}"
    res = _finish(job, ctx, out, [dst], src, prov, what, extra_lic=extra, steps=steps, why=job.get("why"))
    if job.get("roundtrip"):
        from forge import roundtrip
        shutil.copyfile(dst, src)                                       # over the working copy (its original md5 is kept)
        t = time.time() - roundtrip.SETTLE - 1
        os.utime(src, (t, t))
        rep = roundtrip.take_back(ctx.cfg, str(job["roundtrip"]), who=who)
        if rep["errors"]:
            raise RuntimeError("edited, but not taken back: " + "; ".join(rep["errors"]))
        res["taken"] = rep["taken"]
    return res


def source_meta(cfg, jid: str | None) -> dict:
    """The wanted item and game of a finished picture, so a Photoshop result lands beside it in Review."""
    if not jid:
        return {}
    from forge import config as cfgmod
    try:
        j = json.loads((cfgmod.path_of(cfg, "jobs") / "done" / f"{jid}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    w = j.get("_wanted") or (j.get("meta") or {}).get("wanted") or (f"@{j['batch']}/{j['name']}" if j.get("batch") and j.get("name") else None)
    return {**({"_wanted": w} if w else {}), **({"game": j["game"]} if j.get("game") else {})}


HANDLERS = {"ps_edit": ps_edit, "studio_cutout": studio_cutout, "ps_alpha": ps_alpha, "ps_fill": ps_fill, "ps_action": ps_action, "ps_layers": ps_layers, "ps_expand": ps_expand}
