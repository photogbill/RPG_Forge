"""A skinned .glb played without Blender or Godot (BUILD 102): every animation sampled, the skin applied exactly as
glTF says (vertex = sum of weight x joint's world matrix x its inverse bind matrix x the vertex), so a check measures
the very file the game loads. numpy only.

    s = Skinned.load("moves.glb"); s.clips() -> {name: seconds}; s.pose("walk", 0.4) -> (n,3) positions (y up, metres)
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from .meshio import Glb


def _quat_mat(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def _slerp(a, b, u):
    d = float(np.dot(a, b))
    if d < 0:
        b, d = -b, -d
    if d > 0.9995:
        q = a + u * (b - a)
        return q / np.linalg.norm(q)
    th = np.arccos(d)
    return (np.sin((1 - u) * th) * a + np.sin(u * th) * b) / np.sin(th)


class Skinned:
    def __init__(self, g: Glb):
        self.g = g
        j = g.j
        self.nodes = j.get("nodes", [])
        self.parent = {c: i for i, n in enumerate(self.nodes) for c in n.get("children", [])}
        skinned = [i for i, n in enumerate(self.nodes) if "skin" in n and "mesh" in n]
        if not skinned:
            raise ValueError("no skinned mesh in this file")
        P, F, UV, J, Wt, FM = [], [], [], [], [], []
        base = 0
        self.skin = j["skins"][self.nodes[skinned[0]]["skin"]]
        for ni in skinned:
            for prim in j["meshes"][self.nodes[ni]["mesh"]]["primitives"]:
                at = prim["attributes"]
                p = g.accessor(at["POSITION"]).astype(np.float64)
                P.append(p)
                F.append(g.accessor(prim["indices"]).reshape(-1, 3).astype(np.int64) + base)
                UV.append(g.accessor(at["TEXCOORD_0"]).astype(np.float64) if "TEXCOORD_0" in at else np.zeros((len(p), 2)))
                J.append(g.accessor(at["JOINTS_0"]).astype(np.int64))
                w = g.accessor(at["WEIGHTS_0"]).astype(np.float64)
                if w.max() > 1.5:                       # normalised integer weights
                    w = w / (255.0 if w.max() <= 255 else 65535.0)
                Wt.append(w)
                FM.append(np.full(len(F[-1]), prim.get("material", -1)))
                base += len(p)
        self.P, self.F, self.UV = np.concatenate(P), np.concatenate(F), np.concatenate(UV)
        self.J, self.W, self.face_material = np.concatenate(J), np.concatenate(Wt), np.concatenate(FM)
        self.joints = list(self.skin["joints"])
        self.ibm = g.accessor(self.skin["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1) \
            if "inverseBindMatrices" in self.skin else np.tile(np.eye(4), (len(self.joints), 1, 1))
        self.anims = {}
        for a in j.get("animations", []):
            ch = []
            for c in a["channels"]:
                smp = a["samplers"][c["sampler"]]
                t = g.accessor(smp["input"]).astype(np.float64).ravel()
                v = g.accessor(smp["output"]).astype(np.float64)
                if smp.get("interpolation") == "CUBICSPLINE":
                    v = v.reshape(len(t), 3, -1)[:, 1]
                v = v.reshape(len(t), -1)
                ch.append((c["target"]["node"], c["target"]["path"], t, v, smp.get("interpolation", "LINEAR")))
            self.anims[a.get("name") or f"anim{len(self.anims)}"] = ch

    @classmethod
    def load(cls, path) -> "Skinned":
        return cls(Glb.load(Path(path)))

    def bone_names(self) -> list[str]:
        return [self.nodes[i].get("name", str(i)) for i in self.joints]

    def clips(self) -> dict:
        return {k: max((float(c[2][-1]) for c in v), default=0.0) for k, v in self.anims.items()}

    def _trs(self, clip, t):
        trs = {}
        for i, n in enumerate(self.nodes):
            trs[i] = [np.array(n.get("translation", [0, 0, 0]), float), np.array(n.get("rotation", [0, 0, 0, 1]), float),
                      np.array(n.get("scale", [1, 1, 1]), float)]
        for node, path, ts, vs, interp in (self.anims.get(clip, []) if clip else []):
            k = int(np.searchsorted(ts, t, side="right")) - 1
            if k < 0:
                v = vs[0]
            elif k >= len(ts) - 1 or interp == "STEP":
                v = vs[min(k, len(ts) - 1)]
            else:
                u = (t - ts[k]) / max(ts[k + 1] - ts[k], 1e-9)
                v = _slerp(vs[k], vs[k + 1], u) if path == "rotation" else vs[k] + u * (vs[k + 1] - vs[k])
            slot = {"translation": 0, "rotation": 1, "scale": 2}.get(path)
            if slot is not None:
                trs[node][slot] = np.array(v, float)
        return trs

    def world(self, clip=None, t=0.0) -> dict:
        trs = self._trs(clip, t)
        out = {}

        def w(i):
            if i in out:
                return out[i]
            T, R, Sc = trs[i]
            M = np.eye(4)
            M[:3, :3] = _quat_mat(R) * Sc
            M[:3, 3] = T
            if i in self.parent:
                M = w(self.parent[i]) @ M
            out[i] = M
            return M
        for i in range(len(self.nodes)):
            w(i)
        return out

    def pose(self, clip=None, t=0.0) -> np.ndarray:
        """Vertex positions at time t of a clip (None: the bind pose as the file binds it)."""
        W = self.world(clip, t)
        Mj = np.stack([W[n] @ self.ibm[k] for k, n in enumerate(self.joints)])     # (j,4,4)
        Ph = np.c_[self.P, np.ones(len(self.P))]
        out = np.zeros((len(self.P), 3))
        for c in range(self.J.shape[1]):
            M = Mj[self.J[:, c]]                                                  # (n,4,4)
            out += self.W[:, c, None] * np.einsum("nij,nj->ni", M, Ph)[:, :3]
        return out

    def joint_positions(self, clip=None, t=0.0) -> dict:
        W = self.world(clip, t)
        return {self.nodes[n].get("name", str(n)): W[n][:3, 3].copy() for n in self.joints}

    def dominant(self) -> np.ndarray:
        """Each vertex's strongest joint, as an index into bone_names()."""
        return self.J[np.arange(len(self.J)), self.W.argmax(1)]
