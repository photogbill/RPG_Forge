"""A bird (a hen) on a skeleton of the forge's own, with keyed moves (BUILD 116 part 4; BUILD 102 part 5).

    <Blender's Python> animal_bird.py --body <body.glb> --out <moves.glb> [--head +y|-y] [--seed <words>]
    blender --background --python animal_bird.py -- <the same arguments>

No motion pack has a bird, so the forge makes the skeleton itself from the body's shape: the two feet (the lowest
vertices, left and right), each leg followed up until it meets the body, the body's middle line, the head end (the end
whose top is broad: a hen's tail is a thin fan), the neck from the breast to the head, the tail, and a wing on each
side. Bones: Body (the root, at the hips), Back, Neck1-3, Head, Tail, Wing.L/R, and on each side UpperLeg (hip to knee,
inside the feathers), LowerLeg (knee to ankle), Foot (the bare shank, ankle to the toes) and Toe (the toes, flat).

The body is bound by bone heat on a closed copy (as animal_rig.py does), then keyed:
- stand: breathing, the head held still then snapped to a new look (a bird's saccades), seeded;
- peck: the neck down to the ground, two quick pecks, up again;
- walk: played in place - the planted foot carried back at one ground speed, the other stepping; the head holds still
  in space while the body goes forward, then snaps forward (the head-bob);
- run: faster and longer steps, the body leaning forward, the wings out and beating;
- fall: the legs fold, the body goes over on its side and lies there, the wings loose.
Every frame is checked against the floor (the lowest point of the body as it stands); nothing goes through it.

Prints BIRD <json>; writes <out> and <out>.bird.json. Exits 2 with HELD <why> when two feet cannot be found.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import random
import sys
import time

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import animal_rig as R  # noqa: E402  (bone heat, weld, gate and tidy are the four-legged route's own)

ARGV = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
FPS = 24


def arg(name, default=None):
    if name in ARGV:
        i = ARGV.index(name)
        return ARGV[i + 1] if i + 1 < len(ARGV) else default
    return default


R.arg = arg                    # animal_rig's helpers read their own options through this


class Held(Exception):
    pass


def landmarks(V):
    """Feet, legs, hips, breast, head, tail, wings - from the shape alone. Returns points in the body's frame with the
    head toward +Y (the caller turns the body first if its head is the other way)."""
    floor = float(V[:, 2].min())
    H = float(V[:, 2].max() - floor)
    low = V[V[:, 2] < floor + 0.03 * H]
    if len(low) < 10:
        raise Held("no feet on the floor")
    L, Rr = low[low[:, 0] > 0], low[low[:, 0] <= 0]
    if len(L) < 3 or len(Rr) < 3:
        raise Held("two feet were not found (one cluster on the floor)")
    feet = {"L": L.mean(0), "R": Rr.mean(0)}
    toes = {"L": L[np.argmax(L[:, 1])], "R": Rr[np.argmax(Rr[:, 1])]}
    # follow each leg up while its cross-section stays thin
    legtop = {}
    for s, f in feet.items():
        z = floor + 0.05 * H
        top = z
        while z < floor + 0.7 * H:
            sl = V[(np.abs(V[:, 2] - z) < 0.01 * H) & (np.abs(V[:, 0] - f[0]) < 0.12 * H) & (np.abs(V[:, 1] - f[1]) < 0.15 * H)]
            if len(sl) < 3:
                break
            if np.ptp(sl[:, 0]) > 0.16 * H or np.ptp(sl[:, 1]) > 0.18 * H:
                break
            top = z
            z += 0.01 * H
        sl = V[(np.abs(V[:, 2] - top) < 0.015 * H) & (np.abs(V[:, 0] - f[0]) < 0.12 * H)]
        legtop[s] = sl.mean(0) if len(sl) else np.array([f[0], f[1], top])
    body = V[V[:, 2] > max(legtop["L"][2], legtop["R"][2])]
    ymin, ymax = float(body[:, 1].min()), float(body[:, 1].max())
    span = ymax - ymin

    def end(y0, y1):
        return body[(body[:, 1] >= min(y0, y1)) & (body[:, 1] <= max(y0, y1))]
    front, back = end(ymax - 0.12 * span, ymax), end(ymin, ymin + 0.12 * span)
    head = front[front[:, 2] > np.percentile(front[:, 2], 40)].mean(0)
    tail = back[np.argmax(back[:, 2])]
    mid = body.mean(0)
    hip = np.array([0.0, (legtop["L"][1] + legtop["R"][1]) / 2, (legtop["L"][2] + legtop["R"][2]) / 2 + 0.06 * H])
    breast = np.array([0.0, ymin + 0.68 * span, mid[2] + 0.05 * H])
    rump = np.array([0.0, ymin + 0.22 * span, mid[2] + 0.12 * H])
    wing = np.array([float(np.percentile(body[:, 0], 96)), mid[1] + 0.12 * span, mid[2] + 0.08 * H])
    return {"floor": floor, "H": H, "feet": feet, "toes": toes, "legtop": legtop, "hip": hip, "breast": breast,
            "head": head, "tail": tail, "rump": rump, "wing": wing, "span": span}


def head_sign(V) -> int:
    """+1 when the head is toward +Y. The tail end of a hen is a thin, tall fan; the head end is broader at the top."""
    floor, H = float(V[:, 2].min()), float(np.ptp(V[:, 2]))
    top = V[V[:, 2] > floor + 0.7 * H]
    ys = top[:, 1]
    lo, hi = np.percentile(ys, 5), np.percentile(ys, 95)
    a, b = top[ys > hi - 0.15 * (hi - lo)], top[ys < lo + 0.15 * (hi - lo)]
    wa = np.ptp(a[:, 0]) if len(a) > 2 else 0.0
    wb = np.ptp(b[:, 0]) if len(b) > 2 else 0.0
    return 1 if wa >= wb else -1


def build_skeleton(lm, scene):
    ad = bpy.data.armatures.new("BirdSkeleton")
    arm = bpy.data.objects.new("BirdSkeleton", ad)
    scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    for o in bpy.data.objects:
        o.select_set(o == arm)
    bpy.ops.object.mode_set(mode="EDIT")
    eb = ad.edit_bones
    H, f0 = lm["H"], lm["floor"]
    V = lambda a: Vector([float(x) for x in a])

    def bone(name, h, t, parent=None, deform=True):
        b = eb.new(name)
        b.head, b.tail = V(h), V(t)
        if (b.tail - b.head).length < 1e-4:
            b.tail = b.head + Vector((0, 0, 0.01 * H))
        b.align_roll(Vector((0, 0, 1)) if abs((b.tail - b.head).normalized().z) < 0.9 else Vector((0, -1, 0)))
        b.parent = eb[parent] if parent else None
        b.use_deform = deform
        return b
    hip, br, hd, tl, rp = lm["hip"], lm["breast"], lm["head"], lm["tail"], lm["rump"]
    bone("Body", [0, hip[1], f0], [0, hip[1], hip[2]], deform=False)
    bone("Back", hip, br, "Body")
    base = br + np.array([0, 0.02 * H, 0.05 * H])
    neck_top = hd - np.array([0, 0.06 * H, 0.06 * H])
    p = [base + (neck_top - base) * k / 3 for k in range(4)]
    bone("Neck1", p[0], p[1], "Back"); bone("Neck2", p[1], p[2], "Neck1"); bone("Neck3", p[2], p[3], "Neck2")
    bone("Head", p[3], hd + np.array([0, 0.08 * H, 0.0]), "Neck3")
    bone("Tail", rp, tl, "Back")
    for s, sg in (("L", 1), ("R", -1)):
        ft, toe, top = lm["feet"][s], lm["toes"][s], lm["legtop"][s]
        hip_s = np.array([sg * abs(top[0]) * 0.8, hip[1], hip[2]])
        knee = np.array([sg * abs(top[0]), top[1] + 0.10 * H, top[2] + 0.02 * H])       # the knee points forward
        ankle = np.array([sg * abs(ft[0]) * 0.95, top[1] - 0.02 * H, top[2]])
        foot = np.array([sg * abs(ft[0]), ft[1] - 0.01 * H, f0 + 0.04 * H])
        bone(f"UpperLeg.{s}", hip_s, knee, "Body")
        bone(f"LowerLeg.{s}", knee, ankle, f"UpperLeg.{s}")
        bone(f"Foot.{s}", ankle, foot, f"LowerLeg.{s}")
        bone(f"Toe.{s}", foot, [foot[0], max(toe[1], foot[1] + 0.06 * H), f0 + 0.01 * H], f"Foot.{s}")
        w = lm["wing"]
        bone(f"Wing.{s}", [sg * w[0] * 0.6, w[1], w[2]], [sg * w[0] * 0.95, w[1] - 0.45 * lm["span"], w[2] - 0.02 * H], "Back")
    bpy.ops.object.mode_set(mode="OBJECT")
    return arm


# ------------------------------------------------------------------ posing (armature space)
class Pose:
    def __init__(self, arm, mesh):
        self.arm, self.mesh = arm, mesh
        bs = arm.data.bones
        self.rest = {b.name: b.matrix_local.copy() for b in bs}
        self.par = {b.name: (b.parent.name if b.parent else None) for b in bs}
        self.order = sorted(self.rest, key=lambda n: len(bs[n].parent_recursive))
        self.kids = {n: [m for m in self.order if self.par[m] == n] for n in self.order}

    def base(self):
        return {n: m.copy() for n, m in self.rest.items()}

    def sub(self, n):
        out = [n]
        for c in self.kids[n]:
            out += self.sub(c)
        return out

    def turn(self, P, n, q, pivot=None):
        pivot = P[n].translation.copy() if pivot is None else pivot
        T = Matrix.Translation(pivot) @ q.to_matrix().to_4x4() @ Matrix.Translation(-pivot)
        for m in self.sub(n):
            P[m] = T @ P[m]

    def move(self, P, n, d):
        T = Matrix.Translation(d)
        for m in self.sub(n):
            P[m] = T @ P[m]

    def point(self, P, n, want):
        d = Vector(P[n].col[1][:3]).normalized()
        self.turn(P, n, d.rotation_difference(want.normalized()))

    def reach(self, P, up, lo, end, target, pole):
        keep = P[end].to_3x3().copy()
        A, B, C = P[up].translation.copy(), P[lo].translation.copy(), P[end].translation.copy()
        a, b = (B - A).length, (C - B).length
        d = max(min((target - A).length, (a + b) * 0.999), abs(a - b) * 1.001)
        to_t = (target - A).normalized()
        side = pole - to_t * pole.dot(to_t)
        side = side.normalized() if side.length > 1e-6 else Vector((0, 0, 1))
        ang = math.acos(max(-1.0, min(1.0, (a * a + d * d - b * b) / (2 * a * d))))
        B2 = A + to_t * (a * math.cos(ang)) + side * (a * math.sin(ang))
        self.point(P, up, B2 - A)
        self.point(P, lo, (A + to_t * d) - P[lo].translation)
        q = (keep @ P[end].to_3x3().inverted()).to_quaternion()
        self.turn(P, end, q)

    def apply(self, P):
        self.arm.animation_data.action = None
        for n in self.order:
            p = self.par[n]
            local = self.rest[n] if p is None else (self.rest[p].inverted() @ self.rest[n])
            pp = Matrix.Identity(4) if p is None else P[p]
            self.arm.pose.bones[n].matrix_basis = local.inverted() @ pp.inverted() @ P[n]
        bpy.context.view_layer.update()

    def verts(self, P):
        self.apply(P)
        dg = bpy.context.evaluated_depsgraph_get()
        ob = self.mesh.evaluated_get(dg)
        me = ob.to_mesh()
        co = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get("co", co)
        ob.to_mesh_clear()
        return co.reshape(-1, 3)

    def key(self, act, P, frame):
        self.arm.animation_data.action = act
        try:
            if act.slots:
                self.arm.animation_data.action_slot = act.slots[0]
        except AttributeError:
            pass
        for n in self.order:
            p = self.par[n]
            local = self.rest[n] if p is None else (self.rest[p].inverted() @ self.rest[n])
            pp = Matrix.Identity(4) if p is None else P[p]
            pb = self.arm.pose.bones[n]
            pb.rotation_mode = "QUATERNION"
            pb.matrix_basis = local.inverted() @ pp.inverted() @ P[n]
            pb.keyframe_insert("location", frame=frame)
            pb.keyframe_insert("rotation_quaternion", frame=frame)


def rx(d):
    return Quaternion((1, 0, 0), math.radians(d))


def rz(d):
    return Quaternion((0, 0, 1), math.radians(d))


def ry(d):
    return Quaternion((0, 1, 0), math.radians(d))


def ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


FWD, BACK, UP = Vector((0, 1, 0)), Vector((0, -1, 0)), Vector((0, 0, 1))


def main() -> int:
    t0 = time.time()
    body, out = arg("--body"), arg("--out")
    seed = arg("--seed", os.path.basename(body))
    rnd = random.Random(int(hashlib.md5(seed.encode("utf-8")).hexdigest()[:8], 16))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = FPS
    bpy.ops.import_scene.gltf(filepath=body, merge_vertices=True)
    ours = [o for o in bpy.data.objects if o.type == "MESH"]
    for o in ours:
        o.select_set(True)
    bpy.context.view_layer.objects.active = ours[0]
    if len(ours) > 1:
        bpy.ops.object.join()
    bm = bpy.context.view_layer.objects.active
    bm.parent = None
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for o in [o for o in bpy.data.objects if o.type == "EMPTY"]:
        bpy.data.objects.remove(o)
    welded = R.weld(bm)
    V = np.array([v.co[:] for v in bm.data.vertices])
    sgn = {"+y": 1, "-y": -1}.get(arg("--head", ""), 0) or head_sign(V)
    if sgn < 0:                                   # turn the body so its head is toward +Y while we work; turned back after
        bm.data.transform(Matrix.Rotation(math.pi, 4, "Z"))
        V = np.array([v.co[:] for v in bm.data.vertices])
    try:
        lm = landmarks(V)
    except Held as ex:
        print(f"HELD {ex}"); return 2
    arm = build_skeleton(lm, scene)
    bm.parent = arm
    mod = bm.modifiers.new("Armature", "ARMATURE"); mod.object = arm
    note = ""
    for vox in (90, 60, 140):
        note = R.bind_heat(bm, arm, vox)
        if "failed" not in note:
            break
    if "failed" in note:
        print(f"HELD {note}"); return 2
    gate = R.gate_weights(bm, arm)
    R.tidy_weights(bm)
    arm.animation_data_create()
    po = Pose(arm, bm)
    H, floor = lm["H"], lm["floor"]
    S = po.base()
    V0 = po.verts(S)
    floor = float(V0[:, 2].min())
    toe_z = {s: S[f"Toe.{s}"].translation.z for s in "LR"}
    neck_len = sum((S[a].translation - S[b].translation).length for a, b in (("Neck2", "Neck1"), ("Neck3", "Neck2"), ("Head", "Neck3")))
    made = {}

    def clip(name, seq, loop):
        act = bpy.data.actions.new(name); act.use_fake_user = True
        raised = 0.0
        for f, P in enumerate(seq):
            Vf = po.verts(P)
            sink = floor - float(Vf[:, 2].min())
            if sink > 0.002 * H:
                po.move(P, "Body", Vector((0, 0, sink)))
                raised = max(raised, sink)
            po.key(act, P, f)
        made[name] = {"frames": len(seq), "seconds": round((len(seq) - 1) / FPS, 3), "loop": loop, "raised_m": round(raised, 4)}

    def plant(P, s, target):
        po.reach(P, f"LowerLeg.{s}", f"Foot.{s}", f"Toe.{s}", target, BACK)

    def look(P, yaw, pitch=0.0):
        po.turn(P, "Neck3", rz(yaw * 0.4) @ rx(pitch * 0.5))
        po.turn(P, "Head", rz(yaw * 0.6) @ rx(pitch * 0.5))

    # stand: breathing, the head held then snapped to a new look
    n = int(4.0 * FPS)
    looks = [0.0] + [rnd.uniform(-35, 35) for _ in range(4)] + [0.0]
    at = sorted(rnd.uniform(0.1, 0.9) * n for _ in range(4))
    seq = []
    for f in range(n + 1):
        P = po.base()
        po.turn(P, "Back", rx(1.2 * math.sin(2 * math.pi * f / n * 2)))
        k = sum(1 for a in at if f >= a)
        prev = looks[k]
        nxt = looks[k + 1] if k + 1 < len(looks) else 0.0
        snap = min(at[k] if k < len(at) else n, n)
        u = ease((f - (snap - 3)) / 3) if f > snap - 3 else 0.0
        look(P, prev + (nxt - prev) * u)
        for s in "LR":
            plant(P, s, S[f"Toe.{s}"].translation.copy())
        seq.append(P)
    seq[-1] = seq[0]
    clip("stand", seq, True)

    # peck: down, two pecks, up
    n = int(1.6 * FPS)
    seq = []
    for f in range(n + 1):
        t = f / n
        down = ease(t / 0.25) if t < 0.25 else (1.0 if t < 0.8 else 1 - ease((t - 0.8) / 0.2))
        tap = 0.5 + 0.5 * math.cos(2 * math.pi * 2 * min(max((t - 0.25) / 0.55, 0), 1)) if 0.25 <= t <= 0.8 else 1.0
        P = po.base()
        po.turn(P, "Back", rx(-14 * down))
        po.turn(P, "Neck1", rx(-40 * down)); po.turn(P, "Neck2", rx(-25 * down))
        po.turn(P, "Head", rx(-20 * down - 12 * (1 - tap) * down))
        for s in "LR":
            plant(P, s, S[f"Toe.{s}"].translation.copy())
        seq.append(P)
    clip("peck", seq, False)
    # the peck reaches the ground: say how close the beak came
    Vp = po.verts(seq[int(0.5 * n)])
    hd = S["Head"].translation
    made["peck"]["beak_above_floor"] = round(float(np.percentile(Vp[np.linalg.norm(V0 - np.array(hd[:]), axis=1) < 0.08 * H][:, 2], 2) - floor) / H, 3) if True else None

    # walk and run, played in place
    def gait(name, T, step, lean, wings, bob):
        n = int(round(T * FPS))
        v = 2 * step / T                                   # the ground passes under at this speed
        seq = []
        for f in range(n + 1):
            t = (f % n) / n
            P = po.base()
            po.turn(P, "Back", rx(-lean))
            po.move(P, "Body", Vector((0, 0, -0.015 * H * (1 - math.cos(4 * math.pi * t)) / 2)))
            for s, ph in (("L", 0.0), ("R", 0.5)):
                u = (t + ph) % 1.0
                base_ = S[f"Toe.{s}"].translation.copy()
                if u < 0.6:                                # planted: carried back on the floor
                    y = step * (0.5 - u / 0.6)
                    tgt = base_ + Vector((0, y, 0))
                else:                                      # swinging forward, lifted
                    w = (u - 0.6) / 0.4
                    tgt = base_ + Vector((0, step * (-0.5 + ease(w)), 0.12 * H * math.sin(math.pi * w)))
                plant(P, s, tgt)
            # the head-bob: in each step the head holds still in space (moves back in place at the ground speed),
            # then snaps forward
            if bob:
                hs = (t * 2) % 1.0
                hold = 0.7
                amp = v * (T / 2) * hold
                dy = amp * (0.5 - hs / hold) if hs < hold else amp * (-0.5 + ease((hs - hold) / (1 - hold)))
                po.turn(P, "Neck1", rx(math.degrees(dy / max(neck_len, 1e-6))))
                po.turn(P, "Head", rx(-math.degrees(dy / max(neck_len, 1e-6))))
            if wings:
                for s, sg in (("L", 1), ("R", -1)):
                    flap = 35 + 25 * math.sin(2 * math.pi * 3 * t)
                    po.turn(P, f"Wing.{s}", ry(-sg * flap) @ rz(sg * 15))
            seq.append(P)
        seq[-1] = seq[0]
        clip(name, seq, True)
        made[name]["speed"] = round(v, 4)
    leg = sum((S[a].translation - S[b].translation).length for a, b in (("LowerLeg.L", "UpperLeg.L"), ("Foot.L", "LowerLeg.L"), ("Toe.L", "Foot.L")))
    gait("walk", 0.9, float(arg("--walk-step", "0.42")) * leg, 4, False, True)
    gait("run", 0.45, float(arg("--run-step", "0.65")) * leg, 10, True, False)

    # fall: the legs fold, over on its side, lying there
    n = int(1.4 * FPS)
    seq = []
    for f in range(n + 1):
        t = f / n
        fold, over = ease(t / 0.5), ease((t - 0.3) / 0.5)
        P = po.base()
        po.move(P, "Body", Vector((0, 0, -0.35 * lm["hip"][2] * fold)))
        for s in "LR":
            tgt = S[f"Toe.{s}"].translation.copy() + Vector((0, 0.05 * H * fold, 0))
            plant(P, s, tgt)
        po.turn(P, "Body", ry(80 * over), Vector((0, S["Body"].translation.y, floor)))
        po.turn(P, "Neck1", rx(-20 * over)); po.turn(P, "Head", rz(15 * over))
        for s, sg in (("L", 1), ("R", -1)):
            po.turn(P, f"Wing.{s}", ry(-sg * 25 * over))
        seq.append(P)
    clip("fall", seq, False)

    # export: the head turned back the way the body was made
    arm.animation_data.action = None
    for pb in arm.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    if sgn < 0:
        arm.rotation_euler = (0, 0, math.pi)
    for a in bpy.data.actions:
        trk = arm.animation_data.nla_tracks.new(); trk.name = a.name
        trk.strips.new(a.name, 0, a); trk.mute = True
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    for o in bpy.data.objects:
        o.select_set(o in (arm, bm))
    bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", use_selection=True, export_animation_mode="NLA_TRACKS",
                              export_apply=False, export_skins=True, export_yup=True, export_force_sampling=True,
                              export_draco_mesh_compression_enable=False, export_frame_range=False,
                              export_optimize_animation_size=False)
    rep = {"kind": "bird", "seed": seed, "head_toward": "+y" if sgn > 0 else "-y", "bind": note, "gate": gate,
           "welded_vertices": welded, "height_m": round(H, 4), "shoulder_m": round(float(lm["hip"][2] - floor), 4),
           "bones": sorted(po.rest), "clips": made, "seconds": round(time.time() - t0, 1)}
    with open(os.path.splitext(out)[0] + ".bird.json", "w", encoding="utf-8") as fh:
        json.dump(rep, fh, indent=1)
    with open(os.path.splitext(out)[0] + ".fit.json", "w", encoding="utf-8") as fh:
        json.dump({"shoulder_m": rep["shoulder_m"]}, fh)
    print("BIRD " + json.dumps({k: rep[k] for k in ("kind", "head_toward", "seconds")}))
    return 0


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    os._exit(code)
