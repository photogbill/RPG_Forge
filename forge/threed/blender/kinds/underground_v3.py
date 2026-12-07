"""Underground, version 3 (BUILD 134 Part 1) -- v3: the silo tube stands in the bottom level only (v2 ran it up through the
levels above and cut their halls: the hardened sites failed the walk check), and its pit counts as a room. Version 2 notes
follow.
Underground, version 2 (BUILD 134 Part 1) -- Claude Opus, the forge lane, 2026-12-04. v2: the tunnel chamber's floor
now runs through the blast door (v1 left 0.6 m with no floor under it: cheyenne_approach failed the walk check).
Otherwise the same as version 1. A rule script for Blender 5.x.

The structure of a place below ground, from parameters: variant (facility | vault | silo | tunnel), levels, seed.
  facility  a headhouse on the surface over a stair shaft; on every level a blast-door vestibule, a spine corridor with
            rooms each side and one large room at its end (an operations hall, a server hall).
  vault     a hall on the surface, one level down: a short corridor and a vault room behind walls a metre thick.
  silo      a hatch house on the surface; levels down the stair shaft to a launch-control room and, at the bottom, the
            ring of rooms round a silo tube 8 m across (its top under a closure slab on the surface pad).
  tunnel    a portal in a hillside, a road tunnel 6 m wide running in, and a blast-door chamber at its end.
Stairs are switchback flights in a shaft (rise about 0.18 m), every level is roofed by the floor above, and every door
has floor both sides. No people, no dressing, no words. Nothing here names a game.

    blender --background --factory-startup --python underground_v1.py -- --spec <spec.json> --out <folder>
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common_v1 as C  # noqa: E402

RUN = 0.28
LAND = 1.4
FW = 1.1          # a flight's width


def ring(P, cx, cy, r_in, r_out, z0, z1, word, sides=24, gap=None):
    """A round wall from prisms. gap: (angle_deg, width_m) left open for a doorway."""
    for k in range(sides):
        a0, a1 = 2 * math.pi * k / sides, 2 * math.pi * (k + 1) / sides
        if gap:
            mid = math.radians(gap[0])
            am = (a0 + a1) / 2
            d = abs((am - mid + math.pi) % (2 * math.pi) - math.pi) * r_out
            if d < gap[1] / 2 + 0.3:
                continue
        pts = [(cx + r_in * math.cos(a0), cy + r_in * math.sin(a0)), (cx + r_out * math.cos(a0), cy + r_out * math.sin(a0)),
               (cx + r_out * math.cos(a1), cy + r_out * math.sin(a1)), (cx + r_in * math.cos(a1), cy + r_in * math.sin(a1))]
        P.prism(pts, z0, z1, word)


def shaft_size(drops):
    n = max(max(1, round((d / 2) / 0.18)) for d in drops)
    return n, n * RUN + 2 * LAND


def shaft(P, sx0, sy0, zs, length):
    """A switchback stair shaft. zs: the floor heights from the top (surface) down. The south landing at each level is
    part of that level's floor; a door in the shaft's south wall leads out of it."""
    sx1, sy1 = sx0 + 2 * FW + 0.4, sy0 + length
    for k in range(1, len(zs)):
        za, zb = zs[k - 1], zs[k]
        zm = (za + zb) / 2
        n = max(1, round(((za - zb) / 2) / 0.18))
        ym = sy0 + LAND + n * RUN                                                              # where the flights end
        P.box(sx0, ym, zm - 0.3, sx1, sy1, zm, "concrete")                                     # the north (mid) landing
        P.stair(sx0 + 0.15, ym, "-y", FW, zm, za, "concrete")                                  # up from the mid landing to za
        P.stair(sx1 - 0.15 - FW, sy0 + LAND, "+y", FW, zb, zm, "concrete")                     # up from zb to the mid landing
        P.box(sx0, sy0, zb - 0.3, sx1, sy0 + LAND, zb, "concrete")                             # the south landing at zb
        # the shaft's walls for this storey, with the door at the bottom level of it (zb)
        h = za - zb
        P.wall(sx0 - 0.1, sy0, sx1 + 0.1, sy0, zb, h, 0.2, "concrete_wall", [(0.4, 1.6, 0.0, 2.1)])
        P.door(sx0 + 0.8, sy0, zb, 0, -1, 1.2, 2.1, f"shaft door {k}")
        P.wall(sx0 - 0.1, sy1, sx1 + 0.1, sy1, zb, h, 0.2, "concrete_wall")
        P.wall(sx0, sy0, sx0, sy1, zb, h, 0.2, "concrete_wall")
        P.wall(sx1, sy0, sx1, sy1, zb, h, 0.2, "concrete_wall")
        P.box(sx0 + 0.15 + FW, sy0 + LAND, zb, sx1 - 0.15 - FW, ym, za, "concrete_wall")       # the wall between flights
        P.room(f"shaft {k}", sx0, sy0, sx1, sy0 + LAND, zb, h - 0.3, kind="shaft")
    return sx1, sy1


def slab_with_hole(P, x0, y0, x1, y1, z, hole, word, t=0.3):
    if not hole:
        P.box(x0, y0, z - t, x1, y1, z, word)
        return
    hx0, hy0, hx1, hy1 = hole
    P.box(x0, y0, z - t, hx0, y1, z, word)
    P.box(hx1, y0, z - t, x1, y1, z, word)
    P.box(hx0, y0, z - t, hx1, hy0, z, word)
    P.box(hx0, hy1, z - t, hx1, y1, z, word)


def level_layout(P, k, z, h, x0, y0, x1, y1, door_x, big):
    """One level south of the shaft door: a vestibule with blast walls, a spine corridor, rooms each side, a big room at
    the end. (x0..x1, y0..y1) is the level's box; door_x the shaft door's middle; the shaft is north of y1."""
    r = P.rng
    sp = 1.4                                                    # half the spine's width
    vest = 3.2
    # outer walls (the rock face)
    P.wall(x0, y0, x1, y0, z, h, 0.4, "concrete_wall")
    P.wall(x0, y1, x1, y1, z, h, 0.4, "concrete_wall", [(door_x - x0 - 0.6, door_x - x0 + 0.6, 0.0, 2.1)])
    P.wall(x0, y0, x0, y1, z, h, 0.4, "concrete_wall")
    P.wall(x1, y0, x1, y1, z, h, 0.4, "concrete_wall")
    # the blast vestibule: walls 0.9 m thick across the spine with a 2.1 m door frame
    vy = y1 - vest
    P.wall(door_x - sp - 2.5, vy, door_x + sp + 2.5, vy, z, h, 0.9, "concrete_wall", [(2.5 + sp - 0.75, 2.5 + sp + 0.75, 0.0, 2.15)])
    P.door(door_x, vy, z, 0, 1, 1.5, 2.15, f"blast door {k}")
    P.wall(door_x - sp - 2.5, vy, door_x - sp - 2.5, y1, z, h, 0.9, "concrete_wall")
    P.wall(door_x + sp + 2.5, vy, door_x + sp + 2.5, y1, z, h, 0.9, "concrete_wall")
    P.room(f"level {k} vestibule", door_x - sp - 2.5, vy, door_x + sp + 2.5, y1, z, h)
    # the big room at the south end
    by1 = y0 + big
    P.wall(x0, by1, x1, by1, z, h, 0.25, "concrete_wall", [(door_x - x0 - sp, door_x - x0 + sp, 0.0, 2.6)])
    P.door(door_x, by1, z, 0, 1, 2 * sp, 2.2, f"level {k} hall")
    P.room(f"level {k} hall", x0, y0, x1, by1, z, h, kind="hall")
    # the spine and the rooms each side of it, from the vestibule to the hall
    sx0, sx1 = door_x - sp, door_x + sp
    for side, wx in ((-1, sx0), (1, sx1)):
        y = vy
        ops = []
        cuts = []
        while y - by1 > 4.0:
            L = round(min(y - by1, r.uniform(4.0, 7.5)), 2)
            if y - L - by1 < 3.0:
                L = y - by1
            cuts.append((y - L, y))
            y -= L
        if not cuts:
            cuts = [(by1, vy)]
        for (ya, yb) in cuts:
            mid = (ya + yb) / 2
            ops.append((mid - by1 - 0.5, mid - by1 + 0.5, 0.0, 2.1))
            P.door(wx, mid, z, -side, 0, 1.0, 2.1, "room")
            ox = x0 if side < 0 else x1
            P.wall(min(wx, ox), ya, max(wx, ox), ya, z, h, 0.2, "concrete_wall")
            P.room(f"level {k} room", min(wx, ox), ya, max(wx, ox), yb, z, h)
        P.wall(wx, by1, wx, vy, z, h, 0.2, "concrete_wall", ops)
    P.room(f"level {k} spine", sx0, by1, sx1, vy, z, h)
    P.spawns.append((door_x, y0 + big / 2, z))
    P.views.append(((door_x, vy - 1.0, z + 1.6), (door_x, y0 + 1.0, z + 1.2)))


def build(P: C.Place):
    pr, r = P.params, P.rng
    variant = pr.get("variant") or "facility"
    P.underground = True
    if variant == "tunnel":
        return build_tunnel(P)
    levels = int(pr.get("levels") or (1 if variant == "vault" else 2))
    first = 6.0 if variant != "vault" else 4.5
    zs = [0.0] + [-(first + 4.5 * (k - 1)) for k in range(1, levels + 1)]
    drops = [zs[k - 1] - zs[k] for k in range(1, len(zs))]
    n, length = shaft_size(drops)
    sw = 2 * FW + 0.4
    sx0, sy0 = -sw / 2 + r.uniform(-1.5, 1.5), 0.0
    sx1, sy1 = sx0 + sw, sy0 + length
    hole = (sx0, sy0 + LAND, sx1, sy1)
    # the level box, south of the shaft door
    big = round(r.uniform(9, 14), 1) if variant != "vault" else round(r.uniform(7, 9), 1)
    LW = round(r.uniform(18, 30), 1) if variant != "vault" else round(r.uniform(11, 14), 1)
    LD = round(r.uniform(24, 40), 1) if variant != "vault" else round(r.uniform(12, 15), 1)
    door_x = sx0 + 0.9
    lx0 = door_x - LW / 2 + r.uniform(-2, 2)
    lx1, ly1 = lx0 + LW, sy0
    ly0 = ly1 - LD
    # the surface: ground round the house over the shaft
    hx0, hy0, hx1, hy1 = sx0 - 2.5, sy0 - 4.5, sx1 + 2.5, sy1 + 1.0
    if variant == "vault":
        hx0, hy0, hx1, hy1 = sx0 - 9.0, sy0 - 9.0, sx1 + 8.0, sy1 + 2.0
    E = 45.0
    gw = "dirt" if variant in ("silo", "facility") else "concrete"
    gw = "ground_surface"
    P.box(-E, -E, -0.3, hx0, E, 0.0, gw)
    P.box(hx1, -E, -0.3, E, E, 0.0, gw)
    P.box(hx0, -E, -0.3, hx1, hy0, 0.0, gw)
    P.box(hx0, hy1, -0.3, hx1, E, 0.0, gw)
    P.top_hide.add(gw)
    P.box(-E, -E - 7, -0.3, E, -E, 0.0, "asphalt_worn")
    P.entrances.append(((hx0 + hx1) / 2, -E - 3.5, 0.0))
    P.exits += [(-E + 1, -E - 3.5, 0.0), (E - 1, -E - 3.5, 0.0)]
    P.box((hx0 + hx1) / 2 - 1.5, -E, 0.0, (hx0 + hx1) / 2 + 1.5, hy0, 0.03, "concrete")   # the path in
    # the house over the shaft (the headhouse; a hall for a vault; a hatch house for a silo)
    hh = 3.4 if variant != "vault" else 4.8
    slab_with_hole(P, hx0, hy0, hx1, hy1, 0.0, hole, "concrete")
    hw = "block" if variant != "vault" else "brick"
    dx = (hx0 + hx1) / 2 - hx0
    P.wall(hx0, hy0, hx1, hy0, 0.0, hh, 0.3, hw, [(dx - 0.6, dx + 0.6, 0.0, 2.1)])
    P.door((hx0 + hx1) / 2, hy0, 0.0, 0, -1, 1.2, 2.1, "the way in")
    P.wall(hx0, hy1, hx1, hy1, 0.0, hh, 0.3, hw)
    P.wall(hx0, hy0, hx0, hy1, 0.0, hh, 0.3, hw, [(2.0, 3.2, 1.0, 2.0)] if variant == "vault" else [])
    P.wall(hx1, hy0, hx1, hy1, 0.0, hh, 0.3, hw, [(2.0, 3.2, 1.0, 2.0)] if variant == "vault" else [])
    P.flat_roof(hx0 - 0.1, hy0 - 0.1, hx1 + 0.1, hy1 + 0.1, hh, "roof_flat", parapet=0.4, edge_word=hw)
    P.room("surface house", hx0, hy0, hx1, hy1, 0.0, hh)
    # the shaft's top storey walls stand inside the house: walls only, a door south
    P.wall(sx0 - 0.1, sy1, sx1 + 0.1, sy1, 0.0, hh, 0.2, "concrete_wall")
    P.wall(sx0, sy0 + LAND, sx0, sy1, 0.0, hh, 0.2, "concrete_wall")
    P.wall(sx1, sy0 + LAND, sx1, sy1, 0.0, hh, 0.2, "concrete_wall")
    P.box(sx1 - 0.15 - FW, sy0 + LAND, 0.0, sx1, sy0 + LAND + 0.05, 1.0, "metal")             # a rail over the open flight
    shaft(P, sx0, sy0, zs, length)
    # the levels
    for k in range(1, levels + 1):
        z = zs[k]
        h = (zs[k - 1] - z) - 0.3 if k > 1 else 4.2
        slab_with_hole(P, lx0, ly0, lx1, ly1, z, None, "concrete")                            # the floor
        if k == 1:
            P.box(lx0, ly0, z + h, lx1, ly1, z + h + 0.3, "ceiling")                         # the top level's ceiling
            P.top_hide.add("ceiling")
        last = k == levels
        if variant == "silo" and last:
            silo_level(P, k, z, h, lx0, ly0, lx1, ly1, door_x)
        elif variant == "vault":
            vault_level(P, z, h, lx0, ly0, lx1, ly1, door_x)
        else:
            level_layout(P, k, z, h, lx0, ly0, lx1, ly1, door_x, big)
    # the shaft's bottom
    P.box(sx0, sy0 + LAND, zs[-1] - 0.3, sx1, sy1, zs[-1], "concrete")
    if variant == "silo":
        # the silo's top on the surface pad: the tube's ring wall and a closure slab rolled half off it
        cx, cy = (lx0 + lx1) / 2, ly0 + 8.0
        P.box(cx - 9, cy - 9, 0.0, cx + 9, cy + 9, 0.35, "concrete")
        P.box(cx - 3, cy - 8.5, 0.35, cx + 8, cy + 3, 1.6, "concrete")
        P.marks.append({"what": "silo top under its closure slab", "centre": [round(cx, 2), round(cy, 2)]})
    P.views.insert(0, (((hx0 + hx1) / 2 + 6, hy0 - 12, 1.6), ((hx0 + hx1) / 2, hy1, 2.0)))
    P.views.insert(1, (((hx0 + hx1) / 2, hy0 + 1.0, 1.6), ((hx0 + hx1) / 2, sy1, 0.0)))
    P.signature.update({"variant": variant, "levels": levels, "w": LW, "d": LD, "big": big})


def vault_level(P, z, h, x0, y0, x1, y1, door_x):
    P.wall(x0, y0, x1, y0, z, h, 0.4, "concrete_wall")
    P.wall(x0, y1, x1, y1, z, h, 0.4, "concrete_wall", [(door_x - x0 - 0.6, door_x - x0 + 0.6, 0.0, 2.1)])
    P.wall(x0, y0, x0, y1, z, h, 0.4, "concrete_wall")
    P.wall(x1, y0, x1, y1, z, h, 0.4, "concrete_wall")
    vy = y0 + (y1 - y0) * 0.55
    P.wall(x0, vy, x1, vy, z, h, 1.0, "concrete_wall", [(door_x - x0 - 0.8, door_x - x0 + 0.8, 0.0, 2.2)])
    P.door(door_x, vy, z, 0, 1, 1.6, 2.2, "vault door")
    P.marks.append({"what": "the round vault door (a dressing piece, not structure)", "at": [round(door_x, 2), round(vy, 2), round(z, 2)]})
    P.room("anteroom", x0, vy, x1, y1, z, h)
    P.room("vault", x0, y0, x1, vy, z, h, kind="hall")
    P.spawns.append((door_x, (y0 + vy) / 2, z))
    P.views.append(((door_x + 1.5, y1 - 1.0, z + 1.6), (door_x, y0 + 1.0, z + 1.0)))


def silo_level(P, k, z, h, x0, y0, x1, y1, door_x):
    """The bottom level: a corridor from the shaft door to a ring of rooms round the silo tube."""
    cx, cy = (x0 + x1) / 2, y0 + 8.0
    P.wall(x0, y0, x1, y0, z, h, 0.4, "concrete_wall")
    P.wall(x0, y1, x1, y1, z, h, 0.4, "concrete_wall", [(door_x - x0 - 0.6, door_x - x0 + 0.6, 0.0, 2.1)])
    P.wall(x0, y0, x0, y1, z, h, 0.4, "concrete_wall")
    P.wall(x1, y0, x1, y1, z, h, 0.4, "concrete_wall")
    ring(P, cx, cy, 4.0, 4.6, z - 12.0, z + h, "concrete_wall", sides=28)                    # v3: the tube in the bottom level
    P.room("silo tube", cx - 3.9, cy - 3.9, cx + 3.9, cy + 3.9, z - 12.0, 12.0, kind="pit")
    P.box(cx - 4.6, cy - 4.6, z - 12.3, cx + 4.6, cy + 4.6, z - 12.0, "concrete")            # its floor, far below
    ring(P, cx, cy, 6.8, 7.1, z, z + h, "concrete_wall", sides=28, gap=(90, 1.4))           # the ring of rooms' outer wall
    P.door(cx, cy + 7.0, z, 0, 1, 1.4, 2.1, "silo ring")
    P.room("silo ring", cx + 4.7, cy - 1.0, cx + 6.7, cy + 1.0, z, h)
    P.room("corridor", cx - 1.5, cy + 7.1, cx + 1.5, y1, z, h)
    P.room(f"level {k} room", x0, cy + 7.1, cx - 1.5, y1, z, h)
    P.marks.append({"what": "silo tube", "centre": [round(cx, 2), round(cy, 2)], "radius": 4.0})
    P.spawns.append((cx + 5.6, cy, z))
    P.views.append(((cx + 5.7, cy - 3.0, z + 1.6), (cx, cy, z + 1.0)))


def build_tunnel(P):
    """A road tunnel into a hillside and the blast-door chamber at its end."""
    r = P.rng
    L = round(r.uniform(80, 120), 1)
    W, H = 6.0, 5.2
    P.underground = False
    P.ground(-50, -60, 50, 0.0, "dirt")
    P.box(-W / 2 - 1, -60, 0.0, W / 2 + 1, 0.0, 0.03, "asphalt")
    P.box(-W / 2, 0.0, -0.3, W / 2, L, 0.0, "asphalt")
    P.box(-W / 2 - 0.5, 0.0, 0.0, -W / 2, L, H, "concrete_wall")
    P.box(W / 2, 0.0, 0.0, W / 2 + 0.5, L, H, "concrete_wall")
    P.box(-W / 2 - 0.5, 0.0, H, W / 2 + 0.5, L, H + 0.6, "concrete_wall")
    P.top_hide.add("concrete_wall")
    # the chamber
    cw, cd = round(r.uniform(14, 20), 1), round(r.uniform(14, 22), 1)
    P.box(-cw / 2, L, -0.3, cw / 2, L + cd + 0.6, 0.0, "concrete")                          # v2: the floor runs through the blast door
    P.wall(-cw / 2, L, cw / 2, L, 0.0, 8.0, 0.6, "concrete_wall", [(cw / 2 - W / 2, cw / 2 + W / 2, 0.0, H)])
    P.wall(-cw / 2, L + cd, cw / 2, L + cd, 0.0, 8.0, 1.2, "concrete_wall", [(cw / 2 - 1.2, cw / 2 + 1.2, 0.0, 2.2)])
    P.door(0.0, L + cd, 0.0, 0, 1, 2.4, 2.2, "blast door")
    P.box(-1.4, L + cd + 0.6, -0.3, 1.4, L + cd + 4.0, 0.0, "concrete")
    P.box(-1.6, L + cd + 0.6, 0.0, -1.4, L + cd + 4.0, 3.0, "concrete_wall")
    P.box(1.4, L + cd + 0.6, 0.0, 1.6, L + cd + 4.0, 3.0, "concrete_wall")
    P.box(-1.6, L + cd + 4.0, 0.0, 1.6, L + cd + 4.2, 3.0, "concrete_wall")
    P.box(-1.6, L + cd + 0.6, 3.0, 1.6, L + cd + 4.2, 3.3, "concrete_wall")
    P.wall(-cw / 2, L, -cw / 2, L + cd, 0.0, 8.0, 0.6, "concrete_wall")
    P.wall(cw / 2, L, cw / 2, L + cd, 0.0, 8.0, 0.6, "concrete_wall")
    P.box(-cw / 2 - 0.3, L - 0.3, 8.0, cw / 2 + 0.3, L + cd + 0.6, 8.6, "concrete_wall")
    P.room("tunnel", -W / 2, 0.0, W / 2, L, 0.0, H, kind="tunnel")
    P.room("chamber", -cw / 2, L, cw / 2, L + cd, 0.0, 8.0, kind="hall")
    P.room("beyond the blast door", -1.4, L + cd + 0.6, 1.4, L + cd + 4.0, 0.0, 3.0)
    # the hill over it (a heightfield, its face at the portal)
    import math as _m
    n = 40
    V, F = [], []
    xs = [-50 + 100 * i / n for i in range(n + 1)]
    ys = [0.0 + (L + cd + 20) * j / n for j in range(n + 1)]
    for y in ys:
        for x in xs:
            base = 9.5 + 16 * C.smoothstep(0, 40, y) + 6 * C.fbm(x, y, P.seed, 25)
            V.append((x, y, max(base, 9.6)))
    for j in range(n):
        for i in range(n):
            a = j * (n + 1) + i
            F.append((a, a + 1, a + n + 2, a + n + 1))
    P._put("rock", V, F)
    P.no_recalc.add("rock")
    P.top_hide.add("rock")
    face = []
    for i in range(n):
        x0_, x1_ = xs[i], xs[i + 1]
        za, zb = V[i][2], V[i + 1][2]
        P._put("rock", [(x0_, 0.0, 0.0 if abs(x0_) > W / 2 + 0.5 else H + 0.6), (x1_, 0.0, 0.0 if abs(x1_) > W / 2 + 0.5 else H + 0.6),
                             (x1_, 0.0, zb), (x0_, 0.0, za)], [(0, 1, 2, 3)])
    P.no_recalc.add("rock")
    P.top_hide.add("rock")
    P.entrances.append((0.0, -55.0, 0.0))
    P.exits.append((0.0, L + cd + 2.5, 0.0))
    P.spawns.append((0.0, L + cd / 2, 0.0))
    P.views += [((4.0, -30.0, 1.6), (0.0, 0.0, 4.0)), ((1.5, 3.0, 1.6), (0.0, L, 2.0)),
                ((cw / 2 - 1.5, L + 1.5, 1.6), (0.0, L + cd, 2.0)), ((0.0, L + cd + 3.5, 1.6), (0.0, L + 2, 2.0))]
    P.signature.update({"variant": "tunnel", "length": L, "chamber": [cw, cd]})


if __name__ == "__main__":
    spec, out = C.start()
    P = C.Place(spec, out)
    build(P)
    P.finish()
