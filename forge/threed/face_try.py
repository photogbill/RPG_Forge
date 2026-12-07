"""body.face_from_picture (BUILD 142 Part 1b): a body's face put back from the picture it was made from, as a new try in
Art -> Review & approve beside the one it came from. Processor only (numpy and Pillow, no card).

The steps, each one able to stop the whole thing with words and nothing changed:
  1. which way the body faces is the forge's own answer (body_turn.facing): refused when it is not sure, or not the front;
  2. the picture is lined up with the model (face_paint.fit): held below face_paint.FIT_MIN with
     "the picture does not line up with the head";
  3. the texture's room for the face is measured (face_paint.measure, Part 1a): painted into the body's own texture when
     it has room, otherwise the head gets its own colour map (a second material; the shape and the skinning untouched);
  4. every form of the try (as made, and with its skeleton and motions) gets a copy with the new colour — nothing is
     overwritten; the mesh is counted before and after and must not change;
  5. the geometry checks run again on the new copy and must give the answers they gave before;
  6. a before-and-after sheet (the head from the front and both three-quarter views, old above new) and the new try,
     signed "face from its picture, by <who>", waiting in Review. Undone like any try: reject it.
"""
from __future__ import annotations

import json
import logging
import time
from datetime import datetime
from pathlib import Path

import numpy as np

log = logging.getLogger("forge.threed.face_try")

GEOMETRY = ("level", "loose")         # the checks that must give the same answers: only the colour changed


class FaceRefused(Exception):
    pass


def _current_try(cfg, gid: str, eid: str) -> dict:
    from ..suite import threed
    base = threed.tdir(cfg, gid) / "tries" / threed.slug(eid)
    got = []
    for p in base.glob("*.json"):
        try:
            got.append(json.loads(p.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    if not got:
        raise FaceRefused(f"{eid} has no try to start from")
    approved = [t for t in got if (t.get("review") or {}).get("state") == "approved"]
    pool = approved or got
    pool.sort(key=lambda t: t.get("t_ns") or 0, reverse=True)
    return pool[0]


def _picture(cfg, gid: str, eid: str) -> Path:
    from . import world
    p = world.item_dir(cfg, gid, eid) / "pictures" / f"{eid}.png"
    if not p.exists():
        raise FaceRefused(f"{eid} has no front picture to take the face from ({p.name} is missing)")
    return p


def _geometry(path: Path, cfg) -> dict:
    from . import checks
    r = checks.run(path, None, "prop", None, cfg, only=GEOMETRY)
    return {x.get("check"): {"ok": x.get("ok"), "line": x.get("line")} for x in r.get("results") or []}


def plan(cfg, gid: str, eid: str) -> dict:
    """Everything up to the painting: the try, its forms, facing, the fit, the measurement and the mode. Changes nothing."""
    from PIL import Image
    from .. import roundtrip
    from . import body_turn, face_paint as fp
    from .meshio import Glb
    t = _current_try(cfg, gid, eid)
    forms = roundtrip.model_glbs(cfg, t)
    if not forms:
        raise FaceRefused(f"try {t.get('id')} has no model file here")
    root = roundtrip._abs(cfg, forms[0])
    g = Glb.load(root)
    m = g.mesh()
    f = body_turn.facing(body_turn._surface(m))
    if not f.get("front"):
        raise FaceRefused(f"which way {eid} faces is not sure ({f.get('why')}) — left as it is")
    if f["front"] != "+z":
        raise FaceRefused(f"{eid} faces {f['front']}, not the front — body.turn_back first")
    pic_path = _picture(cfg, gid, eid)
    pic = Image.open(pic_path)
    pic.load()
    mats = m["materials"] or []
    tex = g.texture_image(mats[0], "baseColorTexture") if mats else None
    if tex is None:
        raise FaceRefused(f"{eid}'s model has no colour map")
    fitted = fp.fit(m, pic, tex=tex)
    measured = fp.measure(m, tex.size, pic, fitted) if "s" in fitted else {}
    out = {"id": eid, "try": t.get("id"), "forms": forms, "picture": roundtrip._rel(cfg, pic_path), "facing": f,
           "fit": {k: fitted.get(k) for k in ("score", "figure_score", "feature_score")}, "measured": measured,
           "mode": fp.choose_mode(measured) if measured.get("ok") else None, "texture": list(tex.size)}
    if fitted.get("why"):
        out["held"] = fitted["why"]
    return out


def run(cfg, gid: str, eid: str, who: str, dry_run: bool = False) -> dict:
    from PIL import Image
    from .. import roundtrip
    from ..suite import threed
    from . import face_paint as fp, world
    from .meshio import Glb
    if not who:
        raise FaceRefused("say who you are first")
    p = plan(cfg, gid, eid)
    if p.get("held"):
        log.info("face_from_picture %s held: %s", eid, p["held"])
        return {**p, "changed": False, "line": f"Held: {p['held']}. Nothing changed."}
    words = ("into the body's own texture (it has room)" if p["mode"] == "in_place"
             else f"onto the head's own {fp.OWN_MAP_SIZE} colour map (the body's texture has too little room for the face)")
    if dry_run:
        return {**p, "changed": False, "would": f"paint {eid}'s face from its picture {words}, into a copy of each of its "
                f"{len(p['forms'])} form(s), then file a new try waiting in Review beside {p['try']}"}
    t0 = time.time()
    pic = Image.open(roundtrip._abs(cfg, p["picture"]))
    pic.load()
    stamp = datetime.now().strftime("%m%d%H%M%S")
    out = world.item_dir(cfg, gid, eid) / "face" / stamp
    out.mkdir(parents=True, exist_ok=True)
    line = f"face from its picture, by {who}"
    made, before_views, after_views, notes, geo = {}, None, None, [], {}
    shared_img = None                                    # in place: one map, computed once, packed in every form
    for i, rel in enumerate(p["forms"]):
        src = roundtrip._abs(cfg, rel)
        g = Glb.load(src)
        m = g.mesh()
        mats = g.j.get("materials") or []
        tref = ((mats[0].get("pbrMetallicRoughness") or {}).get("baseColorTexture") or {}) if mats else {}
        if "index" not in tref:
            notes.append(f"{src.name}: no colour map — left as it was")
            continue
        tex_img = g.texture_image(mats[0], "baseColorTexture")
        tex = np.asarray(tex_img.convert("RGBA" if "A" in tex_img.mode else "RGB"))
        need_fit = p["mode"] != "in_place" or shared_img is None or shared_img.shape != tex.shape
        fitted = fp.fit(m, pic, tex=tex_img) if need_fit else None
        if fitted is not None and fitted.get("why"):
            # the first form passed the full rule in plan(); every form must line up well enough, or none is painted
            # (a try whose still and moving forms disagree is worse than no try)
            feat = fitted.get("feature_score")
            if i == 0 or fitted.get("score", 0) < fp.FIT_LOOSE or feat is None or feat < fp.FEATURE_MIN:
                log.info("face_from_picture %s held on %s: %s", eid, src.name, fitted["why"])
                return {**p, "changed": False, "held": f"{src.name}: {fitted['why']}",
                        "line": f"Held: {src.name}: {fitted['why']}. Nothing filed (every form or none)."}
            notes.append(f"{src.name}: lined up by its face (outline {fitted['score']:.2f}, features {feat:.2f})")
        geo_before = _geometry(src, cfg)
        if p["mode"] == "in_place":
            if need_fit:      # every form shares the texture positions and the map: painted once, packed in each
                patch, weight = fp.project(m, tex, pic, fitted)
                shared_img = fp.compose(tex, patch, weight)
                Image.fromarray((weight * 255).astype(np.uint8)).save(out / "weight.png")
            new_img = Image.fromarray(shared_img, "RGBA" if shared_img.shape[2] == 4 else "RGB")
            g.replace_image(int(tref["index"]), new_img)
            layers_after = [(m["F"], m["UV"], new_img)]
        else:
            om = fp.own_map(m, tex, pic, fitted)
            head_img = Image.fromarray(om["image"][..., :3], "RGB")
            fp.split_head(g, om["faces"], om["uv"], head_img)
            layers_after = [(m["F"][~om["faces"]], m["UV"], tex_img), (m["F"][om["faces"]], om["uv"], head_img)]
            head_img.save(out / f"{src.stem}__head_map.png")
        dst = out / f"{src.stem}__face.glb"
        g.save(dst)
        after = Glb.load(dst).mesh()
        if not _same_shape(m, after):
            raise FaceRefused(f"{dst.name}: the mesh changed while the colour was packed in — not filed")
        geo_after = _geometry(dst, cfg)
        same = {k: geo_before.get(k, {}).get("ok") == geo_after.get(k, {}).get("ok") for k in GEOMETRY}
        geo[src.name] = {"before": geo_before, "after": geo_after, "same": all(same.values())}
        if not all(same.values()):
            raise FaceRefused(f"{dst.name}: a geometry check answered differently after only the colour changed "
                              f"({', '.join(k for k, v in same.items() if not v)}) — not filed")
        made[rel] = roundtrip._rel(cfg, dst)
        if before_views is None:
            before_views = fp.render_views(m, [(m["F"], m["UV"], tex_img)])
            after_views = fp.render_views(m, layers_after)
    if not made:
        raise FaceRefused("no form took the new face: " + "; ".join(notes[-3:]))
    sheet = out / "before_after.png"
    fp.before_after_sheet(before_views, after_views, f"{eid} - {line} ({p['mode'].replace('_', ' ')})", sheet)
    tid = _file_try(cfg, gid, p, made, line, sheet, notes, geo)
    rec = {"id": eid, "from_try": p["try"], "new_try": tid, "mode": p["mode"], "fit": p["fit"],
           "measured": {k: p["measured"].get(k) for k in ("face_proper", "front_of_head")}, "forms": made,
           "sheet": roundtrip._rel(cfg, sheet), "notes": notes, "geometry": geo, "who": who,
           "seconds": round(time.time() - t0, 1), "at": datetime.now().isoformat(timespec="seconds")}
    (out / "face.json").write_text(json.dumps(rec, indent=1), encoding="utf-8")
    log.info("face_from_picture %s -> try %s (%s, %.0f s)", eid, tid, p["mode"], rec["seconds"])
    return {**rec, "changed": True, "line": f"{eid}: {line} — {words}; new try {tid} waits in Review beside {p['try']}."}


def _same_shape(a: dict, b: dict) -> bool:
    """The same triangles with the same corners (a head moved to its own primitive lists its vertices twice; the shape
    is what must not change)."""
    if len(a["F"]) != len(b["F"]):
        return False
    ka = np.round(a["P"][a["F"]].reshape(len(a["F"]), 9), 6)
    kb = np.round(b["P"][b["F"]].reshape(len(b["F"]), 9), 6)
    return bool(np.array_equal(ka[np.lexsort(ka.T[::-1])], kb[np.lexsort(kb.T[::-1])]))


def _file_try(cfg, gid, p, made, line, sheet, notes, geo) -> str:
    from .. import roundtrip
    from ..suite import threed
    t = threed.load_try(cfg, gid, p["try"])
    new = json.loads(json.dumps(t))
    tid = f"face-{threed.slug(t.get('who'))[:30]}-{datetime.now():%m%d%H%M%S}"
    checks = [f"painted: {line}", f"fit of the head: {p['fit']['score']:.2f}; "
              f"{'into its own texture' if p['mode'] == 'in_place' else 'on the head’s own map'}"]
    checks += [f"{k}: the same answers as before (only the colour changed)" for k in geo]
    checks += notes
    new.update({"id": tid, "parent": p["try"], "from": "face_from_picture", "created": roundtrip._now(),
                "t_ns": time.time_ns(), "by": line, "edited": line, "checks": checks,
                "check_picture": roundtrip._rel(cfg, sheet),
                "review": {"state": "waiting", "by": line, "at": roundtrip._now(),
                           "note": f"{line}; the mesh is the same as try {p['try']}; before and after: {roundtrip._rel(cfg, sheet)}"}})
    for step in (new.get("steps") or {}).values():
        if isinstance(step, dict):
            step.pop("job", None)
            for k in ("model", "moves", "still"):
                if step.get(k) in made:
                    step[k] = made[step[k]]
    new.pop("stage", None)
    new.pop("urls", None)
    threed._save_try(cfg, gid, new)
    return tid
