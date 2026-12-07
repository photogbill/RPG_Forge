"""The shared kit for the place kinds (BUILD 134) -- Claude Opus, the forge lane, 2026-12-04. Runs inside Blender 5.x
(--background --factory-startup, no add-ons). Nothing here names a game.

A kind's script builds a place's STRUCTURE from a spec (ground, floors, walls with real openings, roofs, stairs, rooms
that connect) through the Place class below, and calls Place.finish(), which:
  1. makes one mesh a material word, with world-space box UVs, and lays the shelf's real surfaces (forge/library: the
     colour, normal and roughness maps of a CC0 texture the word names; a word with no shelf picture is said in the report);
  2. runs the checks of BUILD 134 Part 3 that can be run in Blender: scale (doors, stair rises, counters against a person
     1.75 m tall), floor on both sides of every door, a walkable grid on every level (rays down from above, clearance
     1.9 m, steps up to 0.4 m, thin walls stop a step by rays across), every entrance, exit and spawn on one walkable
     piece, rays up from every room that must meet a roof or ceiling, nothing under the ground, the triangle budget;
  3. takes the pictures on the PROCESSOR (Cycles, CPU device, low samples, denoised): one from straight above (roofs and
     ceilings hidden, so the plan reads) and four from where a player would stand, each with a 1.75 m scale pole;
  4. writes <out>/<id>.blend, <out>/<id>.glb (glTF, +Y up), <out>/stage.json (entrances, exits, spawns, doors, rooms,
     the walkable area) and <out>/report.json, and prints one line: PLACE_RESULT {...}.

The launcher (forge/placesrun.py) runs the forge's own loose-piece check on the .glb afterwards and makes the contact sheet.
Version rule: a script the overnight run is using is never edited. A change is a new file (_common_v2.py, <kind>_v2.py)
and a new pointer in kinds.json.
"""
from __future__ import annotations

import json
import math
import os
import random
import sys
import time
import traceback
from pathlib import Path

import bpy
import bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree

KIT_VERSION = "common_v1"
FORGE = Path(__file__).resolve().parents[4]          # forge/threed/blender/kinds/_common_v1.py -> the forge folder
LIBRARY = FORGE / "library"
PERSON = 1.75

# A material word -> shelf textures to try (first found wins; a seed picks among the first two for variety), metres a
# tile, roughness. The engine dresses a mesh by its material word later; these are the real surfaces for the pictures
# and the .glb until then.
WORDS = {
    "asphalt": (["asphalt_01", "asphalt_03", "Asphalt031", "clean_asphalt"], 4.0, 0.9),
    "asphalt_worn": (["worn_asphalt", "road_damaged", "asphalt_06"], 4.0, 0.9),
    "concrete": (["concrete_floor_02", "concrete_floor_01", "concrete_floor_worn_001", "Concrete049"], 3.0, 0.85),
    "concrete_wall": (["concrete_wall_003", "Concrete049", "concrete"], 3.0, 0.85),
    "brick": (["red_brick", "red_brick_03", "brick_wall_001", "brick_4"], 2.0, 0.85),
    "block": (["concrete_block_wall", "concrete_block_wall_02", "concrete_block_wall_03", "william_concrete_block"], 2.0, 0.85),
    "adobe": (["rough_plaster_03", "yellow_plaster_02", "worn_plaster_wall", "grey_plaster"], 2.5, 0.9),
    "plaster": (["white_plaster_02", "grey_plaster", "plastered_wall", "white_plaster_rough_01"], 2.5, 0.85),
    "wood_siding": (["WoodSiding008", "WoodSiding005", "weathered_plank_siding", "WoodSiding001"], 2.0, 0.75),
    "metal_wall": (["corrugated_iron", "corrugated_iron_02", "box_profile_metal_sheet"], 2.0, 0.55),
    "roof_tiles": (["grey_roof_tiles", "roof_tiles", "grey_roof_tiles_02", "red_slate_roof_tiles_01"], 2.0, 0.8),
    "roof_metal": (["corrugated_iron_03", "rusty_corrugated_iron", "corrugated_iron"], 2.0, 0.55),
    "roof_flat": (["tarred_gravel", "gravel_embedded_concrete", "concrete_floor_worn_001"], 3.0, 0.95),
    "floor_tile": (["square_tiles_03", "concrete_tiles", "square_floor_patern_01"], 1.5, 0.5),
    "wood_floor": (["WoodFloor043", "WoodFloor040", "WoodFloor064"], 2.0, 0.6),
    "gravel": (["gravel_road", "large_pebbles", "tarred_gravel"], 3.0, 0.95),
    "dirt": (["Ground106", "brown_mud_dry", "Ground109"], 4.0, 0.95),
    "grass": (["Grass004", "Grass001", "Grass005"], 3.0, 0.95),
    "rock": (["rock_wall_02", "rock_face_03", "rock_wall_10", "cliff_side"], 4.0, 0.85),
    "rock_floor": (["rocks_ground_02", "rocks_ground_01", "rocks_ground_05"], 3.0, 0.9),
    "ceiling": (["concrete_floor_worn_001", "concrete_wall_003", "Concrete049"], 3.0, 0.9),
    "ground_surface": (["Ground106", "brown_mud_dry", "rocks_ground_02"], 4.0, 0.95),
    "canopy": (["box_profile_metal_sheet", "painted_metal_shutter", "metal_plate_02"], 2.0, 0.45),
    "metal": (["metal_plate", "metal_plate_02", "blue_metal_plate"], 2.0, 0.45),
    "steel_grate": (["metal_grate_rusty", "rusty_metal_grid"], 1.0, 0.5),
    "wood": (["Planks040", "Planks037A", "WoodFloor064"], 1.5, 0.65),
}
# words with no shelf picture on purpose (glass, water): a plain physical surface, not a painted stand-in
PLAIN = {"glass": ((0.55, 0.62, 0.65), 0.05, 0.0, 0.35), "water": ((0.02, 0.05, 0.06), 0.02, 0.0, 0.2),
         "sign_blank": ((0.86, 0.86, 0.84), 0.4, 0.0, 1.0)}


def log(msg):
    print(f"PLACE: {msg}", flush=True)


def argv() -> dict:
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    out = {}
    i = 0
    while i < len(a):
        if a[i] == "--":
            i += 1
        elif a[i].startswith("--") and i + 1 < len(a):
            out[a[i][2:]] = a[i + 1]
            i += 2
        else:
            i += 1
    return out


def smoothstep(e0, e1, x):
    t = min(1.0, max(0.0, (x - e0) / (e1 - e0))) if e1 != e0 else (1.0 if x >= e1 else 0.0)
    return t * t * (3 - 2 * t)


def vnoise(x, y, seed=0, scale=1.0):
    """Smooth value noise in -1..1 (pure Python; enough for relief and walls)."""
    x, y = x / scale, y / scale
    xi, yi = math.floor(x), math.floor(y)
    xf, yf = x - xi, y - yi

    def h(i, j):
        n = (i * 374761393 + j * 668265263 + seed * 1442695041) & 0xFFFFFFFF
        n = (n ^ (n >> 13)) * 1274126177 & 0xFFFFFFFF
        return ((n ^ (n >> 16)) & 0xFFFF) / 32767.5 - 1.0
    u, v = xf * xf * (3 - 2 * xf), yf * yf * (3 - 2 * yf)
    a, b, c, d = h(xi, yi), h(xi + 1, yi), h(xi, yi + 1), h(xi + 1, yi + 1)
    return (a * (1 - u) + b * u) * (1 - v) + (c * (1 - u) + d * u) * v


def fbm(x, y, seed=0, scale=4.0, octaves=3):
    s, amp, tot = 0.0, 1.0, 0.0
    for o in range(octaves):
        s += amp * vnoise(x, y, seed + o * 17, scale / (2 ** o))
        tot += amp
        amp *= 0.5
    return s / tot


class Place:
    def __init__(self, spec: dict, out: Path):
        self.spec, self.out = spec, Path(out)
        self.id = spec["id"]
        self.kind = spec.get("kind", "")
        self.params = spec.get("params") or {}
        self.seed = int(self.params.get("seed", 1))
        self.rng = random.Random(self.seed)
        self.geo: dict[str, tuple[list, list]] = {}       # word -> (verts, faces)
        self.no_recalc: set[str] = set()                  # words whose winding is set by hand (open shells)
        self.no_walk: set[str] = {"water"}                # words left out of the walking checks
        self.top_hide: set[str] = set()                   # words hidden in the picture from above (roofs, ceilings)
        self.doors, self.rooms, self.stairs, self.counters = [], [], [], []
        self.entrances, self.exits, self.spawns, self.views, self.marks = [], [], [], [], []
        self.lamps = []                                    # (x, y, z, watts, (r, g, b)) for the pictures only
        self.underground = False
        self.open_sky = False                              # a place with no roof: the roof check is not run
        self.budget = {"S": 60000, "M": 120000, "L": 220000}.get(spec.get("size") or "M", 120000)
        self.signature = {}
        self.notes = []
        self.t0 = time.time()

    # ----------------------------------------------------------------------------------------- geometry
    def _put(self, word, verts, faces):
        V, F = self.geo.setdefault(word, ([], []))
        o = len(V)
        V.extend(verts)
        F.extend([tuple(i + o for i in f) for f in faces])

    def box(self, x0, y0, z0, x1, y1, z1, word):
        x0, x1 = min(x0, x1), max(x0, x1)
        y0, y1 = min(y0, y1), max(y0, y1)
        z0, z1 = min(z0, z1), max(z0, z1)
        if x1 - x0 < 1e-4 or y1 - y0 < 1e-4 or z1 - z0 < 1e-4:
            return
        v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
        f = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
        self._put(word, v, f)

    def prism(self, pts, z0, z1, word):
        """A solid from a floor polygon (counter-clockwise from above) between two heights."""
        n = len(pts)
        v = [(x, y, z0) for x, y in pts] + [(x, y, z1) for x, y in pts]
        f = [tuple(reversed(range(n))), tuple(range(n, 2 * n))]
        f += [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
        self._put(word, v, f)

    def cylinder(self, cx, cy, r, z0, z1, word, sides=12, r_top=None):
        rt = r if r_top is None else r_top
        v = [(cx + r * math.cos(2 * math.pi * i / sides), cy + r * math.sin(2 * math.pi * i / sides), z0) for i in range(sides)]
        if rt <= 1e-4:
            v.append((cx, cy, z1))
            f = [tuple(reversed(range(sides)))] + [(i, (i + 1) % sides, sides) for i in range(sides)]
        else:
            v += [(cx + rt * math.cos(2 * math.pi * i / sides), cy + rt * math.sin(2 * math.pi * i / sides), z1) for i in range(sides)]
            f = [tuple(reversed(range(sides))), tuple(range(sides, 2 * sides))]
            f += [(i, (i + 1) % sides, sides + (i + 1) % sides, sides + i) for i in range(sides)]
        self._put(word, v, f)

    def cone_down(self, cx, cy, r, z_top, z_tip, word, sides=7):
        """A hanging cone (a stalactite): its base on top, its tip below."""
        v = [(cx + r * math.cos(2 * math.pi * i / sides), cy + r * math.sin(2 * math.pi * i / sides), z_top) for i in range(sides)]
        v.append((cx, cy, z_tip))
        f = [tuple(range(sides))] + [((i + 1) % sides, i, sides) for i in range(sides)]
        self._put(word, v, f)

    def wall(self, x0, y0, x1, y1, z0, h, t, word, openings=(), glass=True):
        """An axis-aligned wall from (x0,y0) to (x1,y1), thickness t centred on that line, from z0 up h. openings: a list of
        (a, b, bottom, top) measured along the wall from its start (metres) and up from z0; an opening with bottom > 0.05 is
        a window and gets a pane of glass set back in it (glass=False leaves it open)."""
        along_x = abs(y1 - y0) < 1e-6
        L = abs(x1 - x0) if along_x else abs(y1 - y0)
        sgn = 1 if (x1 >= x0 if along_x else y1 >= y0) else -1
        ops = sorted([(max(0.0, a), min(L, b), zb, zt) for a, b, zb, zt in openings if b - a > 0.05], key=lambda o: o[0])

        def seg(a, b, za, zb_, w=word):
            if b - a < 1e-3 or zb_ - za < 1e-3:
                return
            if along_x:
                xa, xb = x0 + sgn * a, x0 + sgn * b
                self.box(xa, y0 - t / 2, z0 + za, xb, y0 + t / 2, z0 + zb_, w)
            else:
                ya, yb = y0 + sgn * a, y0 + sgn * b
                self.box(x0 - t / 2, ya, z0 + za, x0 + t / 2, yb, z0 + zb_, w)
        cur = 0.0
        for a, b, zb, zt in ops:
            seg(cur, a, 0, h)
            seg(a, b, 0, zb)
            seg(a, b, zt, h)
            if glass and zb > 0.05:
                gt = min(0.02, t / 4)
                if along_x:
                    xa, xb = sorted((x0 + sgn * a, x0 + sgn * b))
                    self.box(xa, y0 - gt, z0 + zb, xb, y0 + gt, z0 + zt, "glass")
                else:
                    ya, yb = sorted((y0 + sgn * a, y0 + sgn * b))
                    self.box(x0 - gt, ya, z0 + zb, x0 + gt, yb, z0 + zt, "glass")
            cur = b
        seg(cur, L, 0, h)

    def door(self, x, y, z, nx, ny, w=0.95, h=2.1, name=""):
        """Record a doorway (the wall's opening is cut by wall()). (nx, ny) points out of the room / building."""
        self.doors.append({"x": round(x, 3), "y": round(y, 3), "z": round(z, 3), "nx": nx, "ny": ny, "w": w, "h": h,
                           "name": name})

    def room(self, name, x0, y0, x1, y1, z, h, kind="room"):
        self.rooms.append({"name": name, "rect": [round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2)],
                           "z": round(z, 3), "h": h, "kind": kind})

    def stair(self, x0, y0, direction, width, z0, z1, word, rise=0.18, run=0.28):
        """A solid straight flight from z0 up to z1 starting at (x0, y0) and climbing towards direction (+x, -x, +y, -y).
        Returns the far end (x, y) at the top."""
        n = max(1, round((z1 - z0) / rise))
        r = (z1 - z0) / n
        dx, dy = {"+x": (1, 0), "-x": (-1, 0), "+y": (0, 1), "-y": (0, -1)}[direction]
        for i in range(n):
            a, b = i * run, (i + 1) * run
            zt = z0 + (i + 1) * r
            if dx:
                xa, xb = x0 + dx * a, x0 + dx * b
                self.box(xa, y0, z0, xb, y0 + width, zt, word)
            else:
                ya, yb = y0 + dy * a, y0 + dy * b
                self.box(x0, ya, z0, x0 + width, yb, zt, word)
        self.stairs.append({"from": [round(x0, 2), round(y0, 2), round(z0, 2)], "dir": direction, "steps": n,
                            "rise": round(r, 3), "run": run, "width": width})
        return (x0 + dx * n * run, y0 + dy * n * run)

    def counter(self, x0, y0, x1, y1, z, word="wood", h=0.95):
        self.box(x0, y0, z, x1, y1, z + h, word)
        self.counters.append({"rect": [round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2)], "h": h})

    def gable_roof(self, x0, y0, x1, y1, eave, pitch, over, word, gable_word, ridge="x", t=0.18):
        """A pitched roof over the rectangle: two sloped slabs and two solid gable ends."""
        if ridge == "x":
            span = (y1 - y0) / 2
            rz = eave + math.tan(math.radians(pitch)) * span
            ym = (y0 + y1) / 2
            X0, X1 = x0 - over, x1 + over
            drop = math.tan(math.radians(pitch)) * over
            for ya, yb in ((y0 - over, ym), (y1 + over, ym)):
                za = eave - drop
                pts = [(X0, ya, za), (X1, ya, za), (X1, yb, rz), (X0, yb, rz)]
                self._slab(pts, t, word)
            for gx in (x0, x1):
                tri = [(y0, eave), (y1, eave), (ym, rz)]
                v = [(gx - 0.1, yy, zz) for yy, zz in tri] + [(gx + 0.1, yy, zz) for yy, zz in tri]
                self._put(gable_word, v, [(0, 1, 2), (5, 4, 3), (0, 3, 4, 1), (1, 4, 5, 2), (2, 5, 3, 0)])
        else:
            span = (x1 - x0) / 2
            rz = eave + math.tan(math.radians(pitch)) * span
            xm = (x0 + x1) / 2
            Y0, Y1 = y0 - over, y1 + over
            drop = math.tan(math.radians(pitch)) * over
            for xa, xb in ((x0 - over, xm), (x1 + over, xm)):
                za = eave - drop
                pts = [(xa, Y0, za), (xa, Y1, za), (xb, Y1, rz), (xb, Y0, rz)]
                self._slab(pts, t, word)
            for gy in (y0, y1):
                tri = [(x0, eave), (x1, eave), (xm, rz)]
                v = [(xx, gy - 0.1, zz) for xx, zz in tri] + [(xx, gy + 0.1, zz) for xx, zz in tri]
                self._put(gable_word, v, [(0, 1, 2), (5, 4, 3), (0, 3, 4, 1), (1, 4, 5, 2), (2, 5, 3, 0)])
        self.top_hide.update({word, gable_word} if gable_word != word else {word})
        return rz

    def _slab(self, quad, t, word):
        """A slab of thickness t under a sloped quad (corners in order)."""
        top = [Vector(p) for p in quad]
        v = [tuple(p) for p in top] + [(p.x, p.y, p.z - t) for p in top]
        f = [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
        self._put(word, v, f)

    def flat_roof(self, x0, y0, x1, y1, z, word, parapet=0.0, edge_word=None, t=0.25):
        self.box(x0, y0, z, x1, y1, z + t, word)
        if parapet > 0:
            ew = edge_word or word
            p = 0.2
            self.box(x0, y0, z + t, x1, y0 + p, z + t + parapet, ew)
            self.box(x0, y1 - p, z + t, x1, y1, z + t + parapet, ew)
            self.box(x0, y0 + p, z + t, x0 + p, y1 - p, z + t + parapet, ew)
            self.box(x1 - p, y0 + p, z + t, x1, y1 - p, z + t + parapet, ew)
            self.top_hide.add(ew)
        self.top_hide.add(word)

    def ground(self, x0, y0, x1, y1, word, z=0.0, t=0.3):
        self.box(x0, y0, z - t, x1, y1, z, word)

    def sign_frame(self, x, y, h, w, word="metal"):
        """A blank sign on a post: the words come from the town's lane, never from here."""
        self.box(x - 0.15, y - 0.15, 0, x + 0.15, y + 0.15, h, word)
        self.box(x - w / 2, y - 0.12, h, x + w / 2, y + 0.12, h + w * 0.45, "sign_blank")

    # ----------------------------------------------------------------------------------------- materials
    def _shelf(self, word):
        ids, tile, rough = WORDS[word]
        try:
            lib = json.loads((LIBRARY / "library.json").read_text(encoding="utf-8"))["assets"]
            lib = lib if isinstance(lib, list) else list(lib.values())
            src = {a["id"]: a.get("source", "") for a in lib}
        except Exception:  # noqa: BLE001
            src = {}
        order = list(ids)
        if len(order) > 1 and self.rng.random() < 0.5:
            order[0], order[1] = order[1], order[0]
        for sid in order:
            for s in ([src[sid]] if sid in src else []) + ["polyhaven", "ambientcg", "william"]:
                d = LIBRARY / s / sid
                if not d.is_dir():
                    continue
                files = [p for p in d.iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg")]

                def find(*keys, avoid=()):
                    for k in keys:
                        for p in files:
                            n = p.name.lower()
                            if k in n and not any(a in n for a in avoid):
                                return p
                    return None
                col = find("_colour", "_color", "_diff", "basecolor", "albedo")
                if col:
                    return {"id": f"{s}/{sid}", "colour": col, "normal": find("normalgl", "_nor_gl", "_normal", avoid=("dx",)),
                            "rough": find("_roughness", "_rough"), "tile": tile, "roughness": rough}
        return None

    def material(self, word, report):
        m = bpy.data.materials.get(word)
        if m:
            return m
        m = bpy.data.materials.new(word)
        m.use_nodes = True
        nt = m.node_tree
        b = nt.nodes.get("Principled BSDF")
        if word in PLAIN:
            rgb, rough, metal, alpha = PLAIN[word]
            b.inputs["Base Color"].default_value = (*rgb, 1)
            b.inputs["Roughness"].default_value = rough
            b.inputs["Metallic"].default_value = metal
            if alpha < 1:
                try:
                    b.inputs["Alpha"].default_value = alpha
                    m.blend_method = "BLEND"
                except Exception:  # noqa: BLE001
                    pass
            report["surfaces"][word] = "plain (no picture on purpose)"
            return m
        sh = self._shelf(word) if word in WORDS else None
        if not sh:
            # no shelf picture: a quiet procedural surface, said in the report (never a flat painted colour)
            noise = nt.nodes.new("ShaderNodeTexNoise")
            noise.inputs["Scale"].default_value = 6.0
            ramp = nt.nodes.new("ShaderNodeValToRGB")
            ramp.color_ramp.elements[0].color = (0.35, 0.34, 0.32, 1)
            ramp.color_ramp.elements[1].color = (0.55, 0.53, 0.50, 1)
            nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
            nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
            report["surfaces"][word] = "NO SHELF PICTURE (procedural)"
            report["faults"].append(f"surface '{word}': no shelf picture found")
            return m
        im = bpy.data.images.load(str(sh["colour"]), check_existing=True)
        tc = nt.nodes.new("ShaderNodeTexImage")
        tc.image = im
        nt.links.new(tc.outputs["Color"], b.inputs["Base Color"])
        if sh["normal"]:
            imn = bpy.data.images.load(str(sh["normal"]), check_existing=True)
            imn.colorspace_settings.name = "Non-Color"
            tn = nt.nodes.new("ShaderNodeTexImage")
            tn.image = imn
            nm = nt.nodes.new("ShaderNodeNormalMap")
            nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
            nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
        if sh["rough"]:
            imr = bpy.data.images.load(str(sh["rough"]), check_existing=True)
            imr.colorspace_settings.name = "Non-Color"
            tr = nt.nodes.new("ShaderNodeTexImage")
            tr.image = imr
            nt.links.new(tr.outputs["Color"], b.inputs["Roughness"])
        else:
            b.inputs["Roughness"].default_value = sh["roughness"]
        report["surfaces"][word] = sh["id"]
        return m

    # ----------------------------------------------------------------------------------------- objects
    def make_objects(self, report):
        coll = bpy.data.collections.new(self.id)
        bpy.context.scene.collection.children.link(coll)
        objs = {}
        for word, (V, F) in self.geo.items():
            if not F:
                continue
            me = bpy.data.meshes.new(f"{self.id}__{word}")
            me.from_pydata(V, [], F)
            me.validate(clean_customdata=False)
            bm = bmesh.new()
            bm.from_mesh(me)
            bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
            if word not in self.no_recalc:
                bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            tile = WORDS.get(word, (None, 2.0, 0))[1]
            uv = bm.loops.layers.uv.new("UVMap")
            for f in bm.faces:
                n = f.normal
                ax = max(range(3), key=lambda i: abs(n[i]))
                for lp in f.loops:
                    co = lp.vert.co
                    if ax == 2:
                        lp[uv].uv = (co.x / tile, co.y / tile)
                    elif ax == 0:
                        lp[uv].uv = (co.y / tile, co.z / tile)
                    else:
                        lp[uv].uv = (co.x / tile, co.z / tile)
            bm.to_mesh(me)
            bm.free()
            me.materials.append(self.material(word, report))
            ob = bpy.data.objects.new(f"{self.id}__{word}", me)
            coll.objects.link(ob)
            objs[word] = ob
        return objs

    # ----------------------------------------------------------------------------------------- checks
    def _bvh(self, objs, walk_only=True):
        V, P = [], []
        for w, ob in objs.items():
            if walk_only and w in self.no_walk:
                continue
            me = ob.data
            o = len(V)
            V.extend([v.co.copy() for v in me.vertices])
            P.extend([[i + o for i in p.vertices] for p in me.polygons])
        return BVHTree.FromPolygons(V, P, all_triangles=False) if P else None

    def walk_grid(self, bvh, bounds, cell=0.35):
        x0, y0, z0, x1, y1, z1 = bounds
        nx, ny = int((x1 - x0) / cell) + 1, int((y1 - y0) / cell) + 1
        top = z1 + 2.0
        nodes = {}      # (i, j) -> list of floor z
        down = Vector((0, 0, -1))
        for i in range(nx):
            x = x0 + (i + 0.5) * cell
            for j in range(ny):
                y = y0 + (j + 0.5) * cell
                z = top
                above = math.inf
                zs = []
                for _ in range(24):
                    loc, nor, idx, dist = bvh.ray_cast(Vector((x, y, z)), down, z - z0 + 5)
                    if loc is None:
                        break
                    if nor.z > 0.7 and above - loc.z >= 1.9:
                        zs.append(loc.z)
                    above = loc.z
                    z = loc.z - 0.005
                if zs:
                    nodes[(i, j)] = zs
        return nodes, (x0, y0, cell, nx, ny)

    def _blocked(self, bvh, a, b):
        d = b - a
        L = d.length
        if L < 1e-6:
            return False
        d.normalize()
        for hgt in (0.45, 1.0, 1.6):
            o = a + Vector((0, 0, hgt))
            loc, nor, idx, dist = bvh.ray_cast(o, d, L)
            if loc is not None:
                return True
        return False

    def components(self, bvh, nodes, grid):
        x0, y0, cell, nx, ny = grid
        comp = {}
        cid = 0
        for key, zs in nodes.items():
            for k in range(len(zs)):
                if (key, k) in comp:
                    continue
                cid += 1
                stack = [(key, k)]
                comp[(key, k)] = cid
                while stack:
                    (i, j), kk = stack.pop()
                    z = nodes[(i, j)][kk]
                    pa = Vector((x0 + (i + 0.5) * cell, y0 + (j + 0.5) * cell, z))
                    for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        nb = (i + di, j + dj)
                        if nb not in nodes:
                            continue
                        for k2, z2 in enumerate(nodes[nb]):
                            if (nb, k2) in comp or abs(z2 - z) > 0.4:
                                continue
                            pb = Vector((x0 + (nb[0] + 0.5) * cell, y0 + (nb[1] + 0.5) * cell, z2))
                            if self._blocked(bvh, pa, Vector((pb.x, pb.y, max(z, z2)))):
                                continue
                            comp[(nb, k2)] = cid
                            stack.append((nb, k2))
        return comp

    def _node_at(self, nodes, grid, x, y, z):
        x0, y0, cell, nx, ny = grid
        i, j = int((x - x0) / cell), int((y - y0) / cell)
        best = None
        for di in (0, 1, -1, 2, -2):
            for dj in (0, 1, -1, 2, -2):
                zs = nodes.get((i + di, j + dj))
                if not zs:
                    continue
                for k, zz in enumerate(zs):
                    dd = abs(zz - z) + 0.3 * (abs(di) + abs(dj))
                    if abs(zz - z) <= 0.6 and (best is None or dd < best[0]):
                        best = (dd, (i + di, j + dj), k)
        return None if best is None else (best[1], best[2])

    def checks(self, objs, report):
        R = report["checks"]
        bvh = self._bvh(objs)
        allv = [ob.matrix_world @ v.co for ob in objs.values() for v in ob.data.vertices]
        xs, ys, zs = [v.x for v in allv], [v.y for v in allv], [v.z for v in allv]
        bounds = (min(xs) - 0.5, min(ys) - 0.5, min(zs), max(xs) + 0.5, max(ys) + 0.5, max(zs))
        report["bounds"] = [round(b, 2) for b in bounds]
        # scale
        bad_doors = [d for d in self.doors if not (2.0 <= d["h"] <= 2.2 + 1e-6 and d["w"] >= 0.8)]
        bad_stairs = [s for s in self.stairs if not (0.15 <= s["rise"] <= 0.20 + 1e-6)]
        bad_counters = [c for c in self.counters if not (0.85 <= c["h"] <= 1.05)]
        R["scale"] = {"ok": not (bad_doors or bad_stairs or bad_counters), "doors": len(self.doors), "bad_doors": bad_doors,
                      "stairs": len(self.stairs), "bad_stairs": bad_stairs, "counters": len(self.counters),
                      "bad_counters": bad_counters, "person_m": PERSON}
        # floor on both sides of every door
        bad = []
        for d in self.doors:
            for s in (1, -1):
                o = Vector((d["x"] + s * 0.6 * d["nx"], d["y"] + s * 0.6 * d["ny"], d["z"] + 1.0))
                loc, nor, idx, dist = bvh.ray_cast(o, Vector((0, 0, -1)), 2.0)
                if loc is None or nor.z < 0.7 or abs(loc.z - d["z"]) > 0.45:
                    bad.append({**d, "side": "out" if s == 1 else "in"})
        R["door_floor"] = {"ok": not bad, "doors": len(self.doors), "without_floor": bad}
        # walkable grid and one walkable piece from every entrance to every exit and spawn
        nodes, grid = self.walk_grid(bvh, bounds)
        comp = self.components(bvh, nodes, grid)
        pts = [("entrance", p) for p in self.entrances] + [("exit", p) for p in self.exits] + [("spawn", p) for p in self.spawns]
        found = []
        for what, p in pts:
            n = self._node_at(nodes, grid, p[0], p[1], p[2] if len(p) > 2 else 0.0)
            found.append((what, p, comp.get(n) if n else None))
        main = found[0][2] if found else None
        unreached = [{"what": w, "at": p} for w, p, c in found if c is None or c != main]
        area = sum(1 for c in comp.values() if c == main) * grid[2] ** 2 if main else 0.0
        R["walk"] = {"ok": bool(found) and not unreached, "points": len(found), "unreached": unreached,
                     "walkable_m2": round(area, 1), "cell_m": grid[2],
                     "line": "every entrance, exit and spawn is on one walkable piece" if found and not unreached else
                             ("no entrance given" if not found else f"{len(unreached)} point(s) cannot be walked to")}
        report["walkable_m2"] = round(area, 1)
        # rays up from every room must meet a roof or a ceiling
        holes = []
        if not self.open_sky:
            for r in self.rooms:
                x0, y0, x1, y1 = r["rect"]
                c = Vector(((x0 + x1) / 2, (y0 + y1) / 2, r["z"] + 1.6))
                miss = 0
                tot = 0
                for k in range(48):
                    az = 2 * math.pi * k / 48
                    for el in (30, 55, 85):
                        e = math.radians(el)
                        d = Vector((math.cos(az) * math.cos(e), math.sin(az) * math.cos(e), math.sin(e)))
                        tot += 1
                        loc, nor, idx, dist = bvh.ray_cast(c, d, 400)
                        if loc is None:
                            miss += 1
                if miss:
                    holes.append({"room": r["name"], "rays_out": miss, "of": tot})
        R["roof"] = {"ok": not holes, "rooms": len(self.rooms), "open": holes,
                     "line": "open sky by design" if self.open_sky else ("every room is roofed" if not holes else
                                                                         f"{len(holes)} room(s) see the sky")}
        # nothing under the ground
        if self.underground:
            low = min([r["z"] for r in self.rooms] or [bounds[2]])
            under = [round(z, 2) for z in zs if z < low - 1.5]
        else:
            under = [round(z, 2) for z in zs if z < -0.6]
        R["under_ground"] = {"ok": not under, "points_below": len(under), "lowest": min(zs) if zs else 0}
        # triangles
        tris = sum(sum(len(p.vertices) - 2 for p in ob.data.polygons) for ob in objs.values())
        R["triangles"] = {"ok": tris <= self.budget, "triangles": tris, "budget": self.budget}
        report["triangles"] = tris

    # ----------------------------------------------------------------------------------------- pictures
    def _engine(self, sc):
        sc.render.engine = "CYCLES"
        sc.cycles.device = "CPU"          # BUILD 134 item 8: the processor, never the card
        sc.cycles.samples = int(self.spec.get("samples", 16))
        try:
            sc.cycles.use_denoising = True
            sc.cycles.denoiser = "OPENIMAGEDENOISE"
        except Exception:  # noqa: BLE001
            pass
        sc.cycles.max_bounces = 4
        sc.cycles.diffuse_bounces = 2
        sc.cycles.glossy_bounces = 1
        sc.cycles.transmission_bounces = 2
        sc.cycles.transparent_max_bounces = 4
        sc.render.resolution_x, sc.render.resolution_y = 720, 450
        sc.render.resolution_percentage = 100
        sc.render.image_settings.file_format = "PNG"
        try:
            names = [t.identifier for t in type(sc.view_settings).bl_rna.properties["view_transform"].enum_items]
            sc.view_settings.view_transform = "AgX" if "AgX" in names else "Filmic"
        except Exception:  # noqa: BLE001
            pass

    def pictures(self, objs, report):
        sc = bpy.context.scene
        self._engine(sc)
        if sc.world is None:
            sc.world = bpy.data.worlds.new("world")
        sc.world.use_nodes = True
        bg = sc.world.node_tree.nodes.get("Background")
        if bg:
            bg.inputs["Color"].default_value = (0.45, 0.55, 0.70, 1) if not self.underground else (0.01, 0.01, 0.012, 1)
            bg.inputs["Strength"].default_value = 0.9 if not self.underground else 0.2
        helpers = []
        sun = bpy.data.lights.new("pic_sun", "SUN")
        sun.energy = 3.5 if not self.underground else 0.0
        so = bpy.data.objects.new("pic_sun", sun)
        so.rotation_euler = (math.radians(50), math.radians(10), math.radians(35))
        sc.collection.objects.link(so)
        helpers.append(so)
        lamps = list(self.lamps)
        for r in self.rooms:
            x0, y0, x1, y1 = r["rect"]
            a = max(1.0, (x1 - x0) * (y1 - y0))
            lamps.append(((x0 + x1) / 2, (y0 + y1) / 2, r["z"] + min(r["h"], 3.5) - 0.4, min(1500, 25 * a), (1.0, 0.86, 0.68)))
        for k, (x, y, z, w, col) in enumerate(lamps[:64]):
            L = bpy.data.lights.new(f"pic_lamp{k}", "POINT")
            L.energy, L.color = w, col
            L.shadow_soft_size = 0.4
            lo = bpy.data.objects.new(f"pic_lamp{k}", L)
            lo.location = (x, y, z)
            sc.collection.objects.link(lo)
            helpers.append(lo)
        # the scale pole: 1.75 m, banded every 0.25 m (not a person: no stand-in people, ever)
        pm = bpy.data.materials.new("pic_pole")
        pm.use_nodes = True
        pb = pm.node_tree.nodes.get("Principled BSDF")
        pb.inputs["Base Color"].default_value = (0.9, 0.35, 0.05, 1)
        poles = []
        for k, p in enumerate((self.spawns or self.entrances)[:1] + self.views[:0]):
            bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=0.06, depth=PERSON, location=(p[0], p[1], (p[2] if len(p) > 2 else 0) + PERSON / 2))
            ob = bpy.context.active_object
            ob.name = f"pic_pole{k}"
            ob.data.materials.append(pm)
            poles.append(ob)
            helpers.append(ob)
        b = report["bounds"]
        cx, cy = (b[0] + b[3]) / 2, (b[1] + b[4]) / 2
        shots = []
        # from above, roofs and ceilings hidden
        cam = bpy.data.cameras.new("pic_top")
        cam.type = "ORTHO"
        cam.ortho_scale = max(b[3] - b[0], (b[4] - b[1]) * 1.6) * 1.05
        co = bpy.data.objects.new("pic_top", cam)
        co.location = (cx, cy, b[5] + 30)
        co.rotation_euler = (0, 0, 0)
        cam.clip_end = 1000
        sc.collection.objects.link(co)
        helpers.append(co)
        hidden = []
        for w, ob in objs.items():
            if w in self.top_hide:
                ob.hide_render = True
                hidden.append(ob)
        if self.underground:
            sun.energy = 2.5          # the plan of a place underground is read by a light from above
        sc.camera = co
        sc.render.filepath = str(self.out / "pic_top.png")
        t = time.time()
        bpy.ops.render.render(write_still=True)
        shots.append({"file": "pic_top.png", "view": "from above (roofs and ceilings hidden)", "s": round(time.time() - t, 1)})
        for ob in hidden:
            ob.hide_render = False
        if self.underground:
            sun.energy = 0.0
        # four from where a player stands
        views = list(self.views)
        for p in self.entrances + self.spawns:
            if len(views) >= 4:
                break
            views.append(((p[0], p[1], (p[2] if len(p) > 2 else 0) + 1.6), (cx, cy, (p[2] if len(p) > 2 else 0) + 1.2)))
        while len(views) < 4:
            k = len(views)
            ang = math.radians(225 + 90 * k)
            rr = max(b[3] - b[0], b[4] - b[1]) * 0.55
            views.append(((cx + rr * math.cos(ang), cy + rr * math.sin(ang), 1.6), (cx, cy, 1.5)))
        for k, (eye, target) in enumerate(views[:4]):
            c = bpy.data.cameras.new(f"pic_eye{k}")
            c.lens = 18
            c.clip_start = 0.05
            c.clip_end = 1000
            o = bpy.data.objects.new(f"pic_eye{k}", c)
            o.location = eye
            d = Vector(target) - Vector(eye)
            o.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
            sc.collection.objects.link(o)
            helpers.append(o)
            sc.camera = o
            f = f"pic_eye{k + 1}.png"
            sc.render.filepath = str(self.out / f)
            t = time.time()
            bpy.ops.render.render(write_still=True)
            shots.append({"file": f, "view": "where a player stands", "eye": [round(v, 2) for v in eye], "s": round(time.time() - t, 1)})
        report["pictures"] = shots
        return helpers

    # ----------------------------------------------------------------------------------------- finish
    def finish(self):
        self.out.mkdir(parents=True, exist_ok=True)
        report = {"id": self.id, "kind": self.kind, "kit": KIT_VERSION, "script": self.spec.get("script", ""),
                  "params": self.params, "signature": self.signature, "surfaces": {}, "faults": [], "checks": {},
                  "notes": self.notes, "state": "built, not dressed",
                  "stamp": "greybox -- structure only, not the game (BUILD 134: built, not dressed)"}
        ok = False
        try:
            objs = self.make_objects(report)
            log(f"{len(objs)} meshes; checking")
            self.checks(objs, report)
            log("checks done; pictures on the processor")
            helpers = self.pictures(objs, report)
            for h in helpers:
                bpy.data.objects.remove(h, do_unlink=True)
            blend = self.out / f"{self.id}.blend"
            bpy.ops.wm.save_as_mainfile(filepath=str(blend), compress=True)
            glb = self.out / f"{self.id}.glb"
            for im in bpy.data.images:
                try:
                    if im.size[0] > 1024:
                        im.scale(1024, 1024)
                except Exception:  # noqa: BLE001
                    pass
            bpy.ops.object.select_all(action="DESELECT")
            for ob in objs.values():
                ob.select_set(True)
            kw = dict(filepath=str(glb), export_format="GLB", export_yup=True, export_apply=True, use_selection=True)
            try:
                bpy.ops.export_scene.gltf(**kw, export_image_format="JPEG", export_jpeg_quality=85)
            except TypeError:
                bpy.ops.export_scene.gltf(**kw)
            report["glb"] = glb.name
            report["glb_mb"] = round(glb.stat().st_size / 1e6, 2)
            report["blend"] = blend.name
            stage = {"id": self.id, "kind": self.kind, "units": "metres", "axes": "plan: x east, y north, z up (glTF: +Y up)",
                     "state": "built, not dressed", "entrances": self.entrances, "exits": self.exits, "spawns": self.spawns,
                     "doors": self.doors, "rooms": self.rooms, "stairs": self.stairs, "marks": self.marks,
                     "walkable_m2": report.get("walkable_m2"), "bounds": report.get("bounds"), "glb": glb.name,
                     "made_by": f"BUILD 134 {self.spec.get('script', '')} ({KIT_VERSION})"}
            (self.out / "stage.json").write_text(json.dumps(stage, indent=1), encoding="utf-8")
            ok = all(c.get("ok") for c in report["checks"].values())
        except Exception as ex:  # noqa: BLE001
            report["error"] = f"{type(ex).__name__}: {ex}"
            report["traceback"] = traceback.format_exc()
            log(report["traceback"])
        report["passed"] = ok
        report["failed_checks"] = [k for k, c in report["checks"].items() if not c.get("ok")]
        report["seconds"] = round(time.time() - self.t0, 1)
        (self.out / "report.json").write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")
        short = {k: report.get(k) for k in ("id", "passed", "failed_checks", "triangles", "walkable_m2", "glb_mb", "seconds", "error")}
        print("PLACE_RESULT " + json.dumps(short, default=str), flush=True)
        return report


def start():
    """Read the spec, clear the scene, return (spec, out)."""
    a = argv()
    spec = json.loads(Path(a["spec"]).read_text(encoding="utf-8"))
    out = Path(a.get("out") or spec.get("out") or ".")
    out.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return spec, out
