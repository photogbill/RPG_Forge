"""Roadside service, version 4 (BUILD 136 Part 0) -- Claude Opus, 2026-12-04. Version 3 with one fault mended: the hole in the
upper floor was cut 5 cm longer than the stair, so a 5 cm slot lay between the top step and the landing. Nobody would
notice it on foot, but the walk check samples the floor every 0.35 m, and on the place it failed (borne_old_house,
new_orleans_inn, 2026-12-04) its row of samples fell through that slot to the floor below: the upstairs spawn was cut
off. Here the landing's floor starts exactly where the top step ends (the slots beside the stair stay: one climbs
along them, never across). Everything else is version 3 exactly.

--- version 3's own note ---
Roadside service, version 3 (BUILD 134 Part 1) -- v3: a small inn's upper east rooms open off the hall north of the stair's
hole (v2 put a door over it: new_orleans_inn). Version 2 notes follow.
Roadside service, version 2 (BUILD 134 Part 1) -- Claude Opus, the forge lane, 2026-12-04. v2: a diner's booths
never stand in front of its door (v1 put one there at el_paso_diner). Otherwise the same as version 1. A rule script for Blender 5.x.

The structure of a gas station, a general store, a parts counter, a diner, a strip motel or a small inn, from parameters:
template (gas_station | general_store | diner | motel_strip | inn_small), region (wood | brick | adobe | block | metal |
block_desert: what the walls are made of), era_built (a year: older places are smaller, with small windows and pitched
roofs; newer ones have storefront glass and flat roofs), storeys, seed (footprint, door, canopy and sign vary with it).
Built on a lot facing a road to its south: road, lot, building with real openings, rooms that connect, a canopy on posts
over the pump islands, a blank sign frame (words come from the town's lane), a walkway and stair for a two-storey motel.
No people, no dressing, no words. Nothing here names a game.

    blender --background --factory-startup --python roadside_service_v1.py -- --spec <spec.json> --out <folder>
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common_v1 as C  # noqa: E402

WALL = {"wood": "wood_siding", "brick": "brick", "adobe": "adobe", "block": "block", "block_desert": "adobe",
        "metal": "metal_wall"}


def build(P: C.Place):
    pr = P.params
    r = P.rng
    tpl = pr.get("template") or "general_store"
    region = pr.get("region") or "block"
    era = int(pr.get("era_built") or 1970)
    storeys = int(pr.get("storeys") or (2 if tpl in ("motel_strip", "inn_small") else 1))
    wall = WALL.get(region, "block")
    t_out = 0.45 if region == "adobe" else (0.3 if region in ("brick", "block", "block_desert") else 0.2)
    h = round(3.2 + (0.4 if era < 1950 else 0.0) + r.uniform(-0.1, 0.2), 2)
    pitched = (region in ("wood", "metal")) or (era < 1950 and region != "adobe")
    glass_front = era >= 1965 and tpl in ("general_store", "gas_station", "diner")
    jit = lambda a, b: round(r.uniform(a, b), 1)     # noqa: E731

    # ---------------------------------------------------------------- footprint by template
    if tpl == "gas_station":
        W, D = jit(9, 16), jit(7, 11)
    elif tpl == "diner":
        W, D = jit(14, 21), jit(9, 12.5)
    elif tpl == "motel_strip":
        n_units = r.randint(6, 10)
        uw = round(r.uniform(3.8, 4.4), 2)
        office = round(r.uniform(5.5, 7.0), 1)
        W, D = round(n_units * uw + office, 1), jit(7.2, 8.4)
    elif tpl == "inn_small":
        W, D = jit(11, 15), jit(9.5, 12)
        storeys = 2
    else:
        W, D = jit(12, 20), jit(14, 22)
    if era < 1945:
        W, D = round(W * 0.85, 1), round(D * 0.9, 1)

    # ---------------------------------------------------------------- the lot and the road (south)
    front_y = 6.0 if tpl != "gas_station" else jit(13, 17)        # metres from the road's north kerb to the front wall
    road_w = 9.0 if era > 1955 else 7.0
    side = r.choice((-1, 1)) * r.uniform(0, 4)
    bx0 = round(-W / 2 + side, 2)
    bx1 = round(bx0 + W, 2)
    by0 = 0.0
    by1 = D
    lot_x0, lot_x1 = min(bx0, -W / 2) - 8 - r.uniform(0, 4), max(bx1, W / 2) + 8 + r.uniform(0, 4)
    lot_y0, lot_y1 = -front_y, D + 6
    rd_y1 = lot_y0
    rd_y0 = rd_y1 - road_w
    ext = 25.0
    lot_word = "asphalt" if (era >= 1955 and region not in ("wood", "adobe")) or tpl == "gas_station" and era >= 1960 else "gravel"
    P.ground(lot_x0 - ext, rd_y0, lot_x1 + ext, rd_y1, "asphalt_worn")                       # the road
    P.ground(lot_x0, lot_y0, lot_x1, lot_y1, lot_word)                                       # the lot
    P.ground(lot_x0 - ext, rd_y1, lot_x0, lot_y1 + 6, "dirt" if region in ("adobe", "block_desert", "metal") else "grass")
    P.ground(lot_x1, rd_y1, lot_x1 + ext, lot_y1 + 6, "dirt" if region in ("adobe", "block_desert", "metal") else "grass")
    P.ground(lot_x0, lot_y1, lot_x1, lot_y1 + 6, "dirt" if region in ("adobe", "block_desert", "metal") else "grass")
    road_mid = (rd_y0 + rd_y1) / 2
    P.entrances.append((0.0, road_mid, 0.0))
    P.exits.append((lot_x0 - ext + 1.0, road_mid, 0.0))
    P.exits.append((lot_x1 + ext - 1.0, road_mid, 0.0))

    fl = 0.15                                                   # floor top (a slab on the ground)
    floor_word = {"diner": "floor_tile", "inn_small": "wood_floor", "motel_strip": "concrete"}.get(tpl, "floor_tile" if era >= 1955 else "wood_floor")

    def doorway(side_, a, w=0.95, z=fl, hh=2.1, name=""):
        """A person's doorway in an outer wall: returns the opening; records the door (normal out of the building)."""
        if side_ == "s":
            P.door(bx0 + a + w / 2, by0, z, 0, -1, w, hh, name)
        elif side_ == "n":
            P.door(bx0 + a + w / 2, by1, z, 0, 1, w, hh, name)
        elif side_ == "w":
            P.door(bx0, by0 + a + w / 2, z, -1, 0, w, hh, name)
        else:
            P.door(bx1, by0 + a + w / 2, z, 1, 0, w, hh, name)
        return (a, a + w, 0.0, hh)

    def windows(L, avoid, n, sill=0.9, top=2.2, ww=1.2):
        out = []
        if n <= 0:
            return out
        step = L / (n + 1)
        for k in range(1, n + 1):
            c = step * k
            a, b = c - ww / 2, c + ww / 2
            if any(not (b < o[0] - 0.3 or a > o[1] + 0.3) for o in avoid):
                continue
            out.append((a, b, sill, top))
        return out

    # ---------------------------------------------------------------- templates
    if tpl == "motel_strip":
        build_motel(P, bx0, by0, W, D, h, t_out, wall, fl, storeys, n_units, uw, office, era, doorway, windows)
    elif tpl == "inn_small":
        build_inn(P, bx0, by0, W, D, h, t_out, wall, fl, era, doorway, windows, floor_word)
    else:
        # one storey shop: a front room, a back room across the back, a restroom in the back corner
        P.box(bx0, by0, 0, bx1, by1, fl, floor_word)
        door_w = 1.8 if (glass_front and tpl != "gas_station") else 1.0
        da = round(r.uniform(0.25, 0.6) * W, 2)
        front_open = [doorway("s", da, door_w, name="front door")]
        if glass_front:
            for a, b in ((0.8, da - 0.6), (da + door_w + 0.6, W - 0.8)):
                if b - a > 1.0:
                    front_open.append((a, b, 0.55, 2.6))
        else:
            front_open += windows(W, front_open, max(1, int(W // 4)))
        back_d = round(min(4.5, D * 0.32), 2)
        rear_open = [doorway("n", round(W * r.uniform(0.15, 0.3), 2), 0.95, name="back door")]
        side_open_w = windows(D, [], max(1, int(D // 6)))
        side_open_e = windows(D, [], max(1, int(D // 6)))
        bay = None
        if tpl == "general_store" and region in ("metal", "block") and pr.get("service") == "parts_counter":
            bay = (round(D * 0.35, 2), round(D * 0.35 + 3.4, 2), 0.0, 3.4)       # a vehicle bay door in the east wall
            side_open_e = [bay]
        P.wall(bx0, by0, bx1, by0, fl, h, t_out, wall, front_open)
        P.wall(bx0, by1, bx1, by1, fl, h, t_out, wall, rear_open)
        P.wall(bx0, by0, bx0, by1, fl, h, t_out, wall, side_open_w)
        P.wall(bx1, by0, bx1, by1, fl, h, t_out, wall, side_open_e)
        # the back room's partition, with a door
        py = by1 - back_d
        pd = round(W * r.uniform(0.55, 0.75), 2)
        P.wall(bx0, py, bx1, py, fl, h, 0.12, "plaster", [(pd, pd + 0.95, 0.0, 2.1)])
        P.door(bx0 + pd + 0.475, py, fl, 0, 1, 0.95, 2.1, "back room")
        # a restroom in the back room's west corner
        rw = 2.2
        P.wall(bx0 + rw, py, bx0 + rw, by1, fl, h, 0.12, "plaster", [(0.4, 1.3, 0.0, 2.1)])
        P.door(bx0 + rw, py + 0.85, fl, -1, 0, 0.9, 2.1, "restroom")
        P.room("front", bx0, by0, bx1, py, fl, h)
        P.room("back", bx0 + rw, py, bx1, by1, fl, h)
        P.room("restroom", bx0, py, bx0 + rw, by1, fl, h)
        # counter by the door
        cx0 = bx0 + da + door_w + 1.2
        if tpl == "diner":
            P.counter(bx0 + 1.5, py - 2.2, bx1 - 3.0, py - 1.6, fl, "wood", 1.0)
            for k in range(int((W - 5) // 0.8)):
                P.cylinder(bx0 + 2.0 + k * 0.8, py - 2.7, 0.18, fl, fl + 0.72, "metal", sides=8)
            nb = int((W - 2) // 2.4)
            for k in range(nb):                                                 # booths along the front windows
                x = bx0 + 1.0 + k * 2.4
                if not (x + 1.9 < bx0 + da - 0.6 or x > bx0 + da + door_w + 0.6):
                    continue                                                    # v2: never in front of the door
                P.box(x, by0 + 0.4, fl, x + 1.9, by0 + 0.9, fl + 0.45, "wood")
                P.box(x, by0 + 0.4, fl, x + 1.9, by0 + 0.55, fl + 1.1, "wood")
                P.box(x + 0.55, by0 + 0.95, fl, x + 1.35, by0 + 1.65, fl + 0.74, "wood")
        else:
            cw = min(3.0, bx1 - cx0 - 0.8)
            if cw > 1.2:
                P.counter(cx0, by0 + 1.6, cx0 + cw, by0 + 2.2, fl, "wood", 0.95)
            # shelving runs (structure only: low solid gondolas)
            for k in range(max(0, int((py - by0 - 4.5) // 2.4))):
                y = by0 + 3.6 + k * 2.4
                P.box(bx0 + 1.2, y, fl, bx0 + min(W * 0.55, W - 4), y + 0.6, fl + 1.5, "metal")
        P.spawns.append((bx0 + da + door_w / 2, by0 + 1.2, fl))
        P.spawns.append((bx0 + pd + 0.475, by1 - 1.2, fl))
        P.views.append(((bx0 + W * 0.85, by0 + 1.0, fl + 1.6), (bx0 + W * 0.3, by1 - back_d - 0.5, fl + 1.2)))
        P.views.append(((bx0 + pd + 0.475, by1 - 0.9, fl + 1.6), (bx0 + W * 0.6, by1 - back_d - 3.0, fl + 1.2)))
        # roof
        if pitched:
            P.gable_roof(bx0, by0, bx1, by1, fl + h, 22 if region == "metal" else r.uniform(26, 36), 0.4,
                         "roof_metal" if region in ("metal", "wood") and r.random() < 0.6 else "roof_tiles", wall,
                         ridge="x" if W >= D else "y")
        else:
            P.flat_roof(bx0 - 0.05, by0 - 0.05, bx1 + 0.05, by1 + 0.05, fl + h, "roof_flat", parapet=0.6 + r.uniform(0, 0.6),
                        edge_word=wall)
        if tpl == "gas_station":
            n_isl = r.randint(1, 3) if era >= 1960 else 1
            cw_ = max(8.0, n_isl * 6.0 + r.uniform(0, 3))
            cy0, cy1 = -front_y + 3.0, -2.5
            ccx = bx0 + W / 2 + r.uniform(-2, 2)
            zc = round(r.uniform(4.4, 5.0), 2)
            for k in range(n_isl):
                x = ccx - cw_ / 2 + 3 + k * 6.0
                P.box(x - 0.6, (cy0 + cy1) / 2 - 2.0, 0, x + 0.6, (cy0 + cy1) / 2 + 2.0, 0.2, "concrete")
                P.box(x - 0.3, (cy0 + cy1) / 2 - 0.4, 0.2, x + 0.3, (cy0 + cy1) / 2 + 0.4, 1.8, "metal")   # pump housing
                P.cylinder(x, (cy0 + cy1) / 2 - 1.6, 0.25, 0.2, zc, "metal", sides=10)                   # canopy column
                P.cylinder(x, (cy0 + cy1) / 2 + 1.6, 0.25, 0.2, zc, "metal", sides=10)
            P.box(ccx - cw_ / 2, cy0, zc, ccx + cw_ / 2, cy1, zc + 0.9, "canopy")
            P.top_hide.add("canopy")
            P.views.append(((ccx + cw_ / 2 + 4, cy0 - 2, 1.6), (ccx, cy1, 2.5)))
            P.signature["canopy"] = [round(cw_, 1), n_isl]
            P.marks.append({"what": "pump islands", "count": n_isl, "centre": [round(ccx, 2), round((cy0 + cy1) / 2, 2)]})
        P.sign_frame(lot_x1 - 2.5, lot_y0 + 1.5, round(r.uniform(4.5, 7.5), 1), round(r.uniform(2.0, 3.6), 1))
    P.views.insert(0, ((bx0 + W * 0.5 + r.uniform(-6, 6), road_mid, 1.6), ((bx0 + bx1) / 2, by0 + D / 2, 2.0)))
    P.signature.update({"template": tpl, "region": region, "era": era, "w": W, "d": D, "storeys": storeys,
                        "roof": "pitched" if pitched else "flat"})


def build_motel(P, bx0, by0, W, D, h, t, wall, fl, storeys, n, uw, office, era, doorway, windows):
    r = P.rng
    bx1, by1 = bx0 + W, by0 + D
    hh = round(min(h, 2.9), 2)
    for s in range(storeys):
        z = fl + s * (hh + 0.3)
        P.box(bx0, by0, z - fl if s == 0 else z - 0.3, bx1, by1, z, "concrete")
        front = []
        # the office (ground floor only) at the west end, then the rooms
        if s == 0:
            front.append(doorway("s", 1.2, 1.0, z, name="office"))
            front += [(2.8, office - 0.6, 0.6, 2.4)]
            P.room("office", bx0, by0, bx0 + office, by1, z, hh)
            P.counter(bx0 + 1.0, by0 + 2.6, bx0 + office - 1.2, by0 + 3.2, z, "wood", 1.0)
            P.spawns.append((bx0 + 1.7, by0 + 1.2, z))
        for k in range(n):
            a = office + k * uw
            front.append(doorway("s", a + 0.4, 0.9, z, name=f"room {s + 1}{k + 1:02d}"))
            front.append((a + 1.8, a + uw - 0.5, 1.0, 2.2))
            P.room(f"unit {s + 1}{k + 1:02d}", bx0 + a, by0, bx0 + a + uw, by1, z, hh)
            # party wall with the next unit, and a bathroom at the back (its door in its own partition)
            P.wall(bx0 + a, by0, bx0 + a, by1, z, hh, 0.15, wall)
            P.wall(bx0 + a, by1 - 2.2, bx0 + a + uw, by1 - 2.2, z, hh, 0.1, "plaster", [(0.5, 1.3, 0.0, 2.1)])
            P.door(bx0 + a + 0.9, by1 - 2.2, z, 0, 1, 0.8, 2.1, "bath")
        P.spawns.append((bx0 + office + 0.85, by0 + 1.5, z))
        P.wall(bx0, by0, bx1, by0, z, hh, t, wall, front)
        P.wall(bx0, by1, bx1, by1, z, hh, t, wall, windows(W, [], int(W // 4), 1.6, 2.2, 0.8))
        P.wall(bx0, by0, bx0, by1, z, hh, t, wall, windows(D, [], 1))
        P.wall(bx1, by0, bx1, by1, z, hh, t, wall)
        if s >= 1:
            # the walkway (a balcony on posts) and the stair at the east end
            P.box(bx0, by0 - 1.8, z - 0.3, bx1, by0, z, "concrete")
            for k in range(int(W // 4) + 1):
                x = min(bx1 - 0.15, bx0 + k * 4.0)
                P.box(x, by0 - 1.8, 0, x + 0.2, by0 - 1.6, z - 0.3, "metal")
            P.box(bx0, by0 - 1.85, z, bx1 - 1.3, by0 - 1.75, z + 1.0, "metal")        # rail, open at the stair
            n_st = max(1, round(z / 0.18))
            P.stair(bx1 + n_st * 0.28, by0 - 1.8, "-x", 1.2, 0.0, z, "concrete")
            P.views.append(((bx0 + 2.0, by0 - 1.0, z + 1.6), (bx1, by0 - 1.0, z + 1.0)))
    ztop = fl + storeys * (hh + 0.3) - 0.3
    P.flat_roof(bx0 - 0.3, by0 - (2.1 if storeys > 1 else 1.2), bx1 + 0.3, by1 + 0.3, ztop, "roof_flat", parapet=0.3, edge_word=wall)
    if storeys == 1:
        for k in range(int(W // 4) + 1):
            x = min(bx1 - 0.15, bx0 + k * 4.0)
            P.box(x, by0 - 1.1, 0, x + 0.2, by0 - 0.9, ztop, "metal")
    P.views.append(((bx0 + office + uw * 0.6, by0 + 1.0, fl + 1.6), (bx0 + office + uw * 0.5, by1 - 2.5, fl + 1.2)))
    P.sign_frame(bx1 + 4, by0 - 4, round(r.uniform(5, 8), 1), round(r.uniform(2.4, 4.0), 1))


def build_inn(P, bx0, by0, W, D, h, t, wall, fl, era, doorway, windows, floor_word):
    r = P.rng
    bx1, by1 = bx0 + W, by0 + D
    hh = round(min(h, 3.0), 2)
    z1 = fl + hh + 0.3
    hall = 2.0
    # ground: a lobby with the stair, a parlour, a back room
    P.box(bx0, by0, 0, bx1, by1, fl, floor_word)
    da = round(W / 2 - 0.6, 2)
    P.wall(bx0, by0, bx1, by0, fl, hh, t, wall, [doorway("s", da, 1.2, name="front door")] + windows(W, [(da, da + 1.2)], 4))
    P.wall(bx0, by1, bx1, by1, fl, hh, t, wall, [doorway("n", 1.0, 0.95, name="back door")] + windows(W, [(1.0, 1.95)], 3))
    P.wall(bx0, by0, bx0, by1, fl, hh, t, wall, windows(D, [], 2))
    P.wall(bx1, by0, bx1, by1, fl, hh, t, wall, windows(D, [], 2))
    sx = round(bx0 + W / 2 + 1.0, 2)              # the stair rises north along the hall's east side
    P.wall(bx0 + W / 2 - 1.6, by0, bx0 + W / 2 - 1.6, by1, fl, hh, 0.12, "plaster", [(1.5, 2.5, 0, 2.1), (D - 3.0, D - 2.0, 0, 2.1)])
    P.door(bx0 + W / 2 - 1.6, by0 + 2.0, fl, -1, 0, 1.0, 2.1, "parlour")
    P.door(bx0 + W / 2 - 1.6, by1 - 2.5, fl, -1, 0, 1.0, 2.1, "back room")
    P.wall(bx0, by0 + D * 0.55, bx0 + W / 2 - 1.6, by0 + D * 0.55, fl, hh, 0.12, "plaster")
    P.wall(sx + 1.1, by0, sx + 1.1, by1, fl, hh, 0.12, "plaster", [(1.2, 2.2, 0, 2.1)])
    P.door(sx + 1.1, by0 + 1.7, fl, 1, 0, 1.0, 2.1, "office")
    P.counter(bx0 + W / 2 - 1.3, by0 + 3.2, bx0 + W / 2 - 0.8, by0 + 4.6, fl, "wood", 1.0)
    P.room("lobby", bx0 + W / 2 - 1.6, by0, sx + 1.1, by1, fl, hh)
    P.room("parlour", bx0, by0, bx0 + W / 2 - 1.6, by0 + D * 0.55, fl, hh)
    P.room("back room", bx0, by0 + D * 0.55, bx0 + W / 2 - 1.6, by1, fl, hh)
    P.room("office", sx + 1.1, by0, bx1, by1, fl, hh)
    sy0 = by0 + 1.2
    top = P.stair(sx, sy0, "+y", 1.0, fl, z1, "wood")
    # upper floor with the stair's hole
    hole = (sx - 0.05, sy0 - 0.05, sx + 1.05, top[1])   # BUILD 136: the landing meets the top step (no slot)
    P.box(bx0, by0, z1 - 0.3, hole[0], by1, z1, floor_word)
    P.box(hole[2], by0, z1 - 0.3, bx1, by1, z1, floor_word)
    P.box(hole[0], by0, z1 - 0.3, hole[2], hole[1], z1, floor_word)
    P.box(hole[0], hole[3], z1 - 0.3, hole[2], by1, z1, floor_word)
    P.box(sx - 0.1, sy0, z1, sx - 0.05, hole[3], z1 + 1.0, "wood")                     # a rail on the open side
    # upper: a hall north-south over the stair, two rooms each side
    P.wall(bx0, by0, bx1, by0, z1, hh, t, wall, windows(W, [], 4))
    P.wall(bx0, by1, bx1, by1, z1, hh, t, wall, windows(W, [], 4))
    P.wall(bx0, by0, bx0, by1, z1, hh, t, wall, windows(D, [], 2))
    P.wall(bx1, by0, bx1, by1, z1, hh, t, wall, windows(D, [], 2))
    hx0, hx1 = sx - 1.2, sx + 1.1
    # v3: the stair's hole runs up the hall's east side, so the east rooms open off the hall north of it
    he = hole[3] - by0
    pe = by0 + he + 1.3
    P.wall(hx0, by0, hx0, by1, z1, hh, 0.12, "plaster", [(1.0, 1.9, 0, 2.1), (D - 2.0, D - 1.1, 0, 2.1)])
    P.door(hx0, by0 + 1.45, z1, -1, 0, 0.9, 2.1, "room")
    P.door(hx0, by1 - 1.55, z1, -1, 0, 0.9, 2.1, "room")
    P.wall(hx1, by0, hx1, by1, z1, hh, 0.12, "plaster", [(he + 0.15, he + 1.05, 0, 2.1), (he + 1.55, he + 2.45, 0, 2.1)])
    P.door(hx1, by0 + he + 0.6, z1, 1, 0, 0.9, 2.1, "room")
    P.door(hx1, by0 + he + 2.0, z1, 1, 0, 0.9, 2.1, "room")
    P.wall(bx0, by0 + D / 2, hx0, by0 + D / 2, z1, hh, 0.12, "plaster")
    P.wall(hx1, pe, bx1, pe, z1, hh, 0.12, "plaster")
    for nm, rect in (("room 1", (bx0, by0, hx0, by0 + D / 2)), ("room 2", (bx0, by0 + D / 2, hx0, by1)),
                     ("room 3", (hx1, by0, bx1, pe)), ("room 4", (hx1, pe, bx1, by1)),
                     ("upper hall", (hx0, by0, hx1, by1))):
        P.room(nm, *rect, z1, hh)
    P.spawns.append((bx0 + da + 0.6, by0 + 1.2, fl))
    P.spawns.append((bx0 + 1.5, by0 + 1.5, z1))
    P.gable_roof(bx0, by0, bx1, by1, z1 + hh, r.uniform(28, 38), 0.45, "roof_tiles", wall, ridge="x")
    P.views.append(((sx + 0.5, by1 - 1.0, z1 + 1.6), (sx + 0.5, by0 + 1.5, z1 + 0.6)))
    P.views.append(((bx0 + da, by0 + 1.0, fl + 1.6), (sx, by1 - 2, fl + 1.5)))
    P.sign_frame(bx1 + 2.5, by0 - 3.5, 3.0, 1.8)


if __name__ == "__main__":
    spec, out = C.start()
    P = C.Place(spec, out)
    build(P)
    P.finish()
