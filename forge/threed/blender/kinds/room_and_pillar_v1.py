"""Room and pillar, version 1 (BUILD 134 Part 1) -- Claude Opus, the forge lane, 2026-12-04. A rule script for Blender 5.x.

The structure of a city in a room-and-pillar mine from parameters: grid (pillars across x and y), district, lit, seed.
A regular grid of pillars about 18 by 24 m with halls 16 m wide and 7.6 m high between them, a flat floor and a flat
roof, walls of rock round the stage with the main hall running on out of it. NOTHING IS EVER CUT INTO A PILLAR: every
building stands free in a hall, at least 1.5 m from any pillar. Districts:
  landing       the shaft at a hall crossing (its walls up through the roof), the cage, booths, market stalls
  rows          lines of small houses down the halls
  shops         machine shops, a foundry bay and a meeting hall
  gardens       raised beds and lamp frames
  names         free-standing walls of salt block (never a pillar)
  mirror        the low workings flooded: a still water plane, pillars standing in it, a causeway
  old_workings  unlit halls; free-standing niches along one hall
  walled_hall   one hall closed at both ends: a public front of rooms, a sealed space behind it, a lift shaft through its roof
  cut           a terraced canyon dug down through one hall line (benches 3.5 m apart, gantry bridges at each level, stairs
                on its benches); a first shape, marked "needs Fable's plan"
Surfaces are NAMED SLOTS for their own material later (salt that glows lit from behind): salt_floor, salt_pillar,
salt_ceiling, salt_block, salt_wall. They have no shelf picture on purpose; the report lists them. No people, no
dressing, no words. Nothing here names a game.

    blender --background --factory-startup --python room_and_pillar_v1.py -- --spec <spec.json> --out <folder>
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common_v1 as C  # noqa: E402
import buildings_v2 as B  # noqa: E402

PW, PD, HW, HH = 18.0, 24.0, 16.0, 7.6
MARGIN = 1.5


def build(P: C.Place):
    pr, r = P.params, P.rng
    district = pr.get("district") or "rows"
    lit = bool(pr.get("lit", True))
    P.underground = True
    nx, ny = (pr.get("grid") or [4, 3])
    W = nx * PW + (nx + 1) * HW
    D = ny * PD + (ny + 1) * HW
    x0, y0 = -W / 2, -D / 2
    hx = [x0 + j * (PW + HW) + HW / 2 for j in range(nx + 1)]      # centres of the north-south halls
    hy = [y0 + k * (PD + HW) + HW / 2 for k in range(ny + 1)]      # centres of the east-west halls
    pillars = []
    for j in range(nx):
        for k in range(ny):
            px0 = x0 + HW + j * (PW + HW)
            py0 = y0 + HW + k * (PD + HW)
            pillars.append((px0, py0, px0 + PW, py0 + PD))
    yc = hy[len(hy) // 2]
    cut = district == "cut"
    # ---- floor, roof, pillars, the walls round the stage (the main east-west hall runs on out at both ends)
    if cut:
        P.box(x0, y0, -0.3, x0 + W, yc - HW / 2, 0.0, "salt_floor")
        P.box(x0, yc + HW / 2, -0.3, x0 + W, y0 + D, 0.0, "salt_floor")
    else:
        P.box(x0, y0, -0.3, x0 + W, y0 + D, 0.0, "salt_floor")
    P.box(x0 - 1.0, y0 - 1.0, HH, x0 + W + 1.0, y0 + D + 1.0, HH + 0.6, "salt_ceiling")
    P.top_hide.add("salt_ceiling")
    for (a, b, c, d) in pillars:
        P.box(a, b, -0.3, c, d, HH, "salt_pillar")
    open_w = HW - 2.0
    for (wx, side) in ((x0, -1), (x0 + W, 1)):
        P.wall(wx, y0, wx, y0 + D, -0.3, HH + 0.3, 1.0, "salt_wall",
               [(yc - y0 - open_w / 2, yc - y0 + open_w / 2, 0.0, HH + 0.3)])
    P.wall(x0, y0, x0 + W, y0, -0.3, HH + 0.3, 1.0, "salt_wall")
    P.wall(x0, y0 + D, x0 + W, y0 + D, -0.3, HH + 0.3, 1.0, "salt_wall")
    # the hall runs on beyond the stage at both ends, then is closed by rock (out of sight)
    endz = -7.6 if cut else -0.3
    for (sx, ex) in ((x0 - 30.0, x0), (x0 + W, x0 + W + 30.0)):
        if not cut:
            P.box(sx, yc - HW / 2, -0.3, ex, yc + HW / 2, 0.0, "salt_floor")
        P.box(sx, yc - HW / 2 - 1.0, -0.3, ex, yc - HW / 2, HH, "salt_wall")
        P.box(sx, yc + HW / 2, -0.3, ex, yc + HW / 2 + 1.0, HH, "salt_wall")
        P.box(sx, yc - HW / 2 - 1.0, HH, ex, yc + HW / 2 + 1.0, HH + 0.6, "salt_ceiling")
    P.box(x0 - 31.0, yc - HW / 2 - 1.0, endz, x0 - 30.0, yc + HW / 2 + 1.0, HH, "salt_wall")
    P.box(x0 + W + 30.0, yc - HW / 2 - 1.0, endz, x0 + W + 31.0, yc + HW / 2 + 1.0, HH, "salt_wall")
    # ---- the halls as rooms (every one is roofed by the rock), and lamps where the halls are lit
    for k, y in enumerate(hy):
        P.room(f"hall row {k + 1}", x0, y - HW / 2, x0 + W, y + HW / 2, 0.0, HH, kind="hall")
    for j, x in enumerate(hx):
        P.room(f"hall line {j + 1}", x - HW / 2, y0, x + HW / 2, y0 + D, 0.0, HH, kind="hall")
    if lit:
        for y in hy:
            for xx in range(int(W // 14)):
                P.lamps.append((x0 + 7 + xx * 14, y, HH - 0.8, 400.0, (1.0, 0.82, 0.6)))
    else:
        P.lamps += [(x0 + 8, yc, 2.0, 300.0, (0.9, 0.75, 0.55)), (x0 + W / 2, yc, 2.0, 200.0, (0.9, 0.75, 0.55))]
    P.entrances.append((x0 - 20.0, yc, 0.0))
    P.exits.append((x0 + W + 20.0, yc, 0.0))
    # ---- the district
    fn = {"landing": landing, "rows": rows, "shops": shops, "gardens": gardens, "names": names, "mirror": mirror,
          "old_workings": old_workings, "walled_hall": walled_hall, "cut": the_cut}.get(district, rows)
    fn(P, r, x0, y0, W, D, hx, hy, yc)
    P.views.insert(0, ((x0 - 10.0, yc, 1.7), (x0 + W / 2, yc, 2.5)))
    P.views.append(((hx[1], hy[1], 1.7), (hx[2], hy[-1], 3.0)))
    P.signature.update({"district": district, "grid": [nx, ny], "lit": lit})
    P.notes.append("surfaces salt_* are named slots for their own material (salt lit from behind); no shelf picture on purpose")
    P.notes.append("nothing stands within 1.5 m of a pillar, and nothing is cut into one")


def segments_x(hx, hy, k, x0, W):
    """The stretches of east-west hall row k between north-south hall crossings (x ranges)."""
    return [(hx[j] + HW / 2, hx[j + 1] - HW / 2) for j in range(len(hx) - 1)]


def little_house(P, x, y, w=9.0, d=8.0, name="house"):
    """A small free-standing house, one storey, a door at its west end, a flat roof (under the rock)."""
    B.building(P, x, y, w, d, 1, 3.0, "metal_wall", 0.2, 0.0, 4.2, name=name, floor="concrete")


def landing(P, r, x0, y0, W, D, hx, hy, yc):
    cx, cy = hx[len(hx) // 2], yc
    s = 7.0
    # the shaft at the crossing: its walls from the floor up through the rock; the cage inside; the door to the hall
    P.wall(cx - s / 2, cy - s / 2, cx + s / 2, cy - s / 2, 0.0, HH + 14.0, 0.5, "concrete_wall", [(s / 2 - 1.5, s / 2 + 1.5, 0.0, 2.4)])
    P.door(cx, cy - s / 2, 0.0, 0, -1, 3.0, 2.2, "shaft gate")
    P.wall(cx - s / 2, cy + s / 2, cx + s / 2, cy + s / 2, 0.0, HH + 14.0, 0.5, "concrete_wall")
    P.wall(cx - s / 2, cy - s / 2, cx - s / 2, cy + s / 2, 0.0, HH + 14.0, 0.5, "concrete_wall")
    P.wall(cx + s / 2, cy - s / 2, cx + s / 2, cy + s / 2, 0.0, HH + 14.0, 0.5, "concrete_wall")
    P.box(cx - s / 2, cy - s / 2, HH + 14.0, cx + s / 2, cy + s / 2, HH + 14.5, "concrete_wall")
    P.box(cx - 2.0, cy - 1.0, 0.0, cx - 1.9, cy + 2.5, 2.6, "steel_grate")                      # the cage's sides
    P.box(cx + 1.9, cy - 1.0, 0.0, cx + 2.0, cy + 2.5, 2.6, "steel_grate")
    P.box(cx - 2.0, cy + 2.4, 0.0, cx + 2.0, cy + 2.5, 2.6, "steel_grate")
    P.box(cx - 2.0, cy - 1.0, 2.6, cx + 2.0, cy + 2.5, 2.7, "steel_grate")
    P.room("shaft foot", cx - s / 2, cy - s / 2, cx + s / 2, cy + s / 2, 0.0, HH + 14.0)
    P.marks.append({"what": "the cage at the foot of the shaft (the hoist bell is dressing)", "at": [round(cx, 2), round(cy, 2)]})
    P.spawns.append((cx, cy - 2.4, 0.0))
    # customs: two small booths beside the shaft gate
    for dx in (-6.5, 1.5):
        little_house(P, cx + dx, cy - s / 2 - 7.5, 5.0, 4.0, "customs booth")
    # the market: stalls down the halls either side of the crossing
    for (a, b) in segments_x(hx, hy, 0, x0, W):
        if abs((a + b) / 2 - cx) > 40:
            continue
        for y in (yc - HW / 2 + MARGIN + 1.0, yc + HW / 2 - MARGIN - 3.0):
            x = a + MARGIN
            while x + 3.0 < b - MARGIN:
                P.counter(x, y, x + 3.0, y + 0.5, 0.0, "wood", 0.95)
                P.box(x, y + 1.6, 0.0, x + 0.1, y + 2.0, 2.6, "metal")
                P.box(x + 2.9, y + 1.6, 0.0, x + 3.0, y + 2.0, 2.6, "metal")
                P.box(x - 0.1, y - 0.3, 2.6, x + 3.1, y + 2.1, 2.7, "wood")
                x += 3.6
    P.views.append(((cx - 12.0, cy - s / 2 - 10.0, 1.7), (cx, cy, 3.0)))


def rows(P, r, x0, y0, W, D, hx, hy, yc):
    n = 0
    for k, y in enumerate(hy):
        for (a, b) in segments_x(hx, hy, k, x0, W):
            x = a + MARGIN
            for side in (-1, 1):
                xx = a + MARGIN
                while xx + 9.0 <= b - MARGIN:
                    yy = (y - HW / 2 + MARGIN) if side < 0 else (y + 1.0)
                    little_house(P, xx, yy, 8.0, 5.5, "house")
                    n += 1
                    xx += 8.0 + r.uniform(0.8, 2.0)
                    if n > 40:
                        return
    P.marks.append({"what": f"{n} small houses in lines between the pillars (laundry across the hall is dressing)"})


def shops(P, r, x0, y0, W, D, hx, hy, yc):
    # the meeting hall and machine shops in the east-west halls, a foundry bay in the main one
    a, b = hx[0] + HW / 2 + MARGIN, hx[-1] - HW / 2 - MARGIN
    B.building(P, a, yc - 6.0, min(40.0, b - a), 12.0, 1, 3.4, "brick", 0.3, 0.75, 5.0, 6.0, name="foundry bay",
               floor="concrete", big_door=0.5)
    for k in (0, len(hy) - 1):
        y = hy[k]
        for (sa, sb) in segments_x(hx, hy, k, x0, W)[:2]:
            B.building(P, sa + MARGIN, y - 5.5, sb - sa - 2 * MARGIN, 11.0, 1, 3.4, "metal_wall", 0.2, 0.6, 4.0, 5.5,
                       name="machine shop", floor="concrete")
    P.marks.append({"what": "the meeting hall is the foundry bay's hall for now (Fable's plan names which)"})


def gardens(P, r, x0, y0, W, D, hx, hy, yc):
    for y in hy:
        for (a, b) in segments_x(hx, hy, 0, x0, W):
            for row in range(3):
                yy = y - 4.5 + row * 3.4
                P.box(a + MARGIN, yy, 0.0, b - MARGIN, yy + 1.2, 0.6, "wood")
            for x in (a + MARGIN, b - MARGIN - 0.2):
                P.box(x, y - 5.5, 0.0, x + 0.2, y - 5.3, 4.2, "metal")
                P.box(x, y + 5.3, 0.0, x + 0.2, y + 5.5, 4.2, "metal")
            P.box(a + MARGIN, y - 5.5, 4.2, b - MARGIN, y + 5.5, 4.3, "steel_grate")             # the lamp frame
            P.lamps.append(((a + b) / 2, y, 3.9, 600.0, (0.85, 0.55, 1.0)))
    P.marks.append({"what": "raised beds under grow-lamp frames"})


def names(P, r, x0, y0, W, D, hx, hy, yc):
    for (a, b) in segments_x(hx, hy, 0, x0, W):
        for y in (yc - 4.0, yc + 3.4):
            x = a + MARGIN
            while x + 8.0 <= b - MARGIN:
                P.box(x, y, 0.0, x + 8.0, y + 0.6, 2.4, "salt_block")
                x += 9.0
    P.marks.append({"what": "free-standing walls of salt block for the names (never a pillar); the lamps are never turned down"})
    P.lamps += [(x0 + W * t, yc, 3.0, 300.0, (1.0, 0.85, 0.65)) for t in (0.2, 0.4, 0.6, 0.8)]


def mirror(P, r, x0, y0, W, D, hx, hy, yc):
    wz = 0.35
    P._put("water", [(x0, y0, wz), (x0 + W, y0, wz), (x0 + W, y0 + D, wz), (x0, y0 + D, wz)], [(0, 1, 2, 3)])
    P.no_recalc.add("water")
    P.box(x0 - 30, yc - 1.0, 0.0, x0 + W + 30, yc + 1.0, 0.6, "wood")                           # the causeway
    P.marks.append({"what": "still brine over the floor (0.35 m); a causeway down the main hall", "water_z": wz})
    P.entrances[:] = [(x0 - 20.0, yc, 0.6)]
    P.exits[:] = [(x0 + W + 20.0, yc, 0.6)]


def old_workings(P, r, x0, y0, W, D, hx, hy, yc):
    y = hy[0]
    for (a, b) in segments_x(hx, hy, 0, x0, W):
        x = a + MARGIN
        while x + 3.0 <= b - MARGIN:
            yb = y + HW / 2 - MARGIN - 0.5
            P.box(x, yb, 0.0, x + 3.0, yb + 0.5, 2.6, "salt_block")                              # a niche: back and sides
            P.box(x, yb - 1.2, 0.0, x + 0.4, yb, 2.6, "salt_block")
            P.box(x + 2.6, yb - 1.2, 0.0, x + 3.0, yb, 2.6, "salt_block")
            x += 4.0
    P.marks.append({"what": "free-standing niches along the first hall (never cut into a pillar)"})


def walled_hall(P, r, x0, y0, W, D, hx, hy, yc):
    """One stretch of hall closed at both ends: a public front of rooms, a sealed space behind, a lift shaft through
    the roof into the sealed space (hidden from the front)."""
    k = 0
    y = hy[k]
    a, b = segments_x(hx, hy, k, x0, W)[0]
    ys0, ys1 = y - HW / 2, y + HW / 2
    P.wall(a, ys0, a, ys1, 0.0, HH, 0.6, "brick", [(HW / 2 - 1.0, HW / 2 + 1.0, 0.0, 2.2)])         # the front, with its door
    P.door(a, y, 0.0, -1, 0, 2.0, 2.2, "front door")
    P.wall(b, ys0, b, ys1, 0.0, HH, 0.6, "brick")                                                # the far end, closed
    front = a + 9.0
    P.wall(front, ys0, front, ys1, 0.0, HH, 0.4, "brick")                                         # the sealed wall: no door
    P.wall(a, y, front, y, 0.0, 3.0, 0.15, "plaster", [(4.0, 5.0, 0.0, 2.1)])
    P.door(a + 4.5, y, 0.0, 0, 1, 1.0, 2.1, "front room")
    P.box(a, ys0, 3.0, front, ys1, 3.2, "plaster")                                                # the front's ceiling
    P.room("front rooms", a, ys0, front, ys1, 0.0, 3.0)
    P.room("sealed space", front, ys0, b, ys1, 0.0, HH)
    lx, ly = (front + b) / 2, y
    P.wall(lx - 1.8, ly - 1.8, lx + 1.8, ly - 1.8, HH, 12.0, 0.3, "concrete_wall")              # the lift shaft above the roof
    P.wall(lx - 1.8, ly + 1.8, lx + 1.8, ly + 1.8, HH, 12.0, 0.3, "concrete_wall")
    P.wall(lx - 1.8, ly - 1.8, lx - 1.8, ly + 1.8, HH, 12.0, 0.3, "concrete_wall")
    P.wall(lx + 1.8, ly - 1.8, lx + 1.8, ly + 1.8, HH, 12.0, 0.3, "concrete_wall")
    P.box(lx - 1.8, ly - 1.8, HH + 12.0, lx + 1.8, ly + 1.8, HH + 12.3, "concrete_wall")
    P.box(lx - 1.4, ly - 1.4, 0.0, lx + 1.4, ly + 1.4, 0.15, "steel_grate")                    # the cab's landing
    P.marks.append({"what": "lift shaft through the roof into the sealed space (the cut in the roof is for the next version)",
                    "at": [round(lx, 2), round(ly, 2)], "sealed_rect": [round(front, 2), round(ys0, 2), round(b, 2), round(ys1, 2)]})
    P.spawns.append((a + 2.0, y - 3.0, 0.0))
    P.views.append(((a - 6.0, y, 1.7), (a, y, 2.5)))


def the_cut(P, r, x0, y0, W, D, hx, hy, yc):
    """The terraced canyon along the main hall: top bench 2.5 m each side, a second bench 3.5 m down, the bottom 7 m
    down with brine; stairs on the benches, gantry bridges across at each level."""
    P.notes.append("THE CUT is a first shape -- needs Fable's plan (the hero view)")
    L0, L1, BOT = 0.0, -3.5, -7.0
    w0, w1 = 2.5, 2.5
    xa, xb = x0 - 30.0, x0 + W + 30.0
    for s in (-1, 1):
        o0 = yc + s * (HW / 2)
        o1 = yc + s * (HW / 2 - w0)
        o2 = yc + s * (HW / 2 - w0 - w1)
        P.box(xa if s else xa, min(o0, o1), BOT - 0.6, xb, max(o0, o1), L0, "salt_floor")       # the top bench
        P.box(xa, min(o1, o2), BOT - 0.6, xb, max(o1, o2), L1, "salt_floor")                    # the second bench
    P.box(xa, yc - (HW / 2 - w0 - w1), BOT - 0.6, xb, yc + (HW / 2 - w0 - w1), BOT, "salt_floor")
    P._put("water", [(xa, yc - 2.5, BOT + 0.3), (xb, yc - 2.5, BOT + 0.3), (xb, yc + 2.5, BOT + 0.3), (xa, yc + 2.5, BOT + 0.3)],
           [(0, 1, 2, 3)])
    P.no_recalc.add("water")
    n = 0
    for j in range(len(hx)):
        x = hx[j] - 3.0
        for s in (-1, 1):
            # a stair on the second bench up to the top, and one on the bottom up to the second bench
            y1_ = yc + s * (HW / 2 - w0) - (1.2 if s > 0 else 0.0)        # against the top bench's edge
            P.stair(x, y1_, "+x", 1.2, L1, L0, "concrete")
            yb = yc + s * (HW / 2 - w0 - w1) - (1.2 if s > 0 else 0.0)    # against the second bench's edge
            P.stair(x - 7.0, yb, "+x", 1.2, BOT, L1, "concrete")
            n += 2
        if j % 2 == 0:
            bx = hx[j] + 4.0
            P.box(bx, yc - (HW / 2 - w0) - 0.2, L0 - 0.3, bx + 2.5, yc + (HW / 2 - w0) + 0.2, L0, "steel_grate")    # gantry, top
            P.box(bx, yc - (HW / 2 - w0 - w1) - 0.2, L1 - 0.3, bx + 2.5, yc + (HW / 2 - w0 - w1) + 0.2, L1, "steel_grate")
            for z in (L0, L1):
                half = (HW / 2 - w0) if z == L0 else (HW / 2 - w0 - w1)
                for e in (bx, bx + 2.45):
                    P.box(e, yc - half, z, e + 0.05, yc + half, z + 1.05, "metal")
    for t in range(0, int(W // 10) + 1):
        x = x0 + t * 10
        for z, half in ((L0, HW / 2 - w0), (L1, HW / 2 - w0 - w1)):
            for s in (-1, 1):
                P.lamps.append((x, yc + s * half, z + 1.0, 120.0, (1.0, 0.8, 0.55)))
    P.lamps.append((x0 + W / 2, yc, BOT + 1.0, 400.0, (0.5, 0.7, 1.0)))
    P.room("the cut, second bench", x0, yc - (HW / 2 - w0), x0 + W, yc + (HW / 2 - w0), L1, HH - L1, kind="hall")
    P.room("the cut, bottom", x0, yc - (HW / 2 - w0 - w1), x0 + W, yc + (HW / 2 - w0 - w1), BOT, HH - BOT, kind="hall")
    P.marks.append({"what": f"the Cut: benches at 0, -3.5 and -7 m, {n} stairs, gantry bridges every other crossing, brine at the bottom"})
    P.entrances[:] = [(x0 - 20.0, yc + s * (HW / 2 - 1.0), 0.0) for s in (1,)]
    P.exits[:] = [(x0 + W + 20.0, yc + HW / 2 - 1.0, 0.0), (x0 + W / 2, yc, BOT)]
    P.views.insert(0, ((x0 - 5.0, yc + HW / 2 - 1.2, 1.7), (x0 + W, yc, -4.0)))


if __name__ == "__main__":
    spec, out = C.start()
    P = C.Place(spec, out)
    build(P)
    P.finish()
