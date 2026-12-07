"""The rule kit (find first, make last): props built by rule on the processor, in seconds, with real materials.

Things that are neither found on the shelf nor worth a night on the graphics card are built here from a family's rule:
a crate, a pallet, a drum, a fence, a shelf, a sign, sandbags, a barrier, a rubble pile, a table, a bookshelf full of
books, ivy on a wall, a framed picture, a lettered sign, a glass case. Each family has its sizes, wear, colour and era as
settings, and a seed, so no two copies match.

    python -m forge.threed.rulekit families
    python -m forge.threed.rulekit build <family> [--param k=v ...] [--seed N] [--name x] [--out folder]
    python -m forge.threed.rulekit sheet [--out out/rulekit/_sheet.png]      every family once, side by side

Pure numpy and Pillow: no Blender, no graphics card, no Blender turn. glTF is Y-up and in metres, the floor is y = 0
and the thing is centred on x and z. Surfaces come from the Libraries shelf (Poly Haven and ambientCG, CC0; BUILD 104's
route A sets), packed into the .glb at `tex_px` (1024) as JPEG colour and PNG normal/ORM. A set that is not on the shelf
falls back to a flat colour, and the report says so.

Glass is dark-tinted and transparent, never the white-mirror glass the checks hold (metal 0, roughness 0.05).
Nothing here names a game: a family is a kind of thing.
"""
from __future__ import annotations

import io
import json
import math
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
TEX_PX = 1024
LICENCE_LINE = "the forge's rule kit (forge/threed/rulekit.py): the forge's own (MIT); its surfaces are CC0 sets from the Libraries shelf"

# ------------------------------------------------------------------------------------------------ surfaces
# key: (source, set id, tile metres, metal override or None, roughness factor, flat colour fallback rgb)
SURFACES = {
    "wood_crate":   ("polyhaven", "weathered_planks", 1.0, 0.0, 1.0, (150, 120, 85)),
    "wood_raw":     ("polyhaven", "wood_planks", 1.2, 0.0, 1.0, (170, 135, 95)),
    "wood_grey":    ("polyhaven", "wood_planks_grey", 1.2, 0.0, 1.0, (140, 135, 125)),
    "wood_dark":    ("polyhaven", "dark_wooden_planks", 1.0, 0.0, 1.0, (80, 55, 38)),
    "wood_painted": ("polyhaven", "wood_peeling_paint_weathered", 1.2, 0.0, 1.0, (210, 205, 195)),
    "plywood":      ("polyhaven", "plywood", 1.2, 0.0, 1.0, (200, 170, 125)),
    "metal_rust":   ("polyhaven", "rusty_metal_02", 1.0, None, 1.0, (120, 70, 45)),
    "metal_paint":  ("ambientcg", "PaintedMetal006", 1.0, None, 1.0, (60, 80, 110)),
    "metal_plate":  ("polyhaven", "metal_plate", 1.0, None, 1.0, (150, 150, 150)),
    "metal_galv":   ("ambientcg", "Metal032", 1.0, None, 1.0, (170, 172, 175)),
    "corrugated":   ("polyhaven", "corrugated_iron", 1.5, None, 1.0, (150, 150, 150)),
    "concrete":     ("polyhaven", "concrete_layers_02", 2.0, 0.0, 1.0, (165, 162, 155)),
    "brick":        ("polyhaven", "red_brick", 1.0, 0.0, 1.0, (140, 70, 55)),
    "canvas":       ("ambientcg", "Fabric030", 0.8, 0.0, 1.0, (160, 145, 110)),
    "leather":      ("polyhaven", "fabric_leather_01", 0.5, 0.0, 1.0, (110, 60, 40)),
    "rubber":       ("ambientcg", "Rubber004", 0.5, 0.0, 1.0, (30, 30, 30)),
}
_TEX_CACHE: dict = {}


def _set_files(source: str, sid: str) -> dict:
    """The colour, normal and ORM (or roughness) files of a shelf set, or {} when it is not on the shelf."""
    folder = ROOT / "library" / source / sid
    if not folder.is_dir():
        return {}
    files = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg")]

    def find(*keys):
        for k in keys:
            for p in files:
                n = p.name.lower()
                if k in n and "dx" not in n:
                    return p
        return None
    return {k: v for k, v in {"colour": find("_colour", "_color", "_diff", "basecolor", "albedo"),
                              "normal": find("_normal_", "normalgl", "_nor_gl", "_normal."),
                              "arm": find("_arm"), "rough": find("_roughness", "_rough")}.items() if v}


def _img(path: Path, px: int, mode: str = "RGB"):
    from PIL import Image
    key = (str(path), px, mode)
    if key not in _TEX_CACHE:
        im = Image.open(path).convert(mode)
        if max(im.size) > px:
            im = im.resize((px, px), Image.LANCZOS)
        _TEX_CACHE[key] = im
    return _TEX_CACHE[key]


def _add_image(g, img, fmt: str = "PNG") -> int:
    """An image into the .glb as a texture (JPEG for colour keeps a packed prop small); returns the texture index."""
    buf = io.BytesIO()
    if fmt == "JPEG":
        img.convert("RGB").save(buf, "JPEG", quality=88)
        mime = "image/jpeg"
    else:
        img.save(buf, "PNG", optimize=True)
        mime = "image/png"
    v = g.add_view(buf.getvalue())
    g.j.setdefault("images", []).append({"bufferView": v, "mimeType": mime})
    smp = {"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497}
    samplers = g.j.setdefault("samplers", [])
    if smp not in samplers:
        samplers.append(smp)
    g.j.setdefault("textures", []).append({"source": len(g.j["images"]) - 1, "sampler": samplers.index(smp)})
    return len(g.j["textures"]) - 1


class Mat:
    """A material request: a shelf surface with a tint, or a flat colour, or glass, or a picture."""

    def __init__(self, key: str, tint=(1.0, 1.0, 1.0), metal=None, rough=None, picture=None, glass=False, alpha_tex=None,
                 colour=None, name=None):
        self.key, self.tint, self.metal, self.rough = key, tuple(float(t) for t in tint), metal, rough
        self.picture, self.glass, self.alpha_tex, self.colour = picture, glass, alpha_tex, colour
        self.name = name or key

    def ident(self):
        return (self.key, tuple(round(t, 3) for t in self.tint), self.metal, self.rough, id(self.picture) if self.picture is not None
                else None, self.glass, id(self.alpha_tex) if self.alpha_tex is not None else None, self.colour)

    def tile(self) -> float:
        return SURFACES.get(self.key, (None, None, 1.0))[2]


def _material(g, m: Mat, px: int, used: list) -> dict:
    """The glTF material for a Mat, its pictures packed in. `used` collects the shelf sets (for the licence lines)."""
    if m.glass:
        return {"name": m.name, "pbrMetallicRoughness": {"baseColorFactor": [0.55, 0.62, 0.62, 0.22], "metallicFactor": 0.0,
                                                         "roughnessFactor": 0.05}, "alphaMode": "BLEND", "doubleSided": True}
    if m.picture is not None:
        t = _add_image(g, m.picture, "JPEG")
        return {"name": m.name, "pbrMetallicRoughness": {"baseColorTexture": {"index": t}, "metallicFactor": 0.0,
                                                         "roughnessFactor": 0.6}}
    if m.alpha_tex is not None:
        t = _add_image(g, m.alpha_tex, "PNG")
        return {"name": m.name, "pbrMetallicRoughness": {"baseColorTexture": {"index": t}, "metallicFactor": 0.0,
                                                         "roughnessFactor": 0.7},
                "alphaMode": "MASK", "alphaCutoff": 0.5, "doubleSided": True}
    if m.colour is not None:
        c = [x / 255.0 for x in m.colour]
        return {"name": m.name, "pbrMetallicRoughness": {"baseColorFactor": [*c, 1.0], "metallicFactor": float(m.metal or 0.0),
                                                         "roughnessFactor": float(m.rough if m.rough is not None else 0.7)}}
    src, sid, _tile, metal, rough, flat = SURFACES[m.key]
    files = _set_files(src, sid)
    tint = [*m.tint, 1.0]
    if not files.get("colour"):
        c = [x / 255.0 * t for x, t in zip(flat, m.tint)]
        used.append(f"{m.key}: flat colour (the shelf set {src}/{sid} is not on this shelf)")
        return {"name": m.name, "pbrMetallicRoughness": {"baseColorFactor": [*c, 1.0], "metallicFactor": float(metal or 0.0),
                                                         "roughnessFactor": 0.75}}
    used.append(f"{src}/{sid}")
    pbr = {"baseColorTexture": {"index": _add_image(g, _img(files["colour"], px), "JPEG")}, "baseColorFactor": tint,
           "roughnessFactor": float(m.rough if m.rough is not None else rough)}
    mat = {"name": m.name, "pbrMetallicRoughness": pbr}
    if files.get("arm"):
        t = _add_image(g, _img(files["arm"], px // 2), "PNG")
        pbr["metallicRoughnessTexture"] = {"index": t}
        mat["occlusionTexture"] = {"index": t}
        pbr["metallicFactor"] = 1.0 if (m.metal if m.metal is not None else metal) is None else float(
            m.metal if m.metal is not None else metal)
    else:
        pbr["metallicFactor"] = float(m.metal if m.metal is not None else (metal or 0.0))
    if files.get("normal"):
        mat["normalTexture"] = {"index": _add_image(g, _img(files["normal"], px), "PNG")}
    return mat


# ------------------------------------------------------------------------------------------------ geometry
def _rot(axis: str, deg: float) -> np.ndarray:
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    if axis == "x":
        return np.array([[1, 0, 0], [0, c, -s], [0, s, c]], float)
    if axis == "y":
        return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], float)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]], float)


class Part:
    """Triangles with their UVs and normals, local to the part; moved by .at()."""

    def __init__(self, P, F, UV, N):
        self.P, self.F, self.UV, self.N = (np.asarray(P, float), np.asarray(F, np.int64).reshape(-1, 3),
                                           np.asarray(UV, float), np.asarray(N, float))

    def at(self, t=(0, 0, 0), ry: float = 0.0, rx: float = 0.0, rz: float = 0.0) -> "Part":
        R = _rot("y", ry) @ _rot("x", rx) @ _rot("z", rz)
        return Part(self.P @ R.T + np.asarray(t, float), self.F, self.UV, self.N @ R.T)


def _quad(o, u, v, tile: float, uv0=(0.0, 0.0)):
    o, u, v = (np.asarray(x, float) for x in (o, u, v))
    P = [o, o + u, o + u + v, o + v]
    lu, lv = np.linalg.norm(u) / tile, np.linalg.norm(v) / tile
    UV = [(uv0[0], uv0[1]), (uv0[0] + lu, uv0[1]), (uv0[0] + lu, uv0[1] + lv), (uv0[0], uv0[1] + lv)]
    n = np.cross(u, v)
    n = n / (np.linalg.norm(n) or 1.0)
    return P, [(0, 1, 2), (0, 2, 3)], UV, [n] * 4


def _merge(pieces) -> Part:
    P, F, UV, N, k = [], [], [], [], 0
    for p, f, uv, n in pieces:
        P += list(p)
        F += [(a + k, b + k, c + k) for a, b, c in f]
        UV += list(uv)
        N += list(n)
        k += len(p)
    return Part(P, F, UV, N)


def box(sx: float, sy: float, sz: float, tile: float = 1.0, floor: bool = True) -> Part:
    """A box sx × sy × sz; floor=True puts its bottom at y = 0 (else centred)."""
    hx, hy, hz = sx / 2, sy / 2, sz / 2
    faces = [((hx, -hy, hz), (0, 0, -sz), (0, sy, 0)), ((-hx, -hy, -hz), (0, 0, sz), (0, sy, 0)),
             ((-hx, hy, hz), (sx, 0, 0), (0, 0, -sz)), ((-hx, -hy, -hz), (sx, 0, 0), (0, 0, sz)),
             ((-hx, -hy, hz), (sx, 0, 0), (0, sy, 0)), ((hx, -hy, -hz), (-sx, 0, 0), (0, sy, 0))]
    p = _merge([_quad(o, u, v, tile) for o, u, v in faces])
    return p.at((0, hy if floor else 0, 0))


def cylinder(r: float, h: float, seg: int = 24, tile: float = 1.0, caps: bool = True, r_top: float | None = None) -> Part:
    """An upright cylinder (a cone frustum with r_top) on the floor, axis y."""
    rt = r if r_top is None else r_top
    P, F, UV, N = [], [], [], []
    slope = (r - rt) / max(h, 1e-9)
    for i in range(seg + 1):
        a = 2 * math.pi * i / seg
        c, s = math.cos(a), math.sin(a)
        n = np.array([c, slope, s])
        n /= np.linalg.norm(n)
        P += [(r * c, 0, r * s), (rt * c, h, rt * s)]
        u = a * r / tile
        UV += [(u, 0), (u, h / tile)]
        N += [n, n]
    for i in range(seg):
        b0, t0, b1, t1 = 2 * i, 2 * i + 1, 2 * i + 2, 2 * i + 3
        F += [(b0, t0, t1), (b0, t1, b1)]
    if caps:
        for y, rr, up in ((h, rt, 1), (0.0, r, -1)):
            c0 = len(P)
            P.append((0, y, 0))
            UV.append((0.5, 0.5))
            N.append((0, up, 0))
            for i in range(seg + 1):
                a = 2 * math.pi * i / seg
                P.append((rr * math.cos(a), y, rr * math.sin(a)))
                UV.append((0.5 + 0.5 * math.cos(a) * rr / tile, 0.5 + 0.5 * math.sin(a) * rr / tile))
                N.append((0, up, 0))
            for i in range(seg):
                F.append((c0, c0 + 2 + i, c0 + 1 + i) if up > 0 else (c0, c0 + 1 + i, c0 + 2 + i))
    return Part(P, F, UV, N)


def tube(points, r: float, seg: int = 10, tile: float = 1.0) -> Part:
    """A round tube along a polyline (pipes, cables, rails)."""
    pts = np.asarray(points, float)
    P, UV, N, F = [], [], [], []
    run = 0.0
    for i, p in enumerate(pts):
        d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)])
        d /= np.linalg.norm(d) or 1.0
        ref = np.array([0, 1, 0]) if abs(d[1]) < 0.9 else np.array([1, 0, 0])
        a = np.cross(d, ref)
        a /= np.linalg.norm(a)
        b = np.cross(d, a)
        if i:
            run += float(np.linalg.norm(p - pts[i - 1]))
        for k in range(seg + 1):
            t = 2 * math.pi * k / seg
            n = math.cos(t) * a + math.sin(t) * b
            P.append(p + r * n)
            N.append(n)
            UV.append((t * r / tile, run / tile))
    for i in range(len(pts) - 1):
        for k in range(seg):
            a0 = i * (seg + 1) + k
            a1, b0, b1 = a0 + 1, a0 + seg + 1, a0 + seg + 2
            F += [(a0, b0, b1), (a0, b1, a1)]
    return Part(P, F, UV, N)


def extrude(profile, depth: float, tile: float = 1.0) -> Part:
    """A convex profile in (x, y), counter-clockwise, extruded along z (centred)."""
    pr = [np.array([x, y, 0.0]) for x, y in profile]
    hz = depth / 2
    pieces = []
    for i in range(len(pr)):
        a, b = pr[i], pr[(i + 1) % len(pr)]
        pieces.append(_quad(a + [0, 0, hz], b - a, [0, 0, -depth], tile))
    for z, sign in ((hz, 1), (-hz, -1)):
        c = np.mean(pr, axis=0)
        P = [c + [0, 0, z]] + [p + [0, 0, z] for p in pr]
        F = [(0, i + 1, (i + 1) % len(pr) + 1) if sign > 0 else (0, (i + 1) % len(pr) + 1, i + 1) for i in range(len(pr))]
        UV = [(p[0] / tile, p[1] / tile) for p in P]
        pieces.append((P, F, UV, [(0, 0, sign)] * len(P)))
    return _merge(pieces)


def pillow(lx: float, ly: float, lz: float, rng, lump: float = 0.06, seg: int = 18, tile: float = 0.6) -> Part:
    """A filled bag: a rounded box squashed flat at the bottom, a little lumpy (sandbags, sacks)."""
    P, N, UV, F = [], [], [], []
    rows, cols = seg // 2, seg
    noise = rng.normal(0, lump, (rows + 1, cols + 1))
    noise[:, -1] = noise[:, 0]
    for i in range(rows + 1):
        th = math.pi * i / rows - math.pi / 2
        for j in range(cols + 1):
            ph = 2 * math.pi * j / cols
            d = np.array([math.cos(th) * math.cos(ph), math.sin(th), math.cos(th) * math.sin(ph)])
            sq = np.sign(d) * np.abs(d) ** 0.55                      # squarer than an ellipsoid
            k = 1 + noise[i, j] * (0.4 + 0.6 * math.cos(th))
            p = sq * np.array([lx / 2, ly / 2, lz / 2]) * k
            p[1] = max(p[1], -ly / 2 * 0.86)                         # sits flat
            P.append(p)
            N.append(d)
            UV.append((ph * lx / (2 * math.pi) / tile * 2, (th + math.pi / 2) * ly / tile))
    for i in range(rows):
        for j in range(cols):
            a, b, c, d = i * (cols + 1) + j, i * (cols + 1) + j + 1, (i + 1) * (cols + 1) + j, (i + 1) * (cols + 1) + j + 1
            F += [(a, c, d), (a, d, b)]
    part = Part(P, F, UV, N)
    part.P[:, 1] += ly / 2 * 0.86
    return _smooth_normals(part)


def _smooth_normals(p: Part) -> Part:
    tri = p.P[p.F]
    fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    N = np.zeros_like(p.P)
    for k in range(3):
        np.add.at(N, p.F[:, k], fn)
    ref = p.N
    N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-12
    flip = (np.sum(N * ref, axis=1) < 0)
    N[flip] *= -1
    return Part(p.P, p.F, p.UV, N)


def fix_winding(p: Part) -> Part:
    """Every triangle wound counter-clockwise as seen from the side its normals point to (glTF's front face)."""
    tri = p.P[p.F]
    fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    vn = p.N[p.F].sum(axis=1)
    bad = np.sum(fn * vn, axis=1) < 0
    F = p.F.copy()
    F[bad] = F[bad][:, [0, 2, 1]]
    return Part(p.P, F, p.UV, p.N)


# ------------------------------------------------------------------------------------------------ procedural pictures
def _cardboard(rng, px: int = 512):
    from PIL import Image
    base = np.array([176, 136, 92], float) * rng.uniform(0.9, 1.08)
    n = rng.normal(0, 6, (px, px, 1))
    flutes = (np.sin(np.arange(px) / px * 2 * math.pi * 48) * 3)[None, :, None]
    img = np.clip(base + n + flutes, 0, 255).astype(np.uint8)
    return Image.fromarray(img)


def _stripes(colours=((235, 190, 30), (25, 25, 25)), px: int = 512, bands: int = 6):
    from PIL import Image
    y, x = np.mgrid[0:px, 0:px]
    k = ((x + y) // (px // bands)) % 2
    a = np.array(colours[0], np.uint8)
    b = np.array(colours[1], np.uint8)
    return Image.fromarray(np.where(k[..., None] == 0, a, b).astype(np.uint8))


def _leaf_card(rng, px: int = 256, green=(58, 96, 40)):
    """A clump of ivy leaves on a transparent card (three- to five-lobed, two greens)."""
    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for _ in range(int(rng.integers(5, 9))):
        cx, cy = rng.uniform(0.2, 0.8) * px, rng.uniform(0.2, 0.8) * px
        s = rng.uniform(0.12, 0.22) * px
        tone = np.clip(np.array(green) * rng.uniform(0.75, 1.25), 0, 255).astype(int)
        for k in range(5):
            a = -math.pi / 2 + (k - 2) * 0.62
            px_, py_ = cx + math.cos(a) * s * 0.55, cy + math.sin(a) * s * 0.55
            d.ellipse([px_ - s * 0.42, py_ - s * 0.42, px_ + s * 0.42, py_ + s * 0.42], fill=(*tone, 255))
        d.line([cx, cy, cx, cy + s * 0.9], fill=(70, 60, 40, 255), width=max(1, px // 128))
    return im


def _font(n: int, name: str | None = None):
    from PIL import ImageFont
    for f in ([name] if name else []) + ["DejaVuSans-Bold.ttf", "arialbd.ttf", "Arial Bold.ttf", "DejaVuSans.ttf", "arial.ttf"]:
        try:
            return ImageFont.truetype(f, n)
        except (OSError, TypeError):
            continue
    return ImageFont.load_default()


def letter_board(words: str, w_m: float, h_m: float, ground=(232, 228, 214), ink=(30, 30, 32), font: str | None = None,
                 px_per_m: int = 512, wear: float = 0.2, rng=None):
    """A board's face with the words lettered on it, centred, as large as fits (the game's words; the picture model never
    letters anything)."""
    from PIL import Image, ImageDraw
    rng = rng or np.random.default_rng(1)
    ground, ink = tuple(int(c) for c in ground), tuple(int(c) for c in ink)
    W, H = max(64, int(w_m * px_per_m)), max(32, int(h_m * px_per_m))
    im = Image.new("RGB", (W, H), ground)
    d = ImageDraw.Draw(im)
    lines = [ln for ln in str(words or "").split("\n") if ln.strip()] or [""]
    size = H
    while size > 8:
        f = _font(size, font)
        bbs = [d.textbbox((0, 0), ln, font=f) for ln in lines]
        tw = max(b[2] - b[0] for b in bbs)
        th = sum(b[3] - b[1] for b in bbs) + size * 0.25 * (len(lines) - 1)
        if tw <= W * 0.86 and th <= H * 0.78:
            break
        size = int(size * 0.92)
    y = (H - th) / 2
    for ln, b in zip(lines, bbs):
        d.text(((W - (b[2] - b[0])) / 2 - b[0], y - b[1]), ln, font=f, fill=ink)
        y += (b[3] - b[1]) + size * 0.25
    if wear > 0:
        a = np.asarray(im, float)
        n = rng.normal(0, 10 * wear, a.shape[:2])[..., None]
        a = np.clip(a + n, 0, 255)
        im = Image.fromarray(a.astype(np.uint8))
    return im


# ------------------------------------------------------------------------------------------------ the builder
class Build:
    def __init__(self, seed: int = 1):
        self.rng = np.random.default_rng(seed)
        self.parts: list[tuple[Mat, Part]] = []
        self.notes: list[str] = []

    def add(self, m: Mat, part: Part):
        self.parts.append((m, part))
        return self

    def save(self, path: Path, px: int = TEX_PX) -> dict:
        from .meshio import Glb
        g = Glb.new(generator="RPG_Forge rule kit")
        groups: dict = {}
        for m, p in self.parts:
            groups.setdefault(m.ident(), (m, []))[1].append(p)
        used: list[str] = []
        tris = 0
        for i, (m, ps) in enumerate(groups.values()):
            pieces = [(p.P, [tuple(f) for f in p.F], p.UV, p.N) for p in ps]
            part = fix_winding(_merge(pieces))
            tris += len(part.F)
            g.add_mesh_node(part.P, part.F, part.UV, _material(g, m, px, used), f"{m.name}_{i}", normals=part.N)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        g.save(path)
        lo, hi = Glb.load(path).bounds()
        return {"triangles": int(tris), "surfaces": sorted(set(used)),
                "size_m": {"width": round(float(hi[0] - lo[0]), 3), "height": round(float(hi[1] - lo[1]), 3),
                           "depth": round(float(hi[2] - lo[2]), 3)}}


def _j(rng, x: float, k: float = 0.05) -> float:
    """x, jittered by up to k either way (so no two copies match)."""
    return float(x) * (1 + rng.uniform(-k, k))


def _wear_tint(rng, wear: float, base=(1.0, 1.0, 1.0)):
    d = 1.0 - 0.25 * wear + rng.uniform(-0.04, 0.04)
    return tuple(max(0.2, b * d) for b in base)


# ------------------------------------------------------------------------------------------------ the families
def crate(b: Build, width=0.8, height=0.6, depth=0.6, wear=0.4, slats=4, lid=True, colour=None, **_):
    r = b.rng
    W, H, D = _j(r, width), _j(r, height), _j(r, depth)
    m = Mat("wood_crate", tint=colour or _wear_tint(r, wear))
    post = 0.045
    for sx in (-1, 1):
        for sz in (-1, 1):
            b.add(m, box(post, H, post).at((sx * (W / 2 - post / 2), 0, sz * (D / 2 - post / 2))))
    gap = 0.012 + 0.02 * wear
    sh = (H - gap * (slats - 1)) / slats
    for k in range(slats):
        y = k * (sh + gap)
        for sz in (-1, 1):
            b.add(m, box(W, sh, 0.018).at((0, y, sz * (D / 2 - 0.009)), ry=r.uniform(-0.3, 0.3) * wear))
        for sx in (-1, 1):
            b.add(m, box(0.018, sh, D - 0.036).at((sx * (W / 2 - 0.009), y, 0)))
    b.add(m, box(W - 0.036, 0.018, D - 0.036).at((0, 0.0, 0)))
    if lid:
        n = max(3, int(W / 0.14))
        bw = (W - 0.01 * (n - 1)) / n
        for k in range(n):
            if wear > 0.7 and r.random() < 0.25:
                continue
            x = -W / 2 + bw / 2 + k * (bw + 0.01)
            b.add(m, box(bw, 0.018, D).at((x, H, 0), rz=r.uniform(-1, 1) * wear))
    b.notes.append(f"crate {W:.2f} × {H:.2f} × {D:.2f} m, {slats} slats a side")


def pallet(b: Build, width=1.2, depth=1.0, wear=0.4, broken=None, **_):
    r = b.rng
    W, D = _j(r, width, 0.01), _j(r, depth, 0.01)
    m = Mat("wood_raw", tint=_wear_tint(r, wear, (0.95, 0.9, 0.85)))
    bh = 0.078
    for x in (-W / 2 + 0.05, 0, W / 2 - 0.05):
        for z in (-D / 2 + 0.05, 0, D / 2 - 0.05):
            b.add(m, box(0.1, bh, 0.1).at((x, 0.022, z)))
        b.add(m, box(0.1, 0.022, D).at((x, 0, 0)))
    n = 7
    bw = 0.1
    step = (W - bw) / (n - 1)
    gone = set()
    if broken or (broken is None and wear > 0.55):
        gone.add(int(r.integers(1, n - 1)))
    for k in range(n):
        x = -W / 2 + bw / 2 + k * step
        if k in gone:
            b.add(m, box(bw, 0.022, D * 0.45).at((x, 0.1, -D * 0.27), rz=4))
            continue
        b.add(m, box(bw, 0.022, D).at((x, 0.1, 0), ry=r.uniform(-0.6, 0.6) * wear))
    for z in (-D / 2 + 0.05, 0, D / 2 - 0.05):
        b.add(m, box(W, 0.022, 0.1).at((0, 0.1 - 0.022, z)))
    b.notes.append(f"pallet {W:.2f} × {D:.2f} m" + (", one deck board broken" if gone else ""))


def cardboard(b: Build, width=0.5, height=0.35, depth=0.4, wear=0.3, stack=1, **_):
    r = b.rng
    y = 0.0
    for s in range(int(stack)):
        W, H, D = _j(r, width, 0.12), _j(r, height, 0.12), _j(r, depth, 0.12)
        m = Mat(f"card_{s}", picture=_cardboard(r))
        p = box(W, H, D, tile=0.5).at((r.uniform(-0.03, 0.03), y, r.uniform(-0.03, 0.03)), ry=r.uniform(-8, 8))
        b.add(m, p)
        tape = Mat("tape", colour=(200, 175, 120), rough=0.35)
        b.add(tape, box(0.05, 0.003, D + 0.004).at((p.P[:, 0].mean(), y + H, p.P[:, 2].mean())))
        y += H
    b.notes.append(f"{int(stack)} cardboard box(es)")


def barrel(b: Build, height=0.88, diameter=0.58, wear=0.6, colour=(0.35, 0.45, 0.6), kind="steel", **_):
    r = b.rng
    H, R = _j(r, height, 0.02), _j(r, diameter, 0.02) / 2
    if kind == "wood":
        m = Mat("wood_dark", tint=_wear_tint(r, wear))
        b.add(m, cylinder(R * 0.92, H, 28, tile=0.8))
        hoop = Mat("metal_rust")
        for y in (0.08, 0.3, 0.7, 0.92):
            b.add(hoop, cylinder(R * (0.95 + 0.04 * math.sin(math.pi * y)), 0.035, 28, caps=False).at((0, H * y, 0)))
    else:
        m = Mat("metal_rust") if wear > 0.5 else Mat("metal_paint", tint=colour)
        b.add(m, cylinder(R, H, 32, tile=0.9))
        for y in (0.33, 0.66):
            b.add(m, cylinder(R * 1.025, 0.025, 32, caps=False).at((0, H * y, 0)))
        b.add(m, cylinder(R * 1.01, 0.02, 32, caps=False).at((0, H - 0.02, 0)))
        b.add(Mat("metal_plate"), cylinder(0.03, 0.015, 12).at((R * 0.55, H, 0)))
    b.notes.append(f"{kind} drum {H:.2f} m tall, {2 * R:.2f} m across")


def fence(b: Build, length=3.0, height=1.2, kind="picket", posts=None, wear=0.3, colour=None, **_):
    r = b.rng
    L = float(length)
    n_posts = int(posts or max(2, round(L / 2.4) + 1))
    xs = np.linspace(-L / 2, L / 2, n_posts)
    if kind == "chainlink":
        from .panels import chainlink_texture, cutout
        mpost = Mat("metal_galv")
        for x in xs:
            b.add(mpost, cylinder(0.03, height + 0.05, 12).at((x, 0, 0)))
        b.add(mpost, tube([(-L / 2, height, 0), (L / 2, height, 0)], 0.02))
        mesh = Mat("chainlink", alpha_tex=cutout(chainlink_texture()).convert("RGBA"))
        P, F, UV, N = _quad((-L / 2, 0.03, 0), (L, 0, 0), (0, height - 0.03, 0), 0.5)
        b.add(mesh, Part(P, F, UV, N))
        b.notes.append(f"chain-link fence {L:.1f} m, {n_posts} posts")
        return
    m = Mat("wood_painted" if kind == "picket" else "wood_grey", tint=colour or _wear_tint(r, wear))
    for x in xs:
        b.add(m, box(0.09, height + 0.08, 0.09).at((x, 0, 0), rz=r.uniform(-2, 2) * wear))
    rails = (0.25, height - 0.2) if kind == "picket" else (0.3, 0.65, height - 0.1)
    for y in rails:
        b.add(m, box(L, 0.07 if kind == "picket" else 0.12, 0.035).at((0, y, 0.06)))
    if kind == "picket":
        step = 0.13
        for k in range(int(L / step)):
            if wear > 0.6 and r.random() < 0.08:
                continue
            x = -L / 2 + step / 2 + k * step
            ph = height * r.uniform(0.97, 1.0)
            b.add(m, box(0.075, ph, 0.02).at((x, 0.05, 0.09), rz=r.uniform(-1.5, 1.5) * wear))
            b.add(m, extrude([(-0.0375, 0), (0.0375, 0), (0, 0.06)], 0.02).at((x, ph + 0.05, 0.09)))
    b.notes.append(f"{kind} fence {L:.1f} m × {height:.2f} m, {n_posts} posts")


def gate(b: Build, width=1.2, height=1.2, wear=0.3, **_):
    r = b.rng
    m = Mat("wood_grey", tint=_wear_tint(r, wear))
    for x in (-width / 2, width / 2):
        b.add(m, box(0.1, height + 0.15, 0.1).at((x + (0.06 if x < 0 else -0.06), 0, 0)))
    for y in (0.2, height - 0.1):
        b.add(m, box(width - 0.2, 0.1, 0.04).at((0, y, 0.05)))
    ang = math.degrees(math.atan2(height - 0.3, width - 0.2))
    b.add(m, box(math.hypot(width - 0.2, height - 0.3) - 0.1, 0.09, 0.04, floor=False).at((0, (0.25 + height - 0.05) / 2, 0.06),
                                                                                       rz=ang))
    for k in range(5):
        b.add(m, box(0.08, height - 0.25, 0.025).at((-width / 2 + 0.2 + k * (width - 0.4) / 4, 0.12, 0.03)))
    b.notes.append(f"gate {width:.1f} × {height:.1f} m")


def railing(b: Build, length=3.0, height=1.0, wear=0.2, **_):
    m = Mat("metal_paint", tint=(0.15, 0.15, 0.15))
    xs = np.linspace(-length / 2, length / 2, max(2, int(length / 1.2) + 1))
    for x in xs:
        b.add(m, cylinder(0.022, height, 10).at((x, 0, 0)))
    for y in (height, height * 0.5):
        b.add(m, tube([(-length / 2, y, 0), (length / 2, y, 0)], 0.022))
    b.notes.append(f"railing {length:.1f} m")


def shelving(b: Build, width=1.2, height=1.8, depth=0.45, levels=5, kind="steel", wear=0.3, **_):
    r = b.rng
    m = Mat("metal_paint", tint=(0.5, 0.52, 0.55)) if kind == "steel" else Mat("wood_raw", tint=_wear_tint(r, wear))
    t = 0.035
    for sx in (-1, 1):
        for sz in (-1, 1):
            b.add(m, box(t, height, t).at((sx * (width / 2 - t / 2), 0, sz * (depth / 2 - t / 2))))
    for k in range(int(levels)):
        y = 0.1 + k * (height - 0.14) / max(1, levels - 1)
        b.add(m, box(width, 0.025, depth).at((0, y, 0)))
    b.notes.append(f"{kind} shelving {width:.1f} × {height:.1f} m, {levels} shelves")


def workbench(b: Build, width=1.8, height=0.9, depth=0.7, wear=0.5, **_):
    r = b.rng
    top = Mat("wood_dark", tint=_wear_tint(r, wear))
    legm = Mat("metal_paint", tint=(0.25, 0.28, 0.3)) if r.random() < 0.5 else top
    b.add(top, box(width, 0.06, depth).at((0, height - 0.06, 0)))
    for sx in (-1, 1):
        for sz in (-1, 1):
            b.add(legm, box(0.07, height - 0.06, 0.07).at((sx * (width / 2 - 0.08), 0, sz * (depth / 2 - 0.08))))
    b.add(top, box(width - 0.12, 0.025, depth - 0.12).at((0, 0.18, 0)))
    b.add(Mat("plywood"), box(width, 0.6, 0.02).at((0, height, -depth / 2 + 0.01)))
    b.notes.append(f"workbench {width:.1f} m with a back board")


def sign(b: Build, width=1.2, height=0.6, post_height=1.5, kind="post", words="", ground=(232, 228, 214),
         ink=(30, 30, 32), font=None, wear=0.2, **_):
    """A sign: a board on posts (kind post), on its own (wall) or an A-frame. With `words`, the forge letters it (the
    picture model never letters anything); without, it is blank for the game to letter."""
    r = b.rng
    face = letter_board(words, width, height, ground, ink, font, wear=wear, rng=r)
    front = Mat(f"sign_face_{abs(hash(words)) % 9999}", picture=face)
    edge = Mat("wood_painted", tint=tuple(c / 255 for c in ground))
    th = 0.025
    if kind == "aframe":
        for s in (1, -1):
            ang = 12 * s
            P, F, UV, N = _quad((-width / 2, 0, th), (width, 0, 0), (0, height, 0), 1.0)
            UV = [(0, 1), (1, 1), (1, 0), (0, 0)]
            b.add(front, Part(P, F, UV, N).at((0, 0, 0.0), rx=-ang))
            b.add(edge, box(width, height, th, floor=True).at((0, 0, -th / 2), rx=-ang))
        b.notes.append(f"A-frame sign {width:.2f} × {height:.2f} m" + (f": {words!r}" if words else ", blank"))
        return
    y0 = post_height if kind == "post" else 0.0
    b.add(edge, box(width, height, th).at((0, y0, 0)))
    P, F, UV, N = _quad((-width / 2, y0, th / 2 + 0.001), (width, 0, 0), (0, height, 0), 1.0)
    UV = [(0, 1), (1, 1), (1, 0), (0, 0)]
    b.add(front, Part(P, F, UV, N))
    if kind == "post":
        pm = Mat("wood_grey", tint=_wear_tint(r, wear))
        for x in ((-width / 2 + 0.12, width / 2 - 0.12) if width > 0.8 else (0,)):
            b.add(pm, box(0.09, y0 + height * 0.9, 0.09).at((x, 0, -0.06)))
    b.notes.append(f"{kind} sign {width:.2f} × {height:.2f} m" + (f", lettered: {words!r}" if words else ", blank (the game letters it)"))


def pipes(b: Build, path=((0, 0.3, -1.5), (0, 0.3, 1.5)), diameter=0.1, runs=1, wear=0.5, **_):
    m = Mat("metal_rust") if wear > 0.5 else Mat("metal_galv")
    pts = np.asarray(path, float)
    for k in range(int(runs)):
        off = np.array([0, k * diameter * 1.6, 0])
        b.add(m, tube(pts + off, diameter / 2, 14))
        for p in pts[1:-1]:
            b.add(m, tube([p + off - [0, diameter * 0.7, 0], p + off + [0, diameter * 0.7, 0]], diameter * 0.62, 14))
    b.notes.append(f"{runs} pipe run(s), {diameter * 100:.0f} cm")


def cables(b: Build, span=8.0, height=6.0, sag=0.6, wires=3, posts=True, **_):
    r = b.rng
    pm = Mat("wood_grey")
    if posts:
        for x in (-span / 2, span / 2):
            b.add(pm, cylinder(0.13, height + 0.3, 14, r_top=0.11).at((x, 0, 0)))
            b.add(pm, box(1.2, 0.1, 0.1).at((x, height - 0.25, 0)))
    m = Mat("rubber")
    for k in range(int(wires)):
        z = 0.0
        x0 = -0.5 + k * (1.0 / max(1, wires - 1)) if wires > 1 else 0.0
        s = sag * r.uniform(0.85, 1.15)
        pts = [(-span / 2 + t * span, height - 0.15 - s * (1 - (2 * t - 1) ** 2), z + x0) for t in np.linspace(0, 1, 24)]
        b.add(m, tube(pts, 0.008, 6))
    b.notes.append(f"{wires} cable(s) across {span:.0f} m, sag {sag:.2f} m")


def sandbags(b: Build, length=2.4, courses=4, layout="line", radius=1.6, wear=0.4, colour=(0.92, 0.86, 0.68), **_):
    r = b.rng
    m = Mat("canvas", tint=colour)
    bl, bh, bd = 0.6, 0.15, 0.32
    count = 0
    for c in range(int(courses)):
        y = c * bh * 0.82
        if layout == "horseshoe":
            arc = math.pi * 1.25
            n = max(3, int(radius * arc / (bl * 0.95)))
            for k in range(n):
                a = -arc / 2 + (k + (0.5 if c % 2 else 0)) * arc / n
                if a > arc / 2:
                    continue
                p = pillow(_j(r, bl, 0.06), _j(r, bh, 0.1), _j(r, bd, 0.06), r)
                b.add(m, p.at((radius * math.sin(a), y, -radius * math.cos(a)), ry=-math.degrees(a) + r.uniform(-4, 4)))
                count += 1
        else:
            n = max(1, int(length / bl))
            for k in range(n - (c % 2)):
                x = -length / 2 + bl / 2 + k * bl + (bl / 2 if c % 2 else 0)
                p = pillow(_j(r, bl, 0.06), _j(r, bh, 0.1), _j(r, bd, 0.06), r)
                b.add(m, p.at((x, y, r.uniform(-0.02, 0.02)), ry=r.uniform(-5, 5)))
                count += 1
    b.notes.append(f"{count} sandbags, {courses} courses, {layout}")


def jersey_barrier(b: Build, length=3.0, wear=0.4, **_):
    r = b.rng
    m = Mat("concrete", tint=_wear_tint(r, wear))
    prof = [(-0.305, 0), (0.305, 0), (0.305, 0.08), (0.23, 0.33), (0.09, 0.81), (-0.09, 0.81), (-0.23, 0.33), (-0.305, 0.08)]
    b.add(m, extrude(prof, length, tile=2.0).at((0, 0, 0), ry=90))
    b.notes.append(f"jersey barrier {length:.1f} m, 0.81 m tall")


def roadblock(b: Build, width=1.8, height=1.0, **_):
    legm = Mat("wood_grey")
    bar = Mat("stripes", picture=_stripes())
    for x in (-width / 2 + 0.1, width / 2 - 0.1):
        for s in (1, -1):
            b.add(legm, box(0.06, height * 1.05, 0.06).at((x, 0, s * 0.18), rx=s * 12))
    for y in (height * 0.95, height * 0.55):
        b.add(bar, box(width, 0.2, 0.03, tile=0.4).at((0, y - 0.1, 0.0)))
    b.notes.append(f"sawhorse roadblock {width:.1f} m, striped bars")


def rubble(b: Build, radius=1.2, height=0.6, chunks=40, kind="concrete", **_):
    """A heap: a low mound of crushed stuff with broken pieces lying in its surface (and rebar, for concrete)."""
    r = b.rng
    m = Mat("brick") if kind == "brick" else Mat("concrete", tint=(1.0, 1.0, 1.0))
    dust = Mat("concrete", tint=(0.8, 0.78, 0.75)) if kind != "brick" else Mat("brick", tint=(0.7, 0.62, 0.6))
    rebar = Mat("metal_rust")
    b.add(dust, cylinder(radius, height * 0.75, 20, tile=1.0, r_top=radius * 0.18))

    def surface(rad):
        return height * 0.75 * max(0.0, 1 - rad / radius * 0.82) / 0.82 * 0.82
    for k in range(int(chunks)):
        rad = radius * math.sqrt(r.random()) * 0.95
        a = r.uniform(0, 2 * math.pi)
        if kind == "brick":
            s = (0.215, 0.065, 0.102)
        else:
            s = tuple(r.uniform(0.12, 0.45) * np.array([1.0, 0.4, 0.8]))
        y = max(0.0, surface(rad) - s[1] * r.uniform(0.3, 0.8))
        b.add(m, box(*s, tile=1.0).at((rad * math.cos(a), y, rad * math.sin(a)), ry=r.uniform(0, 360), rx=r.uniform(-25, 25),
                                      rz=r.uniform(-25, 25)))
    if kind != "brick":
        for k in range(int(chunks / 10)):
            a = r.uniform(0, 2 * math.pi)
            rad = radius * r.uniform(0.1, 0.6)
            p0 = np.array([math.cos(a) * rad, surface(rad) * 0.8, math.sin(a) * rad])
            d = r.normal(0, 1, 3)
            d[1] = abs(d[1]) + 0.5
            d /= np.linalg.norm(d)
            pts = [p0 + d * t + np.array([0, -0.05 * t * t, 0]) for t in np.linspace(0, r.uniform(0.25, 0.6), 6)]
            b.add(rebar, tube(pts, 0.008, 6))
    b.notes.append(f"{kind} rubble heap, {2 * radius:.1f} m across, {height:.1f} m high, {chunks} pieces on it")


def table(b: Build, width=1.2, depth=0.75, height=0.75, wear=0.3, surface="wood_dark", **_):
    r = b.rng
    m = Mat(surface, tint=_wear_tint(r, wear))
    b.add(m, box(width, 0.04, depth).at((0, height - 0.04, 0)))
    for sx in (-1, 1):
        for sz in (-1, 1):
            b.add(m, box(0.055, height - 0.04, 0.055).at((sx * (width / 2 - 0.06), 0, sz * (depth / 2 - 0.06))))
    for sz in (-1, 1):
        b.add(m, box(width - 0.12, 0.08, 0.02).at((0, height - 0.12, sz * (depth / 2 - 0.06))))
    b.notes.append(f"table {width:.2f} × {depth:.2f} m")


def chair(b: Build, seat=0.45, wear=0.3, surface="wood_dark", **_):
    r = b.rng
    m = Mat(surface, tint=_wear_tint(r, wear))
    s = 0.42
    b.add(m, box(s, 0.035, s).at((0, seat - 0.035, 0)))
    for sx in (-1, 1):
        for sz in (-1, 1):
            h = seat - 0.035 + (0.45 if sz < 0 else 0)
            b.add(m, box(0.035, h, 0.035).at((sx * (s / 2 - 0.02), 0, sz * (s / 2 - 0.02))))
    for y in (seat + 0.15, seat + 0.38):
        b.add(m, box(s, 0.06, 0.02).at((0, y, -s / 2 + 0.02)))
    b.notes.append("chair")


def bench(b: Build, length=1.8, seat=0.45, back=True, wear=0.4, kind="wood", **_):
    r = b.rng
    m = Mat("wood_grey", tint=_wear_tint(r, wear))
    frame = Mat("metal_paint", tint=(0.12, 0.12, 0.12)) if kind == "park" else m
    for k in range(3):
        b.add(m, box(length, 0.03, 0.11).at((0, seat - 0.03, -0.14 + k * 0.13)))
    for x in (-length / 2 + 0.15, length / 2 - 0.15):
        b.add(frame, box(0.05, seat - 0.03, 0.4).at((x, 0, 0)))
        if back:
            b.add(frame, box(0.05, 0.45, 0.05).at((x, seat, -0.2), rx=-10))
    if back:
        for y in (seat + 0.18, seat + 0.36):
            b.add(m, box(length, 0.09, 0.025).at((0, y, -0.22 - (y - seat) * 0.15), rx=-10))
    b.notes.append(f"{kind} bench {length:.1f} m")


BOOK_TINTS = [(0.55, 0.12, 0.1), (0.1, 0.2, 0.45), (0.12, 0.35, 0.18), (0.6, 0.45, 0.2), (0.3, 0.22, 0.15),
              (0.75, 0.7, 0.6), (0.15, 0.15, 0.15), (0.45, 0.1, 0.25)]


def bookshelf(b: Build, width=0.9, height=1.9, depth=0.32, shelves=5, fill=0.85, wear=0.3, **_):
    r = b.rng
    m = Mat("wood_dark", tint=_wear_tint(r, wear))
    t = 0.02
    for x in (-width / 2 + t / 2, width / 2 - t / 2):
        b.add(m, box(t, height, depth).at((x, 0, 0)))
    b.add(m, box(width, height, 0.01).at((0, 0, -depth / 2 + 0.005)))
    ys = [0.06 + k * (height - 0.08) / shelves for k in range(shelves + 1)]
    for y in ys:
        b.add(m, box(width - 2 * t, t, depth).at((0, y - t, 0)))
    books = 0
    tints = [Mat("leather", tint=c) for c in BOOK_TINTS]
    pages = Mat("pages", colour=(232, 226, 205), rough=0.9)
    for y0, y1 in zip(ys[:-1], ys[1:]):
        x = -width / 2 + t + 0.005
        gap = y1 - y0 - t
        end = -width / 2 + t + (width - 2 * t) * fill
        while x < end:
            bw = r.uniform(0.018, 0.05)
            bh = min(gap - 0.01, r.uniform(0.17, 0.3))
            bd = min(depth - 0.03, r.uniform(0.13, 0.24))
            lean = r.uniform(-8, 0) if r.random() < 0.06 else 0.0
            tm = tints[int(r.integers(len(tints)))]
            b.add(tm, box(bw, bh, bd, tile=0.4).at((x + bw / 2, y0, depth / 2 - bd / 2 - 0.005), rz=lean))
            b.add(pages, box(bw * 0.9, bh * 0.96, 0.002).at((x + bw / 2, y0 + bh * 0.02, depth / 2 - bd - 0.006), rz=lean))
            x += bw + r.uniform(0, 0.003)
            books += 1
    b.notes.append(f"bookshelf {width:.2f} × {height:.2f} m, {books} books")


def ivy(b: Build, width=3.0, height=2.5, cover=0.6, wall=False, **_):
    """Ivy on a wall: leaf cards over a plane at z = 0 (stand it against a wall). wall=True adds a brick wall behind."""
    r = b.rng
    cards = [Mat(f"ivy_{k}", alpha_tex=_leaf_card(r)) for k in range(3)]
    if wall:
        b.add(Mat("brick"), box(width, height, 0.2).at((0, 0, -0.11)))
    n = int(width * height * cover * 34)
    for k in range(n):
        x = r.uniform(-width / 2, width / 2)
        y = height * (1 - r.random() ** 1.6) * (0.55 + 0.45 * (1 - abs(x) / (width / 2)))
        s = r.uniform(0.18, 0.32)
        P, F, UV, N = _quad((-s / 2, -s / 2, 0), (s, 0, 0), (0, s, 0), s)
        UV = [(0, 1), (1, 1), (1, 0), (0, 0)]
        y = max(y, s * 0.75)                                   # a leaf turned on its stem never dips into the ground
        b.add(cards[k % 3], Part(P, F, UV, N).at((x, y, 0.01 + r.uniform(0, 0.05)), rx=r.uniform(-25, 25), rz=r.uniform(0, 360)))
    b.notes.append(f"ivy {width:.1f} × {height:.1f} m, {n} leaf clumps" + (" on a brick wall" if wall else ""))


# --- the three families of BUILD 113 ---------------------------------------------------------------------------
def panel(b: Build, width=0.6, height=0.9, picture=None, frame=0.04, thickness=0.02, frame_surface="wood_dark", wear=0.2,
          **_):
    """A flat thing carrying its picture: a poster, a framed picture, a television's face. `picture` = a path; without one
    the face is plain (the picture goes in later)."""
    from PIL import Image
    r = b.rng
    if picture and Path(picture).exists():
        img = Image.open(picture).convert("RGB")
        fill = f"carries {Path(picture).name}"
    else:
        img = Image.new("RGB", (256, 384), (210, 205, 195))
        fill = "plain face (no picture given yet)"
    face = Mat(f"panel_face_{abs(hash(str(picture))) % 9999}", picture=img)
    back = Mat("plywood")
    W, H = float(width), float(height)
    b.add(back, box(W, H, thickness).at((0, 0, -thickness / 2)))
    P, F, UV, N = _quad((-W / 2 + frame, frame, 0.001), (W - 2 * frame, 0, 0), (0, H - 2 * frame, 0), 1.0)
    b.add(face, Part(P, F, [(0, 1), (1, 1), (1, 0), (0, 0)], N))
    if frame > 0:
        fm = Mat(frame_surface, tint=_wear_tint(r, wear))
        fd = thickness + 0.015
        b.add(fm, box(W, frame, fd).at((0, 0, -thickness / 2 + 0.0075)))
        b.add(fm, box(W, frame, fd).at((0, H - frame, -thickness / 2 + 0.0075)))
        b.add(fm, box(frame, H - 2 * frame, fd).at((-W / 2 + frame / 2, frame, -thickness / 2 + 0.0075)))
        b.add(fm, box(frame, H - 2 * frame, fd).at((W / 2 - frame / 2, frame, -thickness / 2 + 0.0075)))
    b.notes.append(f"panel {W:.2f} × {H:.2f} m, {fill}")


def lettered_sign(b: Build, words="", **kw):
    """BUILD 113's blank sign the forge letters: a sign whose words come from text (the town's words), never baked."""
    if not words:
        b.notes.append("no words given: left blank for the game to letter")
    sign(b, words=words, **kw)


def glass_case(b: Build, width=1.2, height=1.0, depth=0.55, kind="counter", shelves=1, contents=None,
               frame_surface="metal_plate", wear=0.2, **_):
    """A glass case: a counter case (glass box on a cabinet), a wall case (tall, glass front) or a tower. Real-looking
    glass (dark tint, transparent, never the white mirror). `contents` = pictures (paths) stood on the shelves as cards."""
    from PIL import Image
    r = b.rng
    fm = Mat(frame_surface, tint=_wear_tint(r, wear))
    glass = Mat("glass", glass=True)
    W, D = float(width), float(depth)
    base_h = 0.45 if kind == "counter" else 0.1
    H = float(height)
    b.add(Mat("wood_dark", tint=_wear_tint(r, wear)), box(W, base_h, D).at((0, 0, 0)))
    gy0, gh = base_h, H - base_h
    t = 0.02
    for sx in (-1, 1):
        for sz in (-1, 1):
            b.add(fm, box(t, gh, t).at((sx * (W / 2 - t / 2), gy0, sz * (D / 2 - t / 2))))
    for y in (gy0, H - t):
        b.add(fm, box(W, t, t).at((0, y, D / 2 - t / 2)))
        b.add(fm, box(W, t, t).at((0, y, -D / 2 + t / 2)))
    panes = [((-W / 2, gy0, D / 2), (W, 0, 0), (0, gh, 0)), ((W / 2, gy0, -D / 2), (-W, 0, 0), (0, gh, 0)),
             ((-W / 2, gy0, -D / 2), (0, 0, D), (0, gh, 0)), ((W / 2, gy0, D / 2), (0, 0, -D), (0, gh, 0)),
             ((-W / 2, H, D / 2), (W, 0, 0), (0, 0, -D))]
    if kind == "wall":
        panes = panes[:1] + panes[2:4] + panes[4:]
        b.add(Mat("wood_dark"), box(W, gh, 0.02).at((0, gy0, -D / 2 + 0.01)))
    for o, u, v in panes:
        P, F, UV, N = _quad(o, u, v, 1.0)
        b.add(glass, Part(P, F, UV, N))
    levels = [gy0 + gh * (k + 1) / (shelves + 1) for k in range(int(shelves))]
    for y in levels:
        b.add(glass, box(W - 2 * t, 0.008, D - 2 * t).at((0, y, 0)))
    cards = 0
    for k, pic in enumerate(contents or []):
        if not Path(str(pic)).exists():
            continue
        img = Image.open(pic).convert("RGBA")
        cm = Mat(f"case_item_{k}", alpha_tex=img)
        y = ([gy0 + 0.01] + levels)[k % (len(levels) + 1)]
        ch = min(0.25, (gh / (len(levels) + 1)) * 0.8)
        cw = ch * img.width / max(1, img.height)
        x = -W / 2 + 0.1 + ((k * 0.27) % max(0.1, W - 0.2))
        P, F, UV, N = _quad((x, y, 0), (cw, 0, 0), (0, ch, 0), 1.0)
        b.add(cm, Part(P, F, [(0, 1), (1, 1), (1, 0), (0, 0)], N))
        cards += 1
    b.notes.append(f"{kind} glass case {W:.2f} × {H:.2f} × {D:.2f} m, {len(levels)} glass shelves"
                   + (f", {cards} pictures inside" if cards else ", empty (contents go in as shelf models or pictures)"))


# ------------------------------------------------------------------------------------------------ BUILD 137: plain boxes by rule
# Simple boxes that image-to-3D could not fit in memory even on the hybrid lane: a chest freezer, an ice-cream chest, a
# shop's bargain bin, a mop bucket. They are boxes; a rule builds them in seconds with no graphics card.
def chest(b: Build, width=1.1, height=0.85, depth=0.7, kind="freezer", wear=0.25, colour=(236, 236, 230), **_):
    """A chest freezer (a solid hinged lid) or an ice-cream chest (two sliding glass lids over the baskets)."""
    r = b.rng
    W, H, D = _j(r, width, 0.02), _j(r, height, 0.02), _j(r, depth, 0.02)
    shade = 1.0 - 0.18 * wear
    enamel = Mat("enamel", colour=tuple(int(c * shade) for c in colour), metal=0.0, rough=0.35)
    trim = Mat("trim", colour=(70, 72, 76), metal=0.6, rough=0.4)
    plinth = 0.06
    b.add(trim, box(W - 0.04, plinth, D - 0.04))                                           # the kick plinth
    b.add(enamel, box(W, H - plinth - 0.05, D).at((0, plinth, 0)))                          # the cabinet
    if kind == "ice_cream":
        b.add(trim, box(W, 0.03, D).at((0, H - 0.05, 0)))                                  # the top frame
        for k, x in enumerate((-W / 4, W / 4)):
            b.add(Mat("glass", glass=True), box(W / 2 - 0.05, 0.012, D - 0.08).at((x + (0.02 if k else -0.02), H - 0.02, 0)))
        b.add(Mat("band", colour=(200, 60, 70), rough=0.5), box(W + 0.004, 0.12, D + 0.004).at((0, H * 0.55, 0)))
        b.notes.append(f"ice-cream chest {W:.2f} × {H:.2f} × {D:.2f} m, two sliding glass lids")
    else:
        b.add(enamel, box(W + 0.01, 0.05, D + 0.01).at((0, H - 0.05, 0)))                  # the lid
        b.add(trim, box(0.22, 0.03, 0.03).at((0, H - 0.09, D / 2 + 0.015)))                # the handle
        b.add(trim, box(0.06, 0.06, 0.012).at((W / 2 - 0.12, H * 0.45, D / 2 + 0.006)))     # the thermostat plate
        b.notes.append(f"chest freezer {W:.2f} × {H:.2f} × {D:.2f} m, a hinged lid")


def display_bin(b: Build, width=1.0, height=0.8, depth=0.7, wear=0.35, kind="wood", **_):
    """A shop's bargain bin: an open box on legs, filled near the top with boxed goods."""
    r = b.rng
    W, H, D = _j(r, width, 0.03), _j(r, height, 0.03), _j(r, depth, 0.03)
    m = Mat({"wood": "wood_raw", "plywood": "plywood"}.get(kind, "metal_galv"), tint=_wear_tint(r, wear))
    wall, legs = 0.02, 0.18
    for sx in (-1, 1):
        for sz in (-1, 1):
            b.add(m, box(0.05, legs, 0.05).at((sx * (W / 2 - 0.04), 0, sz * (D / 2 - 0.04))))
    b.add(m, box(W, wall, D).at((0, legs, 0)))
    for sz in (-1, 1):
        b.add(m, box(W, H - legs, wall).at((0, legs, sz * (D / 2 - wall / 2))))
    for sx in (-1, 1):
        b.add(m, box(wall, H - legs, D - 2 * wall).at((sx * (W / 2 - wall / 2), legs, 0)))
    fill = H - 0.03
    for k in range(int(W * D * 22)):                                          # the goods, jumbled, near the top
        sx, sy, sz = r.uniform(0.08, 0.22), r.uniform(0.04, 0.12), r.uniform(0.06, 0.18)
        col = tuple(int(c) for c in r.choice([(200, 70, 60), (60, 110, 170), (230, 200, 80), (90, 150, 90), (225, 225, 220)]))
        b.add(Mat(f"goods{col}", colour=col, rough=0.6),
              box(sx, sy, sz).at((r.uniform(-W / 2 + 0.12, W / 2 - 0.12), fill - sy * r.uniform(0, 1.4), r.uniform(-D / 2 + 0.12, D / 2 - 0.12)),
                                 ry=r.uniform(0, 90), rx=r.uniform(-15, 15)))
    b.add(Mat("cardboard_core", colour=(150, 120, 85), rough=0.9), box(W - 0.06, 0.02, D - 0.06).at((0, fill - 0.3, 0)))
    b.notes.append(f"bargain bin {W:.2f} × {H:.2f} × {D:.2f} m on legs, filled with boxed goods")


def mop_bucket(b: Build, height=1.2, colour=(232, 190, 30), wear=0.4, **_):
    """A rolling mop bucket with its wringer, on casters, the mop standing in it (height: to the top of the mop handle)."""
    r = b.rng
    shade = 1.0 - 0.2 * wear
    plastic = Mat("plastic", colour=tuple(int(c * shade) for c in colour), rough=0.45)
    grey = Mat("grey", colour=(90, 92, 96), metal=0.2, rough=0.5)
    W, D, Hb = 0.42, 0.36, 0.34
    for sx in (-1, 1):
        for sz in (-1, 1):
            b.add(grey, cylinder(0.03, 0.05, 12).at((sx * (W / 2 - 0.05), 0, sz * (D / 2 - 0.05))))
    b.add(plastic, box(W, Hb, D).at((0, 0.05, 0)))
    b.add(Mat("water", colour=(110, 105, 80), rough=0.1), box(W - 0.04, 0.005, D - 0.04).at((0, 0.05 + Hb - 0.06, 0)))
    b.add(grey, box(0.24, 0.22, 0.2).at((0.07, 0.05 + Hb, 0)))                                  # the wringer
    b.add(grey, tube([(0.19, 0.05 + Hb + 0.22, 0), (0.19, 0.05 + Hb + 0.62, 0)], 0.012))         # its lever
    b.add(grey, tube([(-W / 2, 0.05 + Hb * 0.8, -0.1), (-W / 2 - 0.08, 0.05 + Hb + 0.25, 0), (-W / 2, 0.05 + Hb * 0.8, 0.1)],
                     0.01))                                                                       # the push handle
    top = max(0.8, float(height))
    b.add(Mat("wood_raw"), tube([(-0.08, 0.12, 0.02), (-0.12, top, -0.04)], 0.014))              # the mop's handle
    b.add(Mat("mop_head", colour=(205, 200, 185), rough=0.95), cylinder(0.09, 0.14, 10).at((-0.08, 0.06, 0.02)))
    b.notes.append(f"mop bucket on casters with its wringer and a mop, {top:.2f} m to the handle's top")


FAMILIES = {
    "crate": (crate, "a slatted wooden crate (sizes, slats, lid, wear)"),
    "pallet": (pallet, "a shipping pallet (a deck board broken past wear 0.55)"),
    "cardboard": (cardboard, "cardboard boxes, taped, stacked"),
    "barrel": (barrel, "a steel drum (painted, rusty past wear 0.5) or a wooden barrel"),
    "fence": (fence, "a fence run: picket, rail or chain-link"),
    "gate": (gate, "a field gate between two posts"),
    "railing": (railing, "a steel railing"),
    "shelving": (shelving, "shelving or a rack: steel or wood, any number of shelves"),
    "workbench": (workbench, "a workbench with a lower shelf and a back board"),
    "sign": (sign, "a sign on posts, on a wall or an A-frame: blank, or lettered from words"),
    "pipes": (pipes, "pipe runs along a path, with joints"),
    "cables": (cables, "cables or wires hung between two poles"),
    "sandbags": (sandbags, "sandbags in courses: a line or a horseshoe"),
    "jersey_barrier": (jersey_barrier, "a concrete jersey barrier"),
    "roadblock": (roadblock, "a striped sawhorse roadblock"),
    "rubble": (rubble, "a rubble pile: concrete with rebar, or brick"),
    "table": (table, "a plain table"),
    "chair": (chair, "a plain chair"),
    "bench": (bench, "a bench: wood or park"),
    "bookshelf": (bookshelf, "a bookshelf filled with books"),
    "ivy": (ivy, "ivy on a wall (stand it against one, or wall=true)"),
    "panel": (panel, "BUILD 113: a flat panel carrying its picture (poster, framed picture, screen)"),
    "lettered_sign": (lettered_sign, "BUILD 113: a blank sign the forge letters from text"),
    "glass_case": (glass_case, "BUILD 113: a glass case (counter, wall or tower) with what is inside as pictures"),
    "chest": (chest, "BUILD 137: a chest freezer (kind=freezer) or an ice-cream chest with sliding glass lids (kind=ice_cream)"),
    "display_bin": (display_bin, "BUILD 137: a shop's bargain bin on legs, filled with boxed goods"),
    "mop_bucket": (mop_bucket, "BUILD 137: a rolling mop bucket with its wringer and a mop"),
}


# ------------------------------------------------------------------------------------------------ making one
def make(family: str, out: Path, name: str | None = None, seed: int = 1, params: dict | None = None,
         picture: bool = True, px: int = TEX_PX) -> dict:
    """Build one thing by its family's rule into <out>/<name>.glb (+ picture.png, report.json). Returns the report."""
    if family not in FAMILIES:
        raise ValueError(f"no rule family {family!r}; the families are {', '.join(FAMILIES)}")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    name = name or f"{family}_{seed}"
    b = Build(int(seed))
    FAMILIES[family][0](b, **(params or {}))
    glb = out / f"{name}.glb"
    rep = b.save(glb, px=px)
    lines = [f"Built by rule ({family}, seed {seed}): " + "; ".join(b.notes) + ". Not generated; no graphics card."]
    rep.update({"family": family, "name": name, "seed": int(seed), "params": params or {}, "glb": str(glb),
                "made": datetime.now().isoformat(timespec="seconds"), "lines": lines,
                "licence": [LICENCE_LINE] + [f"{s} (Libraries shelf): CC0" for s in rep["surfaces"] if ":" not in s]})
    if picture:
        try:
            from PIL import Image
            from .shelf_match import render
            a1, a2 = render(glb, 0, 8, 384), render(glb, 35, 22, 384)
            both = Image.new("RGB", (768, 384), (236, 236, 232))
            both.paste(a1, (0, 0))
            both.paste(a2, (384, 0))
            both.save(out / f"{name}_picture.png")
            rep["picture"] = str(out / f"{name}_picture.png")
        except Exception as ex:  # noqa: BLE001 — the model stands without its picture
            rep["picture_error"] = str(ex)
    (out / f"{name}.report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    return rep


def job(job: dict, ctx, out: Path) -> dict:
    """The `threed_rule` job: one family's thing, built on the processor."""
    rep = make(job["family"], Path(out), name=job.get("name") or job["family"], seed=int(job.get("seed") or 1),
               params=job.get("params") or {}, px=int(job.get("tex_px") or TEX_PX))
    from ..jobs.common import write_prov
    write_prov(Path(out), job, op="threed_rule", family=job["family"], seed=rep["seed"], licence=rep["licence"],
               size_m=rep["size_m"])
    outs = [Path(rep["glb"]).name] + ([Path(rep["picture"]).name] if rep.get("picture") else [])
    return {"outputs": outs, "size_m": rep["size_m"], "lines": rep["lines"]}


def sheet(out: Path, seed: int = 3) -> Path:
    """Every family once, side by side, with its name: the kit at a glance."""
    from PIL import Image, ImageDraw
    from .shelf_match import _font as sfont
    tmp = Path(out).parent / "_sheet_models"
    cells = []
    samples = {"lettered_sign": {"words": "FRESH EGGS"}, "ivy": {"wall": True}, "sandbags": {"layout": "horseshoe"}}
    for fam in FAMILIES:
        rep = make(fam, tmp, name=fam, seed=seed, params=samples.get(fam), picture=False, px=512)
        from .shelf_match import render
        cells.append((fam, render(Path(rep["glb"]), 35, 22, 256)))
    cols = 6
    rows = (len(cells) + cols - 1) // cols
    im = Image.new("RGB", (cols * 256, rows * 280), (236, 236, 232))
    d = ImageDraw.Draw(im)
    for i, (fam, pic) in enumerate(cells):
        x, y = (i % cols) * 256, (i // cols) * 280
        im.paste(pic, (x, y + 24))
        d.text((x + 6, y + 4), fam, fill=(20, 20, 20), font=sfont(16))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    im.save(out)
    return Path(out)


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if a[0] == "families":
        for k, (_, doc) in FAMILIES.items():
            print(f"{k:16} {doc}")
        return 0
    if a[0] == "sheet":
        out = Path(a[a.index("--out") + 1]) if "--out" in a else ROOT / "out" / "rulekit" / "_sheet.png"
        print(sheet(out))
        return 0
    if a[0] == "build":
        fam = a[1]
        params = {}
        for i, x in enumerate(a):
            if x == "--param":
                k, _, v = a[i + 1].partition("=")
                try:
                    params[k] = json.loads(v)
                except ValueError:
                    params[k] = v
        seed = int(a[a.index("--seed") + 1]) if "--seed" in a else 1
        name = a[a.index("--name") + 1] if "--name" in a else None
        out = Path(a[a.index("--out") + 1]) if "--out" in a else ROOT / "out" / "rulekit" / fam
        print(json.dumps(make(fam, out, name=name, seed=seed, params=params), indent=1))
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main())
