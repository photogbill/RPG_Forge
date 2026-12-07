"""places.take_in -- a built place, as a stage the game can load (BUILD 136 Part 1) -- Claude Opus, 2026-12-04.

The overnight builder (placesrun.py) leaves every place as out/places_run/<game>/<id>/: a .glb, stage.json, report.json
and pictures. Nobody can stand in that. This turns each into the files a game's stage is made of -- the same four the
29 real stages are (BUILD 34: <id>.place.json, <id>.stage.glb, <id>.things.json, and a map that says "kind": "stage") --
so the game's own stage code loads it, with no hand work. Run it again after a place is rebuilt and it is taken in again.

    python -m forge.placestakein [ids...] [--game <id>] [--project <the game's project folder>]
    (op places.take_in; the Bones page's "Take in again")

Where it writes (the game's project folder: its forge.game.json game_root + "project", or the adapter's "bones"):
    assets/bones/<id>/<id>.place.json  .stage.glb  .things.json     (the folder carries .gdignore: never imported)
    data/bones/<id>.json                                              (the map: "kind": "stage", developer-only)
    data/bones/_index.json                                            (every place: kind, name, walkable or why not)
Bones are developer-only by where they live: not data/maps, not assets/stages, so nothing that lists, counts or walks
the game's maps ever sees them. Everything about them says greybox.

How a place becomes a plan the game walks (the game's walker is a 2D layer with floors at heights, StageModel and
StageFloorModel; walls and floor come from the plan, never from a model's shape -- so the plan is made here):
  1. placeswalk.grid reads where a person can stand (0.2 m cells), and the piece the entrance is on;
  2. one storey of it: in each cell the lowest floor of that piece, joined again four ways round from the entrance --
     upper storeys are not walkable in a one-layer walker yet, and the place says how many square metres that leaves out;
  3. what stops a walker is every cell not on that storey, merged into rectangles (solids "bones_block_<n>", mat "none");
  4. floors at heights are the storey's cells merged into rectangles of one height (to 2 cm);
  5. the model: every triangle of the .glb, moved into plan space (x east, y south from the north-west corner), grouped by
     surface word as M_<word>; a word the game has no surface for is given its nearest (concrete_wall -> concrete, ...),
     and the salt words are kept as named slots (salt_floor, salt_pillar, salt_ceiling, salt_block, salt_wall) so their
     own material drops in later with no rebuild. Everything higher than 2.4 m over the walked storey (upper storeys,
     roofs, ceilings, the rock over a mine, and every wall above that height -- triangles are cut there) is
     OUTSIDE_bones__M_<word>, and the plan's one building "bones" covers the whole place, so the camera always looks in
     over walls cut low, the way the game's own rooms are seen. Textures are left out: a stage gives every surface its own by its word.
Nothing here names a game.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from collections import deque
from datetime import datetime
from pathlib import Path

import numpy as np

from . import placeswalk as W

ROOT = Path(__file__).resolve().parents[1]
log = logging.getLogger("forge.placestakein")
STOREY_CUT = 2.4          # higher than this over the walked storey is shown only from outside (never, here: always inside)
SALT = {"salt_floor", "salt_pillar", "salt_ceiling", "salt_block", "salt_wall"}
NEAREST = {"concrete_wall": "concrete", "floor_tile": "tile", "wood_siding": "siding", "metal_wall": "metal",
           "steel_grate": "metal", "roof_flat": "roof_unasked", "roof_tiles": "shingle", "roof_metal": "metal",
           "asphalt_worn": "asphalt", "block": "concrete", "adobe": "plaster", "rock": "stone", "rubble": "brick",
           "timber": "wood", "earth": "dirt", "sand": "dirt", "mud": "dirt", "tarmac": "asphalt", "glass": "glass"}
BACKGROUND = {"underground": "void", "room_and_pillar": "void"}


def _cfg():
    try:
        from . import config
        return config.load()
    except Exception:  # noqa: BLE001
        return {}


def default_game() -> str:
    from .placesrun import default_game as d
    return d()


def project_dir(game: str) -> Path | None:
    try:
        d = json.loads((ROOT / "games" / game / "forge.game.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if d.get("bones_project"):
        return Path(d["bones_project"])
    r = d.get("game_root")
    return Path(r) / "project" if r else None


def read_json(p: Path, default):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(p: Path, d) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + f".{os.getpid()}.writing")
    tmp.write_text(json.dumps(d, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    os.replace(tmp, p)


# ------------------------------------------------------------------------------------------------ pure parts
def storey(g: dict, start, prefer: str = "lowest") -> dict:
    """The walked storey: {"walk": (nx, ny) bool, "z": (nx, ny) float, "start": (i, j), "left_out_m2"} or {"why"}.
    In each cell the lowest floor of the entrance's piece (a house's ground floor), or, prefer="highest", the highest (on
    real ground: a bridge deck wins over the river and the land under it, as the stage heights it: over_land floors)."""
    k0 = W.node_at(g, start)
    if k0 < 0:
        return {"why": "no floor under the entrance"}
    nx, ny, c = g["nx"], g["ny"], g["cell"]
    nodes, piece = g["nodes"], g["piece"]
    main = piece == piece[k0]
    cells = nodes[main, 0].astype(int)
    zs = nodes[main, 1]
    Z = np.full(nx * ny, np.nan)
    o = np.argsort(-zs) if prefer != "highest" else np.argsort(zs)    # the one written last wins
    Z[cells[o]] = zs[o]
    Z = Z.reshape(nx, ny)
    walk = np.zeros((nx, ny), bool)
    si, sj = divmod(int(nodes[k0, 0]), ny)
    if np.isnan(Z[si, sj]):
        return {"why": "the entrance stands over a lower floor of its own piece"}
    walk[si, sj] = True
    q = deque([(si, sj)])
    while q:
        i, j = q.popleft()
        for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            a, b = i + di, j + dj
            if 0 <= a < nx and 0 <= b < ny and not walk[a, b] and not np.isnan(Z[a, b]) and abs(Z[a, b] - Z[i, j]) <= W.JOIN:
                walk[a, b] = True
                q.append((a, b))
    left = float(main.sum() - walk.sum()) * c * c
    return {"walk": walk, "z": Z, "start": (si, sj), "left_out_m2": round(max(0.0, left), 1)}


def rects(mask: np.ndarray, value: np.ndarray | None = None) -> list:
    """Cells merged into rectangles: [(i0, j0, i1, j1, v)] (i1, j1 exclusive). With `value`, a rectangle holds one value."""
    nx, ny = mask.shape
    out = []
    open_ = {}                          # (i0, i1, v) -> j0 of a rectangle still growing along j
    for j in range(ny + 1):
        runs = {}
        if j < ny:
            col = mask[:, j]
            vals = value[:, j] if value is not None else None
            i = 0
            while i < nx:
                if not col[i]:
                    i += 1
                    continue
                v = None if vals is None else vals[i]
                k = i + 1
                while k < nx and col[k] and (vals is None or vals[k] == v):
                    k += 1
                runs[(i, k, v)] = True
                i = k
        nxt = {}
        for key, j0 in open_.items():
            if key in runs:
                nxt[key] = j0
            else:
                out.append((key[0], j0, key[1], j, key[2]))
        for key in runs:
            if key not in nxt:
                nxt[key] = j
        open_ = nxt
    return out


def plan_rect(i0, j0, i1, j1, g) -> list:
    """Cells (i, j: x east, y north from the grid's south-west) as a plan rectangle [x, y, w, d] (y south from the north)."""
    c, ny = g["cell"], g["ny"]
    return [round(i0 * c, 3), round((ny - j1) * c, 3), round((i1 - i0) * c, 3), round((j1 - j0) * c, 3)]


def to_plan(p, g) -> list:
    """A kinds point (x east, y north) as a plan point (x east, y south from the north-west corner)."""
    return [round(float(p[0]) - g["x0"], 3), round(g["y0"] + g["ny"] * g["cell"] - float(p[1]), 3)]


def snap(p, g, walk) -> list:
    """The plan point of the walkable cell nearest a kinds point."""
    c = g["cell"]
    i, j = int((p[0] - g["x0"]) / c), int((p[1] - g["y0"]) / c)
    ii, jj = np.nonzero(walk)
    if not len(ii):
        return to_plan(p, g)
    k = int(np.argmin((ii - i) ** 2 + (jj - j) ** 2))
    return to_plan((g["x0"] + (ii[k] + 0.5) * c, g["y0"] + (jj[k] + 0.5) * c), g)


def word_of(material_name: str) -> str:
    w = (material_name or "").split("__")[-1].split(".")[0]
    if w in SALT:
        return w
    return NEAREST.get(w, w)


def clip_at(Pt, UVt, Nt, cut, words):
    """Triangles (stage space, +Y up) cut at a height each: the parts below, and the parts above (shown only from outside,
    so never, on a bones stage: the camera looks in over walls cut at 2.4 m, the way the game's own rooms are seen)."""
    y = Pt[:, :, 1]
    lo_all = y.max(1) <= cut[:, None].ravel() + 1e-6
    hi_all = y.min(1) >= cut[:, None].ravel() - 1e-6
    low = {"P": [Pt[lo_all]], "UV": [UVt[lo_all]], "N": [Nt[lo_all]], "w": [words[lo_all]]}
    high = {"P": [Pt[hi_all & ~lo_all]], "UV": [UVt[hi_all & ~lo_all]], "N": [Nt[hi_all & ~lo_all]], "w": [words[hi_all & ~lo_all]]}
    for k in np.nonzero(~lo_all & ~hi_all)[0]:
        verts = [(Pt[k, i], UVt[k, i], Nt[k, i]) for i in range(3)]
        c = cut[k]
        for keep_low, dst in ((True, low), (False, high)):
            poly = []
            for i in range(3):
                a, b = verts[i], verts[(i + 1) % 3]
                ina = (a[0][1] <= c) if keep_low else (a[0][1] >= c)
                inb = (b[0][1] <= c) if keep_low else (b[0][1] >= c)
                if ina:
                    poly.append(a)
                if ina != inb:
                    t = (c - a[0][1]) / (b[0][1] - a[0][1])
                    poly.append(tuple(a[q] + (b[q] - a[q]) * t for q in range(3)))
            for j in range(1, len(poly) - 1):
                tri = (poly[0], poly[j], poly[j + 1])
                dst["P"].append(np.array([[v[0] for v in tri]]))
                dst["UV"].append(np.array([[v[1] for v in tri]]))
                dst["N"].append(np.array([[v[2] for v in tri]]))
                dst["w"].append(np.array([words[k]]))
    cat = lambda d: {key: (np.concatenate(v) if v else np.zeros(0)) for key, v in d.items()}
    return cat(low), cat(high)


def real_ground(game: str, pid: str, row: dict, st: dict, g: dict) -> dict:
    """A place built on real ground (open_land_real): its heights as the stage's own terrain -- an .r16 over the range the
    model stands in (z 0 is the place's lowest point), placed in plan space -- and the land's height at every walk cell.
    {} for a place on ordinary ground."""
    pr = (row or {}).get("params") or {}
    if pr.get("variant") != "real" or not pr.get("ground"):
        return {}
    spec = read_json(ROOT / pr["ground"], {})
    hp = ROOT / (pr.get("heights") or f"out/places_ground/{spec.get('game', game)}/{spec.get('id', pid)}.npy")
    if not spec or not hp.exists():
        return {}
    H = np.load(hp).astype(float)
    base = float(H.min())
    Z = H - base
    W, D = [float(v) for v in spec["size_m"]]
    post = float(spec.get("post_m", 2.0))
    ny_, nx_ = Z.shape
    hi = float(Z.max()) or 1.0
    q = np.clip(np.round(Z / hi * 65535.0), 0, 65535).astype("<u2")
    c, nx, ny = g["cell"], g["nx"], g["ny"]
    origin = [round(-W / 2 - g["x0"], 3), round(g["y0"] + ny * c - D / 2, 3)]
    # the land's height at each walk cell's centre (bilinear on the grid)
    cx = g["x0"] + (np.arange(nx) + 0.5) * c
    cy = g["y0"] + (np.arange(ny) + 0.5) * c
    u = np.clip((cx + W / 2) / post, 0, nx_ - 1.0)
    v = np.clip((D / 2 - cy) / post, 0, ny_ - 1.0)
    i0, j0 = np.floor(u).astype(int), np.floor(v).astype(int)
    i1, j1 = np.minimum(i0 + 1, nx_ - 1), np.minimum(j0 + 1, ny_ - 1)
    fu, fv = (u - i0)[:, None], (v - j0)[None, :]
    a = Z[j0][:, i0].T * (1 - fu) + Z[j0][:, i1].T * fu
    b = Z[j1][:, i0].T * (1 - fu) + Z[j1][:, i1].T * fu
    zc = a * (1 - fv) + b * fv
    meta = read_json(hp.with_name(f"{spec.get('id', pid)}.ground.json"), {})
    return {"r16": q.tobytes(), "z_at_cells": zc,
            "terrain": {"height": f"{pid}.terrain.r16", "size_m": [W, D], "range_m": [0.0, round(hi, 3)], "origin_m": origin,
                        "pixels": [nx_, ny_], "surfaces": [{"word": "dirt"}, {"word": "stone"}],
                        "_why": "BUILD 136 follow-up: real ground (forge/terrain/place_ground.py); z 0 is %.2f m above sea" % base},
            "provenance": {"z0_above_sea_m": round(base, 2), "regional_slope_pct": meta.get("regional_slope_pct"),
                           "slope_eased_pct": meta.get("slope_eased_pct"), "made": meta.get("made", "")}}


# ------------------------------------------------------------------------------------------------ one place
def take_in(game: str, pid: str, project: Path, row: dict | None = None, cell: float = W.CELL) -> dict:
    """Take one built place in. Returns its line for the index."""
    t0 = time.time()
    src = ROOT / "out" / "places_run" / game / pid
    st = read_json(src / "stage.json", {})
    rep = read_json(src / "report.json", {})
    glb = src / f"{pid}.glb"
    row = row or {}
    line = {"id": pid, "kind": row.get("kind") or st.get("kind") or rep.get("kind", ""), "name": row.get("name", pid),
            "mark": row.get("mark", "") or rep.get("mark", ""), "built_by": rep.get("script", ""),
            "checks_failed": rep.get("failed_checks", []), "taken_in": datetime.now().isoformat(timespec="seconds"),
            "greybox": "greybox -- structure only, not the game"}
    if not st or not glb.exists():
        line.update(walkable=False, why="not built yet")
        return line
    from .threed.meshio import Glb
    T = W.load_tris(glb)
    g = W.grid(T, st["bounds"], cell)
    start = (st.get("entrances") or st.get("spawns") or [[0, 0, 0]])[0]
    S = storey(g, start, "highest" if ((row or {}).get("params") or {}).get("variant") == "real" else "lowest")
    if "why" in S:
        line.update(walkable=False, why=S["why"])
        return line
    walk, Z = S["walk"], S["z"]
    c, nx, ny = g["cell"], g["nx"], g["ny"]
    size = [round(nx * c, 3), round(ny * c, 3)]
    # what stops a walker, and the floors at heights
    solids = [{"id": f"bones_block_{k}", "rect": plan_rect(i0, j0, i1, j1, g), "h": 2.0, "z": 0.0, "mat": "none"}
              for k, (i0, j0, i1, j1, _) in enumerate(rects(~walk))]
    Zq = np.where(walk, np.round(np.nan_to_num(Z, nan=0.0) / 0.02) * 0.02, np.nan)
    ground = real_ground(game, pid, row or {}, st, g)
    if ground:
        # on real ground the stage takes its height from the land; a floor is kept only where the walked storey stands
        # clear of it (a bridge deck, a ramp, a raised floor): marked over_land, so it wins over the land under it
        gz = ground["z_at_cells"]
        off = walk & (np.abs(np.nan_to_num(Z, nan=0.0) - gz) > 0.25)
        Zo = np.where(off, Zq, np.nan)
        floors = [{"rect": plan_rect(i0, j0, i1, j1, g), "z": round(float(v), 2), "over_land": True}
                  for (i0, j0, i1, j1, v) in rects(off, np.nan_to_num(Zo, nan=-999.0)) if float(v) > -998]
    else:
        floors = [{"rect": plan_rect(i0, j0, i1, j1, g), "z": round(float(v), 2)}
                  for (i0, j0, i1, j1, v) in rects(walk, np.nan_to_num(Zq, nan=-999.0)) if abs(float(v)) > 0.005]
    zmin = float(np.nanmin(Z[walk]))
    # the model, in plan space, by word, the storey's own height and above it
    m = Glb.load(glb).mesh()
    P = m["P"]
    X0, Y1 = g["x0"], g["y0"] + ny * c
    Pw = np.c_[P[:, 0] - X0, P[:, 1], P[:, 2] + Y1]          # glTF (x, up, -north) -> stage (x east, up, z south)
    F = m["F"]
    names = [mm.get("name", "") for mm in m["materials"]]
    fw = np.array([word_of(names[k]) if k >= 0 else "concrete" for k in m["face_material"]])
    ground = real_ground(game, pid, row or {}, st, g)
    if ground:
        keepf = ~np.char.startswith(fw.astype(str), "terrain_")          # the stage draws its own ground (Terrain3D)
        F, fw = F[keepf], fw[keepf]
        m["face_material"] = m["face_material"][keepf]
    # the walked storey's height under each triangle (cells off the storey take the nearest storey cell's)
    fill = np.where(walk, Z, np.nan)
    for _ in range(64):
        if not np.isnan(fill).any():
            break
        pad = np.pad(fill, 1, constant_values=np.nan)
        nb = np.stack([pad[2:, 1:-1], pad[:-2, 1:-1], pad[1:-1, 2:], pad[1:-1, :-2]])
        with np.errstate(all="ignore"), __import__("warnings").catch_warnings():
            __import__("warnings").simplefilter("ignore", RuntimeWarning)
            mx = np.nanmax(nb, axis=0)
        fill = np.where(np.isnan(fill), mx, fill)
    fill = np.nan_to_num(fill, nan=zmin)
    bxy = np.c_[P[:, 0], -P[:, 2]]
    cen = bxy[F].mean(1)
    ci = np.clip(((cen[:, 0] - g["x0"]) / c).astype(int), 0, nx - 1)
    cj = np.clip(((cen[:, 1] - g["y0"]) / c).astype(int), 0, ny - 1)
    cut = fill[ci, cj] + STOREY_CUT                                  # per triangle, over the storey under it
    N = m.get("N")
    UV = m["UV"]
    Pt, UVt = Pw[F], UV[F]
    Nt = N[F] if N is not None else np.zeros_like(Pt)
    low_parts, high_parts = clip_at(Pt, UVt, Nt, cut, fw)
    out = Glb.new("RPG_Forge places.take_in (BUILD 136)")
    groups = 0
    for hi, parts in ((False, low_parts), (True, high_parts)):
        if not len(parts["P"]):
            continue
        for word in sorted(set(parts["w"].tolist())):
            sel = parts["w"] == word
            Pg, UVg, Ng = parts["P"][sel].reshape(-1, 3), parts["UV"][sel].reshape(-1, 2), parts["N"][sel].reshape(-1, 3)
            name = ("OUTSIDE_bones__" if hi else "") + f"M_{word}"
            out.add_mesh_node(Pg, np.arange(len(Pg)).reshape(-1, 3), UVg, {"name": word, "doubleSided": True}, name,
                              normals=Ng if N is not None else None)
            groups += 1
    dst = project / "assets" / "bones" / pid
    dst.mkdir(parents=True, exist_ok=True)
    gd = project / "assets" / "bones" / ".gdignore"
    if not gd.exists():
        gd.write_text("BUILD 136: the bones are read fresh from disk by the developer menu; Godot never imports them.\n")
    out.save(dst / f"{pid}.stage.glb")
    anchors = {"start": snap(start, g, walk)}
    for k, p in enumerate(st.get("spawns", [])):
        anchors[f"spawn_{k + 1}"] = snap(p, g, walk)
    for k, p in enumerate(st.get("exits", [])):
        anchors[f"exit_{k + 1}"] = snap(p, g, walk)
    plan = {"id": pid, "name": f"{line['name']} -- bones (greybox)",
            "_about": ("BUILD 136 bones: taken in by forge/placestakein.py from out/places_run (the overnight build). "
                       "Structure only: nothing is dressed, nobody is placed. Remade by places.take_in; do not edit."),
            "greybox": "Greybox says it is greybox: structure only, not the game.",
            "size": size, "background": BACKGROUND.get(line["kind"], "dirt"), "base_z": round(min(0.0, float(st["bounds"][2])) - 0.2, 2),
            "ground": [], "solids": solids, "floors": floors,
            "things": [{"id": "bones", "kind": "building", "enter": "plan-built", "label": "the whole place (bones)",
                        "footprint": [0.0, 0.0, size[0], size[1]], "rooms": [[0.0, 0.0, size[0], size[1]]]}],
            "lighting": {"lights": [], "zones": []}, "anchors": anchors, "windows": "open", "trim": False,
            "bones": {"kind": line["kind"], "walked_m2": round(float(walk.sum()) * c * c, 1), "left_out_m2": S["left_out_m2"],
                      "cell_m": c, "doors": len(st.get("doors", [])), "built_by": line["built_by"]}}
    if ground:
        (dst / f"{pid}.terrain.r16").write_bytes(ground["r16"])
        plan["terrain"] = ground["terrain"]
        plan["background"] = "dirt"
        plan["bones"]["real_ground"] = ground["provenance"]
    write_json(dst / f"{pid}.place.json", plan)
    write_json(dst / f"{pid}.things.json", {"place": pid, "name": plan["name"], "size": size, "road": "", "dust": False,
                                            "things": [], "anchors": anchors, "lights": []})
    mapd = {"id": f"bones:{pid}", "name": plan["name"], "kind": "stage", "bones": True,
            "stage": {"place": f"res://assets/bones/{pid}/{pid}", "time": "12.0"},
            "looks": {"default": "grey_morning"}, "music": "", "ambience": "", "states": {}, "status": "bones",
            "notes": "BUILD 136: a place's bones, walked from the developer menu only (Scene Select -> Bones). Greybox.",
            "entities": [{"type": "spawn", "name": "start", "anchor": "start"}]}
    write_json(project / "data" / "bones" / f"{pid}.json", mapd)
    walked = float(walk.sum()) * c * c
    # Sarah's pace (a walk, 1.4 m/s): the longest straight line across what she can walk, as seconds
    ii, jj = np.nonzero(walk)
    across = float(np.hypot((ii.max() - ii.min()) * c, (jj.max() - jj.min()) * c))
    line.update(walkable=True, why="", real_ground=bool(ground), walked_m2=round(walked, 1), left_out_m2=S["left_out_m2"], size_m=size,
                across_m=round(across, 1), across_s=round(across / 1.4, 1), blockers=len(solids), floors=len(floors),
                mesh_groups=groups, doors=len(st.get("doors", [])), upper_storeys=S["left_out_m2"] > 4.0,
                seconds=round(time.time() - t0, 1))
    return line


# ------------------------------------------------------------------------------------------------ all of them
def fresh(project: Path, game: str, pid: str, line: dict | None, after: float = 0.0) -> bool:
    """Taken in since the place was last built? (its stage model newer than the built .glb -- not the report, which the
    builder's recheck rewrites on every start)."""
    if not line or "walkable" not in line:
        return False
    rep = ROOT / "out" / "places_run" / game / pid / f"{pid}.glb"
    glb = project / "assets" / "bones" / pid / f"{pid}.stage.glb"
    try:
        return glb.stat().st_mtime >= max(rep.stat().st_mtime, after) if line.get("walkable") else False
    except OSError:
        return False


def take_in_all(game: str, ids=None, project: Path | None = None, skip_fresh: bool = False, budget_s: float = 0.0,
                after: float = 0.0) -> dict:
    project = project or project_dir(game)
    if project is None or not project.is_dir():
        raise SystemExit(f"no game project folder for {game!r} (forge.game.json game_root)")
    reg = read_json(ROOT / "games" / game / "places" / "register.json", {"places": []})
    rows = {r["id"]: r for r in reg.get("places", [])}
    built = read_json(ROOT / "games" / game / "places" / "register_built.json", {})
    idx_path = project / "data" / "bones" / "_index.json"
    idx = read_json(idx_path, {"places": {}})
    places = idx.setdefault("places", {})
    todo = ids or [r["id"] for r in reg.get("places", []) if r.get("build")]
    t0 = time.time()
    left = []
    for pid in todo:
        if budget_s and time.time() - t0 > budget_s:
            left.append(pid)
            continue
        if skip_fresh and fresh(project, game, pid, places.get(pid), after):
            continue
        b = built.get(pid) or {}
        if b.get("state") != "built":
            places[pid] = {"id": pid, "kind": rows.get(pid, {}).get("kind", ""), "name": rows.get(pid, {}).get("name", pid),
                           "walkable": False, "why": "not built yet" if not b else f"build {b.get('state')}: {b.get('why', '')}"}
            continue
        try:
            places[pid] = take_in(game, pid, project, rows.get(pid))
        except Exception as ex:  # noqa: BLE001 -- one place's fault never stops the rest
            places[pid] = {"id": pid, "kind": rows.get(pid, {}).get("kind", ""), "name": rows.get(pid, {}).get("name", pid),
                           "walkable": False, "why": f"take-in failed: {type(ex).__name__}: {ex}"}
        log.info("TAKE %s %s", pid, "walkable" if places[pid].get("walkable") else places[pid].get("why"))
        _write_index(idx, idx_path, game)                 # after every place: a stopped run keeps what it did
    _write_index(idx, idx_path, game)
    idx["left"] = left
    return idx


def _write_index(idx: dict, idx_path: Path, game: str) -> None:
    places = idx.get("places", {})
    idx.update({"_about": "BUILD 136: every built place's bones as the game's developer menu lists them (Scene Select -> "
                          "Bones). Made by forge/placestakein.py; do not edit. Greybox: structure only, not the game.",
                "written": datetime.now().isoformat(timespec="seconds"), "game": game,
                "count": len(places), "walkable": sum(1 for p in places.values() if p.get("walkable"))})
    write_json(idx_path, {k: v for k, v in idx.items() if k != "left"})


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m forge.placestakein")
    ap.add_argument("ids", nargs="*")
    ap.add_argument("--game", default="")
    ap.add_argument("--project", default="")
    ap.add_argument("--skip-fresh", action="store_true", help="leave out places taken in since they were last built")
    ap.add_argument("--budget-s", type=float, default=0.0, help="stop starting new places after this many seconds")
    ap.add_argument("--after", type=float, default=0.0, help="with --skip-fresh: a take-in older than this (epoch seconds) is stale")
    a = ap.parse_args(argv)
    if (ROOT / "logs").is_dir():
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s",
                            handlers=[logging.FileHandler(ROOT / "logs" / "places_takein.log", encoding="utf-8")])
    game = a.game or default_game()
    idx = take_in_all(game, a.ids or None, Path(a.project) if a.project else None, a.skip_fresh, a.budget_s, a.after)
    print(f"bones taken in: {idx['walkable']} walkable of {idx['count']}" + (f"; {len(idx['left'])} left for the next run" if idx.get("left") else ""))
    for p in idx["places"].values():
        if not p.get("walkable") and (not a.ids or p["id"] in a.ids):
            print(f"  not walkable: {p['id']}: {p.get('why')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
