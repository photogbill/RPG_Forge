"""A face painted from its own picture (BUILD 142 Part 1).

Every body is made from a front picture that already has a good face; the model's face is a poor copy of it, because the
colour is painted on the 3D grid before it is baked into the texture. This module puts the picture's face back on the
model's texture. The mesh is never changed: only the colour picture.

    fit(m, picture)        line the picture's figure up with the model's front outline, then refine on the head alone;
                           returns the mapping and a score (overlap of the two head outlines)
    measure(m, tex, pic)   how many texture texels the visible front of the head owns, against how many picture pixels
                           land on it (Part 1a: decides whether the texture can carry the picture's detail)
    project(...)           the picture painted onto the texture for the front of the head, weighted by how squarely each
                           bit of surface faces the camera and feathered to nothing by FEATHER_DEG off
    seam_match(...)        the old texture's colour matched to the patch at the seam (the picture is the approved look)

Conventions, as everywhere in the forge's 3D side: y is up, every body faces +z, the head is the top seventh of a
standing body (checks.head_weights, checks.front_view). Numpy and Pillow only: it runs on the processor, inside Blender's
Python or outside it.
"""
from __future__ import annotations

import math

import numpy as np

from . import raster

HEAD_SHARE = 1 / 7          # the head: the top seventh of a standing body (the checks use the same)
FULL_DEG = 35.0             # surface facing the camera within this many degrees takes the picture at full weight
FEATHER_DEG = 60.0          # ... falling to nothing by this many degrees off
ALIKE = 55.0                # two colours this close (0..441) are the same kind of thing for the seam match
FEATURE_MIN = 0.65          # the model's painted face and the picture's must correlate at least this well (eyes on eyes)
FIT_LOOSE, FEATURE_STRONG = 0.70, 0.85   # an outline this good is enough when the face itself correlates this well
FIT_MIN = 0.80              # head outlines must overlap at least this much (intersection over union) to paint


def _front_normals(P: np.ndarray, F: np.ndarray) -> np.ndarray:
    n = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


def facing_weight(nz: np.ndarray, full_deg: float = FULL_DEG, feather_deg: float = FEATHER_DEG) -> np.ndarray:
    """1 where the surface faces the camera within full_deg, 0 beyond feather_deg, a smooth fall between."""
    ang = np.degrees(np.arccos(np.clip(nz, -1.0, 1.0)))
    t = np.clip((feather_deg - ang) / max(feather_deg - full_deg, 1e-6), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def picture_figure(picture, size: int) -> np.ndarray:
    """The figure in its picture at size x size (the checks' own cut: what differs from the border's background)."""
    from .checks import picture_mask
    return picture_mask(picture, size)


def _screen(P: np.ndarray, s: float, ox: float, oy: float) -> np.ndarray:
    """Model (x, y up, z toward the camera) to picture pixels (x right, y down, depth into the picture)."""
    return np.c_[P[:, 0] * s + ox, oy - P[:, 1] * s, -P[:, 2]]


def _head_rows(mask: np.ndarray) -> tuple[int, int]:
    rows = np.nonzero(mask.any(1))[0]
    if not len(rows):
        return 0, 0
    top, bot = int(rows.min()), int(rows.max())
    return top, top + max(2, int(round((bot - top) * HEAD_SHARE)))


def _iou(a: np.ndarray, b: np.ndarray) -> float:
    return float((a & b).sum()) / max(int((a | b).sum()), 1)


def fit(m: dict, picture, size: int | None = None, tex=None) -> dict:
    """Line the picture up with the model. First the whole figure (height and middle of the robust boxes: the picture
    was cut to its figure before the model was made, so the figure fills the same frame both ways), then the head alone
    by a small search of scale and shift. Returns {"s", "ox", "oy", "size", "score", "figure_score", "why"}: a model
    point (x, y) lands on picture pixel (x * s + ox, oy - y * s)."""
    size = int(size or max(picture.size))
    pm = picture_figure(picture, size)
    P, F = m["P"], m["F"]
    pb = raster.robust_box(pm, 0.002)
    if pb is None:
        return {"score": 0.0, "why": "no figure found in the picture"}
    lo, hi = P.min(0), P.max(0)
    s0 = (pb[3] - pb[1]) / max(float(hi[1] - lo[1]), 1e-9)
    cx_m = float((lo[0] + hi[0]) / 2)
    ox0 = (pb[0] + pb[2]) / 2 - cx_m * s0
    oy0 = pb[1] + float(hi[1]) * s0

    def outline(s, ox, oy, faces=F):
        mk, _, _, _ = raster.rasterize(_screen(P, s, ox, oy), faces, size)
        return mk
    whole = outline(s0, ox0, oy0)
    # the head search draws the top quarter of the body only (the head and what could stand in front of it)
    yc = P[F, 1].mean(1)
    top_faces = F[yc >= float(hi[1]) - (float(hi[1]) - float(lo[1])) * 0.25]
    figure_score = _iou(whole, pm)
    # the head alone: a window round the picture's head band, compared there only
    t, b = _head_rows(pm)
    pad = max(4, (b - t) // 3)
    win = np.zeros_like(pm)
    win[max(0, t - pad): min(size, b + pad), :] = True
    cols = np.nonzero(pm[t:b].any(0))[0]
    if len(cols):
        c0, c1 = int(cols.min()), int(cols.max())
        w = c1 - c0
        win[:, : max(0, c0 - w)] = False
        win[:, min(size, c1 + w):] = False
    ph = pm & win
    ph[b:, :] = False                       # the picture's head: down to its chin line
    best = (-1.0, s0, ox0, oy0)
    for ds in (0.96, 0.98, 1.0, 1.02, 1.04):
        s = s0 * ds
        # keep the top of the head where it was (it is the crown both ways), move the middle
        oy_c = oy0 + (float(hi[1]) * (s - s0))
        ox_c = ox0 + cx_m * (s0 - s)
        for dy in (-6, -3, 0, 3, 6):
            for dx in (-6, -3, 0, 3, 6):
                mh = outline(s, ox_c + dx, oy_c + dy, top_faces) & win
                mh[b:, :] = False
                sc = _iou(mh, ph)
                if sc > best[0]:
                    best = (sc, s, ox_c + dx, oy_c + dy)
    sc, s, ox, oy = best
    s, ox, oy, feat = _refine_by_face(m, picture, size, s, ox, oy, tex)
    return {"feature_score": feat, "s": float(s), "ox": float(ox), "oy": float(oy), "size": size, "score": round(sc, 3),
            "figure_score": round(figure_score, 3), "head_rows": [t, b],
            "why": (f"the picture does not line up with the head (overlap {sc:.2f}, needs {FIT_MIN:.2f}, or {FIT_LOOSE:.2f} "
                    f"with the face's features at {FEATURE_STRONG:.2f}; they are at {feat if feat is not None else 'unread'})"
                    if sc < FIT_MIN and not (sc >= FIT_LOOSE and feat is not None and feat >= FEATURE_STRONG)
                    else f"the face's features do not line up with the picture's (correlation {feat:.2f}, needs {FEATURE_MIN:.2f}) — "
                         f"glasses, a moustache or a beard standing off the face are the usual reason" if feat is not None and feat < FEATURE_MIN
                    else "")}


def vertex_facing(m: dict, rings: int = 3) -> np.ndarray:
    """Each vertex's facing toward the camera (its normal's z), from the area-weighted normals of the faces round it,
    smoothed over `rings` rings of neighbours: the made model's flat triangles have noisy normals, and a weight read per
    face paints a patchwork."""
    P, F = m["P"], m["F"]
    fn = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])          # length = twice the area
    # vertices at the same place (an unwelded mesh, a rigged copy) are one point here
    key = np.round(P / max(float(np.ptp(P, 0).max()), 1e-9) * 1e5).astype(np.int64)
    _, wid = np.unique(key, axis=0, return_inverse=True)
    wid = wid.ravel()
    nw = wid.max() + 1
    vn = np.zeros((nw, 3))
    for k in range(3):
        np.add.at(vn, wid[F[:, k]], fn)
    vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)
    z = vn[:, 2]
    Fw = wid[F]
    for _ in range(rings):
        acc, cnt = np.zeros(nw), np.zeros(nw)
        fz = z[Fw].mean(1)
        for k in range(3):
            np.add.at(acc, Fw[:, k], fz)
            np.add.at(cnt, Fw[:, k], 1)
        z = acc / np.maximum(cnt, 1)
    return z[wid]


def _refine_by_face(m: dict, picture, size: int, s: float, ox: float, oy: float, tex=None):
    """The outline puts the head right to a few pixels; the eyes need better. The model's own painted face (its old
    colour, seen from the front) is lined up with the picture's face by the best normalised correlation of their
    brightness, softened, over a small search of scale and shift: the model's dark eye smudges find the picture's eyes.
    Returns (s, ox, oy, the correlation at the best place, or None when the model has no colour to read)."""
    from PIL import Image, ImageFilter
    if tex is None:
        return s, ox, oy, None
    P, F, UV = m["P"], m["F"], m["UV"]
    head, nz = head_faces(m)
    Fh = F[head & (nz > 0.5)]
    mk, _, col, _ = raster.rasterize(_screen(P, s, ox, oy), Fh, size, UV, tex, want_color=True)
    if mk.sum() < 200:
        return s, ox, oy, None
    lum = lambda a: a[..., 0] * .299 + a[..., 1] * .587 + a[..., 2] * .114      # noqa: E731
    soft = lambda a: np.asarray(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.5)),  # noqa: E731
                                dtype=np.float64)
    mod = soft(lum(np.where(mk[..., None], col, 0)))
    pic = soft(lum(np.asarray(picture.convert("RGB").resize((size, size), Image.LANCZOS), dtype=np.float64)))
    ys, xs = np.nonzero(raster.erode(mk, 2))
    a = mod[ys, xs]
    a = (a - a.mean()) / max(a.std(), 1e-6)
    cx, cy = xs.mean(), ys.mean()
    best = (-2.0, 1.0, 0.0, 0.0)
    for ds in (0.92, 0.95, 0.98, 1.0, 1.02, 1.05, 1.08):
        for dy in range(-8, 9, 2):
            for dx in range(-8, 9, 2):
                b = _bilinear(pic[..., None], cx + (xs - cx) * ds + dx, cy + (ys - cy) * ds + dy)[:, 0]
                b = (b - b.mean()) / max(b.std(), 1e-6)
                r = float((a * b).mean())
                if r > best[0]:
                    best = (r, ds, dx, dy)
    r, ds, dx, dy = best
    # fine steps round the best
    for ds2 in (ds - 0.01, ds, ds + 0.01):
        for dy2 in (dy - 1, dy, dy + 1):
            for dx2 in (dx - 1, dx, dx + 1):
                b = _bilinear(pic[..., None], cx + (xs - cx) * ds2 + dx2, cy + (ys - cy) * ds2 + dy2)[:, 0]
                b = (b - b.mean()) / max(b.std(), 1e-6)
                rr = float((a * b).mean())
                if rr > r:
                    r, ds, dx, dy = rr, ds2, dx2, dy2
    # model -> render pixel q = (x*s+ox, oy-y*s); picture pixel = c + (q - c)*ds + d
    return s * ds, cx + (ox - cx) * ds + dx, cy + (oy - cy) * ds + dy, round(r, 3)


def head_faces(m: dict) -> tuple[np.ndarray, np.ndarray]:
    """(the faces of the head, each face's normal's z) — the head being the top seventh of the body."""
    P, F = m["P"], m["F"]
    y = P[:, 1]
    line = float(y.max()) - (float(y.max()) - float(y.min())) * HEAD_SHARE
    yc = P[F, 1].mean(1)
    nz = _front_normals(P, F)[:, 2]
    return yc >= line, nz


def measure(m: dict, tex_size: tuple[int, int], picture, fitted: dict | None = None) -> dict:
    """Part 1a: the visible front of the head, counted both ways.

    picture pixels — pixels of the picture (at its own size) where the model, lined up with it, shows a head face that
    looks at the camera within FEATHER_DEG (the faces the projection writes to), and within the picture's figure;
    texture texels — the unique texels those same faces own in the colour texture.
    Also counted for the face proper (within FULL_DEG, the full-weight zone). A ratio below 1 means the texture holds
    fewer samples of the face than the picture has: the projection cannot carry the picture's detail at this texture size."""
    f = fitted or fit(m, picture)
    if "s" not in f:
        return {"ok": False, "why": f.get("why")}
    size = f["size"]
    P, F, UV = m["P"], m["F"], m["UV"]
    head, nz = head_faces(m)
    _, _, _, face_at = raster.rasterize(_screen(P, f["s"], f["ox"], f["oy"]), F, size)
    pm = picture_figure(picture, size)
    tw, th = tex_size
    cos_f, cos_full = math.cos(math.radians(FEATHER_DEG)), math.cos(math.radians(FULL_DEG))
    # the texture: which face owns each texel (rasterised in UV space at the texture's own size)
    uscr = np.c_[UV[:, 0] * tw, UV[:, 1] * th, np.zeros(len(UV))]
    tsize = max(tw, th)
    _, _, _, tex_at = raster.rasterize(uscr, F, tsize)
    tex_at = tex_at[:th, :tw]
    out = {"ok": True, "fit": {k: f[k] for k in ("score", "figure_score", "s")}, "texture": [tw, th], "picture": size}
    for name, cmin in (("front_of_head", cos_f), ("face_proper", cos_full)):
        sel = head & (nz >= cmin)
        vis = (face_at >= 0) & sel[np.clip(face_at, 0, None)] & pm
        seen = np.unique(face_at[vis])
        own = np.isin(tex_at, seen) & (tex_at >= 0)
        px, tx = int(vis.sum()), int(own.sum())
        # how much texture each face of the visible set has against how much picture: the share where texture is short
        fp = np.bincount(face_at[vis], minlength=len(F))[seen]
        ft = np.bincount(tex_at[own], minlength=len(F))[seen]
        short = float((ft < fp).sum()) / max(len(seen), 1)
        out[name] = {"picture_px": px, "texture_texels": tx, "texels_per_px": round(tx / max(px, 1), 3),
                     "faces": int(len(seen)), "faces_short_of_texels": round(short, 3)}
    r = out["face_proper"]["texels_per_px"]
    out["verdict"] = ("the texture gives the face fewer samples than the picture: the head needs its own colour map"
                      if r < 1.0 else "the texture has room for the picture's face: project into it")
    return out


def project(m: dict, tex: np.ndarray, picture, fitted: dict, hair_guard: bool = True) -> tuple[np.ndarray, np.ndarray]:
    """The picture's head painted into the texture (float array th x tw x 3/4). Returns (patch, weight): patch has the
    picture's colour on every texel the front of the head owns, weight is 0..1 (facing, feathered by FEATHER_DEG, nothing
    on the faces the picture does not see). Texels are sampled at their own texture position, so the patch is as sharp
    as the picture allows. hair_guard: a texel whose current colour is far from the picture's there and close to the
    hair's own colour is left alone (hair hanging in front of the face on the model, not in the picture)."""
    from PIL import Image
    size = fitted["size"]
    P, F, UV = m["P"], m["F"], m["UV"]
    th, tw = tex.shape[:2]
    head, nz = head_faces(m)
    scr = _screen(P, fitted["s"], fitted["ox"], fitted["oy"])
    _, depth, _, face_at = raster.rasterize(scr, F, size)
    pic = np.asarray(picture.convert("RGB").resize((size, size), Image.LANCZOS), dtype=np.float64)
    pm = picture_figure(picture, size)
    seen = np.zeros(len(F), bool)
    seen[np.unique(face_at[face_at >= 0])] = True
    wf = np.where(head & seen & (nz > -0.2), 1.0, 0.0)       # candidate faces; the weight itself is per texel
    # every texel of a candidate face: its barycentric place in the face, then its picture position
    uscr = np.c_[UV[:, 0] * tw, UV[:, 1] * th, np.zeros(len(UV))]
    _, _, _, tex_at = raster.rasterize(uscr, F, max(tw, th))
    tex_at = tex_at[:th, :tw]
    ys, xs = np.nonzero((tex_at >= 0) & (wf[np.clip(tex_at, 0, None)] > 0))
    fi = tex_at[ys, xs]
    A, B, C = uscr[F[fi, 0]], uscr[F[fi, 1]], uscr[F[fi, 2]]
    X, Y = xs + 0.5, ys + 0.5
    d = (B[:, 1] - C[:, 1]) * (A[:, 0] - C[:, 0]) + (C[:, 0] - B[:, 0]) * (A[:, 1] - C[:, 1])
    d = np.where(np.abs(d) > 1e-12, d, 1.0)
    w0 = ((B[:, 1] - C[:, 1]) * (X - C[:, 0]) + (C[:, 0] - B[:, 0]) * (Y - C[:, 1])) / d
    w1 = ((C[:, 1] - A[:, 1]) * (X - C[:, 0]) + (A[:, 0] - C[:, 0]) * (Y - C[:, 1])) / d
    w2 = 1.0 - w0 - w1
    sp = w0[:, None] * scr[F[fi, 0]] + w1[:, None] * scr[F[fi, 1]] + w2[:, None] * scr[F[fi, 2]]
    px, py = sp[:, 0], sp[:, 1]
    ix, iy = np.clip(px.astype(np.int64), 0, size - 1), np.clip(py.astype(np.int64), 0, size - 1)
    # the texel must be the surface the picture sees there (not a face hidden behind the nose or an ear)
    head_h = (float(P[:, 1].max()) - float(P[:, 1].min())) * HEAD_SHARE
    # compared with the depth buffer at the pixel and its neighbours (a texel near a pixel's edge may land on the next one)
    dmin = np.minimum.reduce([depth[np.clip(iy + dy, 0, size - 1), np.clip(ix + dx, 0, size - 1)]
                              for dy in (-1, 0, 1) for dx in (-1, 0, 1)])
    visible = (sp[:, 2] - dmin < 0.03 * head_h) & pm[iy, ix]
    col = _bilinear(pic, px, py)
    vz = vertex_facing(m)
    tz = w0 * vz[F[fi, 0]] + w1 * vz[F[fi, 1]] + w2 * vz[F[fi, 2]]
    w = facing_weight(tz) * (wf[fi] > 0) * visible
    patch = tex[..., :3].astype(np.float64).copy()
    weight = np.zeros((th, tw))
    if hair_guard:
        old = tex[ys, xs, :3].astype(np.float64)
        hair = _hair_colour(m, tex, fitted, pic, pm)
        if hair is not None:
            far_from_pic = np.linalg.norm(old - col, axis=1) > 60
            near_hair = np.linalg.norm(old - hair, axis=1) < 40
            w = np.where(far_from_pic & near_hair, 0.0, w)
    patch[ys, xs] = col
    weight[ys, xs] = w
    return patch, weight


def _bilinear(img: np.ndarray, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    h, w = img.shape[:2]
    x = np.clip(x - 0.5, 0, w - 1.001)
    y = np.clip(y - 0.5, 0, h - 1.001)
    x0, y0 = x.astype(np.int64), y.astype(np.int64)
    fx, fy = (x - x0)[:, None], (y - y0)[:, None]
    return (img[y0, x0] * (1 - fx) * (1 - fy) + img[y0, x0 + 1] * fx * (1 - fy)
            + img[y0 + 1, x0] * (1 - fx) * fy + img[y0 + 1, x0 + 1] * fx * fy)


def _hair_colour(m, tex, fitted, pic, pm):
    """The hair's colour as the picture shows it: the picture's crown (the top tenth of the head band, inside the figure)."""
    t, b = fitted.get("head_rows") or (0, 0)
    if b <= t:
        return None
    crown = np.zeros_like(pm)
    crown[t: t + max(2, (b - t) // 6), :] = True
    px = pic[crown & pm]
    return np.median(px, axis=0) if len(px) > 20 else None


def seam_match(tex: np.ndarray, patch: np.ndarray, weight: np.ndarray, ring_px: int = 24) -> np.ndarray:
    """The old texture moved toward the patch at the seam, not the patch toward the old texture: the picture is the
    approved look. The shift is measured where the patch overlaps the old paint (0.2 < weight < 0.8) and the two are the
    same kind of thing (closer than ALIKE — skin against skin, not skin against hair), and applied only to old texels
    that are alike their patch (under it) or alike the shifted colour (in a ring just outside, fading over ring_px)."""
    old = tex[..., :3].astype(np.float64)
    band = (weight > 0.2) & (weight < 0.8) & (np.linalg.norm(patch - old, axis=2) < ALIKE)
    if band.sum() < 20:
        return old
    shift = np.median(patch[band] - old[band], axis=0)
    ref = np.median(old[band], axis=0)                       # the colour being matched (the skin, in practice)
    painted = weight > 0.02
    reach = painted.copy()
    fade = np.zeros(weight.shape)
    for k in range(ring_px, 0, -1):
        grown = raster.dilate(reach, 1)
        ring = grown & ~reach
        fade[ring] = k / (ring_px + 1)
        reach = grown
    fade[painted] = np.clip(np.linalg.norm(patch[painted] - old[painted], axis=1) < ALIKE * 1.5, 0, 1)
    alike = np.clip(1.5 - np.linalg.norm(old - ref, axis=2) / ALIKE, 0.0, 1.0)  # hair, cloth, eyes are left alone
    return old + (fade * alike)[..., None] * shift[None, None, :]


def compose(tex: np.ndarray, patch: np.ndarray, weight: np.ndarray, ring_px: int = 24) -> np.ndarray:
    """The new colour picture: the seam-matched old texture under the picture's patch, by weight. Alpha kept."""
    base = seam_match(tex, patch, weight, ring_px)
    rgb = base * (1 - weight[..., None]) + patch * weight[..., None]
    out = tex.astype(np.float64).copy()
    out[..., :3] = rgb
    return np.clip(np.round(out), 0, 255).astype(np.uint8)


# --------------------------------------------------------------------------------------------- the head's own map
OWN_MAP_SIZE = 1024         # the head's own colour map (the plan: 1024)
OWN_MAP_DEG = 85.0          # head faces seen from the front within this many degrees go on the head's own map
IN_PLACE_MIN = 1.5          # texels per picture pixel on the face, at least, to paint into the body's own texture


def choose_mode(measured: dict) -> str:
    """'in_place' when the body's texture has room for the picture's face, else 'own_map' (Part 1a's rule)."""
    r = ((measured or {}).get("face_proper") or {}).get("texels_per_px") or 0.0
    return "in_place" if r >= IN_PLACE_MIN else "own_map"


def _sample_tex(tex: np.ndarray, u: np.ndarray, v: np.ndarray) -> np.ndarray:
    th, tw = tex.shape[:2]
    return _bilinear(tex[..., :3].astype(np.float64), u * tw, v * th)


def own_map(m: dict, tex: np.ndarray, picture, fitted: dict, size: int = OWN_MAP_SIZE, hair_guard: bool = True) -> dict:
    """The head's own colour map: the head faces the front sees (within OWN_MAP_DEG) get new texture positions from a
    straight front projection of the head (square, so texels are even both ways), and a size x size map whose every texel
    is the old colour (sampled through the old texture positions) under the picture's colour (by facing weight, feathered
    by FEATHER_DEG). Returns {"faces": bool per face, "uv": (n, 2) for every vertex (others 0), "image": uint8 RGB,
    "box": the head's square in picture pixels}. Nothing about the mesh is changed here."""
    from PIL import Image
    P, F, UV = m["P"], m["F"], m["UV"]
    psize = fitted["size"]
    scr = _screen(P, fitted["s"], fitted["ox"], fitted["oy"])
    head, nz = head_faces(m)
    _, depth, _, face_at = raster.rasterize(scr, F, psize)
    seen = np.zeros(len(F), bool)
    seen[np.unique(face_at[face_at >= 0])] = True
    sel = head & seen & (nz >= math.cos(math.radians(OWN_MAP_DEG)))
    if sel.sum() < 20:
        raise ValueError("too few head faces face the front to give the head its own map")
    vids = np.unique(F[sel])
    x0, y0 = scr[vids, 0].min(), scr[vids, 1].min()
    x1, y1 = scr[vids, 0].max(), scr[vids, 1].max()
    side = max(x1 - x0, y1 - y0) * 1.04
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    bx0, by0 = cx - side / 2, cy - side / 2
    uv = np.zeros((len(P), 2))
    uv[vids, 0] = (scr[vids, 0] - bx0) / side
    uv[vids, 1] = (scr[vids, 1] - by0) / side
    # every texel: which head face, where in it
    Fs = F[sel]
    fid = np.nonzero(sel)[0]
    uscr = np.c_[uv[:, 0] * size, uv[:, 1] * size, scr[:, 2]]
    _, _, _, at = raster.rasterize(uscr, Fs, size)          # depth keeps the nearest face where front projections overlap
    ys, xs = np.nonzero(at >= 0)
    fl = at[ys, xs]
    A, B, C = uscr[Fs[fl, 0]], uscr[Fs[fl, 1]], uscr[Fs[fl, 2]]
    X, Y = xs + 0.5, ys + 0.5
    d = (B[:, 1] - C[:, 1]) * (A[:, 0] - C[:, 0]) + (C[:, 0] - B[:, 0]) * (A[:, 1] - C[:, 1])
    d = np.where(np.abs(d) > 1e-12, d, 1.0)
    w0 = ((B[:, 1] - C[:, 1]) * (X - C[:, 0]) + (C[:, 0] - B[:, 0]) * (Y - C[:, 1])) / d
    w1 = ((C[:, 1] - A[:, 1]) * (X - C[:, 0]) + (A[:, 0] - C[:, 0]) * (Y - C[:, 1])) / d
    w2 = 1.0 - w0 - w1
    ou = w0 * UV[Fs[fl, 0], 0] + w1 * UV[Fs[fl, 1], 0] + w2 * UV[Fs[fl, 2], 0]
    ov = w0 * UV[Fs[fl, 0], 1] + w1 * UV[Fs[fl, 1], 1] + w2 * UV[Fs[fl, 2], 1]
    old = _sample_tex(tex, ou, ov)
    # the picture at the same place (the map is a front projection: a texel is a picture position)
    pic = np.asarray(picture.convert("RGB").resize((psize, psize), Image.LANCZOS), dtype=np.float64)
    pm = picture_figure(picture, psize)
    px, py = bx0 + X / size * side, by0 + Y / size * side
    col = _bilinear(pic, px, py)
    ix, iy = np.clip(px.astype(np.int64), 0, psize - 1), np.clip(py.astype(np.int64), 0, psize - 1)
    vz = vertex_facing(m)
    w = facing_weight(w0 * vz[Fs[fl, 0]] + w1 * vz[Fs[fl, 1]] + w2 * vz[Fs[fl, 2]]) * pm[iy, ix]
    if hair_guard:
        hair = _hair_colour(m, tex, fitted, pic, pm)
        if hair is not None:
            w = np.where((np.linalg.norm(old - col, axis=1) > 60) & (np.linalg.norm(old - hair, axis=1) < 40), 0.0, w)
    base = np.zeros((size, size, 3))
    patch = np.zeros((size, size, 3))
    weight = np.zeros((size, size))
    base[ys, xs], patch[ys, xs], weight[ys, xs] = old, col, w
    # grow colour two texels into the empty margin so filtering at the island's edge never reads black
    filled = at >= 0
    for _ in range(3):
        grown = raster.dilate(filled, 1) & ~filled
        if not grown.any():
            break
        Pd = np.pad(base, ((1, 1), (1, 1), (0, 0)), mode="edge")
        Fd = np.pad(filled, 1).astype(np.float64)
        acc = sum(Pd[1 + dy:size + 1 + dy, 1 + dx:size + 1 + dx] * Fd[1 + dy:size + 1 + dy, 1 + dx:size + 1 + dx, None]
                  for dy in (-1, 0, 1) for dx in (-1, 0, 1))
        cnt = sum(Fd[1 + dy:size + 1 + dy, 1 + dx:size + 1 + dx] for dy in (-1, 0, 1) for dx in (-1, 0, 1))
        base[grown] = acc[grown] / np.maximum(cnt[grown], 1)[:, None]
        filled |= grown
    img = compose(base, np.where(weight[..., None] > 0, patch, base), weight)
    return {"faces": sel, "uv": uv, "image": img, "box": [float(bx0), float(by0), float(side)],
            "head_faces": int(sel.sum()), "painted_texels": int((weight > 0.02).sum())}


def split_head(g, faces_sel: np.ndarray, uv: np.ndarray, img) -> dict:
    """Give the head its own material in one .glb: the selected faces move to a second primitive of the same mesh, which
    shares every vertex attribute of the first (positions, normals, joints, weights — so the shape and the skinning are
    the very same) but its texture positions; its material is a copy of the body's with the head's own colour map. Only a
    file whose triangles are all in one primitive is split; anything else is refused in words."""
    meshes = g.j.get("meshes", [])
    tri = [(mi, pi) for mi, me in enumerate(meshes) for pi, pr in enumerate(me.get("primitives", []))
           if pr.get("mode", 4) == 4 and "POSITION" in pr.get("attributes", {})]
    if len(tri) != 1:
        raise ValueError(f"the head gets its own map only on a model with one surface ({len(tri)} here)")
    mi, pi = tri[0]
    prim = meshes[mi]["primitives"][pi]
    F = g.accessor(prim["indices"]).reshape(-1, 3).astype(np.int64)
    if len(F) != len(faces_sel):
        raise ValueError("the faces chosen do not belong to this model")
    keep, head = F[~faces_sel], F[faces_sel]
    big = int(F.max()) > 65535
    dt = np.uint32 if big else np.uint16
    prim["indices"] = g.add_accessor(keep.astype(dt).ravel(), "SCALAR", 34963)
    tex_i = g.add_image(img)
    mats = g.j["materials"]
    base_mat = mats[prim.get("material", 0)] if mats else {}
    new_mat = json_copy(base_mat)
    new_mat["name"] = (base_mat.get("name") or "body") + "_head"
    new_mat.setdefault("pbrMetallicRoughness", {})["baseColorTexture"] = {"index": tex_i}
    mats.append(new_mat)
    at = dict(prim["attributes"])
    at["TEXCOORD_0"] = g.add_accessor(uv.astype(np.float32), "VEC2", 34962)
    new_prim = {"attributes": at, "indices": g.add_accessor(head.astype(dt).ravel(), "SCALAR", 34963),
                "material": len(mats) - 1, "mode": 4}
    meshes[mi]["primitives"].append(new_prim)
    return {"head_faces": int(len(head)), "body_faces": int(len(keep)), "material": len(mats) - 1}


def json_copy(d):
    import json
    return json.loads(json.dumps(d))


# --------------------------------------------------------------------------------------------- pictures to look at
def render_views(m: dict, layers: list[tuple[np.ndarray, np.ndarray, object]], views=((0, 0), (-35, 0), (35, 0)),
                 size: int = 320) -> list[np.ndarray]:
    """The head from the front and both three-quarter views. layers: (faces, uv, texture) — one per material; every
    layer is drawn with its own map and the nearest wins by depth."""
    P = m["P"]
    head, _ = head_faces(m)
    vids = np.unique(m["F"][head])
    out = []
    for az, el in views:
        R = raster.view_matrix(az, el)
        S = P[vids] @ R.T
        lo, hi = S[:, :2].min(0), S[:, :2].max(0)
        scr, _ = raster.project(P, R, size, margin=0.08, box=(lo, hi))
        depth = np.full((size, size), np.inf)
        img = np.full((size, size, 3), 232.0)
        for faces, uv, tex in layers:
            mk, dp, col, _ = raster.rasterize(scr, faces, size, uv, tex, want_color=True)
            nearer = mk & (dp < depth)
            img[nearer] = col[nearer]
            depth[nearer] = dp[nearer]
        out.append(img.astype(np.uint8))
    return out


def before_after_sheet(before: list[np.ndarray], after: list[np.ndarray], title: str, out_path) -> None:
    """Old above new: the head from the front and both three-quarter views."""
    from PIL import Image, ImageDraw
    n, s = len(before), before[0].shape[0]
    sheet = Image.new("RGB", (n * s, 2 * s + 28), (40, 40, 44))
    for i, (a, b) in enumerate(zip(before, after)):
        sheet.paste(Image.fromarray(a), (i * s, 28))
        sheet.paste(Image.fromarray(b), (i * s, 28 + s))
    d = ImageDraw.Draw(sheet)
    d.text((8, 8), title[:120], fill=(235, 235, 235))
    d.text((8, 32), "before", fill=(20, 20, 20))
    d.text((8, 32 + s), "after", fill=(20, 20, 20))
    sheet.save(out_path)
