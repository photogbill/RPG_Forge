"""House, version 3 (BUILD 144 Part 3) -- Claude Opus, 2026-12-07. Version 2 exactly, with one plan added:
plan "three_houses" -- three small detached one-storey houses around a road, two on one side and one across from them,
each with its front door facing the road (the layout of a story map that had three safe houses round a road, which
the apartment plan had made into one block). Each house: a raised floor on its foundation, a front room off the door,
a back room and a small kitchen, a back door, windows, a gable roof, front steps and a path to the road. One storey.
No people, no dressing, no words. Nothing here names a game. Every other plan is version 2's exactly.

--- version 2's own note ---
House, version 2 (BUILD 136 Part 0) -- Claude Opus, 2026-12-04. Version 1 with one fault mended: the hole in the
upper floor was cut 2 cm longer than the stair, so a 2 cm slot lay between the top step and the landing. Nobody would
notice it on foot, but the walk check samples the floor every 0.35 m, and on the place it failed (borne_old_house,
new_orleans_inn, 2026-12-04) its row of samples fell through that slot to the floor below: the upstairs spawn was cut
off. Here the landing's floor starts exactly where the top step ends (the slots beside the stair stay: one climbs
along them, never across). Everything else is version 1 exactly.

--- version 1's own note ---
House and rooms, version 1 (BUILD 134 Part 1) -- Claude Opus, the forge lane, 2026-12-04. A rule script for Blender 5.x.

The structure of an ordinary home from parameters: plan (farmhouse | two_storey | ranch | apartment), storeys, porch
(none | stoop | full | wraparound), region (wood | brick | block | adobe), seed. A raised floor on its foundation, outer
walls with real door and window openings, rooms that connect through doorways, a stair with its hole in the floor above,
a porch with steps, a pitched roof; the lot, a path and the road. An apartment is one floor of a block: two flats off a
corridor, with the block's stair core. No people, no dressing, no words. Nothing here names a game.

    blender --background --factory-startup --python house_v1.py -- --spec <spec.json> --out <folder>
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common_v1 as C  # noqa: E402

WALL = {"wood": "wood_siding", "brick": "brick", "block": "block", "adobe": "adobe", "block_desert": "adobe"}


def outer(P, x0, y0, x1, y1, z, h, t, word, ops):
    """Four outer walls; ops: {'s'|'n'|'w'|'e': [(a, b, bottom, top)]} measured from the west / south end."""
    P.wall(x0, y0, x1, y0, z, h, t, word, ops.get("s", []))
    P.wall(x0, y1, x1, y1, z, h, t, word, ops.get("n", []))
    P.wall(x0, y0, x0, y1, z, h, t, word, ops.get("w", []))
    P.wall(x1, y0, x1, y1, z, h, t, word, ops.get("e", []))


def win_row(L, avoid, n, sill=0.85, top=2.15, w=1.0):
    out = []
    step = L / (n + 1)
    for k in range(1, n + 1):
        a, b = step * k - w / 2, step * k + w / 2
        if all(b < o[0] - 0.35 or a > o[1] + 0.35 for o in avoid):
            out.append((a, b, sill, top))
    return out


def build(P: C.Place):
    pr, r = P.params, P.rng
    plan = pr.get("plan") or "two_storey"
    if plan == "apartment":
        return build_apartment(P)
    if plan == "three_houses":
        return build_three_houses(P)
    region = pr.get("region") or "wood"
    wall = WALL.get(region, "wood_siding")
    t = 0.3 if region in ("brick", "block", "adobe") else 0.2
    storeys = int(pr.get("storeys") or (1 if plan == "ranch" else 2))
    porch = pr.get("porch") or ("wraparound" if plan == "ranch" else "full")
    jit = lambda a, b: round(r.uniform(a, b), 1)   # noqa: E731
    if plan == "ranch":
        W, D = jit(16, 22), jit(9, 12)
    elif plan == "farmhouse":
        W, D = jit(10, 13.5), jit(10, 12)
    else:
        W, D = jit(9, 12.5), jit(9.5, 11.5)
    found = round(r.uniform(0.45, 0.75), 2)          # the floor stands on its foundation
    hh = round(r.uniform(2.6, 2.9), 2)
    x0, x1 = -W / 2 + r.uniform(-1.5, 1.5), 0.0
    x1 = x0 + W
    y0, y1 = 0.0, D
    setback = jit(8, 14)
    # lot and road
    road_y1 = -setback
    road_y0 = road_y1 - (6.5 if plan != "farmhouse" else 5.0)
    rw = "asphalt_worn" if plan != "farmhouse" else "gravel"
    P.ground(-40, road_y0, 40, road_y1, rw)
    P.ground(-40, road_y1, 40, D + 14, "grass")
    road_mid = (road_y0 + road_y1) / 2
    P.entrances.append((x0 + W / 2, road_mid, 0.0))
    P.exits += [(-38.0, road_mid, 0.0), (38.0, road_mid, 0.0)]
    P.box(x0, y0, 0, x1, y1, found, "concrete" if region != "brick" else "brick")      # foundation and floor deck
    floor = "wood_floor"
    P.box(x0 + t / 2, y0 + t / 2, found - 0.02, x1 - t / 2, y1 - t / 2, found, floor)
    z0 = found
    # ---- ground floor plan: a hall north-south with the stair (or a hall east-west on a ranch)
    fd = round(W / 2 + r.uniform(-1.0, 1.0) - 0.5, 2)                              # the front door, measured from the west
    ops = {"s": [(fd, fd + 1.0, 0.0, 2.1)], "n": [], "w": [], "e": []}
    P.door(x0 + fd + 0.5, y0, z0, 0, -1, 1.0, 2.1, "front door")
    bd = round(W * r.uniform(0.2, 0.35), 2)
    ops["n"].append((bd, bd + 0.95, 0.0, 2.1))
    P.door(x0 + bd + 0.475, y1, z0, 0, 1, 0.95, 2.1, "back door")
    ops["s"] += win_row(W, ops["s"], max(2, int(W // 2.8)))
    ops["n"] += win_row(W, ops["n"], max(2, int(W // 3.2)))
    ops["w"] += win_row(D, [], max(1, int(D // 3.5)))
    ops["e"] += win_row(D, [], max(1, int(D // 3.5)))
    outer(P, x0, y0, x1, y1, z0, hh, t, wall, ops)
    hall_x0, hall_x1 = x0 + fd - 0.6, x0 + fd + 1.6
    if plan == "ranch":
        # living + kitchen west of the hall, bedrooms and a bath east of it along a corridor to the north
        P.wall(hall_x0, y0, hall_x0, y1, z0, hh, 0.12, "plaster", [(1.2, 2.6, 0.0, 2.1), (D - 3.4, D - 2.4, 0.0, 2.1)])
        P.door(hall_x0, y0 + 1.9, z0, -1, 0, 1.4, 2.1, "living")
        P.door(hall_x0, y1 - 2.9, z0, -1, 0, 1.0, 2.1, "kitchen")
        P.wall(x0, y0 + D * 0.55, hall_x0, y0 + D * 0.55, z0, hh, 0.12, "plaster", [(1.0, 2.4, 0.0, 2.1)])
        P.door(x0 + 1.7, y0 + D * 0.55, z0, 0, 1, 1.4, 2.1, "living to kitchen")
        cy = y0 + D - 2.2                                                          # a corridor east along the north side
        P.wall(hall_x1, y0, hall_x1, cy, z0, hh, 0.12, "plaster", [(0.8, 1.8, 0.0, 2.1)])
        P.door(hall_x1, y0 + 1.3, z0, 1, 0, 1.0, 2.1, "bedroom 1")
        rest = x1 - hall_x1
        nb = 3 if rest > 9 else 2
        bw = rest / nb
        for k in range(1, nb):
            P.wall(hall_x1 + k * bw, y0, hall_x1 + k * bw, cy, z0, hh, 0.12, "plaster")
        P.wall(hall_x1, cy, x1, cy, z0, hh, 0.12, "plaster",
               [(k * bw + 0.6, k * bw + 1.5, 0.0, 2.1) for k in range(1, nb)])
        for k in range(1, nb):
            P.door(hall_x1 + k * bw + 1.05, cy, z0, 0, -1, 0.9, 2.1, f"bedroom {k + 1}")
        P.room("hall", hall_x0, y0, hall_x1, y1, z0, hh)
        P.room("living", x0, y0, hall_x0, y0 + D * 0.55, z0, hh)
        P.room("kitchen", x0, y0 + D * 0.55, hall_x0, y1, z0, hh)
        P.room("corridor", hall_x1, cy, x1, y1, z0, hh)
        for k in range(nb):
            P.room(f"bedroom {k + 1}", hall_x1 + k * bw, y0, hall_x1 + (k + 1) * bw, cy, z0, hh)
        P.spawns.append((x1 - bw / 2, y0 + 1.5, z0))
        ztop = z0 + hh
    else:
        # the stair runs up the hall's east side, so the east rooms open off the hall before it starts (the parlour)
        # and through the parlour (the kitchen)
        P.wall(hall_x0, y0, hall_x0, y1, z0, hh, 0.12, "plaster", [(1.6, 2.6, 0.0, 2.1), (D - 2.8, D - 1.8, 0.0, 2.1)])
        P.wall(hall_x1, y0, hall_x1, y1, z0, hh, 0.12, "plaster", [(0.25, 1.15, 0.0, 2.1)])
        P.door(hall_x0, y0 + 2.1, z0, -1, 0, 1.0, 2.1, "front room")
        P.door(hall_x0, y1 - 2.3, z0, -1, 0, 1.0, 2.1, "back room")
        P.door(hall_x1, y0 + 0.7, z0, 1, 0, 0.9, 2.1, "parlour")
        ym = y0 + D * r.uniform(0.48, 0.58)
        P.wall(x0, ym, hall_x0, ym, z0, hh, 0.12, "plaster")
        P.wall(hall_x1, ym, x1, ym, z0, hh, 0.12, "plaster", [(0.6, 1.5, 0.0, 2.1)])
        P.door(hall_x1 + 1.05, ym, z0, 0, 1, 0.9, 2.1, "kitchen")
        for nm, rect in (("living", (x0, y0, hall_x0, ym)), ("dining", (x0, ym, hall_x0, y1)),
                         ("parlour", (hall_x1, y0, x1, ym)), ("kitchen", (hall_x1, ym, x1, y1)), ("hall", (hall_x0, y0, hall_x1, y1))):
            P.room(nm, *rect, z0, hh)
        P.counter(x1 - 0.8, ym + 0.6, x1 - 0.2, y1 - 0.6, z0, "wood", 0.92)
        ztop = z0 + hh
        if storeys >= 2:
            z1 = z0 + hh + 0.3
            sx = hall_x0 + 1.15                                                      # the stair: 1 m wide on the hall's east side
            sy0 = y0 + 1.2
            top = P.stair(sx, sy0, "+y", 1.0, z0, z1, "wood")
            hole = (sx - 0.02, sy0 - 0.02, sx + 1.02, top[1])   # BUILD 136: the landing meets the top step (no slot)
            P.box(x0, y0, z1 - 0.3, hole[0], y1, z1, floor)
            P.box(hole[2], y0, z1 - 0.3, x1, y1, z1, floor)
            P.box(hole[0], y0, z1 - 0.3, hole[2], hole[1], z1, floor)
            P.box(hole[0], hole[3], z1 - 0.3, hole[2], y1, z1, floor)
            P.box(sx - 0.07, sy0, z1, sx - 0.02, hole[3], z1 + 0.95, "wood")
            up = {"s": win_row(W, [], max(2, int(W // 2.8))), "n": win_row(W, [], max(2, int(W // 3.2))),
                  "w": win_row(D, [], max(1, int(D // 3.5))), "e": win_row(D, [], max(1, int(D // 3.5)))}
            outer(P, x0, y0, x1, y1, z1, hh, t, wall, up)
            # west: two bedrooms off the hall; east: the stair's hole runs up the hall, so the east rooms open off it
            # north of the hole, and the wall between them stands north of the hole too
            he = hole[3] - y0
            py = y0 + he + 1.3
            P.wall(hall_x0, y0, hall_x0, y1, z1, hh, 0.12, "plaster", [(1.0, 1.9, 0.0, 2.1), (D - 2.0, D - 1.1, 0.0, 2.1)])
            P.door(hall_x0, y0 + 1.45, z1, -1, 0, 0.9, 2.1, "bedroom")
            P.door(hall_x0, y1 - 1.55, z1, -1, 0, 0.9, 2.1, "bedroom")
            P.wall(hall_x1, y0, hall_x1, y1, z1, hh, 0.12, "plaster", [(he + 0.15, he + 1.05, 0.0, 2.1), (he + 1.55, he + 2.45, 0.0, 2.1)])
            P.door(hall_x1, y0 + he + 0.6, z1, 1, 0, 0.9, 2.1, "bedroom")
            P.door(hall_x1, y0 + he + 2.0, z1, 1, 0, 0.9, 2.1, "bath")
            P.wall(x0, y0 + D / 2, hall_x0, y0 + D / 2, z1, hh, 0.12, "plaster")
            P.wall(hall_x1, py, x1, py, z1, hh, 0.12, "plaster")
            for nm, rect in (("bedroom 1", (x0, y0, hall_x0, y0 + D / 2)), ("bedroom 2", (x0, y0 + D / 2, hall_x0, y1)),
                             ("bedroom 3", (hall_x1, y0, x1, py)), ("bath", (hall_x1, py, x1, y1)),
                             ("upper hall", (hall_x0, y0, hall_x1, y1))):
                P.room(nm, *rect, z1, hh)
            P.spawns.append((x0 + 1.4, y0 + 1.4, z1))
            P.views.append(((hall_x0 + 0.6, y1 - 0.8, z1 + 1.6), (hall_x0 + 0.6, y0 + 1.0, z1 + 0.8)))
            ztop = z1 + hh
    P.spawns.append((x0 + fd + 0.5, y0 + 1.0, z0))
    pitch = r.uniform(30, 42) if plan == "farmhouse" else r.uniform(22, 34)
    roofw = "roof_metal" if (plan == "farmhouse" and r.random() < 0.6) else "roof_tiles"
    P.gable_roof(x0, y0, x1, y1, ztop, pitch, 0.45, roofw, wall, ridge="x" if W >= D else "y")
    # ---- porch, steps, the back stoop, the path
    if porch in ("full", "wraparound", "stoop"):
        pd_ = 1.4 if porch == "stoop" else round(r.uniform(2.0, 2.8), 2)
        px0, px1 = (x0 + fd - 0.8, x0 + fd + 1.8) if porch == "stoop" else (x0, x1)
        P.box(px0, y0 - pd_, 0, px1, y0, found, "wood")
        if porch == "wraparound":
            P.box(x1, y0 - pd_, 0, x1 + pd_, y1 * 0.7, found, "wood")
        if porch != "stoop":
            pz = found + 2.6
            for k in range(int((px1 - px0) // 2.6) + 1):
                x = min(px1 - 0.15, px0 + k * 2.6)
                P.box(x, y0 - pd_, found, x + 0.15, y0 - pd_ + 0.15, pz, "wood")
            P.box(px0 - 0.2, y0 - pd_ - 0.3, pz, px1 + (pd_ + 0.2 if porch == "wraparound" else 0.2), y0, pz + 0.12, roofw)
            if porch == "wraparound":
                P.box(x1, y0, pz, x1 + pd_ + 0.2, y1 * 0.7, pz + 0.12, roofw)
                for k in range(int((y1 * 0.7) // 2.6) + 1):
                    y = min(y1 * 0.7 - 0.15, k * 2.6)
                    P.box(x1 + pd_ - 0.15, y, found, x1 + pd_, y + 0.15, pz, "wood")
            P.lamps.append(((px0 + px1) / 2, y0 - pd_ / 2, found + 2.3, 80.0, (1.0, 0.85, 0.65)))
        n = math.ceil(found / 0.19)
        sx = x0 + fd - 0.2
        P.stair(sx, y0 - pd_ - n * 0.28, "+y", 1.4, 0.0, found, "wood", rise=found / n)
        path_y1 = y0 - pd_ - n * 0.28
    else:
        n = math.ceil(found / 0.19)
        P.box(x0 + fd - 0.2, y0 - 1.2, 0, x0 + fd + 1.2, y0, found, "concrete")
        P.stair(x0 + fd - 0.2, y0 - 1.2 - n * 0.28, "+y", 1.4, 0.0, found, "concrete", rise=found / n)
        path_y1 = y0 - 1.2 - n * 0.28
    P.box(x0 + fd - 0.2, road_y1, 0, x0 + fd + 1.2, path_y1, 0.03, "concrete")      # the front path
    nb = math.ceil(found / 0.19)
    P.box(x0 + bd - 0.2, y1, 0, x0 + bd + 1.15, y1 + 1.2, found, "concrete")        # the back stoop and its steps
    P.stair(x0 + bd - 0.2, y1 + 1.2 + nb * 0.28, "-y", 1.35, 0.0, found, "concrete", rise=found / nb)
    P.views.insert(0, ((x0 + W * 0.25, road_y1 + 1.0, 1.6), (x0 + W / 2, y0 + D / 2, 2.5)))
    P.views.append(((x0 + fd + 0.5, y0 + 0.8, z0 + 1.6), (x0 + fd + 0.5, y1 - 1.0, z0 + 1.2)))
    P.views.append(((x0 + 0.8, y0 + 0.8, z0 + 1.6), (hall_x0, y0 + D * 0.5, z0 + 1.0)))
    P.signature.update({"plan": plan, "region": region, "w": W, "d": D, "storeys": storeys, "porch": porch, "roof": roofw})


def build_apartment(P):
    """One floor of a block of flats: the street door into the stair core, a corridor, two flats each side of it."""
    r = P.rng
    region = P.params.get("region") or "brick"
    wall = WALL.get(region, "brick")
    W, D = round(r.uniform(18, 24), 1), round(r.uniform(12, 14), 1)
    x0, x1, y0, y1 = -W / 2, W / 2, 0.0, D
    hh, t, fl = 2.8, 0.4, 0.3
    P.ground(-40, -14, 40, -6, "asphalt_worn")
    P.ground(-40, -6, 40, D + 10, "concrete")
    P.entrances.append((0.0, -10.0, 0.0))
    P.exits += [(-38.0, -10.0, 0.0), (38.0, -10.0, 0.0)]
    P.box(x0, y0, 0, x1, y1, fl, "concrete")
    core_w = 3.4
    cx0 = -core_w / 2 + r.uniform(-2, 2)
    cx1 = cx0 + core_w
    cy = D / 2
    ops = {"s": [(cx0 - x0 + 1.0, cx0 - x0 + 2.4, 0.0, 2.2)]}
    P.door(cx0 + 1.7, y0, fl, 0, -1, 1.4, 2.2, "street door")
    ops["s"] += win_row(W, ops["s"], int(W // 2.6))
    ops["n"] = win_row(W, [], int(W // 2.6))
    ops["w"] = win_row(D, [], 3)
    ops["e"] = win_row(D, [], 3)
    outer(P, x0, y0, x1, y1, fl, hh, t, wall, ops)
    # the core (entry and the stair going up: its upper floors are not built here) and the corridor east-west
    P.wall(cx0, y0, cx0, cy - 1.0, fl, hh, 0.2, "plaster")
    P.wall(cx1, y0, cx1, cy - 1.0, fl, hh, 0.2, "plaster")
    P.marks.append({"what": "stair core (the floors above are not built in this version)", "rect": [round(cx0, 2), 0.0, round(cx1, 2), round(cy - 1.0, 2)]})
    P.wall(x0, cy - 1.0, x1, cy - 1.0, fl, hh, 0.2, "plaster",
           [(cx0 - x0 + 0.2, cx0 - x0 + 1.6, 0.0, 2.1), (1.5, 2.5, 0.0, 2.1), (W - 2.5, W - 1.5, 0.0, 2.1)])
    P.wall(x0, cy + 1.0, x1, cy + 1.0, fl, hh, 0.2, "plaster", [(2.5, 3.5, 0.0, 2.1), (W - 3.5, W - 2.5, 0.0, 2.1)])
    P.door(cx0 + 0.9, cy - 1.0, fl, 0, -1, 1.4, 2.1, "core to corridor")
    for nm, xx, yy, ny in (("flat 1", x0 + 2.0, cy - 1.0, -1), ("flat 2", x1 - 2.0, cy - 1.0, -1),
                           ("flat 3", x0 + 3.0, cy + 1.0, 1), ("flat 4", x1 - 3.0, cy + 1.0, 1)):
        P.door(xx, yy, fl, 0, ny, 1.0, 2.1, nm)
    P.room("corridor", x0, cy - 1.0, x1, cy + 1.0, fl, hh)
    P.room("core", cx0, y0, cx1, cy - 1.0, fl, hh)
    for k, (fx0, fx1, fy0, fy1) in enumerate(((x0, cx0, y0, cy - 1.0), (cx1, x1, y0, cy - 1.0),
                                              (x0, 0.0, cy + 1.0, y1), (0.0, x1, cy + 1.0, y1))):
        # each flat: a living room on the outside wall, a bedroom, a bath (doors through its own partitions)
        ym = (fy0 + fy1) / 2
        P.wall(fx0, ym, fx1, ym, fl, hh, 0.12, "plaster", [(0.8, 1.7, 0.0, 2.1)])
        P.door(fx0 + 1.25, ym, fl, 0, 1 if fy0 < cy else -1, 0.9, 2.1, "bedroom")
        P.room(f"flat {k + 1} living", fx0, fy0 if fy0 > cy else ym, fx1, fy1 if fy0 > cy else fy1, fl, hh)
        P.room(f"flat {k + 1} bedroom", fx0, fy0 if fy0 < cy else ym, fx1, ym if fy0 < cy else fy1, fl, hh)
    P.wall(0.0, cy + 1.0, 0.0, y1, fl, hh, 0.2, "plaster")
    P.flat_roof(x0, y0, x1, y1, fl + hh, "concrete", parapet=0.0)
    P.spawns.append((cx0 + 1.7, y0 + 1.0, fl))
    P.spawns.append((x1 - 2.0, y0 + 1.5, fl))
    P.views += [((0.0, -9.0, 1.6), (0.0, D / 2, 3.0)), ((x0 + 1.0, cy, fl + 1.6), (x1, cy, fl + 1.2)),
                ((x1 - 1.0, y0 + 1.0, fl + 1.6), (x1 - 3, cy - 1.5, fl + 1.2))]
    P.signature.update({"plan": "apartment", "region": region, "w": W, "d": D, "storeys": 1})


def small_house(P, x0, y0, W, D, front, name, region, r):
    """One small one-storey house on the rectangle (x0, y0)-(x0+W, y0+D). front: 's' (door on the south wall, the road
    south of it) or 'n'. Rooms: front room across the front, back room and kitchen behind it. Returns (door_x, step_y)
    where the path to the road starts."""
    wall = WALL.get(region, "brick")
    t = 0.3 if region in ("brick", "block", "adobe") else 0.2
    x1, y1 = x0 + W, y0 + D
    n = r.choice((2, 3))                                     # the floor height is whole steps of 16-19 cm (the scale check)
    found = round(n * r.uniform(0.16, 0.19), 3)
    hh = round(r.uniform(2.5, 2.7), 2)
    P.box(x0, y0, 0, x1, y1, found, "concrete")
    P.box(x0 + t / 2, y0 + t / 2, found - 0.02, x1 - t / 2, y1 - t / 2, found, "wood_floor")
    z0 = found
    fd = round(W * r.uniform(0.35, 0.55), 2)                 # the front door, from the west end
    bd = round(W * r.uniform(0.15, 0.3), 2)                  # the back door
    fwall, bwall = (front, "n" if front == "s" else "s")
    fy, by = (y0, y1) if front == "s" else (y1, y0)
    out_f = -1 if front == "s" else 1
    ops = {"s": [], "n": [], "w": [], "e": []}
    ops[fwall].append((fd, fd + 1.0, 0.0, 2.1))
    ops[bwall].append((bd, bd + 0.9, 0.0, 2.1))
    P.door(x0 + fd + 0.5, fy, z0, 0, out_f, 1.0, 2.1, f"{name} front door")
    P.door(x0 + bd + 0.45, by, z0, 0, -out_f, 0.9, 2.1, f"{name} back door")
    ops[fwall] += win_row(W, ops[fwall], max(2, int(W // 2.8)))
    ops[bwall] += win_row(W, ops[bwall], max(1, int(W // 3.4)))
    ops["w"] += win_row(D, [], max(1, int(D // 3.5)))
    ops["e"] += win_row(D, [], max(1, int(D // 3.5)))
    outer(P, x0, y0, x1, y1, z0, hh, t, wall, ops)
    # the partition between the front room and the rooms behind, with a doorway; then back room | kitchen
    depth_front = round(D * r.uniform(0.45, 0.55), 2)
    ym = y0 + depth_front if front == "s" else y1 - depth_front
    xk = x0 + round(W * r.uniform(0.5, 0.62), 2)              # back room west of xk, kitchen east of it
    pd = round(min(max(0.6, (xk - x0) - 1.6), W - 1.8), 2)   # doorway into the back room, west of the kitchen wall
    P.wall(x0, ym, x1, ym, z0, hh, 0.12, "plaster", [(pd, pd + 0.9, 0.0, 2.1), ((xk - x0) + 0.5, (xk - x0) + 1.4, 0.0, 2.1)])
    P.door(x0 + pd + 0.45, ym, z0, 0, -out_f, 0.9, 2.1, f"{name} back room")
    P.door(xk + 0.95, ym, z0, 0, -out_f, 0.9, 2.1, f"{name} kitchen")
    yb0, yb1 = (ym, y1) if front == "s" else (y0, ym)
    P.wall(xk, yb0, xk, yb1, z0, hh, 0.12, "plaster")
    P.room(f"{name} front room", x0, min(fy, ym), x1, max(fy, ym), z0, hh)
    P.room(f"{name} back room", x0, yb0, xk, yb1, z0, hh)
    P.room(f"{name} kitchen", xk, yb0, x1, yb1, z0, hh)
    P.counter(x1 - 0.75, yb0 + 0.4, x1 - 0.15, yb1 - 0.4, z0, "wood", 0.92)
    P.gable_roof(x0, y0, x1, y1, z0 + hh, r.uniform(28, 38), 0.4, "roof_metal" if r.random() < 0.6 else "roof_tiles",
                 wall, ridge="x" if W >= D else "y")
    # front steps (out towards the road) and a back step
    sx = x0 + fd - 0.2
    if front == "s":
        P.box(sx, y0 - 1.0, 0, sx + 1.4, y0, found, "concrete")
        P.stair(sx, y0 - 1.0 - n * 0.28, "+y", 1.4, 0.0, found, "concrete", rise=found / n)
        step_y = y0 - 1.0 - n * 0.28
        P.box(x0 + bd - 0.2, y1, 0, x0 + bd + 1.1, y1 + 1.0, found, "concrete")
        P.stair(x0 + bd - 0.2, y1 + 1.0 + n * 0.28, "-y", 1.3, 0.0, found, "concrete", rise=found / n)
    else:
        P.box(sx, y1, 0, sx + 1.4, y1 + 1.0, found, "concrete")
        P.stair(sx, y1 + 1.0 + n * 0.28, "-y", 1.4, 0.0, found, "concrete", rise=found / n)
        step_y = y1 + 1.0 + n * 0.28
        P.box(x0 + bd - 0.2, y0 - 1.0, 0, x0 + bd + 1.1, y0, found, "concrete")
        P.stair(x0 + bd - 0.2, y0 - 1.0 - n * 0.28, "+y", 1.3, 0.0, found, "concrete", rise=found / n)
    P.spawns.append((x0 + fd + 0.5, fy - out_f * 1.0, z0))
    P.views.append(((x0 + fd + 0.5, fy - out_f * 0.8, z0 + 1.6), (x0 + fd + 0.5, ym - out_f * 1.0, z0 + 1.2)))
    return (x0 + fd - 0.2, step_y, found)


def build_three_houses(P):
    """Three small detached houses around a road: two north of it, one south between them, every front door on the road."""
    r = P.rng
    region = P.params.get("region") or "brick"
    road_y0, road_y1 = -4.0, 4.0
    P.ground(-42, road_y0, 42, road_y1, "asphalt_worn")
    P.ground(-42, -26, 42, road_y0, "dirt")
    P.ground(-42, road_y1, 42, 26, "dirt")
    P.entrances.append((0.0, 0.0, 0.0))
    P.exits += [(-40.0, 0.0, 0.0), (40.0, 0.0, 0.0)]
    P.spawns.append((0.0, 0.0, 0.0))
    houses = []
    for k, (cx, side) in enumerate(((-24.0 + r.uniform(-2, 2), "north"), (24.0 + r.uniform(-2, 2), "north"),
                                    (r.uniform(-3, 3), "south"))):
        W, D = round(r.uniform(7.5, 9.5), 1), round(r.uniform(6.5, 8.0), 1)
        setback = round(r.uniform(5.0, 8.0), 1)
        name = f"safe house {k + 1}"
        if side == "north":
            x0, y0 = cx - W / 2, road_y1 + setback
            px, py, _ = small_house(P, x0, y0, W, D, "s", name, region, r)
            P.box(px, road_y1, 0, px + 1.4, py, 0.03, "concrete")          # the path to the road
        else:
            x0, y0 = cx - W / 2, road_y0 - setback - D
            px, py, _ = small_house(P, x0, y0, W, D, "n", name, region, r)
            P.box(px, py, 0, px + 1.4, road_y0, 0.03, "concrete")
        houses.append({"name": name, "rect": [round(x0, 2), round(y0, 2), round(x0 + W, 2), round(y0 + D, 2)], "side": side})
        P.marks.append({"what": name, "rect": houses[-1]["rect"]})
    P.views.insert(0, ((0.0, -2.0, 1.7), (-24.0, 10.0, 2.0)))
    P.views.insert(1, ((0.0, 2.0, 1.7), (0.0, -12.0, 2.0)))
    P.signature.update({"plan": "three_houses", "region": region, "houses": houses, "storeys": 1})


if __name__ == "__main__":
    spec, out = C.start()
    P = C.Place(spec, out)
    build(P)
    P.finish()
