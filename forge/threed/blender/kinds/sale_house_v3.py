"""A sale house and a market pavilion, version 3 (BUILD 136 Part 5) -- Claude Opus, 2026-12-04. Version 2 with a ridge
cap on the block's roof. The room above the clerk's office is centred under the ridge, so two of the roof check's rays
ran exactly along the joint of the two slabs and slipped through it (a seam, not a hole: the numpy port of the check
finds none). A real roof has its ridge capped; now this one has too. Everything else is version 2 exactly.

--- version 2's own note ---
A sale house and a market pavilion, version 2 (BUILD 136 Part 5) -- Claude Opus, 2026-12-04. Version 1 with two
faults mended, found by its first build (the roof check: the room above the clerk's office saw the sky by 2 rays of 144):
the glass of the upstairs windows stopped at the spring line, leaving each round head open; and the block's roof was set
0.2 m outside its walls, leaving a sliver at the eaves. Here the glass fills the arch and the roof sits on the walls'
line, as the house kit's roofs do. Everything else is version 1 exactly.

--- version 1's own note ---
A sale house and a market pavilion, version 1 (BUILD 136 Part 5) -- Claude Opus, 2026-12-04. A rule script for Blender 5.x,
for two one-of-a-kind places that were a generic first shape (buildings_v2), now each given its own plan. Greybox:
structure only, no dressing, no lettering, no people. Everything square and true: built by careful hands, nothing crooked,
nothing weathered. Nothing here names a game; the plan words are the brief's.

  variant "sale_house": a street front in two parts. Left, a tall narrow two-storey gabled block: three round-arched
    windows upstairs over three round-arched doors. Right, a lower flat-parapet bay between two octagonal piers with one
    very wide round arch, closed by a tall iron bar gate (built standing open, its two leaves folded back inside; shut,
    they fill the arch). Behind the arch a covered sale floor with a low step for the lots and a lectern; a clerk's office
    in the two-storey block, its stair to the room above; a back wall of plank with one panel that opens (marked: it is
    the panel's own piece) and a door through to the building behind. The street is to the south.
  variant "market_pavilion": open on all four sides, 7.3 m square (24 ft), four heavy posts a side with braces, a low
    pyramid roof with deep eaves, a square louvred bell cupola on the peak, a raised step all round with rounded
    corners, low enough (one step) to walk up from any side and wide enough to walk all the way round a figure standing
    on it. Open sides: it has no room, so no roof check is asked of it.
Round arches are built in 0.2 m courses (a stepped head that reads round at the map camera's distance).

    blender --background --factory-startup --python sale_house_v1.py -- --spec <spec.json> --out <folder>
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common_v1 as C  # noqa: E402
from mathutils import Vector  # noqa: E402

COURSE = 0.2


def arched_front(P, x0, x1, y, z0, h, t, word, arches):
    """A wall along x at y from x0 to x1, z0 up h, with round-headed openings: arches = [(cx, r, sill, spring)] -- open
    from sill to spring at full width 2r, then a semicircle of radius r. Built in horizontal courses."""
    z = 0.0
    while z < h - 1e-6:
        dz = min(COURSE, h - z)
        zm = z + dz / 2
        opens = []
        for cx, r, sill, spring in arches:
            if zm < sill:
                continue
            if zm <= spring:
                opens.append((cx - r, cx + r))
            elif zm < spring + r:
                w = math.sqrt(max(0.0, r * r - (zm - spring) ** 2))
                if w > 0.05:
                    opens.append((cx - w, cx + w))
        opens.sort()
        cur = x0
        for a, b in opens:
            if a > cur:
                P.box(cur, y - t / 2, z0 + z, a, y + t / 2, z0 + z + dz, word)
            cur = max(cur, b)
        if cur < x1:
            P.box(cur, y - t / 2, z0 + z, x1, y + t / 2, z0 + z + dz, word)
        z += dz


def beam(P, a, b, s, word):
    """A square beam of side s from point a to point b (a brace)."""
    a, b = Vector(a), Vector(b)
    d = (b - a).normalized()
    up = Vector((0, 0, 1)) if abs(d.z) < 0.9 else Vector((1, 0, 0))
    u = d.cross(up).normalized() * (s / 2)
    w = d.cross(u).normalized() * (s / 2)
    c = [a + u + w, a - u + w, a - u - w, a + u - w, b + u + w, b - u + w, b - u - w, b + u - w]
    P._put(word, [tuple(p) for p in c], [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)])


def pyramid(P, cx, cy, half, z_eave, z_apex, t, word):
    """A closed pyramid roof slab: its top from the eave square to the apex, its underside t below."""
    q = [(cx - half, cy - half), (cx + half, cy - half), (cx + half, cy + half), (cx - half, cy + half)]
    v = [(x, y, z_eave) for x, y in q] + [(cx, cy, z_apex)] + [(x, y, z_eave - t) for x, y in q] + [(cx, cy, z_apex - t * 1.4)]
    f = [(i, (i + 1) % 4, 4) for i in range(4)]
    f += [((i + 1) % 4 + 5, i + 5, 9) for i in range(4)]
    f += [(i, i + 5, (i + 1) % 4 + 5, (i + 1) % 4) for i in range(4)]
    P._put(word, v, f)
    P.top_hide.add(word)


def octagon(cx, cy, r):
    return [(cx + r * math.cos(math.pi / 8 + k * math.pi / 4), cy + r * math.sin(math.pi / 8 + k * math.pi / 4)) for k in range(8)]


def street(P, x0, x1, y_front):
    P.ground(x0 - 12, y_front - 22, x1 + 12, y_front + 40, "dirt")
    P.box(x0 - 12, y_front - 16, 0.0, x1 + 12, y_front - 6, 0.04, "asphalt")
    P.box(x0 - 12, y_front - 6, 0.0, x1 + 12, y_front - 0.3, 0.15, "concrete")       # the sidewalk, kerb 0.15


def sale_house(P):
    t = 0.35
    BX1 = 7.0                                   # the block, x 0..7, y 0..10
    P1, P2 = 7.45, 17.35                        # the piers' centres; the bay between them
    BAY0, BAY1 = 7.9, 16.9
    D = 20.0                                    # the sale floor runs back to y = 20
    street(P, 0.0, 17.8, 0.0)
    P.box(0, 0, 0.0, 17.8, D + 0.2, 0.15, "concrete")                                   # the floor of the whole house
    P.box(BAY0, 0.2, 0.149, BAY1, D, 0.15, "plank")                                     # the sale floor's boards
    # -- the block: two storeys, the gable to the street
    z1, hh1, z2, hh2 = 0.15, 4.0, 4.45, 3.5
    arched_front(P, 0.0, BX1, 0.0, z1, hh1 + 0.3, t, "brick", [(1.25, 0.6, 0.0, 2.6), (3.5, 0.6, 0.0, 2.6), (5.75, 0.6, 0.0, 2.6)])
    arched_front(P, 0.0, BX1, 0.0, z2, hh2, t, "brick", [(1.25, 0.5, 0.9, 2.5), (3.5, 0.5, 0.9, 2.5), (5.75, 0.5, 0.9, 2.5)])
    for k, cx in enumerate((1.25, 3.5, 5.75)):
        P.door(cx, 0.0, z1, 0, -1, 1.2, 2.2 if k != 1 else 2.2, "the block's doors")
        P.box(cx - 0.5, -0.01, z2 + 0.9, cx + 0.5, 0.01, z2 + 3.0, "glass")          # v2: the glass fills the arch head too
    P.wall(0.0, 0.0, 0.0, 10.0, 0.0, z2 + hh2, t, "brick")                               # west
    P.wall(0.0, 10.0, BX1, 10.0, 0.0, z2 + hh2, t, "brick")                              # back of the block
    P.wall(BX1, 0.0, BX1, 10.0, 0.0, z2 + hh2, t, "brick", [(4.4, 5.6, 0.15, 2.35)])    # into the sale floor
    P.door(BX1, 5.0, z1, 1, 0, 1.2, 2.2, "the office into the sale floor")
    # the floor above, its stair up the west wall, the landing flush with the top step (BUILD 136's lesson)
    sx, sy0 = 0.35, 2.6
    top = P.stair(sx, sy0, "+y", 1.0, z1, z2, "wood")
    hole = (sx, sy0, sx + 1.02, top[1])
    for (a, b, c, d) in ((0.0, 0.0, BX1, hole[1]), (hole[2], hole[1], BX1, hole[3]), (0.0, hole[3], BX1, 10.0)):
        P.box(a, b, z2 - 0.3, c, d, z2, "wood")
    P.box(hole[2], hole[1], z2, hole[2] + 0.05, hole[3], z2 + 1.0, "wood")              # the rail on the open side
    P.room("clerk's office", 0.2, 0.2, BX1 - 0.2, 9.8, z1, hh1)
    P.room("the room above", 0.2, 0.2, BX1 - 0.2, 9.8, z2, hh2)
    P.counter(3.2, 6.0, 6.4, 6.6, z1, "wood", 1.0)                                      # the clerk's counter
    P.gable_roof(0.0, 0.0, BX1, 10.0, z2 + hh2, 42, 0.45, "roof_tiles", "brick", ridge="y")   # v2: on the walls' own line
    rz = z2 + hh2 + math.tan(math.radians(42)) * (BX1 / 2)                                  # v3: the ridge cap over the slabs' joint
    P.box(BX1 / 2 - 0.14, -0.5, rz - 0.12, BX1 / 2 + 0.14, 10.5, rz + 0.1, "roof_tiles")
    # -- the bay: two octagonal piers, a flat parapet, one very wide round arch
    for cx in (P1, P2):
        P.prism(octagon(cx, 0.0, 0.5), 0.0, 7.2, "brick")
        P.prism(octagon(cx, 0.0, 0.58), 7.2, 7.45, "concrete")                             # each pier's cap
    arched_front(P, BAY0, BAY1, 0.0, 0.0, 6.6, t, "brick", [(12.4, 4.0, 0.15, 2.4)])
    P.box(BAY0, -0.25, 6.6, BAY1, 0.25, 6.8, "concrete")                                   # the parapet's coping
    P.door(12.4, 0.0, 0.15, 0, -1, 8.0, 2.2, "the arch (its iron gate stands open)")
    # the gate: two leaves of iron bars folded back inside against the side walls (shut, they fill the arch)
    for x_wall, sgn in ((BAY0 + 0.25, 1), (BAY1 - 0.25, -1)):
        for k in range(26):
            y = 0.5 + k * 0.15
            P.box(x_wall, y - 0.015, 0.15, x_wall + sgn * 0.03, y + 0.015, 5.6, "metal")
        for zb in (0.4, 2.9, 5.5):
            P.box(x_wall, 0.45, zb, x_wall + sgn * 0.04, 0.5 + 25 * 0.15 + 0.05, zb + 0.06, "metal")
    P.marks.append({"what": "the iron bar gate, built standing open: two leaves folded back inside the arch (closed, it fills the arch)",
                    "rect": [BAY0, 0.4, BAY1, 4.4]})
    # -- the covered sale floor
    P.wall(P1, 10.0, P1, D, 0.0, 6.6, t, "brick")
    P.wall(P2, 0.0, P2, D, 0.0, 6.6, t, "brick")
    P.flat_roof(BX1, 0.25, BAY1 + 0.5, D + 0.2, 6.3, "roof_flat")
    P.box(9.0, 12.5, 0.15, 15.8, 15.5, 0.45, "plank")                                    # the low step for the lots
    P.box(12.1, 10.6, 0.15, 12.7, 11.1, 1.2, "wood")                                     # the lectern
    P.counters.append({"rect": [12.1, 10.6, 12.7, 11.1], "h": 1.05})
    P.room("the sale floor", BAY0, 0.3, BAY1, D - 0.2, 0.15, 6.15, kind="hall")
    # the back wall of plank: one panel that opens (its own piece, marked), and a door through to the building behind
    P.wall(P1, D, P2, D, 0.0, 6.6, 0.25, "plank", [(2.4, 3.4, 0.15, 2.15), (7.3, 8.7, 0.15, 2.35)], glass=False)
    P.box(P1 + 2.4, D - 0.06, 0.15, P1 + 3.4, D + 0.06, 2.15, "plank_dark")
    P.marks.append({"what": "the builders' pegged panel in the plank back wall: it opens (the panel is its own piece)",
                    "rect": [round(P1 + 2.4, 2), D - 0.1, round(P1 + 3.4, 2), D + 0.1]})
    P.door(P1 + 8.0, D, 0.15, 0, 1, 1.4, 2.2, "through to the building behind")
    P.box(P1 + 6.5, D + 0.2, 0.0, P1 + 9.5, D + 6.0, 0.15, "concrete")                     # the yard behind
    P.entrances.append((12.4, -11.0, 0.04))
    P.exits.append((P1 + 8.0, D + 4.0, 0.15))
    P.exits.append((-8.0, -11.0, 0.04))
    P.spawns += [(12.4, 7.0, 0.15), (4.5, 4.0, 0.15), (4.5, 2.0, z2)]
    P.views += [((12.4, -9.0, 1.7), (12.4, 6.0, 3.5)), ((3.0, -6.0, 1.7), (9.0, 0.0, 6.0)),
                ((12.4, 3.0, 1.7), (12.4, 14.0, 1.0)), ((10.0, D - 2.0, 1.7), (12.4, 2.0, 2.5))]
    P.signature.update({"plan": "sale_house", "w": 17.8, "d": D, "storeys": 2, "arch_m": 8.0})
    P.notes.append("a real plan (BUILD 136 Part 5), still greybox: no lettering over the arch, no dressing, nobody")


def market_pavilion(P):
    S = 7.3                                      # 24 ft a side, to the posts' outer faces
    h = S / 2
    street(P, -12.0, 12.0, -6.0)
    step = 0.18                                  # one step up from any side
    m, rc = 0.9, 0.6                             # the step's margin past the posts, and its corners' radius
    q = h + m
    pts = []
    for cx, cy, a0 in ((q - rc, q - rc, 0), (-q + rc, q - rc, 90), (-q + rc, -q + rc, 180), (q - rc, -q + rc, 270)):
        for k in range(5):
            a = math.radians(a0 + k * 22.5)
            pts.append((cx + rc * math.cos(a), cy + rc * math.sin(a)))
    P.prism(pts, 0.0, step, "stone")
    z0, ztop = step, step + 3.0
    s = 0.32                                     # heavy posts
    at = [-h + s / 2, -h / 3, h / 3, h - s / 2]  # four a side (the corners shared)
    posts = set()
    for a in at:
        for (x, y) in ((a, -h + s / 2), (a, h - s / 2), (-h + s / 2, a), (h - s / 2, a)):
            posts.add((round(x, 3), round(y, 3)))
    for x, y in posts:
        P.box(x - s / 2, y - s / 2, z0, x + s / 2, y + s / 2, ztop, "wood")
    pl = 0.34                                    # the plates the roof sits on, round the top of the posts
    for (a, b, c, d) in ((-h, -h, h, -h + pl), (-h, h - pl, h, h), (-h, -h + pl, -h + pl, h - pl), (h - pl, -h + pl, h, h - pl)):
        P.box(a, b, ztop, c, d, ztop + 0.3, "wood")
    # braces: from each post up to the plate, along the side, both ways where there is room
    br = 0.7
    for x, y in posts:
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            on_side = (abs(abs(y) - (h - s / 2)) < 1e-3 and dy == 0) or (abs(abs(x) - (h - s / 2)) < 1e-3 and dx == 0)
            if not on_side or abs(x + dx * (br + s)) > h or abs(y + dy * (br + s)) > h:
                continue
            a = (x + dx * s / 2, y + dy * s / 2, ztop - br)
            b = (x + dx * (s / 2 + br), y + dy * (s / 2 + br), ztop)
            beam(P, a, b, 0.14, "wood")
    eave = ztop + 0.3
    over = 1.2                                   # deep eaves
    apex = eave + (h + over) * math.tan(math.radians(20))
    pyramid(P, 0.0, 0.0, h + over, eave, apex, 0.18, "shingle")
    # the square louvred bell cupola on the peak, its own little pyramid cap
    c = 0.65
    zc0 = apex - 0.55
    for (a, b) in ((-c, -c), (c - 0.12, -c), (-c, c - 0.12), (c - 0.12, c - 0.12)):
        P.box(a, b, zc0, a + 0.12, b + 0.12, apex + 1.1, "wood")                         # its corner posts
    P.box(-c, -c, zc0, c, c, apex + 0.05, "wood")                                         # its base
    for k in range(6):                                                                     # the louvres, four faces
        z = apex + 0.15 + k * 0.15
        for (a, b, cc, d) in ((-c + 0.12, -c, c - 0.12, -c + 0.05), (-c + 0.12, c - 0.05, c - 0.12, c),
                              (-c, -c + 0.12, -c + 0.05, c - 0.12), (c - 0.05, -c + 0.12, c, c - 0.12)):
            P.box(a, b, z, cc, d, z + 0.06, "wood")
    P.box(-c, -c, apex + 1.1, c, c, apex + 1.18, "wood")
    pyramid(P, 0.0, 0.0, c + 0.2, apex + 1.18, apex + 1.75, 0.08, "shingle")
    P.marks.append({"what": "the bell hangs in the cupola (the bell is its own piece)", "at": [0.0, 0.0]})
    P.marks.append({"what": "a figure stands on the step; a player walks all the way round it (the posts stand 2.1 m apart)",
                    "at": [0.0, 0.0]})
    P.entrances.append((0.0, -14.0, 0.04))
    P.exits.append((0.0, 14.0, 0.0))
    P.exits.append((-16.0, -14.0, 0.04))
    P.spawns += [(0.0, 0.0, step), (0.0, -h - 0.45, step)]
    P.views += [((0.0, -12.0, 1.7), (0.0, 0.0, 2.5)), ((9.0, -9.0, 1.7), (0.0, 0.0, 3.0)),
                ((0.0, 0.0, 1.7), (0.0, 6.0, 2.0)), ((-9.0, 7.0, 1.7), (0.0, 0.0, 3.0))]
    P.signature.update({"plan": "market_pavilion", "side_m": S, "posts": len(posts)})
    P.notes.append("a real plan (BUILD 136 Part 5), still greybox: open on four sides, so it has no room and no roof check")


def build(P):
    v = (P.params or {}).get("variant") or "sale_house"
    (market_pavilion if v == "market_pavilion" else sale_house)(P)


if __name__ == "__main__":
    spec, out = C.start()
    P = C.Place(spec, out)
    build(P)
    P.finish()
