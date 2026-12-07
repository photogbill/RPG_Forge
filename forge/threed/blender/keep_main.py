"""Blender: keep a model's main piece (BUILD 137) — a download that lays its spare parts beside the thing (a magazine and
a round beside a pistol) loses them, so the forge's loose-piece check does not hold it for parts that were never part of it.

    blender --background --factory-startup --python profile_boot.py -- --script keep_main.py -- <in.glb> <out.glb> [--margin 0.02]

The largest object (by its box) is the main piece; every object whose box does not touch the main piece's box (grown by
`margin` of its size) is removed. What was kept and removed is printed as one line `KEEP_MAIN {json}` and written to
result.json in the run's folder. Nothing here names a game.
"""
import json
import os
import sys
from pathlib import Path

import bpy  # noqa: E402  (Blender only)
from mathutils import Vector

argv = sys.argv[1:]
src, dst = Path(argv[0]), Path(argv[1])
margin = float(argv[argv.index("--margin") + 1]) if "--margin" in argv else 0.02
res = {"in": str(src), "out": str(dst), "ok": False, "kept": [], "removed": []}
try:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(src))
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]

    def box(o):
        pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
        lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        return lo, hi

    boxes = {o.name: box(o) for o in meshes}
    main = max(meshes, key=lambda o: (boxes[o.name][1] - boxes[o.name][0]).length)
    lo, hi = boxes[main.name]
    g = (hi - lo) * margin
    lo, hi = lo - g, hi + g
    for o in meshes:
        a, b = boxes[o.name]
        touches = all(a[i] <= hi[i] and b[i] >= lo[i] for i in range(3))
        (res["kept"] if touches else res["removed"]).append(o.name)
        if not touches:
            bpy.data.objects.remove(o, do_unlink=True)
    dst.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=str(dst), export_format="GLB")
    res["ok"] = dst.exists()
except Exception as ex:  # noqa: BLE001
    res["error"] = f"{type(ex).__name__}: {ex}"
print("KEEP_MAIN " + json.dumps(res), flush=True)
run_dir = os.environ.get("FORGE_RUN_DIR")
if run_dir:
    Path(run_dir, "result.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
