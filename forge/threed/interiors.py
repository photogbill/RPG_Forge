"""The interior dresser (BUILD 100): fills a place's rooms the way people furnish them.

✦ William, 2026-11-20 23:30: "It looks like an empty neighborhood unlived in." 2026-11-22: "I want it to look like a developer
took a decade just to make the towns and art."

    python -m forge.threed.interiors dress <place> --places <games/<id>/places> --kit <games/<id>/dressing/interiors/<town>.json>
                                         [--rules-game …] [--wanted …] [--seed N] [--out <file>] [--dry]

The outdoor dresser (dresser.py) keeps every floor clear on purpose. This one dresses floors: it reads the rooms the area
measure cuts (forge/threed/areacheck_dressing.zones: a building's rooms, or the rules' `rooms`), and an interior kit — a list
of things with a room, a role and a box — and lays them as a person would:

  fixed       where the kit says (a designed room: a hero thing, a thing that stands for a greybox solid of the plan)
  wall        back to a wall, facing into the room           corner   into a corner, facing out of it
  wall_high   hung on a wall (a frame, a poster): its own height, no floor taken
  centre      free-standing, where the room is emptiest      aisle    a shop's gondola, square to the room's long side
  rows        a classroom's desks in rows facing its front   front / front_wall   the teacher's end of a classroom
  yard / yard_wall   a house's back or front yard, in the open or against a wall or fence

It keeps clear: every anchor (0.8 m past the body), every door (1.2 m), a walk 1.1 m wide from where the player comes in to
every anchor in the room, the line from the postcard camera to what it looks at (the hero thing's sight line), the plan's own
things and the solids the kit does not stand for. No model more than twice in one map-camera view unless the kit marks it a
crowd (booths, rows of desks), and no copy side by side at the same turn. Then it fills each room toward its interior target
and lays a thing where the largest empty stretch is, until the room passes or nothing fits.

States (Bill's house): a thing with `states` shows only in those; alternates (`alt`) share a spot — the first lays it, the rest
stand where it stands. The output is the place's `<place>.dressing_out.json` items (the outdoor dresser's items are kept as
they are; this one's items carry "by": "interior dresser" and are replaced each run). Nothing here names a game.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import re
from datetime import datetime
from pathlib import Path

import numpy as np

from . import areacheck_dressing as ad
from .dresser import face_turn

CLEAR_M = 0.4
GAP_M = 0.12
WALK_M = 1.0
WALL_TOUCH_M = 0.04
BY = "interior dresser"
FREE_ROLES = ("centre", "aisle", "aisle_end", "rows", "yard")


def _solid_mask(g, s) -> np.ndarray | None:
    if isinstance(s.get("rect"), (list, tuple)) and len(s["rect"]) == 4:
        return g.rect(s["rect"])
    if isinstance(s.get("cyl"), (list, tuple)) and len(s["cyl"]) >= 3:
        x, y, r = (float(v) for v in s["cyl"][:3])
        return np.hypot(g.X - x, g.Y - y) <= max(r, g.cell * 0.5)
    return None


def solid_centre(place: dict, sid: str):
    for s in place.get("solids") or []:
        if s.get("id") == sid:
            if s.get("cyl"):
                return float(s["cyl"][0]), float(s["cyl"][1])
            if s.get("rect"):
                x, y, w, h = (float(v) for v in s["rect"])
                return x + w / 2, y + h / 2
    return None


def room_matches(kit_room: str, zone_id: str) -> bool:
    return zone_id == kit_room or zone_id.endswith("_" + kit_room) or bool(re.search(rf"(^|_){re.escape(kit_room)}_\d+$", zone_id))


class Interior:
    def __init__(self, place: dict, kit_place: dict, rules: dict, sizes: dict | None = None, seed: int = 1, view=(20.0, 21.0)):
        self.place, self.kit, self.rules = place, kit_place, rules
        self.sizes = sizes or {}
        self.seed = int(seed)
        self.view = view
        self.zz = ad.zones(place, rules, self.sizes)
        g, Z, lot = self.zz["grid"], self.zz["Z"], self.zz["lot"]
        self.g, self.Z, self.lot = g, Z, lot
        self.blds = self.zz["buildings"]
        self.items: list[dict] = []
        self.log: list[str] = []
        self.placed: list[tuple] = []           # (model, (x, y), turn, w)
        stands = {sid for t in kit_place["things"] for sid in (t.get("stands_for") or [])}
        for t in kit_place["things"]:
            for p in t.get("places") or []:
                stands |= set(p.get("stands_for") or [])
        self.stands = stands
        # what may not be used: walls and buildings that are not rooms, other solids, the plan's things, anchors, doors
        self.taken = (Z == ad.Z_BUILDING) | (Z == ad.Z_EXCLUDED) | (Z == ad.Z_ROAD) | (Z == ad.Z_OUT)
        for s in place.get("solids") or []:
            if not isinstance(s, dict) or s.get("id") in stands or s.get("roof"):     # a "cut" stub is a wall cut down for the camera: still a wall
                continue
            if s.get("block") is False or (s.get("z") and float(s.get("z") or 0) > 1.2):
                continue
            m = _solid_mask(g, s)
            if m is not None:
                self.taken |= m
        # outdoors, the ground laid for walking or growing stays clear: paths, flagstones, the drive, garden beds
        for gr in place.get("ground") or []:
            if isinstance(gr, dict) and (gr.get("walk") is False or str(gr.get("mat") or "") in
                                         ("path", "flagstone", "garden", "gravel", "sidewalk", "drive")):
                m_ = g.ground(gr)
                if m_ is not None:
                    self.taken |= m_ & (Z != ad.Z_INTERIOR)
        self.plan_things = ad.things_of(place, [], self.sizes, rules)
        for t in self.plan_things:
            self.taken |= g.poly(ad.corners(t["at"], t["w"] + 2 * GAP_M, t["d"] + 2 * GAP_M, t["turn"]))
            self.placed.append((t["model"], t["at"], t["turn"], t["w"]))
        self.keep = np.zeros(g.X.shape, bool)    # kept clear for anything not fixed
        anchors = {k: v for k, v in (place.get("anchors") or {}).items() if isinstance(v, (list, tuple)) and len(v) >= 2}
        for name, at in anchors.items():
            if name.startswith(("label_", "postcard")):
                continue
            self.keep |= np.hypot(g.X - float(at[0]), g.Y - float(at[1])) <= 0.65
        doors = [b["thing"].get("door") for b in self.blds if b["thing"].get("door")]
        for d in doors:
            self.keep |= np.hypot(g.X - float(d[0]), g.Y - float(d[1])) <= 1.0
        # the walk: from where the player comes in to every anchor that stands in a room
        entry = None
        for k in ("from_street", "start", "from_town", "court_start"):
            if k in anchors:
                entry = anchors[k]
                break
        if entry is None and doors:
            entry = doors[0]
        if entry is not None:
            # one walk, a tree: the nearest anchor joins the entry, each next one joins the walk where it is nearest
            # the walk's roots: where the player stands in a room, else the doors (a school's front and side doors): an
            # anchor inside is reached from the nearest of them, never through a wall from a spot out in the street
            roots = [(float(d[0]), float(d[1])) for d in doors] + \
                    [(float(v[0]), float(v[1])) for k, v in anchors.items() if "door" in k and not k.startswith(("label_", "court_"))]
            ce = ad._cell_of(g, entry)
            inside = bool(ce) and Z[ce] == ad.Z_INTERIOR
            pts = ([(float(entry[0]), float(entry[1]))] if inside or not roots else []) + roots
            todo = []
            for name, at in anchors.items():
                if name.startswith(("label_", "postcard")) or name.startswith("court_"):
                    continue
                c = ad._cell_of(g, at)
                if c and Z[c] == ad.Z_INTERIOR:
                    todo.append((float(at[0]), float(at[1])))
            while todo:
                best = min(((a, p) for a in todo for p in pts), key=lambda ap: math.hypot(ap[0][0] - ap[1][0], ap[0][1] - ap[1][1]))
                a, p = best
                self.keep |= self._band(p, a, WALK_M)
                n_ = max(2, int(math.hypot(a[0] - p[0], a[1] - p[1]) / 0.5))
                pts += [(p[0] + (a[0] - p[0]) * k / n_, p[1] + (a[1] - p[1]) * k / n_) for k in range(1, n_ + 1)]
                todo.remove(a)
        if "postcard" in anchors and "postcard_looks_at" in anchors:
            self.keep |= self._band(anchors["postcard"], anchors["postcard_looks_at"], 0.9)
        self.low_ok_band = self._band(anchors["postcard"], anchors["postcard_looks_at"], 0.9) \
            if "postcard" in anchors and "postcard_looks_at" in anchors else np.zeros(g.X.shape, bool)
        # the rooms: zone instance per interior lot
        self.rooms = {}
        for li, b in enumerate(self.blds):
            m = (Z == ad.Z_INTERIOR) & (lot == li)
            if m.any():
                self.rooms[str(b["id"])] = {"mask": m, "kind": b["kind"], "lot": li, "rect": self._bbox(m)}
        self.yard = {"yard": None, "front": None}
        homes = [li for li, b in enumerate(self.blds) if b["kind"] == "home" and b.get("pts")]
        if homes:
            li = homes[0]
            self.yard["yard"] = (Z == ad.Z_BACK) & (lot == li)
            self.yard["front"] = (Z == ad.Z_FRONT) & (lot == li)
        # the openings between two rooms (a gap in the stub wall between them) are walked: kept clear 0.6 m round
        ids = list(self.rooms)
        for i_ in range(len(ids)):
            for j_ in range(i_ + 1, len(ids)):
                A, B = self.rooms[ids[i_]]["mask"], self.rooms[ids[j_]]["mask"]
                free = ~self.taken
                gapc = np.zeros_like(A)
                near_ = np.zeros_like(A)
                for sh in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                    # a cell of one room beside a cell of the other, neither of them wall: an opening
                    gapc |= A & free & np.roll(B & free, sh, axis=(0, 1))
                for sh in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                    near_ |= A & np.roll(B, sh, axis=(0, 1))
                # two zones of one open floor (the rules cut a hall into foyer and classroom) have no doorway to keep:
                # only a boundary that is mostly wall has openings worth keeping
                if near_.sum() and gapc.sum() / float(near_.sum()) > 0.6:
                    continue
                if gapc.any():
                    self.keep |= ad.distance(gapc, g.cell) <= 0.6
                    self.log.append(f"the opening between {ids[i_]} and {ids[j_]} kept clear")
        self.mstate = str(ad.place_rules(rules, str(place.get("id") or "")).get("measure_state") or "")
        self.body = (Z == ad.Z_BUILDING) | ad.furniture_mask(place, g, Z)
        for t in self.plan_things:
            self.body |= self._body_of(t["at"], t["w"], t["d"], t["turn"])
        self.walls_near = ad.distance(self.taken & ~self.keep | (Z == ad.Z_BUILDING), g.cell)

    def _body_of(self, at, w, d, turn):
        g = self.g
        m = g.poly(ad.corners(at, max(w, g.cell), max(d, g.cell), turn))
        c = ad._cell_of(g, at)
        if c:
            m[c] = True
        return m

    def _band(self, a, b, width, low_ok=False):
        g = self.g
        ax, ay, bx, by = float(a[0]), float(a[1]), float(b[0]), float(b[1])
        vx, vy = bx - ax, by - ay
        L2 = vx * vx + vy * vy or 1e-9
        t = np.clip(((g.X - ax) * vx + (g.Y - ay) * vy) / L2, 0, 1)
        return np.hypot(g.X - (ax + t * vx), g.Y - (ay + t * vy)) <= width / 2

    def _bbox(self, m):
        ys, xs = np.nonzero(m)
        c = self.g.cell
        return [float(xs.min() * c), float(ys.min() * c), float((xs.max() + 1) * c), float((ys.max() + 1) * c)]

    # ---- the rooms a kit row may use
    def masks_for(self, kit_room: str) -> list[tuple[str, np.ndarray]]:
        if kit_room in ("yard", "front"):
            m = self.yard.get(kit_room)
            return [(kit_room, m)] if m is not None and m.any() else []
        if kit_room == "porch":
            return []
        out = [(rid, r["mask"]) for rid, r in self.rooms.items() if room_matches(kit_room, rid)]
        if not out and kit_room == "room":
            out = [(rid, r["mask"]) for rid, r in self.rooms.items()]
        return out

    # ---- variety
    def room_for(self, model, at, crowd=False, limit_n=2, turn=0.0, w=1.0) -> bool:
        vw, vd = self.view
        n = sum(1 for m, a, _t, _w in self.placed if m == model and abs(a[0] - at[0]) < vw and abs(a[1] - at[1]) < vd)
        if n >= (limit_n if crowd else min(limit_n, int((self.rules.get("repeats") or {}).get("per_view", 2)))):
            return False
        if not crowd:
            for m, a, t, ww in self.placed:
                if m == model and math.hypot(a[0] - at[0], a[1] - at[1]) <= 1.5 * max(w, 0.5) and \
                        abs((t - turn + 180) % 360 - 180) <= 10:
                    return False
        return True

    def fits(self, at, w, d, turn, mask, fixed=False, low=False):
        g = self.g
        m = g.poly(ad.corners(at, w + 2 * GAP_M, d + 2 * GAP_M, turn))
        c = ad._cell_of(g, at)
        if c:
            m[c] = True
        if not m.any():
            return None
        if fixed:
            return m
        body = g.poly(ad.corners(at, max(w - 0.1, 0.2), max(d - 0.1, 0.2), turn))
        if c:
            body[c] = True
        if not (body & ~mask).any() and not (m & self.taken).any():
            keep = self.keep & ~self.low_ok_band if low else self.keep
            if not (m & keep).any():
                return m
        return None

    def put(self, row, at, turn, room, why="", fixed=False, mask=None, z=None, extra=None) -> bool:
        w, d = (float(x) for x in row["box_m"][:2])
        model = str(row.get("model") or row["id"])
        crowd = bool(row.get("crowd"))
        limit_n = int(row.get("repeat") or (4 if crowd else 1)) if not fixed else 99
        if getattr(self, "filling", False) and not fixed:
            # filling a room: a crowd (booths, desks, lockers) as many as fit; a plain thing (a shelf, a crate) a second
            # of its kind, never a third in view; a thing with a character of its own (a pie case) stays one
            limit_n = max(limit_n, 99 if crowd else (2 if row.get("fill_repeat") else 1))
        if not fixed and not self.room_for(model, at, crowd, max(limit_n, 1), turn, w):
            return False
        high = row.get("role") == "wall_high" or row.get("no_floor")
        if high:
            m = np.zeros(self.g.X.shape, bool)
        else:
            m = self.fits(at, w, d, turn, mask if mask is not None else np.ones(self.g.X.shape, bool), fixed=fixed,
                          low=float(row.get("height_m") or 1.0) <= 1.05)
            if m is None:
                return False
            self.taken |= m
        if not high and not (self.mstate and row.get("states") and self.mstate not in row["states"]):
            self.body |= self._body_of(at, w, d, turn)
        n = len(self.items) + 1
        it = {"id": f"in_{n:03d}_{row['id']}", "kind": "prop", "model": model,
              "at": [round(float(at[0]), 2), round(float(at[1]), 2)], "turn": round(float(turn) % 360, 1),
              "box_m": [w, d], "family": row.get("family") or f"{self.place.get('id')}_{row.get('room')}",
              "variant": row["id"], "zone": "interior" if row.get("room") not in ("yard", "front", "porch") else row["room"],
              "room": room, "label": row["id"].replace("_", " "), "by": BY}
        for k in ("states", "alt", "crowd"):
            if row.get(k):
                it[k] = row[k]
        zz = z if z is not None else row.get("z")
        if zz is not None:
            it["z"] = float(zz)
        if row.get("stands_for"):
            it["stands_for"] = list(row["stands_for"])
        if extra:
            it.update(extra)
        if why:
            it["why"] = why
        self.items.append(it)
        if not row.get("alt_follower"):
            self.placed.append((model, (float(at[0]), float(at[1])), float(turn), w))
        return True

    # ---- spots
    def wall_spots(self, mask, w, d, corner=False):
        """(at, turn) along a room's walls: the room's edge cells whose outside neighbour is a wall, the body set in."""
        g = self.g
        ys, xs = np.nonzero(mask)
        if not len(xs):
            return []
        out = []
        H, W = mask.shape
        x0, y0, x1, y1 = self._bbox(mask)
        for side, (dy, dx) in (("n", (-1, 0)), ("s", (1, 0)), ("w", (0, -1)), ("e", (0, 1))):
            edge = mask.copy()
            sh = np.zeros_like(mask)
            if dy == -1:
                sh[1:, :] = mask[:-1, :]
            elif dy == 1:
                sh[:-1, :] = mask[1:, :]
            elif dx == -1:
                sh[:, 1:] = mask[:, :-1]
            else:
                sh[:, :-1] = mask[:, 1:]
            edge &= ~sh
            eys, exs = np.nonzero(edge)
            for yy, xx in zip(eys[::1], exs[::1]):
                cx, cy = float(g.X[yy, xx]), float(g.Y[yy, xx])
                if side == "n":
                    at, turn = (cx, (yy * g.cell) + d / 2 + WALL_TOUCH_M), face_turn(0, 1)
                elif side == "s":
                    at, turn = (cx, ((yy + 1) * g.cell) - d / 2 - WALL_TOUCH_M), face_turn(0, -1)
                elif side == "w":
                    at, turn = ((xx * g.cell) + d / 2 + WALL_TOUCH_M, cy), face_turn(1, 0)
                else:
                    at, turn = (((xx + 1) * g.cell) - d / 2 - WALL_TOUCH_M, cy), face_turn(-1, 0)
                if corner:
                    near_x = min(abs(cx - x0), abs(cx - x1))
                    near_y = min(abs(cy - y0), abs(cy - y1))
                    if (side in "ns" and near_x > max(w, 1.0)) or (side in "we" and near_y > max(w, 1.0)):
                        continue
                    # into the corner: slide along the wall toward it
                    if side in "ns":
                        at = (x0 + w / 2 + 0.05 if abs(cx - x0) < abs(cx - x1) else x1 - w / 2 - 0.05, at[1])
                    else:
                        at = (at[0], y0 + w / 2 + 0.05 if abs(cy - y0) < abs(cy - y1) else y1 - w / 2 - 0.05)
                out.append((at, turn, side))
        return out

    def open_spots(self, mask, margin=0.8):
        g = self.g
        d = ad.distance(~mask, g.cell)
        ys, xs = np.nonzero(mask & (d >= margin) & ~self.taken & ~self.keep)
        return [(float(g.X[y, x]), float(g.Y[y, x])) for y, x in zip(ys, xs)]

    def emptiest(self, mask):
        g = self.g
        occ = self.taken | ~mask
        d = ad.distance(occ, g.cell)
        d = np.where(mask & ~self.taken & ~self.keep, d, -1)
        if d.max() <= 0:
            return None, 0.0
        y, x = np.unravel_index(int(np.argmax(d)), d.shape)
        return (float(g.X[y, x]), float(g.Y[y, x])), float(d.max()) * 2

    # ---- laying one row of the kit
    def lay(self, row, rng, why="", count_only_one=False) -> int:
        role = row.get("role", "centre")
        w, d = (float(x) for x in row["box_m"][:2])
        if role == "skip":
            return 0
        if role == "fixed" or row.get("at") is not None or (row.get("places") and role != "rows"):
            n = 0
            spots = row.get("places") or [{"at": row.get("at"), "stands_for": row.get("stands_for")}]
            for sp in spots:
                at = sp.get("at")
                if isinstance(at, str) and at.startswith("anchor:"):
                    a_ = (self.place.get("anchors") or {}).get(at[7:])
                    at = (float(a_[0]), float(a_[1])) if a_ else None
                elif isinstance(at, str):
                    at = solid_centre(self.place, at)
                if at is not None and sp.get("off"):
                    at = (float(at[0]) + float(sp["off"][0]), float(at[1]) + float(sp["off"][1]))
                if at is None:
                    self.log.append(f"{row['id']}: no spot (its 'at' names nothing in the plan)")
                    continue
                room = self.room_at(at)
                r2 = dict(row, stands_for=sp.get("stands_for") or row.get("stands_for"))
                if self.put(r2, at, float(sp.get("turn", row.get("turn", 0)) or 0), room, why or "a designed spot", fixed=True):
                    n += 1
            return n
        masks = self.masks_for(row.get("room", "room"))
        if not masks:
            self.log.append(f"{row['id']}: no room '{row.get('room')}' in this place")
            return 0
        want = 1 if count_only_one else int(row.get("repeat") or 1)
        n = 0
        for rid, mask in masks:
            got = 0
            for _ in range(want):
                if self.lay_one(row, rid, mask, rng, why):
                    got += 1
            n += got
        return n

    def near_point(self, hint):
        """'door' (where the player comes in), 'anchor:<name>', 'solid:<id>', or [x, y]."""
        a = self.place.get("anchors") or {}
        if isinstance(hint, (list, tuple)) and len(hint) >= 2:
            return float(hint[0]), float(hint[1])
        if hint == "door":
            for b in self.blds:
                if b["thing"].get("door"):
                    return tuple(float(v) for v in b["thing"]["door"][:2])
            for k in ("from_street", "start"):
                if k in a:
                    return float(a[k][0]), float(a[k][1])
        if isinstance(hint, str) and hint.startswith("anchor:") and hint[7:] in a:
            return float(a[hint[7:]][0]), float(a[hint[7:]][1])
        if isinstance(hint, str) and hint.startswith("solid:"):
            return solid_centre(self.place, hint[6:])
        return None

    def lay_one(self, row, rid, mask, rng, why="") -> bool:
        role = row.get("role", "centre")
        w, d = (float(x) for x in row["box_m"][:2])
        if role in ("wall", "wall_high", "corner", "front_wall", "yard_wall", "fixed_wall"):
            spots = self.wall_spots(mask, w, d, corner=(role == "corner"))
            np_ = self.near_point(row.get("near")) if row.get("near") else None
            if np_ is not None:
                rng.shuffle(spots)
                spots.sort(key=lambda s_: math.hypot(s_[0][0] - np_[0], s_[0][1] - np_[1]) + rng.uniform(0, 0.4))
                for at, turn, _s in spots[:300]:
                    if self.put(row, at, turn, rid, why or f"by the {row['near']}", mask=mask):
                        return True
            if role == "front_wall":
                spots = self.front_side(spots, mask)
            if role == "yard_wall":
                near = ad.distance((self.Z == ad.Z_BUILDING) | self.taken, self.g.cell)
                cells = [(float(self.g.X[y, x]), float(self.g.Y[y, x])) for y, x in zip(*np.nonzero(mask & (near <= 1.4)))]
                spots = [(c, rng.uniform(0, 360), "") for c in cells]
            rng.shuffle(spots)
            if role == "wall_high":
                taken_high = [(i["at"], i["box_m"][0]) for i in self.items if i.get("z")]
                for at, turn, _s in spots[:400]:
                    if any(math.hypot(at[0] - a[0], at[1] - a[1]) < (w + bw) / 2 + 0.3 for a, bw in taken_high):
                        continue
                    if self.put(row, at, turn, rid, why, mask=mask):
                        return True
                return False
            for at, turn, _s in spots[:600]:
                if self.put(row, at, turn, rid, why, mask=mask):
                    return True
            return False
        if role in ("aisle", "aisle_end"):
            x0, y0, x1, y1 = self._bbox(mask)
            long_x = (x1 - x0) >= (y1 - y0)
            turn = 0.0 if long_x else 90.0
            pts = self.open_spots(mask, margin=max(w, d) / 2 + 0.6)
            rng.shuffle(pts)
            # the back of the room first (shops: aisles across the back, the till by the door)
            pts.sort(key=lambda p: p[1] if long_x else p[0])
            for at in pts[:800]:
                if self.put(row, at, turn + (90 if role == "aisle_end" else 0) + rng.choice([0, 180]), rid, why, mask=mask):
                    return True
            return False
        if role == "rows":
            return self.lay_rows(row, rid, mask, rng, why)
        if role == "front":
            spots = self.front_side(self.wall_spots(mask, w, d + 1.2), mask)
            rng.shuffle(spots)
            for at, turn, s in spots[:300]:
                ux, uy = {"n": (0, 1), "s": (0, -1), "w": (1, 0), "e": (-1, 0)}[s]
                at2 = (at[0] + ux * 0.9, at[1] + uy * 0.9)
                if self.put(row, at2, turn, rid, why, mask=mask):
                    return True
            return False
        # centre, yard: the emptiest spot first, then anywhere
        for k in range(60):
            if k % 3 == 0:
                at, _gap = self.emptiest(mask)
                if at is None:
                    break
                at = (at[0] + rng.uniform(-0.3, 0.3), at[1] + rng.uniform(-0.3, 0.3))
            else:
                pts = self.open_spots(mask, margin=max(w, d) / 2 + 0.3)
                if not pts:
                    break
                at = pts[rng.randrange(len(pts))]
            turn = rng.choice([0, 90, 180, 270]) + rng.uniform(-3, 3) if role == "centre" else rng.uniform(0, 360)
            if self.put(row, at, turn, rid, why, mask=mask):
                return True
        return False

    def front_side(self, spots, mask):
        """The front of a classroom: the short wall farthest from its door(s); else the room's west end."""
        x0, y0, x1, y1 = self._bbox(mask)
        long_x = (x1 - x0) >= (y1 - y0)
        doors = [b["thing"].get("door") for b in self.blds if b["thing"].get("door")] + \
                [v for k, v in (self.place.get("anchors") or {}).items() if "door" in k and isinstance(v, (list, tuple))]
        if long_x:
            cx = (x0 + x1) / 2
            door_x = [float(d[0]) for d in doors if x0 - 1 <= float(d[0]) <= x1 + 1]
            side = "w" if (door_x and sum(door_x) / len(door_x) > cx) else "e" if door_x else "w"
        else:
            cy = (y0 + y1) / 2
            door_y = [float(d[1]) for d in doors if y0 - 1 <= float(d[1]) <= y1 + 1]
            side = "n" if (door_y and sum(door_y) / len(door_y) > cy) else "s" if door_y else "n"
        return [s for s in spots if s[2] == side] or spots

    def lay_rows(self, row, rid, mask, rng, why) -> bool:
        """Rows of desks facing the room's front."""
        w, d = (float(x) for x in row["box_m"][:2])
        x0, y0, x1, y1 = self._bbox(mask)
        long_x = (x1 - x0) >= (y1 - y0)
        front = self.front_side([((0, 0), 0, s) for s in "nswe"], mask)[0][2]
        turn = {"w": face_turn(-1, 0), "e": face_turn(1, 0), "n": face_turn(0, -1), "s": face_turn(0, 1)}[front]
        # a grid: rows across the room, 1.4 m apart, starting 2.6 m from the front wall
        cand = []
        if long_x:
            xs = np.arange(x0 + 2.8, x1 - 1.2, 1.5) if front == "w" else np.arange(x1 - 2.8, x0 + 1.2, -1.5)
            for xx in xs:
                for yy in np.arange(y0 + 1.6, y1 - 1.4, w + 0.7):
                    cand.append((float(xx), float(yy) + w / 2 - 0.4))
            turn = turn
        else:
            ys = np.arange(y0 + 2.8, y1 - 1.2, 1.5) if front == "n" else np.arange(y1 - 2.8, y0 + 1.2, -1.5)
            for yy in ys:
                for xx in np.arange(x0 + 1.6, x1 - 1.4, w + 0.7):
                    cand.append((float(xx) + w / 2 - 0.4, float(yy)))
        rot = 90.0 if long_x else 0.0          # a row's long side runs across the room
        for at in cand:
            if self._put_row(row, at, rot, turn, rid, mask, why):
                return True
        return False

    def _put_row(self, row, at, rot, turn, rid, mask, why):
        # the desks' faces toward the front; their long side across the room
        w, d = (float(x) for x in row["box_m"][:2])
        r2 = dict(row, box_m=[w, d])
        return self.put(r2, at, turn, rid, why or "a row of desks", mask=mask)

    def room_at(self, at) -> str:
        c = ad._cell_of(self.g, at)
        if not c:
            return ""
        li = int(self.lot[c])
        z = int(self.Z[c])
        if 0 <= li < len(self.blds):
            if z == ad.Z_INTERIOR:
                return str(self.blds[li]["id"])
            return {ad.Z_BACK: "yard", ad.Z_FRONT: "front"}.get(z, ad.ZONE_NAMES.get(z, ""))
        return ad.ZONE_NAMES.get(z, "")

    # ---- the whole place
    def run(self) -> list[dict]:
        rng = random.Random(self.seed)
        rows = [dict(r) for r in self.kit["things"]]
        # 1. fixed spots, alternates sharing theirs
        alt_spot = {}
        for r in rows:
            if r.get("role") == "fixed" or r.get("at") is not None or r.get("places"):
                if r.get("role") == "rows":
                    self.lay(dict(r, role="fixed"), rng)        # its fixed seats first; its rows come with the rest
                    continue
                if r.get("alt") and r["alt"] in alt_spot:
                    r["alt_follower"] = True
                    at, turn = alt_spot[r["alt"]]
                    if r.get("at") is None or isinstance(r.get("at"), str):
                        r["at"], r["turn"] = at, turn
                n = self.lay(r, rng)
                if r.get("alt") and r["alt"] not in alt_spot and n:
                    last = self.items[-1]
                    alt_spot[r["alt"]] = (last["at"], last["turn"])
        # 2. the rest, biggest first, each once (its repeats after)
        rest = [r for r in rows if (not (r.get("role") == "fixed" or r.get("at") is not None or r.get("places"))
                                    or r.get("role") == "rows") and r.get("role") != "skip"]
        rest.sort(key=lambda r: -(float(r["box_m"][0]) * float(r["box_m"][1])))
        for r in rest:
            if not self.lay(r, rng, count_only_one=True):
                self.log.append(f"{r['id']}: did not fit in {r.get('room')}")
        for r in rest:
            for _ in range(int(r.get("repeat") or 1) - 1):
                self.lay(r, rng, why="a second of its kind", count_only_one=True)
        # 3. each room toward its target, and its largest empty stretch
        self.filling = True
        self.fill(rng, rest)
        self.filling = False
        return self.items

    def target(self, rid):
        r = self.rooms.get(rid)
        kind = r["kind"] if r else "home"
        t = (self.rules.get("targets") or {}).get(f"interior_{kind}") or (self.rules.get("targets") or {}).get("interior") or {}
        return t

    def fill(self, rng, rest) -> None:
        """Each room (and a house's yards) toward its target: first the largest empty stretch, a thing laid as near its
        middle as one fits (small things first), then the count, anywhere it fits."""
        zones = [(rid, r["mask"], f"interior_{r['kind']}") for rid, r in self.rooms.items()]
        for k, key in (("yard", "back_yard"), ("front", "front_yard")):
            if self.yard.get(k) is not None and self.yard[k].any():
                zones.append((k, self.yard[k], key))
        T = self.rules.get("targets") or {}
        for rid, mask, key in zones:
            area = float(mask.sum()) * self.g.cell ** 2
            if area < float(self.rules.get("min_zone_m2", 6.0)):
                continue
            t = T.get(key) or T.get("interior") or {}
            lo = float((t.get("per_100m2") or [15, 30])[0])
            lim = float(t.get("largest_empty_m") or 2.5)
            kr = "yard" if rid == "yard" else "front" if rid == "front" else None
            pool = [x for x in rest if x.get("role") != "wall_high" and
                    ((kr and x.get("room") in (kr, "yard")) or (not kr and (room_matches(x.get("room", "room"), rid) or
                                                                             x.get("room") == "room")))]
            if not pool:
                continue
            dead = np.zeros(self.g.X.shape, bool)
            for _ in range(120):
                have = self.count(rid, mask)
                at, gap = self.gap(mask, dead)
                need_n = have < math.ceil(lo * area / 100.0)
                need_gap = at is not None and gap > lim + 0.01
                if not need_n and not need_gap:
                    break
                done = False
                if need_gap:
                    cand = sorted(pool, key=lambda x: (float(x["box_m"][0]) * float(x["box_m"][1])) * rng.uniform(0.6, 1.4))
                    for row in cand:
                        # free-standing things go to the middle of an empty stretch; wall things to the nearest wall
                        ok_ = self.near(row, at, rid, mask, rng) if row.get("role") in FREE_ROLES else \
                            self.near_wall(row, at, rid, mask, rng)
                        if ok_:
                            done = True
                            break
                    if not done:
                        dead |= np.hypot(self.g.X - at[0], self.g.Y - at[1]) <= 0.6
                        continue
                else:
                    for row in sorted(pool, key=lambda x: rng.random()):
                        if self.lay_one(row, rid, mask, rng, "toward the room's target"):
                            done = True
                            break
                    if not done:
                        break
            self.log.append(f"{rid}: {self.count(rid, mask)} things (target {lo:g}+ a 100 m² over {area:.0f} m², "
                            f"largest empty {self.gap(mask, np.zeros_like(mask))[1]:.1f} m of {lim:g})")

    def gap(self, mask, dead):
        """The largest empty stretch as the measure sees it (walls, things and the plan's furniture bound it; the walk
        and kept-clear ground do not), and its middle (never a spot already given up on)."""
        g = self.g
        occ = self.body | ~mask
        d = ad.distance(occ, g.cell)
        full = float(np.where(mask, d, 0).max()) * 2.0
        dm = np.where(mask & ~dead & ~self.taken, d, -1)
        if dm.max() <= 0:
            return None, full
        y, x = np.unravel_index(int(np.argmax(dm)), dm.shape)
        return (float(g.X[y, x]), float(g.Y[y, x])), full

    def near_wall(self, row, at, rid, mask, rng) -> bool:
        w, d = (float(x) for x in row["box_m"][:2])
        spots = self.wall_spots(mask, w, d, corner=(row.get("role") == "corner"))
        spots.sort(key=lambda s_: math.hypot(s_[0][0] - at[0], s_[0][1] - at[1]))
        for p, tn, _s in spots[:80]:
            if math.hypot(p[0] - at[0], p[1] - at[1]) > 4.0:
                break
            if self.put(row, p, tn, rid, "the empty stretch, against its wall", mask=mask):
                return True
        return False

    def near(self, row, at, rid, mask, rng) -> bool:
        """Lay one of `row` as near `at` as it fits: rings outward, a wall piece backed to the nearest wall."""
        w, d = (float(x) for x in row["box_m"][:2])
        for r in (0.0, 0.3, 0.6, 0.9, 1.2, 1.5, 1.8, 2.1):
            angs = [0.0] if r == 0 else [k * math.pi / 4 + rng.uniform(-0.2, 0.2) for k in range(8)]
            for a in angs:
                p = (at[0] + r * math.cos(a), at[1] + r * math.sin(a))
                turns = [rng.choice([0, 90, 180, 270]) + rng.uniform(-6, 6)]
                if row.get("role") in ("aisle", "aisle_end"):
                    x0, y0, x1, y1 = self._bbox(mask)
                    turns = [0.0 if (x1 - x0) >= (y1 - y0) else 90.0]
                elif row.get("role") == "rows":
                    front = self.front_side([((0, 0), 0, s_) for s_ in "nswe"], mask)[0][2]
                    turns = [{"w": face_turn(-1, 0), "e": face_turn(1, 0), "n": face_turn(0, -1), "s": face_turn(0, 1)}[front]]
                for tn in turns:
                    if self.put(row, p, tn, rid, "the empty stretch", mask=mask):
                        return True
        return False

    def count(self, rid, mask=None) -> int:
        if mask is None:
            mask = self.rooms[rid]["mask"]
        n = 0
        for it in self.items:
            if self.mstate and it.get("states") and self.mstate not in it["states"]:
                continue
            c = ad._cell_of(self.g, it["at"])
            if c and mask[c]:
                n += 1
        for t in self.plan_things:
            c = ad._cell_of(self.g, t["at"])
            if c and mask[c]:
                n += 1
        return n


# ------------------------------------------------------------------------------------------------ files
def dress_place(places_dir: Path, pid: str, kit_doc: dict, rules: dict, sizes: dict, seed: int = 1, view=(20.0, 21.0),
                out: Path | None = None, write: bool = True, tries: int = 1) -> dict:
    places_dir = Path(places_dir)
    place = json.loads((places_dir / f"{pid}.place.json").read_text(encoding="utf-8"))
    kp = (kit_doc.get("places") or {}).get(pid)
    if not kp:
        raise SystemExit(f"the interior kit has no place {pid}")
    old_p = places_dir / f"{pid}.dressing_out.json"
    keep = []
    old = {}
    if old_p.exists():
        old = json.loads(old_p.read_text(encoding="utf-8"))
        keep = [i for i in (old.get("items") or []) if i.get("by") != BY]
    # the same seed gives the same rooms; with tries, the seeds from `seed` on are laid and the one whose rooms pass best
    # is kept (most rooms meeting their target, then the least empty stretch over the limits) — still repeatable
    best = None
    for s_ in range(int(seed), int(seed) + max(1, int(tries))):
        d_ = Interior(place, kp, rules, sizes, s_, view)
        its = d_.run()
        chk = ad.check_dressing(place, keep + its, rules, sizes, zz=d_.zz)
        rooms = [z for z in chk["zones"] if z.get("rule", "").startswith("interior") or z.get("lot") in ("bills_house",)]
        over = sum(max(0.0, float(z.get("largest_empty_m") or 0) - float(re.findall(r"largest empty ([0-9.]+)", z.get("target", ""))[0]
                                                                            if "largest empty" in z.get("target", "") else 99))
                   for z in rooms)
        score = (sum(1 for z in rooms if z["ok"]), -over)
        if best is None or score > best[0]:
            best = (score, s_, d_, its)
    _score, seed, d, items = best
    doc = dict(old) if old else {"_about": f"The dressing for {pid}: forge/threed/dresser.py (outside) and "
                                            f"forge/threed/interiors.py (inside). Never edit by hand.", "place": pid}
    doc["interior"] = {"by": "forge/threed/interiors.py (BUILD 100)", "at": datetime.now().isoformat(timespec="seconds"),
                       "seed": seed, "kit": "dressing/interiors", "log": d.log, "n": len(items)}
    doc["items"] = keep + items
    dest = Path(out) if out else old_p
    if write:
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(".json.part")
        tmp.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, dest)
        doc["file"] = str(dest)
    return doc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="The interior dresser (BUILD 100)")
    sub = ap.add_subparsers(dest="cmd")
    a = sub.add_parser("dress")
    a.add_argument("place")
    a.add_argument("--places", required=True)
    a.add_argument("--kit", required=True)
    a.add_argument("--rules-game", default="")
    a.add_argument("--wanted", default="")
    a.add_argument("--stage", default="")
    a.add_argument("--seed", type=int, default=1)
    a.add_argument("--out", default="")
    a.add_argument("--dry", action="store_true")
    a.add_argument("--tries", type=int, default=1, help="lay this many seeds from --seed and keep the best")
    ns = ap.parse_args(argv)
    if ns.cmd != "dress":
        ap.print_help()
        return 1
    rules = ad.load_rules(Path(ns.rules_game) if ns.rules_game else None)
    sizes = ad.load_sizes(Path(ns.wanted) if ns.wanted else None)
    view = ad.camera_view(Path(ns.stage) if ns.stage else None, rules)
    kit = json.loads(Path(ns.kit).read_text(encoding="utf-8"))
    doc = dress_place(Path(ns.places), ns.place, kit, rules, sizes, ns.seed, view, Path(ns.out) if ns.out else None,
                      write=not ns.dry, tries=ns.tries)
    from collections import Counter
    mine = [i for i in doc["items"] if i.get("by") == BY]
    print(f"{ns.place}: seed {doc['interior']['seed']}, {len(mine)} indoor things; by room {dict(Counter(i['room'] for i in mine))}")
    for ln in doc["interior"]["log"]:
        print("  " + ln)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
