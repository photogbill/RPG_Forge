"""Real materials on made models: a shelf material's true channels put onto a model that already exists (BUILD 104).

An image-to-3D model comes with the right shape and one painted picture: its normal map carries the large shape the
model was baked from, its roughness is nearly one number and its colour is a photograph. Under a moving lamp it reads as
a photograph of a wall. The shelf (Poly Haven, ambientCG; CC0) has the real thing for most surfaces a town is built
from. This module puts the shelf's channels onto the model's own atlas, two ways, and measures both against the model
as it was:

- **Route A, detail on top**: the model's colour is kept (its own paint, wear, windows and lettering); the shelf
  material's normal, roughness and occlusion are added as detail, projected triplanar at real-world scale from the
  model's own surface, and the shelf colour only as a faint brightness overlay whose mean is one.
- **Route B, regions replaced**: the surface is split into regions (roof: facing up; walls: upright; the rest), each
  region takes its shelf material's colour tinted to the model's own colour there (a white wall stays white), and the
  model's pixels are kept wherever the region can't be told (trim, glass, lettering: colours far from the region's own).

Both write back into the model's own atlas: the geometry is copied byte for byte, so the triangle count cannot grow and
the unwrap cannot move. Only the three pictures (colour, normal, occlusion-roughness-metal) are new.

Nothing here names a game. A game's choices (which shelf set for which class, tile sizes) are its own file; the forge's
defaults below are proposals by the shelf's own ids.

    python -m forge.materials.realmat classes "<words>"
    python -m forge.materials.realmat measure <model.glb> [--words "..."]
    python -m forge.materials.realmat apply <model.glb> <out.glb> --route A|B --words "..." [--choices file.json]
"""
from __future__ import annotations

import io
import json
import logging
import math
import re
import time
from pathlib import Path

import numpy as np

log = logging.getLogger("forge.realmat")
ROOT = Path(__file__).resolve().parents[2]

# ------------------------------------------------------------------------------------------------ classes from words
# Ordered: the first pattern that matches a phrase wins for that phrase. A phrase is a clause of the words (split at
# commas, "with", "and", ";"), so "white-painted wooden rockers with a round side table" reads painted_wood once.
COLOUR = (r"\b(black|white|red|green|olive(-green)?|blue|navy|yellow|cream|grey|gray|silver(-grey)?|mint(-green)?|maroon|orange|"
          r"brown|tan|beige|pink|teal|dark|pale|light)\b")
CLASS_WORDS: list[tuple[str, str]] = [
    ("metal_roof", r"\b(metal|tin|standing-seam|corrugated|steel)[\w -]{0,14}\broof(ing)?\b"),
    ("roofing", r"\b(asphalt shingle|shingle[sd]?|roof(ing)?(?! box| rack| rails?)|tar ?paper)\b"),
    ("siding", r"\b(siding|clapboard|weatherboard|lap boards?)\b"),
    ("brick", r"\bbricks?\b"),
    ("rust", r"\brust(ed|y|ing)?\b"),
    ("painted_metal", r"\b(enamel(led)?|painted (steel|metal|iron|aluminium|aluminum)|(steel|metal|iron)\b[^,]*\bpainted)\b"),
    ("painted_metal", COLOUR + r"[\w -]{0,24}\b(steel|metal|iron|cast-iron|alumin(i)?um|tin)\b"),
    ("painted_metal", r"\b(sedan|minivan|station wagon|estate wagon|pickup truck|car(?! tire| tyre)|truck|van|refrigerator|fridge|range|stove|condenser|grill|kettle)\b"),
    ("metal", r"\b(steel|iron|cast-iron|alumin(i)?um|chrome|brass|copper|galvani[sz]ed|metal|tin|wrought)\b"),
    ("painted_wood", r"\b(painted|white-painted|red-painted|beadboard|picket)\b[^,]*\b(wood(en)?|pine|boards?|beadboard|picket|planks?|rockers?|bench|chairs?|table|stool|chest|bookcase|bookshelf|cupboard|cabinet|fence)\b|\bbeadboard\b|\bpicket\b|\bboard-and-batten\b|\b(wood(en)?|pine|boards?|planks?)\b[^,]*\bpainted\b"),
    ("wood", r"\b(wood(en)?|oak|pine|cedar|teak|maple|walnut|chestnut|plank(s)?|timber|logs?|plywood|lumber|hewn|staves)\b"),
    ("concrete", r"\b(concrete|cement|cinder ?block)\b"),
    ("asphalt", r"\b(asphalt|tarmac|blacktop)\b"),
    ("stone", r"\b(stone|fieldstone|granite|flagstones?|sandstone|slate|marble)\b"),
    ("plaster", r"\b(plaster|stucco)\b"),
    ("tile", r"\b(tiles?|tiled|linoleum)\b"),
    ("glass", r"\bglass\b"),
    ("fabric", r"\b(fabric|canvas|cushions?|quilt|velvet|wool|rugs?|upholster(ed|y)|linen|cotton|burlap|tarp|vinyl cover|flannel)\b"),
    ("leather", r"\bleather\b"),
    ("plastic", r"\b(plastic|resin|fibreglass|fiberglass|acrylic|vinyl|pvc)\b"),
]
# A surface whose look is many small things (shelves of books, a wall of photographs, a heap of parts) has no one
# material to put on it: the clutter is the look. Such words keep the model as it is, with the reason.
CLUTTER = r"\b(crowded|crammed|covered in|heap(ed)? (of|with)|stack(ed)? of|rows of|shelves of|spilling|full of|group of|projects)\b"
STRUCTURE = {"building"}


def _phrases(words: str) -> list[str]:
    w = (words or "").lower()
    # the style start ("Fantastic Realism, Hyperrealistic.") is not the thing
    w = re.sub(r"^[^.]*\bhyperrealistic\.\s*", "", w)
    first = re.split(r"(?<=[a-z])\.\s", w)[0]               # the thing itself is the first sentence
    return [p.strip() for p in re.split(r",|;|\bwith\b|\bunder\b|\bon a\b|\band a\b", first) if p.strip()]


def classes_of(words: str, kind: str = "prop") -> dict:
    """Which material classes the words name, in the order they are named; the first is the dominant one.
    {"classes": [...], "dominant": str|None, "mixed": bool, "clutter": bool}"""
    found: list[str] = []
    phrases = _phrases(words)
    for ph in phrases:
        hits = {}
        for cls, pat in CLASS_WORDS:
            mt = re.search(pat, ph)
            if mt and cls not in hits:
                hits[cls] = mt.start()
        for plain, painted in (("wood", "painted_wood"), ("metal", "painted_metal"), ("metal", "rust"), ("plastic", "siding"), ("asphalt", "roofing"), ("roofing", "metal_roof"), ("metal", "metal_roof"), ("painted_metal", "metal_roof")):
            if painted in hits and plain in hits:
                hits.pop(plain)
        for cls in sorted(hits, key=lambda c: hits[c]):
            if cls not in found:
                found.append(cls)
    lw = (words or "").lower()
    if "vinyl siding" in lw and "plastic" in found:
        found.remove("plastic")
    clutter = bool(re.search(CLUTTER, " ".join(phrases[:2]))) and kind not in STRUCTURE
    body = [c for c in found if c != "glass"]
    if kind not in STRUCTURE and len(body) > 1 and body[0] in ("roofing", "metal_roof"):
        body = body[1:] + ["roofing"]                       # a prop's roof is its top, not the thing
    dom = body[0] if body else None
    return {"classes": found, "dominant": dom, "mixed": len([c for c in found if c != "glass"]) > 1, "clutter": clutter}


# ------------------------------------------------------------------------------------------------ the shelf's defaults
# Proposals by shelf id (p: Poly Haven texture, a: ambientCG material). tile_m: the width of the picture in metres at
# real size. rough: the class's mean roughness (glTF); metal: 0 or 1 for the class.
DEFAULT_CHOICES: dict = {
    "siding":        {"set": "p:exterior_wall_cladding_03", "tile_m": 2.0, "rough": 0.55, "metal": 0.0, "detail": 1.0},
    "roofing":       {"set": "p:grey_roof_01", "tile_m": 3.0, "rough": 0.85, "metal": 0.0, "detail": 1.0},
    "metal_roof":    {"set": "p:box_profile_metal_sheet", "tile_m": 2.0, "rough": 0.4, "metal": 0.6, "detail": 0.8},
    "brick":         {"set": "p:red_brick", "tile_m": 2.0, "rough": 0.85, "metal": 0.0, "detail": 1.0},
    "painted_wood":  {"set": "p:white_planks_clean", "tile_m": 1.5, "rough": 0.55, "metal": 0.0, "detail": 0.7},
    "wood":          {"set": "p:wood_table_worn", "tile_m": 1.2, "rough": 0.65, "metal": 0.0, "detail": 0.8},
    # bare metal keeps the model's own metal channel: forcing 1 over the whole thing turned painted iron, a green hose
    # and a fabric shade to chrome (2026-11-24, a radiator painted cream). "metal": null = keep the model's own.
    "metal":         {"set": "a:Metal046B", "tile_m": 1.0, "rough": 0.45, "metal": None, "detail": 0.6},
    "painted_metal": {"set": "a:Metal055A", "tile_m": 1.0, "rough": 0.45, "metal": 0.0, "detail": 0.6},
    "rust":          {"set": "p:rusty_metal_02", "tile_m": 1.0, "rough": 0.8, "metal": 0.3, "detail": 0.8},
    "concrete":      {"set": "p:brushed_concrete", "tile_m": 2.0, "rough": 0.85, "metal": 0.0, "detail": 1.0},
    "asphalt":       {"set": "p:asphalt_floor", "tile_m": 3.0, "rough": 0.9, "metal": 0.0, "detail": 1.0},
    "stone":         {"set": "p:stone_wall_03", "tile_m": 1.5, "rough": 0.85, "metal": 0.0, "detail": 0.8},
    "plaster":       {"set": "p:painted_plaster_wall", "tile_m": 2.0, "rough": 0.8, "metal": 0.0, "detail": 0.8},
    "tile":          {"set": "p:concrete_tiles", "tile_m": 1.0, "rough": 0.5, "metal": 0.0, "detail": 0.6},
    "fabric":        {"set": "p:rough_linen", "tile_m": 0.4, "rough": 0.9, "metal": 0.0, "detail": 0.7},
    "leather":       {"set": "a:Leather037", "tile_m": 0.5, "rough": 0.6, "metal": 0.0, "detail": 0.6},
    "plastic":       {"set": "p:weathered_pvc_tank", "tile_m": 1.0, "rough": 0.45, "metal": 0.0, "detail": 0.35},
}
# Route B only for these (their look is the material: a wall, a roof); everything else keeps its own colour.
REGION_CLASSES = {"siding", "roofing", "metal_roof", "brick", "concrete", "asphalt", "plaster", "stone"}
LIMITS = {"delta_e_mean": 6.0, "delta_e_p95": 14.0, "tris_grow": 0}


def choices(game_file: Path | None = None) -> dict:
    """The forge's defaults with a game's own choices laid over (`{"classes": {cls: {...}}, "models": {id: {...}}}`)."""
    out = {"classes": {k: dict(v) for k, v in DEFAULT_CHOICES.items()}, "models": {}}
    if game_file and Path(game_file).exists():
        g = json.loads(Path(game_file).read_text(encoding="utf-8"))
        for k, v in (g.get("classes") or {}).items():
            out["classes"].setdefault(k, {}).update(v)
        out["models"] = g.get("models") or {}
    return out


def library_dir() -> Path:
    """The shelf: FORGE_LIBRARY if set (a copy of the forge elsewhere), else the forge's own library/."""
    import os
    return Path(os.environ.get("FORGE_LIBRARY") or ROOT / "library")


def shelf_files(sid: str, library: Path | None = None) -> dict:
    """{colour, normal, rough, ao, height} paths of a shelf set (OpenGL normals), and its licence line."""
    lib = Path(library or library_dir())
    src, aid = sid.split(":", 1)
    out: dict = {"id": sid}
    if src == "p":
        d = lib / "polyhaven" / aid
        pick = {"colour": "_colour_", "normal": "_normal_", "rough": "_roughness_", "ao": "_ao_", "height": "_height_"}
        for k, tag in pick.items():
            f = sorted(d.glob(f"{aid}{tag}*.*"))
            out[k] = f[0] if f else None
        out["licence"] = f"Poly Haven '{aid}' (CC0), polyhaven.com"
    else:
        d = lib / "ambientcg" / aid
        pick = {"colour": "_Color", "normal": "_NormalGL", "rough": "_Roughness", "ao": "_AmbientOcclusion", "height": "_Displacement"}
        for k, tag in pick.items():
            f = sorted(d.glob(f"*{tag}.png")) or sorted(d.glob(f"*{tag}.jpg"))
            out[k] = f[0] if f else None
        out["licence"] = f"ambientCG '{aid}' (CC0), ambientcg.com"
    out["folder"] = d
    return out


# ------------------------------------------------------------------------------------------------ pictures
def _load(p, size: int | None = None, grey: bool = False) -> np.ndarray:
    from PIL import Image
    im = Image.open(p)
    if size and max(im.size) > size:
        im.draft("RGB", (size, size))
        im = im.resize((size, size), Image.BILINEAR)
    if grey:
        if im.mode in ("I;16", "I;16B", "I"):
            a = np.asarray(im, dtype=np.float32)
            return a / (65535.0 if a.max() > 255 else 255.0)
        return np.asarray(im.convert("L"), dtype=np.float32) / 255.0
    return np.asarray(im.convert("RGB"), dtype=np.float32) / 255.0


def _img(a: np.ndarray):
    from PIL import Image
    a = np.clip(a * 255.0 + 0.5, 0, 255).astype(np.uint8)
    return Image.fromarray(a)


def srgb_to_linear(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def lab(rgb: np.ndarray) -> np.ndarray:
    """sRGB (0..1) to CIE L*a*b* (D65)."""
    lin = srgb_to_linear(rgb)
    M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]], dtype=np.float32)
    xyz = lin @ M.T / np.array([0.95047, 1.0, 1.08883], dtype=np.float32)
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def sample_wrap(img: np.ndarray, u: np.ndarray, v: np.ndarray) -> np.ndarray:
    """Bilinear sample of a tiling picture at (u, v) in tiles (any real numbers)."""
    H, W = img.shape[:2]
    x = (u % 1.0) * W - 0.5
    y = (v % 1.0) * H - 0.5
    x0 = np.floor(x).astype(np.int64)
    y0 = np.floor(y).astype(np.int64)
    fx = (x - x0).astype(np.float32)
    fy = (y - y0).astype(np.float32)
    x0 %= W
    y0 %= H
    x1 = (x0 + 1) % W
    y1 = (y0 + 1) % H
    if img.ndim == 3:
        fx = fx[:, None]
        fy = fy[:, None]
    return ((img[y0, x0] * (1 - fx) + img[y0, x1] * fx) * (1 - fy) + (img[y1, x0] * (1 - fx) + img[y1, x1] * fx) * fy)


# ------------------------------------------------------------------------------------------------ the model
def _glb():
    from forge.threed.meshio import Glb
    return Glb


def read_model(path) -> dict:
    """The model's mesh (world space, the size it stands at), its one material and its three pictures."""
    Glb = _glb()
    g = Glb.load(path)
    m = g.mesh()
    mats = g.j.get("materials") or [{}]
    mat = mats[0]
    pbr = mat.get("pbrMetallicRoughness") or {}
    def tex_index(ref):
        return None if not ref else ref.get("index")
    ti = {"colour": tex_index(pbr.get("baseColorTexture")), "orm": tex_index(pbr.get("metallicRoughnessTexture")),
          "normal": tex_index(mat.get("normalTexture")), "occlusion": tex_index(mat.get("occlusionTexture"))}
    pics = {}
    for k, t in ti.items():
        if t is None:
            pics[k] = None
            continue
        im = g.texture_image(mat, {"colour": "baseColorTexture", "orm": "metallicRoughnessTexture",
                                   "normal": "normalTexture", "occlusion": "occlusionTexture"}[k])
        pics[k] = np.asarray(im.convert("RGB"), dtype=np.float32) / 255.0 if im is not None else None
    tris = int(len(m["F"]))
    return {"glb": g, "mesh": m, "material": mat, "textures": ti, "pics": pics, "tris": tris,
            "n_materials": len(mats), "factors": {"metal": float(pbr.get("metallicFactor", 1.0)),
                                                   "rough": float(pbr.get("roughnessFactor", 1.0))}}


def raster_uv(P, F, UV, N, W: int, H: int) -> dict:
    """Every texel of a W×H atlas that a triangle covers: its triangle, its world position, normal and tangent frame.

    The frame follows glTF: +X along increasing u, +Y up in the picture (decreasing v), +Z the surface normal."""
    face = np.full((H, W), -1, dtype=np.int32)
    bary = np.zeros((H, W, 3), dtype=np.float32)
    x = UV[:, 0] * W - 0.5
    y = UV[:, 1] * H - 0.5
    tx, ty = x[F], y[F]
    lo_x = np.floor(tx.min(1)).astype(np.int64)
    hi_x = np.ceil(tx.max(1)).astype(np.int64)
    lo_y = np.floor(ty.min(1)).astype(np.int64)
    hi_y = np.ceil(ty.max(1)).astype(np.int64)
    det = (ty[:, 1] - ty[:, 2]) * (tx[:, 0] - tx[:, 2]) + (tx[:, 2] - tx[:, 1]) * (ty[:, 0] - ty[:, 2])
    span = np.maximum(hi_x - lo_x, hi_y - lo_y) + 1
    eps = -1e-4
    ok = np.abs(det) > 1e-12
    # triangles in buckets by the size of their box, each bucket in one go; small ones first, so the bigger (better
    # sampled) triangle wins a texel two of them share on an edge
    edges = [1, 2, 4, 8, 16, 32, 64, 128, 256, 512, 1024, 4096]
    for b0, b1 in zip(edges[:-1], edges[1:]):
        sel = np.where((ok & (span > b0) & (span <= b1)) if b0 > 1 else (ok & (span <= b1)))[0]
        if not len(sel):
            continue
        k = b1
        chunk = max(1, int(4_000_000 // (k * k)))
        for c0 in range(0, len(sel), chunk):
            ii = sel[c0:c0 + chunk]
            ox = np.arange(k)[None, None, :] + lo_x[ii][:, None, None]
            oy = np.arange(k)[None, :, None] + lo_y[ii][:, None, None]
            T = lambda a: a[ii][:, None, None]                  # noqa: E731
            d = T(det)
            l0 = ((T(ty[:, 1]) - T(ty[:, 2])) * (ox - T(tx[:, 2])) + (T(tx[:, 2]) - T(tx[:, 1])) * (oy - T(ty[:, 2]))) / d
            l1 = ((T(ty[:, 2]) - T(ty[:, 0])) * (ox - T(tx[:, 2])) + (T(tx[:, 0]) - T(tx[:, 2])) * (oy - T(ty[:, 2]))) / d
            l2 = 1 - l0 - l1
            ins = (l0 >= eps) & (l1 >= eps) & (l2 >= eps) & (ox >= 0) & (ox < W) & (oy >= 0) & (oy < H)
            ins &= (ox <= T(hi_x)) & (oy <= T(hi_y))
            t_i, r_i, c_i = np.nonzero(ins)
            if not len(t_i):
                continue
            px = (ox + 0 * oy)[t_i, r_i, c_i]
            py = (oy + 0 * ox)[t_i, r_i, c_i]
            face[py, px] = ii[t_i]
            bary[py, px] = np.stack([l0[t_i, r_i, c_i], l1[t_i, r_i, c_i], l2[t_i, r_i, c_i]], -1)
    cov = face >= 0
    fi = face[cov]
    b = bary[cov]
    tri = F[fi]
    pos = (P[tri] * b[..., None]).sum(1)
    # per-triangle tangent frame from positions and UVs
    p0, p1, p2 = P[F[:, 0]], P[F[:, 1]], P[F[:, 2]]
    u0, u1, u2 = UV[F[:, 0]], UV[F[:, 1]], UV[F[:, 2]]
    e1, e2 = p1 - p0, p2 - p0
    d1, d2 = u1 - u0, u2 - u0
    r = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]
    r = np.where(np.abs(r) < 1e-20, 1e-20, r)
    T = (e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) / r[:, None]      # d pos / d u
    B = (e2 * d1[:, 0:1] - e1 * d2[:, 0:1]) / r[:, None]      # d pos / d v
    fn = np.cross(e1, e2)
    area = np.linalg.norm(fn, axis=1) * 0.5
    fn = fn / np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-20)
    if N is not None:
        n = (N[tri] * b[..., None]).sum(1)
    else:
        n = fn[fi]
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    t = T[fi]
    t = t - n * (t * n).sum(1, keepdims=True)
    t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-12)
    up = -B[fi]                                             # up in the picture = decreasing v
    sign = np.sign((np.cross(n, t) * up).sum(1))
    sign[sign == 0] = 1
    bt = np.cross(n, t) * sign[:, None]
    uv_area = np.abs(r) * 0.5 * W * H
    return {"cov": cov, "face": face, "pos": pos.astype(np.float32), "n": n.astype(np.float32), "t": t.astype(np.float32),
            "b": bt.astype(np.float32), "area_m2": float(area.sum()), "texels": int(cov.sum()),
            "face_area": area, "face_uv_area": uv_area}


# ------------------------------------------------------------------------------------------------ measuring
def decode_normal(px: np.ndarray) -> np.ndarray:
    n = px * 2.0 - 1.0
    return n / np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-6)


def measure(model: dict, ras: dict | None = None) -> dict:
    """The numbers 'better' is measured against: maps present, how much the roughness varies, how much the normal map
    adds below the shape's own scale, texel density at real size, colour."""
    pics = model["pics"]
    col = pics["colour"]
    H, W = col.shape[:2]
    if ras is None:
        m = model["mesh"]
        ras = raster_uv(m["P"], m["F"], m["UV"], m["N"], W, H)
    cov = ras["cov"]
    out = {"tris": model["tris"], "atlas": [W, H], "maps": {k: (v is not None) for k, v in pics.items()},
           "materials": model["n_materials"], "texels_used": round(float(cov.mean()), 3),
           "area_m2": round(ras["area_m2"], 2),
           "texel_per_m": round(math.sqrt(ras["texels"] / max(ras["area_m2"], 1e-6)), 1)}
    orm = pics["orm"]
    if orm is not None:
        oh, ow = orm.shape[:2]
        c2 = cov if (oh, ow) == (H, W) else _resize_mask(cov, ow, oh)
        r = orm[..., 1][c2] * model["factors"]["rough"]
        mt = orm[..., 2][c2] * model["factors"]["metal"]
        out["rough_mean"] = round(float(r.mean()), 3)
        out["rough_spread"] = round(float(np.percentile(r, 90) - np.percentile(r, 10)), 3)
        out["metal_mean"] = round(float(mt.mean()), 3)
        out["occlusion_mean"] = round(float(orm[..., 0][c2].mean()), 3)
    else:
        out.update(rough_mean=None, rough_spread=0.0, metal_mean=None)
    nm = pics["normal"]
    if nm is not None:
        n = decode_normal(nm)
        nh, nw = n.shape[:2]
        c2 = cov if (nh, nw) == (H, W) else _resize_mask(cov, nw, nh)
        tilt = np.degrees(np.arccos(np.clip(n[..., 2], -1, 1)))
        out["normal_tilt_mean_deg"] = round(float(tilt[c2].mean()), 2)
        # what the normal map adds at small scale: the tilt that is left after a 9-texel blur takes the shape away
        hp = _highpass_tilt(n, c2)
        out["normal_fine_deg"] = round(hp, 2)
    else:
        out["normal_tilt_mean_deg"] = 0.0
        out["normal_fine_deg"] = 0.0
    L = lab(col[cov])
    out["colour_lab_mean"] = [round(float(x), 1) for x in L.mean(0)]
    out["colour_fine"] = round(float(_highpass_lum(col, cov)), 3)
    return out


def _resize_mask(cov, w, h):
    from PIL import Image
    return np.asarray(Image.fromarray(cov.astype(np.uint8) * 255).resize((w, h), Image.NEAREST)) > 127


def _box(a: np.ndarray, r: int) -> np.ndarray:
    """A box blur of radius r (summed-area table), edges clamped."""
    if r <= 0:
        return a
    pad = [(r + 1, r), (r + 1, r)] + [(0, 0)] * (a.ndim - 2)
    s = np.pad(a, pad, mode="edge").cumsum(0).cumsum(1)
    k = 2 * r + 1
    return (s[k:, k:] - s[:-k, k:] - s[k:, :-k] + s[:-k, :-k]) / (k * k)


def masked_blur(a: np.ndarray, mask: np.ndarray, r: int) -> np.ndarray:
    """A blur that only averages texels inside the mask (normalised convolution): islands don't bleed into gutters."""
    m = mask.astype(np.float32)
    if a.ndim == 3:
        num = _box(a * m[..., None], r)
        den = _box(m, r)[..., None]
    else:
        num = _box(a * m, r)
        den = _box(m, r)
    return num / np.maximum(den, 1e-6)


def _highpass_tilt(n, cov) -> float:
    b = masked_blur(n, cov, 4)
    b /= np.maximum(np.linalg.norm(b, axis=-1, keepdims=True), 1e-6)
    d = np.degrees(np.arccos(np.clip((n * b).sum(-1), -1, 1)))
    return float(d[cov].mean())


def _highpass_lum(col, cov) -> float:
    L = col.mean(-1)
    return float(np.abs(L - masked_blur(L, cov, 4))[cov].mean())


# ------------------------------------------------------------------------------------------------ triplanar
def triplanar_weights(n: np.ndarray, sharp: float = 6.0) -> np.ndarray:
    w = np.abs(n) ** sharp
    return w / np.maximum(w.sum(1, keepdims=True), 1e-12)


def _plane_uv(pos, axis, tile_m):
    if axis == 0:
        return pos[:, 2] / tile_m, -pos[:, 1] / tile_m          # a wall facing x: across = z, up = y
    if axis == 1:
        return pos[:, 0] / tile_m, pos[:, 2] / tile_m           # facing up: x, z
    return pos[:, 0] / tile_m, -pos[:, 1] / tile_m              # facing z: across = x, up = y


def triplanar_scalar(img, pos, w, tile_m):
    out = np.zeros(len(pos), dtype=np.float32)
    for a in range(3):
        sel = w[:, a] > 1e-3
        if sel.any():
            u, v = _plane_uv(pos[sel], a, tile_m)
            s = sample_wrap(img, u, v)
            out[sel] += w[sel, a] * (s if s.ndim == 1 else s.mean(-1))
    return out


def triplanar_rgb(img, pos, w, tile_m):
    out = np.zeros((len(pos), 3), dtype=np.float32)
    for a in range(3):
        sel = w[:, a] > 1e-3
        if sel.any():
            u, v = _plane_uv(pos[sel], a, tile_m)
            out[sel] += w[sel, a][:, None] * sample_wrap(img, u, v)
    return out


def triplanar_normal(nimg, pos, n, w, tile_m, strength: float = 1.0) -> np.ndarray:
    """A tiling OpenGL normal map projected three ways onto a surface and blended in world space ('whiteout', Golus
    2017). Returns the world-space normal, which equals `n` where the map is flat."""
    out = np.zeros_like(n)
    for a in range(3):
        sel = w[:, a] > 1e-3
        if not sel.any():
            continue
        u, v = _plane_uv(pos[sel], a, tile_m)
        t = sample_wrap(nimg, u, v) * 2.0 - 1.0
        t[:, :2] *= strength
        nn = n[sel]
        # the plane's own axes: right = d(position)/du, up = -d(position)/dv (the picture's up), as _plane_uv says
        if a == 0:
            right, upv = np.array([0, 0, 1.0]), np.array([0, 1.0, 0])
        elif a == 1:
            right, upv = np.array([1.0, 0, 0]), np.array([0, 0, -1.0])
        else:
            right, upv = np.array([1.0, 0, 0]), np.array([0, 1.0, 0])
        face = np.zeros(3)
        face[a] = 1.0
        sgn = np.sign(nn[:, a])
        sgn[sgn == 0] = 1
        # seen from the back of the plane the picture is mirrored: right flips with the side
        r = right[None, :] * sgn[:, None]
        world = t[:, 0:1] * r + t[:, 1:2] * upv[None, :] + t[:, 2:3] * (face[None, :] * sgn[:, None])
        # whiteout: add the surface normal's own tilt in this plane, keep the map's tilt on top of it
        dn = nn - (nn * face).sum(1, keepdims=True) * face
        world = world + dn
        world /= np.maximum(np.linalg.norm(world, axis=1, keepdims=True), 1e-12)
        out[sel] += w[sel, a][:, None] * world
    out /= np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-12)
    return out


def rnm(base_ts: np.ndarray, detail_ts: np.ndarray) -> np.ndarray:
    """Reoriented normal mapping: `detail` laid on `base`, both tangent-space unit vectors."""
    t = base_ts + np.array([0, 0, 1.0], dtype=np.float32)
    u = detail_ts * np.array([-1, -1, 1.0], dtype=np.float32)
    r = t * (t * u).sum(1, keepdims=True) / np.maximum(t[:, 2:3], 1e-6) - u
    return r / np.maximum(np.linalg.norm(r, axis=1, keepdims=True), 1e-12)


# ------------------------------------------------------------------------------------------------ regions
def regions(ras: dict, colour_cov: np.ndarray, kind: str, cls: dict) -> np.ndarray:
    """A region name per covered texel: 'roof' (faces up, upper part), 'wall' (upright), 'base' (faces down, the ground
    contact), 'part' (everything on a prop). 'keep' where the colour is far from its region's own (trim, glass, signs)."""
    n, pos = ras["n"], ras["pos"]
    upd = n[:, 1]
    reg = np.full(len(n), "part", dtype=object)
    if kind == "building":
        y0, y1 = pos[:, 1].min(), pos[:, 1].max()
        hrel = (pos[:, 1] - y0) / max(y1 - y0, 1e-6)
        reg[:] = "wall"
        reg[(upd > 0.35) & (hrel > 0.3)] = "roof"
        reg[(upd < -0.5)] = "base"
        reg[(upd > 0.35) & (hrel <= 0.3)] = "base"
    L = lab(colour_cov)
    for name in set(reg.tolist()):
        sel = reg == name
        if sel.sum() < 50:
            continue
        med = np.median(L[sel], 0)
        d = np.sqrt(((L[sel] - med) ** 2).sum(1))
        far = np.percentile(d, 75) * 2.2 + 6.0
        idx = np.where(sel)[0]
        reg[idx[d > far]] = "keep"
    return reg


def region_class(region: str, info: dict) -> str | None:
    cl = [c for c in info["classes"] if c != "glass"]
    if region == "keep":
        return None
    if region == "roof":
        for c in ("roofing", "metal_roof"):
            if c in cl:
                return c
        return info["dominant"]
    if region == "wall":
        for c in ("siding", "brick", "plaster", "concrete", "painted_wood", "wood", "stone", "painted_metal", "metal", "plastic"):
            if c in cl:
                return c
        return None if (info["dominant"] in ("roofing", "metal_roof")) else info["dominant"]
    if region == "base":
        for c in ("concrete", "brick", "stone"):
            if c in cl:
                return c
        return None
    return info["dominant"]


# ------------------------------------------------------------------------------------------------ the routes
class Shelf:
    """Shelf sets loaded once, at a working size."""

    def __init__(self, library: Path | None = None, size: int = 1024):
        self.lib = library
        self.size = size
        self.cache: dict = {}

    def get(self, sid: str) -> dict:
        if sid not in self.cache:
            f = shelf_files(sid, self.lib)
            s = {"id": sid, "licence": f["licence"]}
            for k in ("colour", "normal"):
                s[k] = _load(f[k], self.size) if f.get(k) else None
            for k in ("rough", "ao", "height"):
                s[k] = _load(f[k], self.size, grey=True) if f.get(k) else None
            if s["normal"] is None:
                raise FileNotFoundError(f"shelf set {sid} has no normal map at {f['folder']}")
            c = s["colour"]
            s["colour_mean"] = c.reshape(-1, 3).mean(0) if c is not None else np.array([0.5, 0.5, 0.5], np.float32)
            s["lum"] = c.mean(-1) / max(float(c.mean()), 1e-6) if c is not None else None
            self.cache[sid] = s
        return self.cache[sid]


def apply(model: dict, info: dict, route: str, ch: dict, shelf: Shelf, kind: str = "prop",
          model_choice: dict | None = None) -> dict:
    """Route A or B on one model. Returns {"pics": {colour, normal, orm}, "used": {class: set}, "ras": ..., "regions"}."""
    pics = model["pics"]
    col = pics["colour"]
    H, W = col.shape[:2]
    m = model["mesh"]
    ras = raster_uv(m["P"], m["F"], m["UV"], m["N"], W, H)
    cov = ras["cov"]
    c_cov = col[cov]
    n, pos = ras["n"], ras["pos"]
    w = triplanar_weights(n)
    # the model's own normal and ORM at the colour's size
    base_n = _at_size(pics["normal"], W, H)
    base_ts = decode_normal(base_n[cov]) if base_n is not None else np.tile(np.array([0, 0, 1.0], np.float32), (len(n), 1))
    orm = _at_size(pics["orm"], W, H)
    occ_img = _at_size(pics["occlusion"], W, H) if model["textures"].get("occlusion") not in (None, model["textures"].get("orm")) else None
    o_cov = orm[cov] if orm is not None else np.tile(np.array([1.0, 0.8, 0.0], np.float32), (len(n), 1))
    if occ_img is not None:
        o_cov = o_cov.copy()
        o_cov[:, 0] = occ_img[cov][:, 0]
    split = "building" if (kind == "building" or "roofing" in info["classes"]) else kind
    reg = regions(ras, c_cov, split, info) if (split == "building" or route == "B") else np.full(len(n), "part", dtype=object)
    new_c = c_cov.copy()
    new_ts = base_ts.copy()
    new_o = o_cov.copy()
    used = {}
    mc = model_choice or {}
    for name in sorted(set(reg.tolist())):
        sel = reg == name
        cls = mc.get(name) or region_class(name, info)
        if not cls or cls not in ch["classes"] or not sel.any():
            continue
        c = ch["classes"][cls]
        s = shelf.get(c["set"])
        used[cls] = c["set"]
        p, nn, ww = pos[sel], n[sel], w[sel]
        tile = float(c.get("tile_m", 2.0))
        strength = float(c.get("detail", 1.0))
        wn = triplanar_normal(s["normal"], p, nn, ww, tile, strength)
        # world detail into each texel's own frame
        t, b = ras["t"][sel], ras["b"][sel]
        d_ts = np.stack([(wn * t).sum(1), (wn * b).sum(1), (wn * nn).sum(1)], -1)
        d_ts /= np.maximum(np.linalg.norm(d_ts, axis=1, keepdims=True), 1e-12)
        new_ts[sel] = rnm(base_ts[sel], d_ts)
        if s["rough"] is not None:
            r = triplanar_scalar(s["rough"], p, ww, tile)
            r = r - r.mean() + float(c.get("rough", 0.7))
            own = o_cov[sel, 1] - o_cov[sel, 1].mean()           # the model's own variation, where it has any, is kept
            new_o[sel, 1] = np.clip(r + 0.6 * own, 0.04, 1.0)
        else:
            new_o[sel, 1] = float(c.get("rough", 0.7))
        if c.get("metal", 0.0) is not None:
            new_o[sel, 2] = float(c.get("metal", 0.0))
        if s["ao"] is not None:
            a = triplanar_scalar(s["ao"], p, ww, tile)
            new_o[sel, 0] = np.clip(o_cov[sel, 0] * (a ** (0.6 * strength)), 0, 1)
        if route == "A":
            if s["lum"] is not None:
                lum = triplanar_scalar(s["lum"], p, ww, tile)
                k = 0.25 * strength
                new_c[sel] = np.clip(c_cov[sel] * (1.0 + k * (lum - 1.0))[:, None], 0, 1)
        else:
            if s["colour"] is not None:
                sc = triplanar_rgb(srgb_to_linear(s["colour"]), p, ww, tile)
                tint = srgb_to_linear(_region_colour(col, cov, reg, name, sel))
                rel = sc / np.maximum(srgb_to_linear(s["colour_mean"])[None, :], 1e-4)
                # the shelf's own pattern at the model's own colour: a white wall stays white
                pat = np.clip(rel.mean(1, keepdims=True), 0.0, 3.0)
                pat = 1.0 + 0.6 * (pat - 1.0)                   # the pattern, not the shelf photograph's own contrast
                hue = rel / np.maximum(rel.mean(1, keepdims=True), 1e-4)
                rel2 = pat * (0.7 + 0.3 * hue)
                new_c[sel] = linear_to_srgb(tint * rel2)
            elif s["lum"] is not None:                       # a region with no shelf colour of its own: as route A
                lum = triplanar_scalar(s["lum"], p, ww, tile)
                new_c[sel] = np.clip(c_cov[sel] * (1.0 + 0.25 * strength * (lum - 1.0))[:, None], 0, 1)
    out_c = col.copy()
    out_c[cov] = new_c
    out_n = (base_n.copy() if base_n is not None else np.tile(np.array([0.5, 0.5, 1.0], np.float32), (H, W, 1)))
    out_n[cov] = new_ts * 0.5 + 0.5
    out_o = orm.copy() if orm is not None else np.tile(np.array([1.0, 0.8, 0.0], np.float32), (H, W, 1))
    out_o[cov] = new_o
    # carry the change a few texels into the gutters, so a mip level never mixes a new texel with an old one
    out_c = _bleed(out_c, col, cov)
    out_n = _bleed(out_n, base_n if base_n is not None else out_n, cov)
    out_o = _bleed(out_o, orm if orm is not None else out_o, cov)
    return {"pics": {"colour": out_c, "normal": out_n, "orm": out_o}, "used": used, "ras": ras,
            "regions": {k: int((reg == k).sum()) for k in set(reg.tolist())}}


def _region_colour(col, cov, reg, name, sel):
    """The model's own colour under a region, smoothed (16 texels) inside the region only: its paint, not its detail."""
    H, W = col.shape[:2]
    mask = np.zeros((H, W), bool)
    idx = np.flatnonzero(cov.ravel())[sel]
    mask.ravel()[idx] = True
    b = masked_blur(col, mask, 16)
    return b[mask]


def _at_size(a, W, H):
    if a is None:
        return None
    if a.shape[:2] == (H, W):
        return a
    from PIL import Image
    return np.asarray(_img(a).resize((W, H), Image.BILINEAR), dtype=np.float32) / 255.0


def _bleed(new: np.ndarray, old: np.ndarray, cov: np.ndarray, r: int = 6) -> np.ndarray:
    """Outside the covered texels, within r texels of them, the change (new - old) is spread outward."""
    m = cov.astype(np.float32)
    delta = (new - old).astype(np.float32) * m[..., None]
    acc = _box(delta, r)
    wt = _box(m, r)
    ring = (~cov) & (wt > 1e-6)
    out = new.copy()
    out[ring] = old[ring] + acc[ring] / wt[ring][:, None]
    return np.clip(out, 0, 1)


# ------------------------------------------------------------------------------------------------ the measure of a result
def compare(before: dict, after_pics: dict, ras: dict) -> dict:
    """ΔE (L*a*b*, 76) between the two colours smoothed by 8 texels (the paint, not the detail), the roughness spread,
    and how much the normal map now adds below the shape's own scale."""
    cov = ras["cov"]
    c0 = before["pics"]["colour"]
    c1 = after_pics["colour"]
    b0 = masked_blur(c0, cov, 8)[cov]
    b1 = masked_blur(c1, cov, 8)[cov]
    de = np.sqrt(((lab(b0) - lab(b1)) ** 2).sum(1))
    r = after_pics["orm"][..., 1][cov]
    n = decode_normal(after_pics["normal"])
    return {"delta_e_mean": round(float(de.mean()), 2), "delta_e_p95": round(float(np.percentile(de, 95)), 2),
            "lightness_shift": round(float(lab(b1)[:, 0].mean() - lab(b0)[:, 0].mean()), 2),
            "rough_spread": round(float(np.percentile(r, 90) - np.percentile(r, 10)), 3),
            "rough_mean": round(float(r.mean()), 3),
            "metal_mean": round(float(after_pics["orm"][..., 2][cov].mean()), 3),
            "normal_fine_deg": round(_highpass_tilt(n, cov), 2),
            "colour_fine": round(_highpass_lum(c1, cov), 3)}


def seam_step(pics_colour: np.ndarray, model: dict, samples: int = 4000) -> float:
    """How much the colour jumps across the unwrap's seams: edges shared in 3D, apart in the picture. Sampled a texel in
    from each side at the edge's middle; mean ΔE. The same number before and after says no seam was opened."""
    m = model["mesh"]
    P, F, UV = m["P"], m["F"], m["UV"]
    H, W = pics_colour.shape[:2]
    key = np.round(P / max(float(np.ptp(P, 0).max()), 1e-6) * 1e5).astype(np.int64)
    _, weld = np.unique(key, axis=0, return_inverse=True)
    weld = weld.ravel()
    edges = {}
    pairs = []
    for fi, f in enumerate(F):
        for a, b in ((0, 1), (1, 2), (2, 0)):
            ka = (min(weld[f[a]], weld[f[b]]), max(weld[f[a]], weld[f[b]]))
            if ka in edges:
                fj, a2, b2 = edges[ka]
                pairs.append((fi, f[a], f[b], fj, a2, b2))
            else:
                edges[ka] = (fi, f[a], f[b])
        if len(pairs) > samples * 20:
            break
    out = []
    for fi, va, vb, fj, va2, vb2 in pairs:
        ua, ub = (UV[va] + UV[vb]) / 2, (UV[va2] + UV[vb2]) / 2
        if np.abs(ua - ub).sum() * W < 2:                   # not a seam: the same place in the picture
            continue
        ca = _texel_in(pics_colour, UV, F[fi], ua)
        cb = _texel_in(pics_colour, UV, F[fj], ub)
        out.append((ca, cb))
        if len(out) >= samples:
            break
    if not out:
        return 0.0
    a = np.array([o[0] for o in out])
    b = np.array([o[1] for o in out])
    return round(float(np.sqrt(((lab(a) - lab(b)) ** 2).sum(1)).mean()), 2)


def _texel_in(img, UV, tri, at):
    H, W = img.shape[:2]
    c = UV[tri].mean(0)
    p = at + (c - at) * min(1.0, 1.5 / max(np.linalg.norm((c - at) * [W, H]), 1e-6))
    x = int(np.clip(p[0] * W, 0, W - 1))
    y = int(np.clip(p[1] * H, 0, H - 1))
    return img[y, x]


# ------------------------------------------------------------------------------------------------ writing
def write_model(model: dict, pics: dict, out: Path, licences: list[str], note: str) -> Path:
    """The model with its three new pictures; geometry and everything else copied as it was. The buffer is rebuilt so
    the old pictures don't ride along unreferenced."""
    g = model["glb"]
    j = json.loads(json.dumps(g.j))
    mat = j["materials"][0]
    pbr = mat.setdefault("pbrMetallicRoughness", {})
    new_bytes = {}
    def png(a):
        buf = io.BytesIO()
        _img(a).save(buf, "PNG", optimize=False, compress_level=6)
        return buf.getvalue()
    tex = j.setdefault("textures", [])
    images = j.setdefault("images", [])
    def put(slot_ref_parent, slot, data):
        ref = slot_ref_parent.get(slot)
        if ref is None:
            images.append({"mimeType": "image/png", "_new": len(new_bytes)})
            tex.append({"source": len(images) - 1, "sampler": 0 if j.get("samplers") else None})
            if tex[-1]["sampler"] is None:
                tex[-1].pop("sampler")
            slot_ref_parent[slot] = {"index": len(tex) - 1}
            ref = slot_ref_parent[slot]
        src = tex[ref["index"]]["source"]
        new_bytes[src] = data
    put(pbr, "baseColorTexture", png(pics["colour"]))
    put(mat, "normalTexture", png(pics["normal"]))
    # one ORM picture for both occlusion and metal-roughness, as glTF allows (red occlusion, green rough, blue metal)
    put(pbr, "metallicRoughnessTexture", png(pics["orm"]))
    mat["occlusionTexture"] = {"index": pbr["metallicRoughnessTexture"]["index"]}
    pbr["metallicFactor"] = 1.0
    pbr["roughnessFactor"] = 1.0
    mat.setdefault("normalTexture", {})["scale"] = 1.0
    # rebuild the binary: every buffer view still referenced, plus the new pictures
    Glb = _glb()
    old_bin = bytes(g.bin)
    views = j.get("bufferViews", [])
    keep_views = set()
    for a in j.get("accessors", []):
        if "bufferView" in a:
            keep_views.add(a["bufferView"])
    for i, im in enumerate(images):
        if i not in new_bytes and "bufferView" in im:
            keep_views.add(im["bufferView"])
    newb = bytearray()
    remap = {}
    new_views = []
    for vi in sorted(keep_views):
        v = dict(views[vi])
        o = int(v.get("byteOffset", 0))
        data = old_bin[o:o + int(v["byteLength"])]
        while len(newb) % 4:
            newb += b"\x00"
        v["byteOffset"] = len(newb)
        v["buffer"] = 0
        newb += data
        remap[vi] = len(new_views)
        new_views.append(v)
    for a in j.get("accessors", []):
        if "bufferView" in a:
            a["bufferView"] = remap[a["bufferView"]]
    for i, im in enumerate(images):
        if i in new_bytes:
            while len(newb) % 4:
                newb += b"\x00"
            new_views.append({"buffer": 0, "byteOffset": len(newb), "byteLength": len(new_bytes[i])})
            newb += new_bytes[i]
            images[i] = {"bufferView": len(new_views) - 1, "mimeType": "image/png"}
        elif "bufferView" in im:
            im["bufferView"] = remap[im["bufferView"]]
    j["bufferViews"] = new_views
    j["buffers"] = [{"byteLength": len(newb)}]
    extras = j.setdefault("asset", {}).setdefault("extras", {})
    extras["real_materials"] = {"licences": licences, "note": note}
    g2 = Glb(j, bytes(newb))
    return g2.save(out)


def same_geometry(a: Path, b: Path) -> dict:
    """Triangles, positions and the unwrap of two models, compared exactly."""
    Glb = _glb()
    ma, mb = Glb.load(a).mesh(), Glb.load(b).mesh()
    return {"tris_before": int(len(ma["F"])), "tris_after": int(len(mb["F"])),
            "same": bool(len(ma["F"]) == len(mb["F"]) and np.array_equal(ma["F"], mb["F"]) and np.allclose(ma["P"], mb["P"])
                         and np.allclose(ma["UV"], mb["UV"]))}


# ------------------------------------------------------------------------------------------------ the command line
def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="python -m forge.materials.realmat")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("classes"); a.add_argument("words"); a.add_argument("--kind", default="prop")
    a = sub.add_parser("measure"); a.add_argument("model")
    a = sub.add_parser("apply"); a.add_argument("model"); a.add_argument("out"); a.add_argument("--route", default="A")
    a.add_argument("--words", default=""); a.add_argument("--kind", default="prop"); a.add_argument("--choices", default="")
    args = ap.parse_args(argv)
    if args.cmd == "classes":
        print(json.dumps(classes_of(args.words, args.kind), indent=1))
    elif args.cmd == "measure":
        print(json.dumps(measure(read_model(args.model)), indent=1))
    else:
        t0 = time.time()
        mdl = read_model(args.model)
        info = classes_of(args.words, args.kind)
        ch = choices(Path(args.choices) if args.choices else None)
        res = apply(mdl, info, args.route, ch, Shelf(), args.kind)
        lic = [shelf_files(s)["licence"] for s in res["used"].values()]
        write_model(mdl, res["pics"], Path(args.out), lic, f"route {args.route}")
        print(json.dumps({"used": res["used"], "regions": res["regions"], "seconds": round(time.time() - t0, 1),
                          **compare(mdl, res["pics"], res["ras"])}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
