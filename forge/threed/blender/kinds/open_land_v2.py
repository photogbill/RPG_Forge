"""Open land, version 2 (BUILD 134 Part 1) -- Claude Opus, the forge lane, 2026-12-04. v2 adds the use "shore": the land
falls to open water on its north side, a landing pier runs out into it and a memorial plinth stands above it (the memorial
itself is dressing). Everything version 1 did, it does the same. A rule script for Blender 5.x.

The structure of a stretch of open ground from parameters: use (highway | camp | overlook | fairground | garden | river |
plain), region (desert | grass | forest_floor), seed. A seeded terrain 120 m square, flattened where the road runs and
where the use needs level ground; a road line through it; cover a party can use (boulders, a low wall, a berm); and what
the use needs as structure: a two-lane road with shoulders and a guardrail; a clearing with tent pads, a fire ring and
logs; a viewing platform with a rail at a drop; a level field with booth pads and a midway; beds and paths inside low walls;
a river channel with water, banks and a crossing. PROCEDURAL ground only: a place with a real landform waits for the
real-terrain version (the register keeps those rows back). No people, no dressing, no words. Nothing here names a game.

    blender --background --factory-startup --python open_land_v1.py -- --spec <spec.json> --out <folder>
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common_v1 as C  # noqa: E402

SIZE = 120.0
STEP = 1.0


def build(P: C.Place):
    pr, r = P.params, P.rng
    use = pr.get("use") or "plain"
    P.open_sky = True
    region = pr.get("region") or r.choice(["desert", "grass", "grass", "forest_floor"])
    ground_word = {"desert": "dirt", "grass": "grass", "forest_floor": "dirt"}[region]
    amp = {"overlook": 9.0, "river": 3.0, "fairground": 1.2, "garden": 0.6, "camp": 3.5, "highway": 4.0}.get(use, 4.0)
    half = SIZE / 2
    # the road: a gentle curve from the south edge to the north edge (west-east for a highway)
    off, bend = r.uniform(-15, 15), r.uniform(-18, 18)
    if use == "highway":
        road = [(-half + k * 4.0, off + bend * math.sin(math.pi * k / 30.0)) for k in range(31)]
        road = [(x, y) for x, y in road]
    else:
        road = [(off + bend * math.sin(math.pi * k / 30.0), -half + k * 4.0) for k in range(31 if use != "shore" else 20)]
    road_w = 8.5 if use == "highway" else 4.0

    def road_dist(x, y):
        best = 1e9
        for (ax, ay), (bx, by) in zip(road, road[1:]):
            dx, dy = bx - ax, by - ay
            L2 = dx * dx + dy * dy
            t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / L2))
            best = min(best, math.hypot(x - ax - t * dx, y - ay - t * dy))
        return best
    # level areas the use needs: (cx, cy, rx, ry)
    cx, cy = off + r.uniform(14, 22) * r.choice((-1, 1)), r.uniform(-15, 15)
    if use == "highway":
        cx, cy = r.uniform(-20, 20), off + r.uniform(16, 24) * r.choice((-1, 1))
    flat = {"camp": (cx, cy, 14, 11), "fairground": (cx, cy, 30, 22), "garden": (cx, cy, 16, 12),
            "overlook": (cx, cy, 8, 6)}.get(use)

    def height(x, y):
        h = amp * C.fbm(x, y, P.seed, 40.0) + 0.3 * C.fbm(x, y, P.seed + 5, 4.0)
        if use == "overlook" and flat:
            # the land falls away beyond the platform, away from the road
            side = 1 if cx > off else -1
            h -= 14.0 * C.smoothstep(cx + side * 6, cx + side * 16, x) if side > 0 else 14.0 * C.smoothstep(cx - 6, cx - 16, x)
        if use == "shore":
            h -= 4.5 * C.smoothstep(18.0, 30.0, y)
        if use == "river":
            d = abs(x - (off + 25 + 6 * math.sin(y / 17.0)))
            h -= 2.4 * C.smoothstep(9.0, 3.0, d)
        rd = road_dist(x, y)
        k = C.smoothstep(road_w / 2 + 6.0, road_w / 2 + 1.0, rd)
        h = h * (1 - k) + road_h(x, y) * k
        if flat:
            q = math.hypot((x - flat[0]) / flat[2], (y - flat[1]) / flat[3])
            kf = C.smoothstep(1.35, 0.95, q)
            h = h * (1 - kf) + base_flat * kf
        return h

    def road_h(x, y):
        return 0.35 * amp * C.fbm(x, y, P.seed + 11, 70.0)
    base_flat = road_h(cx, cy) if flat else 0.0
    xs = [-half + STEP * i for i in range(int(SIZE / STEP) + 1)]
    n = len(xs)
    Z = [[height(x, y) for x in xs] for y in xs]
    lift = -min(min(row) for row in Z)                     # the lowest ground at 0, so nothing is under the ground
    Z = [[z + lift for z in row] for row in Z]
    base_flat += lift
    V = [(xs[i], xs[j], Z[j][i]) for j in range(n) for i in range(n)]
    F = [(j * n + i, j * n + i + 1, (j + 1) * n + i + 1, (j + 1) * n + i) for j in range(n - 1) for i in range(n - 1)]
    P._put(ground_word, V, F)
    P.no_recalc.add(ground_word)

    def zat(x, y):
        i = min(n - 2, max(0, int((x + half) / STEP)))
        j = min(n - 2, max(0, int((y + half) / STEP)))
        tx, ty = (x + half) / STEP - i, (y + half) / STEP - j
        a = Z[j][i] * (1 - tx) + Z[j][i + 1] * tx
        b = Z[j + 1][i] * (1 - tx) + Z[j + 1][i + 1] * tx
        return a * (1 - ty) + b * ty
    # the road surface: a ribbon a little above the ground
    rword = "asphalt_worn" if use == "highway" else ("gravel" if region != "forest_floor" else "dirt")
    for (ax, ay), (bx, by) in zip(road, road[1:]):
        L = math.hypot(bx - ax, by - ay)
        ux, uy = (bx - ax) / L, (by - ay) / L
        nx_, ny_ = -uy, ux
        w = road_w / 2
        za, zb = zat(ax, ay) + 0.06, zat(bx, by) + 0.06
        q = [(ax + nx_ * w, ay + ny_ * w, za), (ax - nx_ * w, ay - ny_ * w, za), (bx - nx_ * w, by - ny_ * w, zb), (bx + nx_ * w, by + ny_ * w, zb)]
        P._slab(q, 0.3, rword)
        P.cylinder(bx, by, w, zb - 0.24, zb, rword, sides=12)
        if use == "highway":
            for s in (1, -1):                                                    # a guardrail on posts along both sides
                gx, gy = nx_ * s * (w + 1.2), ny_ * s * (w + 1.2)
                for t in (0.0, 0.5):
                    px, py = ax + ux * L * t + gx, ay + uy * L * t + gy
                    pz = zat(px, py)
                    P.box(px - 0.08, py - 0.08, pz - 0.3, px + 0.08, py + 0.08, pz + 0.75, "metal")
                pa = (ax + gx, ay + gy, zat(ax + gx, ay + gy) + 0.55)
                pb = (bx + gx, by + gy, zat(bx + gx, by + gy) + 0.55)
                q = [(pa[0] + nx_ * 0.05, pa[1] + ny_ * 0.05, pa[2] + 0.2), (pa[0] - nx_ * 0.05, pa[1] - ny_ * 0.05, pa[2] + 0.2),
                     (pb[0] - nx_ * 0.05, pb[1] - ny_ * 0.05, pb[2] + 0.2), (pb[0] + nx_ * 0.05, pb[1] + ny_ * 0.05, pb[2] + 0.2)]
                P._slab(q, 0.32, "metal")
    # cover: boulders and a low wall or a berm, kept off the road
    nb = 0
    for _ in range(400):
        if nb >= 28:
            break
        x, y = r.uniform(-half + 4, half - 4), r.uniform(-half + 4, half - 4)
        if road_dist(x, y) < road_w / 2 + 3:
            continue
        if flat and math.hypot((x - flat[0]) / flat[2], (y - flat[1]) / flat[3]) < 1.1:
            continue
        rr = r.uniform(0.5, 1.6)
        z = zat(x, y)
        P.cylinder(x, y, rr, z - 0.4, z + rr * r.uniform(0.6, 1.3), "rock", sides=7, r_top=rr * r.uniform(0.3, 0.7))
        nb += 1
    wx, wy = r.uniform(-30, 30), r.uniform(-30, 30)
    if road_dist(wx, wy) > road_w / 2 + 4:
        L = r.uniform(6, 14)
        zw = min(zat(wx, wy), zat(wx + L, wy)) - 0.3
        P.box(wx, wy, zw, wx + L, wy + 0.5, max(zat(wx, wy), zat(wx + L, wy)) + 1.1, "block" if region != "forest_floor" else "rock")
    # what the use needs
    zf = base_flat + 0.0
    if use == "camp" and flat:
        P.cylinder(flat[0], flat[1], 0.9, zf - 0.2, zf + 0.25, "rock", sides=12)          # a fire ring (its inside is the fire's)
        for k in range(3):
            a = 2 * math.pi * k / 3 + r.uniform(-0.3, 0.3)
            tx, ty = flat[0] + 6 * math.cos(a), flat[1] + 5 * math.sin(a)
            P.box(tx - 1.6, ty - 1.3, zf - 0.1, tx + 1.6, ty + 1.3, zf + 0.06, "gravel")  # tent pads
            lx, ly = flat[0] + 2.4 * math.cos(a + 1.0), flat[1] + 2.4 * math.sin(a + 1.0)
            P.box(lx - 1.0, ly - 0.2, zf, lx + 1.0, ly + 0.2, zf + 0.42, "wood")       # a log to sit on
        P.marks.append({"what": "camp: fire ring, three tent pads, logs", "centre": [round(flat[0], 2), round(flat[1], 2)]})
    elif use == "overlook" and flat:
        side = 1 if cx > off else -1
        ex = flat[0] + side * 5.0
        P.box(min(flat[0], ex), flat[1] - 4, zf - 0.3, max(flat[0], ex), flat[1] + 4, zf + 0.15, "concrete")
        for k in range(9):
            y = flat[1] - 4 + k
            P.box(ex - 0.05, y - 0.05, zf + 0.15, ex + 0.05, y + 0.05, zf + 1.15, "metal")
        P.box(ex - 0.04, flat[1] - 4, zf + 1.05, ex + 0.04, flat[1] + 4, zf + 1.12, "metal")
        P.box(ex - 0.04, flat[1] - 4, zf + 0.55, ex + 0.04, flat[1] + 4, zf + 0.6, "metal")
        P.views.append(((flat[0] - side * 1.0, flat[1], zf + 1.75), (flat[0] + side * 30, flat[1], zf - 6)))
        P.marks.append({"what": "overlook platform and rail at the drop", "centre": [round(flat[0], 2), round(flat[1], 2)]})
    elif use == "fairground" and flat:
        rows = 3
        for k in range(rows):
            y = flat[1] - flat[3] * 0.5 + k * flat[3] * 0.5
            for m in range(6):
                x = flat[0] - flat[2] * 0.6 + m * flat[2] * 0.24
                P.box(x - 1.8, y - 1.5, zf - 0.1, x + 1.8, y + 1.5, zf + 0.12, "wood")   # booth pads (the booths are dressing)
        P.box(flat[0] - flat[2] * 0.75, flat[1] - 2.0 - flat[3] * 0.25, zf - 0.1, flat[0] + flat[2] * 0.75,
              flat[1] + 2.0 - flat[3] * 0.25, zf + 0.04, "gravel")                       # the midway
        P.marks.append({"what": "fairground: booth pads, midway", "centre": [round(flat[0], 2), round(flat[1], 2)]})
    elif use == "garden" and flat:
        gx0, gx1, gy0, gy1 = flat[0] - flat[2] * 0.8, flat[0] + flat[2] * 0.8, flat[1] - flat[3] * 0.8, flat[1] + flat[3] * 0.8
        gap = (flat[0] - 1.0, flat[0] + 1.0)
        P.box(gx0, gy0, zf - 0.2, gap[0], gy0 + 0.4, zf + 0.9, "brick")
        P.box(gap[1], gy0, zf - 0.2, gx1, gy0 + 0.4, zf + 0.9, "brick")
        P.box(gx0, gy1 - 0.4, zf - 0.2, gx1, gy1, zf + 0.9, "brick")
        P.box(gx0, gy0, zf - 0.2, gx0 + 0.4, gy1, zf + 0.9, "brick")
        P.box(gx1 - 0.4, gy0, zf - 0.2, gx1, gy1, zf + 0.9, "brick")
        for k in range(4):
            for m in range(3):
                bx = gx0 + 2.0 + k * (gx1 - gx0 - 4) / 4
                by = gy0 + 2.0 + m * (gy1 - gy0 - 4) / 3
                P.box(bx, by, zf - 0.1, bx + (gx1 - gx0 - 4) / 4 - 1.4, by + (gy1 - gy0 - 4) / 3 - 1.4, zf + 0.35, "wood")
        P.marks.append({"what": "garden: walled, beds and paths", "centre": [round(flat[0], 2), round(flat[1], 2)]})
    elif use == "shore":
        wz = zat(0.0, 50.0) + 1.2
        P._put("water", [(-half, 22.0, wz), (half, 22.0, wz), (half, half, wz), (-half, half, wz)], [(0, 1, 2, 3)])
        P.no_recalc.add("water")
        px = road[-1][0]
        dz = zat(px, 18.0) + 0.3
        P.box(px - 2.0, 16.0, dz - 0.3, px + 2.0, 60.0, dz, "wood")                              # the landing pier
        for k in range(9):
            y = 22.0 + k * 4.5
            for e in (px - 2.0, px + 1.8):
                P.box(e, y, wz - 2.0, e + 0.2, y + 0.2, dz - 0.3, "wood")
            P.box(px - 2.05, y, dz, px - 1.95, y + 4.5, dz + 1.0, "wood")
            P.box(px + 1.95, y, dz, px + 2.05, y + 4.5, dz + 1.0, "wood")
        mx, my = px + 12.0, 8.0
        mz = zat(mx, my)
        P.box(mx - 3, my - 3, mz - 0.3, mx + 3, my + 3, mz + 0.3, "concrete")
        P.box(mx - 1.0, my - 1.0, mz + 0.3, mx + 1.0, my + 1.0, mz + 2.2, "concrete_wall")       # the memorial's plinth
        P.marks.append({"what": "landing pier into the water and a memorial plinth above it (the memorial is dressing)",
                        "water_z": round(wz, 2)})
        P.spawns.append((px, 55.0, dz))
        P.views.append(((px, 56.0, dz + 1.7), (px, 0.0, dz + 1.0)))
    elif use == "river":
        pts = [(off + 25 + 6 * math.sin(y / 17.0), y) for y in [-half + 4 * k for k in range(31)]]
        wz = min(zat(x, y) for x, y in pts) + 0.9
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            P._put("water", [(ax - 5, ay, wz), (ax + 5, ay, wz), (bx + 5, by, wz), (bx - 5, by, wz)], [(0, 1, 2, 3)])
        P.no_recalc.add("water")
        mx, my = pts[15]
        dz = max(zat(mx - 8, my), zat(mx + 8, my)) + 0.1
        P.box(mx - 8, my - 1.5, wz + 0.3, mx + 8, my + 1.5, dz + 0.25, "wood")               # a plank crossing
        P.marks.append({"what": "river channel, water and a crossing", "water_z": round(wz, 2)})
        P.exits.append((mx + 9.5, my, zat(mx + 9.5, my)))
    # points and views
    sx, sy = road[0]
    ex_, ey = road[-1]
    (ax, ay), (bx, by) = road[0], road[1]
    L0 = math.hypot(bx - ax, by - ay)
    ent = (ax + (bx - ax) * 1.5 / L0, ay + (by - ay) * 1.5 / L0)
    (ax, ay), (bx, by) = road[-1], road[-2]
    L1 = math.hypot(bx - ax, by - ay)
    ext = (ax + (bx - ax) * 1.5 / L1, ay + (by - ay) * 1.5 / L1)
    P.entrances.append((ent[0], ent[1], zat(*ent)))
    P.exits.append((ext[0], ext[1], zat(*ext)))
    if flat:
        P.spawns.append((flat[0], flat[1] + (2.0 if use == "camp" else 0.0), zf))
    mid = road[15]
    P.views.insert(0, ((road[3][0], road[3][1], zat(*road[3]) + 1.7), (mid[0], mid[1], zat(*mid) + 1.0)))
    if flat:
        P.views.append(((mid[0], mid[1], zat(*mid) + 1.7), (flat[0], flat[1], zf + 1.0)))
    P.views.append(((road[-4][0], road[-4][1], zat(*road[-4]) + 1.7), (road[10][0], road[10][1], zat(*road[10]) + 1.0)))
    P.signature.update({"use": use, "region": region, "amp": amp, "bend": round(bend, 1)})
    P.notes.append("ground is procedural (seeded); a place with a real landform waits for the real-terrain version")


if __name__ == "__main__":
    spec, out = C.start()
    P = C.Place(spec, out)
    build(P)
    P.finish()
