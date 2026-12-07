"""Where a hand prop is held and which way it points (BUILD 131 Part 1c). Hand props lie as their picture lay; before a
fighter can hold one, its report needs a grip point and a pointing direction. Measured from the model's own shape:

  points    the long axis (the first principal axis of its surface), towards the business end: a gun's muzzle is its
            thinner end; a tool's head (a hammer's, an axe's, a blade) its bulkier end
  grip      a gun: the part that sticks out furthest below the barrel in the rear half (the pistol grip); a tool: a
            quarter of the way in from the thin end of its handle
  up        the side the grip hangs from, turned up (a gun's sights side)

`measure(glb, words)` -> {"kind": gun | tool, "grip": [x, y, z], "points": [x, y, z], "up": [x, y, z], "length_m", "sure"};
`write(cfg, gid, eid)` puts it in the thing's state and beside its model (<model>.hold.json). In the model's own metres
and axes, as delivered. "sure" is low when the shape gives no clear answer — a person glances at it. Nothing here names a game.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np

GUN = re.compile(r"\b(gun|guns|rifle|pistol|revolver|shotgun|carbine|smg|submachine|launcher|musket|muzzleloader|sks|ar-?1[05]|"
                 r"m1[46]|1911|handgun|sidearm|crossbow)\b", re.I)          # not "bow": a violin has one
LONG = 2.0                                       # a hand prop longer than this is not at its real size


def _area_points(P: np.ndarray, F: np.ndarray, n: int = 6000) -> np.ndarray:
    """Points spread over the surface by area (so a dense handle mesh doesn't outweigh a plain barrel)."""
    tri = P[F]
    a = 0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    if a.sum() <= 0:
        return P
    rng = np.random.default_rng(0)
    idx = rng.choice(len(F), size=n, p=a / a.sum())
    u, v = rng.random(n), rng.random(n)
    flip = u + v > 1
    u[flip], v[flip] = 1 - u[flip], 1 - v[flip]
    t = tri[idx]
    return t[:, 0] + u[:, None] * (t[:, 1] - t[:, 0]) + v[:, None] * (t[:, 2] - t[:, 0])


def measure_points(Q: np.ndarray, gun: bool) -> dict:
    c = Q.mean(0)
    X = Q - c
    w, V = np.linalg.eigh(np.cov(X.T))
    a1, a2 = V[:, 2], V[:, 1]                    # the long axis; the next (the depth of a gun: grip and sights)
    s, t = X @ a1, X @ a2
    lo, hi = s.min(), s.max()
    L = float(hi - lo) or 1.0
    bins = np.clip(((s - lo) / L * 10).astype(int), 0, 9)
    spread = np.array([np.ptp(np.r_[t[bins == k], 0.0]) if (bins == k).any() else 0.0 for k in range(10)])
    thin_end_first = spread[:3].mean() < spread[-3:].mean()      # True: the low end of the axis is the thin one
    if gun:
        # the muzzle is the thin end; the grip is the biggest drop on one side of the barrel in the back half
        muzzle_dir = -a1 if thin_end_first else a1
        rear = range(5, 10) if thin_end_first else range(0, 5)
        below = np.array([np.r_[t[bins == k], 0.0].min() for k in range(10)])
        above = np.array([np.r_[t[bins == k], 0.0].max() for k in range(10)])
        side = -1.0 if abs(below[list(rear)].min()) >= abs(above[list(rear)].max()) else 1.0
        drop = (-below if side < 0 else above)
        rear = list(rear)
        butt = rear[-2:] if thin_end_first else rear[:2]          # the two bins at the very back: the stock
        k = max(rear, key=lambda i: drop[i])
        if k in butt:
            # the biggest drop is the stock itself: no pistol grip (a shotgun, a crossbow) — the hand is at the trigger,
            # a third of the way in from the butt
            grip_s = (hi - L / 3) if thin_end_first else (lo + L / 3)
            grip_t = 0.0
        else:
            # the rearmost big drop that is not the stock: the pistol grip, behind the magazine
            big = [i for i in rear if i not in butt and drop[i] >= 0.7 * drop[k]]
            k = max(big) if thin_end_first else min(big)
            grip_s = lo + (k + 0.5) * L / 10
            grip_t = 0.6 * (below[k] if side < 0 else above[k])
        up = -side * a2
        sure = float(min(1.0, (drop[k] - np.median(drop)) / (np.ptp(t) or 1.0) * 3))
        points = muzzle_dir
    else:
        # the head is the bulky end; the grip a quarter in from the thin end
        points = a1 if thin_end_first else -a1
        grip_s = lo + 0.25 * L if thin_end_first else hi - 0.25 * L
        grip_t, up = 0.0, a2
        sure = float(min(1.0, abs(spread[:3].mean() - spread[-3:].mean()) / (spread.max() or 1.0) * 2))
    grip = c + grip_s * a1 + grip_t * a2
    return {"kind": "gun" if gun else "tool", "grip": [round(float(x), 4) for x in grip],
            "points": [round(float(x), 4) for x in points], "up": [round(float(x), 4) for x in up],
            "length_m": round(L, 3), "sure": round(max(0.0, sure), 2)}


def measure(glb, words: str = "") -> dict:
    from .meshio import Glb
    m = Glb.load(glb).mesh()
    Q = _area_points(m["P"], m["F"]) if len(m["F"]) else m["P"]
    h = measure_points(Q, bool(GUN.search(words or "")) or bool(GUN.search(Path(glb).stem.replace("_", " "))))
    if h["length_m"] > LONG:
        h["size_warning"] = f"{h['length_m']} m long: not at a hand prop's real size — size it before a fighter holds it"
    return h


def picture(glb, h: dict, out, size: int = 360):
    """The prop seen across its long axis, the grip circled in red and the direction it points drawn in blue — what a
    person glances at before trusting the numbers."""
    import numpy as np
    from PIL import Image, ImageDraw
    from . import raster
    from .meshio import Glb
    g = Glb.load(glb)
    m = g.mesh()
    P = m["P"]
    c = P.mean(0)
    a1 = np.asarray(h["points"], float)
    up = np.asarray(h["up"], float)
    a3 = np.cross(a1, up)
    R = np.vstack([a1, up, a3])                  # long axis to the right, its up up, looked at from the side
    Q = (P - c) @ R.T
    gp = (np.asarray(h["grip"], float) - c) @ R.T
    tip = gp + np.array([h["length_m"] * 0.35, 0, 0])
    mats = m["materials"] or []
    tex = g.texture_image(mats[0], "baseColorTexture") if mats else None
    img = raster.render(Q, m["F"], 0.0, 0.0, size, uv=m["UV"], tex=tex)
    scr, _ = raster.project(np.vstack([Q, gp[None], tip[None]]), raster.view_matrix(0.0, 0.0), size)
    im = Image.fromarray(img)
    d = ImageDraw.Draw(im)
    (gx, gy), (tx, ty) = scr[-2][:2], scr[-1][:2]
    d.line([gx, gy, tx, ty], fill=(0, 150, 255), width=4)
    d.ellipse([gx - 8, gy - 8, gx + 8, gy + 8], outline=(230, 0, 0), width=3)
    d.text((5, 5), f"{h['kind']}: grip (red), points (blue) · sure {h['sure']}", fill=(0, 0, 0))
    im.save(out)
    return out


def write(cfg, gid: str, eid: str) -> dict:
    from . import world
    entries = {e["id"]: e for e in world.load(cfg, gid)[0]}
    e, st = entries.get(eid), world.read_state(cfg, gid, eid)
    if e is None or not st.get("model"):
        raise world.WorldError(f"{eid}: no model yet")
    glb = world.root_of(cfg) / st["model"]
    if isinstance(e.get("hold"), dict) and e["hold"].get("grip"):
        h = {**e["hold"], "by": "the entry"}             # the entry's own word wins
    else:
        h = measure(glb, f"{e.get('words') or ''} {eid}")
        h["note"] = ("grip and pointing direction in the model's own metres and axes, as delivered"
                     + ("; not sure of the shape — glance at hold.png" if h["sure"] < 0.4 else ""))
        try:
            h["picture"] = world._rel(cfg, picture(glb, h, world.item_dir(cfg, gid, eid) / "hold.png"))
        except Exception as ex:  # noqa: BLE001
            h["picture_error"] = str(ex)
    glb.with_suffix(".hold.json").write_text(json.dumps(h, indent=1), encoding="utf-8")
    st["hold"] = h
    world.write_state(cfg, gid, eid, st)
    return h


def write_many(cfg, gid: str, ids: list[str] | None = None) -> dict:
    """Every hand prop with a model (or these): its hold record and hold.png. The world list is read once."""
    from . import world
    entries = {e["id"]: e for e in world.load(cfg, gid)[0]}
    want = ids or [i for i, e in entries.items() if e.get("tier") == "hand_prop"]
    done, left = [], []
    for eid in want:
        e, st = entries.get(eid), world.read_state(cfg, gid, eid)
        if e is None or not st.get("model") or not (world.root_of(cfg) / st["model"]).exists():
            left.append(eid)
            continue
        glb = world.root_of(cfg) / st["model"]
        if isinstance(e.get("hold"), dict) and e["hold"].get("grip"):
            hh = {**e["hold"], "by": "the entry"}
        else:
            hh = measure(glb, f"{e.get('words') or ''} {eid}")
            try:
                hh["picture"] = world._rel(cfg, picture(glb, hh, world.item_dir(cfg, gid, eid) / "hold.png"))
            except Exception as ex:  # noqa: BLE001
                hh["picture_error"] = str(ex)
        glb.with_suffix(".hold.json").write_text(json.dumps(hh, indent=1), encoding="utf-8")
        st["hold"] = hh
        world.write_state(cfg, gid, eid, st)
        done.append({"id": eid, "kind": hh.get("kind"), "sure": hh.get("sure"), "size_warning": hh.get("size_warning")})
    return {"done": done, "left": left}
