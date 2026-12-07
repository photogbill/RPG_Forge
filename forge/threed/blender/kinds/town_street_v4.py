"""Town street, version 4 (BUILD 136 follow-up) -- Claude Opus, 2026-12-05. Version 3 built on buildings_v6 (stairs over
three storeys that can be climbed: the avenue's tall blocks need it). Everything else is version 3 exactly.

--- version 3's own note ---
Town street, version 3 (BUILD 136 follow-up) -- Claude Opus, 2026-12-05. Version 2 with a `layout` (params["layout"],
default "straight"), so two rule-made streets of one use are not one street (✦ William 2026-12-05 10:01: identical
places get new footprints; detroit_dead_zone and fayetteville_dead_zone were the same ruin):
  straight     the street as before;
  avenue       a city avenue: an 18 m road, 5 m sidewalks, blocks of three to six storeys;
  crossroads   the street crossed halfway by a second one of the same width, no lots in the crossing, its own two ends.
Everything else is version 2 exactly.

--- version 2's own note ---
Town street, version 2 (BUILD 136 Part 0) -- Claude Opus, 2026-12-04. Version 1 with one fault mended: a ruin's
rubble was dropped anywhere, and on detroit_dead_zone (2026-12-04 05:57) it fell into four doorways -- one block straddled
a door, so neither side had floor at the door's height. A ruin keeps its rubble, but never within 1.2 m of a door, on
either side; a block that would land there is drawn again (up to eight tries, then left out). The door_floor check is
unchanged: a ruin's doors still need floor, because a door nobody can walk through is a fault whatever the place.
It builds on buildings_v3 (the same kit; v3 only adds crane-rail columns). Everything else is version 1 exactly.

--- version 1's own note ---
Town street, version 1 (BUILD 134 Part 1) -- Claude Opus, the forge lane, 2026-12-04. A rule script for Blender 5.x.

A street laid out BY RULE, for places that are not a real town's real street: a main street, an avenue, an alley, a
sidewalk route, or a ruined street. A real town's street waits for its real street map (the register holds those rows
back). Parameters: use (main_street | avenue | alley | sidewalk | ruin), tech (high: smooth concrete and full-height
glass, planters and clean kerbs; a later game can raise it), seed.
The street runs north to south with kerbed sidewalks; lots either side hold free-standing buildings of one to three
storeys (the buildings kit of version 2), with alleys between them so every door can be walked to. A ruin has its roofs
broken, rubble in the street and its buildings open to the sky (fallen machines and flash shadows are dressing and the
look's). No people, no dressing, no words. Nothing here names a game.

    blender --background --factory-startup --python town_street_v1.py -- --spec <spec.json> --out <folder>
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common_v1 as C  # noqa: E402
import buildings_v6 as B  # noqa: E402


def clear_of_doors(P, x0, y0, x1, y1, keep=1.2):
    """BUILD 136: is this block of rubble at least `keep` metres from every door (both sides)?"""
    for d in P.doors:
        dx = max(x0 - d["x"], 0.0, d["x"] - x1)
        dy = max(y0 - d["y"], 0.0, d["y"] - y1)
        if (dx * dx + dy * dy) ** 0.5 < keep + d.get("w", 1.0) / 2:
            return False
    return True


def rubble(P, xa, xb, ya, yb, wa, wb, ha, hb, z0):
    """One block of rubble somewhere in the box, clear of every door; None when eight tries all land at a door."""
    r = P.rng
    for _ in range(8):
        x, y = r.uniform(xa, xb), r.uniform(ya, yb)
        w, dd, hh = r.uniform(wa, wb), r.uniform(wa, wb), r.uniform(ha, hb)
        if clear_of_doors(P, x, y, x + w, y + dd):
            P.box(x, y, z0, x + w, y + dd, z0 + hh, "brick")
            return (x, y)
    return None


def build(P: C.Place):
    pr, r = P.params, P.rng
    use = pr.get("use") or "main_street"
    tech = pr.get("tech") or ""
    ruin = use == "ruin"
    L = 150.0 if use != "alley" else 60.0
    layout = pr.get("layout") or "straight"
    road = {"main_street": 10.0, "avenue": 16.0, "alley": 4.0, "sidewalk": 8.0, "ruin": 12.0}.get(use, 10.0)
    walk = 0.0 if use == "alley" else (4.0 if use in ("avenue", "sidewalk") else 3.0)
    if layout == "avenue":
        road, walk = 18.0, 5.0
    half = road / 2 + walk
    P.ground(-half - 40, -L / 2 - 20, half + 40, L / 2 + 20, "grass" if not ruin else "dirt")
    P.box(-road / 2, -L / 2 - 20, 0.0, road / 2, L / 2 + 20, 0.04, "asphalt_worn" if (ruin or tech != "high") else "asphalt")
    if walk:
        for s in (-1, 1):
            a, b = sorted((s * road / 2, s * half))
            P.box(a, -L / 2 - 20, 0.0, b, L / 2 + 20, 0.15, "concrete")                             # sidewalk, kerb 0.15
    P.entrances.append((0.0, -L / 2 - 15, 0.04))
    P.exits.append((0.0, L / 2 + 15, 0.04))
    cw = road / 2 + walk + 2.0                       # the crossing's half-width, kerb to kerb and a little more
    if layout == "crossroads":
        P.box(-half - 40, -road / 2, 0.0, half + 40, road / 2, 0.04, "asphalt_worn" if (ruin or tech != "high") else "asphalt")
        if walk:
            for s_ in (-1, 1):
                a, b = sorted((s_ * road / 2, s_ * half))
                for x0_, x1_ in ((-half - 40, -half), (half, half + 40)):
                    P.box(x0_, a, 0.0, x1_, b, 0.15, "concrete")
        P.exits += [(-half - 35, 0.0, 0.04), (half + 35, 0.0, 0.04)]
    if use == "alley":
        P.notes.append("an alley: the backs of two rows of buildings face each other across it")
    wall_hi, win_hi = "concrete_wall", (0.3, 3.0, 2.6)
    walls = ["brick", "block", "plaster", "wood_siding"]
    n = 0
    for s in (-1, 1):
        y = -L / 2
        while y < L / 2 - 10:
            bw = round(r.uniform(12, 22), 1)                 # along the street (y)
            bd = round(r.uniform(14, 20), 1)                 # back from it (x)
            if y + bw > L / 2:
                break
            if layout == "crossroads" and y < cw and y + bw > -cw:
                y = cw                               # no lot in the crossing
                continue
            st = r.choice([1, 1, 2, 2, 3]) if use != "alley" else r.choice([1, 2])
            if layout == "avenue":
                st = r.choice([3, 4, 4, 5, 6])
            frac = r.choice([0.0, 0.45]) if st < 3 else 0.0
            gap = 3.0
            bx0 = (half + 1.0) if s > 0 else (-half - 1.0 - bd)
            wall = wall_hi if tech == "high" else r.choice(walls)
            win = win_hi if tech == "high" else (0.9, 2.2, 1.2)
            # building() runs its corridor west to east with the front door on the west wall: on the east side of the
            # street that door faces the street; on the west side it faces the back lot, and the alleys lead round
            B.building(P, bx0, y, bd, bw, st, 3.3, wall, 0.3, frac, 4.5, 4.5 if (frac and st == 1) else None,
                       name=f"lot {n + 1}", floor="concrete" if ruin else "floor_tile", roof=not ruin, win=win)
            if ruin:
                ztop = 0.15 + st * 3.6 - 0.3
                P.flat_roof(bx0 - 0.05, y - 0.05, bx0 + bd * 0.5, y + bw + 0.05, ztop, "roof_flat")    # half a roof left
                for k in range(4):
                    rubble(P, bx0 + bd * 0.5, bx0 + bd - 2, y + 1, y + bw - 3, 1.0, 2.5, 0.3, 1.0, 0.15)
            n += 1
            y += bw + gap
    if tech == "high":
        for k in range(int(L // 12)):
            y = -L / 2 + 6 + k * 12
            for s in (-1, 1):
                x = s * (road / 2 + walk / 2)
                P.box(x - 0.6, y - 0.6, 0.15, x + 0.6, y + 0.6, 0.6, "concrete_wall")                # planters
        P.notes.append("tech high: smooth concrete, glass from knee to ceiling, planters, clean kerbs; later games raise it")
    if ruin:
        P.open_sky = True
        for k in range(14):
            rubble(P, -road / 2 + 1, road / 2 - 3, -L / 2 + 5, L / 2 - 5, 1.0, 2.5, 0.3, 1.0, 0.04)
        P.notes.append("ruin: crumbling brick, flash shadows and fallen machines are the look's and the dressing's")
    P.views += [((0.0, -L / 2 - 8, 1.7), (0.0, 0.0, 3.0)), ((half - 1.0, -L * 0.2, 1.7), (-half, L * 0.2, 3.0)),
                ((-half + 1.0, L * 0.25, 1.7), (half, -L * 0.1, 3.0)), ((0.0, L / 2 + 8, 1.7), (0.0, 0.0, 3.0))]
    P.signature.update({"use": use, "tech": tech, "lots": n, "road": road, "layout": layout})


if __name__ == "__main__":
    spec, out = C.start()
    P = C.Place(spec, out)
    build(P)
    P.finish()
