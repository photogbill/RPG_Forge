"""BUILD 99 part 1 — crowns with a shape, leaves of a kind, trunks of a species, and the seasons.

Pure numpy (and Pillow for the sprig paintings, imported only when a sprig is painted), so the forge's own tests can grow
the wood without Blender, and the forge (whose Python has Pillow) paints the cards before Blender is started. The grower
(grow_tree.py) imports this file from beside itself.

William, 2026-11-21 01:11: "Dawn Redwoods, Redwoods, Apple Trees, Plum Trees, Cherry Trees, etc." — and 2026-11-22, the
night's measure: the grown trees all came out "the same rounded broadleaf mass of leaf cards on a short trunk". The grower
knew one crown, an ellipsoid of leaf masses. A sheet may now say `crown_shape`:

  ellipsoid        today's crown, grown exactly as before (the grower's own code, not this file)
  cone             excurrent: one leader to the top, limbs all the way up, widest at the base (dawn redwood, redwood,
                   red cedar, holly, arborvitae, a young sweetgum)
  tiers            level whorls of limbs with air between them (white pine, an old loblolly)
  columnar         narrow and upright (Bradford pear, Italian cypress)
  vase             limbs rising from a short trunk, widening to the top (crepe myrtle, elm)
  round_spreading  wider than tall, low limbs reaching out (apple, plum, Yoshino cherry, dogwood, redbud, live oak)
  weeping          a dome whose twigs hang in curtains (weeping willow, weeping cherry)
  multi_stem       several trunks from the ground (river birch, crepe myrtle)

The free room (the space-colonisation attractors) is sampled inside that shape's envelope, so the wood follows it.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np

SHAPES = ("ellipsoid", "cone", "tiers", "columnar", "vase", "round_spreading", "weeping", "multi_stem")
SEASONS = ("spring", "summer", "autumn", "winter")

# What a shape does with the sheet's numbers when the sheet does not say (every one can be set on the sheet)
SHAPE_DEFAULTS = {
    "cone":            {"excurrent": True,  "up_pull": 0.03, "level": 0.0, "air": 0.25, "limb_len": 0.8,
                        "foliage": "plumes", "plume_width": 0.75, "plume_flat": 0.6},
    "tiers":           {"excurrent": True,  "up_pull": 0.0,  "level": 0.70, "air": 0.15, "limb_len": 0.75,
                        "foliage": "plumes", "plume_width": 1.15, "plume_flat": 0.36},
    "columnar":        {"excurrent": True,  "up_pull": 0.08, "level": 0.0, "air": 0.35, "limb_len": 0.6},
    "vase":            {"excurrent": False, "up_pull": 0.06, "level": 0.0, "air": 0.45, "limb_len": 0.7},
    "round_spreading": {"excurrent": False, "up_pull": 0.03, "level": 0.25, "air": 0.45, "limb_len": 0.75},
    "weeping":         {"excurrent": False, "up_pull": 0.02, "level": 0.0, "air": 0.35, "limb_len": 0.7},
    "multi_stem":      {"excurrent": False, "up_pull": 0.05, "level": 0.0, "air": 0.45, "limb_len": 0.65},
}


def shape_of(sp: dict) -> str:
    s = str(sp.get("crown_shape") or "ellipsoid")
    if s not in SHAPES:
        raise ValueError(f"crown_shape is one of {', '.join(SHAPES)} (not {s!r})")
    return s


def knob(sp: dict, name: str):
    """A shape's setting: the sheet's own number if it gives one, else the shape's default."""
    v = sp.get(name)
    if v is None or v == "":
        v = SHAPE_DEFAULTS.get(shape_of(sp), {}).get(name)
    return v


# ------------------------------------------------------------------------------------------------ the envelopes
def whorl_heights(sp: dict) -> np.ndarray:
    """Heights of a tiered tree's whorls, floor to near the top, `whorl_gap` apart (or `whorls` of them)."""
    floor, top = float(sp["crown_floor"]), float(sp["height"])
    n = int(sp.get("whorls") or 0)
    gap = float(sp.get("whorl_gap") or 0)
    span = max(top - floor - 0.6, 0.5)
    if n <= 0:
        n = max(2, int(span / gap) + 1) if gap > 0 else 5
    if gap <= 0:
        gap = span / max(n - 1, 1)
    return floor + gap * np.arange(n)


def whorl_jitter(k: int) -> float:
    """A whorl is never quite the size of the one above it: a fixed, uneven step (the same tree every time it is asked)."""
    return 1.0 + 0.16 * math.sin(k * 2.39 + 1.3) + 0.06 * math.sin(k * 5.1)


def radius_at(sp: dict, z) -> np.ndarray:
    """The crown's sideways reach at height z (metres), 0 outside it — the outline every shape is grown inside."""
    z = np.asarray(z, dtype=float)
    shape = shape_of(sp)
    R = float(sp["crown_radius"])
    floor, top = float(sp["crown_floor"]), float(sp["height"])
    t = (z - floor) / max(top - floor, 1e-6)
    inside = (t >= 0) & (t <= 1)
    tc = np.clip(t, 0, 1)
    if shape == "ellipsoid":
        c, hh = float(sp["crown_centre_z"]), float(sp["crown_half_height"])
        u = np.clip((z - c) / max(hh, 1e-6), -1, 1)
        r = R * np.sqrt(np.clip(1 - u * u, 0, 1))
        return np.where(np.abs((z - c) / max(hh, 1e-6)) <= 1, r, 0.0)
    if shape == "cone":
        base = np.clip((tc + 0.04) / 0.16, 0, 1) ** 0.5            # a rounded skirt, not a knife edge at the floor
        r = R * (1 - tc) ** float(sp.get("cone_power") or 0.9) * base
    elif shape == "tiers":
        hs = whorl_heights(sp)
        gap = float(hs[1] - hs[0]) if len(hs) > 1 else 1.0
        thick = float(sp.get("whorl_thickness") or 0.38 * gap)
        r = np.zeros_like(tc)
        for k, hk in enumerate(hs):
            f = (hk - floor) / max(top - floor, 1e-6)
            rk = R * (1 - 0.62 * f) * whorl_jitter(k)
            dz = np.abs(z - hk)
            # a whorl is a flat plate, a little thicker near the trunk, with air above and below it
            prof = np.clip(1 - (dz / (thick * 0.5)) ** 2, 0, 1)
            r = np.maximum(r, rk * np.sqrt(prof))
        tip = np.clip((top - z) / max(gap * 1.2, 1e-6), 0, 1) * R * 0.18     # the leader's small top tuft
        r = np.maximum(r, np.where(z > hs[-1], tip, 0.0))
    elif shape == "columnar":
        r = R * np.sin(math.pi * tc) ** 0.32
    elif shape == "vase":
        r = R * (0.22 + 0.78 * tc ** 0.7) * np.sqrt(np.clip(1 - np.clip((tc - 0.74) / 0.26, 0, 1) ** 2, 0, 1))
    elif shape in ("round_spreading", "weeping", "multi_stem"):
        p = 2.6 if shape == "round_spreading" else 2.2
        r = R * np.clip(1 - np.abs(2 * tc - 1) ** p, 0, 1) ** (1 / p)
    else:
        r = np.zeros_like(tc)
    return np.where(inside, r, 0.0)


def inside(sp: dict, pts: np.ndarray, slack: float = 1.0) -> np.ndarray:
    """Which points lie inside the crown's outline (slack > 1 widens it)."""
    pts = np.atleast_2d(pts)
    d = np.hypot(pts[:, 0], pts[:, 1])
    return d <= radius_at(sp, pts[:, 2]) * slack + 1e-9


def _candidates(sp: dict, rng: np.random.Generator, n: int) -> np.ndarray:
    R = float(sp["crown_radius"])
    floor, top = float(sp["crown_floor"]), float(sp["height"])
    out = []
    got = 0
    for _ in range(40):
        c = np.column_stack([rng.uniform(-R, R, n), rng.uniform(-R, R, n), rng.uniform(floor, top, n)])
        c = c[inside(sp, c)]
        out.append(c)
        got += len(c)
        if got >= n:
            break
    c = np.vstack(out) if out else np.zeros((0, 3))
    return c[:n]


def leaf_masses(sp: dict, rng: np.random.Generator) -> list[tuple[np.ndarray, float]]:
    """The crown's masses of leaf for a shaped crown: centres in the outer part of the outline, each as big as the crown
    is there (a cone's masses shrink toward the tip), kept apart so air shows between them."""
    shape = shape_of(sp)
    R = float(sp["crown_radius"])
    lo, hi = (float(x) for x in sp["mass_radius"])
    n = int(sp["masses"])
    out: list[tuple[np.ndarray, float]] = []
    if shape == "tiers":
        hs = whorl_heights(sp)
        floor, top = float(sp["crown_floor"]), float(sp["height"])
        per = max(3, int(math.ceil(n / len(hs))))
        for hk in hs:
            rk = R * (1 - 0.62 * (hk - floor) / max(top - floor, 1e-6)) * whorl_jitter(int(round((hk - hs[0]) / max(hs[1] - hs[0], 1e-6))) if len(hs) > 1 else 0)
            a0 = rng.uniform(0, math.tau)
            for j in range(per):
                a = a0 + math.tau * j / per + rng.normal(0, 0.15)
                rr = rk * rng.uniform(0.45, 0.72)
                out.append((np.array([math.cos(a) * rr, math.sin(a) * rr, hk + rng.normal(0, 0.08)]),
                            float(np.clip(rk * 0.42, lo * 0.6, hi))))
        return out
    cand = _candidates(sp, rng, 4000)
    if len(cand) == 0:
        return [(np.array([0.0, 0.0, float(sp["crown_centre_z"])]), hi)]
    rz = radius_at(sp, cand[:, 2])
    outer = np.hypot(cand[:, 0], cand[:, 1]) / np.maximum(rz, 1e-6)
    cand = cand[outer > 0.42]
    rz = radius_at(sp, cand[:, 2])
    for p, r_here in zip(cand, rz):
        if len(out) >= n:
            break
        mr = float(np.clip(rng.uniform(lo, hi) * (0.45 + 0.55 * r_here / max(R, 1e-6)), lo * 0.45, hi))
        if all(np.linalg.norm(p - q) > 0.72 * (mr + qr) for q, qr in out):
            out.append((p, mr))
    # the top: a leader's tip is always in leaf
    top_z = float(sp["height"]) - 0.6 * lo
    out.append((np.array([0.0, 0.0, top_z]), lo * 0.7))
    return out


def attractors(sp: dict, rng: np.random.Generator, masses) -> np.ndarray:
    """Free room inside the outline: more of it toward the outside, where leaves live, and (by `air`) thinned between the
    masses of leaf so the crown is not one solid lump."""
    n = int(sp["attractors"])
    c = _candidates(sp, rng, int(n * 1.8))
    if len(c) == 0:
        return c
    rz = radius_at(sp, c[:, 2])
    outer = np.hypot(c[:, 0], c[:, 1]) / np.maximum(rz, 1e-6)
    keep = rng.uniform(0, 1, len(c)) < 0.30 + 0.70 * np.clip(outer, 0, 1) ** 1.4
    c = c[keep]
    if masses:
        cen = np.array([m[0] for m in masses]); size = np.array([m[1] for m in masses])
        near = np.min(np.linalg.norm(c[:, None, :] - cen[None, :, :], axis=2) / size[None, :], axis=1)
        air = float(knob(sp, "air") or 0.0)
        c = c[(near < 1.15) | (rng.uniform(0, 1, len(c)) > air)]
    return c[:n]


# ------------------------------------------------------------------------------------------------ the scaffold
def _unit(v):
    v = np.asarray(v, dtype=float)
    return v / max(float(np.linalg.norm(v)), 1e-9)


def scaffold(sp: dict, rng: np.random.Generator):
    """The trunk(s), the leader and the heavy limbs for a shaped crown. Returns (pos list, parent list, limb runs) — limb
    runs are lists of node indices, one per primary limb (the tests measure how level a tier's limbs are)."""
    shape = shape_of(sp)
    D = float(sp["step"])
    floor, top = float(sp["crown_floor"]), float(sp["height"])
    pos: list[np.ndarray] = [np.zeros(3)]
    par: list[int] = [-1]
    limbs_out: list[list[int]] = []

    def go(start: int, d, steps: int, bend=(0.0, 0.0, 0.0), wander: float = 0.05, level: float = 0.0) -> list[int]:
        cur, run = start, []
        d = _unit(d)
        for _ in range(steps):
            d = d + np.asarray(bend) + rng.normal(0, wander, 3)
            if level:
                d[2] *= (1 - level)
            d = _unit(d)
            pos.append(pos[cur] + d * D); par.append(cur); cur = len(pos) - 1
            run.append(cur)
        return run

    lean = rng.normal(0, 0.03, 2)
    excurrent = bool(knob(sp, "excurrent"))
    stems = 1 if excurrent else int(sp.get("stems") or (3 if shape == "multi_stem" else 1))
    stem_tops: list[int] = []
    leader_top = top * 0.97 if excurrent else float(sp["fork_height"])
    for s in range(stems):
        if stems > 1:
            az = math.tau * s / stems + rng.normal(0, 0.3)
            tilt = math.radians(rng.uniform(*(sp.get("stem_lean") or (8, 22))))
            d = np.array([math.cos(az) * math.sin(tilt), math.sin(az) * math.sin(tilt), math.cos(tilt)])
            reach = float(sp["fork_height"]) + (top - float(sp["fork_height"])) * rng.uniform(0.35, 0.55)
        else:
            d = np.array([lean[0], lean[1], 1.0])
            reach = leader_top
        cur = 0
        z = 0.0
        aim = _unit(d)                                      # a trunk wanders a little but keeps its line (no drift)
        while z < reach:
            d = _unit(d + rng.normal(0, 0.012, 3) + (aim - _unit(d)) * 0.18)
            pos.append(pos[cur] + d * D); par.append(cur); cur = len(pos) - 1
            z = pos[cur][2]
        stem_tops.append(cur)

    def node_near(z_want: float, among: list[int]) -> int:
        return min(among, key=lambda i: abs(pos[i][2] - z_want))

    trunk_nodes = list(range(1, len(pos)))
    n = int(sp["limbs"])
    tilt_lo, tilt_hi = (float(x) for x in sp["limb_tilt"])
    limb_len = float(knob(sp, "limb_len"))
    golden = math.radians(137.5)
    az0 = rng.uniform(0, math.tau)
    if shape == "tiers":
        per = int(sp.get("limbs_per_whorl") or 5)
        for k, hk in enumerate(whorl_heights(sp)):
            base = node_near(float(hk), trunk_nodes)
            rk = float(radius_at(sp, np.array([pos[base][2]]))[0]) or float(sp["crown_radius"]) * 0.3
            a0 = rng.uniform(0, math.tau)
            for j in range(per):
                if per > 3 and rng.uniform() < 0.15:
                    continue                                      # a limb lost long ago: the whorl has a gap
                az = a0 + math.tau * j / per + rng.normal(0, 0.18)
                tilt = math.radians(rng.uniform(86, 93))          # level; a white pine's limbs leave the trunk flat
                d = np.array([math.cos(az) * math.sin(tilt), math.sin(az) * math.sin(tilt), math.cos(tilt)])
                steps = max(2, int(rk * limb_len * rng.uniform(0.7, 1.15) / D))
                limbs_out.append(go(base, d, steps, bend=(0, 0, 0.012), wander=0.04, level=float(knob(sp, "level"))))
    elif excurrent:
        for k in range(n):
            f = (k + 0.5) / n
            zk = floor + (top * 0.92 - floor) * f
            base = node_near(zk, trunk_nodes)
            rk = float(radius_at(sp, np.array([zk]))[0])
            az = az0 + golden * k + rng.normal(0, 0.12)
            tilt = math.radians(rng.uniform(tilt_lo, tilt_hi))
            d = np.array([math.cos(az) * math.sin(tilt), math.sin(az) * math.sin(tilt), math.cos(tilt)])
            steps = max(2, int(rk * limb_len / D))
            limbs_out.append(go(base, d, steps, bend=(0, 0, 0.02), wander=0.05))
    else:
        tops = stem_tops
        for k in range(n):
            st = tops[k % len(tops)]
            start = max(st - int(rng.integers(0, 3)), 1)
            az = az0 + math.tau * k / n + rng.normal(0, 0.22)
            if len(tops) > 1:                                    # a stem's limbs lean away from the clump's middle
                out = pos[st][:2]
                az = math.atan2(out[1], out[0]) + rng.normal(0, 0.9)
            tilt = math.radians(rng.uniform(tilt_lo, tilt_hi))
            d = np.array([math.cos(az) * math.sin(tilt), math.sin(az) * math.sin(tilt), math.cos(tilt)])
            reach = float(sp["crown_radius"]) * limb_len
            steps = max(3, int(reach / D))
            bend = (0, 0, 0.07) if shape != "vase" else (0, 0, 0.03)
            limbs_out.append(go(start, d, steps, bend=bend, wander=0.06))
        if shape in ("columnar", "vase", "round_spreading", "weeping"):
            go(tops[0], (0, 0, 1), 5, wander=0.08)               # one leader carrying on upward
    return pos, par, limbs_out


def colonise(sp: dict, rng: np.random.Generator, pos, par, att: np.ndarray, nearest):
    """Space colonisation from the scaffold toward the free room (the grower's own rule, with the shape's pull)."""
    D = float(sp["step"])
    up = float(knob(sp, "up_pull") or 0.0)
    level = float(knob(sp, "level") or 0.0)
    nodes = np.array(pos)
    par = list(par)
    children = np.zeros(len(nodes), dtype=int)
    for i in par:
        if i >= 0:
            children[i] += 1
    for _ in range(400):
        if len(att) == 0:
            break
        dist, idx = nearest(nodes, att)
        keep = dist > sp["close"]
        att, dist, idx = att[keep], dist[keep], idx[keep]
        seen = dist < sp["reach"]
        if not seen.any():
            break
        dirs = att[seen] - nodes[idx[seen]]
        dirs /= np.linalg.norm(dirs, axis=1)[:, None]
        acc = np.zeros_like(nodes)
        np.add.at(acc, idx[seen], dirs)
        growing = np.unique(idx[seen])
        growing = growing[children[growing] < 3]
        if len(growing) == 0:
            break
        nd = acc[growing]
        nd /= np.maximum(np.linalg.norm(nd, axis=1)[:, None], 1e-9)
        nd += np.array([0, 0, up]) + rng.normal(0, 0.10, nd.shape)
        if level:
            nd[:, 2] *= (1 - level)
        nd /= np.maximum(np.linalg.norm(nd, axis=1)[:, None], 1e-9)
        new = nodes[growing] + nd * D
        far = nearest(nodes, new)[0] > 0.55 * D
        if not far.any():
            break
        new, growing = new[far], growing[far]
        children[growing] += 1
        par.extend(int(g) for g in growing)
        nodes = np.vstack([nodes, new])
        children = np.concatenate([children, np.zeros(len(new), dtype=int)])
    return nodes, np.array(par)


def weep(sp: dict, rng: np.random.Generator, nodes: np.ndarray, par: np.ndarray):
    """A weeping crown: from every twig end a strand hangs, drifting a little outward as it falls."""
    L = float(sp.get("weep") or 0.0)
    if L <= 0:
        return nodes, par
    D = float(sp["step"])
    kids = np.zeros(len(nodes), dtype=int)
    for i in par:
        if i >= 0:
            kids[i] += 1
    tips = np.where((kids == 0) & (nodes[:, 2] > float(sp["crown_floor"]) + 0.5))[0]
    new, newpar = [], []
    n0 = len(nodes)
    for t in tips:
        p = nodes[t].copy()
        out = _unit(np.array([p[0], p[1], 0.0]) + rng.normal(0, 0.2, 3) * np.array([1, 1, 0]))
        cur = int(t)
        steps = int(rng.uniform(0.45, 1.0) * L / D)
        for k in range(steps):
            d = _unit(np.array([out[0] * 0.22, out[1] * 0.22, -1.0]) + rng.normal(0, 0.06, 3))
            p = p + d * D
            if p[2] < 0.4:
                break
            new.append(p.copy()); newpar.append(cur)
            cur = n0 + len(new) - 1
    if not new:
        return nodes, par
    return np.vstack([nodes, np.array(new)]), np.concatenate([par, np.array(newpar, dtype=int)])


def limb_plumes(sp: dict, rng: np.random.Generator, pos, limbs) -> tuple[list, np.ndarray]:
    """A tiered crown's foliage follows its limbs: each level limb carries a flattened plume on its outer part, wider
    toward the tip — so the tiers are made of separate plumes with sky between them, not stacked plates. Returns
    (masses, attractors)."""
    P = np.array(pos)
    n_att = int(sp["attractors"])
    width = float(knob(sp, "plume_width") or 1.15)
    flat = float(knob(sp, "plume_flat") or 0.36)
    lo, hi = (float(x) for x in sp["mass_radius"])
    masses, chunks = [], []
    per = max(40, n_att // max(len(limbs), 1))
    R = float(sp["crown_radius"])
    for run in limbs:
        if len(run) < 2:
            continue
        a, b = P[run[0]], P[run[-1]]
        L = float(np.linalg.norm(b - a))
        if L < 1e-6:
            continue
        u = (b - a) / L
        scale = 0.2 + 0.8 * min(1.0, L / max(R * 0.7, 1e-6))   # a short limb near a cone's tip carries a small plume
        t = rng.uniform(0.35, 1.08, per)
        c = a[None, :] + u[None, :] * (t * L)[:, None]
        rho = width * scale * (0.45 + 0.55 * np.clip(t, 0, 1))
        v = rng.normal(size=(per, 3)); v /= np.linalg.norm(v, axis=1)[:, None]
        rr = rng.uniform(0, 1, per) ** (1 / 2.4)
        off = v * rr[:, None] * np.column_stack([rho, rho, rho * flat])
        off[:, 2] += rho * flat * 0.25                       # a plume sits a little above its limb
        chunks.append(c + off)
        for tt in (0.62, 0.98):
            masses.append((a + u * tt * L + np.array([0, 0, width * scale * flat * 0.25]),
                           float(np.clip(width * scale * (0.45 + 0.55 * tt), lo * 0.6, hi))))
    top = float(sp["height"])
    sig, deep = min(0.35, 0.22 * R), min(1.6, 0.14 * top)        # the leader's tip, as big as the tree allows
    tuft = np.column_stack([rng.normal(0, sig, 200), rng.normal(0, sig, 200), top - rng.uniform(0, deep, 200)])
    chunks.append(tuft)
    masses.append((np.array([0.0, 0.0, top - deep * 0.45]), min(lo * 0.8, sig * 2.2)))
    att = np.vstack(chunks) if chunks else np.zeros((0, 3))
    return masses, att[att[:, 2] > 0.3]


def grow_shaped(sp: dict, rng: np.random.Generator, nearest):
    """The whole wood of a shaped crown: (nodes, parents, masses, limb runs)."""
    pos, par, limbs = scaffold(sp, rng)
    if knob(sp, "foliage") == "plumes" and not sp.get("plates"):
        masses, att = limb_plumes(sp, rng, pos, limbs)
    else:
        masses = leaf_masses(sp, rng)
        att = attractors(sp, rng, masses)
    nodes, par = colonise(sp, rng, pos, par, att, nearest)
    if shape_of(sp) == "weeping" or float(sp.get("weep") or 0) > 0:
        nodes, par = weep(sp, rng, nodes, par)
    return nodes, par, masses, limbs


def limb_tilt_from_level(nodes: np.ndarray, run: list[int]) -> float:
    """Degrees a limb run is off level (0 = flat), from its first node to its last."""
    if len(run) < 2:
        return 0.0
    v = nodes[run[-1]] - nodes[run[0]]
    return abs(math.degrees(math.atan2(v[2], math.hypot(v[0], v[1]))))


def nearest_numpy(nodes: np.ndarray, pts: np.ndarray):
    """For every point: distance to, and index of, the nearest node (plain numpy; the grower uses a k-d tree if it has one)."""
    try:
        from scipy.spatial import cKDTree
        return cKDTree(nodes).query(pts)
    except ImportError:
        pass
    dist = np.empty(len(pts)); idx = np.empty(len(pts), dtype=int)
    for a in range(0, len(pts), 512):
        d = np.linalg.norm(pts[a:a + 512, None, :] - nodes[None, :, :], axis=2)
        idx[a:a + 512] = d.argmin(axis=1)
        dist[a:a + 512] = d[np.arange(len(d)), idx[a:a + 512]]
    return dist, idx


# ------------------------------------------------------------------------------------------------ trunks
def trunk_radius_factor(sp: dict, z: float, a: float, phase: float) -> float:
    """BUILD 99: what fluting and a stronger flare do to the trunk's radius at height z and angle a (1 = unchanged).
    A dawn redwood's base is buttressed and fluted: deep vertical grooves between ribs, dying away up the trunk."""
    f = 1.0
    fl = float(sp.get("fluting") or 0.0)
    if fl > 0:
        flutes = int(sp.get("flutes") or 9)
        fh = float(sp.get("flute_height") or 2.5)
        groove = 0.5 - 0.5 * math.cos(flutes * a + phase * 0.7)              # 0 on a rib, 1 in a groove
        f *= 1 - fl * groove ** 1.6 * math.exp(-max(z, 0) / fh)
    return f


def bark_peel_colour(sp: dict, along: float, a: float, rad: float, light) -> tuple:
    """BUILD 99: a river birch's peeling bark — curls of cinnamon and cream across the trunk and the heavy limbs.
    Returns the vertex colour (linear RGB) for a point on the wood."""
    share = float(sp.get("bark_peel") or 0.0)
    base = tuple(float(c) for c in light)
    if share <= 0 or rad < 0.03:
        return base
    peel = tuple(float(c) for c in (sp.get("peel_colour") or (0.55, 0.36, 0.24)))
    band = 0.5 + 0.5 * math.sin(along * 6.3 + 1.7 * math.sin(a * 2.0 + along * 0.9))
    curl = 0.5 + 0.5 * math.sin(a * 5.0 + along * 2.3)
    v = band * 0.7 + curl * 0.3
    if v > 1 - share:
        k = min(1.0, (v - (1 - share)) / max(share * 0.35, 1e-6))
        return tuple(b * (1 - k) + p * k for b, p in zip(base, peel))
    return base


# ------------------------------------------------------------------------------------------------ the seasons
def seasons_of(sheet: dict) -> list[str]:
    """The seasons a sheet has: summer always; the others its `season` block names."""
    block = sheet.get("season") or {}
    have = [s for s in SEASONS if s in block]
    return sorted(set(have) | {"summer"}, key=SEASONS.index)


def for_season(sheet: dict, season: str | None) -> tuple[dict, dict]:
    """A sheet's numbers for one season, and what that season puts on the tree:
    {"bare", "blossom", "blossom_share", "leaf_share", "fruit", "fruit_share", "sprig_green"}.
    A season block entry may give any number (leaf, leaf_tint, ...) and those flags. Winter is bare unless it says not."""
    numbers = dict(sheet.get("numbers") or {})
    season = season or "summer"
    if season not in SEASONS:
        raise ValueError(f"a season is one of {', '.join(SEASONS)} (not {season!r})")
    entry = dict((sheet.get("season") or {}).get(season) or {})
    look = {"bare": season == "winter" and not numbers.get("evergreen"), "blossom": None, "blossom_share": 0.0,
            "leaf_share": 1.0, "fruit": None, "fruit_share": 0.0, "sprig_green": None, "season": season}
    for k in list(entry):
        if k in look:
            look[k] = entry.pop(k)
    numbers.update(entry)
    return numbers, look


# ------------------------------------------------------------------------------------------------ the sprig paintings
NEW_KINDS = ("needle", "scale", "feather", "broad")       # broad = the grower's own heart sprig, painted there
SPRIG_GREEN = {"needle": (64, 112, 98), "scale": (52, 98, 52), "feather": (104, 158, 70), "broad": (70, 140, 46)}
BLOSSOM = {"white": ((246, 244, 240), (226, 214, 218)), "yoshino": ((250, 240, 242), (238, 206, 214)),
           "pink": ((246, 176, 196), (222, 128, 158)), "redbud": ((214, 92, 168), (176, 60, 140)),
           "bract": ((242, 240, 228), (214, 216, 196)), "crepe": ((222, 96, 150), (186, 62, 118))}


def _rgba(c, a=255, g=1.0):
    return tuple(int(max(0, min(255, round(v * g)))) for v in c[:3]) + (a,)


# the grower's broadleaf outlines (grow_tree.py LEAF_SHAPES), for repainting a broadleaf sprig in a season's colour
BROAD_SHAPES = {
    "heart": (0.0, 0.30, 0.42, 0.45, 0.44, 0.40, 0.34, 0.26, 0.18, 0.09, 0.0),
    "oval": (0.0, 0.20, 0.30, 0.36, 0.38, 0.37, 0.33, 0.27, 0.19, 0.10, 0.0),
    "delta": (0.0, 0.34, 0.50, 0.48, 0.42, 0.35, 0.28, 0.21, 0.14, 0.07, 0.0),
    "lance": (0.0, 0.07, 0.11, 0.135, 0.145, 0.14, 0.125, 0.10, 0.07, 0.035, 0.0),
}
BROAD_GREEN = {"heart": (70, 140, 46), "oval": (44, 92, 40), "delta": (80, 150, 50), "lance": (60, 126, 44)}


def paint_broadleaf(d, rng, S, kind: str, base, ends, foot):
    half = BROAD_SHAPES.get(kind, BROAD_SHAPES["oval"])
    per, (l0, l1), pairs = {"lance": (7, (0.17, 0.23), True), "delta": (5, (0.15, 0.2), False)}.get(kind, (8, (0.09, 0.13), True))
    todo = []
    for e in ends:
        along = math.atan2(e[0] - foot[0], foot[1] - e[1])
        for j in range(per):
            f = 0.18 + 0.82 * (j + rng.uniform(0, 0.6)) / per
            b = foot + (e - foot) * f
            for side in ((-1, 1) if pairs else ((-1,) if j % 2 else (1,))):
                todo.append((b[1], b[0], along + side * rng.uniform(0.7, 1.15), rng.uniform(0.8, 1.25), rng.uniform(l0, l1) * S))
        todo.append((e[1], e[0], along, rng.uniform(0.9, 1.2), l1 * S))
    for (by, bx, ang, g, length) in sorted(todo, key=lambda o: -o[0]):
        ca, sa = math.cos(ang), math.sin(ang)
        right, left = [], []
        for k, w in enumerate(half):
            y = k / (len(half) - 1) * length
            for x, into in ((w * length, right), (-w * length, left)):
                into.append((bx + x * ca + y * sa, by + x * sa - y * ca))
        pts = right + left[::-1]
        col = tuple(int(v) for v in base)
        jit = rng.normal(0, 10, 3)                          # autumn is never one colour: each leaf a little its own
        d.polygon(pts, fill=_rgba(np.clip(np.array(col) + jit, 0, 255), 255, g))
        d.line(pts + [pts[0]], fill=_rgba(col, 255, g * 0.55), width=max(int(S * 0.0016), 1))
        d.line([(bx, by), (bx + length * sa, by - length * ca)], fill=_rgba(col, 255, g * 1.3), width=max(int(S * 0.0016), 1))


def paint_sprig(path: Path, kind: str, seed: int = 7, size: int = 768, green=None, fruit=None, fruit_share: float = 0.0) -> Path:
    """Paint one leaf card for a kind the grower's own painter does not draw well enough: needles in bundles (white
    pine), flattened scale sprays (cedar, arborvitae), soft opposite fronds (dawn redwood, bald cypress). `green` repaints
    the kind's own colour (autumn's rust, say); `fruit` adds round fruit on the twigs (apples, plums)."""
    from PIL import Image, ImageDraw
    rng = np.random.default_rng(seed)
    S = size * 2
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    base = tuple(green) if green else SPRIG_GREEN.get(kind) or BROAD_GREEN.get(kind) or SPRIG_GREEN["feather"]
    twig = (82, 60, 42, 255)
    foot = np.array([S * 0.5, S * 0.97])
    ends = [foot + np.array([math.sin(a) * S * l, -math.cos(a) * S * l * 1.15])
            for a, l in ((-0.62, 0.50), (-0.25, 0.62), (0.08, 0.66), (0.4, 0.6), (0.78, 0.46), (-0.95, 0.34), (1.05, 0.34))]
    for e in ends:
        d.line([tuple(foot), tuple(e)], fill=twig, width=max(int(S * 0.005), 2))
    if kind == "needle":
        # white pine: five soft needles to a bundle, long and fine, in brushes toward the twig ends
        for e in ends:
            for j in range(16):
                f = 0.25 + 0.75 * (j + rng.uniform(0, 0.8)) / 16
                b = foot + (e - foot) * f
                ang0 = math.atan2(e[0] - foot[0], foot[1] - e[1])
                for _ in range(5):
                    a = ang0 + rng.normal(0, 0.55)
                    L = S * rng.uniform(0.09, 0.14)
                    tip = b + np.array([math.sin(a) * L, -math.cos(a) * L])
                    mid = (b + tip) / 2 + rng.normal(0, S * 0.004, 2)
                    g = rng.uniform(0.75, 1.3)
                    d.line([tuple(b), tuple(mid), tuple(tip)], fill=_rgba(base, 255, g), width=max(int(S * 0.0022), 1))
    elif kind == "scale":
        # cedar / arborvitae: flattened fans of tiny overlapping scales, branching in one plane
        def spray(p0, ang, L, depth):
            n = max(3, int(L / (S * 0.012)))
            pts = [p0 + np.array([math.sin(ang), -math.cos(ang)]) * L * k / n for k in range(n + 1)]
            for k, p in enumerate(pts):
                w = S * 0.011 * (1 - 0.5 * k / n)
                g = rng.uniform(0.8, 1.2)
                d.ellipse([p[0] - w, p[1] - w * 1.4, p[0] + w, p[1] + w * 1.4], fill=_rgba(base, 255, g),
                          outline=_rgba(base, 255, g * 0.6))
                if depth and k > 1 and k % 2 == 0:
                    for side in (-1, 1):
                        spray(p, ang + side * rng.uniform(0.6, 0.9), L * rng.uniform(0.3, 0.45), depth - 1)
        for e in ends:
            ang0 = math.atan2(e[0] - foot[0], foot[1] - e[1])
            spray(foot + (e - foot) * 0.2, ang0, float(np.linalg.norm(e - foot)) * 0.8, 2)
    elif kind in BROAD_SHAPES:
        paint_broadleaf(d, rng, S, kind, base, ends, foot)
    else:
        # feather: a flat frond, short linear needles in opposite pairs along each twig (dawn redwood, bald cypress)
        for e in ends:
            for side_twig in range(3):
                f0 = 0.2 + 0.25 * side_twig
                b0 = foot + (e - foot) * f0
                ang0 = math.atan2(e[0] - foot[0], foot[1] - e[1]) + rng.choice([-1, 1]) * rng.uniform(0.5, 0.9) * (side_twig > 0)
                L = float(np.linalg.norm(e - foot)) * rng.uniform(0.35, 0.55)
                tip = b0 + np.array([math.sin(ang0), -math.cos(ang0)]) * L
                d.line([tuple(b0), tuple(tip)], fill=(90, 110, 60, 255), width=max(int(S * 0.0025), 1))
                n = 22
                for k in range(n):
                    p = b0 + (tip - b0) * (k + 0.5) / n
                    ln = S * 0.032 * (1 - 0.55 * abs(2 * k / n - 0.85))
                    for side in (-1, 1):
                        a = ang0 + side * 1.25
                        q = p + np.array([math.sin(a), -math.cos(a)]) * ln
                        d.line([tuple(p), tuple(q)], fill=_rgba(base, 255, rng.uniform(0.85, 1.25)), width=max(int(S * 0.0042), 2))
    if fruit is not None and fruit_share > 0:
        for e in ends:
            if rng.uniform() < fruit_share:
                p = foot + (e - foot) * rng.uniform(0.55, 0.9)
                r = S * rng.uniform(0.028, 0.04)
                d.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=_rgba(fruit), outline=_rgba(fruit, 255, 0.6))
                d.ellipse([p[0] - r * 0.45, p[1] - r * 0.6, p[0] - r * 0.05, p[1] - r * 0.2], fill=_rgba(fruit, 255, 1.45))
    im = im.resize((size, size), Image.LANCZOS)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path)
    return path


def paint_blossom(path: Path, kind: str = "white", seed: int = 11, size: int = 768) -> Path:
    """Paint one blossom card: clusters of five-petalled flowers on bare twigs (cherry, plum, pear — white or pink), the
    redbud's small magenta flowers crowded along the twig, the dogwood's four broad white bracts round a green eye, a
    crepe myrtle's crinkled pink panicles."""
    from PIL import Image, ImageDraw
    rng = np.random.default_rng(seed)
    S = size * 2
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    petal, deep = BLOSSOM.get(kind, BLOSSOM["white"])
    foot = np.array([S * 0.5, S * 0.97])
    ends = [foot + np.array([math.sin(a) * S * l, -math.cos(a) * S * l * 1.15])
            for a, l in ((-0.62, 0.48), (-0.22, 0.6), (0.12, 0.64), (0.48, 0.56), (0.85, 0.42), (-1.0, 0.32))]
    for e in ends:
        d.line([tuple(foot), tuple(e)], fill=(70, 50, 40, 255), width=max(int(S * 0.006), 2))

    def flower(c, r, n=5, rot=0.0, cup=0.55):
        for k in range(n):
            a = rot + math.tau * k / n
            q = c + np.array([math.cos(a), math.sin(a)]) * r * 0.55
            g = rng.uniform(0.92, 1.05)
            d.ellipse([q[0] - r * cup, q[1] - r * cup, q[0] + r * cup, q[1] + r * cup], fill=_rgba(petal, 255, g),
                      outline=_rgba(deep, 255))
        d.ellipse([c[0] - r * 0.18, c[1] - r * 0.18, c[0] + r * 0.18, c[1] + r * 0.18], fill=(214, 170, 70, 255))

    for e in ends:
        if kind == "redbud":
            for j in range(26):
                p = foot + (e - foot) * (0.15 + 0.85 * j / 26) + rng.normal(0, S * 0.012, 2)
                r = S * rng.uniform(0.008, 0.013)
                d.ellipse([p[0] - r, p[1] - r * 1.3, p[0] + r, p[1] + r * 1.3], fill=_rgba(petal, 255, rng.uniform(0.85, 1.1)),
                          outline=_rgba(deep, 255))
        elif kind == "bract":
            for j in range(3):
                p = foot + (e - foot) * rng.uniform(0.45, 1.0)
                r = S * rng.uniform(0.05, 0.065)
                rot = rng.uniform(0, math.tau)
                for k in range(4):
                    a = rot + math.tau * k / 4
                    q = p + np.array([math.cos(a), math.sin(a)]) * r * 0.62
                    d.ellipse([q[0] - r * 0.55, q[1] - r * 0.55, q[0] + r * 0.55, q[1] + r * 0.55], fill=_rgba(petal),
                              outline=_rgba(deep))
                    d.ellipse([q[0] + math.cos(a) * r * 0.35 - r * 0.08, q[1] + math.sin(a) * r * 0.35 - r * 0.08,
                               q[0] + math.cos(a) * r * 0.35 + r * 0.08, q[1] + math.sin(a) * r * 0.35 + r * 0.08],
                              fill=(150, 90, 90, 255))                   # the notched, rust-tipped bract end
                d.ellipse([p[0] - r * 0.22, p[1] - r * 0.22, p[0] + r * 0.22, p[1] + r * 0.22], fill=(120, 150, 70, 255))
        elif kind == "crepe":
            c = e + np.array([0, S * 0.02])
            for j in range(40):
                p = c + np.array([rng.normal(0, S * 0.03), rng.uniform(-S * 0.1, S * 0.02)])
                flower(p, S * rng.uniform(0.012, 0.018), n=6, rot=rng.uniform(0, 6), cup=0.6)
        else:
            for j in range(4):
                c = foot + (e - foot) * rng.uniform(0.4, 1.0)
                for _ in range(int(rng.integers(3, 6))):
                    p = c + rng.normal(0, S * 0.022, 2)
                    d.line([tuple(c), tuple(p)], fill=(96, 110, 60, 255), width=max(int(S * 0.002), 1))
                    flower(p, S * rng.uniform(0.022, 0.03), rot=rng.uniform(0, 6))
    im = im.resize((size, size), Image.LANCZOS)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path)
    return path
