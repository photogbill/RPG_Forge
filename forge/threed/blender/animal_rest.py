"""Keyed rest moves for a fitted four-legged animal, with its paws on the floor (BUILD 116 part 4).

    <Blender's Python> animal_rest.py --glb <moves.glb> --out <moves_rest.glb> --kind dog|cat|cow|deer|horse
        [--moves sit,lie,...] [--seed <words>] [--alive on|off] [--cat on|off]
    blender --background --python animal_rest.py -- <the same arguments>

Reads the .glb animal_rig.py wrote (the pack's skeleton fitted into our body, the pack's clips) and adds what the pack
does not have, on the pack's own bone names, so one set serves every animal on that skeleton:

- sit and lie (dogs and cats; cattle lie with the legs folded under, `tuck`), each with a way down from the stand and a
  way up (`sit_down`, `sit`, `sit_up`, ...), the held pose breathing;
- graze_step (cattle and deer): eat, one slow step forward, eat;
- for a cat (`--cat on`, the fox's bones): its own stand (tail up with a hook, head carried lower), the walk with the tail
  up, sit with the tail wrapped round the front paws, the loaf, and groom (a paw to the face);
- tails and ears alive at rest (`--alive on`): a slow sway down the tail and a seeded ear flick laid over the stands,
  seeded from the animal's id so two dogs side by side do not move as one.

Every pose is built in the armature's space (Blender: Z up, the head toward -Y) from the animal's own stand. Legs are
placed by a two-bone reach that is told which way each joint folds (the knee direction): a front elbow folds back, a
hind stifle forward, a hind hock back. Then the deformed body is measured on every frame against the floor (the lowest
point of the body as it stands): the rump, belly or tail is lowered only until it rests on the floor, a paw that would
go through is lifted, and the body is raised if anything still goes through. animal_floor.py measures the file after.

Prints REST <json>; writes <out> and <out>.rest.json.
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

ARGV = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
FPS = 24                 # the pack's clips are keyed at 24 a second: read and key on the same frames
REST_ON = 0.004          # a rump, belly or tail rests this far above the floor (x shoulder height)
TOUCH = 0.006            # a planted paw's lowest point sits this far above the floor (x shoulder height)


def arg(name, default=None):
    if name in ARGV:
        i = ARGV.index(name)
        return ARGV[i + 1] if i + 1 < len(ARGV) else default
    return default


# ------------------------------------------------------------------ the scene
class Rig:
    def __init__(self, glb):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.scene = bpy.context.scene
        self.scene.render.fps = FPS
        bpy.ops.import_scene.gltf(filepath=glb)
        self.arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
        meshes = [o for o in bpy.data.objects if o.type == "MESH" and o.parent == self.arm] or \
            [o for o in bpy.data.objects if o.type == "MESH"]
        self.mesh = max(meshes, key=lambda o: len(o.data.vertices))      # not the importer's bone-shape sphere
        self.bones = self.arm.data.bones
        self.rest = {b.name: b.matrix_local.copy() for b in self.bones}
        self.par = {b.name: (b.parent.name if b.parent else None) for b in self.bones}
        self.order = sorted(self.rest, key=lambda n: len(self.bones[n].parent_recursive))
        self.kids = {n: [m for m in self.order if self.par[m] == n] for n in self.order}
        if not self.arm.animation_data:
            self.arm.animation_data_create()
        # the clips as the file holds them (the importer stashes each in an NLA track)
        self.clips = {}
        for a in bpy.data.actions:
            self.clips[a.name.split("_Armature")[0].split("_AnimalSkeleton")[0]] = a
        for t in list(self.arm.animation_data.nla_tracks):
            self.arm.animation_data.nla_tracks.remove(t)
        # regions of the skin, by each vertex's strongest bone
        names = [g.name for g in self.mesh.vertex_groups]
        dom = np.full(len(self.mesh.data.vertices), -1)
        best = np.zeros(len(self.mesh.data.vertices))
        for v in self.mesh.data.vertices:
            for g in v.groups:
                if g.weight > best[v.index]:
                    best[v.index], dom[v.index] = g.weight, g.group
        self.dom_name = np.array([names[i] if i >= 0 else "" for i in dom])
        self.region = {}
        for f in ("FrontFoot.L", "FrontFoot.R", "BackFoot.L", "BackFoot.R"):
            base, side = f.split(".")
            toe = base.replace("Foot", "Toe") + "." + side
            low = base.replace("Foot", "LowerLeg") + "." + side
            self.region[f] = np.nonzero(np.isin(self.dom_name, [f, toe]))[0]
            self.region[f + "+leg"] = np.nonzero(np.isin(self.dom_name, [f, toe, low]))[0]
            self.region[low] = np.nonzero(self.dom_name == low)[0]
            up = base.replace("Foot", "UpperLeg") + "." + side
            self.region[up] = np.nonzero(self.dom_name == up)[0]
        for side in (".L", ".R"):
            self.region["BackLeg" + side] = np.nonzero(self.dom_name == "BackLeg" + side)[0]
        self.region["tail"] = np.nonzero(np.char.startswith(self.dom_name.astype(str), "Tail"))[0]
        legs = np.char.find(self.dom_name.astype(str), "Leg") >= 0
        feet = np.char.find(self.dom_name.astype(str), "Foot") >= 0
        toes = np.char.find(self.dom_name.astype(str), "Toe") >= 0
        sh = np.char.find(self.dom_name.astype(str), "Shoulder") >= 0
        self.region["body"] = np.nonzero(~(legs | feet | toes) & ~np.isin(np.arange(len(dom)), self.region["tail"]))[0]
        self.region["all"] = np.arange(len(dom))
        # the stand: frame 0 of the stand clip
        self.stand = self.read("stand", 0)
        V = self.verts(self.stand)
        self.floor = float(V[:, 2].min())
        sh_z = (self.stand["FrontUpperLeg.L"].translation.z + self.stand["FrontUpperLeg.R"].translation.z) / 2
        sh_y = self.stand["FrontUpperLeg.L"].translation.y
        near = np.abs(V[:, 1] - sh_y) < 0.06 * float(np.ptp(V[:, 1]))
        self.h = float(arg("--shoulder") or (V[near, 2].max() - self.floor if near.any() else 0.75 * np.ptp(V[:, 2])))
        self.thick = {}
        for f in ("FrontFoot.L", "FrontFoot.R", "BackFoot.L", "BackFoot.R"):
            ix = self.region[f]
            self.thick[f] = float(self.stand[f].translation.z - (V[ix, 2].min() if len(ix) else self.floor))
        # the trunk: skin that belongs to no leg, foot or tail and stands well clear of the floor at rest (a body made
        # from a picture has belly skin weighted to the spine down among the legs; that is not where it rests)
        b = self.region["body"]
        self.region["trunk"] = b[V[b, 2] > self.floor + 0.30 * self.h]
        hip_y = (self.stand["BackShoulder.L"].translation.y if "BackShoulder.L" in self.stand else V[:, 1].max())
        tr = self.region["trunk"]
        haunch = np.nonzero(np.isin(self.dom_name, ["BackLeg.L", "BackLeg.R", "BackShoulder.L", "BackShoulder.R"]))[0]
        rr = np.r_[tr, haunch]
        self.region["rump"] = rr[V[rr, 1] > hip_y - 0.15 * abs(hip_y - sh_y)]       # the rump and the haunches sit
        self.V0 = V

    def read(self, clip, frame):
        a = self.clips[clip]
        self.arm.animation_data.action = a
        try:
            if a.slots:
                self.arm.animation_data.action_slot = a.slots[0]
        except AttributeError:
            pass
        self.scene.frame_set(int(frame))
        return {n: self.arm.pose.bones[n].matrix.copy() for n in self.order}

    def frames(self, clip):
        a = self.clips[clip]
        f0, f1 = int(round(a.frame_range[0])), int(round(a.frame_range[1]))
        return f0, f1

    def apply(self, posed):
        self.arm.animation_data.action = None
        for n in self.order:
            p = self.par[n]
            local = self.rest[n] if p is None else (self.rest[p].inverted() @ self.rest[n])
            pp = Matrix.Identity(4) if p is None else posed[p]
            self.arm.pose.bones[n].matrix_basis = local.inverted() @ pp.inverted() @ posed[n]
        bpy.context.view_layer.update()

    def verts(self, posed):
        self.apply(posed)
        dg = bpy.context.evaluated_depsgraph_get()
        ob = self.mesh.evaluated_get(dg)
        me = ob.to_mesh()
        co = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get("co", co)
        ob.to_mesh_clear()
        V = co.reshape(-1, 3)
        M = np.array(self.mesh.matrix_world)
        return V @ M[:3, :3].T + M[:3, 3]

    def low(self, V, region):
        ix = self.region[region]
        return float(V[ix, 2].min()) if len(ix) else math.inf

    def key(self, act, posed, frame):
        self.arm.animation_data.action = act
        try:
            if act.slots:
                self.arm.animation_data.action_slot = act.slots[0]
        except AttributeError:
            pass
        for n in self.order:
            p = self.par[n]
            local = self.rest[n] if p is None else (self.rest[p].inverted() @ self.rest[n])
            pp = Matrix.Identity(4) if p is None else posed[p]
            pb = self.arm.pose.bones[n]
            pb.rotation_mode = "QUATERNION"
            pb.matrix_basis = local.inverted() @ pp.inverted() @ posed[n]
            pb.keyframe_insert("location", frame=frame)
            pb.keyframe_insert("rotation_quaternion", frame=frame)
            pb.keyframe_insert("scale", frame=frame)


# ------------------------------------------------------------------ posing helpers (armature space)
def subtree(rig, n):
    out = [n]
    for c in rig.kids.get(n, []):
        out += subtree(rig, c)
    return out


def turn(rig, P, n, q, pivot):
    T = Matrix.Translation(pivot) @ q.to_matrix().to_4x4() @ Matrix.Translation(-pivot)
    for m in subtree(rig, n):
        P[m] = T @ P[m]


def move(rig, P, n, d):
    T = Matrix.Translation(d)
    for m in subtree(rig, n):
        P[m] = T @ P[m]


def head(P, n):
    return P[n].translation.copy()


def direction(P, n):
    return Vector(P[n].col[1][:3]).normalized()


def point(rig, P, n, want):
    """Turn bone n (and what hangs on it) about its head so it points along `want`."""
    q = direction(P, n).rotation_difference(want.normalized())
    turn(rig, P, n, q, head(P, n))


def set_world_turn(rig, P, n, R3):
    """Give bone n the world turn R3, about its head, carrying its children."""
    now = P[n].to_3x3()
    q = (R3 @ now.inverted()).to_quaternion()
    turn(rig, P, n, q, head(P, n))


def reach(rig, P, up, lo, end, target, pole):
    """Two-bone reach: the head of `end` lands on target; the joint between `up` and `lo` bends toward `pole` (a
    direction in armature space: the knee direction). `end` keeps its world turn."""
    keep = P[end].to_3x3().copy()
    A, B, C = head(P, up), head(P, lo), head(P, end)
    a, b = (B - A).length, (C - B).length
    d = (target - A).length
    if a < 1e-9 or b < 1e-9:
        return
    d = max(min(d, (a + b) * 0.999), abs(a - b) * 1.001)
    to_t = (target - A).normalized()
    side = pole - to_t * pole.dot(to_t)
    if side.length < 1e-6:
        side = (B - A) - to_t * (B - A).dot(to_t)
    side.normalize()
    cos_a = (a * a + d * d - b * b) / (2 * a * d)
    ang = math.acos(max(-1.0, min(1.0, cos_a)))
    B2 = A + to_t * (a * math.cos(ang)) + side * (a * math.sin(ang))
    point(rig, P, up, B2 - A)
    B = head(P, lo)
    point(rig, P, lo, (A + to_t * d) - B)
    set_world_turn(rig, P, end, keep)


def rot_x(deg):
    return Quaternion((1, 0, 0), math.radians(deg))


def rot_z(deg):
    return Quaternion((0, 0, 1), math.radians(deg))


def lerp_pose(P0, P1, u):
    out = {}
    for n in P0:
        l0, r0, _ = P0[n].decompose()
        l1, r1, _ = P1[n].decompose()
        out[n] = Matrix.LocRotScale(l0.lerp(l1, u), r0.slerp(r1, u), None)
    return out


def ease(x):
    return x * x * (3 - 2 * x)


SIDES = (".L", ".R")
BACK = Vector((0, 1, 0))       # toward the tail
FWD = Vector((0, -1, 0))       # toward the head
UP = Vector((0, 0, 1))


def out_of(side):
    return Vector((1 if side == ".L" else -1, 0, 0))


# ------------------------------------------------------------------ the poses
class Poser:
    def __init__(self, rig, kind, seed):
        self.r = rig
        self.skip_touch = ()
        self.tilt_feet = ()
        self.tilt = {}
        self.kind = kind
        self.rng = random.Random(seed)
        S = rig.stand
        self.shoulder = (head(S, "FrontUpperLeg.L") + head(S, "FrontUpperLeg.R")) / 2
        self.hip = (head(S, "BackLeg.L") + head(S, "BackLeg.R")) / 2 if "BackLeg.L" in S else \
            (head(S, "BackUpperLeg.L") + head(S, "BackUpperLeg.R")) / 2
        self.trunk = abs(self.hip.y - self.shoulder.y)
        self.neck = next((n for n in ("Neck1", "Neck") if n in S), None)
        self.tail = [n for n in rig.order if n.startswith("Tail")]
        self.tail.sort(key=lambda n: int("".join(c for c in n if c.isdigit()) or 0))
        L = lambda a, b: (head(S, a) - head(S, b)).length
        self.fl = (L("FrontLowerLeg.L", "FrontUpperLeg.L"), L("FrontFoot.L", "FrontLowerLeg.L"))
        self.adj = {}                 # paw target corrections (m), found by measuring the held pose
        self.fore_adj = 0.0
        self.elbow_back = float(arg("--elbow-back", "0.8"))
        self.lie_splay = float(arg("--splay", "0.12"))
        self.paw_len = (head(rig.stand, "FrontToe.L") - head(rig.stand, "FrontFoot.L")).length * 2.0 if "FrontToe.L" in rig.stand else 0.05 * rig.h
        self.hock_adj = 0.0
        self.haunch_adj = 0.0
        self.bl = (L("BackUpperLeg.L", "BackLeg.L"), L("BackLowerLeg.L", "BackUpperLeg.L"), L("BackFoot.L", "BackLowerLeg.L"))

    # a planted paw: the foot bone's head where the paw's lowest point touches the floor
    def paw_z(self, f):
        return self.r.floor + self.r.thick[f] + TOUCH * self.r.h + self.adj.get(f, 0.0)

    def calibrate(self, build, folds=()):
        """Build the held pose, measure where each paw and each folded leg actually is, and move the targets so the
        paws touch and nothing goes through. Three rounds."""
        r = self.r
        want = r.floor + TOUCH * r.h
        for _ in range(3):
            V = r.verts(build())
            for f in ("FrontFoot.L", "FrontFoot.R", "BackFoot.L", "BackFoot.R"):
                if f in self.skip_touch:
                    continue
                lo = r.low(V, f)
                if lo == math.inf:
                    continue
                if f in self.tilt_feet:          # the paw pitches down onto the floor instead (a forearm lying flat)
                    ln = max(1e-4, self.paw_len)
                    self.tilt[f] = max(-25.0, min(40.0, self.tilt.get(f, 0.0) + math.degrees((lo - want) / ln)))
                else:
                    self.adj[f] = self.adj.get(f, 0.0) + (want - lo)
            for reg, attr in folds:
                lo = min(r.low(V, x) for x in reg)
                if lo < r.floor + REST_ON * r.h:
                    setattr(self, attr, getattr(self, attr) + (r.floor + 2 * REST_ON * r.h - lo))

    def body_down(self, P, region, target):
        """Lower (or raise) the whole animal so `region` rests at target."""
        V = self.r.verts(P)
        d = target - self.r.low(V, region)
        move(self.r, P, self.r.order[0], Vector((0, 0, d)))
        return d

    # --- sit: the hindquarters down, the front legs straight, the hind legs folded with the hock flat
    def sit(self, u, wrap_tail=False, A=None):
        r, P = self.r, {n: m.copy() for n, m in self.r.stand.items()}
        a = (A if A is not None else self.sit_angle) * u
        turn(r, P, r.order[0], rot_x(-a), self.shoulder)
        if self.neck:
            turn(r, P, self.neck, rot_x(a * 0.8), head(P, self.neck))
        for s in SIDES:
            f = "FrontFoot" + s
            tgt = head(r.stand, f).copy()
            tgt.z = self.paw_z(f)
            reach(r, P, "FrontUpperLeg" + s, "FrontLowerLeg" + s, f, tgt, BACK)
            set_world_turn(r, P, f, r.stand[f].to_3x3())
        self._hind_fold(P, u)
        self._tail_rest(P, u, wrap=wrap_tail)
        return P

    def _hind_fold(self, P, u, splay=0.0):
        """Hind legs folded: the hock and the paw flat on the floor, the stifle forward. u = 0 is the stand."""
        r = self.r
        for s in SIDES:
            J = head(P, "BackLeg" + s)
            f = "BackFoot" + s
            stand_paw = head(r.stand, f)
            # at the end: the hock on the floor a little behind the hip, the paw ahead of it, flat
            H_end = Vector((J.x * (1.0 + splay), J.y + 0.10 * self.trunk, r.floor + 0.05 * r.h + self.hock_adj))
            l1, l2, l3 = self.bl
            if (H_end - J).length > (l1 + l2) * 0.98:          # the hip is too high to fold: the hock comes under it
                k = (l1 + l2) * 0.98 / (H_end - J).length
                H_end = J + (H_end - J) * k
            dz = max(0.0, H_end.z - self.paw_z(f))
            if dz > 0.97 * l3:                                # the hock too high for the paw to reach the floor: lower it
                H_end.z = self.paw_z(f) + 0.97 * l3
                dz = 0.97 * l3
            paw_end = Vector((H_end.x, H_end.y - math.sqrt(max(l3 * l3 - dz * dz, 0.0)), self.paw_z(f)))
            # on the way down the paw stays where it stood; the hock comes down onto the floor
            paw = stand_paw.lerp(paw_end, ease(min(1.0, u * 1.4)))
            paw.z = max(paw.z, self.paw_z(f))
            H0 = head(r.stand, "BackLowerLeg" + s)
            H = H0.lerp(H_end, u)
            reach(r, P, "BackLeg" + s, "BackUpperLeg" + s, "BackLowerLeg" + s, H, FWD + out_of(s) * splay)
            point(r, P, "BackLowerLeg" + s, paw - head(P, "BackLowerLeg" + s))
            set_world_turn(r, P, f, r.stand[f].to_3x3())

    def _tail_rest(self, P, u, wrap=False, side=".L"):
        """The tail lowered until it rests on the floor (never through it); wrapped round to one side for a cat."""
        if not self.tail:
            return
        r = self.r
        t0 = self.tail[0]
        V = r.verts(P)
        if r.low(V, "tail") < r.floor + REST_ON * r.h:
            # raise the tail from its root until it clears
            for k in range(12):
                turn(r, P, t0, rot_x(6), head(P, t0))
                V = r.verts(P)
                if r.low(V, "tail") >= r.floor + REST_ON * r.h:
                    break
        if u > 0:
            if wrap:
                n = len(self.tail)
                sgn = 1 if side == ".L" else -1
                for i, t in enumerate(self.tail[1:], 1):
                    turn(r, P, t, rot_z(-sgn * 30 * u * (i / n) * 1.6), head(P, t))
            # lay it down to the floor along its length
            for k in range(14):
                V = r.verts(P)
                lo = r.low(V, "tail")
                if lo <= r.floor + 3 * REST_ON * r.h:
                    break
                turn(r, P, t0, rot_x(-4 * u), head(P, t0))
            for k in range(12):
                V = r.verts(P)
                if r.low(V, "tail") >= r.floor + REST_ON * r.h:
                    break
                turn(r, P, t0, rot_x(3), head(P, t0))

    def solve_sit(self):
        """The sit angle: the rump comes down until it rests on the floor."""
        lo, hi = 5.0, 55.0
        for _ in range(9):
            mid = (lo + hi) / 2
            P = {n: m.copy() for n, m in self.r.stand.items()}
            turn(self.r, P, self.r.order[0], rot_x(-mid), self.shoulder)
            V = self.r.verts(P)
            rump = V[self.r.region["rump"]]
            low = float(rump[:, 2].min())
            if low > self.r.floor + REST_ON * self.r.h:
                lo = mid
            else:
                hi = mid
        self.sit_angle = lo
        self.skip_touch = ()
        self.tilt_feet = ()
        self.calibrate(lambda: self.sit(1.0), folds=((("BackUpperLeg.L", "BackUpperLeg.R", "BackLowerLeg.L",
                                                       "BackLowerLeg.R"), "hock_adj"), (("BackLeg.L", "BackLeg.R"), "haunch_adj")))
        if self.haunch_adj:                 # a thick thigh rests on the floor before the rump: sit a little less deep
            self.sit_angle = max(5.0, self.sit_angle - math.degrees(self.haunch_adj / max(self.trunk, 1e-6)))
            self.haunch_adj = 0.0
            self.calibrate(lambda: self.sit(1.0), folds=((("BackUpperLeg.L", "BackUpperLeg.R", "BackLowerLeg.L",
                                                           "BackLowerLeg.R"), "hock_adj"), (("BackLeg.L", "BackLeg.R"), "haunch_adj")))

    # --- lie: the belly on the floor. dog/cat: the front legs forward along the floor (sphinx); cat `loaf`: the front
    # paws tucked under the chest; cattle `tuck`: the front legs folded under, the hind legs folded to the side
    def lie(self, u, style="sphinx"):
        r, P = self.r, {n: m.copy() for n, m in self.r.stand.items()}
        d = self.lie_drop * u
        move(r, P, r.order[0], Vector((0, 0, -d)))
        if style != "tuck":
            turn(r, P, r.order[0], rot_x(2.0 * u), self.shoulder)
        if self.neck:
            turn(r, P, self.neck, rot_x((-6 if style == "tuck" else 4) * u), head(P, self.neck))
        l1, l2 = self.fl
        for s in SIDES:
            S_ = head(P, "FrontUpperLeg" + s)
            f = "FrontFoot" + s
            z_e = r.floor + 0.07 * r.h + self.fore_adj
            dz = max(0.0, S_.z - z_e)
            if style == "sphinx":
                back = math.sqrt(max(l1 * l1 - dz * dz, 0.0))
                E = Vector((S_.x, S_.y + back * self.elbow_back, max(z_e, S_.z - l1)))
                W_end = Vector((S_.x * 0.95, E.y - l2 * 0.98, self.paw_z(f) + self.fore_adj))
                pole = BACK
                foot_R = r.stand[f].to_3x3()
            else:                                   # loaf / tuck: the forearm folded back under the chest
                E = Vector((S_.x, S_.y - 0.15 * l1, max(r.floor + 0.10 * r.h + self.fore_adj, S_.z - l1)))
                W_end = Vector((S_.x * 0.9, E.y + l2 * 0.85, r.floor + 0.06 * r.h + self.fore_adj))
                pole = BACK
                foot_R = (Matrix.Rotation(math.radians(150), 3, "X") @ r.stand[f].to_3x3())
            W0 = head(r.stand, f)
            W = W0.lerp(W_end, ease(u))
            if style == "sphinx":
                W.z = max(W.z, self.paw_z(f) + self.fore_adj * ease(u))
            reach(r, P, "FrontUpperLeg" + s, "FrontLowerLeg" + s, f, W, pole)
            R0 = r.stand[f].to_3x3().to_quaternion()
            set_world_turn(r, P, f, R0.slerp(foot_R.to_quaternion(), ease(u)).to_matrix())
            if self.tilt.get(f):
                turn(r, P, f, rot_x(self.tilt[f] * ease(u)), head(P, f))
        self._hind_fold(P, u, splay=0.35 if style == "tuck" else self.lie_splay)
        self._tail_rest(P, u, wrap=(self.kind == "cat"), side=".R")
        return P

    def solve_lie(self, style):
        """How far the body comes down: the belly rests on the floor."""
        lo, hi = 0.0, 0.9 * self.hip.z
        for _ in range(9):
            mid = (lo + hi) / 2
            P = {n: m.copy() for n, m in self.r.stand.items()}
            move(self.r, P, self.r.order[0], Vector((0, 0, -mid)))
            V = self.r.verts(P)
            low = float(V[self.r.region["trunk"], 2].min())
            if low > self.r.floor + REST_ON * self.r.h:
                lo = mid
            else:
                hi = mid
        self.lie_drop = lo * float(arg("--lie-depth", "0.93"))
        self.skip_touch = ("FrontFoot.L", "FrontFoot.R") if style != "sphinx" else ()
        self.tilt_feet = ("FrontFoot.L", "FrontFoot.R") if style == "sphinx" else ()
        fore = ("FrontLowerLeg.L", "FrontLowerLeg.R", "FrontUpperLeg.L", "FrontUpperLeg.R") + \
            (("FrontFoot.L", "FrontFoot.R") if style != "sphinx" else ())
        self.calibrate(lambda: self.lie(1.0, style), folds=((fore, "fore_adj"), (("BackLeg.L", "BackLeg.R"), "hock_adj"),
                                                                (("BackUpperLeg.L", "BackUpperLeg.R", "BackLowerLeg.L",
                                                                  "BackLowerLeg.R"), "hock_adj")))

    # --- groom (a cat): sitting, one front paw raised to the mouth, the head down to it, licking
    def groom(self, t, A):
        """A cat sitting, licking a raised front paw: the paw comes up to the mouth, the head comes down to meet it."""
        r = self.r
        P = self.sit(1.0, wrap_tail=True, A=A)
        s = ".L"
        f = "FrontFoot" + s
        lick = 0.5 + 0.5 * math.sin(2 * math.pi * t * 1.5)
        up_in = ease(min(1.0, t / 0.6))                      # the paw comes up over the first 0.6 s
        if self.neck:
            turn(r, P, self.neck, rot_x(up_in * (24 + 8 * lick)), head(P, self.neck))
            turn(r, P, self.neck, rot_z(up_in * 14), head(P, self.neck))
        hd = head(P, "Head") if "Head" in P else head(P, self.neck)
        tip = hd + direction(P, "Head") * 0.6 * (head(r.stand, "Head") - head(r.stand, self.neck)).length if "Head" in P else hd
        S_ = head(P, "FrontUpperLeg" + s)
        mouth = Vector((S_.x * 0.35, tip.y - 0.02 * r.h, tip.z - (0.10 + 0.03 * lick) * r.h))
        stand_paw = head(P, f)
        reach(r, P, "FrontUpperLeg" + s, "FrontLowerLeg" + s, f, stand_paw.lerp(mouth, up_in), BACK - UP * 0.3)
        point(r, P, f, direction(P, f).lerp((UP + BACK * 0.4).normalized(), up_in))
        return P


# ------------------------------------------------------------------ clips
def make_clip(rig, name, poses_by_frame, fix=True, raise_only=True):
    """Key a clip from a list of poses (one a frame). Every frame is checked against the floor: if anything goes
    through, the whole animal is raised by that much (the paws are planted by the poser, so this only bites when a
    folded leg or the body itself would sink)."""
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    worst = 0.0
    for f, P in enumerate(poses_by_frame):
        if fix:
            V = rig.verts(P)
            sink = rig.floor - float(V[:, 2].min())
            if sink > 0.002 * rig.h:
                move(rig, P, rig.order[0], Vector((0, 0, sink + 0.001 * rig.h)))
                if sink > worst:
                    worst = sink
                    where = str(rig.dom_name[int(np.argmin(V[:, 2]))])
                    print(f"SINK {name} frame {f}: {sink:.4f} m at {where}")
        rig.key(act, P, f)
    return act, worst


def breathe(rig, P, f, n, amp=1.0):
    P = {k: m.copy() for k, m in P.items()}
    t = next((x for x in ("Torso2", "Torso") if x in P), None)
    if t:
        keep = {m: P[m].copy() for leg in ("FrontShoulder.L", "FrontShoulder.R") if leg in P for m in subtree(rig, leg)}
        turn(rig, P, t, rot_x(1.0 * amp * math.sin(2 * math.pi * f / n)), head(P, t))
        P.update(keep)                      # the chest rises; the legs that carry it stay where they are
    return P


def alive(rig, P, t, T, seed, tail_scale=1.0, tail=None, ears=True):
    """A slow sway down the tail and an ear flick, seeded; loops over T seconds (whole cycles)."""
    rnd = random.Random(seed)
    cycles = max(1, round(T / rnd.uniform(2.2, 3.4)))
    ph = rnd.uniform(0, 2 * math.pi)
    amp = rnd.uniform(5.0, 9.0) * tail_scale
    P = {k: m.copy() for k, m in P.items()}
    tail = tail if tail is not None else sorted([n for n in rig.order if n.startswith("Tail")],
                                                key=lambda n: int("".join(c for c in n if c.isdigit()) or 0))
    for i, b in enumerate(tail):
        lag = 0.35 * i
        ang = amp * (0.5 + 0.5 * i / max(1, len(tail) - 1)) * math.sin(2 * math.pi * cycles * t / T + ph - lag)
        turn(rig, P, b, rot_z(ang), head(P, b))
    if ears:
        for side in SIDES:
            e = "Ear1" + side
            if e not in P:
                continue
            t0 = rnd.uniform(0.15, 0.65) * T
            w = 0.35
            x = (t - t0) / w
            if 0 <= x <= 1:
                k = math.sin(math.pi * x) ** 2
                sgn = 1 if side == ".L" else -1
                q = Quaternion(Vector((0, 1, 0)), math.radians(sgn * 22 * k)) @ rot_x(-12 * k)
                turn(rig, P, e, q, head(P, e))
    return P


def cat_tail(rig, P, up=1.0):
    """A cat's tail: up from the root, straight, a hook forward at the tip."""
    tail = sorted([n for n in rig.order if n.startswith("Tail")], key=lambda n: int("".join(c for c in n if c.isdigit()) or 0))
    if not tail:
        return P
    P = {k: m.copy() for k, m in P.items()}
    want = (UP * 0.92 + BACK * 0.4).normalized()
    point(rig, P, tail[0], direction(P, tail[0]).lerp(want, up))
    for b in tail[1:-2]:
        point(rig, P, b, direction(P, b).lerp(want, up))
    for i, b in enumerate(tail[-2:]):
        hook = (UP * 0.8 + FWD * (0.25 + 0.2 * i)).normalized()
        point(rig, P, b, direction(P, b).lerp(hook, up))
    return P


def main() -> int:
    t0 = time.time()
    glb, out = arg("--glb"), arg("--out")
    kind = arg("--kind", "dog")
    seed = arg("--seed", os.path.basename(glb))
    seed_n = int(hashlib.md5(seed.encode("utf-8")).hexdigest()[:8], 16)
    cat = arg("--cat", "on" if kind == "cat" else "off") == "on"
    default = {"dog": "sit,lie", "cat": "sit,lie,groom", "cow": "lie,graze_step", "deer": "graze_step,lie",
               "horse": "graze_step"}.get(kind, "sit,lie")
    moves = [m for m in (arg("--moves") or default).split(",") if m]
    rig = Rig(glb)
    po = Poser(rig, kind, seed_n)
    rep = {"kind": kind, "seed": seed, "moves": {}, "h": round(rig.h, 4), "floor": round(rig.floor, 4)}
    n_in = int(1.2 * FPS)
    hold = int(3.0 * FPS)
    made = []
    if "sit" in moves or "groom" in moves:
        po.solve_sit()
        rep["sit_angle"] = round(po.sit_angle, 2)
    for mv in moves:
        if mv == "sit":
            wrap = cat
            down = [po.sit(ease(i / n_in), wrap_tail=wrap) for i in range(n_in + 1)]
            held = po.sit(1.0, wrap_tail=wrap)
            for nm, seq in (("sit_down", down), ("sit_up", down[::-1]),
                            ("sit", [breathe(rig, held, f, hold) for f in range(hold + 1)])):
                a, w = make_clip(rig, nm, seq)
                made.append(nm); rep["moves"][nm] = {"frames": len(seq), "raised_m": round(w, 4)}
        elif mv == "lie":
            style = "tuck" if kind in ("cow", "deer", "horse") else ("loaf" if cat else "sphinx")
            po.solve_lie(style)
            down = [po.lie(ease(i / n_in), style) for i in range(n_in + 1)]
            held = po.lie(1.0, style)
            name = "lie"
            for nm, seq in ((name + "_down", down), (name + "_up", down[::-1]),
                            (name, [breathe(rig, held, f, hold, 1.6) for f in range(hold + 1)])):
                a, w = make_clip(rig, nm, seq)
                made.append(nm); rep["moves"][nm] = {"frames": len(seq), "raised_m": round(w, 4), "style": style}
            rep["lie_drop_m"] = round(po.lie_drop, 4)
            rep["lie_fit"] = {"paw_adj_m": {k: round(v, 4) for k, v in po.adj.items()}, "paw_tilt_deg": {k: round(v, 1) for k, v in po.tilt.items()},
                              "forearm_lift_m": round(po.fore_adj, 4), "hock_lift_m": round(po.hock_adj, 4)}
        elif mv == "groom":
            n = int(4.0 * FPS)
            A = po.sit_angle
            seq = [po.groom(f / FPS, A) for f in range(n + 1)]
            a, w = make_clip(rig, "groom", seq)
            made.append("groom"); rep["moves"]["groom"] = {"frames": n + 1, "raised_m": round(w, 4)}
        elif mv == "graze_step":
            seq = graze_step(rig, po)
            if seq:
                a, w = make_clip(rig, "graze_step", seq)
                made.append("graze_step"); rep["moves"]["graze_step"] = {"frames": len(seq), "raised_m": round(w, 4)}
    # the cat's own stand and walk, and the tails and ears at rest: the pack's clips re-keyed with the layers on
    redo = {}
    stands = [c for c in ("stand", "stand_2", "head_low", "eat") if c in rig.clips]
    if cat:
        for c in [c for c in ("stand", "stand_2", "walk") if c in rig.clips]:
            redo[c] = "cat"
    if arg("--alive", "on") == "on":
        for c in stands:
            redo[c] = (redo.get(c, "") + "+alive").strip("+")
    for c, how in redo.items():
        f0, f1 = rig.frames(c)
        T = (f1 - f0) / FPS
        seq = []
        for f in range(f0, f1 + 1):
            P = rig.read(c, f)
            if "cat" in how:
                if c != "walk":
                    if po.neck:
                        turn(rig, P, po.neck, rot_x(-8), head(P, po.neck))
                P = cat_tail(rig, P, 0.85 if c == "walk" else 1.0)
            if "alive" in how:
                P = alive(rig, P, (f - f0) / FPS, T, seed_n + hash(c) % 997, tail_scale=0.6 if cat else 1.0)
            seq.append(P)
        old = rig.clips[c]
        old.name = c + "_pack"
        a, w = make_clip(rig, c, seq, fix=(c != "walk"))
        rig.clips[c] = a
        bpy.data.actions.remove(old)
        rep["moves"][c] = {"re_keyed": how}
    # export: every clip as an NLA track, the rest pose in place
    rig.arm.animation_data.action = None
    for pb in rig.arm.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    for t in list(rig.arm.animation_data.nla_tracks):
        rig.arm.animation_data.nla_tracks.remove(t)
    for a in bpy.data.actions:
        trk = rig.arm.animation_data.nla_tracks.new(); trk.name = a.name
        trk.strips.new(a.name, 0, a)
        trk.mute = True
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_animation_mode="NLA_TRACKS",
                              export_apply=False, export_skins=True, export_yup=True,
                              export_draco_mesh_compression_enable=False, export_force_sampling=True,
                              export_frame_range=False, export_optimize_animation_size=False)
    rep["made"] = made
    rep["seconds"] = round(time.time() - t0, 1)
    with open(os.path.splitext(out)[0] + ".rest.json", "w", encoding="utf-8") as fh:
        json.dump(rep, fh, indent=1)
    print("REST " + json.dumps({k: rep[k] for k in ("kind", "made", "seconds")}))
    return 0


def graze_step(rig, po):
    """Eat, one slow step forward (each foot in turn, the body carried forward a quarter stride), eat. Played in
    place: the feet end where they began, so the clip loops onto `eat`."""
    if "eat" not in rig.clips:
        return []
    f0, f1 = rig.frames("eat")
    n_eat = f1 - f0
    step = 0.18 * po.trunk
    order = ["FrontFoot.L", "BackFoot.R", "FrontFoot.R", "BackFoot.L"]
    win = 0.9 * FPS
    n = int(n_eat + 4 * win)
    seq = []
    E0 = rig.read("eat", f0)
    base = {f: head(E0, f) for f in order}
    for i in range(n + 1):
        P = rig.read("eat", f0 + (i % max(1, n_eat)))
        t = i - n_eat / 2
        phase = ease(min(max(t / (4 * win), 0.0), 1.0))
        move(rig, P, rig.order[0], FWD * step * phase)          # the body travels a quarter stride (root motion)
        for k, f in enumerate(order):
            x = (t - k * win) / win
            lift = math.sin(math.pi * x) if 0 <= x <= 1 else 0.0
            done = 1.0 if x > 1 else (ease(x) if x >= 0 else 0.0)
            s = "." + f.split(".")[1]
            up = "FrontUpperLeg" + s if f.startswith("Front") else "BackUpperLeg" + s
            lo = "FrontLowerLeg" + s if f.startswith("Front") else "BackLowerLeg" + s
            tgt = base[f] + FWD * step * done + Vector((0, 0, 0.10 * rig.h * lift))
            tgt.z = max(tgt.z, po.paw_z(f) if lift > 0 else base[f].z)
            keep = P[f].to_3x3().copy()
            reach(rig, P, up, lo, f, tgt, BACK)
            set_world_turn(rig, P, f, keep)
        seq.append(P)
    return seq


if __name__ == "__main__":
    sys.exit(main())
