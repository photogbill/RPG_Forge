"""Props from the shelf: where a model already on the Libraries shelf *is* the thing a world-list entry asks for, the
queue takes it instead of painting a picture and running picture-to-3D on the card.

A name match is only ever a candidate. Candidates are found by words (the entry's id, its words and kind against each
shelf model's id, name and tags, with plurals and a few synonyms), then by size (the model at its own scale against the
entry's real size, kept within x1.6 either way: the shelf's photo-scanned models are at real size, which removes most
accidents of wording), then by kind (a body, a tree, an animal or a building never takes a shelf prop). A person or an
assistant then LOOKS at every candidate's pictures and decides: a pick, or no fit, with one line why. The decision is
the game's, kept in its own folder (`games/<id>/wanted_3d/_shelf_picks.json`); the world list itself is never rewritten.

    python -m forge.threed.shelf_match candidates --game <id> [--ids a,b,c | --ids-file f.json] [--top 4] [--json out.json]
    python -m forge.threed.shelf_match sheet --game <id> --candidates out.json --out sheet.png [--title "..."]
    python -m forge.threed.shelf_match picks --game <id>                       what is picked, what is no fit
    python -m forge.threed.shelf_match release --game <id> --who "<name>"      held / failed entries with a pick back in line
    python -m forge.threed.shelf_match pack <model.gltf> <out.glb>             one .glb, textures inside

The queue's side (forge/threed/world.py): an entry with a pick skips the picture and the card. Its route copies the shelf
model (never moves it), packs it into one .glb, keeps the shelf's own scale when it is within 5% of the entry's size
(otherwise scales it and says by how much), stands it level on the floor, tidies it as a made thing is tidied and runs
the same checks. Its Review & approve card says "From the shelf: <source> - <name> (<licence>). Not made here." and its
licence line reaches the delivery record. See docs/SHELF_PICKS.md.
"""
from __future__ import annotations

import argparse
import base64
import json
import logging
import math
import re
import shutil
import struct
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

log = logging.getLogger("forge.threed.shelf")

PICKS_FILE = "_shelf_picks.json"
SIZE_SPAN = 1.6                  # a candidate's own size within x1.6 of the entry's, either way
KEEP_OWN_SCALE = 0.05            # the shelf's own scale is kept when within 5% of the entry's size
DEFAULT_SOURCES = ("polyhaven", "ambientcg")     # the shelf sources that give models with real scale and real maps
NEVER_KINDS = ("body", "tree", "building", "panel", "cloth")
ANIMAL_WORDS = ("animal", "dog", "cat", "cow", "horse", "bird", "hen", "chicken", "deer", "rat", "snake", "pig", "goat")

STOP = set("""a an the of and or with on in at to by for from its it is are be as into onto under over one single
two three four five six seven eight nine ten each every some its their his her this that these those near beside behind
fantastic realism hyperrealistic by itself lying standing flat no not nothing nobody plain old new small big large tall
low long short wide narrow heavy light little half full empty top side front back left right inside outside up down
pair stack row run set bank lot piece""".split())

# words that name the same thing (both directions); "desk" is a table only where an entry says desk (one-way)
SYNONYMS = [
    ("bin", "can"), ("trash", "rubbish"), ("trash", "garbage"), ("bin", "garbage"), ("cart", "trolley"),
    ("couch", "sofa"), ("armchair", "chair"), ("armchair", "arm"), ("stool", "seat"), ("cabinet", "cupboard"),
    ("shelf", "shelves"), ("shelf", "rack"), ("shelving", "shelves"), ("bookcase", "bookshelf"), ("lamp", "light"),
    ("box", "crate"), ("carton", "box"), ("bucket", "pail"), ("rug", "carpet"), ("plant", "potplant"),
    ("planter", "pot"), ("vise", "vice"), ("register", "till"), ("television", "tv"), ("fridge", "refrigerator"),
    ("ladder", "stepladder"), ("barrel", "drum"), ("generator", "power"), ("chalkboard", "blackboard"),
    ("chalkboard", "board"), ("sign", "signage"), ("fence", "fencing"), ("hand", "dolly"), ("truck", "trolley"),
    ("drawer", "drawers"), ("locker", "lockers"), ("toolbox", "tool"), ("chest", "toolbox"),
]
ONE_WAY = {"desk": ("table",), "workbench": ("table", "bench"), "nightstand": ("table",), "counter": ("table",)}


# ------------------------------------------------------------------------------------------------ words
def _plural_root(w: str) -> str:
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 4 and w.endswith(("ches", "shes", "xes", "sses")):
        return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us", "is")):
        return w[:-1]
    return w


def words_of(text: str) -> list[str]:
    """Lower-case content words, plurals folded, camel case and underscores split ('CashRegister_01' -> cash register)."""
    t = re.sub(r"([a-z])([A-Z])", r"\1 \2", str(text or ""))
    out = []
    for w in re.split(r"[^A-Za-z]+", t.lower()):
        if len(w) < 2 or w in STOP:
            continue
        out.append(_plural_root(w))
    return out


def _expand(ws: set[str]) -> set[str]:
    out = set(ws)
    for a, b in SYNONYMS:
        if a in ws:
            out.add(b)
        if b in ws:
            out.add(a)
    for a, bs in ONE_WAY.items():
        if a in ws:
            out.update(bs)
    return out


def entry_words(e: dict) -> dict:
    """The words an entry is matched by, in three weights: its id (minus a place prefix of two or three letters), the
    head of its picture words (the thing named before the first colon or comma), and the rest of its words."""
    eid = str(e.get("id") or "")
    parts = eid.split("_")
    while parts and len(parts[0]) <= 3 and len(parts) > 1:      # lm_, ac_, bh_ ... a place prefix, not a word
        parts = parts[1:]
    idw = set(words_of(" ".join(parts)))
    txt = re.sub(r"^\s*fantastic realism,?\s*hyperrealistic\.?\s*", "", str(e.get("words") or ""), flags=re.I)
    head = re.split(r"[:;,.]|\bwith\b|\bholding\b|\bfull of\b|\bof\b", txt, maxsplit=1)[0]
    headw = set(words_of(head))
    rest = set(words_of(txt)) - headw
    return {"id": idw, "head": headw, "rest": rest}


def model_words(m: dict) -> dict:
    tags = [t for t in (m.get("tags") or []) if not str(t).startswith("collection")]
    return {"id": set(words_of(m.get("id"))) | set(words_of(m.get("name"))), "tags": set(words_of(" ".join(map(str, tags))))}


def word_score(ew: dict, mw: dict) -> tuple[float, list[str]]:
    """How well a model's words answer an entry's. A model id word that is the entry's head noun counts most."""
    mid, mtag = _expand(mw["id"]), _expand(mw["tags"])
    score, hits = 0.0, []
    for w in ew["id"] | ew["head"]:
        wt = 3.0 if w in ew["head"] else 2.0
        if w in mid:
            score += wt * 2
            hits.append(w)
        elif w in mtag:
            score += wt
            hits.append(w)
    for w in ew["rest"]:
        if w in mid:
            score += 1.0
            hits.append(w)
        elif w in mtag:
            score += 0.4
    return score, sorted(set(hits))


# ------------------------------------------------------------------------------------------------ the shelf
def shelf_models(cfg: dict | None = None, sources=DEFAULT_SOURCES) -> list[dict]:
    """Every model on the shelf from the given sources, with its folder and its .gltf / .glb. BUILD 108: sources that are
    not on the public shelf (Megascans, BlenderKit, Sketchfab, Smithsonian, The Base Mesh, the rule kit) come from the
    local shelf (forge/threed/shelf_local.py, local/libraries/, git-ignored)."""
    out = _public_models(cfg, sources)
    local = tuple(s for s in sources if s not in ("polyhaven", "ambientcg"))
    if local:
        try:
            from . import shelf_local
            out += shelf_local.models(cfg, sources=local)
        except Exception as ex:  # noqa: BLE001 — a broken local record never hides the public shelf
            log.warning("shelf: the local shelf was not read (%s)", ex)
    return out


def _public_models(cfg: dict | None = None, sources=DEFAULT_SOURCES) -> list[dict]:
    from .. import library
    root = library.shelf_dir(cfg)
    d = library.load(cfg)
    items = d.get("assets") if isinstance(d, dict) else d
    out = []
    for a in items or []:
        if a.get("kind") != "model" or a.get("source") not in sources:
            continue
        folder = root / a["source"] / a["id"]
        f = next((x for x in a.get("files") or [] if str(x).endswith((".gltf", ".glb"))), None)
        if not f:
            continue
        out.append({**a, "folder": folder, "model_file": folder / f, "key": f"{a['source']}/{a['id']}"})
    return out


def _node_matrix(n: dict) -> np.ndarray:
    if "matrix" in n:
        return np.array(n["matrix"], dtype=float).reshape(4, 4).T
    t = n.get("translation", [0, 0, 0])
    x, y, z, w = n.get("rotation", [0, 0, 0, 1])
    s = n.get("scale", [1, 1, 1])
    R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                  [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                  [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    M = np.eye(4)
    M[:3, :3] = R * np.array(s, dtype=float)
    M[:3, 3] = t
    return M


def _read_gltf(path: Path) -> tuple[dict, bytes | None]:
    path = Path(path)
    if path.suffix.lower() == ".glb":
        b = path.read_bytes()
        n = struct.unpack_from("<I", b, 12)[0]
        j = json.loads(b[20:20 + n].decode("utf-8"))
        rest = b[20 + n:]
        binb = rest[8:8 + struct.unpack_from("<I", rest, 0)[0]] if len(rest) >= 8 else None
        return j, binb
    return json.loads(path.read_text(encoding="utf-8")), None


_BOUNDS: dict = {}


def bounds(path: Path) -> tuple[np.ndarray, np.ndarray]:
    """A shelf model's box, read once per run and kept (BUILD 142: the route plan compared every unmade thing with the
    shelf and read each model's file again for every one of them)."""
    try:
        k = (str(path), Path(path).stat().st_mtime)
    except OSError:
        return _bounds(path)
    if k not in _BOUNDS:
        _BOUNDS[k] = _bounds(path)
    lo, hi = _BOUNDS[k]
    return lo.copy(), hi.copy()


def _bounds(path: Path) -> tuple[np.ndarray, np.ndarray]:
    """The model's box in its own units (metres for the photo-scanned shelf), from the accessors' min/max and the node
    transforms: no buffer is read."""
    G, _ = _read_gltf(path)
    lo, hi = np.full(3, np.inf), np.full(3, -np.inf)

    def walk(i, M):
        nonlocal lo, hi
        n = G["nodes"][i]
        M2 = M @ _node_matrix(n)
        if "mesh" in n:
            for pr in G["meshes"][n["mesh"]]["primitives"]:
                acc = G["accessors"][pr["attributes"]["POSITION"]]
                mn, mx = acc.get("min"), acc.get("max")
                if mn is None or mx is None:
                    continue
                for c in [(x, y, z) for x in (mn[0], mx[0]) for y in (mn[1], mx[1]) for z in (mn[2], mx[2])]:
                    v = M2 @ np.array([*c, 1.0])
                    lo, hi = np.minimum(lo, v[:3]), np.maximum(hi, v[:3])
        for c in n.get("children", []):
            walk(c, M2)

    scene = G.get("scenes", [{}])[G.get("scene", 0)]
    for r in scene.get("nodes", range(len(G.get("nodes", [])))):
        walk(r, np.eye(4))
    if not np.isfinite(lo).all():
        raise ValueError(f"{Path(path).name}: no positions with bounds")
    return lo, hi


def shelf_size(lo, hi, size: dict | None, by: str | None = None) -> tuple[float, str | None]:
    """The scale that gives a shelf model the entry's size. A single measure along the ground ('width', 'depth' or
    'length') is read as the LONGER side on the ground: a shelf model faces whichever way its maker turned it, unlike a
    model made from a front picture. Two measures are taken as given (height first). `by="longest"` (a pick that says
    so: a clipboard lying flat whose entry gives its 'height') reads the entry's one measure as the model's longest side."""
    from .meshio import size_factor
    s = dict(size or {})
    vals = [float(v) for v in s.values() if v not in (None, "", 0)]
    if by == "longest" and len(vals) == 1:
        ext = np.asarray(hi, float) - np.asarray(lo, float)
        return vals[0] / max(float(ext.max()), 1e-9), "longest"
    flat = [k for k in ("width", "depth", "length") if s.get(k)]
    if "height" not in s and len(flat) == 1:
        s = {"length": s[flat[0]]}
    return size_factor(np.asarray(lo, float), np.asarray(hi, float), s)


def kind_ok(e: dict) -> bool:
    if str(e.get("kind") or "prop") in NEVER_KINDS:
        return False
    if str(e.get("rig_kind") or "").lower() == "animal":
        return False
    return True


def candidates(e: dict, models: list[dict], top: int = 4, min_score: float = 4.0, span: float = SIZE_SPAN,
               box_of=None) -> list[dict]:
    """The shelf models that might be this entry, best first: words, then size (within x`span`), then kind."""
    if not kind_ok(e):
        return []
    ew = entry_words(e)
    rows = []
    for m in models:
        mw = m.get("_words") or model_words(m)
        if any(w in mw["tags"] | mw["id"] for w in ANIMAL_WORDS) and not (ew["head"] & set(ANIMAL_WORDS)):
            pass                                       # an animal statue can still be a statue: words decide below
        sc, hits = word_score(ew, mw)
        if sc < min_score:
            continue
        try:
            lo, hi = box_of(m) if box_of else bounds(m["model_file"])
        except Exception as ex:  # noqa: BLE001 — a model that cannot be read is not a candidate, and is said so
            log.warning("shelf: %s not read (%s)", m.get("key"), ex)
            continue
        k, axis = shelf_size(lo, hi, e.get("real_size_m"))
        if axis and not (1 / span <= k <= span):
            k2, ax2 = shelf_size(lo, hi, e.get("real_size_m"), by="longest")
            if len(e.get("real_size_m") or {}) == 1 and 1 / span <= k2 <= span:
                k, axis = k2, ax2                      # the one measure fits the model's longest side (it lies flat)
            else:
                continue
        rows.append({"key": m["key"], "id": m["id"], "name": m.get("name") or m["id"], "score": round(sc, 2), "hits": hits,
                     "scale": round(float(k), 3), "by": axis, "own_size_m": [round(float(x), 3) for x in (hi - lo)],
                     "licence": m.get("licence"), "source": m.get("source")})
    rows.sort(key=lambda r: (-r["score"], abs(math.log(r["scale"])) if r["scale"] > 0 else 9))
    return rows[:top]


# ------------------------------------------------------------------------------------------------ picks (the game's)
def picks_path(cfg: dict | None, gid: str) -> Path:
    from .world import list_dir
    return list_dir(cfg, gid) / PICKS_FILE


def load_picks(cfg: dict | None, gid: str) -> dict:
    p = picks_path(cfg, gid)
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in (d.get("picks") if isinstance(d, dict) and "picks" in d else d).items()
            if not str(k).startswith("_") and isinstance(v, dict)}


def pick_of(picks: dict, eid: str) -> str | None:
    """The shelf key ('polyhaven/<id>') picked for an entry, or None (no pick, or judged no fit)."""
    v = picks.get(eid) or {}
    s = v.get("from_shelf")
    return str(s) if s and not v.get("no_fit") else None


def asset_of(cfg: dict | None, key: str) -> dict | None:
    src, _, aid = str(key).partition("/")
    for m in shelf_models(cfg, sources=(src,)):
        if m["id"] == aid:
            return m
    return None


def licence_line(cfg: dict | None, key: str) -> str:
    """The line that travels with the model: name, source, address and licence, as the shelf recorded them."""
    a = asset_of(cfg, key)
    if not a:
        return f"{key}: not on the shelf (licence not recorded)"
    site = _site(a["source"])
    line = f"{a.get('name') or a['id']} from {site} ({a.get('url') or a.get('source_url') or key}): {a.get('licence') or 'not recorded'}"
    return line + (f" — credit: {a['credit']}" if a.get("credit") else "")


def _site(source: str) -> str:
    named = {"polyhaven": "Poly Haven", "ambientcg": "ambientCG"}
    if source in named:
        return named[source]
    try:
        from . import shelf_local
        return shelf_local.SOURCES.get(source, {}).get("site") or source
    except Exception:  # noqa: BLE001
        return source


def card_line(cfg: dict | None, key: str) -> str:
    a = asset_of(cfg, key)
    site = _site(key.split("/")[0])
    name = (a or {}).get("name") or key.split("/", 1)[-1]
    lic = (a or {}).get("licence") or "licence not recorded"
    if key.startswith("rulekit/"):                     # BUILD 108: built by the forge's rule kit, on the processor
        return f"Built by rule: {name} ({lic}). Not generated; no graphics card."
    return f"From the shelf: {site} — {name} ({lic}). Not made here."


# ------------------------------------------------------------------------------------------------ one .glb
def pack(src: Path, dst: Path) -> dict:
    """A .gltf with its .bin and texture files beside it becomes one .glb with everything inside (the shelf copy is only
    read). Images are embedded as buffer views; data URIs are decoded."""
    src, dst = Path(src), Path(dst)
    if src.suffix.lower() == ".glb":
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        return {"glb": str(dst), "images": None, "copied": True}
    G = json.loads(src.read_text(encoding="utf-8"))
    blobs = []
    for b in G.get("buffers", []):
        uri = b.get("uri") or ""
        if uri.startswith("data:"):
            blobs.append(base64.b64decode(uri.split(",", 1)[1]))
        else:
            blobs.append((src.parent / _unq(uri)).read_bytes())
    out = bytearray()
    starts = []
    for data in blobs:
        while len(out) % 4:
            out.append(0)
        starts.append(len(out))
        out += data
    for v in G.get("bufferViews", []):
        bi = v.get("buffer", 0)
        v["byteOffset"] = int(v.get("byteOffset", 0)) + starts[bi]
        v["buffer"] = 0
    n_img = 0
    for im in G.get("images", []):
        uri = im.get("uri")
        if not uri:
            continue
        if uri.startswith("data:"):
            mime = uri[5:].split(";", 1)[0]
            data = base64.b64decode(uri.split(",", 1)[1])
        else:
            p = src.parent / _unq(uri)
            data = p.read_bytes()
            mime = "image/png" if p.suffix.lower() == ".png" else "image/jpeg"
        while len(out) % 4:
            out.append(0)
        G.setdefault("bufferViews", []).append({"buffer": 0, "byteOffset": len(out), "byteLength": len(data)})
        out += data
        im.pop("uri", None)
        im["bufferView"] = len(G["bufferViews"]) - 1
        im["mimeType"] = im.get("mimeType") or mime
        n_img += 1
    while len(out) % 4:
        out.append(0)
    G["buffers"] = [{"byteLength": len(out)}]
    G.setdefault("asset", {}).setdefault("version", "2.0")
    js = json.dumps(G, separators=(",", ":")).encode("utf-8")
    js += b" " * ((4 - len(js) % 4) % 4)
    total = 12 + 8 + len(js) + 8 + len(out)
    dst.parent.mkdir(parents=True, exist_ok=True)
    with open(dst, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, total))
        f.write(struct.pack("<II", len(js), 0x4E4F534A))
        f.write(js)
        f.write(struct.pack("<II", len(out), 0x004E4942))
        f.write(bytes(out))
    return {"glb": str(dst), "images": n_img, "bytes": total, "copied": False}


def _unq(uri: str) -> str:
    from urllib.parse import unquote
    return unquote(uri)


# ------------------------------------------------------------------------------------------------ pictures
def _load_mesh(path: Path):
    """Every primitive of a .gltf/.glb as (P world, F, UV, texture image or None, flat colour)."""
    from PIL import Image
    import io
    path = Path(path)
    G, binb = _read_gltf(path)
    bufs = []
    for b in G.get("buffers", []):
        uri = b.get("uri")
        if uri is None:
            bufs.append(binb or b"")
        elif uri.startswith("data:"):
            bufs.append(base64.b64decode(uri.split(",", 1)[1]))
        else:
            bufs.append((path.parent / _unq(uri)).read_bytes())
    CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
    NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}

    def acc(i):
        a = G["accessors"][i]
        v = G["bufferViews"][a["bufferView"]]
        dt, nc = CT[a["componentType"]], NC[a["type"]]
        stride = v.get("byteStride") or np.dtype(dt).itemsize * nc
        off = int(v.get("byteOffset", 0)) + int(a.get("byteOffset", 0))
        raw = bufs[v.get("buffer", 0)]
        n = a["count"]
        if stride == np.dtype(dt).itemsize * nc:
            arr = np.frombuffer(raw, dtype=dt, count=n * nc, offset=off).reshape(n, nc)
        else:
            arr = np.stack([np.frombuffer(raw, dtype=dt, count=nc, offset=off + k * stride) for k in range(n)])
        arr = arr.astype(np.float64)
        if a.get("normalized") and dt in (np.uint8, np.uint16):
            arr /= np.iinfo(dt).max
        return arr

    tex_cache = {}

    def image(ti):
        if ti in tex_cache:
            return tex_cache[ti]
        t = G["textures"][ti]
        src = t.get("source")
        im = None
        if src is not None:
            img = G["images"][src]
            try:
                if img.get("uri"):
                    u = img["uri"]
                    data = base64.b64decode(u.split(",", 1)[1]) if u.startswith("data:") else (path.parent / _unq(u)).read_bytes()
                else:
                    v = G["bufferViews"][img["bufferView"]]
                    o = int(v.get("byteOffset", 0))
                    data = bufs[v.get("buffer", 0)][o:o + v["byteLength"]]
                im = Image.open(io.BytesIO(data)).convert("RGBA")
                if max(im.size) > 1024:
                    im.thumbnail((1024, 1024))
            except Exception as ex:  # noqa: BLE001
                log.warning("shelf picture: a texture of %s not read (%s)", path.name, ex)
        tex_cache[ti] = im
        return im

    prims = []

    def walk(i, M):
        n = G["nodes"][i]
        M2 = M @ _node_matrix(n)
        if "mesh" in n:
            for pr in G["meshes"][n["mesh"]]["primitives"]:
                if pr.get("mode", 4) != 4:
                    continue
                P = acc(pr["attributes"]["POSITION"])
                P = (np.c_[P, np.ones(len(P))] @ M2.T)[:, :3]
                F = acc(pr["indices"]).astype(np.int64).reshape(-1, 3) if "indices" in pr else np.arange(len(P)).reshape(-1, 3)
                UV = acc(pr["attributes"]["TEXCOORD_0"]) if "TEXCOORD_0" in pr["attributes"] else None
                mat = G.get("materials", [{}])[pr["material"]] if "material" in pr else {}
                pbr = mat.get("pbrMetallicRoughness", {})
                col = np.array((pbr.get("baseColorFactor") or [0.8, 0.8, 0.8, 1])[:4], float)
                tex = image(pbr["baseColorTexture"]["index"]) if "baseColorTexture" in pbr else None
                prims.append({"P": P, "F": F, "UV": UV, "tex": tex, "col": col,
                              "mask": mat.get("alphaMode") == "MASK", "cutoff": float(mat.get("alphaCutoff", 0.5)),
                              "blend": mat.get("alphaMode") == "BLEND"})
        for c in n.get("children", []):
            walk(c, M2)

    scene = G.get("scenes", [{}])[G.get("scene", 0)]
    for r in scene.get("nodes", range(len(G.get("nodes", [])))):
        walk(r, np.eye(4))
    return prims


def render(path: Path, az: float, el: float, size: int = 320, background=(236, 236, 232)) -> "Image.Image":
    """A picture of the model with its own colour maps, one light for every picture (from the upper left), orthographic,
    fitted to the frame: the same for every candidate so they can be compared. Cut-out leaves (alpha MASK) are cut out."""
    from PIL import Image
    from .raster import view_matrix
    prims = _load_mesh(path)
    if not prims:
        raise ValueError(f"{Path(path).name}: nothing to draw")
    R = view_matrix(az, el)
    allP = np.concatenate([p["P"] for p in prims])
    S = allP @ R.T
    lo, hi = S[:, :2].min(0), S[:, :2].max(0)
    span = max(float(max(hi - lo)), 1e-9) * 1.08
    c = (lo + hi) / 2
    ss = size * 2                                                     # drawn at twice the size, then shrunk (smooth edges)
    depth = np.full((ss, ss), np.inf)
    img = np.zeros((ss, ss, 3)) + np.array(background, float)
    light = R.T @ np.array([-0.45, 0.6, -0.66])
    light /= np.linalg.norm(light)
    for p in prims:
        P, F = p["P"], p["F"]
        if not len(F):
            continue
        Sp = P @ R.T
        scr = np.c_[(Sp[:, 0] - c[0]) / span * ss + ss / 2, ss / 2 - (Sp[:, 1] - c[1]) / span * ss, Sp[:, 2]]
        _draw(scr, F, P, p, ss, depth, img, light)
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
    return im.resize((size, size), Image.LANCZOS)


def _draw(scr, F, P, p, ss, depth, img, light):
    """Triangles into a shared depth buffer, coloured by texture lookup per pixel (or the material's flat colour)."""
    from .raster import rasterize
    mask, dz, _, face_at = rasterize(scr, F, ss)
    if not mask.any():
        return
    pix = np.nonzero(mask.ravel())[0]
    zf = dz.ravel()[pix]
    closer = zf < depth.ravel()[pix]
    pix, zf = pix[closer], zf[closer]
    if not len(pix):
        return
    fi = face_at.ravel()[pix]
    n = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    lam = 0.5 + 0.5 * np.abs(n[fi] @ light)
    col = np.tile(p["col"][:3] * 255.0, (len(pix), 1))
    alpha = np.ones(len(pix))
    if p["tex"] is not None and p["UV"] is not None:
        T = np.asarray(p["tex"], dtype=np.float64)
        th, tw = T.shape[:2]
        X = (pix % ss) + 0.5
        Y = (pix // ss) + 0.5
        a, b, cc = scr[F[fi, 0]], scr[F[fi, 1]], scr[F[fi, 2]]
        d = (b[:, 1] - cc[:, 1]) * (a[:, 0] - cc[:, 0]) + (cc[:, 0] - b[:, 0]) * (a[:, 1] - cc[:, 1])
        d = np.where(np.abs(d) > 1e-12, d, 1.0)
        w0 = ((b[:, 1] - cc[:, 1]) * (X - cc[:, 0]) + (cc[:, 0] - b[:, 0]) * (Y - cc[:, 1])) / d
        w1 = ((cc[:, 1] - a[:, 1]) * (X - cc[:, 0]) + (a[:, 0] - cc[:, 0]) * (Y - cc[:, 1])) / d
        w2 = 1.0 - w0 - w1
        UV = p["UV"]
        u = w0 * UV[F[fi, 0], 0] + w1 * UV[F[fi, 1], 0] + w2 * UV[F[fi, 2], 0]
        v = w0 * UV[F[fi, 0], 1] + w1 * UV[F[fi, 1], 1] + w2 * UV[F[fi, 2], 1]
        tx = np.mod((u * tw).astype(np.int64), tw)
        ty = np.mod((v * th).astype(np.int64), th)
        texel = T[ty, tx]
        col = texel[:, :3] * p["col"][:3]
        alpha = texel[:, 3] / 255.0
    keep = np.ones(len(pix), bool)
    if p["mask"]:
        keep = alpha >= p["cutoff"]
    pix, zf, col, lam = pix[keep], zf[keep], col[keep], lam[keep]
    flat = img.reshape(-1, 3)
    dflat = depth.ravel()
    lit = np.clip(col * (0.72 + 0.38 * lam[:, None]), 0, 255)
    if p["blend"]:
        a = np.clip(alpha[keep] if p["tex"] is not None else np.full(len(pix), p["col"][3]), 0.15, 1.0)[:, None]
        flat[pix] = flat[pix] * (1 - a) + lit * a                # glass: seen through, not written to the depth
        return
    flat[pix] = lit
    dflat[pix] = zf
    depth[:] = dflat.reshape(depth.shape)


def _font(n: int):
    from PIL import ImageFont
    for f in ("DejaVuSans.ttf", "arial.ttf", "Arial.ttf"):
        try:
            return ImageFont.truetype(f, n)
        except OSError:
            continue
    return ImageFont.load_default()


def _wrap(text: str, width: int) -> list[str]:
    out, line = [], ""
    for w in str(text).split():
        if len(line) + len(w) + 1 > width:
            out.append(line)
            line = w
        else:
            line = (line + " " + w).strip()
    if line:
        out.append(line)
    return out


def sheet(rows: list[dict], title: str, out: Path, cell: int = 220, foot: list[str] | None = None) -> Path:
    """One contact sheet: a row per entry — its words (and its own picture if it has one) on the left, then each
    candidate from the front and from three-quarters, with its name, its size against the entry's and a verdict line
    when one is given (`rows`: {"entry": {...}, "picture": path|None, "cands": [{"name","model_file","scale","verdict"}]})."""
    from PIL import Image, ImageDraw
    ncol = max([len(r.get("cands") or []) for r in rows] + [1])
    left = int(cell * 1.6)
    W = max(left + ncol * (cell * 2 + 12) + 20, 1500)
    rowh = cell + 70
    H = 70 + len(rows) * rowh + (24 * len(foot or []) + 20)
    im = Image.new("RGB", (W, H), (28, 30, 34))
    dr = ImageDraw.Draw(im)
    f1, f2, f3 = _font(22), _font(14), _font(12)
    dr.text((16, 18), title, fill=(240, 240, 240), font=f1)
    y = 64
    for r in rows:
        e = r["entry"]
        dr.rectangle([8, y - 4, W - 8, y + rowh - 10], outline=(70, 74, 80))
        dr.text((16, y), e["id"], fill=(255, 214, 140), font=f2)
        sz = ", ".join(f"{k} {v} m" for k, v in (e.get("real_size_m") or {}).items())
        dr.text((16, y + 18), sz, fill=(170, 200, 230), font=f3)
        txt = re.sub(r"^\s*fantastic realism,?\s*hyperrealistic\.?\s*", "", str(e.get("words") or ""), flags=re.I)
        if r.get("picture") and Path(r["picture"]).exists():
            try:
                p = Image.open(r["picture"]).convert("RGB")
                p.thumbnail((left - 24, cell - 56))
                im.paste(p, (16, y + 36))
            except Exception:  # noqa: BLE001
                pass
        else:
            for k, ln in enumerate(_wrap(txt, int(left / 7.2))[:int((cell - 30) / 15)]):
                dr.text((16, y + 38 + k * 15), ln, fill=(205, 205, 205), font=f3)
        if r.get("verdict"):
            vc = (150, 230, 160) if r["verdict"].lower().startswith("pick") else (255, 170, 140)
            for k, ln in enumerate(_wrap(r["verdict"], int(W / 7.4))[:2]):
                dr.text((16, y + cell + 26 + k * 15), ln, fill=vc, font=f3)
        x = left
        for c in r.get("cands") or []:
            for j, (az, el) in enumerate(((0, 8), (35, 22))):
                try:
                    pic = c.get("_pics", {}).get(j) or render(c["model_file"], az, el, cell)
                except Exception as ex:  # noqa: BLE001 — a model that won't draw is shown as such
                    from PIL import Image as _I
                    pic = _I.new("RGB", (cell, cell), (90, 40, 40))
                    ImageDraw.Draw(pic).text((8, 8), f"not drawn: {ex}"[:60], fill=(255, 255, 255), font=f3)
                im.paste(pic, (x + j * (cell + 4), y + 2))
            lab = c["name"] + (f"  ×{c['scale']:.2f}" if c.get("scale") else "") + ("  ✓ picked" if c.get("picked") else "")
            dr.text((x, y + cell + 6), lab[:48], fill=(150, 230, 160) if c.get("picked") else (230, 230, 230), font=f2)
            x += cell * 2 + 12
        y += rowh
    for k, ln in enumerate(foot or []):
        dr.text((16, y + 8 + k * 22), ln, fill=(190, 190, 190), font=f2)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out)
    return out


# ------------------------------------------------------------------------------------------------ release
def release(cfg: dict | None, gid: str, who: str) -> dict:
    """Held and failed entries that now have a shelf pick go back in line (what was made is kept, renamed, as Make again
    does). A thing made, in Review, approved or being made is left alone: things already made are never swapped here."""
    from . import world
    picks = load_picks(cfg, gid)
    entries, _ = world.load(cfg, gid)
    done, left = [], []
    for e in entries:
        key = pick_of(picks, e["id"])
        if not key:
            continue
        st = world.read_state(cfg, gid, e["id"])
        state = st.get("state") or "wanted"
        if state in ("held", "failed"):
            world.make_again(cfg, gid, e["id"], who=f"{who} (a shelf pick: {key})")
            done.append(e["id"])
        elif state != "wanted":
            left.append({"id": e["id"], "state": state})
    log.info("shelf: %d released with a pick, %d left as they are", len(done), len(left))
    return {"ok": True, "released": done, "left": left,
            "message": f"{len(done)} held or failed thing(s) back in line with their shelf pick"
                       + (f"; {len(left)} made or in hand, left as they are" if left else "") + "."}


# ------------------------------------------------------------------------------------------------ command line
def _entries(cfg, gid, ids: list[str] | None) -> list[dict]:
    from . import world
    entries, _ = world.load(cfg, gid)
    if ids:
        want = set(ids)
        entries = [e for e in entries if e["id"] in want]
    return entries


def main(argv: list[str] | None = None) -> int:
    from .. import config as cfgmod
    ap = argparse.ArgumentParser(prog="python -m forge.threed.shelf_match", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("candidates")
    c.add_argument("--game", required=True)
    c.add_argument("--ids", default="")
    c.add_argument("--ids-file", default="")
    c.add_argument("--top", type=int, default=4)
    c.add_argument("--json", default="")
    s = sub.add_parser("sheet")
    s.add_argument("--game", required=True)
    s.add_argument("--candidates", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--title", default="Shelf candidates")
    p = sub.add_parser("picks")
    p.add_argument("--game", required=True)
    r = sub.add_parser("release")
    r.add_argument("--game", required=True)
    r.add_argument("--who", required=True)
    k = sub.add_parser("pack")
    k.add_argument("src")
    k.add_argument("dst")
    a = ap.parse_args(argv)
    cfg = cfgmod.load() if hasattr(cfgmod, "load") else None
    _setup_log(cfg)
    if a.cmd == "pack":
        print(json.dumps(pack(Path(a.src), Path(a.dst))))
        return 0
    if a.cmd == "candidates":
        ids = [x for x in a.ids.split(",") if x]
        if a.ids_file:
            d = json.loads(Path(a.ids_file).read_text(encoding="utf-8"))
            ids += list(d) if isinstance(d, (list, dict)) else []
        models = shelf_models(cfg)
        res = {}
        for e in _entries(cfg, a.game, ids or None):
            res[e["id"]] = {"entry": {k: e.get(k) for k in ("id", "kind", "words", "real_size_m", "image")},
                            "cands": candidates(e, models, top=a.top)}
        n = sum(1 for v in res.values() if v["cands"])
        log.info("shelf: %d entries looked at, %d with a candidate", len(res), n)
        if a.json:
            Path(a.json).write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
        print(f"{len(res)} entries, {n} with at least one candidate")
        return 0
    if a.cmd == "sheet":
        data = json.loads(Path(a.candidates).read_text(encoding="utf-8"))
        rows = []
        for eid, v in data.items():
            if not v.get("cands"):
                continue
            cands = []
            for cd in v["cands"]:
                m = asset_of(cfg, cd["key"])
                if m:
                    cands.append({**cd, "model_file": m["model_file"]})
            rows.append({"entry": v["entry"], "cands": cands, "verdict": v.get("verdict")})
        print(sheet(rows, a.title, Path(a.out)))
        return 0
    if a.cmd == "picks":
        pk = load_picks(cfg, a.game)
        for eid, v in sorted(pk.items()):
            print(f"{eid}: " + (f"PICK {v.get('from_shelf')} — {v.get('why', '')}" if pick_of(pk, eid) else f"no fit — {v.get('no_fit')}"))
        print(f"{sum(1 for e in pk if pick_of(pk, e))} picks, {sum(1 for e in pk if not pick_of(pk, e))} no fit")
        return 0
    if a.cmd == "release":
        print(release(cfg, a.game, a.who)["message"])
        return 0
    return 1


def _setup_log(cfg) -> None:
    try:
        from .. import config as cfgmod
        d = cfgmod.path_of(cfg, "logs") if cfg and "paths" in cfg else cfgmod.ROOT / "logs"
        d.mkdir(parents=True, exist_ok=True)
        h = logging.FileHandler(d / f"shelf_match_{datetime.now():%Y-%m-%d}.log", encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        lg = logging.getLogger("forge.threed")
        lg.addHandler(h)
        lg.setLevel(logging.INFO)
    except Exception:  # noqa: BLE001 — logging never stops the work
        pass


if __name__ == "__main__":
    sys.exit(main())
