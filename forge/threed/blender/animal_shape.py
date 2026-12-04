"""Pure numpy: landmarks of a four-legged animal's mesh, a thin-plate warp between two animals, and a non-rigid
refinement of one surface onto the other. Coordinates: Blender's, z up, the head toward -y, x across."""
from __future__ import annotations
import numpy as np

class ShapeError(Exception):
    pass

def _kmeans(X, init, it=30):
    C = init.copy()
    for _ in range(it):
        d = ((X[:, None, :] - C[None]) ** 2).sum(-1)
        lab = d.argmin(1)
        for k in range(len(C)):
            if (lab == k).any():
                C[k] = X[lab == k].mean(0)
    return C, lab

def landmarks(V: np.ndarray, legs: int = 4) -> dict:
    """Named points on the animal, found from its shape alone. Raises ShapeError when it cannot find four feet."""
    V = np.asarray(V, float)
    lo, hi = V.min(0), V.max(0)
    H = hi[2] - lo[2]
    L = hi[1] - lo[1]
    cx = (lo[0] + hi[0]) / 2
    # feet: the lowest vertices, in four clusters
    for band in (0.04, 0.06, 0.09):
        low = V[V[:, 2] < lo[2] + band * H]
        if len(low) >= 40:
            break
    xy = low[:, :2]
    c = xy.mean(0)
    init = np.array([[c[0] + sx * 0.3 * (hi[0] - lo[0]), c[1] + sy * 0.3 * L] for sx in (1, -1) for sy in (-1, 1)])
    C, lab = _kmeans(xy, init)
    sizes = np.bincount(lab, minlength=4)
    if (sizes < max(5, 0.04 * len(low))).any():
        raise ShapeError(f"four feet were not found on the floor (contact groups of {sorted(sizes.tolist())} points)")
    # side by x, front/back by y
    order = np.argsort(C[:, 1])
    front, back = order[:2], order[2:]
    feet = {}
    for pair, nm in ((front, "Front"), (back, "Back")):
        for k in pair:
            side = "L" if C[k, 0] > cx else "R"
            feet[f"foot{nm}.{side}"] = np.array([C[k, 0], C[k, 1], lo[2]])
    if len(feet) != 4:
        raise ShapeError("the four feet do not stand as two pairs, left and right")
    # four feet are four places, not two feet split in half: the pairs stand apart along the body, and each foot's
    # contact is small beside the distance to its neighbour
    gap = abs(np.mean(C[back, 1]) - np.mean(C[front, 1]))
    if gap < 0.25 * L:
        raise ShapeError(f"four feet were not found on the floor (front and back contacts only {gap / L:.0%} of the body apart)")
    for k in range(4):
        spread = float(np.sqrt(((xy[lab == k] - C[k]) ** 2).sum(1).mean()))
        nearest = min(float(np.linalg.norm(C[k] - C[j])) for j in range(4) if j != k)
        if spread > 0.45 * nearest:
            raise ShapeError("four feet were not found on the floor (the contacts run together)")
    fy = (feet["footFront.L"][1] + feet["footFront.R"][1]) / 2
    by = (feet["footBack.L"][1] + feet["footBack.R"][1]) / 2
    if fy > by:
        raise ShapeError("the head end is not toward -y")

    def slab(y, w):
        return V[np.abs(V[:, 1] - y) < w]
    w = 0.03 * L
    def top(y):
        s = slab(y, w); return s[:, 2].max() if len(s) else np.nan
    P = dict(feet)
    P["shoulder"] = np.array([cx, fy, top(fy)])
    P["hip"] = np.array([cx, by, top(by)])
    mid = (fy + by) / 2
    s = slab(mid, w)
    P["back_mid"] = np.array([cx, mid, s[:, 2].max()])
    P["belly_mid"] = np.array([cx, mid, s[:, 2].min()])
    belly = P["belly_mid"][2] - lo[2]
    # legs: the middle of each leg's column at two heights
    for nm, f in feet.items():
        r = 0.5 * abs(feet[nm.replace(".L", ".X").replace(".R", ".L").replace(".X", ".R")][0] - f[0]) if True else 0
        r = max(r, 0.04 * L)
        prev = f[:2]
        for frac, tag in ((0.3, "low"), (0.65, "knee")):
            z = lo[2] + frac * belly
            col = np.zeros((0, 3))
            for grow in (1.0, 1.5, 2.2, 3.0):           # thin legs close together (a fox, a cat) need a wider look
                sel = (np.hypot(V[:, 0] - prev[0], V[:, 1] - prev[1]) < r * 1.6 * grow) & (np.abs(V[:, 2] - z) < 0.04 * H * grow)
                # never the other leg of the pair: keep to this leg's side of the middle
                sel &= (V[:, 0] - cx) * (f[0] - cx) > 0
                col = V[sel]
                if len(col) >= 5:
                    break
            if len(col) < 5:
                raise ShapeError(f"the leg over {nm} could not be followed up from its foot")
            P[f"{tag}{nm[4:]}"] = np.array([col[:, 0].mean(), col[:, 1].mean(), z])
            prev = P[f"{tag}{nm[4:]}"][:2]
    # head: the front of it
    nose_i = V[:, 1].argmin()
    P["nose"] = V[nose_i].copy()
    hl = 0.12 * L
    head = V[V[:, 1] < V[nose_i, 1] + hl]
    P["head_top"] = np.array([cx, head[head[:, 2].argmax(), 1], head[:, 2].max()])
    P["head_centre"] = head.mean(0); P["head_centre"][0] = cx
    ny = (V[nose_i, 1] + hl + fy) / 2
    s = slab(ny, w)
    s = s[s[:, 2] > lo[2] + 0.35 * H]
    if len(s):
        P["neck_top"] = np.array([cx, ny, s[:, 2].max()])
        P["throat"] = np.array([cx, ny, s[:, 2].min()])
    # the back end: rump and tail tip
    tail_i = V[:, 1].argmax()
    P["tail_tip"] = V[tail_i].copy()
    rump = V[(V[:, 1] > by) & (V[:, 2] > lo[2] + 0.55 * (P["hip"][2] - lo[2]))]
    P["rump"] = np.array([cx, rump[:, 1].max() if len(rump) else by, P["hip"][2] * 0.9 + lo[2] * 0.1])
    P["_H"], P["_L"] = H, L
    return P

KEYS = None

def tps_fit(src: np.ndarray, dst: np.ndarray, reg: float = 1e-6):
    n = len(src)
    def U(r):
        return r  # 3D biharmonic kernel
    K = U(np.linalg.norm(src[:, None] - src[None], axis=-1)) + reg * np.eye(n)
    Pm = np.hstack([np.ones((n, 1)), src])
    A = np.zeros((n + 4, n + 4)); A[:n, :n] = K; A[:n, n:] = Pm; A[n:, :n] = Pm.T
    b = np.zeros((n + 4, 3)); b[:n] = dst
    W = np.linalg.solve(A, b)
    def f(X):
        X = np.asarray(X, float)
        Kx = np.linalg.norm(X[:, None] - src[None], axis=-1)
        return Kx @ W[:n] + np.hstack([np.ones((len(X), 1)), X]) @ W[n:]
    return f

def matched(Pa: dict, Pb: dict):
    keys = sorted(k for k in Pa if not k.startswith("_") and k in Pb)
    return keys, np.array([Pa[k] for k in keys]), np.array([Pb[k] for k in keys])

def refine(src_V, dst_V, iters=6, sigma_frac=0.06, step=0.7, seed=0):
    """Move src's surface onto dst's: each round every src vertex looks for its nearest dst vertex and dst vertices pull
    their nearest src vertex too; the displacements are smoothed with a gaussian of sigma = sigma_frac × size."""
    rng = np.random.default_rng(seed)
    S = np.asarray(src_V, float).copy()
    D = np.asarray(dst_V, float)
    if len(D) > 6000:
        D = D[rng.choice(len(D), 6000, replace=False)]
    size = np.linalg.norm(D.max(0) - D.min(0))
    sig = sigma_frac * size
    disp_total = np.zeros_like(S)
    from_idx = rng.choice(len(S), min(len(S), 2500), replace=False)
    for _ in range(iters):
        Ss = S[from_idx]
        d1 = ((Ss[:, None] - D[None]) ** 2).sum(-1)
        near_d = D[d1.argmin(1)] - Ss                        # src -> nearest dst
        j = d1.argmin(0)                                     # dst -> nearest src
        pull = np.zeros_like(Ss); cnt = np.zeros(len(Ss))
        np.add.at(pull, j, D - Ss[j]); np.add.at(cnt, j, 1)
        both = near_d.copy()
        m = cnt > 0
        both[m] = 0.5 * near_d[m] + 0.5 * pull[m] / cnt[m, None]
        # smooth onto every vertex
        S = S + step * smooth_field(S, Ss, both, sig)
    return S

def smooth_field(X, at, vec, sig):
    out = np.zeros_like(X)
    for i in range(0, len(X), 4000):
        d2 = ((X[i:i+4000, None] - at[None]) ** 2).sum(-1)
        w = np.exp(-d2 / (2 * sig * sig))
        out[i:i+4000] = (w @ vec) / np.maximum(w.sum(1, keepdims=True), 1e-9)
    return out
