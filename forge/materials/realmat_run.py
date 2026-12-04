"""Real materials on made models, run over a game's world list (BUILD 104): measure, try both routes, run the kept one,
send each result to Review & approve as a new try beside the old. Nothing is approved and nothing is written over.

    python -m forge.materials.realmat_run measure  [--game <id>] [--only id,id] [--report <folder>]
    python -m forge.materials.realmat_run trial    --only id,id,id [--game <id>] [--report <folder>]
    python -m forge.materials.realmat_run run      [--game <id>] [--only ...] [--report <folder>] [--no-review]
    python -m forge.materials.realmat_run status   [--game <id>]

What a game says lives in `games/<id>/materials/real_materials.json` (a proposal file):
    {"select": {"where_words": [...], "id_prefixes": [...]},      which made things are in this run
     "classes": {"<class>": {"set": "p:<id>", "tile_m": 2, "rough": 0.6, "metal": 0, "detail": 1, "route": "A"|"B"}},
     "models": {"<id>": {"class": "<class>" | null, "skip": "<why>", "route": "A"|"B", "wall": "<class>", ...}},
     "eras": {"War": "broken", "After": "mended"}}
A class without "route" uses route A. A model a person or a session judged better left alone says so with "skip".

Every model's result: out/3d/world/<game>/<id>/real_materials/<id>__realmat.glb, result.json, strips/ and
compare.png (the model as made, then the new one, under a sun carried across it, front, three-quarters and close).
A model is refused (not sent to Review) when its colour moved past the limits (a white house must stay white), when its
geometry is not exactly the same, or when its new normal map adds nothing. A file STOP in the report folder stops a run
after the model in hand; running again carries on where it stopped. Log: logs/real_materials.log.
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
log = logging.getLogger("forge.realmat")
STRIP_SCRIPT = ROOT / "forge" / "threed" / "blender" / "strip_light.py"


def _cfg():
    from forge import config
    return config.load()


def _game(cfg, gid=None) -> str:
    from forge import config
    return gid or config.default_game(cfg)


def _logging(cfg) -> None:
    from forge import config
    d = Path(config.path_of(cfg, "logs"))
    d.mkdir(parents=True, exist_ok=True)
    if not any(isinstance(h, logging.FileHandler) and h.baseFilename.endswith("real_materials.log") for h in log.handlers):
        fh = logging.FileHandler(d / "real_materials.log", encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        log.addHandler(fh)
        sh = logging.StreamHandler(sys.stdout)
        sh.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%H:%M:%S"))
        log.addHandler(sh)
    log.setLevel(logging.INFO)


def game_file(cfg, gid) -> Path:
    from forge.threed import world
    return world.games_dir(cfg) / gid / "materials" / "real_materials.json"


def game_spec(cfg, gid) -> dict:
    p = game_file(cfg, gid)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def out_root(cfg) -> Path:
    from forge import config
    return Path(config.path_of(cfg, "out"))


def report_dir(cfg, gid, given: str | None = None) -> Path:
    d = Path(given) if given else out_root(cfg) / "real_materials" / gid
    if not d.is_absolute():
        d = ROOT / d
    d.mkdir(parents=True, exist_ok=True)
    return d


# ------------------------------------------------------------------------------------------------ which things
def select(cfg, gid, only: list[str] | None = None) -> list[dict]:
    """Made props, buildings and panels (never bodies, trees, animals, cloth) the game's select names, in list order."""
    from forge.threed import world
    spec = game_spec(cfg, gid).get("select") or {}
    words = [w.lower() for w in spec.get("where_words") or []]
    prefixes = tuple(spec.get("id_prefixes") or ())
    items, _ = world.merged(cfg, gid)
    out = []
    for e in items:
        if e["state"] != "made" or e["kind"] not in ("prop", "building", "panel") or world.is_animal(e):
            continue
        if only is not None:
            if e["id"] not in only:
                continue
        else:
            where = ((e.get("first") or {}).get("where") or "").lower()
            if not (any(w in where for w in words) or (prefixes and e["id"].startswith(prefixes))):
                continue
        st = e["st"]
        mp = world._resolve(cfg, gid, st.get("model"))
        out.append({"id": e["id"], "kind": e["kind"], "words": st.get("words_used") or e.get("words") or "",
                    "where": (e.get("first") or {}).get("where") or "", "model": mp, "entry": e, "review": e.get("review")})
    return out


def era_of(where: str) -> str:
    w = where.lower()
    if "the war" in w or w.startswith("war"):
        return "War"
    if "the after" in w or "twenty summers later" in w:
        return "After"
    return "Peace"


def item_dir(cfg, gid, eid) -> Path:
    from forge.threed import world
    return world.item_dir(cfg, gid, eid) / "real_materials"


# ------------------------------------------------------------------------------------------------ one model
def plan_for(it: dict, spec: dict, ch: dict) -> dict:
    """The class reading and the route for one thing, the game's word on it first."""
    from forge.materials import realmat
    info = realmat.classes_of(it["words"], it["kind"])
    mo = (spec.get("models") or {}).get(it["id"]) or {}
    if mo.get("classes"):
        info["classes"] = list(mo["classes"])
        info["dominant"] = info["classes"][0]
        info["mixed"] = len(info["classes"]) > 1
    if "class" in mo:
        info["dominant"] = mo["class"]
        if mo["class"] and mo["class"] not in info["classes"]:
            info["classes"] = [mo["class"]] + info["classes"]
    skip = mo.get("skip")
    if not skip and info["clutter"] and not mo.get("class"):
        skip = "many small things: the clutter is its look, no one material to put on it"
    if not skip and not info["dominant"]:
        skip = "its words name no material the shelf has"
    route = mo.get("route") or ((ch["classes"].get(info["dominant"] or "") or {}).get("route")) or "A"
    return {"info": info, "skip": skip, "route": route, "model_choice": {k: v for k, v in mo.items() if k in ("wall", "roof", "base", "part")}}


def do_model(cfg, gid, it: dict, route: str, plan: dict, ch: dict, shelf, out_dir: Path, tag: str = "") -> dict:
    from forge.materials import realmat
    t0 = time.time()
    mdl = realmat.read_model(it["model"])
    before = realmat.measure(mdl)
    res = realmat.apply(mdl, plan["info"], route, ch, shelf, it["kind"], plan.get("model_choice"))
    cmp = realmat.compare(mdl, res["pics"], res["ras"])
    seam0 = realmat.seam_step(mdl["pics"]["colour"], mdl)
    seam1 = realmat.seam_step(res["pics"]["colour"], mdl)
    lic = sorted({realmat.shelf_files(s)["licence"] for s in res["used"].values()})
    out_dir.mkdir(parents=True, exist_ok=True)
    glb = out_dir / f"{it['id']}__realmat{tag}.glb"
    note = f"route {route}: " + ", ".join(f"{c} from {s}" for c, s in res["used"].items())
    realmat.write_model(mdl, res["pics"], glb, lic, note)
    geo = realmat.same_geometry(Path(it["model"]), glb)
    verdict, why = judge(before, cmp, geo, seam0, seam1, res["used"])
    r = {"id": it["id"], "route": route, "used": res["used"], "regions": res["regions"], "before": before, "after": cmp,
         "seam_before": seam0, "seam_after": seam1, "geometry": geo, "licences": lic, "glb": str(glb), "note": note,
         "verdict": verdict, "why": why, "seconds": round(time.time() - t0, 1), "at": datetime.now().isoformat(timespec="seconds")}
    log.info("%s route %s: %s (%s) dE %.2f/%.2f rough %.3f->%.3f fine %.2f->%.2f deg, %.0fs", it["id"], route, verdict, why,
             cmp["delta_e_mean"], cmp["delta_e_p95"], before.get("rough_spread") or 0, cmp["rough_spread"],
             before.get("normal_fine_deg") or 0, cmp["normal_fine_deg"], r["seconds"])
    return r


def judge(before: dict, cmp: dict, geo: dict, seam0: float, seam1: float, used: dict) -> tuple[str, str]:
    from forge.materials import realmat
    L = realmat.LIMITS
    if not used:
        return "refused", "no shelf material was put on it"
    if not geo["same"] or geo["tris_after"] > geo["tris_before"]:
        return "refused", f"geometry changed ({geo['tris_before']} -> {geo['tris_after']} triangles)"
    if cmp["delta_e_mean"] > L["delta_e_mean"] or cmp["delta_e_p95"] > L["delta_e_p95"]:
        return "refused", f"its colour moved too far (dE mean {cmp['delta_e_mean']}, 95% {cmp['delta_e_p95']})"
    if abs(cmp["lightness_shift"]) > 4.0:
        return "refused", f"it got {'lighter' if cmp['lightness_shift'] > 0 else 'darker'} by {abs(cmp['lightness_shift'])} L*"
    if seam1 > seam0 + 3.0:
        return "refused", f"its seams opened (dE across seams {seam0} -> {seam1})"
    relief = cmp["normal_fine_deg"] - (before.get("normal_fine_deg") or 0)
    rough = (cmp.get("rough_spread") or 0) - (before.get("rough_spread") or 0)
    metal = abs((cmp.get("metal_mean") if cmp.get("metal_mean") is not None else before.get("metal_mean") or 0)
                - (before.get("metal_mean") or 0))
    if relief < 0.3 and rough < 0.05 and metal < 0.3:
        return "refused", "it adds nothing: no finer relief, no more varied roughness, no truer metal"
    return "ok", "every measure inside its limit"


# ------------------------------------------------------------------------------------------------ strips
def blender_program(cfg) -> str:
    from forge import blenderrun
    return blenderrun.blender_program(cfg)


def render_strips(cfg, name: str, variants: list[tuple[str, str]], out: Path, wait: bool = True) -> Path:
    """Blender in the background on the processor (Cycles, CPU), below normal priority; frames skipped if there."""
    job = {"out": str(out), "size": 320, "samples": 24, "items": [{"name": name, "variants": [[a, str(b)] for a, b in variants]}]}
    jp = out / f"_job_{name}.json"
    out.mkdir(parents=True, exist_ok=True)
    jp.write_text(json.dumps(job, indent=1), encoding="utf-8")
    prog = blender_program(cfg)
    if not prog:
        raise RuntimeError("no Blender program in forge.json (threed.blender_program)")
    cmd = [prog, "--background", "--factory-startup", "--python", str(STRIP_SCRIPT), "--", "--job", str(jp)]
    flags = 0x00004000 if os.name == "nt" else 0               # BELOW_NORMAL_PRIORITY_CLASS
    env = dict(os.environ)
    env["CUDA_VISIBLE_DEVICES"] = ""                          # the card is the art's: never asked for
    p = subprocess.run(cmd, capture_output=True, text=True, creationflags=flags, env=env, timeout=1800)
    if p.returncode != 0:
        log.warning("strips for %s: Blender said %s", name, (p.stderr or p.stdout)[-600:])
    return out / name


def compose(frames: Path, labels: list[str], out: Path, title: str) -> Path:
    """One picture: a row a version (as made, then the new), columns = view x light."""
    from PIL import Image, ImageDraw
    views = ["front", "three_quarter", "close"]
    ims = {}
    for lb in labels:
        for v in views:
            for i in range(3):
                p = frames / f"{lb}_{v}_{i}.png"
                if p.exists():
                    ims[(lb, v, i)] = Image.open(p).convert("RGB")
    if not ims:
        raise FileNotFoundError(f"no frames in {frames}")
    S = next(iter(ims.values())).size[0]
    names = {"before": "AS MADE", "A": "ROUTE A", "B": "ROUTE B", "after": "REAL MATERIALS"}
    W, H = 110 + len(views) * 3 * S, 30 + len(labels) * S
    im = Image.new("RGB", (W, H), (245, 245, 245))
    d = ImageDraw.Draw(im)
    d.text((6, 8), title + "   (sun from the left, the front, the right; Cycles on the processor; forge preview)", fill="black")
    for r, lb in enumerate(labels):
        d.text((6, 30 + r * S + S // 2), names.get(lb, lb), fill="black")
        for c, (v, i) in enumerate([(v, i) for v in views for i in range(3)]):
            if (lb, v, i) in ims:
                im.paste(ims[(lb, v, i)], (110 + c * S, 30 + r * S))
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out)
    return out


# ------------------------------------------------------------------------------------------------ Review
def to_review(cfg, gid, it: dict, r: dict, compare_png: Path) -> str:
    """A new try beside the old: the same id, the new model, the strips as its check picture. Waiting; nobody approved it."""
    from forge.threed import world
    e = it["entry"]
    st = e["st"]
    tdir = world.games_dir(cfg) / gid / "threed" / "tries" / world.slug(e["id"])
    tid = f"realmat-{world.slug(e['id'])}-{datetime.now():%m%d%H%M%S}"
    n = 1
    while (tdir / f"{tid}.json").exists():
        n += 1
        tid = f"realmat-{world.slug(e['id'])}-{datetime.now():%m%d%H%M%S}-{n}"
    rel = lambda p: world._rel(cfg, Path(p)) or str(p)                     # noqa: E731
    kind = "building" if e["kind"] == "building" else "prop"
    classes = ", ".join(f"{c} from {s}" for c, s in r["used"].items())
    keys = list(world.licence_keys(st)) + ["forge_real_materials"] + sorted(
        {"polyhaven_cc0" if s.startswith("p:") else "ambientcg_cc0" for s in r["used"].values()})
    t = {"id": tid, "who": world.slug(e["id"]), "who_name": e.get("name") or e["id"].replace("_", " "), "kind": kind,
         "world_kind": e["kind"], "look": st.get("words_used") or e.get("words"), "from": "real_materials", "world_id": e["id"],
         "tier": e["tier"], "real_size_m": e["real_size_m"], "height_m": (e.get("real_size_m") or {}).get("height"),
         "created": world._now(), "t_ns": time.time_ns(), "by": "real materials (BUILD 104)",
         "steps": {"pictures": {"state": "done", "files": [st["picture"]]} if st.get("picture") else {},
                   "body": {"state": "done", "model": rel(r["glb"]), "picture": st.get("picture"), "engine": st.get("engine"),
                            "made_from": st.get("model"), "real_materials": {"route": r["route"], "used": r["used"]}}},
         "licence_keys": keys, "licence_lines_extra": r["licences"],
         "checks": [f"Real materials: {classes} (CC0)", f"Colour kept: dE {r['after']['delta_e_mean']} mean, "
                    f"{r['after']['delta_e_p95']} at 95% (limit {6.0}/{14.0})",
                    f"Roughness now varies: {r['before'].get('rough_spread')} -> {r['after']['rough_spread']}",
                    f"Fine relief: {r['before'].get('normal_fine_deg')} -> {r['after']['normal_fine_deg']} degrees",
                    f"Metal: {r['before'].get('metal_mean')} -> {r['after']['metal_mean']}",
                    f"Geometry the same: {r['geometry']['tris_after']} triangles, unwrap unchanged"],
         "check_picture": rel(compare_png),
         "replaces_try": st.get("try"),
         "review": {"state": "waiting", "by": "real materials (BUILD 104)", "at": world._now(),
                    "note": f"Real materials: {classes} (CC0). A new try beside the one in the game (kept: "
                            f"{st.get('try') or 'the delivered model'}); the strips show both under a moving light."}}
    world._write(tdir / f"{tid}.json", t)
    return tid


# ------------------------------------------------------------------------------------------------ the commands
def measure_all(cfg, gid, only=None, report=None) -> dict:
    """Part 0: every selected model as it is, its numbers and its class reading; strips of each as made."""
    from forge.materials import realmat
    rd = report_dir(cfg, gid, report)
    spec = game_spec(cfg, gid)
    ch = realmat.choices(game_file(cfg, gid))
    rows = []
    done = _read_json(rd / "BEFORE.json", {}).get("rows", [])
    have = {r["id"]: r for r in done}
    for it in select(cfg, gid, only):
        if _stop(rd):
            log.info("STOP found: measuring stopped before %s", it["id"])
            break
        if it["id"] in have:
            rows.append(have[it["id"]])
            continue
        try:
            mdl = realmat.read_model(it["model"])
            m = realmat.measure(mdl)
        except Exception as ex:  # noqa: BLE001
            log.warning("%s: could not be measured: %s", it["id"], ex)
            rows.append({"id": it["id"], "error": str(ex)})
            continue
        p = plan_for(it, spec, ch)
        rows.append({"id": it["id"], "kind": it["kind"], "era": era_of(it["where"]), "file": str(it["model"]),
                     "classes": p["info"]["classes"], "dominant": p["info"]["dominant"], "mixed": p["info"]["mixed"],
                     "skip": p["skip"], "review": it["review"], **m})
        _write_json(rd / "BEFORE.json", {"at": datetime.now().isoformat(timespec="seconds"), "rows": rows})
    _write_json(rd / "BEFORE.json", {"at": datetime.now().isoformat(timespec="seconds"), "rows": rows})
    (rd / "BEFORE.md").write_text(before_md(rows), encoding="utf-8")
    return {"rows": len(rows), "report": str(rd / "BEFORE.md")}


def before_md(rows: list[dict]) -> str:
    L = ["# Before: every made thing as it is (real materials, Part 0)", "",
         "Measured from each model's own files. *rough spread* = 90th minus 10th percentile of its roughness (0 = one number "
         "everywhere); *fine relief* = how many degrees the normal map tilts below the shape's own scale; *metal* = the mean "
         "of its metal channel (the image-to-3D step often leaves a wooden thing at 1, which renders it dark and grey under a "
         "light); *texel/m* = picture texels per metre of surface at real size. *mixed* = more than one material class.", "",
         "| thing | kind | era | classes | mixed | maps | tris | atlas | texel/m | rough mean / spread | metal | fine relief ° | will be |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        if r.get("error"):
            L.append(f"| {r['id']} | | | | | | | | | | | | could not be read: {r['error']} |")
            continue
        maps = "+".join(k for k, v in (r.get("maps") or {}).items() if v and k != "occlusion")
        L.append(f"| {r['id']} | {r['kind']} | {r['era']} | {', '.join(r['classes']) or '—'} | {'mixed' if r['mixed'] else ''} | "
                 f"{maps} | {r['tris']} | {r['atlas'][0]} | {r['texel_per_m']} | {r.get('rough_mean')} / {r.get('rough_spread')} | "
                 f"{r.get('metal_mean')} | {r.get('normal_fine_deg')} | {('left as made: ' + r['skip']) if r.get('skip') else 'real materials'} |")
    n = len([r for r in rows if not r.get("error")])
    metal = len([r for r in rows if (r.get("metal_mean") or 0) > 0.5])
    flat = len([r for r in rows if (r.get("rough_spread") or 0) < 0.05])
    L += ["", f"**{n} things.** {flat} have a roughness that is one number everywhere; {metal} are more than half metal by "
              f"their own metal channel (most of them are wood, paint, cloth or stone by their words)."]
    return "\n".join(L) + "\n"


def trial(cfg, gid, only: list[str], report=None) -> dict:
    """Part 1: both routes on the test models, strips of all three versions, the numbers side by side."""
    from forge.materials import realmat
    rd = report_dir(cfg, gid, report)
    spec = game_spec(cfg, gid)
    ch = realmat.choices(game_file(cfg, gid))
    shelf = realmat.Shelf()
    out = []
    for it in select(cfg, gid, only):
        p = plan_for(it, spec, ch)
        od = rd / "trials" / it["id"]
        res = {}
        for route in ("A", "B"):
            res[route] = do_model(cfg, gid, it, route, p, ch, shelf, od, tag=f"_{route}")
        frames = render_strips(cfg, it["id"], [("before", it["model"]), ("A", res["A"]["glb"]), ("B", res["B"]["glb"])],
                               rd / "trials" / "strips")
        png = compose(frames, ["before", "A", "B"], rd / "trials" / f"{it['id']}_A_B.png", it["id"])
        out.append({"id": it["id"], "classes": p["info"]["classes"], "A": _short(res["A"]), "B": _short(res["B"]), "strip": str(png)})
        _write_json(rd / "trials" / "TRIALS.json", out)
    return {"trials": out}


def _short(r):
    return {k: r[k] for k in ("verdict", "why", "used", "seconds")} | {k: r["after"][k] for k in
                                                                       ("delta_e_mean", "delta_e_p95", "rough_spread", "normal_fine_deg", "metal_mean")} | {
        "before_fine": r["before"].get("normal_fine_deg"), "before_rough_spread": r["before"].get("rough_spread"),
        "before_metal": r["before"].get("metal_mean"), "seam": [r["seam_before"], r["seam_after"]]}


def merged_ledger(rd: Path) -> dict:
    out: dict = {}
    for p in sorted(rd.glob("RUN*.json")):
        out.update(_read_json(p, {}))
    return out


def run(cfg, gid, only=None, report=None, review=True, part: str = "", again: bool = False) -> dict:
    """Part 2: the kept route on every selected model, one at a time; a new try in Review for each that passes.
    `part` "k/n" takes every n-th thing from the k-th (1-based), with its own ledger, so n windows can share the work."""
    from forge.materials import realmat
    rd = report_dir(cfg, gid, report)
    spec = game_spec(cfg, gid)
    ch = realmat.choices(game_file(cfg, gid))
    shelf = realmat.Shelf()
    k, n = (int(x) for x in part.split("/")) if part else (1, 1)
    ledger_p = rd / (f"RUN.part{k}of{n}.json" if part else ("RUN.zagain.json" if again else "RUN.json"))
    done_before = merged_ledger(rd)
    ledger = _read_json(ledger_p, {})
    for idx, it in enumerate(select(cfg, gid, only)):
        if idx % n != k - 1:
            continue
        if _stop(rd):
            log.info("STOP found: the run stopped before %s", it["id"])
            break
        prev = None if again else (ledger.get(it["id"]) or done_before.get(it["id"]))
        if prev and prev.get("state") in ("in review", "refused", "left as made"):
            continue                                                       # done in an earlier run
        p = plan_for(it, spec, ch)
        if p["skip"]:
            ledger[it["id"]] = {"state": "left as made", "why": p["skip"], "at": datetime.now().isoformat(timespec="seconds")}
            _write_json(ledger_p, ledger)
            log.info("%s: left as made (%s)", it["id"], p["skip"])
            continue
        try:
            od = item_dir(cfg, gid, it["id"])
            r = do_model(cfg, gid, it, p["route"], p, ch, shelf, od)
            for old in (od / "strips" / it["id"]).glob("after_*.png"):     # frames already there are not rendered again:
                old.unlink()                                               # a new result needs its own
            frames = render_strips(cfg, it["id"], [("before", it["model"]), ("after", r["glb"])], od / "strips")
            png = compose(frames, ["before", "after"], od / "compare.png", f"{it['id']}: {r['note']}")
            r["compare"] = str(png)
            _write_json(od / "result.json", r)
            if r["verdict"] == "ok" and review:
                tid = to_review(cfg, gid, it, r, png)
                ledger[it["id"]] = {"state": "in review", "try": tid, "route": r["route"], "used": r["used"],
                                    "delta_e": r["after"]["delta_e_mean"], "compare": str(png), "at": r["at"]}
            elif r["verdict"] == "ok":
                ledger[it["id"]] = {"state": "made, not sent", "route": r["route"], "compare": str(png), "at": r["at"]}
            else:
                ledger[it["id"]] = {"state": "refused", "why": r["why"], "route": r["route"], "compare": str(png), "at": r["at"]}
        except Exception as ex:  # noqa: BLE001
            log.exception("%s failed", it["id"])
            ledger[it["id"]] = {"state": "failed", "why": f"{type(ex).__name__}: {ex}", "at": datetime.now().isoformat(timespec="seconds")}
        _write_json(ledger_p, ledger)
    allv = merged_ledger(rd)
    counts: dict = {}
    for v in allv.values():
        counts[v["state"]] = counts.get(v["state"], 0) + 1
    (rd / "RUN.md").write_text(run_md(allv, counts), encoding="utf-8")
    return {"counts": counts, "report": str(rd / "RUN.md")}


def run_md(ledger: dict, counts: dict) -> str:
    L = ["# Real materials: the run", "", "  ".join(f"**{k}**: {v}" for k, v in sorted(counts.items())), "",
         "| thing | state | route | materials | dE | why |", "|---|---|---|---|---|---|"]
    for k, v in ledger.items():
        L.append(f"| {k} | {v['state']} | {v.get('route', '')} | {', '.join(f'{c}: {s}' for c, s in (v.get('used') or {}).items())} | "
                 f"{v.get('delta_e', '')} | {v.get('why', '')} |")
    return "\n".join(L) + "\n"


def status(cfg, gid, report=None) -> dict:
    rd = report_dir(cfg, gid, report)
    ledger = merged_ledger(rd)
    counts: dict = {}
    for v in ledger.values():
        counts[v["state"]] = counts.get(v["state"], 0) + 1
    return {"counts": counts, "stop_file": _stop(rd), "report": str(rd)}


def _stop(rd: Path) -> bool:
    return (rd / "STOP").exists()


def _read_json(p: Path, default):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _write_json(p: Path, data) -> None:
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".part")
    tmp.write_text(json.dumps(data, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="python -m forge.materials.realmat_run")
    ap.add_argument("cmd", choices=["measure", "trial", "run", "status"])
    ap.add_argument("--game", default="")
    ap.add_argument("--only", default="")
    ap.add_argument("--report", default="")
    ap.add_argument("--no-review", action="store_true")
    ap.add_argument("--part", default="", help="k/n: every n-th thing from the k-th, its own ledger")
    ap.add_argument("--again", action="store_true", help="make the --only things again even if an earlier run did them")
    a = ap.parse_args(argv)
    cfg = _cfg()
    _logging(cfg)
    gid = _game(cfg, a.game or None)
    only = [x.strip() for x in a.only.split(",") if x.strip()] or None
    rep = a.report or None
    log.info("real materials: %s (game %s%s)", a.cmd, gid, f", only {len(only)}" if only else "")
    if a.cmd == "measure":
        r = measure_all(cfg, gid, only, rep)
    elif a.cmd == "trial":
        if not only:
            ap.error("trial needs --only id,id,id")
        r = trial(cfg, gid, only, rep)
    elif a.cmd == "run":
        r = run(cfg, gid, only, rep, review=not a.no_review, part=a.part, again=a.again)
    else:
        r = status(cfg, gid, rep)
    print(json.dumps(r, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
