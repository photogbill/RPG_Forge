"""Give a four-legged animal's body the skeleton and motions of an animal from a motion pack (BUILD 102, route A).

    <Blender's Python> animal_rig.py --pack <animal.gltf> --body <body.glb> --out <moves.glb>
        [--weights pack|heat] [--clips Idle,Walk] [--rename Idle=stand,Walk=walk] [--fit-picture fit.npz]
    blender --background --python animal_rig.py -- <the same arguments>

The pack's own skeleton is fitted inside our body: the two bodies' landmarks (four feet, the legs at two heights,
shoulder, hip, back, belly, nose, head, neck, rump, tail tip) are found from their shapes alone, the pack animal's
surface is warped onto ours (a thin-plate warp between the landmarks, then a few rounds of nearest-surface pulls with
the displacements smoothed), and every joint moves with the surface around it. Our mesh is bound to those bones -
either with the pack animal's own painted weights carried across from its warped surface (`pack`, the default), or
with bone heat on a closed copy of our body (`heat`). The pack's clips then play as they are, bone by bone: each
bone turns from its rest exactly as the pack's bone turns from its own (in the armature's frame), and the body's
rise and sway are scaled by the shoulder heights.

What ships: the pack's deforming bones. The pole targets (no weights) are left out. The pack's foot bones are IK
helpers in the pack (no parent, named IK*/FF*), but they carry the paws and hooves, so they ship renamed and
re-parented: IKFrontLeg -> FrontFoot under FrontLowerLeg, FF -> FrontToe under FrontFoot (BackFoot, BackToe the same).
Their constant offset from the lower leg in every pack clip (measured) is why a plain parent keeps them where the pack
had them.

Prints FITTED <json> on success; writes <out> and <out>.json (the fit report). Exits 2 with HELD <why> when the body
cannot be fitted (not four feet on the floor, the head not found at one end).
"""
from __future__ import annotations

import json
import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import animal_shape as S  # noqa: E402

ARGV = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
DROP = ("PoleTarget",)                         # no weights, no use outside the pack's own rig
RENAME = {"IKFrontLeg": "FrontFoot", "FF": "FrontToe", "IKBackLeg": "BackFoot", "FFB": "BackToe"}
PARENT = {"FrontFoot": "FrontLowerLeg", "FrontToe": "FrontFoot", "BackFoot": "BackLowerLeg", "BackToe": "BackFoot"}


def arg(name, default=None):
    if name in ARGV:
        return ARGV[ARGV.index(name) + 1]
    return default


def ship_name(n: str) -> str | None:
    if n.startswith(DROP):
        return None
    base, dot, side = n.partition(".")
    return RENAME.get(base, base) + (dot + side if dot else "")


def clean(name: str) -> str:
    for tail in ("_AnimalArmature", "_Armature"):
        if name.endswith(tail):
            return name[: -len(tail)]
    return name


def mesh_arrays(o):
    dg = bpy.context.evaluated_depsgraph_get()
    e = o.evaluated_get(dg)
    me = e.to_mesh()
    me.calc_loop_triangles()
    mw = np.array(e.matrix_world)
    V = np.array([v.co[:] for v in me.vertices], float)
    V = V @ mw[:3, :3].T + mw[:3, 3]
    F = np.array([t.vertices[:] for t in me.loop_triangles], int)
    e.to_mesh_clear()
    return V, F


def set_coords(o, V):
    mw_inv = np.array(o.matrix_world.inverted())
    L = V @ mw_inv[:3, :3].T + mw_inv[:3, 3]
    o.data.vertices.foreach_set("co", L.astype(np.float32).ravel())
    o.data.update()


def main() -> int:
    t0 = time.time()
    pack, body, out = arg("--pack"), arg("--body"), arg("--out")
    weights = arg("--weights", "heat")
    only = [c for c in (arg("--clips") or "").split(",") if c]
    rename = dict(GAME_NAMES)
    rename.update(dict(kv.split("=", 1) for kv in (arg("--rename") or "").split(",") if "=" in kv))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene

    # ---------------------------------------------------------------- the pack animal
    bpy.ops.import_scene.gltf(filepath=pack)
    src = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    pm = next(o for o in bpy.data.objects if o.type == "MESH" and o.parent == src)
    for o in [o for o in bpy.data.objects if o.type == "MESH" and o.parent is None]:
        bpy.data.objects.remove(o)                       # the pack's stray sphere
    src.data.pose_position = "REST"
    bpy.context.view_layer.update()
    PV, PF = mesh_arrays(pm)
    acts = [a for a in bpy.data.actions]
    have = set(bpy.data.objects.keys())

    # ---------------------------------------------------------------- our body
    # the body's vertices are welded where its file split them for the texture's seams: split, the two copies of a seam
    # vertex are weighted apart by a hair and the seam opens in motion as a white crack
    bpy.ops.import_scene.gltf(filepath=body, merge_vertices=True)
    ours = [o for o in bpy.data.objects if o.name not in have and o.type == "MESH"]
    if not ours:
        print("HELD the body file has no mesh"); return 2
    for o in ours:                                        # apply transforms so the mesh is in metres, at the origin
        o.select_set(True)
    bpy.context.view_layer.objects.active = ours[0]
    if len(ours) > 1:
        bpy.ops.object.join()
    bm = bpy.context.view_layer.objects.active
    bm.parent = None
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for o in [o for o in bpy.data.objects if o.name not in have and o.type == "EMPTY"]:
        bpy.data.objects.remove(o)
    welded = weld(bm)
    BV, BF = mesh_arrays(bm)

    try:
        Pa, Pb = S.landmarks(PV), S.landmarks(BV)
    except S.ShapeError as ex:
        print(f"HELD {ex}"); return 2
    keys, A, B = S.matched(Pa, Pb)
    warp = S.tps_fit(A, B, reg=1e-3)
    W = warp(PV)
    R = S.refine(W, BV)
    size = float(np.linalg.norm(BV.max(0) - BV.min(0)))
    field_at = R - W

    def move(points):
        P = np.asarray(points, float)
        Wp = warp(P)
        return Wp + S.smooth_field(Wp, W, field_at, 0.04 * size)

    if arg("--fit-picture"):
        np.savez(arg("--fit-picture"), PV=PV, PF=PF, W=W, R=R, BV=BV, BF=BF, A=A, B=B, keys=np.array(keys))

    # ---------------------------------------------------------------- the skeleton that ships
    sb = src.data.bones
    smw = np.array(src.matrix_world)
    names = [b.name for b in sb if ship_name(b.name)]
    heads = np.array([(src.matrix_world @ b.head_local)[:] for b in sb if b.name in names])
    tails = np.array([(src.matrix_world @ b.tail_local)[:] for b in sb if b.name in names])
    zax = np.array([(src.matrix_world.to_3x3() @ b.matrix_local.to_3x3().col[2])[:] for b in sb if b.name in names])
    eps = 0.02 * (PV.max(0) - PV.min(0)).max()
    nh, nt, nz = move(heads), move(tails), move(heads + eps * zax) - move(heads)
    # left and right agree: mirror each pair and average
    idx = {n: i for i, n in enumerate(names)}
    for n, i in idx.items():
        for a, b_ in ((".L", ".R"),):
            if n.endswith(a) and n[:-2] + b_ in idx:
                j = idx[n[:-2] + b_]
                for arr in (nh, nt):
                    m = (arr[i] + arr[j] * np.array([-1, 1, 1])) / 2
                    arr[i] = m; arr[j] = m * np.array([-1, 1, 1])
                zi = (nz[i] + nz[j] * np.array([-1, 1, 1])) / 2
                nz[i] = zi; nz[j] = zi * np.array([-1, 1, 1])
    for n, i in idx.items():                      # bones on the middle line stay on it
        if not (n.endswith(".L") or n.endswith(".R")):
            nh[i, 0] = nt[i, 0] = 0.0
    arm_data = bpy.data.armatures.new("AnimalSkeleton")
    arm = bpy.data.objects.new("AnimalSkeleton", arm_data)
    scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    for o in bpy.data.objects:
        o.select_set(o == arm)
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_data.edit_bones
    painted = set()                                       # the bones the pack animal's own skin is painted to
    for v in pm.data.vertices:
        for g in v.groups:
            if g.weight > 1e-4:
                painted.add(pm.vertex_groups[g.group].name)
    for n in names:
        i = idx[n]
        b = eb.new(ship_name(n))
        b.head, b.tail = Vector(nh[i]), Vector(nt[i])
        if (b.tail - b.head).length < 1e-4:
            b.tail = b.head + Vector((0, 0, 0.01 * size))
        b.align_roll(Vector(nz[i]))
        b.use_deform = n in painted                        # the root (Body) carries the clip's travel, never skin
    for n in names:
        sp = sb[n].parent
        me = eb[ship_name(n)]
        base = ship_name(n).split(".")[0]
        side = "." + ship_name(n).split(".")[1] if "." in ship_name(n) else ""
        if base in PARENT:
            me.parent = eb[PARENT[base] + side]
        elif sp is not None and ship_name(sp.name):
            me.parent = eb[ship_name(sp.name)]
        me.use_connect = False
    bpy.ops.object.mode_set(mode="OBJECT")

    # ---------------------------------------------------------------- binding
    bm.parent = arm
    mod = bm.modifiers.new("Armature", "ARMATURE")
    mod.object = arm
    bind_note = ""
    if weights == "heat":
        for vox in [int(arg("--voxels", "90")), 60, 140, 45]:
            bind_note = bind_heat(bm, arm, vox)
            if "failed" not in bind_note:
                break
    else:
        bind_note = bind_from_pack(bm, pm, R)
    if "failed" in bind_note:
        print(f"HELD {bind_note}"); return 2
    gate = gate_weights(bm, arm)
    tidy_weights(bm)
    gate["edges_cut_between_parts"] = split_fused(bm) if arg("--split", "off") == "on" else 0
    if gate["edges_cut_between_parts"]:
        for o in bpy.data.objects:
            o.select_set(o == bm)
        bpy.context.view_layer.objects.active = bm
        bpy.ops.object.mode_set(mode="WEIGHT_PAINT")
        bpy.ops.object.vertex_group_normalize_all(lock_active=False)
        bpy.ops.object.mode_set(mode="OBJECT")

    # ---------------------------------------------------------------- the clips, bone by bone
    src.data.pose_position = "POSE"
    s_rest = {b.name: b.matrix_local.copy() for b in sb}
    t_rest = {b.name: b.matrix_local.copy() for b in arm_data.bones}
    t_par = {b.name: (b.parent.name if b.parent else None) for b in arm_data.bones}
    order = [b.name for b in arm_data.bones]              # parents before children
    order.sort(key=lambda n: len(arm_data.bones[n].parent_recursive))
    src_of = {ship_name(n): n for n in names}
    k = float((Pb["shoulder"][2] - BV[:, 2].min()) / (Pa["shoulder"][2] - PV[:, 2].min()))
    root = next(n for n in order if t_par[n] is None and src_of[n] == "Body") if "Body" in src_of.values() else order[0]
    if not arm.animation_data:
        arm.animation_data_create()
    made = {}
    base_pose = None
    fps = scene.render.fps
    feet_fix = arg("--feet", "on") != "off"
    tail_damp = float(arg("--tail", "1.0"))          # < 1: the tail swings less than the pack's (a tail grown onto a leg)
    leg_ratio = {}
    for nm in ("FrontUpperLeg.L", "FrontLowerLeg.L", "BackUpperLeg.L", "BackLowerLeg.L", "BackLeg.L"):
        if nm in t_rest:
            ft = nm.replace("UpperLeg", "LowerLeg").replace("LowerLeg", "Foot") if "LowerLeg" in nm else None
            leg_ratio[nm] = round(arm_data.bones[nm].length / sb[src_of[nm]].length / k, 3) if sb[src_of[nm]].length else None
    def chain(names_, bones, sm):
        return sum((bones[a].head_local - bones[b].head_local).length for a, b in zip(names_, names_[1:]))
    for side_ in (".L",):
        for fb in ("Front", "Back"):
            t_names = [f"{fb}UpperLeg{side_}", f"{fb}LowerLeg{side_}", f"{fb}Foot{side_}"]
            s_names = [src_of[x] for x in t_names]
            leg_ratio[fb + "_chain_vs_k"] = round(chain(t_names, arm_data.bones, None) / chain(s_names, sb, None) / k, 3)
    chains = [v for kk, v in leg_ratio.items() if kk.endswith("_chain_vs_k") and v]
    k_move = k * (sum(chains) / len(chains) if chains else 1.0)   # strides and the body's travel scale with the legs
    kids = {n: [m for m in order if t_par[m] == n] for n in order}
    LEGS = [l for l in ((f"FrontUpperLeg{s_}", f"FrontLowerLeg{s_}", f"FrontFoot{s_}") for s_ in (".L", ".R"))] + \
           [l for l in ((f"BackUpperLeg{s_}", f"BackLowerLeg{s_}", f"BackFoot{s_}") for s_ in (".L", ".R"))]
    for act in acts:
        cname = clean(act.name)
        if only and cname not in only:
            continue
        src.animation_data.action = act
        f0, f1 = int(round(act.frame_range[0])), int(round(act.frame_range[1]))
        new = bpy.data.actions.new(rename.get(cname, cname))
        new.use_fake_user = True
        arm.animation_data.action = new
        frames = list(range(f0, f1 + 1))
        smat = []
        for f in frames:
            scene.frame_set(f)
            smat.append({n: src.pose.bones[src_of[n]].matrix.copy() for n in order})
        targets = {}
        if feet_fix:
            for leg in LEGS:
                if all(b_ in t_rest for b_ in leg):
                    sr = s_rest[src_of[leg[2]]].translation
                    targets[leg] = [t_rest[leg[2]].translation + (sm[leg[2]].translation - sr) * k_move for sm in smat]
            if cname in GAIT_CLIPS and targets:
                lock_stance(targets, t_rest, 1.0 / fps, float(Pb["shoulder"][2] - BV[:, 2].min()))
        for fi, f in enumerate(frames):
            posed = {}
            for n in order:
                sm = smat[fi][n]
                D = (sm.to_3x3() @ s_rest[src_of[n]].to_3x3().inverted())
                if tail_damp < 1.0 and n.startswith("Tail"):
                    D = Matrix.Identity(3).to_quaternion().slerp(D.to_quaternion(), tail_damp).to_matrix()
                rot = D @ t_rest[n].to_3x3()
                p = t_par[n]
                if p is None:
                    dpos = (sm.translation - s_rest[src_of[n]].translation) * k_move
                    pos = t_rest[n].translation + dpos
                else:
                    pos = posed[p] @ (t_rest[p].inverted() @ t_rest[n]).translation
                M = rot.to_4x4(); M.translation = pos
                posed[n] = M
            for leg, tr in targets.items():
                reach(posed, leg, tr[fi], kids)
            if cname in ("Idle",) and fi == 0:
                base_pose = {n: m_.copy() for n, m_ in posed.items()}
            key_frame(arm, posed, order, t_par, t_rest, f - f0)
        made[new.name] = {"from": cname, "frames": f1 - f0 + 1, "seconds": round((f1 - f0) / fps, 3),
                          "loop": not cname.startswith(("Death", "Attack", "Gallop_Jump", "Jump", "Idle_HitReact"))}
    rests = [r_ for r_ in (arg("--rest") or "").split(",") if r_]
    if rests and base_pose is not None:
        made.update(rest_moves(arm, base_pose, order, t_par, t_rest, kids, rests, arg("--lie", "sphinx"), Pb, BV, fps))
    src.animation_data.action = None
    arm.animation_data.action = None
    for o in [src, pm]:
        bpy.data.objects.remove(o)
    for a in acts:
        bpy.data.actions.remove(a)
    # rest pose for export, every action exported
    for pb in arm.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    for a in bpy.data.actions:
        trk = arm.animation_data.nla_tracks.new(); trk.name = a.name
        trk.strips.new(a.name, 0, a)
        trk.mute = True
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_animation_mode="NLA_TRACKS",
                              export_apply=False, export_skins=True, export_yup=True,
                              export_draco_mesh_compression_enable=False, export_force_sampling=True,
                              export_frame_range=False, export_optimize_animation_size=False)
    rep = {"pack": os.path.basename(pack), "weights": weights, "bind": bind_note, "gate": gate, "welded_vertices": welded, "bones": sorted(t_rest),
           "clips": made, "scale_k": round(k, 5), "move_k": round(k_move, 5), "leg_ratio": leg_ratio, "landmarks": keys, "seconds": round(time.time() - t0, 1),
           "shoulder_m": round(float(Pb["shoulder"][2] - BV[:, 2].min()), 4)}
    with open(os.path.splitext(out)[0] + ".fit.json", "w", encoding="utf-8") as f:
        json.dump(rep, f, indent=1)
    print("FITTED " + json.dumps({k_: rep[k_] for k_ in ("pack", "weights", "seconds", "scale_k")}))
    return 0


GAIT_CLIPS = ("Walk", "Gallop")
# the game's names for the pack's clips (one sheet for every animal); a pack clip not named here keeps its own name
GAME_NAMES = {"Idle": "stand", "Idle_2": "stand_2", "Idle_Headlow": "head_low", "Idle_2_HeadLow": "head_low",
              "Eating": "eat", "Walk": "walk", "Gallop": "run", "Gallop_Jump": "jump", "Attack": "strike",
              "Attack_Headbutt": "strike", "Attack_Kick": "strike_2", "Idle_HitReact1": "hit", "Idle_HitReact2": "hit_2",
              "Death": "fall", "Jump_toIdle": "land", "Jump_ToIdle": "land"}
SWING_LIFT = 0.07          # ◆ a walking dog's paw clears the ground by about this much of its shoulder height


def key_frame(arm, posed, order, t_par, t_rest, frame):
    for n in order:
        p = t_par[n]
        local = t_rest[n] if p is None else (t_rest[p].inverted() @ t_rest[n])
        parent_pose = Matrix.Identity(4) if p is None else posed[p]
        basis = local.inverted() @ parent_pose.inverted() @ posed[n]
        pb = arm.pose.bones[n]
        pb.matrix_basis = basis
        pb.keyframe_insert("location", frame=frame)
        pb.rotation_mode = "QUATERNION"
        pb.keyframe_insert("rotation_quaternion", frame=frame)


def rest_moves(arm, base, order, t_par, t_rest, kids, rests, lie_style, Pb, BV, fps) -> dict:
    """Keyed rest moves the pack does not have (BUILD 102 part 4), on the pack's own bone names: `sit` (the rump down,
    the front legs straight, the head kept level) and `lie` (the belly on the floor - front legs forward as a dog or cat
    lies, `sphinx`, or folded under as cattle lie, `tuck`), each with a way down from the stand and a way up, and the
    held pose breathing. Feet are placed by the same reach as the clips; the stand's first frame is the start."""
    floor = float(BV[:, 2].min())
    sh = float(Pb["shoulder"][2] - floor)
    belly = float(Pb["belly_mid"][2] - floor)
    side = (".L", ".R")
    legs = {"front": [(f"FrontUpperLeg{s_}", f"FrontLowerLeg{s_}", f"FrontFoot{s_}") for s_ in side],
            "back": [(f"BackUpperLeg{s_}", f"BackLowerLeg{s_}", f"BackFoot{s_}") for s_ in side]}
    if not all(b in base for g in legs.values() for l in g for b in l):
        return {}
    def mid(a, b):
        return (base[a].translation + base[b].translation) / 2
    shoulder = mid("FrontUpperLeg.L", "FrontUpperLeg.R")
    hip = mid("BackUpperLeg.L", "BackUpperLeg.R")
    trunk = abs(hip.y - shoulder.y)
    flen = sum((base[a].translation - base[b].translation).length for a, b in (("FrontUpperLeg.L", "FrontLowerLeg.L"), ("FrontLowerLeg.L", "FrontFoot.L")))
    out = {}

    def pose(kind, u, breath=0.0):
        P = {n: m.copy() for n, m in base.items()}
        if kind == "sit":
            drop = 0.62 * (hip.z - floor)
            a = math.asin(min(0.85, drop / max(trunk, 1e-6))) * u
            R = Matrix.Rotation(-a, 4, "X")
            T = Matrix.Translation(shoulder) @ R @ Matrix.Translation(-shoulder)
            for n in P:
                P[n] = T @ P[n]
            neck = next((n for n in ("Neck1", "Neck") if n in P), None)
            if neck:
                _turn(P, neck, Matrix.Rotation(a * 0.75, 4, "X").to_quaternion(), P[neck].translation.copy(), kids)
            hip_now = (P["BackUpperLeg.L"].translation + P["BackUpperLeg.R"].translation) / 2
            for leg in legs["back"]:
                f0 = base[leg[2]].translation
                tgt = Vector((f0.x * 1.1, hip_now.y - 0.12 * trunk, f0.z))
                reach(P, leg, f0.lerp(tgt, u), kids, base[leg[2]].to_3x3())
            for leg in legs["front"]:
                reach(P, leg, base[leg[2]].translation.copy(), kids, base[leg[2]].to_3x3())
        else:                                   # lie
            dz = -0.85 * belly * u
            T = Matrix.Translation(Vector((0, 0, dz)))
            for n in P:
                P[n] = T @ P[n]
            for leg in legs["front"]:
                f0 = base[leg[2]].translation
                if lie_style == "tuck":
                    tgt = Vector((f0.x * 0.8, f0.y + 0.35 * flen, f0.z + 0.08 * sh))
                else:
                    tgt = Vector((f0.x, f0.y - 0.45 * flen, f0.z))
                reach(P, leg, f0.lerp(tgt, u), kids, base[leg[2]].to_3x3())
            for leg in legs["back"]:
                f0 = base[leg[2]].translation
                tgt = Vector((f0.x * 1.35, hip.y - 0.3 * trunk, f0.z))
                reach(P, leg, f0.lerp(tgt, u), kids, base[leg[2]].to_3x3())
        if breath:
            torso = next((n for n in ("Torso2", "Torso") if n in P), None)
            if torso:
                _turn(P, torso, Matrix.Rotation(breath, 4, "X").to_quaternion(), P[torso].translation.copy(), kids)
        return P

    def ease(x):
        return x * x * (3 - 2 * x)
    for kind in rests:
        if kind not in ("sit", "lie"):
            continue
        n_in = int(1.2 * fps)
        for name, us in ((f"{kind}_down", [ease(i / n_in) for i in range(n_in + 1)]),
                         (f"{kind}_up", [ease(1 - i / n_in) for i in range(n_in + 1)])):
            act = bpy.data.actions.new(name); act.use_fake_user = True
            arm.animation_data.action = act
            for f, u in enumerate(us):
                key_frame(arm, pose(kind, u), order, t_par, t_rest, f)
            out[name] = {"from": "keyed by the forge", "frames": len(us), "seconds": round((len(us) - 1) / fps, 3), "loop": False}
        n = int(3.0 * fps)
        act = bpy.data.actions.new(kind); act.use_fake_user = True
        arm.animation_data.action = act
        for f in range(n + 1):
            key_frame(arm, pose(kind, 1.0, breath=math.radians(1.2) * math.sin(2 * math.pi * f / n)), order, t_par, t_rest, f)
        out[kind] = {"from": "keyed by the forge", "frames": n + 1, "seconds": 3.0, "loop": True}
    return out


def lock_stance(targets, t_rest, dt, shoulder):
    """Feet that do not skate: a gait played in place carries each planted foot back at one ground speed. Where the
    pack's foot drifts while planted, its planted stretch is laid on a straight line at that speed, on the floor, and
    eased into the swing at both ends. Changes the targets in place."""
    legs = list(targets)
    n = len(targets[legs[0]])
    m = n - 1 if n > 2 and (targets[legs[0]][0] - targets[legs[0]][-1]).length < 1e-4 else n   # a loop repeats frame 0
    vel_all = []
    stance = {}
    for leg in legs:
        T = targets[leg]
        vb = [(T[(i + 1) % m].y - T[(i - 1) % m].y) / (2 * dt) for i in range(m)]
        top = max(vb) if max(vb) > 0 else 1.0
        floor_z = t_rest[leg[2]].translation.z
        st = [vb[i] > 0.25 * top and T[i].z < floor_z + 0.06 * shoulder for i in range(m)]
        stance[leg] = st
        vel_all += [vb[i] for i in range(m) if st[i]]
    if not vel_all:
        return
    vel_all.sort()
    v = vel_all[len(vel_all) // 2]
    for leg in legs:
        T, st = targets[leg], stance[leg]
        floor_z = t_rest[leg[2]].translation.z
        if all(st) or not any(st):
            continue
        start = next(i for i in range(m) if st[i] and not st[(i - 1) % m])
        i, runs, cur = start, [], []
        for _ in range(m):
            if st[i]:
                cur.append(i)
            elif cur:
                runs.append(cur); cur = []
            i = (i + 1) % m
        if cur:
            runs.append(cur)
        new = {j: T[j].copy() for j in range(m)}
        for run in runs:
            if len(run) < 3:
                continue
            mid = run[len(run) // 2]
            for kk, j in enumerate(run):
                new[j] = Vector((T[mid].x, T[mid].y + v * (kk - len(run) // 2) * dt, floor_z))
            # the swing either side takes up the difference, fading out over three frames
            for end, step in ((run[-1], 1), (run[0], -1)):
                off = new[end] - T[end]
                for q, w in ((1, 0.75), (2, 0.45), (3, 0.2)):
                    j = (end + step * q) % m
                    if not st[j]:
                        new[j] = new[j] + off * w
                        new[j].z = max(new[j].z, floor_z)
        # a paw that clears the ground: over each swing the foot rises at least SWING_LIFT x the shoulder height
        swings, cur = [], []
        i = start
        for _ in range(m):
            if not st[i]:
                cur.append(i)
            elif cur:
                swings.append(cur); cur = []
            i = (i + 1) % m
        if cur:
            swings.append(cur)
        for sw in swings:
            top = max(new[j].z for j in sw) - floor_z
            need = SWING_LIFT * shoulder - top
            if need > 0:
                for kk, j in enumerate(sw):
                    u = (kk + 1) / (len(sw) + 1)
                    new[j] = new[j] + Vector((0, 0, need * math.sin(math.pi * u)))
        for j in range(m):
            T[j] = new[j]
        if m < n:
            T[-1] = T[0].copy()


def _subtree(n, kids):
    out = [n]
    for c in kids.get(n, []):
        out += _subtree(c, kids)
    return out


def _turn(posed, n, q, pivot, kids):
    """Turn bone n (and everything under it) by the world rotation q about the point pivot."""
    T = Matrix.Translation(pivot) @ q.to_matrix().to_4x4() @ Matrix.Translation(-pivot)
    for m in _subtree(n, kids):
        posed[m] = T @ posed[m]


def reach(posed, leg, target, kids, foot_turn=None):
    """Two-bone reach in the leg's own bending plane: the upper bone and the lower bone (with the foot, held at its
    constant offset) are turned so the foot's head lands on target; the foot keeps the turn it had in the clip."""
    up, lo, ft = leg
    keep = (foot_turn if foot_turn is not None else posed[ft].to_3x3()).copy()
    A = posed[up].translation.copy()
    B = posed[lo].translation.copy()
    C = posed[ft].translation.copy()
    a, b = (B - A).length, (C - B).length
    d = (target - A).length
    if a < 1e-9 or b < 1e-9 or d < 1e-9:
        return
    d = min(d, (a + b) * 0.999)
    d = max(d, abs(a - b) * 1.001)
    n = (B - A).cross(C - B)
    if n.length < 1e-9:
        n = (B - A).cross(Vector((1, 0, 0)))
    n.normalize()
    to_t = (target - A).normalized()
    cos_a = (a * a + d * d - b * b) / (2 * a * d)
    ang = math.acos(max(-1.0, min(1.0, cos_a)))
    side = n.cross(to_t).normalized()
    # the knee goes to the same side of the line from hip to target as it was
    if (B - A).dot(side) < 0:
        side = -side
    B2 = A + to_t * (a * math.cos(ang)) + side * (a * math.sin(ang))
    _turn(posed, up, (B - A).rotation_difference(B2 - A), A, kids)
    B = posed[lo].translation.copy()
    C = posed[ft].translation.copy()
    _turn(posed, lo, (C - B).rotation_difference(A + (target - A).normalized() * d - B), B, kids)
    # the foot keeps the world turn the clip gave it
    M = keep.to_4x4()
    M.translation = posed[ft].translation
    delta = M @ posed[ft].inverted()
    for m in _subtree(ft, kids):
        posed[m] = (Matrix.Translation(posed[ft].translation) @ delta.to_3x3().to_4x4() @
                    Matrix.Translation(-posed[ft].translation)) @ posed[m] if m != ft else M


def bind_from_pack(bm, pm, R) -> str:
    """The pack animal's own weights, carried from its surface warped onto ours to our nearest surface."""
    proxy = pm.copy(); proxy.data = pm.data.copy()
    bpy.context.scene.collection.objects.link(proxy)
    proxy.parent = None
    proxy.modifiers.clear()
    proxy.matrix_world = Matrix.Identity(4)
    set_coords(proxy, R)
    for g in list(proxy.vertex_groups):
        nn = ship_name(g.name)
        if nn is None:
            proxy.vertex_groups.remove(g)
        else:
            g.name = nn
    for g in proxy.vertex_groups:
        if g.name not in bm.vertex_groups:
            bm.vertex_groups.new(name=g.name)
    dt = bm.modifiers.new("weights", "DATA_TRANSFER")
    dt.object = proxy
    dt.use_vert_data = True
    dt.data_types_verts = {"VGROUP_WEIGHTS"}
    dt.vert_mapping = "POLYINTERP_NEAREST"
    dt.layers_vgroup_select_src = "ALL"
    dt.layers_vgroup_select_dst = "NAME"
    bpy.context.view_layer.objects.active = bm
    bpy.ops.object.modifier_move_to_index(modifier="weights", index=0)
    bpy.ops.object.modifier_apply(modifier="weights")
    bpy.data.objects.remove(proxy)
    return "the pack's own weights, carried across from its surface warped onto ours"


def bind_heat(bm, arm, voxels: int = 90) -> str:
    proxy = bm.copy(); proxy.data = bm.data.copy()
    bpy.context.scene.collection.objects.link(proxy)
    proxy.modifiers.clear(); proxy.vertex_groups.clear()
    dims = max(bm.dimensions)
    r = proxy.modifiers.new("remesh", "REMESH"); r.mode = "VOXEL"; r.voxel_size = dims / float(voxels)
    bpy.context.view_layer.objects.active = proxy
    bpy.ops.object.modifier_apply(modifier="remesh")
    # bone heat finds no solution on a small body (a cat is a quarter of a metre): weigh a copy made 20 times larger
    big = 20.0
    arm2 = arm.copy(); arm2.data = arm.data.copy()
    bpy.context.scene.collection.objects.link(arm2)
    for o in (proxy, arm2):
        o.scale = (big, big, big)
        o.location = (0, 0, 0)
    for o in bpy.data.objects:
        o.select_set(o in (proxy, arm2))
    bpy.context.view_layer.objects.active = arm2
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    r_ = bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    proxy.parent = None
    proxy.modifiers.clear()
    proxy.scale = (1 / big, 1 / big, 1 / big)
    for o in bpy.data.objects:
        o.select_set(o == proxy)
    bpy.context.view_layer.objects.active = proxy
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    bpy.data.objects.remove(arm2)
    print("HEAT", r_, len(proxy.vertex_groups), len(proxy.data.vertices), sum(1 for v in proxy.data.vertices if len(v.groups)))
    ok = len(proxy.vertex_groups) > 0 and any(len(v.groups) for v in proxy.data.vertices[:200])
    if not ok:
        bpy.data.objects.remove(proxy)
        return f"bone heat failed on the closed copy ({voxels} voxels across)"
    # smooth on the closed copy, where the surface is one clean piece: the body's own mesh is often many pieces (fur
    # tufts, seams), and smoothing there cannot reach across them
    for o in bpy.data.objects:
        o.select_set(o == proxy)
    bpy.context.view_layer.objects.active = proxy
    bpy.ops.object.mode_set(mode="WEIGHT_PAINT")
    bpy.ops.object.vertex_group_smooth(group_select_mode="ALL", factor=0.5, repeat=int(arg("--proxy-smooth", "4")))
    bpy.ops.object.mode_set(mode="OBJECT")
    for g in proxy.vertex_groups:
        if g.name not in bm.vertex_groups:
            bm.vertex_groups.new(name=g.name)
    dt = bm.modifiers.new("weights", "DATA_TRANSFER")
    dt.object = proxy; dt.use_vert_data = True; dt.data_types_verts = {"VGROUP_WEIGHTS"}
    dt.vert_mapping = "POLYINTERP_NEAREST"; dt.layers_vgroup_select_src = "ALL"; dt.layers_vgroup_select_dst = "NAME"
    bpy.context.view_layer.objects.active = bm
    bpy.ops.object.modifier_move_to_index(modifier="weights", index=0)
    bpy.ops.object.modifier_apply(modifier="weights")
    bpy.data.objects.remove(proxy)
    return f"bone heat on a closed copy of the body ({voxels} voxels across), carried to the body"


def weld(bm) -> int:
    """Vertices at one place become one vertex (the texture keeps its seams: UVs live on the corners, not the vertices)."""
    import bmesh
    b = bmesh.new()
    b.from_mesh(bm.data)
    n0 = len(b.verts)
    size = max(bm.dimensions)
    bmesh.ops.remove_doubles(b, verts=b.verts, dist=1e-5 * size)
    n = n0 - len(b.verts)
    b.to_mesh(bm.data)
    b.free()
    bm.data.update()
    return n


def part_of(bone: str) -> str:
    """Which free-moving part a bone belongs to: the tail, one of the four legs, or the trunk (head and neck included)."""
    base = bone.split(".")[0]
    side = bone.split(".")[1] if "." in bone else ""
    if base.startswith("Tail"):
        return "tail"
    if base.startswith("Front") and base != "FrontShoulder":
        return "front" + side
    if base.startswith("Back") and base not in ("Back", "BackShoulder"):
        return "back" + side
    return "trunk"


def split_fused(bm) -> int:
    """An image-to-3D body often has its tail grown onto a hind leg, or two legs grown together: one surface across two
    parts that move apart. In motion that surface tears into long slivers. The mesh is cut along the line where one
    part's skin meets the other's (only between two free parts - a leg and the tail, two legs - never a leg and the
    trunk), so each part moves with its own skin."""
    import bmesh
    names = {g.index: g.name for g in bm.vertex_groups}
    dom = []
    for v in bm.data.vertices:
        tot = {}
        for g in v.groups:
            p = part_of(names[g.group])
            tot[p] = tot.get(p, 0.0) + g.weight
        free = {p: w for p, w in tot.items() if p != "trunk"}
        if free and max(free.values()) >= tot.get("trunk", 0.0) * 0.5:
            dom.append(max(free, key=free.get))
        else:
            dom.append("trunk")
    # a vertex of one free part is not moved by another free part
    for i, v in enumerate(bm.data.vertices):
        if dom[i] == "trunk":
            continue
        for g in list(v.groups):
            p = part_of(names[g.group])
            if p not in ("trunk", dom[i]):
                bm.vertex_groups[names[g.group]].remove([i])
    b = bmesh.new()
    b.from_mesh(bm.data)
    b.edges.ensure_lookup_table()
    cut = [e for e in b.edges if dom[e.verts[0].index] != dom[e.verts[1].index]
           and "trunk" not in (dom[e.verts[0].index], dom[e.verts[1].index])]
    if cut:
        bmesh.ops.split_edges(b, edges=cut)
        b.to_mesh(bm.data)
    b.free()
    bm.data.update()
    return len(cut)


def gate_weights(bm, arm) -> dict:
    """No vertex is moved by a bone far from it: an image-to-3D body has thin pieces (an ear tag, a tuft) that bone heat
    or a carried weight can tie to a bone across the body, and they become spikes in motion. An influence is dropped
    when the vertex is more than GATE x its distance to its nearest bone from that bone (and further than a tenth of the
    body); a vertex left with nothing goes to its nearest bone."""
    bones = [b for b in arm.data.bones if b.use_deform]
    mw = arm.matrix_world
    H = np.array([(mw @ b.head_local)[:] for b in bones]); T = np.array([(mw @ b.tail_local)[:] for b in bones])
    V = np.array([(bm.matrix_world @ v.co)[:] for v in bm.data.vertices])
    seg = T - H
    L2 = np.maximum((seg ** 2).sum(1), 1e-12)
    D = np.zeros((len(V), len(bones)))
    for j in range(len(bones)):
        u = np.clip(((V - H[j]) @ seg[j]) / L2[j], 0, 1)
        D[:, j] = np.linalg.norm(V - (H[j] + u[:, None] * seg[j]), axis=1)
    near = D.min(1)
    size = float(np.linalg.norm(V.max(0) - V.min(0)))
    col = {b.name: j for j, b in enumerate(bones)}
    gi = {g.index: g.name for g in bm.vertex_groups}
    dropped = moved = 0
    for i, v in enumerate(bm.data.vertices):
        lim = max(GATE * near[i], 0.25 * size)
        bad = [g.group for g in v.groups if g.weight > 0 and gi[g.group] in col and D[i, col[gi[g.group]]] > lim]
        for g in bad:
            bm.vertex_groups[gi[g]].remove([i]); dropped += 1
        if not any(g.weight > 1e-6 for g in v.groups):
            nb = bones[int(D[i].argmin())].name
            if nb not in bm.vertex_groups:
                bm.vertex_groups.new(name=nb)
            bm.vertex_groups[nb].add([i], 1.0, "REPLACE"); moved += 1
    return {"influences_dropped": dropped, "vertices_given_nearest": moved}


GATE = 4.0


def tidy_weights(bm) -> None:
    for o in bpy.data.objects:
        o.select_set(o == bm)
    bpy.context.view_layer.objects.active = bm
    bpy.ops.object.mode_set(mode="WEIGHT_PAINT")
    bpy.ops.object.vertex_group_smooth(group_select_mode="ALL", factor=0.5, repeat=int(arg("--smooth", "12")))
    bpy.ops.object.vertex_group_limit_total(group_select_mode="ALL", limit=4)
    bpy.ops.object.vertex_group_normalize_all(lock_active=False)
    bpy.ops.object.mode_set(mode="OBJECT")


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    os._exit(code)
