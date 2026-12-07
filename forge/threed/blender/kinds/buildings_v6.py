"""Buildings with halls, version 6 (BUILD 136 follow-up) -- Claude Opus, 2026-12-05. Version 5 with the stairs of a building
over three storeys mended. The flights alternate between two lanes, all climbing east; from the third flight up, each
flight's foot was boxed in between the hole of the flight below and the outer wall, so floors 4 and up could not be
reached (detroit_dead_zone's avenue of five- and six-storey blocks, 2026-12-05; never seen before because no building
had more than three). Over three storeys the stair room is now 8 m wide and every flight starts 1.3 m in: a landing at
each end joins every flight's foot and head to the floor. One to three storeys are exactly version 5.

--- version 5's own note ---
Buildings with halls, version 5 (BUILD 136 follow-up) -- Claude Opus, 2026-12-05. Version 4 with the barricade booths'
doors on the side away from the road (their windows face it): on the pay lane the pay booth's door opened onto the lane's
kerb, so nobody could walk in (sq_toll_barricade, 10:07). Everything else is version 4 exactly.

--- version 4's own note ---
Buildings with halls, version 4 (BUILD 136 follow-up) -- Claude Opus, 2026-12-05. Version 3 with new footprints where
places came out the same (✦ William 2026-12-05 10:01: "identical places should get new footprints"):
  barricade: three plans, from params["plan"] or the seed -- "chicane" (staggered barriers; how many, how far apart and
    which side the booth stands on now come from the seed), "pay_lane" (the road funnelled to one lane past a pay window
    and a gate arm, a shed each side), "post" (a sandbagged post at the roadside, a hut, a pole gate, the road narrowed by a
    container wall). Version 3 ignored the seed: three barricades were one.
  foundry: four footprints, from params["plan"] or the seed (seed % 4), mirrored east or west by the seed: "long" (one
    long hall, as before), "twin" (two halls side by side across a yard), "ell" (a hall and a wing at one end), "court"
    (a hall, a two-storey pattern shop across a yard, a stack). Eight foundries, eight footprints.
Everything else is version 3 exactly.

--- version 3's own note ---
Buildings with halls, version 3 (BUILD 136 Part 0) -- Claude Opus, 2026-12-04. Version 2 with one fault mended:
the crane rails of the reactor hall and the turbine hall hung 0.35 m off the walls with nothing under them (the loose
check found them on fermi_reactor_hall and fermi_turbine_hall, 2026-12-04 05:53). Here, as the foundry's always were,
they stand on columns every 6 m (0.4 m square, floor to the rail's underside), so the refuelling bridge on them stands
too. Everything else is version 2 exactly.

--- version 2's own note ---
Buildings with halls, version 2 (BUILD 134 Part 1) -- Claude Opus, the forge lane, 2026-12-04. v2 adds, for Detroit
(Fable's note of 2026-12-04): a `tech` parameter (high: smooth concrete and full-height glass; a later game can raise
it), a `ruin` flag (roofs broken by design), and the words bar, headframe, powerhouse, plant_exterior, reactor_hall,
control_room, turbine_hall, roof_view and with_house. Everything version 1 did, it does the same. A rule script for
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
             hall_door=2.0, hall_floor="concrete", floor="floor_tile", name="building", roof=True, big_door=0.0,
             win=(0.9, 2.2, 1.2)):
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
    stair_w = 8.0 if storeys > 2 else (6.6 if storeys > 1 else 0.0)
    sx = 1.3 if storeys > 2 else 0.4                     # v6: over three storeys every flight starts 1.3 m in (a landing each end)
    for k, z in enumerate(zs):
        if k > 0:
            # the floor, with the stair room's hole (south of the corridor at the west end)
            n_st = max(1, round((zs[k] - zs[k - 1]) / 0.18))
            ly = 0.4 if (k - 1) % 2 == 0 else 1.9          # stairs alternate between two lanes, so none stands over another
            hole = (x0 + sx - 0.1, y0 + ly - 0.1, x0 + sx + n_st * 0.28, y0 + ly + 1.3)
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
        wins = []
        nwin = max(1, int(L // (win[2] + 2.3)))
        for i in range(nwin):
            a = (i + 0.5) * L / nwin - win[2] / 2
            wins.append((a, a + win[2], win[0], min(win[1], hh - 0.3)))
        P.wall(x0, y0, xh, y0, z, hh, t, wall, wins)
        P.wall(x0, y1, xh, y1, z, hh, t, wall, wins)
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
            P.stair(x0 + sx, y0 + ly, "+x", 1.2, z, zs[k + 1], "concrete")
            n_st = max(1, round((zs[k + 1] - z) / 0.18))
            P.box(x0 + sx - 0.1, y0 + ly + 1.3, zs[k + 1], x0 + sx + n_st * 0.28, y0 + ly + 1.35, zs[k + 1] + 1.0, "metal")  # its rail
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


def runway_columns(P, x0, x1, s, z, z_top):
    """BUILD 136: the columns a crane rail stands on, every 6 m along it (the foundry's rule), from the floor to the rail."""
    for k in range(int((x1 - x0 - 1.0) // 6) + 1):
        x = min(x1 - 0.9, x0 + 0.5 + k * 6)
        P.box(x, s, z, x + 0.4, s + 0.4, z_top, "metal")


def fixtures2(P, hall, word, z, h, east_x, mid_y):
    """The words version 2 adds."""
    if not hall:
        return
    r = P.rng
    x0, y0, x1, y1 = hall
    W, D = x1 - x0, y1 - y0
    if word == "bar":
        P.counter(x0 + 1.5, y1 - 2.6, x1 - 1.5, y1 - 2.0, z, "wood", 1.05)
        for k in range(int((W - 3) // 2.4)):
            x = x0 + 1.5 + k * 2.4
            P.box(x, y0 + 1.0, z, x + 1.9, y0 + 1.5, z + 0.45, "wood")
            P.box(x + 0.55, y0 + 1.6, z, x + 1.35, y0 + 2.3, z + 0.74, "wood")
    elif word == "powerhouse":
        for k in range(3):
            P.cylinder(x0 + W * (0.25 + 0.25 * k), y0 + D * 0.62, 2.6, z, z + 9.0, "metal", sides=16)     # boilers
        for k in range(2):
            P.cylinder(east_x + 6.0, mid_y - 5 + 10 * k, 2.2, 0.0, 42.0, "brick", sides=16, r_top=1.6)   # stacks
        P.marks.append({"what": "three boilers, two stacks; the cable down the shaft is dressing"})
    elif word == "reactor_hall":
        px0, py0, px1, py1 = x0 + W * 0.35, y0 + D * 0.3, x0 + W * 0.35 + 10.0, y0 + D * 0.3 + 14.0
        for (a, b, c, d) in ((px0, py0, px1, py0 + 0.4), (px0, py1 - 0.4, px1, py1), (px0, py0, px0 + 0.4, py1), (px1 - 0.4, py0, px1, py1)):
            P.box(a, b, z, c, d, z + 1.0, "concrete_wall")                                        # the fuel pool's curb
        P._put("water", [(px0 + 0.4, py0 + 0.4, z + 0.9), (px1 - 0.4, py0 + 0.4, z + 0.9), (px1 - 0.4, py1 - 0.4, z + 0.9),
                         (px0 + 0.4, py1 - 0.4, z + 0.9)], [(0, 1, 2, 3)])
        P.no_recalc.add("water")
        for s in (y0 + 0.8, y1 - 1.2):
            P.box(x0 + 0.5, s, z + h - 3.0, x1 - 0.5, s + 0.4, z + h - 2.4, "metal")              # the bridge's rails
            runway_columns(P, x0, x1, s, z, z + h - 3.0)
        P.box(x0 + W * 0.5, y0 + 0.8, z + h - 2.4, x0 + W * 0.5 + 3.0, y1 - 0.8, z + h - 1.6, "metal")  # refuelling bridge
        P.marks.append({"what": "refuelling floor, the fuel pool (curb and water), the refuelling bridge on its rails"})
    elif word == "control_room":
        cx, cy = x0 + W / 2, y0 + D * 0.55
        P.counter(cx - 6.0, cy, cx + 6.0, cy + 0.9, z, "metal", 0.95)
        P.counter(cx - 6.9, cy - 5.0, cx - 6.0, cy + 0.9, z, "metal", 0.95)
        P.counter(cx + 6.0, cy - 5.0, cx + 6.9, cy + 0.9, z, "metal", 0.95)
        P.box(x0 + 1.0, y1 - 1.2, z, x1 - 1.0, y1 - 0.8, z + 2.4, "metal")                       # the panel wall
        P.marks.append({"what": "the operators' horseshoe of consoles and the back panels"})
    elif word == "turbine_hall":
        for k in range(2):
            y = y0 + D * (0.3 + 0.4 * k)
            P.box(x0 + 6.0, y - 2.0, z, x1 - 6.0, y + 2.0, z + 1.5, "concrete")                  # the turbine pedestals
            for m in range(4):
                x = x0 + 8.0 + m * (W - 16) / 4
                P.box(x, y - 1.6, z + 1.5, x + (W - 16) / 4 - 2.0, y + 1.6, z + 4.5, "metal")      # casings
        for s in (y0 + 1.0, y1 - 1.4):
            P.box(x0 + 0.5, s, z + h - 3.0, x1 - 0.5, s + 0.4, z + h - 2.4, "metal")
            runway_columns(P, x0, x1, s, z, z + h - 3.0)
        P.marks.append({"what": "two turbine lines on pedestals, the crane rails on their columns"})


def build_headframe(P):
    """The headframe over the shaft, the hoist house, the loading yard and the museum of the struck city (a ruin)."""
    r = P.rng
    P.open_sky = True
    P.notes.append("ruin: crumbling brick and flash shadows are the look's; the headframe is the only thing standing whole")
    P.ground(-90, -60, 90, 80, "dirt")
    P.box(-90, -60, 0.0, 90, -50, 0.04, "asphalt_worn")
    P.entrances.append((0.0, -55.0, 0.04))
    P.exits += [(-85.0, -55.0, 0.04), (85.0, -55.0, 0.04)]
    cx, cy = 20.0, 30.0
    P.box(cx - 6, cy - 6, 0.0, cx + 6, cy + 6, 0.6, "concrete")                                 # the shaft collar
    P.box(cx - 3, cy - 3, 0.6, cx + 3, cy + 3, 0.7, "steel_grate")                              # its cover
    for (lx, ly) in ((cx - 4.5, cy - 4.5), (cx + 4.0, cy - 4.5), (cx - 4.5, cy + 4.0), (cx + 4.0, cy + 4.0)):
        P.box(lx, ly, 0.6, lx + 0.5, ly + 0.5, 32.0, "metal")                                 # the four legs
    for z in range(6, 32, 6):
        P.box(cx - 4.5, cy - 4.5, z, cx + 4.5, cy - 4.2, z + 0.4, "metal")
        P.box(cx - 4.5, cy + 4.2, z, cx + 4.5, cy + 4.5, z + 0.4, "metal")
        P.box(cx - 4.5, cy - 4.5, z, cx - 4.2, cy + 4.5, z + 0.4, "metal")
        P.box(cx + 4.2, cy - 4.5, z, cx + 4.5, cy + 4.5, z + 0.4, "metal")
    P.box(cx - 5, cy - 5, 32.0, cx + 5, cy + 5, 32.6, "metal")                                   # the sheave deck
    for dx in (-2.0, 2.0):
        P.cylinder(cx + dx, cy, 2.2, 32.6, 33.0, "metal", sides=20)                              # sheave housings
    P.box(cx - 1.0, cy - 30, 0.6, cx + 1.0, cy - 6, 0.9, "metal")                                # the cable run (a trough)
    building(P, cx - 14, cy - 44, 28.0, 14.0, 1, 3.6, "brick", 0.4, 0.55, 5.0, 8.0, name="hoist house", floor="concrete")
    P.box(-80, 0, 0.0, -10, 40, 0.05, "concrete")                                                # the loading yard
    for k in range(3):
        P.box(-78, 6 + k * 10, 0.05, -12, 6.3 + k * 10, 0.2, "metal")                            # rails
    building(P, -70.0, 48.0, 34.0, 18.0, 1, 3.6, "brick", 0.4, 0.5, 5.0, 6.0, name="museum", roof=False)
    P.flat_roof(-70.05, 47.95, -70 + 17.0 + 0.05, 66.05, 0.15 + 3.6, "roof_flat", parapet=0.5, edge_word="brick")
    for k in range(10):
        rx, ry = r.uniform(-52, -38), r.uniform(50, 64)
        P.box(rx, ry, 0.15, rx + r.uniform(1, 3), ry + r.uniform(1, 3), 0.15 + r.uniform(0.3, 1.2), "brick")
    P.marks.append({"what": "headframe over the shaft (the sheave wheels are dressing on their housings)", "at": [cx, cy]})
    P.views += [((-10.0, -40.0, 1.6), (cx, cy, 16.0)), ((cx + 25, cy - 25, 1.6), (cx, cy, 20.0)), ((-60, 30, 1.6), (-50, 56, 3.0))]
    P.signature.update({"word": "headframe"})


def build_plant(P):
    """A nuclear plant from outside: reactor building, turbine hall, two cooling towers, the lake, a fence and its gate."""
    r = P.rng
    P.open_sky = True
    P.ground(-200, -160, 220, 140, "grass")
    P._put("water", [(-200, 100, -0.2), (220, 100, -0.2), (220, 260, -0.2), (-200, 260, -0.2)], [(0, 1, 2, 3)])
    P.no_recalc.add("water")
    P.box(-200, -160, 0.0, 220, -150, 0.04, "asphalt_worn")
    P.box(-4, -150, 0.0, 4, -60, 0.04, "asphalt")
    P.entrances.append((0.0, -155.0, 0.04))
    P.exits += [(-195.0, -155.0, 0.04), (215.0, -155.0, 0.04)]
    P.box(-120, -60, 0.0, 120, 90, 0.03, "concrete")
    for (a, b, c, d) in ((-120, -60, -5, -59.9), (5, -60, 120, -59.9), (-120, 90, 120, 90.1), (-120, -60, -119.9, 90), (119.9, -60, 120, 90)):
        P.box(a, b, 0.03, c, d, 2.6, "steel_grate")                                                # the fence, the gate open
    P.box(-20, 10, 0.0, 20, 50, 48.0, "concrete_wall")                                            # the reactor building
    P.box(20, 0, 0.0, 130, 40, 28.0, "metal_wall")                                                # the turbine hall
    for k, (tx, ty) in enumerate(((-82, 52), (-82, -24))):
        rings = [(36.0, 0.0), (30.0, 40.0), (25.0, 80.0), (24.0, 100.0), (26.0, 125.0)]
        for (r0, z0), (r1, z1) in zip(rings, rings[1:]):
            P.cylinder(tx, ty, r0, z0, z1, "concrete_wall", sides=32, r_top=r1)                      # cooling tower (a first shape)
    P.marks.append({"what": "reactor building, turbine hall, two cooling towers (solid first shapes: their insides are the other places)"})
    P.spawns.append((0.0, -40.0, 0.03))
    P.views += [((10.0, -140.0, 1.6), (0, 30, 30)), ((-10, -50, 1.6), (0, 30, 20)), ((60, -40, 1.6), (-80, 20, 60)), ((-30, 80, 1.6), (40, 20, 15))]
    P.signature.update({"word": "plant_exterior"})


def build_roof_view(P, tech):
    """A three-storey building whose stair goes on up to a roof terrace with a parapet rail, the stair in its own little
    house on the roof."""
    r = P.rng
    W, D = jit2(r, 20, 26), jit2(r, 16, 20)
    x0, y0 = -W / 2, 0.0
    lot(P, x0, y0, x0 + W, y0 + D, "concrete")
    wall, win = ("concrete_wall", (0.3, 3.0, 2.6)) if tech == "high" else ("brick", (0.9, 2.2, 1.2))
    b = building(P, x0, y0, W, D, 3, 3.4, wall, 0.3, 0.0, 5.0, name="building", roof=False, win=win)
    zs, top = b["zs"], b["top"]
    deck = top + 0.25
    n = max(1, round((deck - zs[-1]) / 0.18))
    ly = 0.4                                                       # the stair lane of the top storey (storey index 2)
    sx1 = x0 + 0.4 + n * 0.28
    hole = (x0 + 0.3, y0 + ly - 0.1, sx1, y0 + ly + 1.3)
    for a_ in ((x0, y0, x0 + W, hole[1]), (x0, hole[3], x0 + W, y0 + D), (x0, hole[1], hole[0], hole[3]), (hole[2], hole[1], x0 + W, hole[3])):
        P.box(a_[0], a_[1], top, a_[2], a_[3], deck, "roof_flat")
    P.stair(x0 + 0.4, y0 + ly, "+x", 1.2, zs[-1], deck, "concrete")
    hx0, hy0, hx1, hy1 = x0 + 0.1, y0 + 0.1, sx1 + 1.4, y0 + ly + 1.6
    P.wall(hx0, hy0, hx1, hy0, deck, 2.5, 0.15, wall)
    P.wall(hx0, hy1, hx1, hy1, deck, 2.5, 0.15, wall)
    P.wall(hx0, hy0, hx0, hy1, deck, 2.5, 0.15, wall)
    P.wall(hx1, hy0, hx1, hy1, deck, 2.5, 0.15, wall, [(0.2, 1.1, 0.0, 2.1)])
    P.door(hx1, hy0 + 0.65, deck, 1, 0, 0.9, 2.1, "out onto the roof")
    P.box(hx0 - 0.1, hy0 - 0.1, deck + 2.5, hx1 + 0.1, hy1 + 0.1, deck + 2.7, "roof_metal")
    P.room("roof stair house", hx0, hy0, hx1, hy1, deck, 2.5)
    for (a_, b_, c_, d_) in ((x0, y0, x0 + W, y0 + 0.15), (x0, y0 + D - 0.15, x0 + W, y0 + D),
                             (x0, y0, x0 + 0.15, y0 + D), (x0 + W - 0.15, y0, x0 + W, y0 + D)):
        P.box(a_, b_, deck, c_, d_, deck + 1.1, wall)                                             # the parapet
    P.spawns.append((x0 + W - 3.0, y0 + D - 3.0, deck))
    P.marks.append({"what": "roof terrace; the view north is the point of the place", "deck_z": round(deck, 2)})
    P.views += [((x0 + W - 2.0, y0 + 2.0, deck + 1.7), (x0 + W - 2.0, y0 + D + 60, deck - 2.0)),
                ((x0 + W * 0.3, y0 - 12, 1.6), (x0 + W / 2, y0 + D / 2, 6.0))]
    P.signature.update({"word": "roof_view", "w": W, "d": D, "tech": tech})


def build(P: C.Place):
    pr, r = P.params, P.rng
    kind = P.kind
    region = pr.get("region") or r.choice(["brick", "block", "concrete"])
    wall = WALL.get(region, "brick")
    word = pr.get("hall") or pr.get("bay") or pr.get("yard") or pr.get("family") or ""
    jit = lambda a, b: round(r.uniform(a, b), 1)    # noqa: E731
    if kind == "one_of_a_kind":
        P.notes.append("FIRST SHAPE ONLY -- needs Fable's plan (BUILD 134, 2026-12-04 section, rule 4)")
    tech = pr.get("tech") or ""
    if kind == "military":
        return build_military(P, word or "compound", wall)
    if word == "headframe":
        return build_headframe(P)
    if word == "plant_exterior":
        return build_plant(P)
    if word == "roof_view":
        return build_roof_view(P, tech)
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
        "bar": (jit(16, 22), jit(12, 16), 1, 0.6, 4.0, 4.2), "powerhouse": (jit(50, 64), jit(26, 32), 1, 0.75, 5.0, 14.0),
        "reactor_hall": (jit(40, 50), jit(34, 40), 1, 0.85, 5.0, 16.0),
        "control_room": (jit(30, 38), jit(20, 26), 1, 0.6, 4.5, 4.5),
        "turbine_hall": (jit(90, 120), jit(30, 36), 1, 0.88, 5.0, 16.0),
    }.get(word, (jit(24, 34), jit(16, 22), 1, 0.5, 5.0, 6.0))
    if P.id == "mont_ross_hangar" or (kind == "industry" and word == "hangar"):
        spec = (jit(56, 70), jit(40, 48), 1, 0.85, 5.0, 12.0)
        word = "hangar"
    W, D, storeys, frac, room_w, hall_h = spec
    if kind == "industry":
        wall = "metal_wall" if word in ("foundry", "hangar", "turbine_hall") else (
            "brick" if word == "powerhouse" else ("concrete_wall" if word in ("reactor_hall", "control_room") else "block"))
    win = (0.9, 2.2, 1.2)
    if tech == "high":
        wall, win = "concrete_wall", (0.3, 3.0, 2.6)          # smooth walls, glass from knee to ceiling
    ruin = bool(pr.get("ruin"))
    if ruin:
        P.open_sky = True
        P.notes.append("ruin: the roofs are broken by design (crumbling brick and flash shadows are the look's)")
    x0, y0 = -W / 2, 0.0
    lot(P, x0, y0, x0 + W, y0 + D, "asphalt" if kind != "industry" else "concrete")
    b = building(P, x0, y0, W, D, storeys, 3.4 if storeys > 1 else (3.6 if frac < 0.5 else 3.4), wall,
                 0.3, frac, room_w, hall_h, hall_door=2.4 if word not in ("hangar",) else 3.0,
                 hall_floor="wood_floor" if word in ("gym", "opera_house", "assembly") else "concrete",
                 floor="concrete" if kind == "industry" else "floor_tile", name=word or kind,
                 big_door=0.8 if word == "hangar" else (0.5 if word in ("powerhouse", "turbine_hall") else 0.0),
                 win=win, roof=not ruin)
    if ruin:
        P.flat_roof(x0 - 0.05, y0 - 0.05, b["xh"] + 0.05, y0 + D + 0.05, b["top"], "roof_flat", parapet=0.5, edge_word=wall)
        if b["hall"]:
            hx0, hy0, hx1, hy1 = b["hall"]
            for k in range(10):
                rx, ry = r.uniform(hx0 + 2, hx1 - 4), r.uniform(hy0 + 2, hy1 - 4)
                P.box(rx, ry, 0.15, rx + r.uniform(1, 3), ry + r.uniform(1, 3), 0.15 + r.uniform(0.3, 1.2), "brick")   # fallen roof
    if pr.get("with_house"):
        hxx = x0 + W + 14.0
        building(P, hxx, y0 + 2.0, 12.0, 10.0, 2, 3.0, wall, 0.3, 0.0, 4.0, name="the house beside it", floor="wood_floor", win=win)
        P.marks.append({"what": "the house beside the hall", "at": [round(hxx, 2), round(y0 + 2.0, 2)]})
    fixtures(P, b["hall"], word, 0.15, hall_h or 6.0)
    fixtures2(P, b["hall"], word, 0.15, hall_h or 6.0, x0 + W, y0 + D / 2)
    if word == "foundry":
        foundry_plan(P, r, x0, y0, W, D, wall, hall_h or 12.0)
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


def build_barricade(P, r):
    """BUILD 136 follow-up: three barricade plans, every number from the seed (version 3's one barricade was all three)."""
    plan = (P.params or {}).get("plan") or ["chicane", "pay_lane", "post"][P.seed % 3]
    road = round(r.uniform(8.0, 12.0), 1)
    turn = r.choice([0, 1])                  # the road runs east-west (0) or north-south (1)
    def at(x, y):                            # turn a plan point onto the road's line
        return (x, y) if not turn else (y, x)
    def box(x0, y0, z0, x1, y1, z1, w):
        (a0, b0), (a1, b1) = at(x0, y0), at(x1, y1)
        P.box(min(a0, a1), min(b0, b1), z0, max(a0, a1), max(b0, b1), z1, w)
    P.open_sky = True
    P.ground(-60, -60, 60, 60, "dirt")
    box(-60, -road / 2, 0.0, 60, road / 2, 0.04, "asphalt_worn")
    side = r.choice([-1, 1])                 # which side of the road the booth or hut stands
    def booth(cx, cy, w=3.0, d=3.0, word="block"):
        x0, y0 = cx - w / 2, cy - d / 2
        bx, by = min(at(x0, y0)[0], at(x0 + w, y0 + d)[0]), min(at(x0, y0)[1], at(x0 + w, y0 + d)[1])
        W_, D_ = (w, d) if not turn else (d, w)
        P.box(bx, by, 0.0, bx + W_, by + D_, 0.15, "concrete")
        if not turn:
            ys, yn = by, by + D_
            P.wall(bx, ys, bx + W_, ys, 0.15, 2.6, 0.15, word, [(W_ / 2 - 0.45, W_ / 2 + 0.45, 0.0, 2.1)] if cy < 0 else [(0.5, W_ - 0.5, 1.0, 2.0)])
            P.wall(bx, yn, bx + W_, yn, 0.15, 2.6, 0.15, word, [(W_ / 2 - 0.45, W_ / 2 + 0.45, 0.0, 2.1)] if cy > 0 else [(0.5, W_ - 0.5, 1.0, 2.0)])
            P.wall(bx, ys, bx, yn, 0.15, 2.6, 0.15, word, [(0.5, D_ - 0.5, 1.0, 2.0)])
            P.wall(bx + W_, ys, bx + W_, yn, 0.15, 2.6, 0.15, word, [(0.5, D_ - 0.5, 1.0, 2.0)])
            P.door(bx + W_ / 2, yn if cy > 0 else ys, 0.15, 0, 1 if cy > 0 else -1, 0.9, 2.1, "booth")
        else:
            xw, xe = bx, bx + W_
            P.wall(xw, by, xw, by + D_, 0.15, 2.6, 0.15, word, [(D_ / 2 - 0.45, D_ / 2 + 0.45, 0.0, 2.1)] if cy < 0 else [(0.5, D_ - 0.5, 1.0, 2.0)])
            P.wall(xe, by, xe, by + D_, 0.15, 2.6, 0.15, word, [(D_ / 2 - 0.45, D_ / 2 + 0.45, 0.0, 2.1)] if cy > 0 else [(0.5, D_ - 0.5, 1.0, 2.0)])
            P.wall(xw, by, xe, by, 0.15, 2.6, 0.15, word, [(0.5, W_ - 0.5, 1.0, 2.0)])
            P.wall(xw, by + D_, xe, by + D_, 0.15, 2.6, 0.15, word, [(0.5, W_ - 0.5, 1.0, 2.0)])
            P.door(xe if cy > 0 else xw, by + D_ / 2, 0.15, 1 if cy > 0 else -1, 0, 0.9, 2.1, "booth")
        P.flat_roof(bx - 0.3, by - 0.3, bx + W_ + 0.3, by + D_ + 0.3, 2.75, "roof_metal")
        P.room("booth", bx, by, bx + W_, by + D_, 0.15, 2.6)
        P.spawns.append((bx + W_ / 2, by + D_ / 2, 0.15))
    P.open_sky = False
    if plan == "chicane":
        n = r.randint(4, 8)
        gap = round(r.uniform(5.0, 7.5), 1)
        for k in range(n):
            x = -gap * (n - 1) / 2 + k * gap
            y = (-1 if k % 2 == 0 else 1) * (road / 2 - 2.0)
            box(x - 1.5, y - 0.3, 0.04, x + 1.5, y + 0.3, 0.85, "concrete")
            box(x - 1.5, y - 0.15, 0.85, x + 1.5, y + 0.15, 1.05, "concrete")
        booth(round(r.uniform(-6, 6), 1), side * (road / 2 + 3.0))
        for k in range(r.randint(6, 12)):                                               # sandbag walls
            x = -32 + k * 5 + r.uniform(-1, 1)
            if abs(x) < gap * n / 2:
                continue
            box(x, -side * (road / 2 + 2.5), 0.0, x + 3.5, -side * (road / 2 + 1.9), 1.1, "dirt")
    elif plan == "pay_lane":
        lane = 3.6
        for s_ in (-1, 1):                                                              # the funnel: barriers angled in
            for k in range(6):
                x = -18 + k * 3.0
                y = s_ * (road / 2 - 0.4 - k * (road / 2 - lane / 2 - 0.4) / 5)
                box(x - 1.4, y - 0.3, 0.04, x + 1.4, y + 0.3, 1.0, "concrete")
            box(-2.0, s_ * (lane / 2 + 0.3), 0.04, 14.0, s_ * (lane / 2 + 0.9), 1.0, "concrete")   # the lane's kerbs
        booth(2.0, side * (lane / 2 + 2.6), 3.2, 3.0)                                   # the pay window
        booth(9.0, -side * (lane / 2 + 3.4), 4.0, 3.5, "metal_wall")                     # the shed opposite
        box(4.8, -lane / 2, 0.04, 5.0, -lane / 2 + 0.2, 1.1, "metal")                   # the gate arm's post
        box(4.83, -lane / 2 + 0.03, 1.1, 4.97, -lane / 2 + 0.17, 4.6, "metal")           # the arm, standing raised
        P.marks.append({"what": "the gate arm, standing raised (lowered, it closes the lane)", "at": list(at(5.0, 0.0))})
    else:                                                                               # a militia post
        narrow = round(r.uniform(4.0, 5.0), 1)
        for k in range(4):                                                              # the container wall
            x = -6 + k * 6.2
            box(x, side * (narrow / 2 + 0.1), 0.04, x + 6.06, side * (narrow / 2 + 2.54), 2.6, "metal")
        cx = round(r.uniform(-14, -8), 1)
        cy = -side * (road / 2 + 5.0)
        for k in range(14):                                                             # the sandbag ring (a gap to walk in)
            a = 2 * math.pi * k / 16
            px, py = cx + 3.4 * math.cos(a), cy + 3.4 * math.sin(a)
            box(px - 0.6, py - 0.6, 0.0, px + 0.6, py + 0.6, 1.2, "dirt")
        booth(cx + 9.0, cy, 2.6, 2.6, "wood_siding")                                    # the hut
        box(-8.2, -road / 2, 0.04, -8.0, -road / 2 + 0.2, 1.1, "wood")                  # the pole gate's post
        box(-8.17, -road / 2 + 0.03, 1.1, -8.03, -road / 2 + 0.17, 1.1 + road, "wood")  # the pole, standing raised
        P.marks.append({"what": "the sandbagged post; the pole gate standing raised (lowered, it closes the road)", "at": list(at(cx, cy))})
    P.entrances.append(at(-55.0, 0.0) + (0.04,))
    P.exits.append(at(55.0, 0.0) + (0.04,))
    P.views += [(at(-30, -1) + (1.6,), (0, 0, 1.0)), (at(20, 8) + (1.6,), at(-10, 0) + (1.0,)), (at(0, -road) + (1.7,), (0, 0, 1.2))]
    P.signature.update({"word": "barricade", "plan": plan, "road": road, "turn": turn, "side": side})


def foundry_plan(P, r, x0, y0, W, D, wall, hall_h):
    """BUILD 136 follow-up: a foundry's footprint, one of four, mirrored east or west by the seed (version 3 made eight
    foundries one long hall at eight sizes)."""
    plan = (P.params or {}).get("plan") or ["long", "twin", "ell", "court"][P.seed % 4]
    mirror = (P.seed // 4) % 2
    x1, y1 = x0 + W, y0 + D
    east = (lambda a, w: a) if not mirror else (lambda a, w: x0 + x1 - a - w)   # a block placed from the east end, or the west
    far = y1
    if plan == "twin":
        W2, D2 = round(W * r.uniform(0.6, 0.8), 1), round(D * r.uniform(0.7, 0.9), 1)
        bx = east(x1 - W2, W2)
        b2 = building(P, bx, y1 + 12.0, W2, D2, 1, 3.4, wall, 0.3, 0.85, 4.5, hall_h, hall_door=2.4, hall_floor="concrete",
                      floor="concrete", name="the second hall", win=(0.9, 2.2, 1.2))
        fixtures(P, b2["hall"], "foundry", 0.15, hall_h)
        P.box(min(x0, bx), y1, 0.0, max(x1, bx + W2), y1 + 12.0, 0.02, "concrete")       # the yard between
        far = y1 + 12.0 + D2
    elif plan == "ell":
        Ww, Dw = round(r.uniform(16, 22), 1), round(r.uniform(22, 32), 1)
        bx = east(x1 - Ww, Ww)
        b2 = building(P, bx, y1 + 4.0, Ww, Dw, 1, 3.4, wall, 0.3, 0.8, 4.5, hall_h * 0.8, hall_door=2.4, hall_floor="concrete",
                      floor="concrete", name="the wing", win=(0.9, 2.2, 1.2))
        fixtures(P, b2["hall"], "foundry", 0.15, hall_h * 0.8)
        P.box(bx - 6, y1, 0.0, bx + Ww + 6, y1 + 4.0, 0.02, "concrete")
        far = y1 + 4.0 + Dw
    elif plan == "court":
        Ws, Ds = round(r.uniform(16, 22), 1), round(r.uniform(10, 14), 1)
        bx = east(x0 + 4.0, Ws)
        building(P, bx, y1 + 16.0, Ws, Ds, 2, 3.3, "brick", 0.3, 0.0, 4.5, None, floor="concrete",
                 name="the pattern shop", win=(0.9, 2.2, 1.2))
        P.box(x0, y1, 0.0, x1, y1 + 16.0, 0.02, "concrete")                              # the court
        sx = east(x1 - 8.0, 0.0)
        P.cylinder(sx, y1 + 22.0, 1.6, 0.0, round(r.uniform(24, 32), 1), "brick", sides=16, r_top=1.1)   # the stack
        for k in range(3):                                                                # sand bins
            P.box(sx - 9 + k * 3.2, y1 + 6.0, 0.0, sx - 6.4 + k * 3.2, y1 + 9.0, 1.2, "concrete")
        P.marks.append({"what": "the court: a pattern shop across it, the stack and the sand bins"})
        far = y1 + 16.0 + Ds
    else:
        sx = east(x1 + 6.0, 0.0) if not mirror else x0 - 6.0
        P.cylinder(sx, y0 + D * 0.7, 1.4, 0.0, round(r.uniform(22, 30), 1), "brick", sides=16, r_top=1.0)   # the stack
    if far > y1 + 20:
        P.ground(x0 - 30, y1 + 20, x1 + 30, far + 20, "grass")
    P.signature.update({"plan": plan, "mirror": mirror})


def build_military(P, word, wall):
    r = P.rng
    if word == "barricade":
        return build_barricade(P, r)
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
        P.box(x0, y0 + Dl, -0.5, x1, y0 + Dl + 1.0, 0.02, "concrete")                                 # the quay edge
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
