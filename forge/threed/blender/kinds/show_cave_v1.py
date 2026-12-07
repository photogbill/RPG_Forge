"""A show cave, version 1 (BUILD 134 Part 1, by the rule of BUILD 130 Part 1) -- Claude Opus, the forge lane, 2026-12-04.
A rule script for Blender 5.x; the kind is underground, the variant show_cave.

The structure of a show cave from a plan: a way-in hall at a portal in a hillside, a passage, three walked chambers and
a large last chamber with a flat floor where an instrument console will stand. The cave is one closed shell: a floor with
shallow relief and a ceiling over it, both drawn from one plan in which chambers are ellipses and passages are capsules,
the ceiling falling to meet the floor at every edge, its height and relief by a seeded rule. Stalactites, stalagmites and
columns are scattered by a seeded rule, dense above the pool and cleared along the walkway; a still pool lies in a
basin in the third chamber; a railed tourist walkway runs from the portal to the last chamber, falling gently; low lamps
stand along it (lights for the pictures only). No instruments, no dressing, no people, no words: the console, the
organ, the booth and the lamps' fittings come from the world list later (BUILD 130). Nothing here names a game or a place.

    blender --background --factory-startup --python show_cave_v1.py -- --spec <spec.json> --out <folder>
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common_v1 as C  # noqa: E402

STEP = 0.5


def seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    qx, qy = ax + t * dx, ay + t * dy
    return math.hypot(px - qx, py - qy), t


def build(P: C.Place):
    r = P.rng
    P.underground = True
    j = lambda v, s=1.5: v + r.uniform(-s, s)     # noqa: E731
    # ---- the plan: chambers (ellipses) and passages (capsules), and the walkway through them
    A = (j(0), j(22), j(9, 1), j(7, 1), 7.0)
    B = (j(14), j(40), j(10, 1), j(8, 1), 9.0)
    Cc = (j(2), j(58), j(8, 1), j(7, 1), 7.5)
    O = (j(-8, 1), j(85, 1), j(15, 1.5), j(11, 1), 12.0)
    chambers = [("first chamber", A), ("second chamber", B), ("pool chamber", Cc), ("organ chamber", O)]
    path = [(0.0, -0.5), (0.0, 12.0), (A[0], A[1]), (B[0], B[1]), (Cc[0] - 2.0, Cc[1] - 1.0), (O[0] + 3.0, O[1] - 9.0), (O[0], O[1] + 1.0)]
    passages = [((0.0, -2.0), (0.0, 12.0), 4.6, 3.6), ((0.0, 12.0), (A[0], A[1]), 4.6, 3.6), ((A[0], A[1]), (B[0], B[1]), 4.2, 3.8),
                ((B[0], B[1]), (Cc[0], Cc[1]), 4.2, 3.8), ((Cc[0], Cc[1]), (O[0] + 3.0, O[1] - 9.0), 4.6, 4.2)]
    pool = (Cc[0] + 3.0, Cc[1] + 2.0, 3.8, 2.4)
    stage = (O[0] - 4.5, O[1] + 1.0, O[0] + 4.5, O[1] + 7.5)            # the flat floor for the console
    # the walkway falls 0.0 -> -6.0 m over its length
    segs, tot = [], 0.0
    for a, b in zip(path, path[1:]):
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        segs.append((a, b, tot, L))
        tot += L
    drop = 6.0

    def zpath_at(x, y):
        best = None
        for a, b, s0, L in segs:
            d, t = seg_dist(x, y, a[0], a[1], b[0], b[1])
            if best is None or d < best[0]:
                best = (d, -drop * (s0 + t * L) / tot)
        return best[1], best[0]

    def sdf(x, y):
        d, H = -1e9, 0.0
        for _, (cx, cy, a, b, h) in chambers:
            q = math.hypot((x - cx) / a, (y - cy) / b)
            ds = (1.0 - q) * min(a, b)
            d = max(d, ds)
            H = max(H, h * C.smoothstep(0.0, min(a, b) * 0.55, ds))
        for (ax, ay), (bx, by), w, h in passages:
            dd, _ = seg_dist(x, y, ax, ay, bx, by)
            ds = w / 2 - dd
            d = max(d, ds)
            H = max(H, h * C.smoothstep(0.0, 1.1, ds))
        return d, H

    def floor_ceiling(x, y):
        d, H = sdf(x, y)
        zp, dp = zpath_at(x, y)
        f = zp - 0.05 + 0.45 * C.fbm(x, y, P.seed, 5.0) * C.smoothstep(1.2, 3.5, dp)
        if stage[0] <= x <= stage[2] and stage[1] <= y <= stage[3]:
            f = -drop - 0.05
        q = math.hypot((x - pool[0]) / pool[2], (y - pool[1]) / pool[3])
        if q < 1.25:
            f -= 0.7 * C.smoothstep(1.25, 0.6, q)
        if y < 0.3:
            f = 0.0
        c = f + H + 0.9 * C.fbm(x + 50, y, P.seed + 3, 3.5) * C.smoothstep(2.5, 5.0, H)
        return d, max(f, min(f + H * 1.6, c)), f
    # ---- the shell on a grid
    xs = [-26.0 + STEP * i for i in range(int(52.0 / STEP) + 1)]
    ys = [0.0 + STEP * k for k in range(int(100.0 / STEP) + 1)]
    nx, ny = len(xs), len(ys)
    D, Cz, Fz = [], [], []
    for y in ys:
        for x in xs:
            d, c, f = floor_ceiling(x, y)
            D.append(d)
            Cz.append(c if d > 0 else f)
            Fz.append(f)
    idx = lambda i, k: k * nx + i     # noqa: E731
    FV = [(xs[i], ys[k], Fz[idx(i, k)]) for k in range(ny) for i in range(nx)]
    CV = [(xs[i], ys[k], Cz[idx(i, k)]) for k in range(ny) for i in range(nx)]
    FF, CF = [], []
    for k in range(ny - 1):
        for i in range(nx - 1):
            q = (idx(i, k), idx(i + 1, k), idx(i + 1, k + 1), idx(i, k + 1))
            if any(D[v] > 0 for v in q):
                FF.append(q)
                CF.append(tuple(reversed(q)))
    P._put("rock_floor", FV, FF)
    P._put("rock", CV, CF)
    P.no_recalc.update({"rock_floor", "rock"})
    P.top_hide.add("rock")
    ztop = max(Cz) + 2.5
    # ---- the hill over it, its face at the portal, and its sides
    hx = [-30.0 + 2.0 * i for i in range(32)]
    hy = [0.0 + 2.0 * k for k in range(51)]
    HV = [(x, y, ztop + 2.5 * C.fbm(x, y, P.seed + 9, 18.0) + 2.0 * C.smoothstep(0, 30, y)) for y in hy for x in hx]
    HF = []
    w = len(hx)
    for k in range(len(hy) - 1):
        for i in range(w - 1):
            HF.append((k * w + i, k * w + i + 1, (k + 1) * w + i + 1, (k + 1) * w + i))
    P._put("grass", HV, HF)
    P.no_recalc.add("grass")
    P.top_hide.add("grass")

    def low_at_portal(x):
        i = min(nx - 2, max(0, int((x - xs[0]) / STEP)))
        t = (x - xs[i]) / STEP
        return Cz[idx(i, 0)] * (1 - t) + Cz[idx(i + 1, 0)] * t
    # the face at y = 0 down to the cave's opening, sampled finely so the opening keeps its shape
    fx = [-30.0 + 0.5 * i for i in range(125)]
    for a, b in zip(fx, fx[1:]):
        ta = HV[min(w - 1, int((a + 30) / 2.0))][2]
        tb = HV[min(w - 1, int((b + 30) / 2.0))][2]
        la = low_at_portal(a) if -26 <= a <= 26 else 0.0
        lb = low_at_portal(b) if -26 <= b <= 26 else 0.0
        P._put("rock", [(a, 0.0, la), (b, 0.0, lb), (b, 0.0, tb), (a, 0.0, ta)], [(0, 1, 2, 3)])
    # the sides of the hill, down to the ground
    for k in range(len(hy) - 1):
        for x, iw, flip in ((hx[0], 0, True), (hx[-1], w - 1, False)):
            za, zb = HV[k * w + iw][2], HV[(k + 1) * w + iw][2]
            q = [(x, hy[k], 0.0), (x, hy[k + 1], 0.0), (x, hy[k + 1], zb), (x, hy[k], za)]
            P._put("rock", q, [(0, 3, 2, 1)] if flip else [(0, 1, 2, 3)])
    kb = len(hy) - 1
    for i in range(w - 1):
        za, zb = HV[kb * w + i][2], HV[kb * w + i + 1][2]
        P._put("rock", [(hx[i], hy[-1], 0.0), (hx[i + 1], hy[-1], 0.0), (hx[i + 1], hy[-1], zb), (hx[i], hy[-1], za)], [(0, 3, 2, 1)])
    # ---- the approach and the way-in hall at the portal
    P.box(-40, -35, -0.3, 40, 0.0, 0.0, "dirt")
    P.box(-1.5, -35, 0.0, 1.5, -8.0, 0.03, "concrete")
    hw, hz = 6.5, 3.6
    P.box(-hw, -8.0, 0.0, hw, -0.2, 0.15, "concrete")
    P.wall(-hw, -8.0, hw, -8.0, 0.15, hz, 0.3, "block", [(hw - 0.9, hw + 0.9, 0.0, 2.2), (1.0, 3.5, 0.9, 2.3), (2 * hw - 3.5, 2 * hw - 1.0, 0.9, 2.3)])
    P.door(0.0, -8.0, 0.15, 0, -1, 1.8, 2.2, "the way in")
    P.wall(-hw, -0.2, hw, -0.2, 0.15, hz, 0.3, "block", [(hw - 1.0, hw + 1.0, 0.0, 2.2)])
    P.door(0.0, -0.2, 0.15, 0, 1, 2.0, 2.2, "into the cave")
    P.wall(-hw, -8.0, -hw, -0.2, 0.15, hz, 0.3, "block")
    P.wall(hw, -8.0, hw, -0.2, 0.15, hz, 0.3, "block")
    P.flat_roof(-hw - 0.3, -8.4, hw + 0.3, 0.0, 0.15 + hz, "roof_flat", parapet=0.4, edge_word="block")
    P.room("way in", -hw, -8.0, hw, -0.2, 0.15, hz)
    P.box(-1.0, -0.2, 0.0, 1.0, 0.6, 0.15, "concrete")                                  # the sill into the cave
    # ---- the walkway, its rails and low lamps
    ww = 1.6
    for (a, b, s0, L) in segs:
        za = -drop * s0 / tot
        zb = -drop * (s0 + L) / tot
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        nxp, nyp = -uy, ux
        hwid = ww / 2
        top = [(a[0] + nxp * hwid, a[1] + nyp * hwid, za + 0.08), (a[0] - nxp * hwid, a[1] - nyp * hwid, za + 0.08),
               (b[0] - nxp * hwid, b[1] - nyp * hwid, zb + 0.08), (b[0] + nxp * hwid, b[1] + nyp * hwid, zb + 0.08)]
        P._slab(top, 0.25, "concrete")
        P.cylinder(b[0], b[1], hwid, zb - 0.17, zb + 0.08, "concrete", sides=12)
        n_posts = max(1, int(L // 2.2))
        for k in range(n_posts + 1):
            t = k / n_posts
            px, py, pz = a[0] + ux * L * t, a[1] + uy * L * t, za + (zb - za) * t
            for s in (1, -1):
                if s0 + L * t < 2.0 or (s0 + L * t) > tot - 3.0:
                    continue
                qx, qy = px + s * nxp * (hwid + 0.05), py + s * nyp * (hwid + 0.05)
                P.box(qx - 0.03, qy - 0.03, pz + 0.08, qx + 0.03, qy + 0.03, pz + 1.08, "metal")
        for s in (1, -1):
            for hgt in (0.5, 1.05):
                sa, sb = 2.0 if s0 < 2.0 else s0, min(s0 + L, tot - 3.0)
                if sb - sa < 0.5:
                    continue
                ta_, tb_ = (sa - s0) / L, (sb - s0) / L
                pa = (a[0] + ux * L * ta_ + s * nxp * (hwid + 0.05), a[1] + uy * L * ta_ + s * nyp * (hwid + 0.05), za + (zb - za) * ta_ + hgt)
                pb = (a[0] + ux * L * tb_ + s * nxp * (hwid + 0.05), a[1] + uy * L * tb_ + s * nyp * (hwid + 0.05), za + (zb - za) * tb_ + hgt)
                q = [(pa[0] + nxp * 0.03, pa[1] + nyp * 0.03, pa[2]), (pa[0] - nxp * 0.03, pa[1] - nyp * 0.03, pa[2]),
                     (pb[0] - nxp * 0.03, pb[1] - nyp * 0.03, pb[2]), (pb[0] + nxp * 0.03, pb[1] + nyp * 0.03, pb[2])]
                P._slab(q, 0.05, "metal")
        for k in range(int(L // 8.0)):
            t = (k + 0.5) / max(1, int(L // 8.0))
            px, py, pz = a[0] + ux * L * t + nxp * (hwid + 0.4), a[1] + uy * L * t + nyp * (hwid + 0.4), za + (zb - za) * t
            P.box(px - 0.12, py - 0.12, pz - 0.1, px + 0.12, py + 0.12, pz + 0.35, "metal")
            P.lamps.append((px, py, pz + 0.6, 60.0, (1.0, 0.72, 0.42)))
    P.lamps.append((pool[0], pool[1], Fz[idx(int((pool[0] + 26) / STEP), int(pool[1] / STEP))] + 1.0, 120.0, (0.55, 0.75, 1.0)))
    P.lamps.append(((stage[0] + stage[2]) / 2, (stage[1] + stage[3]) / 2, -drop + 4.0, 900.0, (1.0, 0.8, 0.55)))
    P.lamps += [(0.0, -14.0, 4.0, 1500.0, (1.0, 0.95, 0.85)), (0.0, -4.0, 3.0, 300.0, (1.0, 0.85, 0.6))]
    # ---- the pool's still water
    pz = min(Fz[idx(i, k)] for k in range(ny) for i in range(nx)
             if math.hypot((xs[i] - pool[0]) / pool[2], (ys[k] - pool[1]) / pool[3]) < 0.6) + 0.45
    pts = [(pool[0] + pool[2] * 1.05 * math.cos(2 * math.pi * t / 24), pool[1] + pool[3] * 1.05 * math.sin(2 * math.pi * t / 24)) for t in range(24)]
    P._put("water", [(x, y, pz) for x, y in pts], [tuple(range(24))])
    P.no_recalc.add("water")
    P.marks.append({"what": "mirror pool", "centre": [round(pool[0], 2), round(pool[1], 2)], "water_z": round(pz, 2)})
    # ---- formations, by a seeded rule
    n_t = n_m = n_c = 0
    tries = 0
    while tries < 9000 and (n_t < 380 or n_m < 160 or n_c < 22):
        tries += 1
        x, y = r.uniform(-25, 25), r.uniform(1.5, 99)
        d, c, f = floor_ceiling(x, y)
        H = c - f
        if d < 0.6 or H < 2.2:
            continue
        _, dp = zpath_at(x, y)
        near_pool = math.hypot((x - pool[0]) / (pool[2] + 2), (y - pool[1]) / (pool[3] + 2)) < 1.0
        in_stage = stage[0] - 1 <= x <= stage[2] + 1 and stage[1] - 1 <= y <= stage[3] + 1
        if in_stage:
            continue
        kind = r.random()
        if kind < 0.62 and n_t < 380 and (dp > 1.4 or H > 4.6):
            if not near_pool and r.random() < 0.35:
                continue
            Lm = r.uniform(0.3, 2.4) if not near_pool else r.uniform(0.6, 3.0)
            tip = c - Lm
            if dp < 2.5:
                tip = max(tip, f + 2.4)
            tip = max(tip, f + 0.5)
            if c - tip < 0.2:
                continue
            P.cone_down(x, y, r.uniform(0.07, 0.32), c + 0.4, tip, "rock")
            n_t += 1
        elif kind < 0.9 and n_m < 160 and dp > 1.5:
            q = math.hypot((x - pool[0]) / pool[2], (y - pool[1]) / pool[3])
            if q < 1.0:
                continue
            P.cylinder(x, y, r.uniform(0.12, 0.45), f - 0.3, f + r.uniform(0.3, min(1.9, H - 0.6)), "rock", sides=7, r_top=0.0)
            n_m += 1
        elif n_c < 22 and dp > 2.2 and H < 6.5:
            rr = r.uniform(0.3, 0.85)
            P.cylinder(x, y, rr, f - 0.3, c + 0.4, "rock", sides=10, r_top=rr * 0.65)
            n_c += 1
    # ---- rooms (for the roof check and the pictures), the points, the views
    for nm, (cx, cy, a, b, h) in chambers:
        zf = zpath_at(cx, cy)[0]
        P.room(nm, cx - a * 0.5, cy - b * 0.5, cx + a * 0.5, cy + b * 0.5, zf, h, kind="chamber")
    P.entrances.append((0.0, -30.0, 0.0))
    P.spawns.append(((stage[0] + stage[2]) / 2, (stage[1] + stage[3]) / 2, -drop))
    P.spawns.append((A[0], A[1], zpath_at(A[0], A[1])[0] + 0.08))
    P.exits.append((path[4][0], path[4][1], zpath_at(path[4][0], path[4][1])[0] + 0.08))
    P.marks.append({"what": "console spot (the stalacpipe keyboard and the tonewheel organ beside it)",
                    "rect": [round(v, 2) for v in stage], "z": -drop})
    P.marks.append({"what": "walkway", "points": [[round(x, 2), round(y, 2)] for x, y in path], "falls_m": drop})
    zA = zpath_at(0, 6)[0]
    P.views += [((3.0, -24.0, 1.6), (0.0, 0.0, 2.5)),
                ((0.0, 6.0, zA + 1.7), (A[0], A[1], zA + 0.8)),
                ((Cc[0] - 3.0, Cc[1] - 3.0, zpath_at(Cc[0] - 3.0, Cc[1] - 3.0)[0] + 1.7), (pool[0], pool[1], pz + 0.5)),
                ((O[0] + 3.0, O[1] - 8.0, -drop * 0.95 + 1.7), ((stage[0] + stage[2]) / 2, (stage[1] + stage[3]) / 2, -drop + 2.0))]
    P.notes.append(f"formations: {n_t} stalactites, {n_m} stalagmites, {n_c} columns; walkway {tot:.0f} m, falling {drop} m")
    P.notes.append("surfaces: the shelf's rock for now; BUILD 130 asks for limestone from Filter Forge 15 or Material Maker, judged by the picture")
    P.signature.update({"variant": "show_cave", "chambers": len(chambers), "walkway_m": round(tot, 1)})


if __name__ == "__main__":
    spec, out = C.start()
    P = C.Place(spec, out)
    build(P)
    P.finish()
