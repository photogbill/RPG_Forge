"""Strips under a moving light: each model seen from the front and from three-quarters, a sun carried across it (BUILD 104).

Blender, Cycles on the processor only (the graphics card is never asked for). Run with blender.run:
    args: --job <job.json>
job.json: {"out": <folder>, "size": 256, "samples": 24,
           "items": [{"name": "<id>", "variants": [["before", "<a.glb>"], ["A", "<b.glb>"]]}]}
Writes <out>/<name>/<label>_<view>_<light>.png; a frame already there is not rendered again (a run can be resumed).
A file STOP in <out> stops it after the frame in hand.
"""
import json
import math
import os
import sys
import time

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
job_path = argv[argv.index("--job") + 1]
job = json.load(open(job_path, encoding="utf-8"))
OUT = job["out"]
SIZE = int(job.get("size", 320))
SAMPLES = int(job.get("samples", 24))
LIGHTS = job.get("lights", [-65, 0, 65])                 # the sun's azimuth, degrees from the camera's side
VIEWS = job.get("views", {"front": 0, "three_quarter": 40, "close": 25})
os.makedirs(OUT, exist_ok=True)
logf = open(os.path.join(OUT, "render_log.txt"), "a", encoding="utf-8")


def say(*a):
    logf.write(time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a) + "\n")
    logf.flush()


def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "NONE"
    except Exception:  # noqa: BLE001
        pass
    sc.cycles.samples = SAMPLES
    sc.cycles.use_denoising = True
    try:
        sc.cycles.denoiser = "OPENIMAGEDENOISE"
        sc.cycles.denoising_use_gpu = False
    except Exception:  # noqa: BLE001
        pass
    sc.cycles.max_bounces = 4
    sc.render.resolution_x = SIZE
    sc.render.resolution_y = SIZE
    sc.render.film_transparent = False
    sc.view_settings.view_transform = "AgX" if "AgX" in [i.identifier for i in sc.view_settings.bl_rna.properties["view_transform"].enum_items] else "Filmic"
    w = bpy.data.worlds.new("w")
    w.use_nodes = True
    bg = w.node_tree.nodes.get("Background")
    bg.inputs[0].default_value = (0.55, 0.6, 0.7, 1)
    bg.inputs[1].default_value = 0.25
    sc.world = w
    return sc


def frame(objs):
    import numpy as np
    pts = []
    for o in objs:
        if o.type != "MESH":
            continue
        n = len(o.data.vertices)
        co = np.empty(n * 3, dtype=np.float32)
        o.data.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        M = np.array(o.matrix_world)
        pts.append(co @ M[:3, :3].T + M[:3, 3])
    P = np.concatenate(pts)
    lo = np.percentile(P, 0.5, axis=0)
    hi = np.percentile(P, 99.5, axis=0)
    return Vector(lo.tolist()), Vector(hi.tolist())


def render(variant_path, name, label):
    sc = fresh()
    bpy.ops.import_scene.gltf(filepath=variant_path)
    objs = list(sc.objects)
    lo, hi = frame(objs)
    ctr = (lo + hi) / 2
    rad = max((hi - lo).length / 2, 0.05)
    # ground: a plain grey floor so the thing stands somewhere and casts its shadow
    bpy.ops.mesh.primitive_plane_add(size=rad * 12, location=(ctr.x, ctr.y, lo.z))
    floor = sc.objects[-1] if sc.objects[-1].type == "MESH" else bpy.context.active_object
    m = bpy.data.materials.new("floor")
    m.use_nodes = True
    m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.32, 0.32, 0.3, 1)
    m.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.9
    floor.data.materials.append(m)
    cam_d = bpy.data.cameras.new("cam")
    cam_d.lens = 50
    cam = bpy.data.objects.new("cam", cam_d)
    sc.collection.objects.link(cam)
    sc.camera = cam
    sun_d = bpy.data.lights.new("sun", "SUN")
    sun_d.energy = 4.0
    sun_d.angle = math.radians(2.0)
    sun = bpy.data.objects.new("sun", sun_d)
    sc.collection.objects.link(sun)
    dist = rad / math.tan(math.radians(36.0) / 2) * 0.92
    for vname, az in VIEWS.items():
        a = math.radians(az)
        el = math.radians(12)
        # glTF's front (+Z) is Blender's -Y
        d = Vector((math.sin(a) * math.cos(el), -math.cos(a) * math.cos(el), math.sin(el)))
        aim = ctr
        dd = dist
        if vname == "close":                                 # a third of the thing, on its front face: the surface itself
            aim = Vector((ctr.x, lo.y, lo.z + (hi.z - lo.z) * 0.45))
            dd = dist * 0.38
        cam.location = aim + d * dd
        cam.rotation_euler = (aim - cam.location).to_track_quat("-Z", "Y").to_euler()
        for li, laz in enumerate(LIGHTS):
            f = os.path.join(OUT, name, f"{label}_{vname}_{li}.png")
            if os.path.exists(f):
                continue
            if os.path.exists(os.path.join(OUT, "STOP")):
                say("STOP found")
                return False
            sa = a + math.radians(laz)
            sel = math.radians(32)
            sd = Vector((math.sin(sa) * math.cos(sel), -math.cos(sa) * math.cos(sel), math.sin(sel)))
            sun.rotation_euler = (-sd).to_track_quat("-Z", "Y").to_euler()
            os.makedirs(os.path.dirname(f), exist_ok=True)
            sc.render.filepath = f
            t0 = time.time()
            bpy.ops.render.render(write_still=True)
            say(name, label, vname, li, f"{time.time() - t0:.1f}s")
    return True


for it in job["items"]:
    for label, path in it["variants"]:
        try:
            if not render(path, it["name"], label):
                sys.exit(0)
        except Exception as e:  # noqa: BLE001
            say("FAILED", it["name"], label, repr(e))
    open(os.path.join(OUT, it["name"], "DONE"), "w").write("done")
say("all done")
