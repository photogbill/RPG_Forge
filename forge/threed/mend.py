"""Mend before anyone looks (BUILD 131 Part 1): loose crumbs taken off, near pieces closed onto the body, and a proposal
for which way is up, so a person or an assistant presses once instead of looking for a minute.

What was there before: `checks.fix_loose` (BUILD 84, 2f) puts right a piece that lies wholly under the floor or a little
through it. Every piece *in the air* was held for a person. Measured on the held list of 2026-12-03, most of those are
crumbs (twelve leaf clusters off a bush, the largest 0.6% of its surface) or a piece hanging a hair's breadth off the body,
and a few are real parts the image-to-3D step left apart (a pump's handle, 21.6% of the surface). The rule here:

  crumb        a piece in the air whose share of the surface is under `mend_crumb_share` — taken off, while all the
               crumbs together stay under `mend_crumbs_max_share` (more than that: a person looks)
  near         a piece within `mend_near_gap` of the body (share of the model's size), under `mend_near_max_share` of the
               surface — moved onto the body, a little
               into it so it is joined; if moving it is refused (it shares vertices) and it is small, it is taken off
  a real part  anything else — never touched; the thing stays held with the reason in numbers

Then every check runs again on the mended model, through the world list's own `_check_and_place` (the queue's colour,
glass and lean fixes included), and what passes goes to Art -> Review & approve marked "mended: ..." with a before and
after picture. The model as made is always kept. Never mended: a body (its face and hands are a person's to judge), and
anything a person edited by hand (a round trip).

Which way is up: `choose_up` scores every candidate turn — the plane it rests on, its own walls, as made, and the six
whole turns (a scooter lying on its side) — by rule: the centre of mass over its support first, then the widest flat
support down, then the most level by its own walls, then the picture it was made from (its outline's height to width)
as the tiebreak. `propose_up` draws the proposal turned that way; `accept_up` is the one press.

`sort_held` says honestly what the held things are waiting for, so "a real fault" counts only real faults.

Every number is a setting (forge.json -> threed.mend). Nothing here names a game.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from ..log import get
from . import checks
from .meshio import Glb

log = get("mend")

DEFAULTS = {
    "mend_crumb_share": 0.01,        # a piece in the air under 1% of the surface is a crumb
    "mend_crumbs_max_share": 0.03,   # ... and all the crumbs together under 3% (more: a person looks)
    "mend_near_gap": 0.04,           # a piece within 4% of the model's size from the body is closed onto it (the check
                                     # itself already counts a piece a few centimetres off as joined)
    "mend_near_max_share": 0.25,     # ... but never a piece this big a share of the surface: moving a third of a model is
                                     # a guess, not a mend (measured: a key machine's 40% piece) — a person looks
    "mend_near_drop_share": 0.02,    # a near piece that cannot be moved is taken off only under this share of the surface
}
BODY_KINDS = ("body", "principal", "named", "crowd")


def settings(cfg: dict | None) -> dict:
    s = dict(checks.settings(cfg))
    s.update(DEFAULTS)
    s.update(((cfg or {}).get("threed") or {}).get("mend") or {})
    return s


# ------------------------------------------------------------------------------------------------ pure: the pieces
def _closest(pts: np.ndarray, others: np.ndarray, sample: int = 600, rest: int = 20000) -> tuple[float, np.ndarray]:
    """The nearest distance between a piece and the rest, and the vector from the piece's point to the rest's. Both are
    sampled (a building's body has hundreds of thousands of points; the gap is judged against a share of its size, so a
    sample is close enough — measured: a whole building took minutes unsampled)."""
    a = pts[np.linspace(0, len(pts) - 1, min(sample, len(pts))).astype(np.int64)].astype(np.float64)
    b = others[np.linspace(0, len(others) - 1, min(rest, len(others))).astype(np.int64)].astype(np.float64)
    best, vec = np.inf, np.zeros(3)
    for i in range(0, len(a), 24):
        d = b[None, :, :] - a[i: i + 24, None, :]
        dd = np.einsum("ijk,ijk->ij", d, d)
        j = np.unravel_index(int(np.argmin(dd)), dd.shape)
        if dd[j] < best:
            best, vec = float(dd[j]), d[j]
    return float(np.sqrt(best)), vec


def plan_pieces(m: dict, s: dict, hangs: bool = False) -> dict:
    """Every loose piece in the air, sorted into crumb / near / part, with what would be done. Pure; nothing written.
    Pieces under or a little through the floor are `checks.fix_loose`'s and are left to it."""
    rows, _ = checks._loose_rows(m, s, hangs)
    pt = checks._parts(m, s)
    P = m["P"]
    diag = float(np.linalg.norm(P.max(0) - P.min(0))) or 1.0
    air = [r for r in rows if not r.get("fix")]
    out = []
    for r in air:
        pts = P[np.unique(m["F"][r["sel"]].ravel())]
        gap, vec = _closest(pts, pt["assembly"])
        row = {k: v for k, v in r.items() if k != "sel"}
        row["gap"] = round(gap / diag, 4)
        if r["surface"] < float(s["mend_crumb_share"]):
            row["do"] = "drop"
            row["as"] = "crumb"
        elif gap / diag <= float(s["mend_near_gap"]) and r["surface"] <= float(s["mend_near_max_share"]):
            n = np.linalg.norm(vec)
            push = (vec / n) * pt["res"] * 2.0 if n > 0 else np.zeros(3)
            row.update(do="close", offset=[round(float(x), 6) for x in (vec + push)])
            row["as"] = "near"
        else:
            row["do"] = "keep"
            row["as"] = "part"
        row["_sel"] = r["sel"]
        out.append(row)
    crumbs = sum(r["surface"] for r in out if r["do"] == "drop")
    too_many = crumbs >= float(s["mend_crumbs_max_share"])
    if too_many:
        for r in out:
            if r["do"] == "drop":
                r.update(do="keep", why="the crumbs together are too much of the surface to take off unasked")
    return {"pieces": out, "crumb_share": round(crumbs, 4), "too_many_crumbs": too_many,
            "floor_rows": len(rows) - len(air)}


def mend_glb(src: Path, dst: Path, cfg: dict | None = None, hangs: bool = False, passes: int = 3) -> dict:
    """Mend one model, up to `passes` times: taking crumbs off can leave a bit that was joined to the body only through
    them loose in turn (measured: a patch of grass, four new specks after six crumbs). Each pass works on the last one's
    result; the lists add up. `src` is never changed."""
    src, dst = Path(src), Path(dst)
    res = _mend_once(src, dst, cfg, hangs)
    n = 1
    while res["changed"] and not res["ok"] and n < passes:
        tmp = dst.with_name(dst.stem + f"__pass{n + 1}" + dst.suffix)
        r2 = _mend_once(dst, tmp, cfg, hangs)
        if not (r2["dropped"] or r2["closed"]) or not tmp.exists():
            break
        tmp.replace(dst)
        res = {**r2, "changed": True, "dropped": res["dropped"] + r2["dropped"], "closed": res["closed"] + r2["closed"]}
        res["words"] = mend_words(res)
        n += 1
    res["passes"] = n
    return res


def _mend_once(src: Path, dst: Path, cfg: dict | None = None, hangs: bool = False) -> dict:
    """Mend one model once: BUILD 84's floor fixes first, then the crumbs and near pieces. `src` is never changed; `dst` is
    written only when something changed. Returns {"changed", "ok" (nothing loose left), "dropped", "closed", "kept",
    "left", "words"}."""
    s = settings(cfg)
    src, dst = Path(src), Path(dst)
    base = src
    fr = checks.fix_loose(src, dst, cfg, hangs)
    words = checks.loose_words(fr) if fr.get("changed") else []
    if fr.get("changed"):
        base = dst
    g = Glb.load(base)
    m = g.mesh()
    if not len(m["F"]):
        return {"changed": bool(fr.get("changed")), "ok": True, "dropped": [], "closed": [], "kept": [], "left": 0, "words": words}
    p = plan_pieces(m, s, hangs)
    plain = lambda r: {k: v for k, v in r.items() if k != "_sel"}  # noqa: E731
    closed, dropped, kept = [], [], []
    drop = np.zeros(len(m["F"]), dtype=bool)
    for r in p["pieces"]:
        if r["do"] == "close":
            try:
                g.move_faces(r["_sel"], r["offset"])
                closed.append(plain(r))
                continue
            except ValueError as ex:                      # it shares vertices with the body: it is not a piece to move
                if r["surface"] < float(s["mend_near_drop_share"]):
                    r = {**r, "do": "drop", "why": f"could not be moved ({ex}); small enough to take off"}
                else:
                    kept.append({**plain(r), "do": "keep", "why": f"could not be moved: {ex}"})
                    continue
        if r["do"] == "drop":
            drop |= r["_sel"]
            dropped.append(plain(r))
        else:
            kept.append(plain(r))
    changed = bool(fr.get("changed")) or bool(closed) or bool(dropped)
    if not (closed or dropped):
        return {"changed": changed, "ok": not kept and bool(fr.get("ok", True)), "dropped": [], "closed": [], "kept": kept,
                "left": len(kept), "words": words + mend_words({"kept": kept})}
    if drop.any():
        g.drop_faces(drop)
    dst.parent.mkdir(parents=True, exist_ok=True)
    g.save(dst)
    after = checks.check_loose(Glb.load(dst).mesh(), s, hangs)
    res = {"changed": changed, "ok": after["ok"], "dropped": dropped, "closed": closed, "kept": kept,
           "left": len(after["loose"]), "after_line": after["line"]}
    res["words"] = words + mend_words(res)
    return res


def mend_words(r: dict) -> list[str]:
    """What the mend did, in sentences (the first is the short mark Review shows)."""
    out = []
    d, c, k = r.get("dropped") or [], r.get("closed") or [], r.get("kept") or []
    bits = []
    if d:
        bits.append(f"{len(d)} crumb{'s' if len(d) > 1 else ''} removed ({sum(x['surface'] for x in d) * 100:.1f}% of the surface)")
    if c:
        bits.append(f"{len(c)} piece{'s' if len(c) > 1 else ''} closed onto the body (the widest gap "
                    f"{max(x['gap'] for x in c) * 100:.1f}% of its size)")
    if bits:
        out.append("Mended: " + "; ".join(bits) + ". The model as made is kept beside it.")
    for x in k:
        out.append(f"Not mended: a piece {x['where']}, {x['size'] * 100:.0f}% of the model's size and "
                   f"{x['surface'] * 100:.1f}% of its surface, {x['gap'] * 100:.1f}% of its size from the body — "
                   + (x.get("why") or "a real part, not a crumb: it needs a look or a new try") + ".")
    return out


# ------------------------------------------------------------------------------------------------ pure: which way is up
def _hull(xy: np.ndarray) -> np.ndarray:
    pts = np.unique(np.round(xy, 9), axis=0)
    if len(pts) < 3:
        return pts
    pts = pts[np.lexsort((pts[:, 1], pts[:, 0]))]
    def half(seq):
        h = []
        for p in seq:
            while len(h) >= 2 and np.cross(h[-1] - h[-2], p - h[-2]) <= 0:
                h.pop()
            h.append(p)
        return h
    lo, hi = half(pts), half(pts[::-1])
    return np.array(lo[:-1] + hi[:-1])


def _inside(pt: np.ndarray, hull: np.ndarray, margin: float = 0.0) -> bool:
    if len(hull) < 3:
        return False
    for i in range(len(hull)):
        a, b = hull[i], hull[(i + 1) % len(hull)]
        e = b - a
        if np.cross(e, pt - a) < -margin * float(np.linalg.norm(e)):
            return False
    return True


def _area(h: np.ndarray) -> float:
    if len(h) < 3:
        return 0.0
    x, y = h[:, 0], h[:, 1]
    return 0.5 * abs(float(np.dot(x, np.roll(y, 1)) - np.dot(y, np.roll(x, 1))))


def score_turn(P: np.ndarray, F: np.ndarray, R: np.ndarray, eps: float = 0.02) -> dict:
    """One candidate turn measured: the support patch's area against its footprint, whether the centre of mass (of the
    surface) stands over it, how level its own walls say it is, and its height to width."""
    Q = P @ R.T
    y = Q[:, 1]
    h = max(float(np.ptp(y)), 1e-9)
    low = Q[y <= y.min() + eps * h][:, [0, 2]]
    hull = _hull(low)
    sup = _area(hull)
    foot = max(float(np.ptp(Q[:, 0]) * np.ptp(Q[:, 2])), 1e-12)
    tri = Q[F]
    a = 0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    com = ((tri.mean(1) * a[:, None]).sum(0) / max(float(a.sum()), 1e-12))[[0, 2]]
    width = max(float(np.ptp(Q[:, 0])), float(np.ptp(Q[:, 2])), 1e-9)
    own = checks.structure_tilt(Q, F)["tilt_deg"]
    return {"support": round(sup / foot, 4), "support_area": sup, "stable": _inside(com, hull, margin=0.01 * width),
            "own_deg": round(float(own), 1), "aspect": round(h / width, 4)}


def picture_aspect(picture) -> float | None:
    """The outline's height to width in the picture the model was made from (None when there is none to read)."""
    if picture is None:
        return None
    try:
        from PIL import Image
        img = picture if hasattr(picture, "convert") else Image.open(picture)
        mk = checks.picture_mask(img)
    except Exception:  # noqa: BLE001 — no picture, no tiebreak
        return None
    ys, xs = np.nonzero(mk)
    if not len(xs):
        return None
    return float(np.ptp(ys) + 1) / float(np.ptp(xs) + 1)


def candidates(P: np.ndarray, F: np.ndarray, s: dict | None = None) -> list[dict]:
    """The turns worth weighing: the plane it rests on, its own walls, as made, and the six whole turns."""
    from . import meshio
    s = s or checks.settings(None)
    m = {"P": P, "F": F}
    sup = checks.support_tilt(checks._parts(m, s)["assembly"])
    own = checks.structure_tilt(P, F)
    ups = [("rests", "on the plane it rests on", sup["up"]), ("walls", "by its own walls", own["up"]),
           ("as_made", "as it was made", np.array([0.0, 1.0, 0.0]))]
    for name, v in (("x+", (1, 0, 0)), ("x-", (-1, 0, 0)), ("z+", (0, 0, 1)), ("z-", (0, 0, -1)), ("y-", (0, -1, 0))):
        ups.append((name, f"turned a quarter onto its side ({name})" if name[0] != "y" else "upside down", np.array(v, float)))
    out = []
    for key, name, u in ups:
        u = np.asarray(u, float) / np.linalg.norm(u)
        if any(float(u @ c["_up"]) > 0.996 for c in out):
            continue
        q = meshio.quat_between(u, [0.0, 1.0, 0.0])
        out.append({"choice": key, "name": name, "rotation": [round(float(x), 6) for x in q], "_up": u})
    return out


OUTLINE_STEP = 0.03     # outline matches this close to the best are a tie, and the support rules decide between them
OUTLINE_SURE = 0.45     # below this the picture's outline is too unlike every turn to decide anything


def picture_outline(picture, size: int = 128) -> np.ndarray | None:
    """The thing's outline in the picture it was made from, small (None when there is none to read)."""
    if picture is None:
        return None
    try:
        from PIL import Image
        img = picture if hasattr(picture, "convert") else Image.open(picture)
        pm = checks.picture_mask(img, 320)
    except Exception:  # noqa: BLE001
        return None
    if pm.sum() < 50:
        return None
    from PIL import Image
    return np.asarray(Image.fromarray(pm.astype(np.uint8) * 255).resize((size, size), Image.BILINEAR)) > 60


def outline_match(P: np.ndarray, R: np.ndarray, target: np.ndarray, sample: int = 6000) -> tuple[float, float, float]:
    """How well the thing, turned by R, matches the picture's outline from the picture's own view — the view searched
    round the thing and up to 45° above it, never from below (a picture is taken of a thing standing up)."""
    Q = P @ R.T
    if len(Q) > sample:
        Q = Q[np.random.default_rng(0).choice(len(Q), sample, replace=False)]
    return checks._align(Q, target)


def choose_up(P: np.ndarray, F: np.ndarray, picture=None, s: dict | None = None) -> dict:
    """The proposal by rule, with every candidate's numbers and why the winner won.

    The picture it was made from comes first when it can decide: each turn is matched against the picture's outline
    from the picture's own view (round it, and from level to 45° above), and the closest match wins unless two are
    within OUTLINE_STEP of each other — then the support rules decide (centre of mass over its support, the widest
    support, level by its own walls). Without a picture, or when no turn matches its outline at all well, the support
    rules alone decide (a round or winged thing is where they go wrong: a wheel, a wing, an awning)."""
    from . import meshio
    cands = candidates(P, F, s)
    asp = picture_aspect(picture)
    target = picture_outline(picture)
    surf = P
    try:
        from .hold import _area_points
        surf = _area_points(P, F) if len(F) else P
    except Exception:  # noqa: BLE001
        pass
    for c in cands:
        R = meshio.quat_matrix(c["rotation"])
        c.update(score_turn(P, F, R))
        c["picture_miss"] = round(abs(np.log(max(c["aspect"], 1e-6) / asp)), 3) if asp else None
        if target is not None:
            iou, az, el = outline_match(surf, R, target)
            c.update(outline=round(float(iou), 3), view_az=az, view_el=el)
    best_sup = max(c["support"] for c in cands) or 1e-9
    best_outline = max((c.get("outline") or 0.0) for c in cands)
    use_outline = target is not None and best_outline >= OUTLINE_SURE
    def key(c):
        o = (c.get("outline") or 0.0) < best_outline - OUTLINE_STEP if use_outline else False   # out of the tie
        return (o, not c["stable"], c["support"] < 0.85 * best_sup, round(c["own_deg"] / 5.0),
                c["picture_miss"] if c["picture_miss"] is not None else 0.0, -c["support"])
    ranked = sorted(cands, key=key)
    win = ranked[0]
    why = [("its centre of mass stands over its support" if win["stable"] else "nothing stands it steadily; the least bad"),
           f"its support is {win['support'] * 100:.0f}% of its footprint (the widest is {best_sup * 100:.0f}%)",
           f"its own walls say {win['own_deg']}° off level"]
    if use_outline:
        why.insert(0, f"turned this way it matches its picture's outline among the best ({win['outline'] * 100:.0f}% overlap, seen from "
                      f"{win['view_el']:.0f}° above; the next best {sorted((c.get('outline') or 0) for c in cands)[-2] * 100:.0f}%)")
    elif target is not None:
        why.append(f"its picture's outline is too unlike every turn to decide (best {best_outline * 100:.0f}%)")
    if asp and win["picture_miss"] is not None:
        why.append(f"its height to width {win['aspect']:.2f} against the picture's {asp:.2f}")
    plain = lambda c: {k: v for k, v in c.items() if not k.startswith("_")}  # noqa: E731
    return {"choice": win["choice"], "name": win["name"], "rotation": win["rotation"], "why": why,
            "picture_aspect": round(asp, 3) if asp else None, "candidates": [plain(c) for c in ranked]}


# ------------------------------------------------------------------------------------------------ the world list
def _hand_edited(st: dict) -> bool:
    return bool(st.get("edited") or st.get("roundtrip") or st.get("from") == "roundtrip")


def _why_numbers(st: dict) -> list[str]:
    return [str(w) for w in st.get("why") or []]


def sort_held(cfg, gid: str, items=None) -> dict:
    """What each held thing is really waiting for — read from what is on disk, nothing measured again. Groups:
    crumbs (mend can put it right), part (a bigger piece loose: mend closes it when it is near, else a look),
    size (its size disagrees with its words: the words or the picture), thin / glass (the wrong route), species (a tree waiting for its species sheet's
    look: not a fault), memory (out of graphics memory: the hybrid lane), up (which way is up), colour, other."""
    from . import world
    s = settings(cfg)
    if items is None:
        items, _ = world.merged(cfg, gid)
    groups = {k: [] for k in ("crumbs", "part", "size", "species", "memory", "up", "thin", "glass", "colour", "other")}
    for e in items:
        st = e["st"]
        if e.get("superseded_by") or e.get("hold") or e["state"] != "held" or st.get("held_by") == "picture gate":
            continue
        if world._only_colour(st):
            continue                                         # Match and release's, not a fault
        why = " ".join(_why_numbers(st)).lower()
        res = {r.get("check"): r for r in st.get("check_results") or []}
        bad = {k for k, r in res.items() if not r.get("ok")}
        lvl = world._leans(st)
        if lvl and "isn't clear" in (lvl.get("line") or "") or "which way is up isn't clear" in why:
            groups["up"].append(e["id"])
        elif "species sheet" in why or "species" in why and not res:
            groups["species"].append(e["id"])
        elif "out of memory" in why or "ran out of memory" in why or "oom" in str(st.get("error") or "").lower():
            groups["memory"].append(e["id"])
        elif "size" in bad:
            groups["size"].append(e["id"])
        elif "loose" in bad:
            rows = res["loose"].get("loose") or []
            air = [r for r in rows if not r.get("fix")]
            crumbs = [r for r in air if float(r.get("surface") or 0) < float(s["mend_crumb_share"])]
            total = sum(float(r.get("surface") or 0) for r in crumbs)
            if e["kind"] in BODY_KINDS or _hand_edited(st):
                groups["part"].append(e["id"])
            elif len(crumbs) == len(air) and total < float(s["mend_crumbs_max_share"]):
                groups["crumbs"].append(e["id"])
            else:
                groups["part"].append(e["id"])     # mend tries it: a near piece is closed, a far one stays held
        elif "thin" in bad:
            groups["thin"].append(e["id"])                  # see-through parts lost: the panel route (BUILD 131 Part 2)
        elif "glass" in bad:
            groups["glass"].append(e["id"])                 # blank glass: the glass route (BUILD 131 Part 2)
        elif bad & {"colour", "colour_face"}:
            groups["colour"].append(e["id"])
        elif not res and not st.get("model_raw"):
            groups["memory" if "memory" in why else "other"].append(e["id"])
        else:
            groups["other"].append(e["id"])
    n = {k: len(v) for k, v in groups.items()}
    line = (f"Held: {n['crumbs']} mend can put right, {n['part']} with a bigger piece loose (mend closes a near one; a far one "
            f"needs a look), {n['size']} whose size "
            f"disagrees with its words, {n['up']} need which way is up, {n['species']} wait for their species look (not a "
            f"fault), {n['memory']} out of graphics memory, {n['thin']} lost their see-through parts and {n['glass']} came back as "
            f"blank glass (both want another route, not a remake), {n['colour']} colours, {n['other']} other.")
    return {"groups": groups, "counts": n, "line": line}


def _before_after(before: Path, after: Path, out: Path, size: int = 260) -> Path | None:
    try:
        from PIL import Image
        from . import raster
        tiles = []
        for p in (before, after):
            g = Glb.load(p)
            m = g.mesh()
            mats = m["materials"] or []
            tex = g.texture_image(mats[0], "baseColorTexture") if mats else None
            tiles.append(Image.fromarray(raster.render(m["P"], m["F"], 25.0, 12.0, size, uv=m["UV"], tex=tex)))
        sheet = Image.new("RGB", (size * 2 + 8, size), (255, 255, 255))
        sheet.paste(tiles[0], (0, 0))
        sheet.paste(tiles[1], (size + 8, 0))
        out.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(out)
        return out
    except Exception as ex:  # noqa: BLE001 — no picture is not a reason to hold a mend back
        log.warning("mend: before/after picture of %s failed (%s)", after, ex)
        return None


def mend(cfg, gid: str, ids: list[str] | None = None, who: str = "", dry_run: bool = False, env=None,
         blender_python=None) -> dict:
    """Mend the held things whose fault is loose pieces (all of them when `ids` is None). What passes every check after
    goes to Review marked; what still fails stays held with the reason in numbers."""
    from . import world
    if not who and not dry_run:
        raise world.WorldError("say who you are first")
    items, _ = world.merged(cfg, gid)
    srt = sort_held(cfg, gid, items)
    want = set(ids) if ids else set(srt["groups"]["crumbs"] + srt["groups"]["part"])
    byid = {e["id"]: e for e in items}
    done, still, left = [], [], []
    for eid in sorted(want):
        e = byid.get(eid)
        if e is None:
            left.append({"id": eid, "why": "not in the list"})
            continue
        st = e["st"]
        if e["kind"] in BODY_KINDS:
            left.append({"id": eid, "why": "a body: never mended (its face and hands are a person's to judge)"})
            continue
        if _hand_edited(st):
            left.append({"id": eid, "why": "edited by hand: never mended"})
            continue
        if st.get("state") != "held" or not st.get("model_raw"):
            left.append({"id": eid, "why": f"not held with a model ({st.get('state') or 'wanted'})"})
            continue
        raw = world.root_of(cfg) / st["model_raw"]
        if not raw.exists():
            left.append({"id": eid, "why": f"its model is not there any more ({st['model_raw']})"})
            continue
        out = world.item_dir(cfg, gid, eid)
        dst = out / f"{eid}__mended.glb"
        if dry_run:
            m = Glb.load(raw).mesh()
            p = plan_pieces(m, settings(cfg), world.is_hanging(e))
            done.append({"id": eid, "would": [{k: r[k] for k in ("as", "do", "surface", "gap")} for r in p["pieces"]]})
            continue
        r = mend_glb(raw, dst, cfg, world.is_hanging(e))
        if not r["changed"]:
            still.append({"id": eid, "why": r["words"] or ["nothing mend can put right"]})
            continue
        pic = world.root_of(cfg) / st["picture"] if st.get("picture") else None
        ba = _before_after(raw, dst, out / "mend_before_after.png")
        keep = {k: st[k] for k in ("adopted", "engine", "notes", "words_used") if st.get(k) is not None}
        placed = world._check_and_place(cfg, gid, e, out, dst, pic, env, world.blender_python_of(cfg, blender_python), extra=keep)
        st.update(placed)
        st["checks"] = list(r["words"]) + list(st.get("checks") or [])
        st["mended"] = {"by": who, "at": world._now(), "dropped": len(r["dropped"]), "closed": len(r["closed"]),
                        "kept": len(r["kept"]), "model_as_made": world._rel(cfg, raw),
                        "picture": world._rel(cfg, ba) if ba else None, "mark": (r["words"] or [""])[0]}
        st.setdefault("history", []).append({"at": world._now(), "state": f"mended: {placed['state']}", "by": who})
        if placed["state"] == "made":
            st["why"] = []
            st["try"] = world.to_review(cfg, gid, e, st)
            done.append({"id": eid, "mark": st["mended"]["mark"]})
        else:
            still.append({"id": eid, "why": st.get("why") or []})
        world.write_state(cfg, gid, eid, st)
        world._item_report(out, e, st)
    if dry_run:
        acts = [d for d in done if any(w["do"] != "keep" for w in d["would"])]
        msg = (f"Would mend {len(acts)} of {len(done)} looked at (the rest have only real parts loose)"
               + (f"; left alone: {len(left)}" if left else "") + ".")
        return {"ok": True, "done": done, "still": [], "left": left, "message": msg, "sorted": srt["counts"]}
    msg = (f"Mended and in Review: {len(done)}"
           + (f"; still held: {len(still)}" if still else "") + (f"; left alone: {len(left)}" if left else "") + ".")
    log.info("mend %s by %s: %s", gid, who or "dry run", msg)
    return {"ok": not still, "done": done, "still": still, "left": left, "message": msg, "sorted": srt["counts"]}


def propose_up(cfg, gid: str, eid: str, size: int = 260) -> dict:
    """The forge's proposal for which way is up, drawn turned that way, kept as up_proposal.json beside the thing."""
    from . import meshio, raster, world
    st = world.read_state(cfg, gid, eid)
    if st.get("state") != "held" or not st.get("model_raw"):
        raise world.WorldError(f"{eid} is not held with a model")
    raw = world.root_of(cfg) / st["model_raw"]
    g = Glb.load(raw)
    m = g.mesh()
    pic = world.root_of(cfg) / st["picture"] if st.get("picture") else None
    prop = choose_up(m["P"], m["F"], pic if pic and pic.exists() else None, checks.settings(cfg))
    out = world.item_dir(cfg, gid, eid)
    mats = m["materials"] or []
    tex = g.texture_image(mats[0], "baseColorTexture") if mats else None
    R = meshio.quat_matrix(prop["rotation"])
    p = out / "up_proposed.png"
    from PIL import Image
    Image.fromarray(raster.render(m["P"] @ R.T, m["F"], 25.0, 12.0, size, uv=m["UV"], tex=tex)).save(p)
    prop.update(id=eid, picture=world._rel(cfg, p), model=st["model_raw"])
    (out / "up_proposal.json").write_text(json.dumps(prop, indent=1), encoding="utf-8")
    return prop


def accept_up(cfg, gid: str, eid: str, who: str, env=None, blender_python=None) -> dict:
    """The one press: the thing is turned as proposed, every other check runs again, and it goes on if nothing else holds it."""
    from . import meshio, world
    if not who:
        raise world.WorldError("say who you are first")
    entries = {x["id"]: x for x in world.load(cfg, gid)[0]}
    e = entries.get(eid)
    if e is None:
        raise world.WorldError(f"{eid} is not in the list")
    out = world.item_dir(cfg, gid, eid)
    pf = out / "up_proposal.json"
    st = world.read_state(cfg, gid, eid)
    if not pf.exists():
        raise world.WorldError(f"{eid} has no proposal yet: mend.propose_up first")
    prop = json.loads(pf.read_text(encoding="utf-8"))
    if prop.get("model") != st.get("model_raw"):
        raise world.WorldError(f"{eid}'s model changed since the proposal: propose again")
    raw = world.root_of(cfg) / st["model_raw"]
    up_glb = out / f"{eid}__up.glb"
    meshio.place(raw, up_glb, size=None, rotation=prop["rotation"], centre=False, floor=False)
    pic = world.root_of(cfg) / st["picture"] if st.get("picture") else None
    res = checks.run(up_glb, pic, e["kind"], e["tier"], cfg, out_picture=out / "checks.png", hangs=world.is_hanging(e))
    note = f"Sits level: which way is up was proposed by the forge ({prop['name']}: {'; '.join(prop['why'])}) and accepted by {who}."
    res["results"] = [{"check": "up_picked", "ok": True, "line": note}] + [r for r in res["results"] if r.get("check") != "level"]
    res["lines"] = [note] + [ln for ln in res["lines"] if not ln.startswith(checks.NAMES["level"])]
    res["ok"] = all(r["ok"] for r in res["results"])
    world._write(out / "checks.json", res)
    st.update(checks=res["lines"], check_results=res["results"], model_raw=world._rel(cfg, up_glb),
              up_picked={"by": who, "at": world._now(), "choice": prop["choice"], "proposed": True})
    st.setdefault("history", []).append({"at": world._now(), "state": f"up accepted ({prop['choice']})", "by": who})
    if not res["ok"]:
        st["why"] = [r["line"] for r in res["results"] if not r["ok"]]
        world.write_state(cfg, gid, eid, st)
        world._item_report(out, e, st)
        return {"ok": False, "message": f"Stood up {prop['name']}; something else still holds it back: " + " ".join(st["why"])}
    final = world.place_final(cfg, e, up_glb, out, env=env, blender_python=world.blender_python_of(cfg, blender_python))
    st.update(final, state="made", why=[])
    st["try"] = world.to_review(cfg, gid, e, st)
    world.write_state(cfg, gid, eid, st)
    world._item_report(out, e, st)
    return {"ok": True, "message": f"Stood up {prop['name']}; every check passes now — it's in Art → Review & approve."}
