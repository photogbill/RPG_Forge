"""A house from a drawing, in Blender (BUILD 122): the drawing's polygons made into meshes, its surfaces laid from the
Libraries shelf, one .glb, its report and its pictures.

    blender.run {script: forge/threed/blender/drawn_house.py, profile: buildings,
                 args: ["--drawing", <file>, "--out", <folder>, ("--game", <id>, "--world-id", <id>, "--who", <name>),
                        ("--beside", <a .glb to stand beside it in one picture>, "--beside-size", "w,d")]}

The geometry is all in `forge/threed/drawn_house_model.py` (pure Python, tested without Blender); this file only turns
its polygons into named objects, lays the surfaces, bevels, exports and takes the pictures: plan_top, game_camera
(the pitch, yaw and lens a caller gives, default 35 deg / 10 deg / 26 deg from the south), game_camera_near (the same
at the caller's own distance), south, east, north, west, night (dark, a warm lamp in each glazed room and one lamp of the
drawing's own "hers" colour inside the opening it marks "hers"), and beside (with another model at the same scale).

With --game and --world-id the model goes to Review & approve as a try by the forge's own route
(`forge/threed/drawn_house_review.py`): never approved, never delivered. Nothing here names a game or a house.
Reuses the house kit (`house_kit.py`) by import for its weathering rule.
"""
from __future__ import annotations

import json
import math
import os
import sys
import time
from pathlib import Path

import bpy
import bmesh
from mathutils import Vector

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

from forge.threed import drawn_house_model as M  # noqa: E402
import house_kit  # noqa: E402   (the kit's weathering rule; nothing in it is changed)

LOG = []


def log(msg):
    line = f"{time.strftime('%H:%M:%S')} {msg}"
    LOG.append(line)
    print("[drawn_house]", line, flush=True)


def args():
    # the forge's boot runs a script with sys.argv = [script] + its own arguments; a plain `blender --python` keeps "--"
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    o = {}
    i = 0
    while i < len(argv):
        if argv[i].startswith("--") and i + 1 < len(argv) and not argv[i + 1].startswith("--"):
            o[argv[i][2:]] = argv[i + 1]
            i += 2
        else:
            o[argv[i][2:]] = "1"
            i += 1
    return o


def _abs(p):
    p = Path(p)
    return p if p.is_absolute() else ROOT / p


# ------------------------------------------------------------------------------------------------ pictures for surfaces
def _hex(h):
    h = h.lstrip("#")
    return [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]


def _shelf_files(shelf):
    src, sid = shelf.split("/", 1)
    folder = ROOT / "library" / src / sid
    if not folder.is_dir():
        return None
    files = {p.name.lower(): p for p in folder.iterdir() if p.is_file()}

    def find(*keys):
        for k in keys:
            for n, p in files.items():
                if k in n and n.endswith((".png", ".jpg", ".jpeg")):
                    return p
        return None
    return {"colour": find("_colour", "_color", "_diff"), "normal": find("_normal"), "arm": find("_arm"), "folder": folder}


def _lin(c):
    return ((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92


def _tinted(img_path, target_rgb, name, px, keep_colour=False):
    """The shelf picture given target_rgb (sRGB 0..1) as its average colour. Its light and dark (its luminance) are kept
    and coloured by the target, so a near-black or oddly coloured shelf picture cannot throw the channels apart.
    keep_colour: scale all three channels alike (the picture's own colour, only lighter or darker)."""
    import numpy as np
    src = bpy.data.images.load(str(img_path), check_existing=True)
    src.colorspace_settings.name = "sRGB"
    if max(src.size) > px:
        src.scale(px, px)
    w, h = src.size
    a = np.empty(w * h * 4, dtype=np.float32)
    src.pixels.foreach_get(a)                       # linear values
    a = a.reshape(-1, 4)
    mean = a[:, :3].mean(axis=0)
    tl = np.array([_lin(c) for c in target_rgb], dtype=np.float32)
    if keep_colour:
        k = float(tl.mean() / max(float(mean.mean()), 1e-5))
        a[:, :3] = a[:, :3] * k
    else:
        lum = a[:, 0] * 0.2126 + a[:, 1] * 0.7152 + a[:, 2] * 0.0722
        rel = lum / max(float(lum.mean()), 1e-5)
        a[:, :3] = rel[:, None] * tl[None, :]
    a[:, :3] = np.clip(a[:, :3], 0.0, 1.0)
    out = bpy.data.images.new(name, w, h, alpha=False, float_buffer=True)
    out.pixels.foreach_set(a.ravel())
    out.pack()
    log(f"surface {name}: shelf average (linear) {[round(float(x), 3) for x in mean]} -> sRGB {[round(x, 3) for x in target_rgb]}")
    return out, [float(x) for x in mean]


def _load(path, colour=True, px=2048):
    im = bpy.data.images.load(str(path), check_existing=True)
    if not colour:
        im.colorspace_settings.name = "Non-Color"
    if max(im.size) > px:
        im.scale(px, px)
    return im


def solar_picture(spec, atlas, px):
    """One picture for every solar roof: violet at each roof's high edge running to deep blue at its low edge, a faint
    diagonal sheen, fine cell lines inside each panel and dark joints between panels, drawn to each roof's own metres."""
    import numpy as np
    hi, lo = np.array(_hex(spec.get("high", "6a3fb5"))), np.array(_hex(spec.get("low", "1c2f8f")))
    pw, ph = spec.get("panel_m", [1.0, 1.65])
    joint, cell = float(spec.get("joint_m", 0.02)), float(spec.get("cell_m", 0.16))
    img = np.zeros((px, px, 3), dtype=np.float32)
    ys, xs = np.mgrid[0:px, 0:px].astype(np.float32)
    for rid, slot in atlas.items():
        u0, v0, u1, v1 = slot["region"]
        x0, x1 = int(round(u0 * px)), int(round(u1 * px))
        y0, y1 = int(round(v0 * px)), int(round(v1 * px))
        fu = (xs[y0:y1, x0:x1] - x0) / max(1, x1 - x0 - 1)
        fv = (ys[y0:y1, x0:x1] - y0) / max(1, y1 - y0 - 1)        # 0 = the high edge
        mu = fu * float(slot.get("across_m") or slot.get("length_m") or 6.0)
        mv = fv * float(slot.get("slope_m") or 6.0)
        t = fv
        sw, axis = slot.get("sweep"), spec.get("sweep")         # "sweep": "y" lays one run of colour across every roof
        if axis in ("x", "y") and sw and spec.get("sweep_range"):
            w0, w1 = [float(v) for v in spec["sweep_range"]]
            if sw[0] == "arc":
                ang = np.radians(sw[4] + (sw[5] - sw[4]) * fu)
                wv = (sw[1] + sw[3] * np.cos(ang)) if axis == "x" else (sw[2] + sw[3] * np.sin(ang))
            elif sw[1] == axis:
                wv = sw[2] + (sw[3] - sw[2]) * fv
            else:
                wv = None
            if wv is not None:
                k = float(spec.get("sweep_share", 0.72))
                t = k * np.clip((wv - w0) / (w1 - w0), 0, 1) + (1 - k) * fv
        t = t[..., None]
        col = hi * (1 - t) + lo * t
        sheen = 0.06 * np.clip(np.sin((mu + mv) * 0.9) * 0.5 + 0.5, 0, 1) ** 3
        col = col + sheen[..., None]
        cu = np.abs(((mu / cell) + 0.5) % 1.0 - 0.5) * cell
        cv = np.abs(((mv / cell) + 0.5) % 1.0 - 0.5) * cell
        cells = ((cu < 0.006) | (cv < 0.006))
        col = np.where(cells[..., None], col * 0.82, col)
        ju = np.abs(((mu / pw) + 0.5) % 1.0 - 0.5) * pw
        jv = np.abs(((mv / ph) + 0.5) % 1.0 - 0.5) * ph
        joints = (ju < joint / 2 + 0.004) | (jv < joint / 2 + 0.004)
        col = np.where(joints[..., None], np.array([0.04, 0.04, 0.06]), col)
        img[y0:y1, x0:x1] = np.clip(col, 0, 1)
    rgba = np.ones((px, px, 4), dtype=np.float32)
    rgba[..., :3] = img
    out = bpy.data.images.new("solar_roof", px, px, alpha=False)
    out.pixels.foreach_set(rgba.ravel())
    out.pack()
    return out


# ------------------------------------------------------------------------------------------------ materials
def principled(m):
    m.use_nodes = True
    return m.node_tree.nodes.get("Principled BSDF"), m.node_tree


def make_materials(d, atlas, report):
    S = d["surfaces"]
    px = int(d.get("export", {}).get("texture_px", 2048))
    mats, tiles, notes = {}, {}, []
    for name, s in S.items():
        if s.get("same_as"):
            continue
        m = bpy.data.materials.new(name)
        b, nt = principled(m)
        m.use_backface_culling = False
        tiles[name] = float(s.get("tile_m", 1.0))
        if s.get("glass"):
            r, g, bl = s.get("rgb", [0.62, 0.74, 0.82])
            b.inputs["Base Color"].default_value = (r, g, bl, 1.0)
            b.inputs["Alpha"].default_value = float(s.get("alpha", 0.1))
            b.inputs["Roughness"].default_value = float(s.get("rough", 0.04))
            b.inputs["Metallic"].default_value = 0.0
            for attr, val in (("surface_render_method", "BLENDED"), ("blend_method", "BLEND")):
                try:
                    setattr(m, attr, val)
                except (AttributeError, TypeError):
                    pass
        elif s.get("solar"):
            im = solar_picture(s, atlas, int(s.get("px", px)))
            tx = nt.nodes.new("ShaderNodeTexImage")
            tx.image = im
            nt.links.new(tx.outputs["Color"], b.inputs["Base Color"])
            b.inputs["Metallic"].default_value = float(s.get("metal", 0.6))
            b.inputs["Roughness"].default_value = float(s.get("rough", 0.18))
        elif s.get("shelf"):
            files = _shelf_files(s["shelf"])
            used = s["shelf"]
            if (files is None or not files.get("colour")) and s.get("second"):
                files, used = _shelf_files(s["second"]), s["second"]
            if files is None or not files.get("colour"):
                notes.append(f"{name}: {s['shelf']} is not on the shelf — a flat colour stands in")
                b.inputs["Base Color"].default_value = (*s.get("rgb", [0.5, 0.5, 0.5]), 1.0)
            else:
                if s.get("tint"):
                    lvl = float(s.get("tint_level", 1.0))
                    im, mean = _tinted(files["colour"], [c * lvl for c in s["tint"]], f"{name}_colour", px)
                elif s.get("upkeep"):
                    # the house kit's weathering: "kept" is 0.96 of the colour as it came
                    f = house_kit.weathered([1.0, 1.0, 1.0], s["upkeep"])[0]
                    im = _load(files["colour"], True, px)
                    if abs(f - 1.0) > 1e-6:
                        import numpy as np
                        a = np.empty(im.size[0] * im.size[1] * 4, dtype=np.float32)
                        im.pixels.foreach_get(a)
                        a = a.reshape(-1, 4)
                        a[:, :3] *= f
                        im2 = bpy.data.images.new(f"{name}_colour", im.size[0], im.size[1], alpha=False, float_buffer=True)
                        im2.pixels.foreach_set(a.ravel())
                        im2.pack()
                        im = im2
                        log(f"surface {name}: weathered '{s['upkeep']}' x{f}")
                else:
                    im = _load(files["colour"], True, px)
                tx = nt.nodes.new("ShaderNodeTexImage")
                tx.image = im
                nt.links.new(tx.outputs["Color"], b.inputs["Base Color"])
                if files.get("normal"):
                    tn = nt.nodes.new("ShaderNodeTexImage")
                    tn.image = _load(files["normal"], False, px)
                    nm = nt.nodes.new("ShaderNodeNormalMap")
                    nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
                    nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
                if files.get("arm"):
                    ta = nt.nodes.new("ShaderNodeTexImage")
                    ta.image = _load(files["arm"], False, px)
                    sp = nt.nodes.new("ShaderNodeSeparateColor")
                    nt.links.new(ta.outputs["Color"], sp.inputs["Color"])
                    if s.get("rough") is None:
                        nt.links.new(sp.outputs["Green"], b.inputs["Roughness"])
                    else:
                        b.inputs["Roughness"].default_value = float(s["rough"])
                    if s.get("metal") is None:
                        nt.links.new(sp.outputs["Blue"], b.inputs["Metallic"])
                if s.get("metal") is not None:
                    b.inputs["Metallic"].default_value = float(s["metal"])
                if s.get("rough") is not None:
                    b.inputs["Roughness"].default_value = float(s["rough"])
                notes.append(f"{name}: {used} (CC0, the Libraries shelf)")
        else:
            b.inputs["Base Color"].default_value = (*s.get("rgb", [0.5, 0.5, 0.5]), 1.0)
            b.inputs["Metallic"].default_value = float(s.get("metal", 0.0))
            b.inputs["Roughness"].default_value = float(s.get("rough", 0.5))
        mats[name] = m
    for name, s in S.items():
        if s.get("same_as"):
            mats[name] = mats[s["same_as"]]
            tiles[name] = tiles[s["same_as"]]
    report["surfaces"] = notes
    return mats, tiles


# ------------------------------------------------------------------------------------------------ meshes
def make_objects(parts, mats, tiles, shift, d, coll):
    """Each part an object, its polygons welded; drawing (x, y, z) -> Blender (x - cx, -(y - cy), z)."""
    cx, cy = shift
    S = d["surfaces"]
    objs = {}
    for name, o in sorted(parts.objs.items()):
        polys = o["polys"]
        if not polys:
            continue
        verts, faces, uvs, mi, smooth = [], [], [], [], []
        slots = []
        for p in polys:
            base = len(verts)
            for v in p["pts"]:
                verts.append((v[0] - cx, -(v[1] - cy), v[2]))
            faces.append(list(range(base, base + len(p["pts"]))))
            m = mats[p["mat"]]
            if m not in slots:
                slots.append(m)
            mi.append(slots.index(m))
            t = tiles.get(p["mat"], 1.0)
            if S.get(p["mat"], {}).get("solar"):
                uvs.append([(u, v) for u, v in p["uv"]])
            elif S.get(p["mat"], {}).get("uv_turn") == 90:        # BUILD 128: a shelf picture whose boards run the other way
                uvs.append([(v / t, u / t) for u, v in p["uv"]])
            else:
                uvs.append([(u / t, v / t) for u, v in p["uv"]])
            smooth.append(bool(p.get("smooth")))
        me = bpy.data.meshes.new(name)
        me.from_pydata(verts, [], faces)
        uvl = me.uv_layers.new(name="UVMap")
        k = 0
        for pi, poly in enumerate(me.polygons):
            for j, li in enumerate(poly.loop_indices):
                uvl.data[li].uv = uvs[pi][j]
            poly.material_index = mi[pi]
            poly.use_smooth = smooth[pi]
            k += 1
        for m in slots:
            me.materials.append(m)
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
        bm.to_mesh(me)
        bm.free()
        me.update()
        ob = bpy.data.objects.new(name, me)
        coll.objects.link(ob)
        objs[name] = ob
    return objs


def bevel(objs, d):
    width = 0.012 * float(d.get("detail", {}).get("bevel", M.DEFAULT_BEVEL))
    for name, ob in objs.items():
        if not name.startswith(("walls_", "plinth_", "roof_", "tower", "sills", "doors", "seats", "floor_")):
            continue
        bv = ob.modifiers.new("bevel", "BEVEL")
        bv.width = width
        bv.segments = 2
        bv.limit_method = "ANGLE"
        bv.angle_limit = math.radians(35)
        try:
            bv.harden_normals = True
        except AttributeError:
            pass
        bv.use_clamp_overlap = True
        wn = ob.modifiers.new("wn", "WEIGHTED_NORMAL")
        wn.keep_sharp = True


def triangles_after(objs):
    dg = bpy.context.evaluated_depsgraph_get()
    n = 0
    for ob in objs.values():
        ev = ob.evaluated_get(dg)
        me = ev.to_mesh()
        n += sum(len(p.vertices) - 2 for p in me.polygons)
        ev.to_mesh_clear()
    return n


# ------------------------------------------------------------------------------------------------ pictures
def set_engine(sc):
    for e in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT", "CYCLES"):
        try:
            sc.render.engine = e
            break
        except TypeError:
            continue
    if sc.render.engine == "CYCLES":
        sc.cycles.samples = 48
        sc.cycles.device = "CPU"
    try:
        sc.eevee.taa_render_samples = 48
    except AttributeError:
        pass
    sc.view_settings.view_transform = "AgX" if "AgX" in [t.identifier for t in type(sc.view_settings).bl_rna.properties["view_transform"].enum_items] else "Filmic"
    return sc.render.engine


def ground(coll, size=120.0):
    me = bpy.data.meshes.new("pic_ground")
    s = size / 2
    me.from_pydata([(-s, -s, -0.005), (s, -s, -0.005), (s, s, -0.005), (-s, s, -0.005)], [], [(0, 1, 2, 3)])
    m = bpy.data.materials.new("pic_grass")
    b, nt = principled(m)
    b.inputs["Base Color"].default_value = (0.13, 0.19, 0.08, 1)
    b.inputs["Roughness"].default_value = 0.95
    me.materials.append(m)
    ob = bpy.data.objects.new("pic_ground", me)
    coll.objects.link(ob)
    return ob


def camera(sc, coll, name="pic_cam"):
    cam = bpy.data.objects.get(name)
    if cam is None:
        cam = bpy.data.objects.new(name, bpy.data.cameras.new(name))
        coll.objects.link(cam)
    sc.camera = cam
    return cam


def aim(cam, target):
    d = Vector(target) - cam.location
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def game_view(cam, target, yaw, pitch, fov, dist):
    """The game's camera: aim + (sin yaw cos pitch, sin pitch, cos yaw cos pitch) x dist in the engine's frame
    (x east, y up, z south) -> Blender (x, -z, y)."""
    y, p = math.radians(yaw), math.radians(pitch)
    off = Vector((math.sin(y) * math.cos(p), -math.cos(y) * math.cos(p), math.sin(p))) * dist
    cam.data.type = "PERSP"
    cam.data.sensor_fit = "VERTICAL"
    cam.data.angle_y = math.radians(fov)
    cam.location = Vector(target) + off
    aim(cam, target)


def render(sc, path):
    sc.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    log(f"picture {Path(path).name}")


def light_day(sc, coll):
    sun = bpy.data.objects.new("pic_sun", bpy.data.lights.new("pic_sun", "SUN"))
    coll.objects.link(sun)
    sun.data.energy = 3.6
    sun.data.angle = math.radians(1.5)
    sun.rotation_euler = (math.radians(48), 0, math.radians(-35))     # from the south-east, mid-morning
    w = sc.world or bpy.data.worlds.new("pic_world")
    sc.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.52, 0.62, 0.78, 1)
    bg.inputs[1].default_value = 0.9
    return sun


def light_night(sc, coll, report, d, shift, sun):
    sun.data.energy = 0.05
    sun.data.color = (0.6, 0.7, 1.0)
    bg = sc.world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.012, 0.016, 0.035, 1)
    bg.inputs[1].default_value = 1.0
    cx, cy = shift
    lamps = []
    warm = (1.0, 0.78, 0.5)
    for rm in report["rooms"]:
        if rm.get("floor", 0) == 1:
            continue
        xs = [p[0] for p in rm["poly"]]
        ys = [p[1] for p in rm["poly"]]
        lamps.append((rm["name"], (sum(xs) / len(xs), sum(ys) / len(ys), 1.9 if rm.get("floor", 0) == 0 else 7.6), warm,
                      float(d.get("night", {}).get("room_watts", 30.0))))
    hers = [w for w in report["windows"] if w.get("hers")]
    col = _hex(d.get("night", {}).get("hers_colour", "5ce6f0"))
    for w in hers:
        ox, oy = w["out"]
        lamps.append(("hers", (w["x"] - ox * 0.7, w["y"] - oy * 0.7, w["sill"] + w["height"] / 2), tuple(col),
                      float(d.get("night", {}).get("hers_watts", 400.0))))
        # and the map's own light just outside it (a lamp of the map, not of the house), if the drawing gives one
        o_out = d.get("night", {}).get("hers_outside")
        if o_out:
            lamps.append(("hers_outside", (w["x"] + ox * float(o_out.get("out_m", 0.6)), w["y"] + oy * float(o_out.get("out_m", 0.6)),
                                           float(o_out.get("z", 1.0))), tuple(col), float(o_out.get("watts", 60.0))))
    for name, (x, y, z), c, watts in lamps:
        L = bpy.data.lights.new(f"lamp_{name}", "POINT")
        L.energy = watts
        L.color = c
        L.shadow_soft_size = 0.3
        ob = bpy.data.objects.new(f"lamp_{name}", L)
        ob.location = (x - cx, -(y - cy), z)
        coll.objects.link(ob)
    log(f"night: {len(lamps)} lamps ({len(hers)} of the 'hers' colour)")


def pictures(objs, report, d, shift, out, opts):
    sc = bpy.context.scene
    eng = set_engine(sc)
    log(f"render engine {eng}")
    coll = bpy.data.collections.new("pictures")
    sc.collection.children.link(coll)
    for nm in (d.get("pictures") or {}).get("hide", []):        # BUILD 128: one of two states (e.g. shutters_shut) left out of the pictures
        if nm in objs:
            objs[nm].hide_render = True
            log(f"pictures: {nm} hidden (the model keeps it)")
    g = ground(coll)
    sun = light_day(sc, coll)
    cam = camera(sc, coll)
    box = report["box"]
    sx, sy, sz = box["size_m"]
    target = Vector((0.0, 0.0, float(opts.get("aim_up", 0.85))))
    sc.render.resolution_x, sc.render.resolution_y = 1600, 1000
    yaw, pitch, fov = float(opts.get("yaw", 10)), float(opts.get("pitch", 35)), float(opts.get("fov", 26))
    near = float(opts.get("dist", 24))
    fit = max(sx, sy) * float(opts.get("fit", 2.15))
    files = []
    # plan from straight above
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = max(sx * 1.6, sy * 1.6 * 1.6) / 1.0
    cam.location = (0, 0, 60)
    cam.rotation_euler = (0, 0, 0)
    render(sc, out / "plan_top.png")
    files.append("plan_top.png")
    game_view(cam, target, yaw, pitch, fov, fit)
    render(sc, out / "game_camera.png")
    files.append("game_camera.png")
    game_view(cam, target, yaw, pitch, fov, near)
    render(sc, out / "game_camera_near.png")
    files.append("game_camera_near.png")
    for nm, yw in (("south", 0), ("east", 90), ("north", 180), ("west", -90)):
        game_view(cam, Vector((0, 0, sz * 0.35)), yw, 12, 30, max(sx, sy) * 1.9)
        render(sc, out / f"{nm}.png")
        files.append(f"{nm}.png")
    if opts.get("beside") and Path(_abs(opts["beside"])).exists():
        bw, bd = [float(x) for x in opts.get("beside-size", "11,8").split(",")]
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(_abs(opts["beside"])))
        new = [o for o in bpy.data.objects if o not in before]
        roots = [o for o in new if o.parent is None]
        holder = bpy.data.objects.new("beside", None)
        coll.objects.link(holder)
        for o in roots:
            o.parent = holder
        bpy.context.view_layer.update()
        lo, hi = Vector((1e9,) * 3), Vector((-1e9,) * 3)
        for o in new:
            if o.type == "MESH":
                for c in o.bound_box:
                    w = o.matrix_world @ Vector(c)
                    lo = Vector(map(min, lo, w))
                    hi = Vector(map(max, hi, w))
        k = max(bw, bd) / max(hi.x - lo.x, hi.y - lo.y)            # the game's own fit: the longest ground side
        holder.scale = (k, k, k)
        holder.location = (sx / 2 + bw / 2 + 4.0 - (lo.x + hi.x) / 2 * k, -(lo.y + hi.y) / 2 * k, -lo.z * k)
        game_view(cam, Vector((bw / 2 + 2.0, 0, 0.85)), yaw, pitch, fov, fit * 1.35)
        render(sc, out / "beside.png")
        files.append("beside.png")
        for o in new + [holder]:
            bpy.data.objects.remove(o, do_unlink=True)
    light_night(sc, coll, report, d, shift, sun)
    game_view(cam, target, yaw, pitch, fov, fit)
    render(sc, out / "night.png")
    files.append("night.png")
    bpy.data.objects.remove(g, do_unlink=True)
    return files


# ------------------------------------------------------------------------------------------------ the run
def main():
    o = args()
    drawing = _abs(o["drawing"])
    out = _abs(o.get("out") or os.environ.get("FORGE_RUN_DIR") or "out/drawn_houses")
    out.mkdir(parents=True, exist_ok=True)
    d = M.load(drawing)
    hid = d.get("id", "house")
    log(f"drawing {drawing}")
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    parts, report, built = M.build(d)
    cx, cy = report["box"]["centre"]
    coll = bpy.data.collections.new(hid)
    bpy.context.scene.collection.children.link(coll)
    mats, tiles = make_materials(d, report["atlas"], report)
    objs = make_objects(parts, mats, tiles, (cx, cy), d, coll)
    bevel(objs, d)
    report["triangles_before_bevel"] = report["triangles"]
    report["triangles"] = triangles_after(objs)
    report["materials_in_model"] = sorted({m.name for ob in objs.values() for m in ob.data.materials})
    budget = int(d.get("export", {}).get("triangle_budget", 70000))
    log(f"{report['triangles']} triangles after bevel (budget {budget}); materials {report['materials_in_model']}")
    glb = out / f"{hid}.glb"
    for ob in bpy.data.objects:
        ob.select_set(ob.name in objs)
    kw = dict(filepath=str(glb), export_format="GLB", export_yup=True, export_apply=True, use_selection=True,
              export_draco_mesh_compression_enable=False)
    try:
        bpy.ops.export_scene.gltf(**kw, export_image_format="JPEG", export_jpeg_quality=90)
    except TypeError:
        bpy.ops.export_scene.gltf(**kw)
    report["glb"] = glb.name
    report["glb_mb"] = round(glb.stat().st_size / 1e6, 2)
    report["drawing"] = str(drawing)
    report["title"] = d.get("title", hid)
    report["axes"] = "glTF: +Y up, +Z = the drawing's +y (south): the front at turn 0 faces the map's south"
    report["origin"]["model_origin_in_drawing"] = [cx, cy, 0.0]
    bpy.ops.wm.save_as_mainfile(filepath=str(out / f"{hid}.blend"))
    report["pictures"] = pictures(objs, report, d, (cx, cy), out, o)
    report["report_file"] = f"{hid}_report.json"
    report["log"] = LOG
    (out / f"{hid}_report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    (out / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    res = {"glb": glb.name, "triangles": report["triangles"], "box": report["box"]["size_m"], "pictures": report["pictures"]}
    if o.get("game") and o.get("world-id"):
        from forge.threed import drawn_house_review as R
        r = R.to_review(out, o["game"], o["world-id"], o.get("who", "Claude Opus"))
        res["try"] = r["try"]
        res["checks"] = r["checks"]["lines"]
        report["review"] = r
        (out / f"{hid}_report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print("DRAWN_HOUSE " + json.dumps(res), flush=True)
    global result
    result = res


if __name__ == "__main__" and ("--drawing" in sys.argv):
    main()
