"""A body made turned (BUILD 131 Part 1d): image-to-3D sometimes stands a person a quarter turn round — its front where
its side should be — or with its back to the front. Every body the forge keeps faces +z (the front), and a standing
person is wider at the shoulders than deep at the chest, and their toes and nose stick out in front. So which way a
body faces is read from its own shape, and a turned body is turned back by rule — the same body, not made again.

The rule, read from the body's surface (area-weighted points, y up):
  * across or along: the chest band (half to three quarters of its height) is wider one way than the other — the wide
    way is across the shoulders, the front is square to it;
  * which of the two ways: the feet stand forward of the shins (toes), and the head forward of the neck (the face);
    the feet decide, the head must not say the opposite.
Not sure (a coat as deep as it is wide, feet hidden in a robe, the head and feet disagreeing): left as it is and said.
"""
from __future__ import annotations

import json
import logging
import math
import shutil
from pathlib import Path

import numpy as np

log = logging.getLogger("forge.threed.body_turn")

WIDE = 1.35          # shoulders at least this many times wider than the chest is deep, to know across from along
TOES = 0.012         # feet forward of the shins by at least this share of the height, to know front from back

_TURN = {"+z": 0, "+x": -90, "-x": 90, "-z": 180}


def _surface(m: dict) -> np.ndarray:
    from .hold import _area_points
    return _area_points(m["P"], m["F"]) if len(m["F"]) else m["P"]


def facing(P: np.ndarray) -> dict:
    """Which way a standing body faces: {"front": "+z"|"-z"|"+x"|"-x"|None, "turn_deg", "sure", "why"}."""
    P = np.asarray(P, float)
    lo, hi = P.min(0), P.max(0)
    H = float(hi[1] - lo[1]) or 1.0
    y = (P[:, 1] - lo[1]) / H
    band = lambda a, b: P[(y >= a) & (y < b)]          # noqa: E731
    chest, feet, shin, head, neck = band(.5, .75), band(0, .05), band(.08, .2), band(.9, 1.01), band(.8, .88)
    if min(len(chest), len(feet), len(shin)) < 20:
        return {"front": None, "turn_deg": 0, "sure": 0.0, "why": "too few points to read"}
    wx, wz = float(np.ptp(chest[:, 0])), float(np.ptp(chest[:, 2]))
    across = "x" if wx >= wz else "z"                      # the shoulders lie along this axis
    ratio = max(wx, wz) / max(min(wx, wz), 1e-6)
    ax = 2 if across == "x" else 0                         # the front is along the other one
    name = "z" if ax == 2 else "x"
    toes = float(feet[:, ax].mean() - shin[:, ax].mean()) / H
    nose = float(head[:, ax].mean() - neck[:, ax].mean()) / H if len(head) > 10 and len(neck) > 10 else 0.0
    why = (f"chest {max(wx, wz) / H:.2f}×{min(wx, wz) / H:.2f} of its height (shoulders along {across}); "
           f"toes {toes:+.3f}, face {nose:+.3f} along {name}")
    if ratio < WIDE:
        return {"front": None, "turn_deg": 0, "sure": 0.0, "why": why + " — as deep as wide: not sure which way it faces"}
    if abs(toes) < TOES:
        return {"front": None, "turn_deg": 0, "sure": 0.0, "why": why + " — the feet do not show which way is front"}
    if nose * toes < 0 and abs(nose) > 0.01:
        return {"front": None, "turn_deg": 0, "sure": 0.0, "why": why + " — the feet and the face disagree"}
    front = ("+" if toes > 0 else "-") + name
    sure = round(min(1.0, (ratio - 1) / 1.5) * min(1.0, abs(toes) / 0.035) * (1.0 if nose * toes > 0 else 0.7), 2)
    return {"front": front, "turn_deg": _TURN[front], "sure": sure, "why": why}


def _rot_y(deg: float) -> np.ndarray:
    t = math.radians(deg)
    c, s = math.cos(t), math.sin(t)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def turn_glb(src, dst, deg: float) -> dict:
    """The body turned `deg` about the up axis, baked into its own points and normals (no node above it, so every later
    step — the skeleton included — reads it as it now stands)."""
    from .meshio import Glb
    g = Glb.load(src)
    nodes, meshes = g.j.get("nodes", []), g.j.get("meshes", [])
    if any("skin" in n for n in nodes):
        raise ValueError("a body with a skeleton already is turned before its skeleton, not after")
    R = _rot_y(deg)
    world = g.world_matrices()
    done = set()
    for i, n in enumerate(nodes):
        if "mesh" not in n or n["mesh"] in done:
            continue
        done.add(n["mesh"])
        A = world[i][:3, :3]
        L = np.linalg.solve(A, R @ A)                      # the same turn, in the node's own frame
        Ln = np.linalg.inv(L).T
        for prim in meshes[n["mesh"]].get("primitives", []):
            at = prim.get("attributes", {})
            if "POSITION" in at:
                p = np.asarray(g.accessor(at["POSITION"], raw=True), np.float64) @ L.T
                at["POSITION"] = g.add_accessor(p.astype(np.float32), "VEC3", 34962, minmax=True)
            if "NORMAL" in at:
                nn = np.asarray(g.accessor(at["NORMAL"], raw=True), np.float64) @ Ln.T
                nn /= np.maximum(np.linalg.norm(nn, axis=1, keepdims=True), 1e-12)
                at["NORMAL"] = g.add_accessor(nn.astype(np.float32), "VEC3", 34962)
            prim.pop("targets", None)
    g.save(dst)
    return {"turned_deg": deg}


def straighten(glb, keep_as_made: bool = True) -> dict | None:
    """Read which way the body faces; if it is turned and the rule is sure, turn it back in place (the body as made is
    kept beside it as __as_made.glb). Returns what was read and done, or None when nothing was read."""
    from .meshio import Glb
    glb = Path(glb)
    f = facing(_surface(Glb.load(glb).mesh()))
    f["turned"] = False
    if f["front"] and f["turn_deg"]:
        if keep_as_made:
            as_made = glb.with_name(glb.stem + "__as_made.glb")
            if not as_made.exists():
                shutil.copyfile(glb, as_made)
        tmp = glb.with_name(glb.stem + "__turning.glb")
        turn_glb(glb, tmp, f["turn_deg"])
        tmp.replace(glb)
        f["turned"] = True
        f["line"] = (f"Faces the front: it was made facing {f['front']} (turned {abs(f['turn_deg'])}°) — turned back by rule "
                     f"from its shoulders, feet and face; the same body, not made again.")
    return f


def turn_back(cfg, gid: str, eid: str, who: str) -> dict:
    """A body already sent back for facing the wrong way: its body as made is found (here or in a withdrawn try),
    turned back by rule, and the queue told to use it again — no new picture, no new body, only the skeleton and the
    checks again."""
    from . import world
    if not who:
        raise world.WorldError("say who you are first")
    root = world.root_of(cfg)
    out = world.item_dir(cfg, gid, eid)
    homes = [out] + sorted(out.parent.glob(f"{eid}__try*"), key=lambda p: p.stat().st_mtime, reverse=True)
    src = None
    for h in homes:
        for name in (f"{eid}__trellis2__as_made.glb", f"{eid}__trellis2.glb"):
            if (h / "models" / name).exists():
                src = h / "models" / name
                break
        if src:
            break
    if src is None:
        raise world.WorldError(f"{eid}: no body as made was found to turn")
    from .meshio import Glb
    f = facing(_surface(Glb.load(src).mesh()))
    if not f["front"]:
        return {"ok": False, "message": f"{eid}: not sure which way it faces ({f['why']}) — left for a person", "read": f}
    if not f["turn_deg"]:
        return {"ok": False, "message": f"{eid}: it already faces the front ({f['why']})", "read": f}
    (out / "models").mkdir(parents=True, exist_ok=True)
    (out / "pictures").mkdir(parents=True, exist_ok=True)
    dst = out / "models" / f"{eid}__trellis2__turned.glb"
    turn_glb(src, dst, f["turn_deg"])
    home = src.parent.parent
    for name in (f"{eid}.png", f"{eid}.json", f"{eid}.gate.json"):
        if (home / "pictures" / name).exists() and not (out / "pictures" / name).exists():
            shutil.copyfile(home / "pictures" / name, out / "pictures" / name)
    st = world.read_state(cfg, gid, eid)
    st.update(reuse_body=world._rel(cfg, dst), turned_back={"by": who, "at": world._now(), "from": world._rel(cfg, src),
                                                          "front_was": f["front"], "turn_deg": f["turn_deg"], "why": f["why"]})
    if st.get("state") not in ("wanted", "make again"):
        st["state"] = "wanted"
    st.setdefault("history", []).append({"at": world._now(), "state": f"turned back {f['turn_deg']}° by rule", "by": who})
    world.write_state(cfg, gid, eid, st)
    (out / "turned_back.json").write_text(json.dumps(f, indent=1), encoding="utf-8")
    return {"ok": True, "message": f"{eid}: made facing {f['front']} — turned back {f['turn_deg']}°; the queue uses this body "
                                   "again (skeleton and checks only)", "read": f, "model": world._rel(cfg, dst)}
