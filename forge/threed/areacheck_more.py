"""Every area checked (BUILD 83 Part B), the checks that were "not built yet" — BUILD 131 Part 7.

Measured from the place plan (metres) and each thing's delivered model (a .glb the forge has already sized in metres and
stood on its floor), no rendering, so it runs anywhere:

  1 scale       each thing's size as placed (its plan box, which the stage fits the model to; else the model's own)
                against its kind's range (door, chair, table, bed, counter, car, tree …) and
                a door against a person: one the reference height must duck through is flagged
  2 stretch     the plan's box against the model's own proportions: fitted unevenly by more than `stretch_max` (the
                squashed-chair look) is flagged — re-fit or remake
  3 grounding   the model's lowest point against its floor: floating or sunk by more than a share of its height (rocks,
                trees, rubble may sink); the stage's own ground heights are not measured here, and the report says so
  4 clipping    things standing inside each other on the plan (their footprints overlapping by more than a share of the
                smaller) — what a person sees as clipping
  5 sharpness   texture pixels per metre of surface, against the area's median (much softer than its neighbours: the
                stitched-together look) and against what the map camera needs on the largest output
  9 the look    a look picture for every look profile the game lists; BUILD 79's look check and the frame rate are not
                in the forge, and are said to be not measured
  10 finished   the town's signature (BUILD 76) and its music (a music slot for the place with its music)

Each answers pass, flag (with the things) or not measurable (with why). Limits: forge/threed/area_rules.json "measured",
under the game's own file. Nothing here names a game, and nothing is changed but the report.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

import numpy as np


def _rules(rules: dict) -> dict:
    return dict(rules.get("measured") or {})


_LABEL_CUT = r" of | in | at | by | beside | for | on | behind | under | across | next to |,|\("


def _words(s: str) -> str:
    """Whole words only, spaced at both ends: 'lm_hs_tea_cart' -> ' lm hs tea cart ' (a cart is not a car)."""
    return " " + " ".join(re.findall(r"[a-z]+", s.lower())) + " "


def kind_of(t: dict, ranges: dict, R: dict | None = None) -> str | None:
    """The kind from the thing's id and model first; its label and family only when those say nothing (a campfire whose
    label mentions the tent city it stands in is not a tent). BUILD 135 Part 0: whole words only (a tea cart is not a car,
    cardboard is not a car); phrases in which a kind's word is not that thing are taken out first ('next door', 'flower
    bed', 'bike rack': `kind_not_phrases`); a word followed by one that makes it a modifier ('counter rack', 'stool fan':
    `kind_modifier_tails`) is not the kind; `kind_alias` names kinds of more than one word ('lab bench' is a workbench)."""
    R = R or {}
    alias = {str(k): str(v) for k, v in (R.get("kind_alias") or {}).items()}
    nots = [str(x).lower() for x in R.get("kind_not_phrases") or []]
    tails = {str(x).lower() for x in R.get("kind_modifier_tails") or []}
    keys = sorted(set(ranges) | {k for k, v in alias.items() if v in ranges}, key=len, reverse=True)
    # a phrase found in any of its names bars that kind for the whole thing: 'bed_next_door' whose model is a flower bed
    every = _words(" ".join(str(t.get(k) or "") for k in ("id", "model", "family", "label")))
    nots = [v for ph in nots for v in (ph, ph + "s")]       # a plural too: 'raised beds'
    barred = {kw for ph in nots if f" {ph} " in every for kw in keys if f" {kw} " in f" {ph} " or f" {kw}s " in f" {ph} "}
    for fields in (("id", "model"), ("family", "kind"), ("label",)):
        raw = " ".join(str(t.get(k) or "") for k in fields).lower()
        if fields == ("label",):                 # only what the label is: "the fire of the tent city" is a fire
            raw = re.split(_LABEL_CUT, raw, maxsplit=1)[0]
        w = _words(raw)
        for ph in sorted(nots, key=len, reverse=True):
            w = w.replace(" " + ph + " ", " ")
        for kw in keys:
            if kw in barred:
                continue
            for m in re.finditer(rf" {re.escape(kw)}s? ", w):
                after = w[m.end():].split(" ", 1)[0]
                if after in tails:
                    continue
                return alias.get(kw, kw)
    return None


def placed_dims(dims: dict | None, srow: dict | None, R: dict) -> dict | None:
    """BUILD 135 Part 0: the model's size as the game's stage draws it, from the compiled things file's row (its `box_m`,
    `kind`, `fit`, `scale`) and the stage's own fit (`stage_fit` in the rules): "even" = scaled evenly, its longest side
    on the ground to the box's longest (a tree, or a thing marked fit "height": its height to the box's height), then
    the dresser's scale. None when the model or the row is missing (the old measure is used)."""
    if not dims or not srow or str(R.get("stage_fit") or "") != "even":
        return None
    box = srow.get("box_m") or []
    if len(box) < 3:
        return None
    bw, bd, bh = (float(x or 0) for x in box[:3])
    if str(srow.get("kind")) == "tree" or str(srow.get("fit") or "") == "height":
        k = bh / max(dims["h"], 1e-4)
        by = "height"
    else:
        k = max(bw, bd) / max(dims["w"], dims["d"], 1e-4)
        by = "ground"
    s = srow.get("scale", 1.0)
    s = float(s) if isinstance(s, (int, float)) and not isinstance(s, bool) and s > 0 else 1.0
    lo, hi = (R.get("stage_scale_clamp") or [0.25, 4.0])[:2]
    k *= min(max(s, float(lo)), float(hi))
    return {"w": dims["w"] * k, "d": dims["d"] * k, "h": dims["h"] * k, "k": k, "box": [bw, bd, bh], "by": by}


def model_dims(glb: Path) -> dict | None:
    """{"w", "d", "h", "min_y", "area", "tex_px"} of a delivered model (metres, as placed by the forge)."""
    from .meshio import Glb
    try:
        g = Glb.load(glb)
        m = g.mesh()
    except Exception:  # noqa: BLE001
        return None
    P, F = m["P"], m["F"]
    if not len(P):
        return None
    lo, hi = P.min(0), P.max(0)
    tri = P[F] if len(F) else np.zeros((0, 3, 3))
    area = float(0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1).sum()) if len(tri) else 0.0
    tex = 0
    try:
        mats = m["materials"] or []
        if mats:
            im = g.texture_image(mats[0], "baseColorTexture")
            if im is not None:
                tex = int(im.size[0] * im.size[1])
    except Exception:  # noqa: BLE001
        tex = 0
    ground = sorted([float(hi[0] - lo[0]), float(hi[2] - lo[2])])
    # BUILD 135 Part 2: its base — what stands on the ground, the bottom eighth of its height (a tree's trunk, a pole's foot,
    # a car's wheels and sills) — as an offset from the middle of its box, where the stage centres it
    low = P[P[:, 1] <= lo[1] + max(float(hi[1] - lo[1]) * 0.125, 1e-4)]
    mx, mz = float(lo[0] + hi[0]) / 2, float(lo[2] + hi[2]) / 2
    base = [float(low[:, 0].min() - mx), float(low[:, 0].max() - mx), float(low[:, 2].min() - mz), float(low[:, 2].max() - mz)]
    return {"w": ground[1], "d": ground[0], "h": float(hi[1] - lo[1]), "min_y": float(lo[1]), "area": area, "tex_px": tex,
            "x": float(hi[0] - lo[0]), "z": float(hi[2] - lo[2]), "base": base}


def check_scale(rows: list[dict], R: dict) -> dict:
    """Each thing's size as placed against its rulers. BUILD 135 Part 0: measured as the stage draws it (`placed`, see
    placed_dims) where the game says how its stage fits; the rulers, first that applies: the plan's own height for it,
    else its world entry's real height (`height_tol`, default 1.25×), then its kind's range; a door a person ducks
    through. One flag a thing, however many of its rulers it misses (the count is things, never lines)."""
    ranges, ref = R.get("scale_ranges_m") or {}, float(R.get("reference_height_m") or 1.7)
    tol = float(R.get("height_tol") or 1.25)
    flags, measured = [], 0
    for r in rows:
        k, m, p = kind_of(r, ranges, R), r.get("dims"), r.get("placed")
        why: list[str] = []
        if p:
            m = p
            for src, sz in (("the plan says", r.get("plan_size")), ("its world entry says", r.get("real_size"))):
                hh = float((sz or {}).get("height") or 0) if isinstance(sz, dict) else 0.0
                if hh > 0:
                    if not 1 / tol <= m["h"] / hh <= tol:
                        why.append(f"drawn {m['h']:.2f} m high, {src} {hh:.2f} m")
                    break
            ruled = bool(why) or any(isinstance(sz, dict) and float(sz.get("height") or 0) > 0
                                     for sz in (r.get("plan_size"), r.get("real_size")))
        else:
            box = r.get("box") or (0, 0, 0)
            if box[0] and box[1]:                # the old measure: the plan box, which a stage that fills it shows
                g = sorted([box[0], box[1]])
                m = {"w": g[1], "d": g[0], "h": box[2] or (m or {}).get("h", 0)}
            ruled = False
        if not m or not m.get("h") or not (k or ruled):
            continue
        measured += 1
        if k:
            rg = ranges[k]
            for dim, key in (("height", "h"), ("length", "w")):
                if dim in rg:
                    v = m[key]
                    lo, hi = rg[dim]
                    if not lo <= v <= hi:
                        why.append(f"a {k} {v:.2f} m {dim} (a {k} is {lo}–{hi} m)")
            if k == "door" and m["h"] < ref * 1.05:
                why.append(f"a door {m['h']:.2f} m high: a person of {ref} m ducks through it")
        if why:
            f = {"id": r["id"], "why": "; ".join(why), "kind": k}
            if p:
                f["placed_m"] = [round(p["w"], 2), round(p["d"], 2), round(p["h"], 2)]
            flags.append(f)
    if not measured:
        return {"id": "scale", "ok": None, "line": "Scale: no delivered thing with a ruler (a plan or world height, or a kind with "
                "a known range) — not measurable yet."}
    how = " as the stage draws them" if any(r.get("placed") for r in rows) else ""
    return {"id": "scale", "ok": not flags, "flags": flags,
            "line": f"Scale: {measured} things measured{how}; " + (f"{len(flags)} out of range." if flags else "all in range.")}


def check_stretch(rows: list[dict], R: dict) -> dict:
    """The plan's box against the model's own proportions. A stage that fills its box unevenly squashes the model; that
    is what the old measure flags. BUILD 135 Part 0: where the game says its stage fits evenly (`stage_fit` "even"),
    nothing is ever squashed — a model whose proportions differ from its box keeps them, and what a person sees is the
    model standing out of its plan box (its short side deeper than planned: it may clip a neighbour), measured only on
    a side the plan really gave (`box_given`), by more than `stretch_max` and `stand_out_min_m`."""
    lim, flags, n = float(R.get("stretch_max") or 1.35), [], 0
    even = str(R.get("stage_fit") or "") == "even"
    for r in rows:
        m, box = r.get("dims"), r.get("box")
        if even:
            p = r.get("placed")
            if not p or not r.get("box_given") or p["by"] != "ground":
                continue
            n += 1
            short = sorted(p["box"][:2])[0]
            if short > 1e-3 and p["d"] / short > lim and p["d"] - short > float(R.get("stand_out_min_m") or 0.25):
                flags.append({"id": r["id"], "why": f"drawn {p['d']:.2f} m deep in a plan box {short:.2f} m deep "
                              f"({p['d'] / short:.1f}×): it stands out of its box", "placed_m": [round(p['w'], 2), round(p['d'], 2), round(p['h'], 2)]})
            continue
        if not m or not box or min(m["w"], m["d"]) <= 1e-3:
            continue
        g = sorted([box[0], box[1]])
        f = [g[1] / m["w"], g[0] / max(m["d"], 1e-3)]
        if box[2] and m["h"] > 1e-3:
            f.append(box[2] / m["h"])
        n += 1
        s = max(f) / max(min(f), 1e-6)
        if s > lim:
            flags.append({"id": r["id"], "why": f"fitted {s:.2f}× unevenly to its plan box (limit {lim})"})
    if not n:
        return {"id": "stretch", "ok": None, "line": "Stretch: no delivered thing with a plan box — not measurable yet."}
    if even:
        return {"id": "stretch", "ok": not flags, "flags": flags,
                "line": f"Stretch: none — the stage fits every model evenly. Of {n} with a box the plan gave, "
                        + (f"{len(flags)} stand out of it by more than {lim}× (move the neighbours, or a model of the right shape)."
                           if flags else "none stands out of it.")}
    return {"id": "stretch", "ok": not flags, "flags": flags,
            "line": f"Stretch: {n} measured; " + (f"{len(flags)} stretched past {lim}× (re-fit or remake)." if flags else "none stretched.")}


def check_grounding(rows: list[dict], R: dict) -> dict:
    tol, ok_sink, flags, n = float(R.get("ground_tol_share") or 0.03), R.get("sink_ok") or [], [], 0
    for r in rows:
        m = r.get("dims")
        if not m or m["h"] <= 1e-3:
            continue
        n += 1
        off = m["min_y"] / m["h"]
        words = f"{r['id']} {r.get('label') or ''}".lower()
        if off > tol:
            flags.append({"id": r["id"], "why": f"floats {m['min_y']:.2f} m over its floor"})
        elif off < -tol and not any(w in words for w in ok_sink):
            flags.append({"id": r["id"], "why": f"sunk {-m['min_y']:.2f} m into its floor"})
    if not n:
        return {"id": "grounding", "ok": None, "line": "Grounding: nothing delivered to measure yet."}
    return {"id": "grounding", "ok": not flags, "flags": flags,
            "line": f"Grounding: {n} models measured on their own floor; " + (f"{len(flags)} float or sink." if flags else
                    "all stand on it.") + " (The stage's ground heights are not measured here.)"}


def _inside(px, pz, t) -> bool:
    a = math.radians(-float(t.get("turn") or 0))
    dx, dz = px - t["at"][0], pz - t["at"][1]
    x = dx * math.cos(a) - dz * math.sin(a)
    z = dx * math.sin(a) + dz * math.cos(a)
    return abs(x) <= t["w"] / 2 and abs(z) <= t["d"] / 2


def overlap_share(a: dict, b: dict, n: int = 7) -> float:
    """The share of the smaller footprint that lies inside the other (sampled on an n × n grid)."""
    s, o = (a, b) if a["w"] * a["d"] <= b["w"] * b["d"] else (b, a)
    ang = math.radians(float(s.get("turn") or 0))
    hit = 0
    for i in range(n):
        for j in range(n):
            u, v = (i + 0.5) / n - 0.5, (j + 0.5) / n - 0.5
            x = s["at"][0] + u * s["w"] * math.cos(ang) - v * s["d"] * math.sin(ang)
            z = s["at"][1] + u * s["w"] * math.sin(ang) + v * s["d"] * math.cos(ang)
            hit += _inside(x, z, o)
    return hit / (n * n)


def drawn_footprints(rows: list[dict], flat_m: float = 0.2, trunk_m: float = 0.6) -> list[dict]:
    """BUILD 135 Part 2: each thing's footprint on the ground as the stage draws it, where the game says how it fits: its
    model's base (the bottom eighth of its height: a tree's trunk, a pole's foot, not its canopy or crossarm), scaled as
    `placed` and moved off-centre as drawn. A flat thing (a rug, edging, drawn under `flat_m` high) is left out: things stand
    on it. Elsewhere the plan's box."""
    out = []
    for r in rows:
        p, d = r.get("placed"), r.get("dims") or {}
        if p and d.get("base"):
            if p["h"] < flat_m:
                continue
            k = p["k"]
            x0, x1, z0, z1 = (v * k for v in d["base"])
            cx, cz = (x0 + x1) / 2, (z0 + z1) / 2
            if str((r.get("stage") or {}).get("kind") or r.get("kind")) == "tree":   # what stands on the ground is its trunk
                t = min(x1 - x0, z1 - z0, float(trunk_m))
                x0, x1, z0, z1 = cx - t / 2, cx + t / 2, cz - t / 2, cz + t / 2
            a = math.radians(float(r.get("turn") or 0))
            at = (r["at"][0] + cx * math.cos(a) - cz * math.sin(a), r["at"][1] + cx * math.sin(a) + cz * math.cos(a))
            out.append({**r, "at": at, "w": max(x1 - x0, 0.05), "d": max(z1 - z0, 0.05), "drawn": True})
        elif str((r.get("stage") or {}).get("kind") or r.get("kind")) == "tree":   # not drawn yet: the plan's trunk, not its crown
            out.append({**r, "w": min(r["w"], trunk_m), "d": min(r["d"], trunk_m)})
        else:
            out.append(r)
    return out


def check_clipping(things: list[dict], R: dict) -> dict:
    tol, flags = float(R.get("clip_tol_share") or 0.15), []
    solid = [t for t in things if t.get("src") != "look" and not t.get("wall_high") and t["w"] * t["d"] > 0.02]
    for i in range(len(solid)):
        a = solid[i]
        for b in solid[i + 1:]:
            if (a.get("room") or "") != (b.get("room") or ""):   # BUILD 135 Part 2: a wall stands between them
                continue
            if math.dist(a["at"], b["at"]) > (math.hypot(a["w"], a["d"]) + math.hypot(b["w"], b["d"])) / 2:
                continue
            s = overlap_share(a, b)
            if s > tol:
                flags.append({"id": a["id"], "with": b["id"], "why": f"{a['id']} and {b['id']} stand {s * 100:.0f}% inside "
                                                                     "each other", "at": [round(a["at"][0], 1), round(a["at"][1], 1)]})
    return {"id": "clipping", "ok": not flags, "flags": flags,
            "line": f"Clipping: {len(solid)} footprints" + (" as drawn" if any(t.get("drawn") for t in solid) else "") + "; "
                    + (f"{len(flags)} pairs stand inside each other." if flags else "none overlap.")}


def check_sharpness(rows: list[dict], R: dict, view_w_m: float | None) -> dict:
    use = float(R.get("uv_use") or 0.7)
    dens = {r["id"]: math.sqrt(r["dims"]["tex_px"] * use / r["dims"]["area"]) for r in rows
            if r.get("dims") and r["dims"]["tex_px"] and r["dims"]["area"] > 1e-4}
    if not dens:
        return {"id": "sharpness", "ok": None, "line": "Sharpness: no delivered model with a colour texture — not measurable yet."}
    med = float(np.median(list(dens.values())))
    soft = float(R.get("sharp_soft_of_median") or 0.4)
    need = (float(R.get("screen_px_wide") or 3840) / view_w_m) if view_w_m else None
    flags = [{"id": i, "why": f"{v:.0f} px a metre against the area's {med:.0f}" + (f" and the {need:.0f} the camera needs" if need else "")}
             for i, v in dens.items() if v < med * soft or (need and v < need * soft)]
    return {"id": "sharpness", "ok": not flags, "flags": flags, "median_px_m": round(med),
            "line": f"Sharpness: {len(dens)} textures measured, the area's median {med:.0f} px a metre"
                    + (f" (the map camera needs about {need:.0f})" if need else "") + "; "
                    + (f"{len(flags)} much softer (upscale the texture, then re-texture, then remake)." if flags else "none much softer.")}


def check_look(look_pictures: list[str], profiles: list[str] | None) -> dict:
    if profiles is None:
        return {"id": "look", "ok": None, "line": "The look: the game lists no look profiles — not measurable. (BUILD 79's look "
                "check and the frame rate are not in the forge: not measured.)"}
    have = {Path(p).stem.replace("look_", "") for p in look_pictures}
    missing = [p for p in profiles if p not in have]
    return {"id": "look", "ok": not missing, "flags": [{"id": m, "why": "no look picture"} for m in missing],
            "line": f"The look: {len(profiles) - len(missing)} of {len(profiles)} look pictures taken"
                    + (f" (3D -> Places -> Take the pictures)" if missing else "") + ". BUILD 79's look check and the frame "
                    "rate are not in the forge: not measured."}


def check_finished(signature, music: list[dict] | None) -> dict:
    parts, ok = [], True
    if signature is None:
        parts.append("no signature recorded for it (BUILD 76)")
        ok = False
    else:
        parts.append("its signature is recorded")
    if music is None:
        parts.append("its music: the game doesn't say")
    else:
        have = [m for m in music if m.get("file_exists") or m.get("status") in ("in game", "written")]
        if not music:
            parts.append("no music slot is assigned to it")
            ok = False
        elif len(have) < len(music):
            parts.append(f"{len(music) - len(have)} of {len(music)} music slots still needed (♪ Music board)")
            ok = False
        else:
            parts.append(f"its {len(music)} music slot(s) have music")
    return {"id": "finished", "ok": ok, "line": "Finished: " + "; ".join(parts) + "."}


def compiled_rows(cfg, gid: str, pid: str) -> dict:
    """{thing id: row} of the place's compiled things file (`<id>.things.json`, what the game's stage reads), or {}."""
    try:
        import json
        from .place import stage_dir
        sd = stage_dir(cfg, gid, pid)
        p = sd / f"{pid}.things.json" if sd else None
        if p is None or not p.exists():
            return {}
        return {str(r.get("id")): r for r in json.loads(p.read_text(encoding="utf-8")).get("things") or [] if isinstance(r, dict)}
    except Exception:  # noqa: BLE001
        return {}


def box_given(plan_thing: dict, t: dict) -> bool:
    """Did the plan (or the dresser) really give the box's short side? A plan thing with only a width or a height gets a
    square box from the compiler (its depth is a guess), and a guessed side is not measured against."""
    if plan_thing:
        sm = plan_thing.get("size_m") if isinstance(plan_thing.get("size_m"), dict) else {}
        return bool(plan_thing.get("footprint") or (sm.get("width") and sm.get("depth")))
    return str(t.get("src") or "") == "dresser"


def measure(cfg, gid: str, pid: str, things: list[dict], plan: dict, game_root=None, look_pictures=(), view=None) -> list[dict]:
    """Checks 1-5, 9, 10 for one place. `things` are areacheck_dressing.things_of rows."""
    from . import world
    from .areacheck_dressing import load_rules
    from ..suite import places3d
    rules = load_rules(places3d.places_dir(cfg, gid).parent / "area_rules.json")
    R = _rules(rules)
    plan_things = {str(t.get("id")): t for t in plan.get("things") or [] if isinstance(t, dict)}
    stage_rows = compiled_rows(cfg, gid, pid)          # BUILD 135 Part 0: what the game's stage reads, row by row
    sizes = {}
    try:
        from .areacheck_dressing import load_sizes
        sizes = load_sizes(world.list_dir(cfg, gid))
    except Exception:  # noqa: BLE001 — no world list: the real sizes are not a ruler here
        sizes = {}
    dims_of: dict = {}
    rows = []
    for t in things:
        pt = plan_things.get(t["id"], {})
        sm = pt.get("size_m") if isinstance(pt.get("size_m"), dict) else {}
        box = (t["w"], t["d"], float(sm.get("height") or 0))
        dims = None
        for eid in [x for x in (t.get("model"), f"{pid}_{t['id']}", t["id"]) if x]:
            st = world.read_state(cfg, gid, world.slug(str(eid)))
            if st.get("model") and st.get("state") in ("made", "approved", "delivered") or st.get("delivered"):
                p = world.root_of(cfg) / st["model"]
                if p.exists():
                    if st["model"] not in dims_of:
                        dims_of[st["model"]] = model_dims(p)
                    dims = dims_of[st["model"]]
                    break
        srow = stage_rows.get(t["id"])
        wid = str((srow or {}).get("model") or t.get("model") or "")
        rows.append({**t, "box": box, "dims": dims, "placed": placed_dims(dims, srow, R), "plan_size": sm, "stage": srow or {},
                     "room": str((srow or {}).get("room") or t.get("room") or ""),
                     "real_size": sizes.get(wid) or sizes.get(f"{pid}_{t['id']}"),
                     "box_given": box_given(pt, t)})
    out = [check_scale(rows, R), check_stretch(rows, R), check_grounding(rows, R), check_clipping(drawn_footprints(rows), R),
           check_sharpness(rows, R, (view or (None,))[0] if view else None)]
    profiles, signature, music = None, None, None
    try:
        from ..suite import games
        adp = games.adapter(cfg, gid)
        f = getattr(adp, "look_profiles", None)
        profiles = list(f()) if callable(f) else None
        f = getattr(adp, "town_signature", None)
        signature = f(pid) if callable(f) else None
        music = [m.__dict__ if hasattr(m, "__dict__") else m for m in adp.music_slots() if getattr(m, "place", None) == pid]
    except Exception:  # noqa: BLE001 — a game without an adapter: these say not measurable
        pass
    out += [check_look(list(look_pictures), profiles), check_finished(signature, music)]
    return out
