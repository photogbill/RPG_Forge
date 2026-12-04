"""The measure of an animal's moves (BUILD 102 part 2): read from the very .glb the game loads, with no Blender.

Feet: on the stands and eating no foot leaves the floor by more than 2% of the shoulder height or slides more than 2%;
on the walk and the run a planted foot slides less than 5% of a stride. Skin: no edge stretches past 1.6x its rest
length in more than 1% of the edges in any frame; no vertex bound to nothing. Shape: the outline of the bound body at
rest matches the body as it was made within 1%. And a strip of pictures (side and three-quarter).

    python -m forge.threed.animal_check <moves.glb> [--body <body.glb>] [--shoulder 0.55] [--strip out.png] [--json out.json]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from . import raster
from .skinned import Skinned

LIMITS = {"visible": 0.005, "stand_lift": 0.02, "stand_slide": 0.02, "gait_slide": 0.05, "stretch": 1.6, "stretch_share": 0.01,
          "outline": 0.01, "legs_move": 0.02, "plant": 0.03}
STANDS = ("stand", "stand_2", "head_low", "eat", "Idle", "Idle_2", "Idle_Headlow", "Idle_2_HeadLow", "Eating")
GAITS = ("walk", "run", "Walk", "Gallop")
FEET = ("FrontFoot.L", "FrontFoot.R", "BackFoot.L", "BackFoot.R")
TOES = {"FrontFoot": "FrontToe", "BackFoot": "BackToe"}
RATE = 30.0


def _feet_sets(s: Skinned, legs=FEET) -> dict:
    names = s.bone_names()
    dom = s.dominant()
    out = {}
    for f in legs:
        base, side = f.split(".")
        want = {names.index(n) for n in (f, TOES.get(base, "-") + "." + side) if n in names}
        idx = np.nonzero(np.isin(dom, list(want)))[0]
        out[f] = idx
    return out


def _foot_track(P_frames, idx, floor):
    low_y, xz = [], []
    for P in P_frames:
        q = P[idx]
        k = max(3, len(q) // 5)
        lo = q[np.argsort(q[:, 1])[:k]]
        low_y.append(float(np.percentile(q[:, 1], 5)) - floor)
        xz.append(lo[:, [0, 2]].mean(0))
    return np.array(low_y), np.array(xz)


def _against(base_clip: dict | None, key: str, floor_: float, slack: float = 1.25, plus: float = 0.01) -> float:
    """A limit for one number of one clip: the absolute limit, or - when the pack animal's own clip already goes past it
    (a cow that lifts a hoof in its idle on purpose, a walk that drags its feet) - what the pack's own clip does with a
    little slack. A fitted animal is never asked to be steadier than the motion it was given."""
    if not base_clip or base_clip.get(key) is None:
        return floor_
    return max(floor_, float(base_clip[key]) * slack + plus)


def measure(glb, body=None, shoulder: float | None = None, legs=FEET, limits=None, baseline: dict | None = None) -> dict:
    """baseline: the measure of the pack animal's own clips (animal_pack_baseline.py, then measure()), by clip name."""
    L = dict(LIMITS, **(limits or {}))
    bclips = (baseline or {}).get("clips") or {}
    s = Skinned.load(glb)
    bind = s.pose(None)
    floor = float(bind[:, 1].min())
    H = float(bind[:, 1].max() - floor)
    if shoulder is None:
        fit = Path(str(glb)[:-4] + ".fit.json")
        if fit.exists():
            shoulder = json.loads(fit.read_text(encoding="utf-8")).get("shoulder_m")
    h = float(shoulder or 0.75 * H)
    feet = _feet_sets(s, legs)
    res = {"file": str(glb), "shoulder_m": round(h, 4), "bones": s.bone_names(), "clips": {}, "faults": []}
    missing = [f for f, ix in feet.items() if len(ix) < 3]
    if missing:
        res["faults"].append(f"no skin follows the foot bones {', '.join(missing)}")
    unbound = int((s.W.sum(1) < 1e-6).sum())
    res["unbound"] = unbound
    if unbound:
        res["faults"].append(f"{unbound} vertices are bound to nothing")
    E = np.unique(np.sort(np.r_[s.F[:, [0, 1]], s.F[:, [1, 2]], s.F[:, [2, 0]]], axis=1), axis=0)
    L0 = np.linalg.norm(bind[E[:, 0]] - bind[E[:, 1]], axis=1)
    keep = L0 > 1e-7
    E, L0 = E[keep], L0[keep]
    # seams: two vertices at one place at rest (a texture seam the file split) that move apart open a crack
    q = np.round(bind / max(H, 1e-9) * 2e5).astype(np.int64)
    _, inv, cnt = np.unique(q, axis=0, return_inverse=True, return_counts=True)
    inv = inv.ravel()
    dup = np.nonzero(cnt[inv] > 1)[0]
    pairs = []
    if len(dup):
        order = dup[np.argsort(inv[dup], kind="stable")]
        g = inv[order]
        same = np.nonzero(g[1:] == g[:-1])[0]
        pairs = np.c_[order[same], order[same + 1]]
    res["seam_pairs"] = int(len(pairs))
    rest_low = {f: float(_foot_track([bind], ix, floor)[0][0]) for f, ix in feet.items() if len(ix) >= 3}
    res["feet_at_rest"] = {f: round(v / h, 4) for f, v in rest_low.items()}
    worst_stretch = (0.0, None, None)
    for clip, T in s.clips().items():
        n = max(2, int(round(T * RATE)) + 1)
        ts = np.linspace(0, T, n)
        frames = [s.pose(clip, t) for t in ts]
        c = {"seconds": round(T, 3)}
        share, raw = [], []
        for t, P in zip(ts, frames):
            L1 = np.linalg.norm(P[E[:, 0]] - P[E[:, 1]], axis=1)
            over = L1 / L0 > L["stretch"]
            raw.append(float(over.mean()))
            # what an eye can see: an edge that is both past 1.6x and longer by more than half a percent of the
            # shoulder height (an image-to-3D body's fur is full of slivers a tenth of a millimetre long)
            share.append(float((over & (L1 - L0 > L["visible"] * h)).mean()))
        if len(pairs):
            gap = max(float(np.linalg.norm(P[pairs[:, 0]] - P[pairs[:, 1]], axis=1).max()) for P in frames)
            opened = max(float((np.linalg.norm(P[pairs[:, 0]] - P[pairs[:, 1]], axis=1) > L["visible"] * h).mean()) for P in frames)
            c["seam_gap"] = round(gap / h, 4)
            c["seams_open"] = round(opened, 5)
            # an open seam is a crack: counted with the stretched edges
            share = [x + opened * len(pairs) / max(len(E), 1) for x in share]
        k = int(np.argmax(share))
        c["stretch_share"] = round(share[k], 5)
        c["stretch_share_raw"] = round(max(raw), 5)
        c["stretch_at"] = round(float(ts[k]), 3)
        if share[k] > worst_stretch[0]:
            worst_stretch = (share[k], clip, float(ts[k]))
        tracks = {f: _foot_track(frames, ix, floor) for f, ix in feet.items() if len(ix) >= 3}
        c["feet_extent"] = {f: round(float(np.ptp(xz, axis=0).max() + np.ptp(ly)) / h, 4) for f, (ly, xz) in tracks.items()}
        c["sinks"] = round(float(-min(min(ly.min() for ly, _ in tracks.values()), 0.0)) / h, 4) if tracks else 0.0
        b = bclips.get(clip)
        lim_stretch = _against(b, "stretch_share", L["stretch_share"], 1.5, 0.002)
        if clip in STANDS:
            c["kind"] = "stand"
            # a foot leaves the floor: measured from where that foot stands in the body as made (a cat made with one
            # paw a little raised keeps it raised; that is its shape, not the clip lifting it)
            c["lift"] = round(max(float(ly.max()) - rest_low.get(f, 0.0) for f, (ly, _) in tracks.items()) / h, 4) if tracks else None
            c["slide"] = round(max(float(np.linalg.norm(xz - xz[0], axis=1).max()) for _, xz in tracks.values()) / h, 4) if tracks else None
            c["limits"] = {"lift": round(_against(b, "lift", L["stand_lift"]), 4),
                           "slide": round(_against(b, "slide", L["stand_slide"]), 4), "stretch_share": round(lim_stretch, 4)}
            c["ok"] = bool(tracks) and c["lift"] <= c["limits"]["lift"] and c["slide"] <= c["limits"]["slide"] \
                and c["stretch_share"] <= lim_stretch and c["sinks"] <= L["stand_lift"]
        elif clip in GAITS:
            # a gait played in place: a foot is planted while the ground carries it back (it moves backwards), it
            # swings while it moves forwards. Planted, it should move back at the one ground speed every planted
            # foot shares, and stay on the floor.
            c["kind"] = "gait"
            dt = ts[1] - ts[0]
            back = {}
            vel = []
            for f, (ly, xz) in tracks.items():
                v = -np.gradient(xz[:, 1], dt)
                st = (v > 0.25 * max(v.max(), 1e-9)) & (ly < ly.min() + L["plant"] * h)
                back[f] = st
                vel += list(v[st])
            v = float(np.median(vel)) if vel else 0.0
            stride = abs(v) * T
            worst, lift = 0.0, 0.0
            for f, (ly, xz) in tracks.items():
                runs, cur = [], []
                for i, p in enumerate(back[f]):
                    if p:
                        cur.append(i)
                    elif cur:
                        runs.append(cur); cur = []
                if cur:
                    if runs and runs[0][0] == 0:
                        runs[0] = cur + runs[0]
                    else:
                        runs.append(cur)
                for run in runs:
                    if len(run) < 3:
                        continue
                    core = run[1:-1]                       # the moment of touching down and lifting off are not sliding
                    tt = np.arange(len(core)) * dt
                    z = xz[core, 1] + v * tt
                    x = xz[core, 0]
                    worst = max(worst, float(max(np.ptp(z), np.ptp(x))))
                    lift = max(lift, float(ly[core].max()))
            c["ground_speed_mps"] = round(abs(v), 4)
            c["stride_m"] = round(stride, 4)
            c["slide"] = round(worst / stride, 4) if stride > 1e-6 else None
            c["planted_lift"] = round(lift / h, 4)
            c["swing_lift"] = round(max(float(ly.max()) for ly, _ in tracks.values()) / h, 4) if tracks else None
            c["legs_moving"] = sum(1 for e in c["feet_extent"].values() if e > L["legs_move"])
            c["limits"] = {"slide": round(_against(b, "slide", L["gait_slide"], 1.0, 0.0), 4), "stretch_share": round(lim_stretch, 4)}
            c["ok"] = bool(tracks) and c["slide"] is not None and c["slide"] <= c["limits"]["slide"] \
                and c["stretch_share"] <= lim_stretch and c["legs_moving"] == len(tracks)
        else:
            c["kind"] = "once"
            c["legs_moving"] = sum(1 for e in c["feet_extent"].values() if e > L["legs_move"])
            c["limits"] = {"stretch_share": round(lim_stretch, 4)}
            c["ok"] = c["stretch_share"] <= lim_stretch
        if b is not None:
            c["pack_own"] = {k_: b.get(k_) for k_ in ("lift", "slide", "stretch_share", "ground_speed_mps") if b.get(k_) is not None}
        res["clips"][clip] = c
    res["worst_stretch"] = {"share": round(worst_stretch[0], 5), "clip": worst_stretch[1], "at": worst_stretch[2]}
    if body:
        res["outline"] = outline_change(body, bind, s.F)
    bad = [k for k, c in res["clips"].items() if not c["ok"]]
    if res.get("outline") is not None and res["outline"] > L["outline"]:
        res["faults"].append(f"the outline at rest moved {res['outline']*100:.1f}% from the body as made")
    res["clips_failing"] = bad
    res["ok"] = not res["faults"] and not bad
    return res


def outline_change(body, P_bound, F_bound) -> float:
    """Share of the outline (three views) that differs between the body as made and the bound body at rest."""
    from .meshio import Glb
    m = Glb.load(Path(body)).mesh()
    worst = 0.0
    for az, el in ((90, 0), (0, 0), (0, 89)):
        R = raster.view_matrix(az, el)
        allp = np.vstack([m["P"], P_bound])
        _, box = raster.project(allp, R, 400)
        a = raster.rasterize(raster.project(m["P"], R, 400, box=box)[0], m["F"], 400)[0]
        b = raster.rasterize(raster.project(P_bound, R, 400, box=box)[0], F_bound, 400)[0]
        worst = max(worst, float((a ^ b).sum()) / max(float(a.sum()), 1.0))
    return round(worst, 4)


STRIP = [("stand", 0.0), ("eat", 0.5), ("walk", 0.0), ("walk", 0.25), ("walk", 0.5), ("walk", 0.75),
         ("run", 0.0), ("run", 0.5), ("strike", 0.45), ("fall", 1.0)]


def strip(glb, out_png, frames=None, size=220, title: str = "", greybox: bool = False) -> Path:
    """Side and three-quarter pictures of the named moments, one column each, with the floor drawn."""
    from PIL import Image, ImageDraw
    s = Skinned.load(glb)
    clips = s.clips()
    tex = None
    try:
        mats = s.g.j.get("materials") or []
        if mats:
            tex = s.g.texture_image(mats[0], "baseColorTexture")
    except Exception:  # noqa: BLE001
        tex = None
    frames = [f for f in (frames or STRIP) if f[0] in clips]
    poses = [(c, u, s.pose(c, u * clips[c])) for c, u in frames]
    floor = float(s.pose(None)[:, 1].min())
    views = ((90, 8), (35, 18))
    W = Image.new("RGB", (size * len(poses), size * 2 + 40), (240, 240, 236))
    d = ImageDraw.Draw(W)
    for vi, (az, el) in enumerate(views):
        R = raster.view_matrix(az, el)
        allp = np.vstack([p for _, _, p in poses])
        _, box = raster.project(allp, R, size)
        for k, (c, u, P) in enumerate(poses):
            img = raster.render(P, s.F, az, el, size, uv=s.UV if tex is not None else None, tex=tex, box=box,
                                background=(240, 240, 236))
            im = Image.fromarray(img)
            # the floor line under the feet
            g = np.array([[P[:, 0].mean(), floor, P[:, 2].mean()]] * 2)
            sc, _ = raster.project(g, R, size, box=box)
            ImageDraw.Draw(im).line([(0, sc[0, 1]), (size, sc[0, 1])], fill=(150, 120, 90), width=1)
            W.paste(im, (k * size, 20 + vi * size))
    for k, (c, u, _) in enumerate(poses):
        d.text((k * size + 4, 4), f"{c} {u:.2f}", fill=(30, 30, 30))
    d.text((4, size * 2 + 24), (title + ("   greybox - stand-in art" if greybox else "")).strip(), fill=(30, 30, 30))
    out_png = Path(out_png)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    W.save(out_png)
    return out_png


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    glb = a[0]
    opt = {a[i]: a[i + 1] for i in range(1, len(a) - 1, 2)}
    base = json.loads(Path(opt["--baseline"]).read_text(encoding="utf-8")) if "--baseline" in opt else None
    r = measure(glb, body=opt.get("--body"), shoulder=float(opt["--shoulder"]) if "--shoulder" in opt else None, baseline=base)
    if "--strip" in opt:
        strip(glb, opt["--strip"], title=Path(glb).stem)
    txt = json.dumps(r, indent=1)
    if "--json" in opt:
        Path(opt["--json"]).write_text(txt, encoding="utf-8")
    print(json.dumps({k: r[k] for k in ("ok", "faults", "clips_failing", "worst_stretch")}))
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
