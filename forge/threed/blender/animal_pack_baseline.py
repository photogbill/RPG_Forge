"""The pack animal itself, written as the forge writes a fitted animal (BUILD 102): its foot bones under their shipping
names, its clips under the game's names - so the animal check can measure the pack's own clips as the baseline every
fitted animal is judged against.

    <Blender's Python> animal_pack_baseline.py --pack <animal.gltf> --out <baseline.glb>
"""
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
ARGV = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]


def arg(n):
    return ARGV[ARGV.index(n) + 1]


def main():
    import animal_rig as R
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=arg("--pack"))
    for o in [o for o in bpy.data.objects if o.type == "MESH" and o.parent is None]:
        bpy.data.objects.remove(o)
    a = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    m = next(o for o in bpy.data.objects if o.type == "MESH")
    for b in a.data.bones:
        n = R.ship_name(b.name)
        if n and n != b.name:
            g = m.vertex_groups.get(b.name)
            b.name = n                       # renaming a bone renames its fcurves' paths and the vertex group
    for act in list(bpy.data.actions):
        nm = R.GAME_NAMES.get(R.clean(act.name), R.clean(act.name))
        t = a.animation_data.nla_tracks.new(); t.name = nm
        t.strips.new(nm, 0, act); t.mute = True
    a.animation_data.action = None
    import json
    import animal_shape as S
    a.data.pose_position = "REST"; bpy.context.view_layer.update()
    V, _ = R.mesh_arrays(m)
    a.data.pose_position = "POSE"
    sh = float(S.landmarks(V)["shoulder"][2] - V[:, 2].min())
    os.makedirs(os.path.dirname(os.path.abspath(arg("--out"))), exist_ok=True)
    with open(os.path.splitext(arg("--out"))[0] + ".fit.json", "w", encoding="utf-8") as f:
        json.dump({"shoulder_m": round(sh, 4), "pack": os.path.basename(arg("--pack")), "baseline": True}, f)
    bpy.ops.export_scene.gltf(filepath=arg("--out"), export_format="GLB", export_animation_mode="NLA_TRACKS",
                              export_force_sampling=True, export_optimize_animation_size=False,
                              export_draco_mesh_compression_enable=False)


if __name__ == "__main__":
    main()
    sys.stdout.flush()
    os._exit(0)
