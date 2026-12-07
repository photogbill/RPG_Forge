"""Buildings with halls, version 1 (BUILD 134 Part 1) -- Claude Opus, the forge lane, 2026-12-04. A rule script for
Blender 5.x, used for four kinds: civic, industry, military, one_of_a_kind.

One generator: a building whose west part is a corridor with rooms both sides (and a stair room when it has storeys)
and whose east part is one signature hall, double height on a two-storey building; then what the kind and its "hall",
"bay" or "yard" word needs inside or around it:
  civic        church_kitchen, lab, assembly, school, gym, gallery, shelter, courthouse, orphanage, bank, radio_station,
               hospital_ward (rooms and a hall), memorial_square (an open square with a plinth)
  industry     foundry (a tall bay, columns carrying crane rails, pit curbs, a control room), server_hall (rack rows),
               lab, hangar (a bay with a door 80 % of its width)
  military     compound (a perimeter wall, a gate and a booth, blocks round a yard), port (a quay, a warehouse, container
               stacks), barricade (a road closed by staggered barriers and a booth), flight_line (apron, hangar, tower),
               sheds (rows of sheds inside a fence)
  one_of_a_kind  a FIRST SHAPE only, marked "needs Fable's plan": a hall with a stage (the opera house family), a tower
               of floors round a stair (the club tower family), a hangar, a cabin, or a room.
Real openings, rooms that connect, stairs about 0.18 m a step, a roof over every room. No people, no dressing, no words.
Nothing here names a game.

    blender --background --factory-startup --python buildings_v1.py -- --spec <spec.json> --out <folder>
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common_v1 as C  # noqa: E402

WALL = {"brick": "brick", "block": "block", "adobe": "adobe", "block_desert": "adobe", "metal": "metal_wall",
        "concrete": "concrete_wall", "wood": "wood_siding", "plaster": "plaster"}


def building(P, x0, y0, W, D, storeys=1, hh=3.3, wall="brick", t=0.3, hall_frac=0.4, room_w=5.0, hall_h=None,
             hall_door=2.0, hall_floor="concrete", floor="floor_tile", name="building", roof=True, big_door=0.0):
    """The generator. Returns a dict of what it made (the hall's rectangle, the corridor, z of each storey)."""
    r = P.rng
    x1, y1 = x0 + W, y0 + D
    if storeys > 2:
        hall_frac = 0.0
    Wh = round(W * hall_frac, 2)
    xh = x1 - Wh                                         # the hall's west wall
    cw = 2.4
    cy0, cy1 = y0 + D / 2 - cw / 2, y0 + D / 2 + cw / 2
    zs = [0.15 + k * (hh + 0.3) for k in range(storeys)]
    top = zs[-1] + hh
    hall_h = hall_h or (top - 0.15)
    P.box(x0, y0, 0, x1, y1, 0.15, floor)
    if Wh > 0:
        P.box(xh, y0, 0.14, x1, y1, 0.15, hall_floor)
    stair_w = 6.6 if storeys > 1 else 0.0
    for k, z in enumerate(zs):
        if k > 0:
            # the floor, with the stair room's hole (south of the corridor at the west end)
            n_st = max(1, round((zs[k] - zs[k - 1]) / 0.18))
            ly = 0.4 if (k - 1) % 2 == 0 else 1.9          # stairs alternate between two lanes, so none stands over another
            hole = (x0 + 0.3, y0 + ly - 0.1, x0 + 0.4 + n_st * 0.28, y0 + ly + 1.3)
            for a in ((x0, y0, xh, hole[1]), (x0, hole[3], xh, y1), (x0, hole[1], hole[0], hole[3]), (hole[2], hole[1], xh, hole[3])):
                P.box(a[0], a[1], z - 0.3, a[2], a[3], z, floor)
        # outer walls of the west part
        L = xh - x0
        ops_w = [(D / 2 - cw / 2 + 0.3, D / 2 + cw / 2 - 0.3, 0.0, 2.2)] if k == 0 else []
        if k == 0:
            P.door(x0, y0 + D / 2, z, -1, 0, cw - 0.6, 2.2, "front door")
        else:
            ops_w = [(D / 2 - 1.0, D / 2 + 1.0, 0.9, 2.2)]
        P.wall(x0, y0, x0, y1, z, hh, t, wall, ops_w)
        win = []
        nwin = max(1, int(L // 3.5))
        for i in range(nwin):
            a = (i + 0.5) * L / nwin - 0.6
            win.append((a, a + 1.2, 0.9, 2.2))
        P.wall(x0, y0, xh, y0, z, hh, t, wall, win)
        P.wall(x0, y1, xh, y1, z, hh, t, wall, win)
        # the corridor's walls with a door into each room, rooms between partitions
        xs = [x0]
        start = x0 + (stair_w if storeys > 1 else 0.0)
        if storeys > 1:
            xs.append(start)
        x = start
        while xh - x > room_w * 1.5:
            x += room_w + r.uniform(-0.8, 0.8)
            xs.append(round(x, 2))
        xs.append(xh)
        for side, wy in ((-1, cy0), (1, cy1)):
            ops = []
            for a, b in zip(xs, xs[1:]):
                if b - a < 1.6:
                    continue
                m = (a + b) / 2 - x0
                ops.append((m - 0.5, m + 0.5, 0.0, 2.1))
                P.door(x0 + m, wy, z, 0, side, 1.0, 2.1, "room")
                oy = y0 if side < 0 else y1
                nm = "stair" if (storeys > 1 and a == x0 and side < 0) else ("room" if b - a > 1.6 else "")
                P.room(f"{name} {nm} {k + 1}", a, min(oy, wy), b, max(oy, wy), z, hh)
            P.wall(x0, wy, xh, wy, z, hh, 0.15, "plaster", ops)
            for a in xs[1:-1]:
                oy = y0 if side < 0 else y1
                P.wall(a, min(oy, wy), a, max(oy, wy), z, hh, 0.12, "plaster")
        P.room(f"{name} corridor {k + 1}", x0, cy0, xh, cy1, z, hh)
        if Wh <= 0:
            P.wall(x1, y0, x1, y1, z, hh, t, wall, [(D / 2 - 0.6, D / 2 + 0.6, 0.9, 2.2)])   # the east end, closed
        if Wh > 0:
            if k == 0:
                P.wall(xh, y0, xh, y1, z, hall_h if storeys <= 2 else hh, 0.25, wall,
                       [(D / 2 - 0.9, D / 2 + 0.9, 0.0, 2.2)])
                P.door(xh, y0 + D / 2, z, -1, 0, 1.8, 2.2, "into the hall")
            elif storeys <= 2:
                pass
        if storeys > 1 and k < storeys - 1:
            ly = 0.4 if k % 2 == 0 else 1.9
            P.stair(x0 + 0.4, y0 + ly, "+x", 1.2, z, zs[k + 1], "concrete")
            n_st = max(1, round((zs[k + 1] - z) / 0.18))
            P.box(x0 + 0.3, y0 + ly + 1.3, zs[k + 1], x0 + 0.4 + n_st * 0.28, y0 + ly + 1.35, zs[k + 1] + 1.0, "metal")  # its rail
    # the hall
    hall = None
    if Wh > 0:
        hz = 0.15
        ops_s = [(Wh / 2 - hall_door / 2, Wh / 2 + hall_door / 2, 0.0, 2.2)]
        P.door(xh + Wh / 2, y0, hz, 0, -1, hall_door, 2.2, "hall door")
        if big_door:
            bw = Wh * big_door
            ops_s = [(Wh / 2 - bw / 2, Wh / 2 + bw / 2, 0.0, min(hall_h - 1.0, 8.0))]
        else:
            n = max(1, int(Wh // 4))
            for i in range(n):
                a = (i + 0.5) * Wh / n - 0.7
                if not (a + 1.4 < ops_s[0][0] - 0.3 or a > ops_s[0][1] + 0.3):
                    continue
                ops_s.append((a, a + 1.4, 1.2, min(hall_h - 0.6, 4.5)))
        P.wall(xh, y0, x1, y0, hz, hall_h, t, wall, ops_s)
        P.wall(xh, y1, x1, y1, hz, hall_h, t, wall)
        P.wall(x1, y0, x1, y1, hz, hall_h, t, wall)
        hall = (xh, y0, x1, y1)
        P.room(f"{name} hall", xh, y0, x1, y1, hz, hall_h, kind="hall")
        P.spawns.append((xh + Wh / 2, y0 + 1.5, hz))
    if roof:
        P.flat_roof(x0 - 0.05, y0 - 0.05, xh + 0.05, y1 + 0.05, top, "roof_flat", parapet=0.5, edge_word=wall)
        if Wh > 0:
            P.flat_roof(xh - 0.05, y0 - 0.05, x1 + 0.05, y1 + 0.05, 0.15 + hall_h, "roof_flat", parapet=0.5, edge_word=wall)
    P.spawns.append((x0 + 1.2, y0 + D / 2, 0.15))
    if storeys > 1:
        P.spawns.append((x0 + stair_w + 1.0, y0 + D / 2, zs[-1]))
    return {"hall": hall, "zs": zs, "top": top, "corridor": (x0, cy0, xh, cy1), "x1": x1, "y1": y1, "xh": xh}


def lot(P, x0, y0, x1, y1, word="asphalt", road=True):
    """The ground round a building and a road along its south side; the entrance and exits on the road."""
    P.ground(x0 - 30, y0 - 18, x1 + 30, y1 + 20, "grass" if word != "dirt" else "dirt")
    P.box(x0 - 8, y0 - 10, 0.0, x1 + 8, y1 + 8, 0.02, word)
    if road:
        P.box(x0 - 30, y0 - 18, 0.02, x1 + 30, y0 - 10, 0.04, "asphalt_worn")
        P.entrances.append(((x0 + x1) / 2, y0 - 14, 0.04))
        P.exits += [(x0 - 28, y0 - 14, 0.04), (x1 + 28, y0 - 14, 0.04)]


def fixtures(P, hall, kind_word, z=0.15, h=6.0):
    """What a hall's word asks for, as structure."""
    if not hall:
        return
    r = P.rng
    x0, y0, x1, y1 = hall
    W, D = x1 - x0, y1 - y0
    if kind_word in ("church_kitchen", "assembly", "opera_house"):
        sd = min(6.0, W * 0.3)
        P.box(x1 - sd, y0 + 1.0, z, x1 - 0.3, y1 - 1.0, z + 0.9, "wood")                            # the platform
        P.stair(x1 - sd - 5 * 0.28, y0 + D / 2 - 1.0, "+x", 2.0, z, z + 0.9, "wood", rise=0.18)
        P.marks.append({"what": "stage platform", "rect": [round(x1 - sd, 2), round(y0 + 1, 2), round(x1 - 0.3, 2), round(y1 - 1, 2)]})
    elif kind_word in ("lab",):
        for k in range(int((D - 3) // 2.8)):
            y = y0 + 2.0 + k * 2.8
            P.counter(x0 + 1.5, y, x1 - 1.5, y + 0.8, z, "wood", 0.92)
    elif kind_word == "gym":
        for k in range(5):                                                                          # bleachers
            P.box(x0 + 2, y1 - 1.0 - (5 - k) * 0.8, z, x1 - 2, y1 - 1.0 - (4 - k) * 0.8, z + 0.45 * (k + 1), "wood")
    elif kind_word == "gallery":
        for k in range(int((W - 4) // 5)):
            x = x0 + 3 + k * 5
            P.box(x, y0 + D * 0.3, z, x + 0.25, y1 - D * 0.3, z + 3.0, "plaster")
    elif kind_word == "courthouse":
        P.counter(x1 - 4.5, y0 + D / 2 - 2.5, x1 - 3.5, y0 + D / 2 + 2.5, z + 0.6, "wood", 1.0)
        P.box(x1 - 4.6, y0 + D / 2 - 3.5, z, x1 - 0.5, y0 + D / 2 + 3.5, z + 0.6, "wood")
        P.stair(x1 - 4.6 - 4 * 0.28, y0 + D / 2 + 2.55, "+x", 0.9, z, z + 0.6, "wood", rise=0.15)
        P.box(x0 + W * 0.45, y0 + 1, z, x0 + W * 0.45 + 0.1, y0 + D / 2 - 1.0, z + 0.9, "wood")     # the bar (a rail)
        P.box(x0 + W * 0.45, y0 + D / 2 + 1.0, z, x0 + W * 0.45 + 0.1, y1 - 1, z + 0.9, "wood")
    elif kind_word == "bank":
        P.counter(x0 + 2.0, y1 - 4.0, x1 - 2.0, y1 - 3.4, z, "wood", 1.05)
        P.box(x1 - 4.5, y1 - 3.4, z, x1 - 0.3, y1 - 0.3, z + 3.0, "concrete_wall")                 # the vault (its door is dressing)
        P.marks.append({"what": "bank vault block (its door is a dressing piece)", "rect": [round(x1 - 4.5, 2), round(y1 - 3.4, 2)]})
    elif kind_word in ("foundry",):
        for s in (y0 + 1.2, y1 - 1.6):
            for k in range(int(W // 6) + 1):
                x = min(x1 - 1.0, x0 + 0.8 + k * 6)
                P.box(x, s, z, x + 0.4, s + 0.4, z + h - 1.0, "metal")
            P.box(x0 + 0.5, s - 0.1, z + h - 1.0, x1 - 0.5, s + 0.5, z + h - 0.4, "metal")          # crane rail beam
        for k in range(2):
            px, py = x0 + W * (0.3 + 0.35 * k), y0 + D / 2
            for (a, b, c, d) in ((px - 2.5, py - 2.0, px + 2.5, py - 1.8), (px - 2.5, py + 1.8, px + 2.5, py + 2.0),
                                 (px - 2.5, py - 1.8, px - 2.3, py + 1.8), (px + 2.3, py - 1.8, px + 2.5, py + 1.8)):
                P.box(a, b, z, c, d, z + 1.0, "concrete")                                          # pit curbs
        P.marks.append({"what": "crane rails and two pit curbs (the pits are dressing)"})
    elif kind_word == "server_hall":
        for k in range(int((D - 4) // 2.6)):
            y = y0 + 2.0 + k * 2.6
            P.box(x0 + 2.0, y, z, x1 - 2.0, y + 1.1, z + 2.2, "metal")
    elif kind_word == "shelter":
        for k in range(int((W - 2) // 2.2)):
            x = x0 + 1.0 + k * 2.2
            P.box(x, y1 - 3.2, z, x + 0.1, y1 - 0.3, z + 1.2, "block")                            # kennel run walls
        P.marks.append({"what": "kennel runs along the hall's north wall"})
    elif kind_word in ("hospital_ward", "orphanage", "school"):
        for k in range(int((W - 2) // 3)):
            P.box(x0 + 1.5 + k * 3, y0 + 1.0, z, x0 + 3.3 + k * 3, y0 + 2.0, z + 0.75, "wood")


def build(P: C.Place):
    pr, r = P.params, P.rng
    kind = P.kind
    region = pr.get("region") or r.choice(["brick", "block", "concrete"])
    wall = WALL.get(region, "brick")
    word = pr.get("hall") or pr.get("bay") or pr.get("yard") or pr.get("family") or ""
    jit = lambda a, b: round(r.uniform(a, b), 1)    # noqa: E731
    if kind == "one_of_a_kind":
        P.notes.append("FIRST SHAPE ONLY -- needs Fable's plan (BUILD 134, 2026-12-04 section, rule 4)")
    if kind == "military":
        return build_military(P, word or "compound", wall)
    if word == "memorial_square":
        return build_square(P)
    if P.id == "ai70_cockpit":
        return build_cabin(P)
    # sizes and storeys by word
    spec = {
        "church_kitchen": (jit(30, 40), jit(20, 26), 1, 0.6, 5.0, 8.0), "lab": (jit(26, 36), jit(16, 22), 1, 0.45, 4.5, 4.5),
        "assembly": (jit(34, 44), jit(22, 28), 1, 0.65, 5.0, 9.0), "school": (jit(40, 54), jit(18, 22), 2, 0.3, 7.0, None),
        "gym": (jit(40, 50), jit(26, 32), 1, 0.7, 5.0, 9.0), "gallery": (jit(28, 38), jit(18, 24), 1, 0.6, 5.0, 6.0),
        "shelter": (jit(28, 36), jit(16, 20), 1, 0.5, 3.5, 4.0), "courthouse": (jit(34, 44), jit(20, 26), 2, 0.4, 5.5, None),
        "orphanage": (jit(32, 42), jit(16, 20), 2, 0.3, 5.0, None), "bank": (jit(20, 28), jit(14, 18), 1, 0.55, 4.5, 5.5),
        "radio_station": (jit(18, 26), jit(12, 16), 1, 0.35, 4.0, 4.0), "hospital_ward": (jit(44, 56), jit(18, 22), 2, 0.25, 4.5, None),
        "foundry": (jit(60, 80), jit(26, 34), 1, 0.78, 6.0, 12.0), "server_hall": (jit(40, 56), jit(22, 30), 1, 0.7, 5.0, 5.0),
        "hangar": (jit(50, 64), jit(36, 44), 1, 0.82, 5.0, 11.0), "opera_house": (jit(44, 56), jit(28, 34), 2, 0.6, 5.0, None),
        "club_tower": (jit(22, 28), jit(18, 22), 4, 0.0, 5.0, None),
    }.get(word, (jit(24, 34), jit(16, 22), 1, 0.5, 5.0, 6.0))
    if P.id == "mont_ross_hangar" or (kind == "industry" and word == "hangar"):
        spec = (jit(56, 70), jit(40, 48), 1, 0.85, 5.0, 12.0)
        word = "hangar"
    W, D, storeys, frac, room_w, hall_h = spec
    if kind == "industry":
        wall = "metal_wall" if word in ("foundry", "hangar") else "block"
    x0, y0 = -W / 2, 0.0
    lot(P, x0, y0, x0 + W, y0 + D, "asphalt" if kind != "industry" else "concrete")
    b = building(P, x0, y0, W, D, storeys, 3.4 if storeys > 1 else (3.6 if frac < 0.5 else 3.4), wall,
                 0.3, frac, room_w, hall_h, hall_door=2.4 if word not in ("hangar",) else 3.0,
                 hall_floor="wood_floor" if word in ("gym", "opera_house", "assembly") else "concrete",
                 floor="concrete" if kind == "industry" else "floor_tile", name=word or kind,
                 big_door=0.8 if word == "hangar" else 0.0)
    fixtures(P, b["hall"], word, 0.15, hall_h or 6.0)
    if word == "radio_station":
        mx, my = x0 + W + 12, y0 + D / 2
        P.cylinder(mx, my, 0.9, 0.0, 34.0, "metal", sides=4, r_top=0.15)                            # the mast
        P.box(mx - 3, my - 3, 0, mx + 3, my + 3, 0.3, "concrete")
        P.marks.append({"what": "radio mast", "at": [round(mx, 2), round(my, 2)], "height_m": 34})
    if word == "shelter":
        yx0, yy0 = x0, y0 + D + 1.0
        for (a, bb, c, d) in ((yx0, yy0, yx0 + W * 0.6, yy0 + 0.1), (yx0, yy0 + 12, yx0 + W * 0.6, yy0 + 12.1),
                              (yx0, yy0, yx0 + 0.1, yy0 + 12), (yx0 + W * 0.6, yy0, yx0 + W * 0.6 + 0.1, yy0 + 12)):
            P.box(a, bb, 0.0, c, d, 1.8, "metal")
        P.marks.append({"what": "fenced yard behind the shelter (no way in from outside yet: dressing adds its gate)"})
    P.views.insert(0, ((x0 + W * 0.3, y0 - 13, 1.6), (x0 + W / 2, y0 + D / 2, 3.0)))
    P.views.append(((x0 + 1.5, y0 + D / 2, 1.75), (b["xh"], y0 + D / 2, 1.5)))
    if b["hall"]:
        hx0, hy0, hx1, hy1 = b["hall"]
        P.views.append(((hx0 + 1.5, hy0 + 1.5, 1.75), (hx1, hy1, 2.5)))
    P.signature.update({"word": word, "w": W, "d": D, "storeys": storeys, "hall_frac": frac, "wall": wall})


def build_square(P):
    """An open city square: paving, a plinth for a statue (the statue is dressing), planters, steps up from the streets."""
    r = P.rng
    P.open_sky = True
    S = round(r.uniform(34, 46), 1)
    P.ground(-60, -60, 60, 60, "asphalt_worn")
    P.box(-S / 2, -S / 2, 0.0, S / 2, S / 2, 0.3, "concrete")
    for (a, b) in ((-S / 2, -S / 2 - 0.84), (-S / 2, S / 2)):
        pass
    for side in range(4):
        # three steps up onto the square in the middle of each side
        if side == 0:
            P.stair(-3.0, -S / 2 - 2 * 0.28, "+y", 6.0, 0.0, 0.3, "concrete", rise=0.15)
        elif side == 1:
            P.stair(-3.0, S / 2 + 2 * 0.28, "-y", 6.0, 0.0, 0.3, "concrete", rise=0.15)
        elif side == 2:
            P.stair(-S / 2 - 2 * 0.28, -3.0, "+x", 6.0, 0.0, 0.3, "concrete", rise=0.15)
        else:
            P.stair(S / 2 + 2 * 0.28, -3.0, "-x", 6.0, 0.0, 0.3, "concrete", rise=0.15)
    P.box(-1.6, -1.6, 0.3, 1.6, 1.6, 0.6, "concrete")
    P.box(-1.1, -1.1, 0.6, 1.1, 1.1, 2.4, "concrete_wall")                                       # the plinth
    P.marks.append({"what": "plinth for the statue (the statue is dressing)", "at": [0, 0, 2.4]})
    for k in range(8):
        a = 2 * math.pi * (k + 0.5) / 8
        x, y = S * 0.33 * math.cos(a), S * 0.33 * math.sin(a)
        P.box(x - 1.4, y - 0.6, 0.3, x + 1.4, y + 0.6, 0.8, "brick")                               # planters / benches
    P.entrances.append((0.0, -S / 2 - 6, 0.0))
    P.exits += [(0.0, S / 2 + 6, 0.0), (-S / 2 - 6, 0.0, 0.0), (S / 2 + 6, 0.0, 0.0)]
    P.spawns.append((0.0, -4.0, 0.3))
    P.views += [((0.0, -S / 2 - 5, 1.6), (0.0, 0.0, 2.0)), ((S * 0.3, -S * 0.3, 1.9), (0.0, 0.0, 2.0)),
                ((-S * 0.4, S * 0.4, 1.9), (0.0, 0.0, 2.0)), ((S / 2 + 5, 0.0, 1.6), (0.0, 0.0, 2.0))]
    P.signature.update({"word": "memorial_square", "w": S, "d": S})


def build_cabin(P):
    """A first shape for an aircraft cabin: a long narrow room on a floor, rows of seat bases, a flight deck at the front."""
    r = P.rng
    L, W, H = round(r.uniform(28, 36), 1), 3.6, 2.3
    P.ground(-40, -30, 40, 30, "concrete")
    P.box(-W / 2, -L / 2, 0.0, W / 2, L / 2, 2.0, "metal")
    z = 2.0
    P.wall(-W / 2, -L / 2, W / 2, -L / 2, z, H, 0.15, "metal", [(W / 2 - 0.45, W / 2 + 0.45, 0.0, 2.0)])
    P.door(0.0, -L / 2, z, 0, -1, 0.9, 2.0, "cabin door")
    P.wall(-W / 2, L / 2, W / 2, L / 2, z, H, 0.15, "metal")
    P.wall(-W / 2, -L / 2, -W / 2, L / 2, z, H, 0.15, "metal", [(a, a + 0.35, 1.0, 1.5) for a in [1.5 + 1.0 * k for k in range(int(L - 3))]])
    P.wall(W / 2, -L / 2, W / 2, L / 2, z, H, 0.15, "metal", [(a, a + 0.35, 1.0, 1.5) for a in [1.5 + 1.0 * k for k in range(int(L - 3))]])
    P.wall(-W / 2, L / 2 - 4.0, W / 2, L / 2 - 4.0, z, H, 0.1, "metal", [(W / 2 - 0.4, W / 2 + 0.4, 0.0, 2.0)])
    P.door(0.0, L / 2 - 4.0, z, 0, 1, 0.8, 2.0, "flight deck")
    P.box(-W / 2, -L / 2, z + H, W / 2, L / 2, z + H + 0.2, "metal")
    P.top_hide.add("metal")
    for k in range(int((L - 7) // 0.9)):
        y = -L / 2 + 2.0 + k * 0.9
        for xa in (-W / 2 + 0.2, 0.55):
            P.box(xa, y, z, xa + 1.0, y + 0.5, z + 0.45, "wood")
    P.stair(-0.6, -L / 2 - 1.2 - 11 * 0.28, "+y", 1.2, 0.0, z, "metal")                          # boarding stair
    P.box(-0.6, -L / 2 - 1.2, z - 0.2, 0.6, -L / 2, z, "metal")
    P.room("cabin", -W / 2, -L / 2, W / 2, L / 2 - 4.0, z, H)
    P.room("flight deck", -W / 2, L / 2 - 4.0, W / 2, L / 2, z, H)
    P.entrances.append((0.0, -L / 2 - 8, 0.0))
    P.spawns.append((0.0, L / 2 - 2.0, z))
    P.views += [((4, -L / 2 - 10, 1.6), (0, 0, 2)), ((0.2, -L / 2 + 0.8, z + 1.6), (0, L / 2, z + 1.2)),
                ((0.0, L / 2 - 3.2, z + 1.6), (0, L / 2, z + 1.2)), ((-1, 0, z + 1.6), (1, -L / 2, z + 1.0))]
    P.signature.update({"word": "cabin", "l": L})


def build_military(P, word, wall):
    r = P.rng
    if word == "barricade":
        P.open_sky = True
        P.ground(-60, -60, 60, 60, "dirt")
        P.box(-60, -5, 0.0, 60, 5, 0.04, "asphalt_worn")
        for k in range(6):                                                                         # staggered barriers
            x = -15 + k * 6
            y = (-2.5 if k % 2 == 0 else 2.5)
            P.prism([(x - 1.5, y - 0.3), (x + 1.5, y - 0.3), (x + 1.5, y + 0.3), (x - 1.5, y + 0.3)], 0.04, 0.85, "concrete")
            P.prism([(x - 1.5, y - 0.15), (x + 1.5, y - 0.15), (x + 1.5, y + 0.15), (x - 1.5, y + 0.15)], 0.85, 1.05, "concrete")
        bx, by = 6.0, 7.0
        P.box(bx, by, 0.0, bx + 3, by + 3, 0.15, "concrete")
        P.wall(bx, by, bx + 3, by, 0.15, 2.6, 0.15, "block", [(1.0, 1.9, 0.0, 2.1)])
        P.door(bx + 1.45, by, 0.15, 0, -1, 0.9, 2.1, "booth")
        P.wall(bx, by + 3, bx + 3, by + 3, 0.15, 2.6, 0.15, "block", [(0.6, 2.4, 1.0, 2.0)])
        P.wall(bx, by, bx, by + 3, 0.15, 2.6, 0.15, "block", [(0.6, 2.4, 1.0, 2.0)])
        P.wall(bx + 3, by, bx + 3, by + 3, 0.15, 2.6, 0.15, "block", [(0.6, 2.4, 1.0, 2.0)])
        P.flat_roof(bx - 0.3, by - 0.3, bx + 3.3, by + 3.3, 2.75, "roof_metal")
        P.room("booth", bx, by, bx + 3, by + 3, 0.15, 2.6)
        P.open_sky = False
        for k in range(10):                                                                        # sandbag walls
            x = -25 + k * 5
            if -16 < x < 16:
                continue
            P.box(x, -7.5, 0.0, x + 3.5, -6.9, 1.1, "dirt")
        P.entrances.append((-55.0, 0.0, 0.04))
        P.exits.append((55.0, 0.0, 0.04))
        P.spawns.append((bx + 1.5, by + 1.5, 0.15))
        P.views += [((-30, -1, 1.6), (0, 0, 1.0)), ((bx + 1.5, by + 2.0, 1.75), (0, 0, 1.0)), ((20, 8, 1.6), (-10, 0, 1.0))]
        P.signature.update({"word": "barricade"})
        return
    S = {"compound": (jit2(r, 60, 80), jit2(r, 50, 70)), "port": (jit2(r, 90, 120), jit2(r, 60, 80)),
         "flight_line": (jit2(r, 140, 180), jit2(r, 80, 100)), "sheds": (jit2(r, 90, 120), jit2(r, 70, 90)),
         "yard": (60, 50)}.get(word, (70, 60))
    Wl, Dl = S
    x0, y0 = -Wl / 2, 0.0
    x1, y1 = x0 + Wl, y0 + Dl
    gw = "dirt" if word in ("sheds", "compound") else "concrete"
    P.ground(x0 - 30, y0 - 25, x1 + 30, y1 + 30, "dirt")
    P.box(x0, y0, 0.0, x1, y1, 0.02, gw if word != "flight_line" else "concrete")
    P.box(x0 - 30, y0 - 25, 0.02, x1 + 30, y0 - 15, 0.04, "asphalt_worn")
    P.box(-3.0, y0 - 15, 0.02, 3.0, y0, 0.03, "asphalt")
    P.entrances.append((0.0, y0 - 20, 0.04))
    P.exits += [(x0 - 28, y0 - 20, 0.04), (x1 + 28, y0 - 20, 0.04)]
    # the perimeter: a wall (compound, port) or a fence (sheds, flight line), the gate on the south side
    pw, ph, pt = ("concrete_wall", 3.0, 0.4) if word in ("compound", "port") else ("steel_grate", 2.4, 0.06)
    gate = 6.0
    P.wall(x0, y0, x1, y0, 0.02, ph, pt, pw, [(Wl / 2 - gate / 2, Wl / 2 + gate / 2, 0.0, ph)])
    P.wall(x0, y1, x1, y1, 0.02, ph, pt, pw)
    P.wall(x0, y0, x0, y1, 0.02, ph, pt, pw)
    P.wall(x1, y0, x1, y1, 0.02, ph, pt, pw)
    P.box(gate / 2 + 0.5, y0 + 1.0, 0.0, gate / 2 + 3.0, y0 + 3.5, 0.15, "concrete")                  # the gate booth
    P.wall(gate / 2 + 0.5, y0 + 1.0, gate / 2 + 0.5, y0 + 3.5, 0.15, 2.6, 0.15, "block", [(0.8, 1.7, 0.0, 2.1)])
    P.door(gate / 2 + 0.5, y0 + 2.25, 0.15, -1, 0, 0.9, 2.1, "gate booth")
    P.wall(gate / 2 + 0.5, y0 + 1.0, gate / 2 + 3.0, y0 + 1.0, 0.15, 2.6, 0.15, "block", [(0.5, 2.0, 1.0, 2.0)])
    P.wall(gate / 2 + 0.5, y0 + 3.5, gate / 2 + 3.0, y0 + 3.5, 0.15, 2.6, 0.15, "block")
    P.wall(gate / 2 + 3.0, y0 + 1.0, gate / 2 + 3.0, y0 + 3.5, 0.15, 2.6, 0.15, "block")
    P.flat_roof(gate / 2 + 0.2, y0 + 0.7, gate / 2 + 3.3, y0 + 3.8, 2.75, "roof_metal")
    P.room("gate booth", gate / 2 + 0.5, y0 + 1.0, gate / 2 + 3.0, y0 + 3.5, 0.15, 2.6)
    made = []
    if word in ("compound", "yard"):
        n = r.randint(2, 4)
        for k in range(n):
            bw, bd = jit2(r, 14, 22), jit2(r, 9, 13)
            bx = x0 + 6 + (k % 2) * (Wl / 2)
            by = y0 + 10 + (k // 2) * (Dl / 2 - 2)
            b = building(P, bx, by, bw, bd, 1, 3.2, wall if wall != "brick" else "block", 0.3, 0.0, 4.0, name=f"block {k + 1}")
            made.append((bx, by, bw, bd))
    elif word == "port":
        b = building(P, x0 + 6, y0 + Dl - 30, 46, 24, 1, 3.4, "metal_wall", 0.25, 0.75, 4.5, 9.0, hall_door=3.0,
                     name="warehouse", big_door=0.5)
        for row in range(3):
            for k in range(int((Wl - 60) // 13)):
                cx_ = x0 + 56 + k * 13
                cy_ = y0 + 10 + row * 7
                for s in range(r.randint(1, 3)):
                    P.box(cx_, cy_, 0.02 + s * 2.6, cx_ + 12.2, cy_ + 2.44, 0.02 + (s + 1) * 2.6, "metal")
        P.box(x0, y0 + Dl, -1.5, x1, y0 + Dl + 1.0, 0.02, "concrete")                                 # the quay edge
        P.marks.append({"what": "quay along the north side; container stacks"})
    elif word == "flight_line":
        b = building(P, x0 + 10, y0 + Dl - 50, 60, 44, 1, 3.4, "metal_wall", 0.25, 0.85, 5.0, 12.0, hall_door=3.0,
                     name="hangar", big_door=0.8)
        tx, ty = x1 - 20, y0 + 20
        P.box(tx, ty, 0.0, tx + 5, ty + 5, 14.0, "concrete_wall")
        P.box(tx - 1.5, ty - 1.5, 14.0, tx + 6.5, ty + 6.5, 17.5, "glass")
        P.box(tx - 1.6, ty - 1.6, 17.5, tx + 6.6, ty + 6.6, 17.8, "roof_flat")
        P.marks.append({"what": "control tower (a solid first shape; its stair and cab are for the next version)"})
    elif word == "sheds":
        for k in range(6):
            bx = x0 + 8 + (k % 3) * (Wl / 3)
            by = y0 + 14 + (k // 3) * (Dl / 2 - 4)
            building(P, bx, by, jit2(r, 18, 24), jit2(r, 14, 18), 1, 3.4, "metal_wall", 0.2, 0.75, 4.0, 6.0, hall_door=3.0,
                     name=f"shed {k + 1}", big_door=0.6)
    P.views += [((0.0, y0 - 12, 1.6), (0.0, y0 + Dl / 2, 2.0)), ((gate / 2 + 1.7, y0 + 2.5, 1.75), (0, y0 + Dl / 2, 2.0)),
                ((x0 + 4, y0 + 4, 1.7), (x1, y1, 2.0))]
    P.signature.update({"word": word, "w": Wl, "d": Dl, "blocks": len(made)})


def jit2(r, a, b):
    return round(r.uniform(a, b), 1)


if __name__ == "__main__":
    spec, out = C.start()
    P = C.Place(spec, out)
    build(P)
    P.finish()
