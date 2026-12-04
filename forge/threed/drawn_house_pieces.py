"""Separate pieces of a drawn house: things a map lights, swaps or hides on their own. Pure geometry, no `bpy`.

A drawing may hold a "pieces" section; `apply` is called by `drawn_house_model.build` after the dressing and before
the box is measured. Each piece is its own named object so a game can light it, hide it or swap it:

    glazed_rooms  {id, rect [x0, y0, x1, y1], z0, sill_z, z1, post, roof_over, curb_surface, roof_surface}
                  a small glazed room standing on a roof: a clad curb from z0 to sill_z, glass on all four sides from
                  sill_z to z1 between steel corner posts, a flat roof slab. Object: the room's id.
    masts         {id, at [x, y], z0, height, base, top, rung_m, vane, aerials}
                  a three-legged lattice mast, tapering from `base` to `top` (triangle side), with rungs; a weather vane
                  and short crossed aerials on top if asked. Object: "mast" (or "mast_<id>"), so leave_out_of_box finds it.
    hatches       {id, wing, face, at, width, out, high, low, curb, surface, leaf}
                  a sloping cellar hatch against a face: a curb, two steel leaves meeting on the centre line, sloping
                  from `high` at the wall to `low` at `out` metres out. Object: the hatch's id.
    shutters      {faces: [[wing, face], ...], max_width, depth, surface}
                  a shutter for every window on those faces no wider than max_width, twice: "shutters_shut" (one panel
                  over each opening) and "shutters_open" (two leaves folded flat beside it). A game shows one.
    lamps         {id, at [x, y], z, toward [dx, dy], surface}      a wall lamp: bracket and head. Object: "light_<id>".
    cameras       {id, at [x, y], z, toward [dx, dy], surface}      an eave camera: mount and body. Object: "camera_<id>".
    canopies      {id, rect, z, thickness, posts [[x, y], ...], post_m, surface, post_surface}
                  a flat porch roof on square posts. Object: the canopy's id.

Every piece is placed by the drawing's own numbers. The report gains "pieces": each object's name, kind and centre.
Nothing here names a game or a house.
"""
from __future__ import annotations

import math


def _unit(v):
    L = math.hypot(v[0], v[1]) or 1.0
    return (v[0] / L, v[1] / L)


def _note(report, name, kind, centre):
    report.setdefault("pieces", []).append({"object": name, "kind": kind,
                                            "centre": [round(c, 3) for c in centre]})


def glazed_room(parts, g, report):
    x0, y0, x1, y1 = g["rect"]
    z0, zs, z1 = float(g["z0"]), float(g["sill_z"]), float(g["z1"])
    post = float(g.get("post", 0.1))
    name = g["id"]
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    w, d = x1 - x0, y1 - y0
    parts.box(name, g.get("curb_surface", "board"), (cx, cy, (z0 + zs) / 2), (w, d, zs - z0))
    for px, py in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        parts.box(name, "steel", (px, py, (zs + z1) / 2), (post, post, z1 - zs))
    t = 0.02
    # four panes, inset a little from the curb's face
    parts.box("glass", "glass", (cx, y0 + 0.03, (zs + z1) / 2), (w - post, t, z1 - zs))
    parts.box("glass", "glass", (cx, y1 - 0.03, (zs + z1) / 2), (w - post, t, z1 - zs))
    parts.box("glass", "glass", (x0 + 0.03, cy, (zs + z1) / 2), (t, d - post, z1 - zs))
    parts.box("glass", "glass", (x1 - 0.03, cy, (zs + z1) / 2), (t, d - post, z1 - zs))
    parts.box(name, "steel", (cx, cy, zs + 0.04), (w + 0.04, d + 0.04, 0.08))          # sill rail
    o = float(g.get("roof_over", 0.25))
    parts.box(name, g.get("roof_surface", "metal_roof"), (cx, cy, z1 + 0.08), (w + 2 * o, d + 2 * o, 0.16))
    _note(report, name, "glazed_room", (cx, cy, (z0 + z1) / 2))


def mast(parts, m, report):
    x, y = m["at"]
    z0, H = float(m.get("z0", 0.0)), float(m["height"])
    b, t = float(m.get("base", 0.4)), float(m.get("top", 0.2))
    name = "mast" if m.get("id") in (None, "mast") else "mast_" + m["id"]
    leg = float(m.get("leg", 0.04))

    def corner(k, z):
        s = b + (t - b) * (z - z0) / H
        r = s / math.sqrt(3)
        a = math.radians(90 + 120 * k)
        return (x + r * math.cos(a), y + r * math.sin(a), z)
    for k in range(3):
        parts.oriented_box(name, "steel", corner(k, z0), corner(k, z0 + H), leg, leg)
    step = float(m.get("rung_m", 0.6))
    z, i = z0 + step, 0
    while z < z0 + H - 0.05:
        for k in range(3):
            a, c = corner(k, z), corner((k + 1) % 3, z)
            parts.oriented_box(name, "steel", a, c, leg * 0.6, leg * 0.6)
        z += step
        i += 1
    top = z0 + H
    if m.get("vane"):
        parts.oriented_box(name, "steel", (x, y, top), (x, y, top + 0.9), 0.03, 0.03)
        parts.oriented_box(name, "steel", (x - 0.5, y, top + 0.75), (x + 0.5, y, top + 0.75), 0.03, 0.02)
        parts.box(name, "steel", (x + 0.45, y, top + 0.75), (0.18, 0.01, 0.14))
    for j, zz in enumerate(m.get("aerials", [])):
        L = 1.4 - 0.3 * j
        ang = math.radians(30 + 60 * j)
        dx, dy = math.cos(ang) * L / 2, math.sin(ang) * L / 2
        parts.oriented_box(name, "steel", (x - dx, y - dy, z0 + zz), (x + dx, y + dy, z0 + zz), 0.025, 0.025)
        for e in (-1, 1):
            ex, ey = x + e * dx * 0.8, y + e * dy * 0.8
            parts.oriented_box(name, "steel", (ex - dy * 0.5, ey + dx * 0.5, z0 + zz), (ex + dy * 0.5, ey - dx * 0.5, z0 + zz), 0.015, 0.015)
    _note(report, name, "mast", (x, y, z0 + H / 2))


def _face_frame(built, wing, face):
    try:
        from . import drawn_house_model as M
    except ImportError:                       # run as a plain script beside it
        import drawn_house_model as M
    f = M.find_face(built[wing], face)
    a, bb = f["a"], f["b"]
    e = _unit((bb[0] - a[0], bb[1] - a[1]))
    n = M.outward_normal(built[wing]["poly"], f["i"])
    return f, a, e, n


def hatch(parts, h, built, report):
    f, a, e, n = _face_frame(built, h["wing"], h["face"])
    at = h["at"]
    if isinstance(at, dict):
        k = 0 if "x" in at else 1
        u = (float(at["x" if k == 0 else "y"]) - a[k]) / ((f["b"][k] - a[k]) or 1e-9) * f["len"]
    else:
        u = float(at)
    W, out = float(h["width"]), float(h["out"])
    hi, lo = float(h["high"]), float(h["low"])
    curb = float(h.get("curb", 0.12))
    name = h["id"]

    def P(uu, d, z):
        return (a[0] + e[0] * uu + n[0] * d, a[1] + e[1] * uu + n[1] * d, z)
    surf = h.get("surface", "brick")
    yaw = math.atan2(e[1], e[0])
    for s in (-1, 1):                                                   # side curbs (sloped top)
        uu = u + s * (W / 2 + curb / 2)
        pts_lo = [P(uu - curb / 2, 0, 0), P(uu + curb / 2, 0, 0), P(uu + curb / 2, out, 0), P(uu - curb / 2, out, 0)]
        pts_hi = [P(uu - curb / 2, 0, hi), P(uu + curb / 2, 0, hi), P(uu + curb / 2, out, lo), P(uu - curb / 2, out, lo)]
        _prism(parts, name, surf, pts_lo, pts_hi)
    parts.box(name, surf, P(u, out + curb / 2, lo / 2), (W + 2 * curb, curb, lo), yaw)   # front curb
    leaf = h.get("leaf", "steel")
    for s in (-1, 1):                                                   # two leaves meeting on the centre line
        u0, u1 = (u - W / 2, u - 0.01) if s < 0 else (u + 0.01, u + W / 2)
        bot = [P(u0, 0, hi), P(u1, 0, hi), P(u1, out, lo), P(u0, out, lo)]
        top = [(p[0], p[1], p[2] + 0.04) for p in bot]
        _prism(parts, name, leaf, bot, top)
    _note(report, name, "hatch", P(u, out / 2, (hi + lo) / 2))


def _prism(parts, obj, mat, bot, top):
    c = tuple(sum(p[i] for p in bot + top) / 8 for i in range(3))
    parts.poly(obj, mat, bot, inside=c)
    parts.poly(obj, mat, top, inside=c)
    for i in range(4):
        j = (i + 1) % 4
        parts.poly(obj, mat, [bot[i], bot[j], top[j], top[i]], inside=c)


def shutters(parts, s, report):
    want = {(w, f) for w, f in s["faces"]}
    mx = float(s.get("max_width", 1.0))
    dep = float(s.get("depth", 0.04))
    surf = s.get("surface", "steel")
    n_shut = 0
    for win in report.get("windows", []):
        if (win["wing"], win["face"]) not in want or win["width"] > mx + 1e-6:
            continue
        o = _unit(win["out"])
        e = (-o[1], o[0])
        yaw = math.atan2(e[1], e[0])
        w, h = win["width"] + 0.1, win["height"] + 0.1
        zc = win["sill"] + win["height"] / 2
        cx, cy = win["x"] + o[0] * (dep / 2 + 0.03), win["y"] + o[1] * (dep / 2 + 0.03)
        parts.box("shutters_shut", surf, (cx, cy, zc), (w, dep, h), yaw)
        for sgn in (-1, 1):
            off = sgn * (w / 2 + w / 4 + 0.03)
            parts.box("shutters_open", surf, (cx + e[0] * off, cy + e[1] * off, zc), (w / 2, dep, h), yaw)
        n_shut += 1
    report["shutters"] = {"count": n_shut, "objects": ["shutters_shut", "shutters_open"],
                          "note": "two states of one set: a game shows one object and hides the other"}


def lamp(parts, L, report, kind):
    x, y = L["at"]
    z = float(L["z"])
    d = _unit(L.get("toward", (0, 1)))
    yaw = math.atan2(d[1], d[0])
    name = ("light_" if kind == "lamp" else "camera_") + L["id"]
    surf = L.get("surface", "steel")
    if kind == "lamp":
        parts.box(name, surf, (x + d[0] * 0.12, y + d[1] * 0.12, z), (0.24, 0.05, 0.05), yaw)
        parts.box(name, surf, (x + d[0] * 0.26, y + d[1] * 0.26, z - 0.06), (0.16, 0.16, 0.12), yaw)
        parts.box(name, "glass", (x + d[0] * 0.26, y + d[1] * 0.26, z - 0.13), (0.13, 0.13, 0.02), yaw)
    else:
        parts.box(name, surf, (x + d[0] * 0.08, y + d[1] * 0.08, z), (0.16, 0.04, 0.04), yaw)
        parts.box(name, surf, (x + d[0] * 0.2, y + d[1] * 0.2, z - 0.05), (0.2, 0.08, 0.08), yaw)
    _note(report, name, kind, (x, y, z))


def canopy(parts, c, report):
    x0, y0, x1, y1 = c["rect"]
    z, t = float(c["z"]), float(c.get("thickness", 0.15))
    name = c["id"]
    parts.box(name, c.get("surface", "metal_roof"), ((x0 + x1) / 2, (y0 + y1) / 2, z + t / 2), (x1 - x0, y1 - y0, t))
    pm = float(c.get("post_m", 0.14))
    for px, py in c.get("posts", []):
        parts.box(name, c.get("post_surface", "board"), (px, py, z / 2), (pm, pm, z))
    _note(report, name, "canopy", ((x0 + x1) / 2, (y0 + y1) / 2, z))


def apply(parts, drawing, built, report):
    P = drawing.get("pieces") or {}
    for g in P.get("glazed_rooms", []):
        glazed_room(parts, g, report)
    for m in P.get("masts", []):
        mast(parts, m, report)
    for h in P.get("hatches", []):
        hatch(parts, h, built, report)
    for s in P.get("shutters", []):
        shutters(parts, s, report)
    for L in P.get("lamps", []):
        lamp(parts, L, report, "lamp")
    for L in P.get("cameras", []):
        lamp(parts, L, report, "camera")
    for c in P.get("canopies", []):
        canopy(parts, c, report)
