"""Open land on real ground, version 2 (BUILD 136 follow-up) -- Claude Opus, 2026-12-05. Version 1 with two blemishes
mended: the ground's words had no shelf picture, so it was white in every picture (now the shelf's dirt and rock), and a
river's water ran past the place's edges. Everything else is version 1 exactly.

--- version 1's own note ---
Open land on real ground, version 1 (BUILD 136 follow-up) -- Claude Opus, 2026-12-05. A rule script for Blender 5.x.

For a real place whose ground must not be invented: forge/terrain/place_ground.py has already made the ground (DTED
Level 0 for the height and the fall of the land; relief below its scale made and shaped so what stands there fits) and
written it as a grid of heights. This builds that ground as a mesh, lays what stands on it from the same spec: roads as
ribbons on their own levelled lines, and the things the spec lists ("bridge", "fuel_stop", "marker"), each on the ground
under it. Heights are given above the lowest point of the place (z 0); the report keeps the height above sea
(z_datum_m). Surfaces by slope: terrain_dirt, and terrain_rock where the ground is steeper than 30 degrees (a stage that
draws its own ground leaves these two words out). No people, no dressing, no words. Nothing here names a game.

  params: {"variant": "real", "ground": "<the spec, relative to the forge folder>", "heights": "<the .npy>" (optional:
           out/places_ground/<spec.game>/<id>.npy)}

    blender --background --factory-startup --python open_land_real_v1.py -- --spec <spec.json> --out <folder>
"""
import json
import math
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common_v1 as C  # noqa: E402
import numpy as np  # noqa: E402

# v2: the ground's two words take the shelf's own dirt and rock pictures (v1 drew them white in every picture)
C.WORDS.setdefault("terrain_dirt", C.WORDS["dirt"])
C.WORDS.setdefault("terrain_rock", C.WORDS["rock"])

FORGE = Path(__file__).resolve().parents[4]


class Ground:
    def __init__(self, H, W, D, post, base):
        self.H, self.W, self.D, self.post, self.base = H, W, D, post, base
        self.ny, self.nx = H.shape

    def z(self, x, y):
        """The ground's height (above the place's lowest point) at a place point, bilinear."""
        u = min(max((x + self.W / 2) / self.post, 0.0), self.nx - 1.0)
        v = min(max((self.D / 2 - y) / self.post, 0.0), self.ny - 1.0)
        i0, j0 = int(u), int(v)
        i1, j1 = min(i0 + 1, self.nx - 1), min(j0 + 1, self.ny - 1)
        fu, fv = u - i0, v - j0
        H = self.H
        a = H[j0, i0] * (1 - fu) + H[j0, i1] * fu
        b = H[j1, i0] * (1 - fu) + H[j1, i1] * fu
        return float(a * (1 - fv) + b * fv) - self.base


def terrain_mesh(P, G):
    """The ground as two sheets (dirt; rock where steeper than 30 degrees), faces wound to look up."""
    ny, nx, post = G.ny, G.nx, G.post
    xs = [-G.W / 2 + i * post for i in range(nx)]
    ys = [G.D / 2 - j * post for j in range(ny)]
    Z = G.H - G.base
    for word in ("terrain_dirt", "terrain_rock"):
        P.no_recalc.add(word)
    gy, gx = np.gradient(Z, post)
    steep = np.degrees(np.arctan(np.hypot(gx, gy))) > 30.0
    verts = {"terrain_dirt": ([], {}), "terrain_rock": ([], {})}
    faces = {"terrain_dirt": [], "terrain_rock": []}
    def vid(word, i, j):
        V, idx = verts[word]
        k = (i, j)
        if k not in idx:
            idx[k] = len(V)
            V.append((xs[i], ys[j], float(Z[j, i])))
        return idx[k]
    for j in range(ny - 1):
        for i in range(nx - 1):
            word = "terrain_rock" if steep[j:j + 2, i:i + 2].mean() > 0.5 else "terrain_dirt"
            a, b, c, d = vid(word, i, j + 1), vid(word, i + 1, j + 1), vid(word, i + 1, j), vid(word, i, j)
            faces[word].append((a, b, c, d))                                          # x right, y up: counter-clockwise
    for word in faces:
        if faces[word]:
            P._put(word, verts[word][0], faces[word])


def ribbon(P, G, line, width, word, lift=0.05, step=2.0):
    """A road laid on its own line of the ground (the ground was levelled for it), a little above it."""
    pts = []
    for (ax, ay), (bx, by) in zip(line[:-1], line[1:]):
        L = math.hypot(bx - ax, by - ay)
        n = max(1, int(L / step))
        for k in range(n + (1 if (bx, by) == tuple(line[-1]) else 0)):
            t = k / n
            pts.append((ax + (bx - ax) * t, ay + (by - ay) * t))
    V, F = [], []
    for k, (x, y) in enumerate(pts):
        (px, py) = pts[max(k - 1, 0)]
        (qx, qy) = pts[min(k + 1, len(pts) - 1)]
        dx, dy = qx - px, qy - py
        L = math.hypot(dx, dy) or 1.0
        nxv, nyv = -dy / L * width / 2, dx / L * width / 2
        for s in (1, -1):
            xx, yy = x + s * nxv, y + s * nyv
            V.append((xx, yy, G.z(xx, yy) + lift))
    for k in range(len(pts) - 1):
        a, b, c, d = 2 * k, 2 * k + 1, 2 * k + 3, 2 * k + 2
        F.append((b, c, d, a) if True else (a, b, c, d))
    P.no_recalc.add(word)
    P._put(word, V, F)


def bridge(P, G, f):
    """A bridge from one bank to the other: ramps on embankments, a level span on piers, walkways and rails."""
    (x0, y0), (x1, y1) = f["from"], f["to"]
    W, wk, rise = float(f["width"]), float(f.get("walkway_m", 3.0)), float(f.get("rise_m", 4.5))
    flat = float(f.get("flat_half_m", 30.0))
    L = math.hypot(x1 - x0, y1 - y0)
    ux, uy = (x1 - x0) / L, (y1 - y0) / L
    za, zb = G.z(x0, y0), G.z(x1, y1)
    top = max(za, zb) + rise
    def deck_z(s):                                        # s: metres from the start
        m = L / 2
        if abs(s - m) <= flat:
            return top
        if s < m:
            return za + (top - za) * s / (m - flat)
        return zb + (top - zb) * (L - s) / (m - flat)
    n = int(L / 2.0)
    for k in range(n):
        s0, s1 = k * L / n, (k + 1) * L / n
        za_, zb_ = deck_z(s0), deck_z(s1)
        ax, ay, bx, by = x0 + ux * s0, y0 + uy * s0, x0 + ux * s1, y0 + uy * s1
        px, py = -uy * W / 2, ux * W / 2
        quad = [(ax + px, ay + py, za_), (ax - px, ay - py, za_), (bx - px, by - py, zb_), (bx + px, by + py, zb_)]
        P._slab(quad, 0.6, "concrete")
        for side in (1, -1):                                                        # walkways (a step up) and rails
            ox, oy = -uy * side * (W / 2 - wk / 2), ux * side * (W / 2 - wk / 2)
            hx, hy = -uy * wk / 2, ux * wk / 2
            P._slab([(ax + ox + hx, ay + oy + hy, za_ + 0.15), (ax + ox - hx, ay + oy - hy, za_ + 0.15),
                     (bx + ox - hx, by + oy - hy, zb_ + 0.15), (bx + ox + hx, by + oy + hy, zb_ + 0.15)], 0.15, "concrete")
            rx, ry = -uy * side * (W / 2 - 0.1), ux * side * (W / 2 - 0.1)
            P._slab([(ax + rx - 0.1 * uy * side, ay + ry, za_ + 0.15 + float(f.get("rail_h", 1.1))),
                     (ax + rx + 0.1 * uy * side, ay + ry, za_ + 0.15 + float(f.get("rail_h", 1.1))),
                     (bx + rx + 0.1 * uy * side, by + ry, zb_ + 0.15 + float(f.get("rail_h", 1.1))),
                     (bx + rx - 0.1 * uy * side, by + ry, zb_ + 0.15 + float(f.get("rail_h", 1.1)))], float(f.get("rail_h", 1.1)), "metal")
        # under the deck: an embankment where the ground is close, piers where it falls away
        cx, cy = (ax + bx) / 2, (ay + by) / 2
        gz = G.z(cx, cy)
        dz = min(za_, zb_) - 0.6
        if dz - gz < 3.0 and dz > gz:
            P.box(cx - abs(px) - 0.01 if ux == 0 else cx - L / n / 2, cy - abs(py) if uy == 0 else cy - L / n / 2, gz - 0.3,
                  cx + abs(px) + 0.01 if ux == 0 else cx + L / n / 2, cy + abs(py) if uy == 0 else cy + L / n / 2, dz, "concrete")
    pe = float(f.get("piers_every_m", 22.0))
    s = L / 2 - flat
    while s <= L / 2 + flat + 1e-6:
        x, y = x0 + ux * s, y0 + uy * s
        gz = G.z(x, y)
        if deck_z(s) - 0.6 - gz > 2.5:
            for side in (1, -1):
                ox, oy = -uy * side * (W / 2 - 1.5), ux * side * (W / 2 - 1.5)
                P.box(x + ox - 0.8, y + oy - 0.8, gz - 0.5, x + ox + 0.8, y + oy + 0.8, deck_z(s) - 0.6, "concrete")
        s += pe
    P.marks.append({"what": "the bridge: ramps on embankments, the span on piers, a walkway each side (the lines of people stand there)"})
    return top


def fuel_stop(P, G, f):
    x0, y0, x1, y1 = f["canopy"]
    z = G.z((x0 + x1) / 2, (y0 + y1) / 2)
    P.box(x0 - 3, y0 - 3, z - 0.3, x1 + 3, y1 + 3, z + 0.05, "concrete")                       # the forecourt
    for x in (x0 + 1, (x0 + x1) / 2, x1 - 1):
        for y in (y0 + 1, y1 - 1):
            P.box(x - 0.25, y - 0.25, z, x + 0.25, y + 0.25, z + 5.2, "metal")                  # canopy posts
    P.box(x0, y0, z + 5.2, x1, y1, z + 6.0, "metal")                                            # the canopy
    P.top_hide.add("metal")
    n = int(f.get("pumps", 6))
    for k in range(n):
        x = x0 + 3 + k * (x1 - x0 - 6) / max(n - 1, 1)
        yc = (y0 + y1) / 2
        P.box(x - 0.6, yc - 1.6, z + 0.05, x + 0.6, yc + 1.6, z + 0.25, "concrete")             # the island
        P.box(x - 0.4, yc - 0.5, z + 0.25, x + 0.4, yc + 0.5, z + 1.75, "metal")                # the pump
    sx0, sy0, sx1, sy1 = f["store"]
    zs = G.z((sx0 + sx1) / 2, (sy0 + sy1) / 2)
    P.box(sx0 - 2, sy0 - 2, zs - 0.3, sx1 + 2, sy1 + 3, zs + 0.15, "concrete")
    wl = sx1 - sx0
    P.wall(sx0, sy1, sx1, sy1, zs + 0.15, 3.4, 0.25, "block", [(wl / 2 - 0.9, wl / 2 + 0.9, 0.0, 2.2), (1.0, wl / 2 - 1.5, 0.9, 2.3),
                                                                (wl / 2 + 1.5, wl - 1.0, 0.9, 2.3)])
    P.wall(sx0, sy0, sx1, sy0, zs + 0.15, 3.4, 0.25, "block")
    P.wall(sx0, sy0, sx0, sy1, zs + 0.15, 3.4, 0.25, "block")
    P.wall(sx1, sy0, sx1, sy1, zs + 0.15, 3.4, 0.25, "block")
    P.door((sx0 + sx1) / 2, sy1, zs + 0.15, 0, 1, 1.8, 2.2, "the store")
    P.flat_roof(sx0 - 0.3, sy0 - 0.3, sx1 + 0.3, sy1 + 0.3, zs + 3.55, "roof_flat")
    P.counter(sx0 + 1.0, sy0 + 2.0, sx0 + 1.6, sy1 - 3.0, zs + 0.15, "wood", 0.95)
    P.room("the store", sx0, sy0, sx1, sy1, zs + 0.15, 3.4)
    P.spawns += [((x0 + x1) / 2, y0 - 2.0, z + 0.05), ((sx0 + sx1) / 2, (sy0 + sy1) / 2, zs + 0.15)]
    P.marks.append({"what": "the fuel stop: canopy, pump islands, the store (its stock is dressing)"})


def marker(P, G, f):
    x, y = f["at"]
    z = G.z(x, y)
    P.box(x - 1.2, y - 0.6, z - 0.2, x + 1.2, y + 0.6, z + 0.3, "stone")
    P.box(x - 0.6, y - 0.2, z + 0.3, x + 0.6, y + 0.2, z + 1.7, "stone")
    P.marks.append({"what": "the marker (its words are dressing)", "at": [x, y]})


def build(P):
    pr = P.params or {}
    spec = json.loads((FORGE / pr["ground"]).read_text(encoding="utf-8"))
    hp = FORGE / (pr.get("heights") or f"out/places_ground/{spec.get('game', 'game')}/{spec['id']}.npy")
    H = np.load(hp).astype(float)
    W, D = [float(v) for v in spec["size_m"]]
    post = float(spec.get("post_m", 2.0))
    base = float(H.min())
    G = Ground(H, W, D, post, base)
    terrain_mesh(P, G)
    for rd in spec.get("roads", []):
        ribbon(P, G, rd["line"], float(rd["width"]), "asphalt")
    for c in spec.get("channels", []):                                                   # the water in a channel
        line = c["line"]
        (ax, ay), (bx, by) = line[0], line[-1]
        bed = min(G.z(ax, ay), G.z(bx, by), G.z((ax + bx) / 2, (ay + by) / 2))
        half = float(c["width"]) / 2
        ax, bx = max(ax, -W / 2), min(bx, W / 2)                                   # v2: the water ends with the place
        V = [(ax, ay - half, bed + 0.8), (bx, by - half, bed + 0.8), (bx, by + half, bed + 0.8), (ax, ay + half, bed + 0.8)]
        P._put("water", V, [(0, 1, 2, 3)])
        P.no_recalc.add("water")
    for f in spec.get("features", []):
        {"bridge": bridge, "fuel_stop": fuel_stop, "marker": marker}[f["type"]](P, G, f)
    roads = spec.get("roads", [])
    if roads:
        a, b = roads[0]["line"][0], roads[0]["line"][-1]
        P.entrances.append((a[0] * 0.95, a[1] * 0.95, G.z(a[0] * 0.95, a[1] * 0.95) + 0.05))
        P.exits.append((b[0] * 0.95, b[1] * 0.95, G.z(b[0] * 0.95, b[1] * 0.95) + 0.05))
        for rd in roads[1:]:
            e = rd["line"][-1]
            P.exits.append((e[0] * 0.95, e[1] * 0.95, G.z(e[0] * 0.95, e[1] * 0.95) + 0.05))
    for p in spec.get("pads", []):
        x0, y0, x1, y1 = p["rect"]
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        if not P.spawns:
            P.spawns.append((cx, cy, G.z(cx, cy)))
    P.views += [((0.0, -D / 2 + 12, G.z(0, -D / 2 + 12) + 1.7), (0.0, 0.0, G.z(0, 0) + 2.0)),
                ((W / 2 - 15, D / 2 - 15, G.z(W / 2 - 15, D / 2 - 15) + 1.7), (0.0, 0.0, G.z(0, 0) + 1.0)),
                ((-W / 2 + 15, 0.0, G.z(-W / 2 + 15, 0) + 1.7), (W / 2, 0.0, G.z(0, 0) + 3.0)),
                ((0.0, D / 2 - 12, G.z(0, D / 2 - 12) + 1.7), (0.0, -D / 2, G.z(0, 0) + 2.0))]
    P.notes.append(f"real ground: z 0 is {base:.2f} m above sea (DTED Level 0 for the height and the fall; finer relief made "
                   "and shaped, see the ground's provenance)")
    P.signature.update({"real_ground": spec["id"], "w": W, "d": D, "features": [f["type"] for f in spec.get("features", [])]})
    P.z_datum = base


if __name__ == "__main__":
    spec, out = C.start()
    P = C.Place(spec, out)
    build(P)
    P.finish()
