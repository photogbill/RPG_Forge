"""Where a person can stand in a built place, read from its .glb (BUILD 136) -- Claude Opus, 2026-12-04.

The walk check in Blender (kinds/_common_v1.py) answers one question, "is every entrance, exit and spawn on one walkable
piece?", and keeps nothing. This reads the same place from its .glb, with numpy and nothing else, and keeps the answer: a
grid of cells (0.2 m) with the floor heights a person can stand at in each, joined into pieces. places.take_in turns the
piece the entrance is on into the plan a game walks; the Bones board and Part 0 read it to say why a point cannot be
reached. Pure: no Blender, no game; runs on Windows and on the device shell alike.

The rules (the same numbers as the Blender check):
  - a floor is a surface facing up (normal z > 0.7);
  - it can be stood on when nothing of the place is between 0.35 m and 1.9 m above it in that cell (a wall, a counter,
    a rail, a ceiling too low) -- a step lower than 0.35 m is stepped over, a stair's riser is 0.15-0.2 m;
  - a floor with another floor less than 0.35 m above it in the same cell is inside something, and is left out;
  - two neighbouring cells (four ways round) join when their floors are within 0.4 m of each other.
Plan coordinates are the kinds' own: metres, x east, y north, z up (the .glb is glTF: +Y up, so Blender y is -glTF z).
"""
from __future__ import annotations

import math
from collections import deque
from pathlib import Path

import numpy as np

CELL = 0.2
STEP = 0.35          # lower than this is stepped over
HEAD = 1.9           # clear height a person needs
JOIN = 0.4           # neighbours join within this much height
UP = 0.7             # a floor faces up at least this much


def load_tris(glb: Path) -> np.ndarray:
    """Every triangle of the place, in plan coordinates (x east, y north, z up): (m, 3, 3)."""
    from .threed.meshio import Glb
    m = Glb.load(glb).mesh()
    P = m["P"]
    B = np.c_[P[:, 0], -P[:, 2], P[:, 1]]
    return B[m["F"]]


def _cells_in_tris(T, x0, y0, c, nx, ny):
    """For each triangle that is not vertical: the cells whose centres it covers, and its height there."""
    cells, zs, tri = [], [], []
    for k, t in enumerate(T):
        a, b, d = t
        e1, e2 = b - a, d - a
        det = e1[0] * e2[1] - e1[1] * e2[0]
        if abs(det) < 1e-9:
            continue
        i0 = max(0, int(math.floor((t[:, 0].min() - x0) / c - 0.5)))
        i1 = min(nx - 1, int(math.ceil((t[:, 0].max() - x0) / c - 0.5)))
        j0 = max(0, int(math.floor((t[:, 1].min() - y0) / c - 0.5)))
        j1 = min(ny - 1, int(math.ceil((t[:, 1].max() - y0) / c - 0.5)))
        if i1 < i0 or j1 < j0:
            continue
        I, J = np.meshgrid(np.arange(i0, i1 + 1), np.arange(j0, j1 + 1), indexing="ij")
        px = x0 + (I.ravel() + 0.5) * c
        py = y0 + (J.ravel() + 0.5) * c
        rx, ry = px - a[0], py - a[1]
        u = (rx * e2[1] - ry * e2[0]) / det
        v = (e1[0] * ry - e1[1] * rx) / det
        inside = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6)
        if not inside.any():
            continue
        z = a[2] + u * e1[2] + v * e2[2]
        sel = np.nonzero(inside)[0]
        cells.append(I.ravel()[sel] * ny + J.ravel()[sel])
        zs.append(z[sel])
        tri.append(np.full(len(sel), k))
    if not cells:
        return np.zeros(0, int), np.zeros(0), np.zeros(0, int)
    return np.concatenate(cells), np.concatenate(zs), np.concatenate(tri)


def _surface_points(T, spacing):
    """Points over each triangle at most `spacing` apart (for walls and edges: what a cell-centre test would miss)."""
    out = []
    for t in T:
        a, b, d = t
        L = max(np.linalg.norm(b - a), np.linalg.norm(d - a), np.linalg.norm(d - b))
        n = max(1, int(math.ceil(L / spacing)))
        if n > 400:
            n = 400
        g = np.arange(n + 1) / n
        U, V = np.meshgrid(g, g, indexing="ij")
        keep = (U + V) <= 1 + 1e-9
        u, v = U[keep], V[keep]
        out.append(a + np.outer(u, b - a) + np.outer(v, d - a))
    return np.concatenate(out) if out else np.zeros((0, 3))


def grid(T: np.ndarray, bounds, cell: float = CELL) -> dict:
    """The walk grid of a place: {"x0", "y0", "cell", "nx", "ny", "nodes": (n, 2) [cell, z], "piece": (n,) piece id}."""
    x0, y0 = float(bounds[0]), float(bounds[1])
    x1, y1 = float(bounds[3]), float(bounds[4])
    c = cell
    nx, ny = int((x1 - x0) / c) + 1, int((y1 - y0) / c) + 1
    e1 = T[:, 1] - T[:, 0]
    e2 = T[:, 2] - T[:, 0]
    N = np.cross(e1, e2)
    ln = np.linalg.norm(N, axis=1)
    ok = ln > 1e-12
    nz = np.zeros(len(T))
    nz[ok] = N[ok, 2] / ln[ok]
    flat = np.abs(nz) > 0.05
    # floors: cells under an up-facing triangle, at its height there
    fc, fz, _ = _cells_in_tris(T[ok & (nz > UP)], x0, y0, c, nx, ny)
    # the solid: every non-vertical triangle at cell centres, and points over walls and along every edge
    sc, sz, _ = _cells_in_tris(T[ok & flat], x0, y0, c, nx, ny)
    pts = _surface_points(T[ok & ~flat], c * 0.45)
    E = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    if len(E):
        Ln = np.linalg.norm(E[:, 1] - E[:, 0], axis=1)
        reps = np.clip(np.ceil(Ln / (c * 0.45)).astype(int), 1, 2000)
        idx = np.repeat(np.arange(len(E)), reps + 1)
        tt = np.concatenate([np.arange(r + 1) / r for r in reps])
        pe = E[idx, 0] + (E[idx, 1] - E[idx, 0]) * tt[:, None]
        pts = np.concatenate([pts, pe]) if len(pts) else pe
    pi = np.clip(((pts[:, 0] - x0) / c).astype(int), 0, nx - 1)
    pj = np.clip(((pts[:, 1] - y0) / c).astype(int), 0, ny - 1)
    inb = (pts[:, 0] >= x0) & (pts[:, 0] <= x1) & (pts[:, 1] >= y0) & (pts[:, 1] <= y1)
    allc = np.concatenate([sc, (pi * ny + pj)[inb]])
    allz = np.concatenate([sz, pts[inb, 2]])
    zlo = float(min(allz.min() if len(allz) else 0.0, fz.min() if len(fz) else 0.0)) - 10.0
    span = 4000.0
    key = np.sort(allc * span + (allz - zlo))
    # floor candidates, one per height per cell
    if not len(fc):
        return {"x0": x0, "y0": y0, "cell": c, "nx": nx, "ny": ny, "nodes": np.zeros((0, 2)), "piece": np.zeros(0, int)}
    o = np.lexsort((fz, fc))
    fc, fz = fc[o], fz[o]
    keep = np.ones(len(fc), bool)
    keep[1:] = ~((fc[1:] == fc[:-1]) & (fz[1:] - fz[:-1] < 0.05))
    fc, fz = fc[keep], fz[keep]
    # a floor with another floor less than a step above it in the same cell is inside something (the ground under a
    # stair's step box, a slab under a slab): one stands on the top one
    under = np.zeros(len(fc), bool)
    under[:-1] = (fc[1:] == fc[:-1]) & (fz[1:] - fz[:-1] < STEP)
    fc, fz = fc[~under], fz[~under]
    lo = np.searchsorted(key, fc * span + (fz + STEP - zlo))
    hi = np.searchsorted(key, fc * span + (fz + HEAD - zlo))
    free = hi == lo
    fc, fz = fc[free], fz[free]
    n = len(fc)
    # pieces: four ways round, within JOIN of height
    first = {}
    for k in range(n):
        first.setdefault(int(fc[k]), []).append(k)
    piece = np.full(n, -1, int)
    pid = 0
    for s in range(n):
        if piece[s] >= 0:
            continue
        piece[s] = pid
        q = deque([s])
        while q:
            k = q.popleft()
            ci = int(fc[k])
            i, j = divmod(ci, ny)
            z = fz[k]
            for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                ii, jj = i + di, j + dj
                if ii < 0 or jj < 0 or ii >= nx or jj >= ny:
                    continue
                for k2 in first.get(ii * ny + jj, ()):
                    if piece[k2] < 0 and abs(fz[k2] - z) <= JOIN:
                        piece[k2] = pid
                        q.append(k2)
        pid += 1
    return {"x0": x0, "y0": y0, "cell": c, "nx": nx, "ny": ny, "nodes": np.c_[fc, fz], "piece": piece}


def node_at(g: dict, p) -> int:
    """The node nearest a point (x, y, z) -- within two cells and 0.6 m of height -- or -1."""
    c, ny = g["cell"], g["ny"]
    i, j = int((p[0] - g["x0"]) / c), int((p[1] - g["y0"]) / c)
    z = p[2] if len(p) > 2 else 0.0
    nodes = g["nodes"]
    best, bk = None, -1
    for di in range(-2, 3):
        for dj in range(-2, 3):
            ci = (i + di) * ny + (j + dj)
            ks = np.nonzero(nodes[:, 0] == ci)[0] if len(nodes) else []
            for k in ks:
                dz = abs(nodes[k, 1] - z)
                if dz <= 0.6:
                    d = dz + 0.3 * (abs(di) + abs(dj))
                    if best is None or d < best:
                        best, bk = d, int(k)
    return bk


def reach(g: dict, stage: dict) -> dict:
    """Which entrances, exits and spawns stand on the entrance's piece; the area of each piece they stand on."""
    pts = [("entrance", p) for p in stage.get("entrances", [])] + [("exit", p) for p in stage.get("exits", [])] + \
          [("spawn", p) for p in stage.get("spawns", [])]
    found = [(w, p, node_at(g, p)) for w, p in pts]
    main = g["piece"][found[0][2]] if found and found[0][2] >= 0 else -1
    area = lambda pc: round(float((g["piece"] == pc).sum()) * g["cell"] ** 2, 1)
    out = {"main_piece": int(main), "main_m2": area(main) if main >= 0 else 0.0, "points": []}
    for w, p, k in found:
        pc = int(g["piece"][k]) if k >= 0 else -1
        out["points"].append({"what": w, "at": [round(float(x), 2) for x in p], "piece": pc, "piece_m2": area(pc) if pc >= 0 else 0.0,
                              "on_main": bool(pc == main and main >= 0), "no_floor": bool(k < 0)})
    out["ok"] = bool(all(q["on_main"] for q in out["points"]) and main >= 0)
    return out
