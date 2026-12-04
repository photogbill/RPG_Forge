"""The dressing of a drawn house: what makes a set of walls and roofs read as architecture. Pure geometry, no `bpy`.

A drawing may hold a "dress" section; `apply` is called by `drawn_house_model.build` after the wings, towers and porches
are made and before the box is measured. Everything here is general and is placed by the drawing's own numbers:

    buttresses   battered stone fins against a face (an arc face: at its segment boundaries; a straight face: where "at" says)
    battens      board-and-batten relief on a clad face, from the top of the plinth to the roof, stepping round openings
    surrounds    a stone jamb, jamb and lintel round each opening of the kinds named
    mullions     posts and a transom in any glazed opening wider than "over"
    roof_frames  a raised metal border round a roof's edge (the solar field then sits inside a frame)
    roof_ribs    raised ribs on a roof: an arc roof's at its segment boundaries, a straight roof's along a line
    chimneys     a battered stone stack with a cap and pots
    portals      two battered pylons and a canopy before a door
    cutwaters    a battered stone prow on a corner of a straight wing, with a metal edge
    skylights    a glazed ridge lantern on a flat roof
    tower crowns from each tower's own "gallery", "lantern_m" and "array" keys: a corbelled walk with a rail, a glazed
                 lantern under the dome, and four short aerials on arms on the mast

Object names keep to the tool's own rule so the Blender side bevels the masonry and leaves the small trim sharp:
`walls_dress` (masonry), `roof_trim`, `trim` (battens, surrounds, mullions), `tower_crown`, `glass`, `frames`, `mast`.
"""
from __future__ import annotations

import math

from . import drawn_house_model as M


# ------------------------------------------------------------------------------------------------ small helpers
def _fp(a, e, n, u, d, z):
    return (a[0] + e[0] * u + n[0] * d, a[1] + e[1] * u + n[1] * d, z)


def _centroid(pts):
    return tuple(sum(p[i] for p in pts) / len(pts) for i in range(3))


def loft(parts, obj, mat, bot, top, cap_mat=None):
    """A solid between two rings of the same count: its sides, and a cap on the top ring."""
    inside = _centroid(list(bot) + list(top))
    k = len(bot)
    for i in range(k):
        q = [bot[i], bot[(i + 1) % k], top[(i + 1) % k], top[i]]
        parts.poly(obj, mat, q, M._box_uv(q), inside=inside)
    parts.poly(obj, cap_mat or mat, list(top), M._box_uv(list(top)), inside=inside)


def _u_on_face(f, at):
    if isinstance(at, dict):
        ax = "x" if "x" in at else "y"
        k = 0 if ax == "x" else 1
        return (float(at[ax]) - f["a"][k]) / (f["b"][k] - f["a"][k]) * f["len"]
    return float(at)


def _faces(wing, names):
    out = []
    for f in wing["faces"]:
        if f["name"] in names or (f.get("index") is not None and str(f["index"]) in names):
            out.append(f)
    return out


def _roof(wing):
    r = wing["spec"].get("roof") or {}
    return r, M.roof_height_fn(wing), float(r.get("thickness", 0.22))


def _arc_roof_lines(wing):
    """The arc roof's two edge lines with its overhangs, as build_roof lays them."""
    a = wing["spec"]["shape"]["arc"]
    r, rf, th = _roof(wing)
    oin = float(r.get("overhang_inner", r.get("overhang", 0.3)))
    oout = float(r.get("overhang_outer", r.get("overhang", 0.3)))
    oend = float(r.get("overhang_ends", oout))
    n = int(r.get("segments", a["segments"]))
    dmid = math.degrees(oend / ((a["r_in"] + a["r_out"]) / 2))
    sgn = 1 if a["to_deg"] > a["from_deg"] else -1
    a0, a1 = a["from_deg"] - sgn * dmid, a["to_deg"] + sgn * dmid
    P_in = M.arc_points(a["centre"], a["r_in"] - oin, a0, a1, n)
    P_ou = M.arc_points(a["centre"], a["r_out"] + oout, a0, a1, n)
    return P_in, P_ou, rf, th


# ------------------------------------------------------------------------------------------------ masonry
def _buttress(parts, p, e, n, s):
    w, d0, d1, H = float(s.get("width", 0.5)), float(s.get("base", 1.0)), float(s.get("top", 0.3)), float(s.get("height", 3.4))
    emb, wth = 0.12, float(s.get("weather", 0.4))
    mat, cap = s.get("surface", "fieldstone"), s.get("cap", "floor_stone")
    bot = [_fp(p, e, n, -w / 2, -emb, 0.0), _fp(p, e, n, w / 2, -emb, 0.0), _fp(p, e, n, w / 2, d0, 0.0), _fp(p, e, n, -w / 2, d0, 0.0)]
    top = [_fp(p, e, n, -w / 2, -emb, H + wth), _fp(p, e, n, w / 2, -emb, H + wth), _fp(p, e, n, w / 2, d1, H), _fp(p, e, n, -w / 2, d1, H)]
    loft(parts, "walls_dress", mat, bot, top, cap)


def buttresses(parts, built, s, report):
    wing = built[s["wing"]]
    spec = wing["spec"]
    others = [w["poly"] for k, w in built.items() if k != wing["id"]]
    made = []
    if "arc" in spec["shape"] and s.get("at", "boundaries") == "boundaries":
        a = spec["shape"]["arc"]
        nseg = int(a["segments"])
        outer = s.get("face", "outer") == "outer"
        r = a["r_out"] if outer else a["r_in"]
        for k in range(nseg + 1):
            if k in s.get("skip", []):
                continue
            ang = math.radians(a["from_deg"] + (a["to_deg"] - a["from_deg"]) * k / nseg)
            ur = (math.cos(ang), math.sin(ang))
            nn = ur if outer else (-ur[0], -ur[1])
            p = (a["centre"][0] + r * ur[0], a["centre"][1] + r * ur[1])
            probe = (p[0] + nn[0] * 0.5, p[1] + nn[1] * 0.5)
            if any(M.point_in_poly(probe, o) for o in others):
                continue
            _buttress(parts, p, (-ur[1], ur[0]), nn, s)
            made.append([round(p[0], 3), round(p[1], 3)])
    else:
        for f in _faces(wing, [s["face"]]):
            for at in s.get("at", []):
                u = _u_on_face(f, at)
                p = (f["a"][0] + f["e"][0] * u, f["a"][1] + f["e"][1] * u)
                _buttress(parts, p, f["e"], f["n"], s)
                made.append([round(p[0], 3), round(p[1], 3)])
    report.setdefault("buttresses", []).extend(made)


def chimney(parts, s, report):
    x, y = s["at"]
    sx, sy = s.get("size", [1.5, 1.0])
    H = float(s.get("height", 7.0))
    yaw = math.radians(float(s.get("yaw_deg", 0.0)))
    tb = math.tan(math.radians(float(s.get("batter_deg", 3.0))))
    e, n = (math.cos(yaw), math.sin(yaw)), (-math.sin(yaw), math.cos(yaw))

    def ring(hx, hy, z):
        return [_fp((x, y), e, n, -hx, -hy, z), _fp((x, y), e, n, hx, -hy, z), _fp((x, y), e, n, hx, hy, z), _fp((x, y), e, n, -hx, hy, z)]
    tx, ty = sx / 2 - H * tb, sy / 2 - H * tb
    mat = s.get("surface", "fieldstone")
    loft(parts, "walls_dress", mat, ring(sx / 2, sy / 2, 0.0), ring(tx, ty, H))
    cap = s.get("cap", "floor_stone")
    loft(parts, "walls_dress", cap, ring(tx + 0.09, ty + 0.09, H), ring(tx + 0.09, ty + 0.09, H + 0.1))
    pots = int(s.get("pots", 2))
    for i in range(pots):
        off = (i - (pots - 1) / 2) * (2 * tx / max(pots, 1)) * 0.9
        c = _fp((x, y), e, n, off, 0.0, H + 0.1 + 0.2)
        parts.box("roof_trim", s.get("pot", "bronze"), c, (0.28, 0.28, 0.4), yaw)
    report.setdefault("chimneys", []).append({"x": x, "y": y, "top": round(H + 0.5, 3)})


def portal(parts, s, report):
    x, y = s["at"]
    fx, fy = s.get("facing", [0, 1])
    n = M._unit((fx, fy))
    e = (-n[1], n[0])
    yaw = math.atan2(e[1], e[0])
    gap = float(s.get("opening", 2.4))
    pw, pd = s.get("pylon", [0.8, 1.1])
    H = float(s.get("height", 3.4))
    tb = math.tan(math.radians(float(s.get("batter_deg", 5.0))))
    mat, cap = s.get("surface", "fieldstone"), s.get("cap", "floor_stone")
    for sg in (-1, 1):
        c0 = sg * (gap / 2 + pw / 2)

        def ring(z, c0=c0):
            k = z * tb
            return [_fp((x, y), e, n, c0 - pw / 2 + k, 0.02, z), _fp((x, y), e, n, c0 + pw / 2 - k, 0.02, z),
                    _fp((x, y), e, n, c0 + pw / 2 - k, pd - k, z), _fp((x, y), e, n, c0 - pw / 2 + k, pd - k, z)]
        loft(parts, "walls_dress", mat, ring(0.0), ring(H), cap)
    cn = s.get("canopy")
    if cn:
        cw, cd, ct = float(cn.get("width", gap + 2 * pw + 0.6)), float(cn.get("depth", 2.0)), float(cn.get("thick", 0.24))
        back = float(cn.get("back", 0.0))
        z = H
        c = _fp((x, y), e, n, 0.0, cd / 2 - back, z + ct / 2 + 0.05)
        parts.box("roof_trim", cn.get("edge", "bronze"), c, (cw, cd, ct), yaw)
        c2 = _fp((x, y), e, n, 0.0, cd / 2 - back, z + 0.025)
        parts.box("trim", cn.get("surface", "timber"), c2, (cw - 0.16, cd - 0.16, 0.05), yaw)
        m = max(2, int(cw / 0.6))
        for j in range(m + 1):                                   # the canopy's joists, seen from below and from the front
            u = -cw / 2 + 0.2 + (cw - 0.4) * j / m
            parts.box("trim", cn.get("surface", "timber"), _fp((x, y), e, n, u, cd / 2 - back, z - 0.07), (0.08, cd - 0.3, 0.14), yaw)
    report.setdefault("portals", []).append({"x": x, "y": y, "opening": gap, "height": H})


def cutwater(parts, built, s, report):
    wing = built[s["wing"]]
    poly = wing["poly"]
    i = int(s["vertex"])
    v, pa, pb = poly[i], poly[i - 1], poly[(i + 1) % len(poly)]
    da, db = M._unit(M._sub(pa, v)), M._unit(M._sub(pb, v))
    out = M._unit((-(da[0] + db[0]), -(da[1] + db[1])))
    H, o0, o1, back = float(s.get("height", 3.2)), float(s.get("out", 0.9)), float(s.get("out_top", 0.12)), float(s.get("back", 1.5))
    back1 = float(s.get("back_top", back * 0.6))
    mat = s.get("surface", "fieldstone")

    def tri(o, bk, z):
        return [(v[0] + da[0] * bk, v[1] + da[1] * bk, z), (v[0] + out[0] * o, v[1] + out[1] * o, z), (v[0] + db[0] * bk, v[1] + db[1] * bk, z)]
    loft(parts, "walls_dress", mat, tri(o0, back, 0.0), tri(o1, back1, H), s.get("cap", "floor_stone"))
    if s.get("edge"):
        t0, t1 = tri(o0 + 0.02, back, 0.0)[1], tri(o1 + 0.02, back1, H)[1]
        parts.oriented_box("roof_trim", s["edge"], t0, (t1[0], t1[1], t1[2] + float(s.get("edge_above", 0.0))), 0.07, 0.07, up=(out[0], out[1], 0.0))
    report.setdefault("cutwaters", []).append({"tip": [round(v[0] + out[0] * o0, 3), round(v[1] + out[1] * o0, 3)], "height": H})


# ------------------------------------------------------------------------------------------------ trim
def battens(parts, built, holes, s):
    wing = built[s["wing"]]
    spec = wing["spec"]
    rf = M.roof_height_fn(wing)
    cen, w, proud = float(s.get("centres", 0.45)), float(s.get("w", 0.05)), float(s.get("proud", 0.03))
    for f in _faces(wing, s["faces"]):
        ws = M._face_walls(wing, f, spec)
        if ws["kind"] == "glass" or ws["surface"] == ws["plinth_surface"]:
            continue
        mat = s.get("surface", ws["surface"])
        yaw = math.atan2(f["e"][1], f["e"][0])
        hs = [h for h in holes if h["face"] is f]
        for s0, s1 in f["spans"]:
            m = int((s1 - s0 - 0.1) / cen)
            if m < 1:
                continue
            start = s0 + ((s1 - s0) - (m - 1) * cen) / 2
            for j in range(m):
                u = start + j * cen
                p = (f["a"][0] + f["e"][0] * u, f["a"][1] + f["e"][1] * u)
                zb, zt = ws["plinth_h"] + 0.04, rf(p) - 0.02
                cuts = sorted((h["z0"] - 0.1, h["z1"] + 0.22) for h in hs if h["u0"] - 0.2 < u < h["u1"] + 0.2)
                z = zb
                for c0, c1 in cuts + [(zt, zt)]:
                    if c0 - z > 0.12:
                        parts.box("trim", mat, _fp(f["a"], f["e"], f["n"], u, proud / 2, (z + c0) / 2), (w, proud, c0 - z), yaw)
                    z = max(z, c1)


def surrounds(parts, built, holes, s):
    kinds = s.get("kinds", ["embrasure", "slit"])
    w, proud = float(s.get("w", 0.14)), float(s.get("proud", 0.07))
    mat = s.get("surface", "floor_stone")
    for h in holes:
        if h["kind"] not in kinds:
            continue
        wing = built[h["wing"]]
        f = h["face"]
        ws = M._face_walls(wing, f, wing["spec"])
        if ws["kind"] == "glass":
            continue
        yaw = math.atan2(f["e"][1], f["e"][0])
        bt = lambda z: M.batter_at(z, ws["plinth_h"], ws["batter"])      # noqa: E731   (a jamb leans with a battered wall)
        zs = sorted({h["z0"], h["z1"]} | ({ws["plinth_h"]} if h["z0"] < ws["plinth_h"] < h["z1"] else set()))
        for u in (h["u0"] - w / 2, h["u1"] + w / 2):
            for z0, z1 in zip(zs, zs[1:]):
                ring = lambda z: [_fp(f["a"], f["e"], f["n"], u - w / 2, -0.04, z), _fp(f["a"], f["e"], f["n"], u + w / 2, -0.04, z),   # noqa: E731
                                  _fp(f["a"], f["e"], f["n"], u + w / 2, bt(z) + proud, z), _fp(f["a"], f["e"], f["n"], u - w / 2, bt(z) + proud, z)]
                loft(parts, "trim", mat, ring(z0), ring(z1))
        sh = s.get("shutters")                                   # a plate folded back each side: it can be closed
        if sh and h["kind"] in sh.get("kinds", ["embrasure"]):
            sw_ = float(sh.get("w", 0.3))
            for u in (h["u0"] - w - sw_ / 2 - 0.02, h["u1"] + w + sw_ / 2 + 0.02):
                for z0, z1 in zip(zs, zs[1:]):
                    ring = lambda z: [_fp(f["a"], f["e"], f["n"], u - sw_ / 2, -0.02, z), _fp(f["a"], f["e"], f["n"], u + sw_ / 2, -0.02, z),   # noqa: E731
                                      _fp(f["a"], f["e"], f["n"], u + sw_ / 2, bt(z) + 0.035, z), _fp(f["a"], f["e"], f["n"], u - sw_ / 2, bt(z) + 0.035, z)]
                    loft(parts, "trim", sh.get("surface", "steel"), ring(z0), ring(z1))
        dl = M.batter_at(h["z1"], ws["plinth_h"], ws["batter"]) + proud + 0.03
        parts.box("trim", mat, _fp(f["a"], f["e"], f["n"], (h["u0"] + h["u1"]) / 2, dl / 2 - 0.02, h["z1"] + 0.09),
                  (h["u1"] - h["u0"] + 2 * w + 0.12, dl + 0.04, 0.18), yaw)


def mullions(parts, built, holes, s):
    over, cen = float(s.get("over", 1.6)), float(s.get("centres", 1.05))
    mat = s.get("surface", "steel")
    for h in holes:
        if h["kind"] != "glazed" or h["u1"] - h["u0"] <= over:
            continue
        wing = built[h["wing"]]
        f = h["face"]
        ws = M._face_walls(wing, f, wing["spec"])
        yaw = math.atan2(f["e"][1], f["e"][0])
        d = -ws["t"] / 2
        L = h["u1"] - h["u0"]
        k = max(2, int(round(L / cen)))
        for j in range(1, k):
            parts.box("frames", mat, _fp(f["a"], f["e"], f["n"], h["u0"] + L * j / k, d, (h["z0"] + h["z1"]) / 2), (0.07, 0.1, h["z1"] - h["z0"]), yaw)
        zt = h["z0"] + (h["z1"] - h["z0"]) * float(s.get("transom", 0.78))
        parts.box("frames", mat, _fp(f["a"], f["e"], f["n"], (h["u0"] + h["u1"]) / 2, d, zt), (L, 0.1, 0.07), yaw)


# ------------------------------------------------------------------------------------------------ roofs
def roof_frames(parts, built, s):
    wing = built[s["wing"]]
    w, h = float(s.get("w", 0.3)), float(s.get("h", 0.07))
    mat = s.get("surface", "bronze")
    if "arc" in wing["spec"]["shape"]:
        P_in, P_ou, rf, th = _arc_roof_lines(wing)
        c = wing["spec"]["shape"]["arc"]["centre"]
        n = len(P_in) - 1

        def pull(p, d):                                         # a point d metres toward (d > 0) or from the centre
            v = M._unit(M._sub(c, p))
            q = (p[0] + v[0] * d, p[1] + v[1] * d)
            return (q[0], q[1], rf(q) + th + h / 2)
        for k in range(n):
            parts.oriented_box("roof_trim", mat, pull(P_ou[k], w / 2), pull(P_ou[k + 1], w / 2), w, h)
            parts.oriented_box("roof_trim", mat, pull(P_in[k], -w / 2), pull(P_in[k + 1], -w / 2), w, h)
        for k, nb in ((0, 1), (n, n - 1)):
            t = M._unit(M._sub(P_in[nb], P_in[k]))
            a0 = (P_in[k][0] + t[0] * w / 2, P_in[k][1] + t[1] * w / 2)
            a1 = (P_ou[k][0] + t[0] * w / 2, P_ou[k][1] + t[1] * w / 2)
            parts.oriented_box("roof_trim", mat, (a0[0], a0[1], rf(a0) + th + h / 2), (a1[0], a1[1], rf(a1) + th + h / 2), w, h)
        return
    r, rf, th = _roof(wing)
    ov = float(r.get("overhang", 0.3))
    poly = M.offset_polygon(wing["poly"], ov - w / 2)
    for i in range(len(poly)):
        pa, pb = poly[i], poly[(i + 1) % len(poly)]
        parts.oriented_box("roof_trim", mat, (pa[0], pa[1], rf(pa) + th + h / 2), (pb[0], pb[1], rf(pb) + th + h / 2), w, h)


def roof_ribs(parts, built, s):
    wing = built[s["wing"]]
    w, h = float(s.get("w", 0.12)), float(s.get("h", 0.12))
    mat = s.get("surface", "bronze")
    if "arc" in wing["spec"]["shape"] and "line" not in s:
        P_in, P_ou, rf, th = _arc_roof_lines(wing)
        for k in range(int(s.get("every", 1)), len(P_in) - 1, int(s.get("every", 1))):
            parts.oriented_box("roof_trim", mat, (P_in[k][0], P_in[k][1], rf(P_in[k]) + th + h / 2 - 0.01),
                               (P_ou[k][0], P_ou[k][1], rf(P_ou[k]) + th + h / 2 - 0.01), w, h)
        return
    r, rf, th = _roof(wing)
    (x0, y0), (x1, y1) = s["line"]
    parts.oriented_box("roof_trim", mat, (x0, y0, rf((x0, y0)) + th + h / 2 - 0.01), (x1, y1, rf((x1, y1)) + th + h / 2 - 0.01), w, h)


def skylight(parts, built, s):
    wing = built[s["wing"]]
    r, rf, th = _roof(wing)
    (x0, x1), (y0, y1) = s["x"], s["y"]
    rise = float(s.get("rise", 0.7))
    z = rf((x0, y0)) + th
    ym = (y0 + y1) / 2
    kerb = 0.14
    for (ya, yb) in ((y0, ym), (y1, ym)):
        q = [(x0, ya, z + kerb), (x1, ya, z + kerb), (x1, yb, z + rise), (x0, yb, z + rise)]
        parts.poly("glass", "glass", q, [(p[0], p[1]) for p in q])
    for x in (x0, x1):
        parts.poly("glass", "glass", [(x, y0, z + kerb), (x, y1, z + kerb), (x, ym, z + rise)], [(0, 0), (1, 0), (0.5, 1)])
    mat = s.get("frame", "steel")
    parts.oriented_box("frames", mat, (x0, ym, z + rise), (x1, ym, z + rise), 0.09, 0.09)
    for ya in (y0, y1):
        parts.box("frames", mat, ((x0 + x1) / 2, ya, z + kerb / 2), (x1 - x0 + 0.12, 0.12, kerb))
    for x in (x0, x1):
        parts.box("frames", mat, (x, ym, z + kerb / 2), (0.12, y1 - y0, kerb))
    bars = float(s.get("bars_m", 1.3))
    k = max(1, int(round((x1 - x0) / bars)))
    for j in range(k + 1):
        x = x0 + (x1 - x0) * j / k
        for ya in (y0, y1):
            parts.oriented_box("frames", mat, (x, ya, z + kerb), (x, ym, z + rise), 0.06, 0.07)


# ------------------------------------------------------------------------------------------------ the tower's crown
def tower_crown(parts, tw, report):
    cx, cy = tw["centre"]
    R, H = float(tw["radius"]), float(tw["height"])
    bat = math.tan(math.radians(float(tw.get("batter_deg", 0.0))))
    nseg = int(tw.get("segments", 32))
    lh = float(tw.get("lantern_m", 0.0))
    RD = R + float(tw.get("dome_over", 0.0))
    g = tw.get("gallery")

    def ringp(r, z, s):
        a = 2 * math.pi * s / nseg
        return (cx + r * math.cos(a), cy + r * math.sin(a), z)
    axis = lambda z: (cx, cy, z)                                # noqa: E731
    if g:
        out, cor = float(g.get("out", 0.75)), float(g.get("corbel", 0.6))
        rail = float(g.get("rail", 1.0))
        Rg = R + out
        stone, deck, metal = tw.get("surface", "fieldstone"), g.get("deck", "floor_stone"), g.get("metal", "bronze")
        r0 = R + cor * bat
        for s in range(nseg):
            q = [ringp(r0, H - cor, s), ringp(r0, H - cor, s + 1), ringp(Rg, H, s + 1), ringp(Rg, H, s)]
            parts.poly("tower_crown", stone, q, M._box_uv(q), smooth=True, inside=axis(H))
            q = [ringp(Rg, H, s), ringp(Rg, H, s + 1), ringp(Rg, H + 0.12, s + 1), ringp(Rg, H + 0.12, s)]
            parts.poly("tower_crown", metal, q, M._box_uv(q), smooth=True, inside=axis(H))
            q = [ringp(R - 0.3, H + 0.12, s), ringp(R - 0.3, H + 0.12, s + 1), ringp(Rg, H + 0.12, s + 1), ringp(Rg, H + 0.12, s)]
            parts.poly("tower_crown", deck, q, [(p[0], -p[1]) for p in q], want=(0, 0, 1))
        posts = int(g.get("posts", 16))
        zr = H + 0.12
        P = [(cx + (Rg - 0.06) * math.cos(2 * math.pi * j / posts), cy + (Rg - 0.06) * math.sin(2 * math.pi * j / posts)) for j in range(posts)]
        for j in range(posts):
            a, b = P[j], P[(j + 1) % posts]
            parts.box("tower_crown", metal, (a[0], a[1], zr + rail / 2), (0.04, 0.04, rail), 2 * math.pi * j / posts)
            for zz, tk in ((zr + rail, 0.05), (zr + rail * 0.5, 0.03)):
                parts.oriented_box("tower_crown", metal, (a[0], a[1], zz), (b[0], b[1], zz), tk, tk)
        report.setdefault("tower", {})["gallery"] = {"radius": round(Rg, 3), "deck_z": round(H + 0.12, 3), "rail": rail}
    if lh > 0:
        metal = tw.get("cap_surface", "bronze")
        rg = R - 0.1
        for s in range(nseg):
            q = [ringp(rg, H + 0.12, s), ringp(rg, H + 0.12, s + 1), ringp(rg, H + lh - 0.1, s + 1), ringp(rg, H + lh - 0.1, s)]
            parts.poly("glass", "glass", q, M._box_uv(q))
            for z0, z1, r_ in ((H + lh - 0.16, H + lh + 0.02, RD + 0.06), (H + 0.1, H + 0.3, R - 0.04)):
                q = [ringp(r_, z0, s), ringp(r_, z0, s + 1), ringp(r_, z1, s + 1), ringp(r_, z1, s)]
                parts.poly("tower_crown", metal, q, M._box_uv(q), smooth=True, inside=axis(z0))
            for z_, r_a, r_b, up in ((H + lh + 0.02, R - 0.2, RD + 0.06, 1), (H + lh - 0.16, R - 0.2, RD + 0.06, -1)):
                q = [ringp(r_a, z_, s), ringp(r_a, z_, s + 1), ringp(r_b, z_, s + 1), ringp(r_b, z_, s)]
                parts.poly("tower_crown", metal, q, [(p[0], -p[1]) for p in q], want=(0, 0, up))
        mp = int(tw.get("lantern_posts", 12))
        for j in range(mp):
            a = 2 * math.pi * j / mp
            parts.box("tower_crown", metal, (cx + (R - 0.06) * math.cos(a), cy + (R - 0.06) * math.sin(a), H + lh / 2), (0.1, 0.08, lh - 0.1), a)
        report.setdefault("tower", {})["lantern"] = {"from": H, "to": round(H + lh, 3), "radius": round(rg, 3)}
    ar = tw.get("array")
    if ar and tw.get("mast_m"):
        z = float(tw["mast_m"]) - float(ar.get("below_top", 0.9))
        arm, up = float(ar.get("arm", 0.45)), float(ar.get("up", 0.55))
        for j in range(int(ar.get("n", 4))):
            a = 2 * math.pi * j / int(ar.get("n", 4)) + math.radians(float(ar.get("turn_deg", 45.0)))
            ex, ey = cx + arm * math.cos(a), cy + arm * math.sin(a)
            parts.oriented_box("mast", "steel", (cx, cy, z), (ex, ey, z), 0.025, 0.025)
            parts.oriented_box("mast", "steel", (ex, ey, z - up / 2), (ex, ey, z + up / 2), 0.02, 0.02, up=(1, 0, 0))


# ------------------------------------------------------------------------------------------------ the site
def paving(parts, s):
    """A paved slab on the ground: a polygon, or a straight path from r0 to r1 at an angle round a centre."""
    z = float(s.get("z", 0.06))
    if "poly" in s:
        poly = [tuple(p) for p in s["poly"]]
    else:
        c, a = s["centre"], math.radians(float(s["deg"]))
        u, v, w = (math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a)), float(s.get("w", 1.2)) / 2
        poly = [(c[0] + u[0] * r + v[0] * k, c[1] + u[1] * r + v[1] * k) for r, k in
                ((s["r0"], -w), (s["r1"], -w), (s["r1"], w), (s["r0"], w))]
    mat = s.get("surface", "floor_stone")
    top = [(p[0], p[1], z) for p in poly]
    parts.poly("site", mat, top, [(p[0], -p[1]) for p in poly], want=(0, 0, 1))
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]
        q = [(a[0], a[1], 0.0), (b[0], b[1], 0.0), (b[0], b[1], z), (a[0], a[1], z)]
        on = M.outward_normal(poly, i) if M.signed_area(poly) != 0 else (0, 0)
        parts.poly("site", s.get("kerb", mat), q, M._box_uv(q), want=(on[0], on[1], 0))


def ring_path(parts, s):
    c = s["centre"]
    n = int(s.get("segments", 32))
    a0, a1 = math.radians(float(s.get("from_deg", 0.0))), math.radians(float(s.get("to_deg", 360.0)))
    z = float(s.get("z", 0.06))
    mat = s.get("surface", "fieldstone")

    def P(r, k, zz):
        a = a0 + (a1 - a0) * k / n
        return (c[0] + r * math.cos(a), c[1] + r * math.sin(a), zz)
    for k in range(n):
        q = [P(s["r0"], k, z), P(s["r0"], k + 1, z), P(s["r1"], k + 1, z), P(s["r1"], k, z)]
        parts.poly("site", mat, q, [(p[0], -p[1]) for p in q], want=(0, 0, 1))
        for r in (s["r0"], s["r1"]):
            q = [P(r, k, 0.0), P(r, k + 1, 0.0), P(r, k + 1, z), P(r, k, z)]
            m = _centroid(q)
            sg = 1 if r == s["r1"] else -1
            parts.poly("site", mat, q, M._box_uv(q), want=(sg * (m[0] - c[0]), sg * (m[1] - c[1]), 0))


def pool(parts, s, report):
    """A round pool with a raised stone rim: its floor, its water (the tool's own glass) and its kerb."""
    c = s["centre"]
    R, kw, kh, wz = float(s["r"]), float(s.get("kerb_w", 0.35)), float(s.get("kerb_h", 0.42)), float(s.get("water_z", 0.32))
    n = int(s.get("segments", 32))
    stone, cap = s.get("surface", "fieldstone"), s.get("cap", "floor_stone")

    def P(r, k, z):
        a = 2 * math.pi * k / n
        return (c[0] + r * math.cos(a), c[1] + r * math.sin(a), z)
    axis = (c[0], c[1], kh / 2)
    for k in range(n):
        q = [P(R + kw, k, 0.0), P(R + kw, k + 1, 0.0), P(R + kw, k + 1, kh), P(R + kw, k, kh)]
        parts.poly("walls_site", stone, q, M._box_uv(q), smooth=True, inside=axis)
        q = [P(R, k, 0.0), P(R, k + 1, 0.0), P(R, k + 1, kh), P(R, k, kh)]
        m = _centroid(q)
        parts.poly("walls_site", stone, q, M._box_uv(q), smooth=True, want=(c[0] - m[0], c[1] - m[1], 0))
        q = [P(R, k, kh), P(R, k + 1, kh), P(R + kw, k + 1, kh), P(R + kw, k, kh)]
        parts.poly("walls_site", cap, q, [(p[0], -p[1]) for p in q], want=(0, 0, 1))
    disc = lambda z: [P(R, k, z) for k in range(n)]              # noqa: E731
    parts.poly("site", s.get("floor", "floor_stone"), disc(0.03), [(p[0], -p[1]) for p in disc(0.03)], want=(0, 0, 1))
    parts.poly("glass", "glass", disc(wz), [(p[0], -p[1]) for p in disc(wz)], want=(0, 0, 1))
    report.setdefault("pools", []).append({"centre": list(c), "r_water": R, "r_outside": round(R + kw, 3), "rim": kh})


def bench(parts, s):
    x, y = s["at"]
    yaw = math.radians(float(s.get("yaw_deg", 0.0)))
    e, n = (math.cos(yaw), math.sin(yaw)), (-math.sin(yaw), math.cos(yaw))
    L, z0 = float(s.get("length", 1.6)), float(s.get("z", 0.0))
    mat = s.get("surface", "deck_timber")
    parts.box("trim", mat, _fp((x, y), e, n, 0, 0, z0 + 0.44), (L, 0.46, 0.06), yaw)
    parts.box("trim", mat, _fp((x, y), e, n, 0, -0.21, z0 + 0.72), (L, 0.05, 0.42), yaw)
    for u in (-L / 2 + 0.12, L / 2 - 0.12):
        parts.box("trim", mat, _fp((x, y), e, n, u, 0, z0 + 0.21), (0.07, 0.42, 0.42), yaw)


# ------------------------------------------------------------------------------------------------ all of it
def apply(parts, drawing, built, report):
    d = drawing.get("dress") or {}
    holes = M.resolve_openings(drawing, built)
    for s in d.get("buttresses", []):
        buttresses(parts, built, s, report)
    for s in d.get("battens", []):
        battens(parts, built, holes, s)
    if d.get("surrounds"):
        surrounds(parts, built, holes, d["surrounds"])
    if d.get("mullions"):
        mullions(parts, built, holes, d["mullions"])
    for s in d.get("roof_frames", []):
        roof_frames(parts, built, s)
    for s in d.get("roof_ribs", []):
        roof_ribs(parts, built, s)
    for s in d.get("chimneys", []):
        chimney(parts, s, report)
    for s in d.get("portals", []):
        portal(parts, s, report)
    for s in d.get("cutwaters", []):
        cutwater(parts, built, s, report)
    for s in d.get("skylights", []):
        skylight(parts, built, s)
    for tw in drawing.get("towers", []):
        if tw.get("gallery") or tw.get("lantern_m") or tw.get("array"):
            tower_crown(parts, tw, report)
    site = d.get("site") or {}
    for s in site.get("paving", []):
        paving(parts, s)
    for s in site.get("rings", []):
        ring_path(parts, s)
    for s in site.get("pools", []):
        pool(parts, s, report)
    for s in d.get("benches", []):
        bench(parts, s)
    report["dressed"] = sorted(k for k in d if d[k])
