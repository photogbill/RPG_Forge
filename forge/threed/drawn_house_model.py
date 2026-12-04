"""A house from a drawing: the pure geometry (no Blender), so every number can be tested.

A drawing is a JSON file of wings, walls, openings, towers, porches and roofs in metres, in the plan's own frame:
x east, y south, z up. This module turns it into plain polygons: each wing's footprint and faces, each wall built as a
real shell (an outer face, an inner face, reveals round every opening, a cap), roofs as slabs, floors, a tower and its
dome, porches, glass, frames and doors. `build(drawing)` returns the parts (object name, material, polygons, UVs in
metres) and the report (the fitted box, the origin, every door, window and post, the rooms). The Blender side
(`forge/threed/blender/drawn_house.py`) only turns those polygons into meshes, lays the surfaces and takes pictures.

Shapes a wing may have:
  {"poly": [[x, y], ...]}                                     a straight wing; its faces are its edges, in order
  {"arc": {"centre", "r_in", "r_out", "from_deg", "to_deg", "segments"}}
                                                              a curved wing built as straight segments; angles from
                                                              +x toward +y (so 90 is south); faces "outer" and
                                                              "inner" (one per segment, 1 at the from end), "end_from",
                                                              "end_to"
  {"link": {"from_x", "y": [y0, y1], "to": {"wing", "face"}}} a wing that runs east from x = from_x between two lines
                                                              of y until it meets another wing's face (cut to that
                                                              face's segments, not to a true curve)

Nothing here names a game or a house. See docs/DRAWN_HOUSES.md.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

EPS = 1e-6
DEFAULT_BEVEL = 1.6


# ------------------------------------------------------------------------------------------------ plane geometry
def arc_points(centre, r, a0, a1, n):
    """n + 1 points on a circle from angle a0 to a1 (degrees, from +x toward +y), ends exactly where the angles say."""
    cx, cy = centre
    out = []
    for k in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * k / n)
        out.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return out


def signed_area(poly):
    s = 0.0
    for i in range(len(poly)):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % len(poly)]
        s += x0 * y1 - x1 * y0
    return s / 2.0


def area(poly):
    return abs(signed_area(poly))


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def _add(a, b):
    return (a[0] + b[0], a[1] + b[1])


def _mul(a, k):
    return (a[0] * k, a[1] * k)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def _len(a):
    return math.hypot(a[0], a[1])


def _unit(a):
    L = _len(a)
    return (a[0] / L, a[1] / L) if L > EPS else (0.0, 0.0)


def outward_normal(poly, i):
    """The outward unit normal of edge i (from point i to point i + 1)."""
    a, b = poly[i], poly[(i + 1) % len(poly)]
    d = _unit(_sub(b, a))
    return (d[1], -d[0]) if signed_area(poly) > 0 else (-d[1], d[0])


def miter(poly, i):
    """The vector that moves corner i outward by a unit distance from both edges that meet there."""
    n1 = outward_normal(poly, (i - 1) % len(poly))
    n2 = outward_normal(poly, i)
    k = 1.0 + _dot(n1, n2)
    if k < 1e-3:
        k = 1e-3
    return ((n1[0] + n2[0]) / k, (n1[1] + n2[1]) / k)


def offset_polygon(poly, d):
    """The polygon moved outward by d (inward when d < 0), corners mitred."""
    return [_add(p, _mul(miter(poly, i), d)) for i, p in enumerate(poly)]


def clip_half(poly, axis, value, keep_below=True):
    """Sutherland-Hodgman against one line x = value or y = value."""
    k = 0 if axis == "x" else 1
    inside = (lambda p: p[k] <= value + EPS) if keep_below else (lambda p: p[k] >= value - EPS)
    out = []
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]
        ia, ib = inside(a), inside(b)
        if ia:
            out.append(a)
        if ia != ib:
            t = (value - a[k]) / (b[k] - a[k])
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return out


def point_in_poly(p, poly):
    x, y = p
    inside = False
    for i in range(len(poly)):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % len(poly)]
        if (y0 > y) != (y1 > y):
            xi = x0 + (y - y0) * (x1 - x0) / (y1 - y0)
            if xi > x:
                inside = not inside
    return inside


def dist_to_segment(p, a, b):
    ab = _sub(b, a)
    L2 = _dot(ab, ab)
    t = 0.0 if L2 < EPS else max(0.0, min(1.0, _dot(_sub(p, a), ab) / L2))
    return _len(_sub(p, _add(a, _mul(ab, t))))


# ------------------------------------------------------------------------------------------------ wings and faces
def _arc_wing(w):
    a = w["shape"]["arc"]
    n = int(a["segments"])
    outer = arc_points(a["centre"], a["r_out"], a["from_deg"], a["to_deg"], n)
    inner = arc_points(a["centre"], a["r_in"], a["from_deg"], a["to_deg"], n)
    poly = outer + inner[::-1]
    faces = []
    for k in range(1, n + 1):
        faces.append({"name": "outer", "seg": k, "i": k - 1})
    faces.append({"name": "end_to", "seg": None, "i": n})
    for j in range(n):                                     # inner edges run back from the to end: edge n+1+j is segment n-j
        faces.append({"name": "inner", "seg": n - j, "i": n + 1 + j})
    faces.append({"name": "end_from", "seg": None, "i": 2 * n + 1})
    return poly, faces


def _poly_wing(w):
    poly = [tuple(p) for p in w["shape"]["poly"]]
    names = {int(v): k for k, v in (w.get("walls", {}).get("names") or {}).items()}
    faces = [{"name": names.get(i, str(i)), "seg": None, "i": i, "index": i} for i in range(len(poly))]
    return poly, faces


def _link_wing(w, built):
    L = w["shape"]["link"]
    x0 = float(L["from_x"])
    y0, y1 = float(L["y"][0]), float(L["y"][1])
    tw = built[L["to"]["wing"]]
    segs = [f for f in tw["faces"] if f["name"] == L["to"]["face"]]

    def hit(yv):
        best = None
        for f in segs:
            a, b = f["a"], f["b"]
            if (a[1] - yv) * (b[1] - yv) <= 0 and abs(b[1] - a[1]) > EPS:
                t = (yv - a[1]) / (b[1] - a[1])
                x = a[0] + (b[0] - a[0]) * t
                if x > x0 and (best is None or x < best):
                    best = x
        if best is None:
            raise ValueError(f"link wing {w['id']}: y = {yv} meets no {L['to']['face']} face of {L['to']['wing']}")
        return best

    xn, xs = hit(y0), hit(y1)
    mids = []
    for f in segs:
        for p in (f["a"], f["b"]):
            if min(y0, y1) + 1e-4 < p[1] < max(y0, y1) - 1e-4 and p not in mids:
                mids.append(p)
    mids.sort(key=lambda p: p[1] if y1 > y0 else -p[1])
    poly = [(x0, y0), (xn, y0)] + mids + [(xs, y1), (x0, y1)]
    faces = [{"name": str(i), "seg": None, "i": i, "index": i} for i in range(len(poly))]
    names = {"north": 0, "south": len(poly) - 2, "west": len(poly) - 1}
    for f in faces:
        for k, v in names.items():
            if f["i"] == v:
                f["name"] = k
        if 0 < f["i"] < len(poly) - 2:
            f["name"] = "east"
    return poly, faces, {"x_n": xn, "x_s": xs}


def compile_wings(drawing):
    """Every wing's footprint and named faces, with each face's line, its outward normal, its length and where along the
    perimeter it starts; then the parts of each face another wing's face already covers (no doubled wall)."""
    built = {}
    order = []
    for w in drawing["wings"]:
        extra = {}
        if "arc" in w["shape"]:
            poly, faces = _arc_wing(w)
        elif "link" in w["shape"]:
            poly, faces, extra = _link_wing(w, built)
        else:
            poly, faces = _poly_wing(w)
        per = 0.0
        for f in faces:
            a, b = poly[f["i"]], poly[(f["i"] + 1) % len(poly)]
            f["a"], f["b"] = a, b
            f["e"] = _unit(_sub(b, a))
            f["n"] = outward_normal(poly, f["i"])
            f["len"] = _len(_sub(b, a))
            f["perim"] = per
            f["wing"] = w["id"]
            per += f["len"]
        built[w["id"]] = {"id": w["id"], "poly": poly, "faces": faces, "spec": w, "extra": extra}
        order.append(w["id"])
    # shared edges: a face lying on an earlier wing's face keeps its wall only where it is not covered
    for k, wid in enumerate(order):
        for f in built[wid]["faces"]:
            covered = []
            for other in order[:k]:
                for g in built[other]["faces"]:
                    if abs(abs(_dot(f["e"], g["e"])) - 1.0) > 1e-4:
                        continue
                    if dist_to_segment(f["a"], g["a"], g["b"]) > 1e-3 and dist_to_segment(f["b"], g["a"], g["b"]) > 1e-3 \
                            and dist_to_segment(g["a"], f["a"], f["b"]) > 1e-3:
                        continue
                    # both on one line? the distance of g's ends from f's line
                    off = lambda p: abs(_dot(_sub(p, f["a"]), f["n"]))     # noqa: E731
                    if off(g["a"]) > 1e-3 or off(g["b"]) > 1e-3:
                        continue
                    ua = _dot(_sub(g["a"], f["a"]), f["e"])
                    ub = _dot(_sub(g["b"], f["a"]), f["e"])
                    lo, hi = max(0.0, min(ua, ub)), min(f["len"], max(ua, ub))
                    if hi - lo > 1e-3:
                        covered.append((lo, hi, other))
            f["covered"] = covered
            f["spans"] = _subtract([(0.0, f["len"])], [(c[0], c[1]) for c in covered])
    return built, order


def _subtract(spans, cuts):
    out = list(spans)
    for c0, c1 in cuts:
        nxt = []
        for s0, s1 in out:
            if c1 <= s0 + 1e-6 or c0 >= s1 - 1e-6:
                nxt.append((s0, s1))
                continue
            if c0 > s0 + 1e-3:
                nxt.append((s0, c0))
            if c1 < s1 - 1e-3:
                nxt.append((c1, s1))
        out = nxt
    return out


def find_face(wing, name, seg=None):
    for f in wing["faces"]:
        if f["name"] == str(name) and (seg is None or f["seg"] == seg):
            return f
        if seg is None and f.get("index") is not None and str(f["index"]) == str(name):
            return f
    raise KeyError(f"wing {wing['id']} has no face {name}{'' if seg is None else ' segment ' + str(seg)}")


# ------------------------------------------------------------------------------------------------ roofs
def roof_height_fn(wing):
    """The height of the top of the walls (the underside line of the roof) at any plan point."""
    spec = wing["spec"]
    r = spec.get("roof") or {}
    kind = r.get("kind", "flat")
    if kind in ("flat", "glass"):
        h = float(r["height"])
        return lambda p: h
    if kind == "mono":
        if "arc" in spec["shape"]:
            a = spec["shape"]["arc"]
            c = a["centre"]
            lo_face, hi_face = r["low"].get("face"), r["high"].get("face")
            r_lo = a["r_in"] if lo_face == "inner" else a["r_out"]
            r_hi = a["r_out"] if hi_face == "outer" else a["r_in"]
            h_lo, h_hi = float(r["low"]["height"]), float(r["high"]["height"])

            def f(p):
                rr = _len(_sub(p, c))
                return h_lo + (h_hi - h_lo) * (rr - r_lo) / (r_hi - r_lo)
            return f
        # a plane: two lines of constant x or y, or a list of [y, height] stations on one axis (straight: one plane)
        ax = "y" if "y" in r["high"] else "x"
        k = 1 if ax == "y" else 0
        v_hi, h_hi = float(r["high"][ax]), float(r["high"]["height"])
        v_lo, h_lo = float(r["low"][ax]), float(r["low"]["height"])
        slope = (h_lo - h_hi) / (v_lo - v_hi)
        return lambda p: h_hi + slope * (p[k] - v_hi)
    raise ValueError(f"roof kind {kind}")


def mono_height_between(drawing, wid, p):
    built, _ = compile_wings(drawing)
    return roof_height_fn(built[wid])(p)


# ------------------------------------------------------------------------------------------------ meshes
class Parts:
    """Polygons grouped by object and material. UVs are in metres: (along, up) on walls, (x, y) on flat things;
    the Blender side divides by each surface's tile."""

    def __init__(self):
        self.objs = {}

    def poly(self, obj, mat, pts, uv=None, smooth=False, uvkind="world", want=None, inside=None):
        """One polygon. `want`: the way its face should look (the points are turned round when it looks the other way);
        `inside`: a point inside the solid it bounds (it then looks away from that point)."""
        o = self.objs.setdefault(obj, {"polys": []})
        if len(pts) < 3:
            return
        if uv is None:
            uv = [(p[0], -p[1]) for p in pts] if uvkind == "world" else [(0, 0)] * len(pts)
        if want is not None or inside is not None:
            nrm = newell(pts)
            if inside is not None:
                c = [sum(p[i] for p in pts) / len(pts) for i in range(3)]
                want = [c[i] - inside[i] for i in range(3)]
            if sum(nrm[i] * want[i] for i in range(3)) < 0:
                pts, uv = list(pts)[::-1], list(uv)[::-1]
        o["polys"].append({"mat": mat, "pts": [tuple(map(float, p)) for p in pts], "uv": [tuple(map(float, u)) for u in uv],
                           "smooth": smooth})

    def quad(self, obj, mat, a, b, c, d, uv=None, **kw):  # noqa: D401
        self.poly(obj, mat, [a, b, c, d], uv, **kw)

    def box(self, obj, mat, centre, size, yaw=0.0, uvscale=1.0):
        """An axis box (plan frame), turned by yaw (radians, about z) round its centre; size (along, across, up)."""
        cx, cy, cz = centre
        sx, sy, sz = size[0] / 2, size[1] / 2, size[2] / 2
        c, s = math.cos(yaw), math.sin(yaw)

        def P(u, v, w):
            return (cx + u * c - v * s, cy + u * s + v * c, cz + w)
        V = [P(u, v, w) for w in (-sz, sz) for v in (-sy, sy) for u in (-sx, sx)]
        F = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
        for f in F:
            pts = [V[i] for i in f]
            self.poly(obj, mat, pts, _box_uv(pts), inside=centre)

    def oriented_box(self, obj, mat, p0, p1, w, h, up=(0, 0, 1)):
        """A beam from p0 to p1 (3D centre line), w wide and h deep."""
        d = [p1[i] - p0[i] for i in range(3)]
        L = math.sqrt(sum(x * x for x in d))
        ex = [x / L for x in d]
        side = _cross(up, ex)
        sl = math.sqrt(sum(x * x for x in side)) or 1.0
        side = [x / sl for x in side]
        upv = _cross(ex, side)
        V = []
        for t in (0.0, 1.0):
            for sy in (-1, 1):
                for sz in (-1, 1):
                    V.append(tuple(p0[i] + d[i] * t + side[i] * sy * w / 2 + upv[i] * sz * h / 2 for i in range(3)))
        F = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
        mid = [(p0[i] + p1[i]) / 2 for i in range(3)]
        for f in F:
            pts = [V[i] for i in f]
            self.poly(obj, mat, pts, _box_uv(pts), inside=mid)

    def triangles(self):
        return sum(len(p["pts"]) - 2 for o in self.objs.values() for p in o["polys"])

    def bounds(self, leave_out=()):
        lo, hi = [1e9] * 3, [-1e9] * 3
        for name, o in self.objs.items():
            if any(name == k or name.startswith(k + "_") for k in leave_out):
                continue
            for p in o["polys"]:
                for v in p["pts"]:
                    for i in range(3):
                        lo[i] = min(lo[i], v[i])
                        hi[i] = max(hi[i], v[i])
        return lo, hi

    def materials(self):
        return sorted({p["mat"] for o in self.objs.values() for p in o["polys"]})


def newell(pts):
    n = [0.0, 0.0, 0.0]
    for i in range(len(pts)):
        a, b = pts[i], pts[(i + 1) % len(pts)]
        n[0] += (a[1] - b[1]) * (a[2] + b[2])
        n[1] += (a[2] - b[2]) * (a[0] + b[0])
        n[2] += (a[0] - b[0]) * (a[1] + b[1])
    return n


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _box_uv(pts):
    """Metres on the face's own plane, by its dominant axis."""
    n = _cross([pts[1][i] - pts[0][i] for i in range(3)], [pts[2][i] - pts[0][i] for i in range(3)])
    ax = max(range(3), key=lambda i: abs(n[i]))
    if ax == 2:
        return [(p[0], -p[1]) for p in pts]
    if ax == 1:
        return [(p[0], p[2]) for p in pts]
    return [(p[1], p[2]) for p in pts]


# ------------------------------------------------------------------------------------------------ openings
OPENING_KINDS = ("glazed", "embrasure", "door", "garage", "slit", "band", "doorway")


def resolve_openings(drawing, built):
    """Every opening as {face, u0, u1 (outside), iu0, iu1 (inside), z0, z1, kind, ...}. `at` is metres along the face
    from its start, {"x": v} or {"y": v} (where that line crosses the face), "middle", or a segment number with
    "segments" for an arc face. "segments": "all" or a list repeats the opening on each segment, its width the
    segment's less `post` at each end."""
    out = []
    for o in drawing.get("openings", []):
        wing = built[o["wing"]]
        segs = o.get("segments")
        targets = []
        if segs is not None:
            fs = [f for f in wing["faces"] if f["name"] == o["face"]]
            if segs != "all":
                fs = [f for f in fs if f["seg"] in segs]
            for f in fs:
                targets.append((f, f["len"] / 2, f["len"] - 2 * float(o.get("post", 0.0))))
        else:
            f = find_face(wing, o["face"], o.get("seg"))
            at = o.get("at", "middle")
            if at == "middle":
                u = f["len"] / 2
            elif isinstance(at, dict):
                ax = "x" if "x" in at else "y"
                k = 0 if ax == "x" else 1
                if abs(f["b"][k] - f["a"][k]) < EPS:
                    raise ValueError(f"opening on {o['wing']} {o['face']}: the face does not cross {ax} = {at[ax]}")
                t = (float(at[ax]) - f["a"][k]) / (f["b"][k] - f["a"][k])
                u = t * f["len"]
            else:
                u = float(at)
            width = float(o.get("width", 1.0))
            if o.get("x_from") is not None:
                k = 0
                ua = (float(o["x_from"]) - f["a"][0]) / (f["b"][0] - f["a"][0]) * f["len"]
                ub = (float(o["x_to"]) - f["a"][0]) / (f["b"][0] - f["a"][0]) * f["len"]
                u, width = (ua + ub) / 2, abs(ub - ua)
            targets.append((f, u, width))
        for f, u, width in targets:
            kind = o.get("kind", "glazed")
            if kind not in OPENING_KINDS:
                raise ValueError(f"opening kind {kind}")
            sill = float(o.get("sill", 0.0))
            h = float(o.get("height", 1.0))
            top_max = None
            if o.get("under_roof"):
                rf = roof_height_fn(wing)
                pa = _add(f["a"], _mul(f["e"], u))
                top_max = rf(pa) - float(o["under_roof"])
                if sill + h > top_max:
                    sill = max(float(o.get("min_sill", 0.0)), top_max - h)
            splay = float(o.get("splay_in_m", 0.0)) if kind == "embrasure" else 0.0
            side = float(o.get("side_lights", 0.0))
            frame = float(o.get("frame", 0.06))
            full_w = width + 2 * (side + (frame if side else 0.0))
            rec = {"wing": o["wing"], "face": f, "face_name": f["name"], "seg": f["seg"], "kind": kind,
                   "u0": u - full_w / 2, "u1": u + full_w / 2, "u": u, "leaf_w": width,
                   "iu0": u - full_w / 2 - splay, "iu1": u + full_w / 2 + splay,
                   "z0": sill, "z1": sill + h, "splay": splay, "side_lights": side, "frame": frame,
                   "hers": bool(o.get("hers")), "seat": o.get("seat"), "room": o.get("room"),
                   "id": o.get("id"), "glass": o.get("glass", kind not in ("garage", "doorway")),
                   "leaf": o.get("leaf", "timber" if kind in ("door", "garage") else None),
                   "sill_moved": (top_max is not None and abs(sill - float(o.get("sill", 0.0))) > 1e-6)}
            if rec["u0"] < -1e-6 or rec["u1"] > f["len"] + 1e-6:
                raise ValueError(f"opening on {o['wing']} {f['name']} {f['seg'] or ''} does not fit its face "
                                 f"({rec['u0']:.2f}..{rec['u1']:.2f} of {f['len']:.2f})")
            out.append(rec)
    return out


# ------------------------------------------------------------------------------------------------ walls
def _face_walls(wing, face, spec):
    """The wall settings of one face: thickness, surface, plinth (height, batter), kerb, its kind."""
    w = spec.get("walls", {})
    fo = (w.get("faces") or {}).get(face["name"], {})
    if face["seg"] is not None:
        fo = {**fo, **((w.get("faces") or {}).get(f"{face['name']}#{face['seg']}", {}))}
    pl = {**(w.get("plinth") or {}), **(fo.get("plinth") or {})}
    return {"t": float(fo.get("thickness", w.get("thickness", 0.3))),
            "surface": fo.get("surface", (w.get("cladding") or {}).get("surface", "timber")),
            "inside": fo.get("inside", w.get("inside", "timber")),
            "plinth_h": float(pl.get("height", 0.0)), "batter": math.radians(float(pl.get("batter_deg", 0.0))),
            "plinth_surface": pl.get("surface", "fieldstone"), "kind": w.get("kind", "solid")}


def batter_at(z, plinth_h, batter):
    """How far a battered plinth stands out from its wall at height z: height x tan(batter) at the ground, none at its top."""
    return max(0.0, plinth_h - z) * math.tan(batter)


def build_wall(parts, wing, face, holes, prefix=""):
    """One face's wall: an outer skin (battered in its plinth), an inner skin, reveals round each hole, a cap."""
    spec = wing["spec"]
    ws = _face_walls(wing, face, spec)
    if ws["kind"] == "glass":
        return
    t, ph, bat = ws["t"], ws["plinth_h"], ws["batter"]
    poly = wing["poly"]
    i = face["i"]
    rf = roof_height_fn(wing)
    a, e, n, L = face["a"], face["e"], face["n"], face["len"]
    mit_a, mit_b = miter(poly, i), miter(poly, (i + 1) % len(poly))
    # the inner line's ends, as distances along the outer line
    ia = _add(a, _mul(mit_a, -t))
    ib = _add(face["b"], _mul(mit_b, -t))
    ui0, ui1 = _dot(_sub(ia, a), e), _dot(_sub(ib, a), e)

    def P_out(u, z):
        d = batter_at(z, ph, bat)
        if abs(u) < 1e-6:
            q = _add(a, _mul(mit_a, d))
        elif abs(u - L) < 1e-6:
            q = _add(face["b"], _mul(mit_b, d))
        else:
            q = _add(_add(a, _mul(e, u)), _mul(n, d))
        return (q[0], q[1], z)

    def P_in(u, z):
        q = _add(_add(a, _mul(e, u)), _mul(n, -t))
        return (q[0], q[1], z)

    def top_out(u):
        return rf(_add(a, _mul(e, u)))

    def top_in(u):
        return rf(_add(_add(a, _mul(e, u)), _mul(n, -t)))

    obj_w, obj_p = f"walls_{wing['id']}", f"plinth_{wing['id']}"
    wall_mat, in_mat, pl_mat = ws["surface"], ws["inside"], ws["plinth_surface"]
    if wall_mat == pl_mat:
        ph_zone = 99.0
    else:
        ph_zone = ph
    for s0, s1 in face["spans"]:
        hs = [h for h in holes if h["u1"] > s0 + 1e-6 and h["u0"] < s1 - 1e-6]
        for side in ("out", "in"):
            if side == "out":
                lo, hi = s0, s1
                rects = [(h["u0"], h["u1"], h["z0"], h["z1"]) for h in hs]
                P, top = P_out, top_out
            else:
                lo, hi = max(s0, ui0), min(s1, ui1)
                rects = [(max(h["iu0"], lo), min(h["iu1"], hi), h["z0"], h["z1"]) for h in hs]
                P, top = P_in, top_in
            if hi - lo < 1e-4:
                continue
            us = sorted({lo, hi} | {r[0] for r in rects if lo < r[0] < hi} | {r[1] for r in rects if lo < r[1] < hi})
            Z = sorted({0.0} | ({ph} if 0 < ph else set()) | {r[2] for r in rects} | {r[3] for r in rects})
            for c in range(len(us) - 1):
                u0, u1 = us[c], us[c + 1]
                t0, t1 = top(u0), top(u1)
                tmin = min(t0, t1)
                levels = [z for z in Z if z < tmin - 1e-4]
                if not levels or levels[0] > 1e-6:
                    levels = [0.0] + levels
                um = (u0 + u1) / 2
                for k in range(len(levels)):
                    za = levels[k]
                    if k + 1 < len(levels):
                        zb = levels[k + 1]
                        if any(r[0] - 1e-6 <= u0 and u1 <= r[1] + 1e-6 and r[2] - 1e-6 <= za and zb <= r[3] + 1e-6 for r in rects):
                            continue
                        pts = [P(u0, za), P(u1, za), P(u1, zb), P(u0, zb)]
                        uvs = [(face["perim"] + u0, za), (face["perim"] + u1, za), (face["perim"] + u1, zb), (face["perim"] + u0, zb)]
                    else:                                   # the top cell: up to the roof line on each side
                        left = [z for z in Z if za < z < t0 - 1e-4]
                        right = [z for z in Z if za < z < t1 - 1e-4]
                        if any(r[0] - 1e-6 <= u0 and u1 <= r[1] + 1e-6 and r[2] - 1e-6 <= za and r[3] >= tmin - 1e-4 for r in rects):
                            continue
                        pts = [P(u0, za), P(u1, za)] + [P(u1, z) for z in right] + [P(u1, t1), P(u0, t0)] + \
                              [P(u0, z) for z in reversed(left)]
                        uvs = [(face["perim"] + u0, za), (face["perim"] + u1, za)] + [(face["perim"] + u1, z) for z in right] + \
                              [(face["perim"] + u1, t1), (face["perim"] + u0, t0)] + [(face["perim"] + u0, z) for z in reversed(left)]
                        zb = tmin
                    if side == "out":
                        stone = zb <= ph_zone + 1e-6
                        parts.poly(obj_p if stone else obj_w, pl_mat if stone else wall_mat, pts, uvs, uvkind="wall", want=(n[0], n[1], 0))
                    else:
                        parts.poly(obj_w, in_mat, pts, uvs, uvkind="wall", want=(-n[0], -n[1], 0))
        # reveals: the sides of each hole, from the outer skin to the inner one
        for h in hs:
            u0o, u1o, u0i, u1i = h["u0"], h["u1"], max(h["iu0"], ui0), min(h["iu1"], ui1)
            z0, z1 = h["z0"], h["z1"]
            mat = pl_mat if z1 <= ph_zone + 1e-6 else wall_mat
            obj = obj_p if z1 <= ph_zone + 1e-6 else obj_w
            # left jamb, right jamb, head, sill
            parts.quad(obj, mat, P_out(u0o, z0), P_out(u0o, z1), P_in(u0i, z1), P_in(u0i, z0), [(0, z0), (0, z1), (t, z1), (t, z0)],
                       want=(e[0], e[1], 0))
            parts.quad(obj, mat, P_out(u1o, z1), P_out(u1o, z0), P_in(u1i, z0), P_in(u1i, z1), [(0, z1), (0, z0), (t, z0), (t, z1)],
                       want=(-e[0], -e[1], 0))
            parts.quad(obj, mat, P_out(u1o, z1), P_in(u1i, z1), P_in(u0i, z1), P_out(u0o, z1), [(u1o, 0), (u1i, t), (u0i, t), (u0o, 0)],
                       want=(0, 0, -1))
            if z0 > 1e-4:
                parts.quad(obj, mat, P_out(u0o, z0), P_in(u0i, z0), P_in(u1i, z0), P_out(u1o, z0), [(u0o, 0), (u0i, t), (u1i, t), (u1o, 0)],
                           want=(0, 0, 1))
        # the cap along the top, from the outer skin to the inner
        us = sorted({s0, s1} | {u for u in (ui0, ui1) if s0 < u < s1})
        for c in range(len(us) - 1):
            u0, u1 = us[c], us[c + 1]
            i0, i1 = min(max(u0, ui0), ui1), min(max(u1, ui0), ui1)
            parts.quad(obj_w, wall_mat, P_out(u0, top_out(u0)), P_in(i0, top_in(i0)), P_in(i1, top_in(i1)), P_out(u1, top_out(u1)),
                       want=(0, 0, 1))


def build_glass_wall(parts, wing, face, holes, drawing):
    """A wall of glass: a stone kerb, steel posts at even centres, glass between, a steel head."""
    w = wing["spec"]["walls"]
    kerb = float(w.get("kerb", 0.3))
    centres = float(w.get("posts_m", 1.3))
    post = float(w.get("post_m", 0.1))
    rf = roof_height_fn(wing)
    a, e, n = face["a"], face["e"], face["n"]
    for s0, s1 in face["spans"]:
        L = s1 - s0
        if L < 0.05:
            continue
        pa, pb = _add(a, _mul(e, s0)), _add(a, _mul(e, s1))
        H = rf(pa)
        mid = _mul(_add(pa, pb), 0.5)
        yaw = math.atan2(e[1], e[0])
        x = s0
        for h in sorted([h for h in holes if h["z0"] < kerb and s0 - 1e-6 <= h["u0"] and h["u1"] <= s1 + 1e-6], key=lambda h: h["u0"]) + [None]:
            xe = h["u0"] if h is not None else s1
            if xe - x > 1e-3:
                kc = _add(_add(a, _mul(e, (x + xe) / 2)), _mul(n, -0.15))
                parts.box(f"walls_{wing['id']}", w.get("kerb_surface", "fieldstone"), (kc[0], kc[1], kerb / 2), (xe - x, 0.3, kerb), yaw)
            if h is not None:
                x = h["u1"]
        hc = _add(mid, _mul(n, -0.05))
        parts.box("frames", "steel", (hc[0], hc[1], H - 0.075), (L, post, 0.15), yaw)
        k = max(1, int(round(L / centres)))
        for j in range(k + 1):
            pc = _add(_add(pa, _mul(e, L * j / k)), _mul(n, -0.05))
            parts.box("frames", "steel", (pc[0], pc[1], (kerb + H - 0.15) / 2), (post, post, H - 0.15 - kerb), yaw)
        # glass in pieces round any opening
        cuts = sorted([(h["u0"], h["u1"], h) for h in holes if s0 - 1e-6 <= h["u0"] and h["u1"] <= s1 + 1e-6])
        x = s0
        for u0, u1, h in cuts + [(s1, s1, None)]:
            if u0 - x > 1e-3:
                _pane(parts, a, e, n, -0.05, x, u0, kerb, H - 0.15)
            if h is not None:
                if h["z1"] < H - 0.15 - 1e-3:
                    _pane(parts, a, e, n, -0.05, u0, u1, h["z1"], H - 0.15)
            x = max(x, u1)


def _pane(parts, a, e, n, off, u0, u1, z0, z1, obj="glass"):
    p0 = _add(_add(a, _mul(e, u0)), _mul(n, off))
    p1 = _add(_add(a, _mul(e, u1)), _mul(n, off))
    parts.quad(obj, "glass", (p0[0], p0[1], z0), (p1[0], p1[1], z0), (p1[0], p1[1], z1), (p0[0], p0[1], z1),
               [(u0, z0), (u1, z0), (u1, z1), (u0, z1)])


def build_opening_fill(parts, wing, h, report):
    """What fills an opening: glass set back with a steel frame round it, a door leaf, a garage door, side lights,
    a window seat; and the opening's line in the report."""
    f = h["face"]
    a, e, n = f["a"], f["e"], f["n"]
    ws = _face_walls(wing, f, wing["spec"])
    t = ws["t"] if ws["kind"] != "glass" else 0.1
    fr = h["frame"]
    back = -0.06 if ws["kind"] != "glass" else -0.05
    if h["kind"] == "embrasure":
        back = -0.1
    yaw = math.atan2(e[1], e[0])
    z0, z1 = h["z0"], h["z1"]
    um = (h["u0"] + h["u1"]) / 2
    mid = _add(a, _mul(e, um))
    rec = {"kind": h["kind"], "wing": h["wing"], "face": h["face_name"], "seg": h["seg"], "id": h["id"],
           "x": round(mid[0], 3), "y": round(mid[1], 3), "sill": round(z0, 3), "height": round(z1 - z0, 3),
           "width": round(h["u1"] - h["u0"], 3), "out": [round(n[0], 4), round(n[1], 4)], "hers": h["hers"],
           "sill_moved": h["sill_moved"]}
    if h["kind"] in ("door", "garage"):
        report["doors"].append(rec)
    elif h["kind"] == "doorway":
        report["doorways"].append(rec)
    else:
        report["windows"].append(rec)
    if h["kind"] == "doorway":
        return

    def fbox(u0, u1, zz0, zz1, off, depth=fr):
        c = _add(_add(a, _mul(e, (u0 + u1) / 2)), _mul(n, off))
        parts.box("frames", "steel", (c[0], c[1], (zz0 + zz1) / 2), (u1 - u0, depth, zz1 - zz0), yaw)

    u0, u1 = h["u0"], h["u1"]
    if ws["kind"] != "glass":
        fbox(u0, u0 + fr, z0, z1, back)
        fbox(u1 - fr, u1, z0, z1, back)
        fbox(u0, u1, z1 - fr, z1, back)
        if z0 > 1e-4:
            fbox(u0, u1, z0, z0 + fr, back)
    else:
        fbox(u0, u0 + fr, z0, z1, back, 0.1)
        fbox(u1 - fr, u1, z0, z1, back, 0.1)
        fbox(u0, u1, z1 - fr, z1, back, 0.1)
    gi0, gi1, gz0, gz1 = u0 + fr, u1 - fr, z0 + (fr if z0 > 1e-4 else 0), z1 - fr
    if h["kind"] in ("door", "garage"):
        lw = h["leaf_w"]
        lu0, lu1 = um - lw / 2, um + lw / 2
        c = _add(_add(a, _mul(e, um)), _mul(n, back - 0.02))
        leaf_mat = h["leaf"] or "timber"
        parts.box("doors", leaf_mat, (c[0], c[1], (z0 + z1 - fr) / 2), (lw, 0.05, z1 - fr - z0), yaw)
        # bronze door furniture
        hc = _add(_add(a, _mul(e, lu1 - 0.12)), _mul(n, back + 0.02))
        if h["kind"] == "door":
            parts.box("doors", "bronze", (hc[0], hc[1], z0 + 1.0), (0.04, 0.05, 0.3), yaw)
        if h["side_lights"]:
            fbox(lu0 - fr, lu0, z0, z1, back)
            fbox(lu1, lu1 + fr, z0, z1, back)
            _pane(parts, a, e, n, back, gi0, lu0 - fr, gz0, gz1)
            _pane(parts, a, e, n, back, lu1 + fr, gi1, gz0, gz1)
        return
    if h["glass"]:
        _pane(parts, a, e, n, back, gi0, gi1, gz0, gz1)
    if h.get("seat"):
        s = h["seat"]
        depth, high = float(s.get("depth", 0.5)), float(s.get("height", 0.45))
        floor = float(s.get("floor", 0.0))
        c = _add(_add(a, _mul(e, um)), _mul(n, -t - depth / 2))
        parts.box("seats", s.get("surface", "timber"), (c[0], c[1], floor + high / 2), (u1 - u0, depth, high), yaw)


def build_sills(parts, wing, h, detail):
    """A slate sill under each window outside, and on embrasures."""
    if h["kind"] in ("door", "garage", "doorway") or h["z0"] < 0.2 or not detail.get("sills", True):
        return
    f = h["face"]
    ws = _face_walls(wing, f, wing["spec"])
    if ws["kind"] == "glass":
        return
    a, e, n = f["a"], f["e"], f["n"]
    yaw = math.atan2(e[1], e[0])
    proud = batter_at(h["z0"], ws["plinth_h"], ws["batter"]) + 0.04
    c = _add(_add(a, _mul(e, (h["u0"] + h["u1"]) / 2)), _mul(n, proud / 2 - 0.02))
    parts.box("sills", detail.get("sill_surface", "floor_stone"), (c[0], c[1], h["z0"] - 0.025),
              (h["u1"] - h["u0"] + 0.1, proud + 0.04, 0.05), yaw)


def build_caps(parts, wing, detail):
    """A slate cap stone along the top of each battered plinth."""
    if not detail.get("cap_stones", True):
        return
    spec = wing["spec"]
    for f in wing["faces"]:
        ws = _face_walls(wing, f, spec)
        if ws["kind"] == "glass" or ws["plinth_h"] <= 0 or ws["batter"] <= 0 or ws["surface"] == ws["plinth_surface"]:
            continue
        a, e, n = f["a"], f["e"], f["n"]
        yaw = math.atan2(e[1], e[0])
        for s0, s1 in f["spans"]:
            c = _add(_add(a, _mul(e, (s0 + s1) / 2)), _mul(n, 0.02))
            parts.box("sills", detail.get("sill_surface", "floor_stone"), (c[0], c[1], ws["plinth_h"] + 0.02),
                      (s1 - s0, 0.08, 0.04), yaw)


# ------------------------------------------------------------------------------------------------ roofs, floors
def build_roof(parts, wing, atlas_slot):
    """The roof as a slab: its top (laid with the surface, UVs in its atlas slot), its edge and its underside."""
    spec = wing["spec"]
    r = spec["roof"]
    kind = r.get("kind", "flat")
    rf = roof_height_fn(wing)
    th = float(r.get("thickness", 0.22))
    obj = f"roof_{wing['id']}"
    edge = r.get("edge", "bronze")
    under = r.get("under", "timber")
    if kind == "glass":
        H = float(r["height"])
        poly = offset_polygon(wing["poly"], -0.05)
        parts.poly("glass", "glass", [(p[0], p[1], H) for p in poly], [(p[0], -p[1]) for p in poly])
        xs = [p[0] for p in poly]
        bars = float(r.get("bars_m", 1.3))
        x = min(xs) + bars
        while x < max(xs) - 0.2:
            seg = clip_half(clip_half(poly, "x", x + 0.04), "x", x - 0.04, keep_below=False)
            if len(seg) >= 3:
                ys = [p[1] for p in seg]
                parts.box("frames", "steel", (x, (min(ys) + max(ys)) / 2, H + 0.04), (0.06, max(ys) - min(ys), 0.08))
            x += bars
        for i in range(len(poly)):
            p0, p1 = poly[i], poly[(i + 1) % len(poly)]
            parts.oriented_box("frames", "steel", (p0[0], p0[1], H), (p1[0], p1[1], H), 0.1, 0.12)
        return None
    if "arc" in spec["shape"]:
        a = spec["shape"]["arc"]
        oin = float(r.get("overhang_inner", r.get("overhang", 0.3)))
        oout = float(r.get("overhang_outer", r.get("overhang", 0.3)))
        oend = float(r.get("overhang_ends", oout))
        n = int(r.get("segments", a["segments"]))               # a roof may be laid in more facets than its walls
        rin, rout = a["r_in"] - oin, a["r_out"] + oout
        dmid = math.degrees(oend / ((a["r_in"] + a["r_out"]) / 2))
        sgn = 1 if a["to_deg"] > a["from_deg"] else -1
        a0, a1 = a["from_deg"] - sgn * dmid, a["to_deg"] + sgn * dmid
        P_in = arc_points(a["centre"], rin, a0, a1, n)
        P_ou = arc_points(a["centre"], rout, a0, a1, n)
        lo_f, hi_f = r["low"].get("face"), r["high"].get("face")
        # UVs in the atlas slot: u along the arc (mid radius), v from the high edge (0) to the low edge (1)
        u0, v0, u1, v1 = atlas_slot["region"]
        rmid = (rin + rout) / 2
        Larc = abs(math.radians(a1 - a0)) * rmid
        slope = math.hypot(rout - rin, rf(P_ou[0]) - rf(P_in[0]))
        high_outer = hi_f == "outer"
        for k in range(n):
            T = [(P_in[k], rf(P_in[k])), (P_in[k + 1], rf(P_in[k + 1])), (P_ou[k + 1], rf(P_ou[k + 1])), (P_ou[k], rf(P_ou[k]))]
            top = [(p[0], p[1], z + th) for p, z in T]
            bot = [(p[0], p[1], z) for p, z in T]
            fu = [k / n, (k + 1) / n, (k + 1) / n, k / n]
            fv = [1, 1, 0, 0] if high_outer else [0, 0, 1, 1]
            uv = [(u0 + (u1 - u0) * fu[i], v0 + (v1 - v0) * fv[i]) for i in range(4)]
            parts.poly(obj, "solar", top, uv, want=(0, 0, 1))
            parts.poly(obj, under, bot, want=(0, 0, -1))
        cen = a["centre"]
        for k in range(n):                                  # the two long edges
            for P in (P_in, P_ou):
                pa, pb = P[k], P[k + 1]
                q = [(pa[0], pa[1], rf(pa)), (pb[0], pb[1], rf(pb)), (pb[0], pb[1], rf(pb) + th), (pa[0], pa[1], rf(pa) + th)]
                m = ((pa[0] + pb[0]) / 2 - cen[0], (pa[1] + pb[1]) / 2 - cen[1])
                parts.poly(obj, edge, q, want=(m[0], m[1], 0) if P is P_ou else (-m[0], -m[1], 0))
        for k in (0, n):
            pa, pb = P_in[k], P_ou[k]
            q = [(pa[0], pa[1], rf(pa)), (pb[0], pb[1], rf(pb)), (pb[0], pb[1], rf(pb) + th), (pa[0], pa[1], rf(pa) + th)]
            nb = P_in[1] if k == 0 else P_in[n - 1]
            parts.poly(obj, edge, q, want=(pa[0] - nb[0], pa[1] - nb[1], 0))
        atlas_slot.update({"sweep": ["arc", a["centre"][0], a["centre"][1], rmid, a0, a1],
                           "length_m": Larc, "slope_m": slope, "u_axis": "along the arc", "panels_along": Larc / 1.0,
                           "panels_down": slope / 1.65})
        gut = []
        for k in range(n + 1):
            gut.append((P_in[k][0], P_in[k][1], rf(P_in[k]) - 0.02))
        return {"gutter": gut}
    ov = float(r.get("overhang", 0.3))
    poly = offset_polygon(wing["poly"], ov)
    top = [(p[0], p[1], rf(p) + th) for p in poly]
    bot = [(p[0], p[1], rf(p)) for p in poly]
    if kind == "flat":
        parts.poly(obj, r.get("surface", "floor_stone"), top, want=(0, 0, 1))
        parts.poly(obj, under, bot, want=(0, 0, -1))
        for i in range(len(poly)):
            pa, pb = poly[i], poly[(i + 1) % len(poly)]
            q = [(pa[0], pa[1], rf(pa)), (pb[0], pb[1], rf(pb)), (pb[0], pb[1], rf(pb) + th), (pa[0], pa[1], rf(pa) + th)]
            on = outward_normal(poly, i)
            parts.poly(obj, edge, q, want=(on[0], on[1], 0))
        return None
    u0, v0, u1, v1 = atlas_slot["region"]
    hi = r["high"]
    ax = "y" if "y" in hi else "x"
    k = 1 if ax == "y" else 0
    across = 0 if k == 1 else 1
    vmin, vmax = min(p[k] for p in poly), max(p[k] for p in poly)
    amin, amax = min(p[across] for p in poly), max(p[across] for p in poly)
    hi_at_min = abs(float(hi[ax]) - vmin) < abs(float(hi[ax]) - vmax)
    if r.get("ridge"):                              # BUILD 128: two mono roofs meeting at a ridge: no overhang past the high line
        poly = clip_half(poly, ax, float(hi[ax]), keep_below=not hi_at_min)
        top = [(p[0], p[1], rf(p) + th) for p in poly]
        bot = [(p[0], p[1], rf(p)) for p in poly]
        vmin, vmax = min(p[k] for p in poly), max(p[k] for p in poly)
    roof_mat = r.get("surface", "solar")
    if roof_mat != "solar":
        parts.poly(obj, roof_mat, top, want=(0, 0, 1))      # a plain roof surface (BUILD 128); the solar atlas is not used
        parts.poly(obj, under, bot, want=(0, 0, -1))
        for i in range(len(poly)):
            pa, pb = poly[i], poly[(i + 1) % len(poly)]
            q = [(pa[0], pa[1], rf(pa)), (pb[0], pb[1], rf(pb)), (pb[0], pb[1], rf(pb) + th), (pa[0], pa[1], rf(pa) + th)]
            on = outward_normal(poly, i)
            parts.poly(obj, edge, q, want=(on[0], on[1], 0))
        return None
    uv = []
    for p in poly:
        fu = (p[across] - amin) / (amax - amin)
        fv = (p[k] - vmin) / (vmax - vmin)
        if not hi_at_min:
            fv = 1 - fv
        uv.append((u0 + (u1 - u0) * fu, v0 + (v1 - v0) * fv))
    parts.poly(obj, "solar", top, uv, want=(0, 0, 1))
    parts.poly(obj, under, bot, want=(0, 0, -1))
    for i in range(len(poly)):
        pa, pb = poly[i], poly[(i + 1) % len(poly)]
        q = [(pa[0], pa[1], rf(pa)), (pb[0], pb[1], rf(pb)), (pb[0], pb[1], rf(pb) + th), (pa[0], pa[1], rf(pa) + th)]
        on = outward_normal(poly, i)
        parts.poly(obj, edge, q, want=(on[0], on[1], 0))
    slope_len = (vmax - vmin) * math.sqrt(1.0 + _roof_slope(r, ax) ** 2)
    atlas_slot.update({"sweep": ["lin", ax, vmin if hi_at_min else vmax, vmax if hi_at_min else vmin],
                       "length_m": slope_len, "slope_m": slope_len, "across_m": amax - amin, "u_axis": "across",
                       "panels_along": (amax - amin) / 1.0, "panels_down": slope_len / 1.65})
    return None


def _roof_slope(r, ax):
    return (float(r["low"]["height"]) - float(r["high"]["height"])) / (float(r["low"][ax]) - float(r["high"][ax]))


def build_floors(parts, wing):
    spec = wing["spec"]
    t = float((spec.get("walls") or {}).get("thickness", 0.3))
    inner = offset_polygon(wing["poly"], -t + 0.01)
    for n, fl in enumerate(spec.get("floors", []), start=1):
        poly = inner
        if fl.get("from") is not None or fl.get("to") is not None:
            ax = fl.get("axis", "y")
            if fl.get("from") is not None:
                poly = clip_half(poly, ax, float(fl["from"]), keep_below=False)
            if fl.get("to") is not None:
                poly = clip_half(poly, ax, float(fl["to"]), keep_below=True)
        z = float(fl["z"])
        th = float(fl.get("thickness", z if z < 0.5 else 0.2))
        obj = f"floor_{wing['id']}_{n}"
        mat = fl.get("surface", "floor_stone")
        parts.poly(obj, mat, [(p[0], p[1], z) for p in poly], want=(0, 0, 1))
        parts.poly(obj, mat, [(p[0], p[1], z - th) for p in poly], want=(0, 0, -1))
        for i in range(len(poly)):
            pa, pb = poly[i], poly[(i + 1) % len(poly)]
            q = [(pa[0], pa[1], z - th), (pb[0], pb[1], z - th), (pb[0], pb[1], z), (pa[0], pa[1], z)]
            on = outward_normal(poly, i)
            parts.poly(obj, mat, q, want=(on[0], on[1], 0))


# ------------------------------------------------------------------------------------------------ the tower
def build_tower(parts, tw, report):
    """A round drum (battered: wider at the ground), slits climbing round it, a dome with a shutter slot, a mast."""
    cx, cy = tw["centre"]
    R, H = float(tw["radius"]), float(tw["height"])
    bat = math.radians(float(tw.get("batter_deg", 0.0)))
    wall = float(tw.get("wall", 0.4))
    nseg = int(tw.get("segments", 32))
    mat = tw.get("surface", "fieldstone")
    r_at = lambda z: R + (H - z) * math.tan(bat)               # noqa: E731
    slits = []
    n_sl = int(tw.get("slits", 0))
    a_first = float(tw.get("first_slit_deg", 45.0))
    sw, sh = tw.get("slit_size", [0.3, 1.0])
    for k in range(n_sl):
        ang = (a_first + 90.0 * k) % 360.0
        z0 = 1.2 + (H - 2.6) * k / max(1, n_sl - 1)
        seg = int(round(ang / (360.0 / nseg))) % nseg
        slits.append((seg, z0, z0 + sh, ang))
    Z = sorted({0.0, H} | {s[1] for s in slits} | {s[2] for s in slits})

    def P(seg, z, inner=False):
        a = math.radians(360.0 * seg / nseg)
        r = r_at(z) - (wall if inner else 0.0)
        return (cx + r * math.cos(a), cy + r * math.sin(a), z)
    for s in range(nseg):
        for k in range(len(Z) - 1):
            z0, z1 = Z[k], Z[k + 1]
            if any(sl[0] == s and sl[1] - 1e-6 <= z0 and z1 <= sl[2] + 1e-6 for sl in slits):
                continue
            arc0, arc1 = 2 * math.pi * R * s / nseg, 2 * math.pi * R * (s + 1) / nseg
            axis = (cx, cy, (z0 + z1) / 2)
            parts.poly("tower", mat, [P(s, z0), P(s + 1, z0), P(s + 1, z1), P(s, z1)], [(arc0, z0), (arc1, z0), (arc1, z1), (arc0, z1)],
                       smooth=True, inside=axis)
            pi = [P(s, z1, True), P(s + 1, z1, True), P(s + 1, z0, True), P(s, z0, True)]
            ci = [sum(q[i] for q in pi) / 4 for i in range(3)]
            parts.poly("tower", "timber", pi, [(arc0, z1), (arc1, z1), (arc1, z0), (arc0, z0)], smooth=True,
                       want=(cx - ci[0], cy - ci[1], 0))
        parts.poly("tower", mat, [P(s, H), P(s + 1, H), P(s + 1, H, True), P(s, H, True)], want=(0, 0, 1))
    for seg, z0, z1, ang in slits:
        zm = (z0 + z1) / 2
        side_pt = lambda sg: (cx + (r_at(zm) - wall / 2) * math.cos(math.radians(360.0 * sg / nseg)),       # noqa: E731
                              cy + (r_at(zm) - wall / 2) * math.sin(math.radians(360.0 * sg / nseg)), zm)
        parts.poly("tower", mat, [P(seg, z0), P(seg, z1), P(seg, z1, True), P(seg, z0, True)], inside=side_pt(seg - 0.5))
        parts.poly("tower", mat, [P(seg + 1, z1), P(seg + 1, z0), P(seg + 1, z0, True), P(seg + 1, z1, True)], inside=side_pt(seg + 1.5))
        parts.poly("tower", mat, [P(seg + 1, z1), P(seg, z1), P(seg, z1, True), P(seg + 1, z1, True)], want=(0, 0, -1))
        parts.poly("tower", mat, [P(seg, z0), P(seg + 1, z0), P(seg + 1, z0, True), P(seg, z0, True)], want=(0, 0, 1))
        # glass a little inside, and the report's line
        g = [P(seg, z0), P(seg + 1, z0), P(seg + 1, z1), P(seg, z1)]
        gi = [(cx + (p[0] - cx) * (1 - 0.12 / R), cy + (p[1] - cy) * (1 - 0.12 / R), p[2]) for p in g]
        parts.poly("glass", "glass", gi)
        mx = (g[0][0] + g[1][0]) / 2
        my = (g[0][1] + g[1][1]) / 2
        report["windows"].append({"kind": "slit", "wing": "tower", "face": f"{ang:.0f} deg", "x": round(mx, 3), "y": round(my, 3),
                                  "sill": round(z0, 3), "height": round(z1 - z0, 3), "width": round(2 * math.pi * R / nseg, 3)})
    # the dome: a half sphere on the drum, a slot from rim to crown
    cap = tw.get("cap", "dome")
    top = H
    HB = H + float(tw.get("lantern_m", 0.0))                   # the dome's foot: on the drum, or on a lantern above it
    RD = R + float(tw.get("dome_over", 0.0))
    if cap == "dome":
        dn = int(tw.get("dome_segments", 40))
        rings = int(tw.get("dome_rings", 12))
        dmat = tw.get("cap_surface", "bronze")
        slot_w = float(tw.get("slot_m", 0.5))
        slot_deg = float(tw.get("slot_deg", 45.0))
        half = math.degrees(slot_w / RD) / 2
        th = 0.06

        def D(s, k, inner=False):
            a = math.radians(360.0 * s / dn)
            e = math.radians(90.0 * k / rings)
            r = RD - (th if inner else 0.0)
            return (cx + r * math.cos(e) * math.cos(a), cy + r * math.cos(e) * math.sin(a), HB + r * math.sin(e))

        def in_slot(s):
            mid = (360.0 * (s + 0.5) / dn - slot_deg + 180.0) % 360.0 - 180.0
            return abs(mid) < half
        for s in range(dn):
            if in_slot(s):
                continue
            for k in range(rings):
                dc = (cx, cy, HB)
                if k == rings - 1:
                    po_, pi_ = [D(s, k), D(s + 1, k), D(s, k + 1)], [D(s, k + 1, True), D(s + 1, k, True), D(s, k, True)]
                else:
                    po_ = [D(s, k), D(s + 1, k), D(s + 1, k + 1), D(s, k + 1)]
                    pi_ = [D(s, k + 1, True), D(s + 1, k + 1, True), D(s + 1, k, True), D(s, k, True)]
                parts.poly("dome", dmat, po_, smooth=True, inside=dc)
                ci = [sum(q[i] for q in pi_) / len(pi_) for i in range(3)]
                parts.poly("dome", dmat, pi_, smooth=True, want=tuple(dc[i] - ci[i] for i in range(3)))
            parts.poly("dome", dmat, [D(s, 0, True), D(s + 1, 0, True), D(s + 1, 0), D(s, 0)], want=(0, 0, -1))
            for nb in (s - 1, s + 1):
                if in_slot(nb % dn):
                    edge = s if nb == s - 1 else s + 1
                    for k in range(rings - 1):
                        mid_s = D(s + 0.5, k + 0.5)
                        mid_i = D(s + 0.5, k + 0.5, True)
                        parts.poly("dome", dmat, [D(edge, k), D(edge, k + 1), D(edge, k + 1, True), D(edge, k, True)],
                                   inside=tuple((mid_s[i] + mid_i[i]) / 2 for i in range(3)))
        top = HB + RD
        report["dome_slot"] = {"facing_deg": slot_deg, "width_m": round(2 * math.radians(half) * R, 3)}
    elif cap == "flat":
        pass
    if tw.get("mast_m"):
        mz = float(tw["mast_m"])
        r = float(tw.get("mast_thick", 0.04)) / 2
        for s in range(8):
            a0, a1 = 2 * math.pi * s / 8, 2 * math.pi * (s + 1) / 8
            p0 = (cx + r * math.cos(a0), cy + r * math.sin(a0))
            p1 = (cx + r * math.cos(a1), cy + r * math.sin(a1))
            parts.poly("mast", "steel", [(p0[0], p0[1], top - 0.3), (p1[0], p1[1], top - 0.3), (p1[0], p1[1], mz), (p0[0], p0[1], mz)], smooth=True,
                       inside=(cx, cy, (top + mz) / 2))
    report["tower"] = {"centre": [cx, cy], "radius_top": R, "radius_ground": round(r_at(0.0), 3), "drum_top": H, "dome_top": top,
                       "mast_top": tw.get("mast_m")}


# ------------------------------------------------------------------------------------------------ porches
def build_porch(parts, wing, po, report):
    """A deck along a face (for an arc: the whole inner side), a post at each segment boundary, and an open pergola."""
    spec = wing["spec"]
    a = spec["shape"].get("arc")
    if a is None:
        raise ValueError("porches are built on an arc wing's inner face (the only kind this drawing needs)")
    n = int(a["segments"])
    c = a["centre"]
    r_wall = a["r_in"]
    depth = float(po["depth"])
    deck_z = float(po.get("deck_z", 0.3))
    r_deck = r_wall - depth
    r_post = float(po.get("post_r", r_deck - 0.15))
    post = float(po.get("post_m", 0.15))
    hi, lo = float(po.get("high", 3.0)), float(po.get("low", 2.7))
    deck = po.get("surface", "deck_timber")
    W = arc_points(c, r_wall, a["from_deg"], a["to_deg"], n)
    Dk = arc_points(c, r_deck, a["from_deg"], a["to_deg"], n)
    Pp = arc_points(c, r_post, a["from_deg"], a["to_deg"], n)
    obj = f"porch_{wing['id']}"
    for k in range(n):
        q = [W[k], W[k + 1], Dk[k + 1], Dk[k]]
        parts.poly(obj, deck, [(p[0], p[1], deck_z) for p in q], want=(0, 0, 1))
        m = ((Dk[k][0] + Dk[k + 1][0]) / 2, (Dk[k][1] + Dk[k + 1][1]) / 2)
        parts.poly(obj, deck, [(Dk[k][0], Dk[k][1], 0.0), (Dk[k + 1][0], Dk[k + 1][1], 0.0), (Dk[k + 1][0], Dk[k + 1][1], deck_z),
                               (Dk[k][0], Dk[k][1], deck_z)], want=(c[0] - m[0], c[1] - m[1], 0))
    for k in (0, n):                                         # the deck's two ends
        p, q = W[k], Dk[k]
        quad = [(p[0], p[1], 0.0), (q[0], q[1], 0.0), (q[0], q[1], deck_z), (p[0], p[1], deck_z)]
        nb = W[1] if k == 0 else W[n - 1]
        parts.poly(obj, deck, quad, want=(p[0] - nb[0], p[1] - nb[1], 0))
    if po.get("step"):                                       # one step down to the grass, all along
        st = float(po["step"])
        S = arc_points(c, r_deck - st, a["from_deg"], a["to_deg"], n)
        for k in range(n):
            parts.poly(obj, deck, [(Dk[k][0], Dk[k][1], deck_z / 2), (Dk[k + 1][0], Dk[k + 1][1], deck_z / 2),
                                   (S[k + 1][0], S[k + 1][1], deck_z / 2), (S[k][0], S[k][1], deck_z / 2)], want=(0, 0, 1))
            m = ((S[k][0] + S[k + 1][0]) / 2, (S[k][1] + S[k + 1][1]) / 2)
            parts.poly(obj, deck, [(S[k][0], S[k][1], 0.0), (S[k + 1][0], S[k + 1][1], 0.0), (S[k + 1][0], S[k + 1][1], deck_z / 2),
                                   (S[k][0], S[k][1], deck_z / 2)], want=(c[0] - m[0], c[1] - m[1], 0))
        report["porch_step_r"] = r_deck - st
    posts = []
    for k in range(n + 1):
        p = Pp[k]
        yaw = math.atan2(p[1] - c[1], p[0] - c[0])
        parts.box(obj, "timber", (p[0], p[1], (lo - 0.15) / 2), (post, post, lo - 0.15), yaw)
        posts.append([round(p[0], 3), round(p[1], 3)])
    for k in range(n):                                       # the beam on the posts
        parts.oriented_box(obj, "timber", (Pp[k][0], Pp[k][1], lo - 0.075), (Pp[k + 1][0], Pp[k + 1][1], lo - 0.075), 0.12, 0.15)
    if po.get("roof", "pergola") == "pergola":
        pg = po.get("pergola", {})
        tw, td, cen = float(pg.get("w", 0.05)), float(pg.get("d", 0.15)), float(pg.get("centres", 0.4))
        out = float(pg.get("beyond_posts", 0.25))
        sweep = abs(math.radians(a["to_deg"] - a["from_deg"]))
        m = max(2, int(round(sweep * r_wall / cen)))
        for j in range(m + 1):
            ang = math.radians(a["from_deg"] + (a["to_deg"] - a["from_deg"]) * j / m)
            ux, uy = math.cos(ang), math.sin(ang)
            r0, r1 = r_wall - 0.02, r_post - out
            zt = lambda rr: lo + (hi - lo) * (rr - r_post) / (r_wall - r_post)      # noqa: E731
            parts.oriented_box(obj, "timber", (c[0] + r0 * ux, c[1] + r0 * uy, zt(r0) - td / 2),
                               (c[0] + r1 * ux, c[1] + r1 * uy, zt(r1) - td / 2), tw, td)
    report["porch"] = {"wing": wing["id"], "deck_z": deck_z, "deck_edge_r": r_deck, "posts": posts,
                       "deck_edge": {str(k + 1): [round((Dk[k][0] + Dk[k + 1][0]) / 2, 3), round((Dk[k][1] + Dk[k + 1][1]) / 2, 3)]
                                     for k in range(n)}}
    return W, Dk


def build_gutter(parts, pts, r=0.06):
    for k in range(len(pts) - 1):
        parts.oriented_box("gutters", "bronze", pts[k], pts[k + 1], r * 2, r * 1.4)
    for p in (pts[0], pts[-1]):
        parts.oriented_box("gutters", "bronze", (p[0], p[1], p[2]), (p[0], p[1], 0.05), 0.08, 0.08, up=(1, 0, 0))


# ------------------------------------------------------------------------------------------------ rooms
def rooms(drawing, built):
    out = []
    for rm in drawing.get("rooms", []):
        w = built[rm["wing"]]
        spec = w["spec"]
        t = float((spec.get("walls") or {}).get("thickness", 0.3))
        if "segments" in rm and "arc" in spec["shape"]:
            a = spec["shape"]["arc"]
            n = int(a["segments"])
            s0, s1 = min(rm["segments"]), max(rm["segments"])
            f0 = a["from_deg"] + (a["to_deg"] - a["from_deg"]) * (s0 - 1) / n
            f1 = a["from_deg"] + (a["to_deg"] - a["from_deg"]) * s1 / n
            k = s1 - s0 + 1
            poly = arc_points(a["centre"], a["r_out"] - t, f0, f1, k) + arc_points(a["centre"], a["r_in"] + t, f0, f1, k)[::-1]
        elif "poly" in rm:
            poly = [tuple(p) for p in rm["poly"]]
        else:
            poly = offset_polygon(w["poly"], -t)
            for ax, lo, hi in ((rm.get("axis", "y"), rm.get("from"), rm.get("to")),):
                if lo is not None:
                    poly = clip_half(poly, ax, float(lo), keep_below=False)
                if hi is not None:
                    poly = clip_half(poly, ax, float(hi), keep_below=True)
        out.append({"name": rm["name"], "wing": rm["wing"], "floor": rm.get("floor", 0),
                    "poly": [[round(p[0], 3), round(p[1], 3)] for p in poly], "area_m2": round(area(poly), 2),
                    **({"note": rm["note"]} if rm.get("note") else {})})
    return out


# ------------------------------------------------------------------------------------------------ the whole house
def atlas_layout(drawing):
    """Each solar roof gets its own slot of the one picture: a column each, as wide as its share of the roofs' area."""
    roofs = [w for w in drawing["wings"] if (w.get("roof") or {}).get("surface") == "solar"]
    slots = {}
    if not roofs:
        return slots
    k = len(roofs)
    for i, w in enumerate(roofs):
        slots[w["id"]] = {"region": [i / k, 0.0, (i + 1) / k, 1.0]}
    return slots


def build(drawing):
    """The parts and the report for a drawing. The parts are in the drawing's frame (x east, y south, z up)."""
    built, order = compile_wings(drawing)
    parts = Parts()
    detail = drawing.get("detail", {})
    report = {"id": drawing.get("id", "house"), "frame": "drawing: x east, y south, z up, metres", "doors": [], "windows": [],
              "doorways": [], "wings": {}, "changes": drawing.get("changes", [])}
    holes = resolve_openings(drawing, built)
    by_face = {}
    for h in holes:
        by_face.setdefault((h["wing"], h["face"]["i"]), []).append(h)
    slots = atlas_layout(drawing)
    gutters = []
    for wid in order:
        w = built[wid]
        report["wings"][wid] = {"poly": [[round(p[0], 3), round(p[1], 3)] for p in w["poly"]], **{k: round(v, 3) for k, v in w["extra"].items()},
                                "area_m2": round(area(w["poly"]), 2)}
        for f in w["faces"]:
            hs = by_face.get((wid, f["i"]), [])
            if _face_walls(w, f, w["spec"])["kind"] == "glass":
                build_glass_wall(parts, w, f, hs, drawing)
            else:
                build_wall(parts, w, f, hs)
        for h in [h for h in holes if h["wing"] == wid]:
            build_opening_fill(parts, w, h, report)
            build_sills(parts, w, h, detail)
        build_caps(parts, w, detail)
        if w["spec"].get("roof"):
            g = build_roof(parts, w, slots.get(wid, {"region": [0, 0, 1, 1]}))
            if g and detail.get("gutters", True):
                gutters.append(g["gutter"])
        build_floors(parts, w)
    for g in gutters:
        build_gutter(parts, g)
    for tw in drawing.get("towers", []):
        build_tower(parts, tw, report)
    for po in drawing.get("porches", []):
        build_porch(parts, built[po["wing"]], po, report)
    if drawing.get("dress"):                                   # buttresses, battens, surrounds, ribs, a chimney, a portal...
        import importlib
        importlib.import_module((__package__ + "." if __package__ else "") + "drawn_house_dress").apply(parts, drawing, built, report)
    if drawing.get("pieces"):                                  # separate pieces a game lights or swaps (BUILD 128)
        import importlib
        importlib.import_module((__package__ + "." if __package__ else "") + "drawn_house_pieces").apply(parts, drawing, built, report)
    ex = drawing.get("export", {})
    leave = tuple(ex.get("leave_out_of_box", []))
    lo, hi = parts.bounds(leave)
    cx, cy = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2
    walls_lo, walls_hi = _walls_box(built)
    report["box"] = {"x": [round(lo[0], 3), round(hi[0], 3)], "y": [round(lo[1], 3), round(hi[1], 3)],
                     "z": [round(lo[2], 3), round(hi[2], 3)],
                     "size_m": [round(hi[0] - lo[0], 3), round(hi[1] - lo[1], 3), round(hi[2] - lo[2], 3)],
                     "centre": [round(cx, 3), round(cy, 3)], "left_out": list(leave),
                     "walls_only": {"x": [round(walls_lo[0], 3), round(walls_hi[0], 3)], "y": [round(walls_lo[1], 3), round(walls_hi[1], 3)]}}
    report["origin"] = {"model_origin_in_drawing": [round(cx, 3), round(cy, 3), round(lo[2], 3)],
                        "note": "the .glb's origin is the middle of its ground box, on the floor: drawing point = model point + this"}
    report["triangles"] = parts.triangles()
    report["materials"] = parts.materials()
    report["objects"] = sorted(parts.objs)
    report["rooms"] = rooms(drawing, built)
    report["atlas"] = slots
    report["solar_roofs"] = {k: v for k, v in slots.items()}
    report["openings_count"] = len(holes)
    return parts, report, built


def _walls_box(built):
    xs = [p[0] for w in built.values() for p in w["poly"]]
    ys = [p[1] for w in built.values() for p in w["poly"]]
    return (min(xs), min(ys)), (max(xs), max(ys))


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


if __name__ == "__main__":
    import sys
    d = load(sys.argv[1])
    _, rep, _ = build(d)
    print(json.dumps({k: rep[k] for k in ("box", "triangles", "materials", "objects")}, indent=1))
