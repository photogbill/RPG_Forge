"""The local shelf (find first, make last): models from libraries that may not be redistributed, and things built by rule,
kept beside the forge in local/libraries/ (git-ignored) — never in the public repo's library/.

    python -m forge.threed.shelf_local shelve [--source megascans|blenderkit|basemesh|smithsonian|sketchfab|all] [--who …]
    python -m forge.threed.shelf_local list [--source …]
    python -m forge.threed.shelf_local sources                 every source with its licence and where its files go
    python -m forge.threed.shelf_local recheck --source …      read every shelved asset's licence again from beside it

The public shelf (library/library.json, BUILD 98) is tracked in the repo: Poly Haven and ambientCG are CC0 and may be
redistributed. Fab's Standard License (Megascans) and BlenderKit's Royalty-Free licence forbid passing an asset on by
itself, so those — and everything else that came by hand — live here instead: `local/libraries/<source>/` holds what was
downloaded, `local/libraries/<source>/_shelf/<id>/` the forge's packed .glb and its pictures, and
`local/libraries/shelf_local.json` the record (same fields as the public shelf, plus `folder` and `redistribute`).

Shelving a download: every folder that holds a model file is one asset (a pack's folder of many models: each model is
one); a .zip is unpacked first into `_unpacked/`. FBX, OBJ and .blend become one .glb through Blender
(`blender/to_glb.py`, run by forge.blenderrun: its turns, the processor, --factory-startup); .glb and .gltf are packed
as they are. Each asset gets a front and a three-quarter picture and its real size. **No licence, no shelf**: an asset is
taken only with a licence line on the allowed list (forge/library.py) — the source's own (Fab Standard License for
Megascans), a `licence.json` beside it (written by the downloaders for Sketchfab and Smithsonian), or the licence a
BlenderKit asset carries on itself. Anything else is listed as refused, with why, and left where it is.

Nothing here downloads anything. Nothing here names a game.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODEL_EXT = (".fbx", ".obj", ".blend", ".glb", ".gltf")
SKIP_DIRS = {"_shelf", "_unpacked_done", "__MACOSX"}

SOURCES = {
    "megascans": {"site": "Fab (Quixel Megascans and other sellers)", "licence": None,   # per listing: licence.json beside each download
                  "redistribute": False, "how": "Fab in the Epic Games Launcher, signed in by the person; never Bridge, never a script"},
    "blenderkit": {"site": "BlenderKit", "licence": None, "redistribute": False,
                   "how": "BlenderKit's own add-on in Blender, signed in by the person; each asset carries CC0 or Royalty-Free"},
    "basemesh": {"site": "The Base Mesh", "licence": "CC0", "redistribute": True, "how": "downloaded by the person"},
    "smithsonian": {"site": "Smithsonian Open Access 3D", "licence": None, "redistribute": True,
                    "how": "the Open Access API, CC0-marked items only (a licence.json beside each)"},
    "sketchfab": {"site": "Sketchfab", "licence": None, "redistribute": None,
                  "how": "the official download API, CC0 (or CC-BY with its credit line) only (a licence.json beside each)"},
    "rulekit": {"site": "the forge's rule kit", "licence": "the forge's own (MIT); surfaces CC0 from the Libraries shelf",
                "redistribute": True, "how": "built by rule on the processor"},
}


def libraries(cfg: dict | None = None) -> Path:
    """local/libraries beside the forge (FORGE_LOCAL_LIBRARIES points tests at a scratch folder)."""
    env = os.environ.get("FORGE_LOCAL_LIBRARIES")
    return Path(env) if env else ROOT / "local" / "libraries"


def _rel(p: Path) -> str:
    """Relative to the forge, with forward slashes (the record is read on Windows, a Mac and Linux alike)."""
    try:
        return Path(p).relative_to(ROOT).as_posix()
    except ValueError:
        return str(p).replace("\\", "/")


def _abs(s: str) -> Path:
    s = str(s).replace("\\", "/")
    p = Path(s)
    return p if (p.is_absolute() or re.match(r"^[A-Za-z]:/", s)) else ROOT / p


def index_path(cfg: dict | None = None) -> Path:
    return libraries(cfg) / "shelf_local.json"


def load(cfg: dict | None = None) -> dict:
    p = index_path(cfg)
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"_comment": "The local shelf (BUILD 108): assets that may not be redistributed, and things built by rule. "
                            "Git-ignored; never pushed.", "assets": [], "refused": []}


def save(d: dict, cfg: dict | None = None) -> None:
    p = index_path(cfg)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".json.part")
    tmp.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "_", str(s).lower()).strip("_")[:80] or "asset"


def _licence_beside(folder: Path, base: Path | None = None) -> dict:
    """The licence.json beside an asset, or in the nearest folder above it (a download's top folder), up to the source's."""
    f = Path(folder)
    for _ in range(6):
        for name in ("licence.json", "license.json"):
            p = f / name
            if p.exists():
                try:
                    return json.loads(p.read_text(encoding="utf-8"))
                except ValueError:
                    return {}
        if base is not None and f.resolve() == Path(base).resolve():
            break
        if f.parent == f:
            break
        f = f.parent
    return {}


def scan_meta(folder: Path) -> dict:
    """A scanned asset's own record beside its model (Quixel's <id>.json): its real name and its tags, which is what lets
    the matcher find it ("Concrete Rubble": chunk, broken, cement, rubble …) instead of an id like "Xb5Ebhf"."""
    for p in sorted(Path(folder).glob("*.json")):
        if p.name.lower() in ("licence.json", "license.json"):
            continue
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(d, dict) or not (d.get("semanticTags") or d.get("tags")):
            continue
        st = d.get("semanticTags") or {}
        tags = [str(t).strip().lower() for t in (d.get("tags") or [])]
        for k in ("contains", "descriptive", "collection", "theme", "state", "environment"):
            v = st.get(k) if isinstance(st, dict) else None
            tags += [str(t).strip().lower() for t in (v if isinstance(v, list) else [])]
        return {"name": d.get("name") or (st.get("name") if isinstance(st, dict) else None),
                "tags": sorted({t for t in tags if t}), "max_size_m": st.get("maxSize") if isinstance(st, dict) else None}
    return {}


def _retag(d: dict, source: str, cfg=None) -> int:
    """Shelved assets of a source that never had their scan record read get its name and tags (once)."""
    n = 0
    todo = [a for a in d["assets"] if a["source"] == source and not a.get("meta_read")]
    where = {f["id"]: f["folder"] for f in find_assets(source, cfg)} if todo else {}
    for a in todo:
        m = scan_meta(where[a["id"]]) if a["id"] in where else {}
        if m.get("name"):
            a["name"] = m["name"] + (f" ({a['listing']})" if a.get("listing") and a["listing"].lower() not in m["name"].lower() else "")
            a["tags"] = sorted(set(a.get("tags") or []) | set(m.get("tags") or []))
            n += 1
        a["meta_read"] = True
    return n


def licence_ok(line: str) -> tuple[bool, str]:
    from .. import library
    return library.licence_ok(line or "")


def find_assets(source: str, cfg: dict | None = None) -> list[dict]:
    """Every asset waiting in a source's folder: {"model": path, "folder": path, "id": slug}. Zips are unpacked first."""
    base = libraries(cfg) / source
    if not base.is_dir():
        return []
    for z in sorted(base.rglob("*.zip")):
        if "_unpacked" in z.parts or "_shelf" in z.parts:
            continue
        dest = z.parent / f"{slug(z.stem)}__unpacked"     # beside the zip, so its download's licence.json is found above it
        if not dest.exists():
            try:
                with zipfile.ZipFile(z) as zf:
                    zf.extractall(dest)
            except (zipfile.BadZipFile, OSError):
                continue
    out = []
    for d, dirs, files in os.walk(base):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        if "_shelf" in Path(d).parts or Path(d).resolve().is_relative_to((base / "_unpacked").resolve()):
            continue                                    # (the old place zips went, before they were unpacked beside themselves)
        models = sorted(f for f in files if f.lower().endswith(MODEL_EXT))
        gl = [f for f in models if f.lower().endswith((".glb", ".gltf"))]
        if gl:                                  # a glTF beside an FBX of the same thing: take the glTF
            models = gl
        clips = [f for f in models if re.match(r"animation[_ ]", f, re.I)]
        rigged = [f for f in models if f.lower() == "character_output.fbx"]
        if rigged:                              # a rigged figure export: one body, its walk/run clips beside it, and the
            models = rigged                     # same body again unrigged (*_texture.fbx), which is not a second asset
        elif clips and len(clips) < len(models):
            models = [f for f in models if f not in clips]
        lod0 = [f for f in models if re.search(r"lod0", f, re.I)]
        rest = [f for f in models if not re.search(r"lod[1-9]", f, re.I)]
        for f in (lod0 or rest):
            rel = Path(d, f).relative_to(base)
            aid = slug(str(rel.with_suffix("")).replace(os.sep, "_").replace("__unpacked", ""))
            out.append({"model": Path(d, f), "folder": Path(d), "id": aid, "clips": [_rel(Path(d, c)) for c in clips]})
    seen, uniq = set(), []
    for a in out:
        if a["id"] not in seen:
            seen.add(a["id"])
            uniq.append(a)
    return uniq


def _convert(model: Path, dst: Path, folder: Path, cfg: dict | None, runner=None) -> dict:
    """FBX / OBJ / .blend to .glb through Blender (blender/to_glb.py). `runner` stands in for Blender in tests."""
    if runner:
        return runner(model, dst, folder)
    from .. import blenderrun
    script = Path(__file__).with_name("blender") / "to_glb.py"
    st = blenderrun.start(str(script), args=[str(model), str(dst), str(folder)], name=f"to_glb_{slug(model.stem)[:30]}",
                          who="the shelf intake", cfg=cfg, wait=True, minutes=15)
    res_p = Path(st.get("folder") or "") / "result.json"
    try:
        return json.loads(res_p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"ok": dst.exists(), "error": None if dst.exists() else f"Blender left no result ({st.get('state')})"}


PICTURE_EXT = (".jpg", ".jpeg", ".png", ".tga", ".tif", ".tiff", ".exr")


def picture_folder(folder: Path) -> Path:
    """Where a download's pictures are (BUILD 137): the model's own folder, or — when it holds none and a 'textures'
    folder sits beside it (a source/ and textures/ pair) — the folder above both. A model shelved without its pictures
    came out plain grey."""
    folder = Path(folder)
    try:
        if any(p.suffix.lower() in PICTURE_EXT for p in folder.rglob("*")):
            return folder
        if any(c.is_dir() and c.name.lower() in ("textures", "texture", "tex", "maps") for c in folder.parent.iterdir()):
            return folder.parent
    except OSError:
        pass
    return folder


def _pictures(glb: Path, out: Path) -> str | None:
    try:
        from PIL import Image
        from .shelf_match import render
        a1, a2 = render(glb, 0, 8, 384), render(glb, 35, 22, 384)
        both = Image.new("RGB", (768, 384), (236, 236, 232))
        both.paste(a1, (0, 0))
        both.paste(a2, (384, 0))
        p = out / "picture.png"
        both.save(p)
        return str(p)
    except Exception:  # noqa: BLE001 — a picture that won't draw leaves the asset on the shelf, said in the record
        return None


def shelve(source: str, who: str = "", cfg: dict | None = None, runner=None, limit: int | None = None,
           log=print, only: list[str] | None = None) -> dict:
    """Shelve every new asset waiting in a source's folder (or, BUILD 137, only the assets whose id holds one of `only`).
    Returns {"added": [...], "refused": [...], "failed": [...]}."""
    if source not in SOURCES or source == "rulekit":
        raise ValueError(f"not a download source: {source}")
    spec = SOURCES[source]
    d = load(cfg)
    have = {(a["source"], a["id"]) for a in d["assets"]}
    refused_ids = {(r["source"], r["id"]) for r in d.get("refused", [])}
    rep = {"added": [], "refused": [], "failed": [], "skipped": 0}
    base = libraries(cfg) / source
    named = _retag(d, source, cfg)
    if named:
        save(d, cfg)
        log(f"  {named} shelved assets named from their scan records")
    for a in find_assets(source, cfg):
        if only and not any(str(o).lower() in a["id"] for o in only):
            continue
        if (source, a["id"]) in have or (source, a["id"]) in refused_ids:
            rep["skipped"] += 1
            continue
        if limit is not None and len(rep["added"]) + len(rep["failed"]) >= limit:
            break
        side = _licence_beside(a["folder"], base)
        if side.get("skip"):                       # looked at and left off on purpose (low-poly, someone's brand …)
            r = {"source": source, "id": a["id"], "model": str(a["model"]), "why": f"left off: {side['skip']}",
                 "at": datetime.now().isoformat(timespec="seconds")}
            d.setdefault("refused", []).append(r)
            rep["refused"].append(r)
            continue
        lic = side.get("licence") or spec["licence"]
        if not lic and source not in ("blenderkit",):      # BlenderKit carries its licence inside the asset
            rep["refused"].append({"source": source, "id": a["id"], "model": str(a["model"]),
                                   "why": "no licence recorded for it yet (no licence.json beside it)"})
            continue
        if lic and not licence_ok(lic)[0]:          # a licence in doubt is cut before Blender spends time on it
            r = {"source": source, "id": a["id"], "model": str(a["model"]), "why": licence_ok(lic)[1],
                 "at": datetime.now().isoformat(timespec="seconds")}
            d.setdefault("refused", []).append(r)
            rep["refused"].append(r)
            log(f"  refused {a['id']}: {r['why']}")
            continue
        out = base / "_shelf" / a["id"]
        out.mkdir(parents=True, exist_ok=True)
        glb = out / f"{a['id']}.glb"
        conv = {}
        try:
            if a["model"].suffix.lower() == ".glb":
                shutil.copy2(a["model"], glb)
            elif a["model"].suffix.lower() == ".gltf":
                from .shelf_match import pack
                pack(a["model"], glb)
            else:
                conv = _convert(a["model"], glb, picture_folder(a["folder"]), cfg, runner)
                if not conv.get("ok"):
                    raise RuntimeError(conv.get("error") or "Blender did not make the .glb")
                lic = lic or conv.get("licence_found")
        except Exception as ex:  # noqa: BLE001 — one bad download never stops the others
            rep["failed"].append({"source": source, "id": a["id"], "model": str(a["model"]), "why": f"{type(ex).__name__}: {ex}"})
            log(f"  failed {a['id']}: {ex}")
            continue
        ok, why = licence_ok(lic or "")
        if not ok:
            r = {"source": source, "id": a["id"], "model": str(a["model"]), "why": why if lic else
                 "no licence recorded for it (no licence.json beside it, and it carries none)", "at": datetime.now().isoformat(timespec="seconds")}
            if lic:                                     # a licence that is not allowed: remembered, never tried again
                d.setdefault("refused", []).append(r)      # (no licence looked up yet: tried again next time)
            rep["refused"].append(r)
            shutil.rmtree(out, ignore_errors=True)
            log(f"  refused {a['id']}: {r['why']}")
            continue
        from .meshio import Glb
        lo, hi = Glb.load(glb).bounds()
        size = {"width": round(float(hi[0] - lo[0]), 3), "height": round(float(hi[1] - lo[1]), 3),
                "depth": round(float(hi[2] - lo[2]), 3)}
        stem = re.sub(r"\s+", " ", re.sub(r"[_\-]+", " ", a["model"].stem)).strip()
        stem = re.sub(r"\b(mid|high|low|lod0|fbx)\b", "", stem, flags=re.I).strip().title()
        listing = side.get("name") or ""
        meta = scan_meta(a["folder"])
        generic = stem.lower() in ("", "model", "scene", "mesh", "object", "untitled", "source", "export", "character output")
        if meta.get("name"):
            stem, generic = meta["name"], False
        name = conv.get("asset_name") or (listing if listing and (generic or listing.lower() in stem.lower()) else
                                          f"{stem} ({listing})" if listing else stem)
        e = {"id": a["id"], "name": name, "kind": "model", "source": source, "licence": lic,
             "source_url": side.get("url") or str(a["model"].relative_to(libraries(cfg))), "files": [glb.name],
             "folder": _rel(out), "tags": sorted({w for w in re.split(r"[\W_]+", name.lower()) if len(w) > 2}
                                                 | set(meta.get("tags") or [])), "meta_read": True,
             "size_m": size, "picture": _pictures(glb, out), "redistribute": spec["redistribute"]
             if side.get("redistribute") is None else bool(side.get("redistribute")),
             "credit": side.get("credit"), "listing": listing or None, "author": side.get("author"),
             "notes": conv.get("notes") or [], "clips": a.get("clips") or [],
             "added": datetime.now().isoformat(timespec="seconds"), "by": who or "the shelf intake"}
        if e["picture"]:
            e["picture"] = _rel(Path(e["picture"]))
        d["assets"].append(e)
        rep["added"].append(e["id"])
        save(d, cfg)                                    # written as it goes: a long run that stops loses nothing
        log(f"  shelved {source}/{a['id']}: {name}, {size['height']} m tall ({lic})")
    save(d, cfg)
    return rep


def recheck(source: str, cfg: dict | None = None, log=print) -> dict:
    """Read every shelved asset's licence again from beside its download (after a listing was looked up, or a skip added).
    A skipped one leaves the shelf for the refused list; a changed licence or credit is written; an asset unpacked where
    zips went before 2026-11-27 (`<source>/_unpacked/`, where no listing's licence can be found) leaves the record, to be
    shelved again from beside its zip by the next `shelve`."""
    d = load(cfg)
    base = libraries(cfg) / source
    keep, moved, changed, dropped = [], 0, 0, 0
    for a in d["assets"]:
        if a["source"] != source:
            keep.append(a)
            continue
        url = str(a.get("source_url") or "").replace("\\", "/")
        if url.startswith(f"{source}/_unpacked/"):
            dropped += 1
            continue
        side = _licence_beside((libraries(cfg) / url).parent, base) if url else {}
        if side.get("skip"):
            d.setdefault("refused", []).append({"source": source, "id": a["id"], "model": url, "why": f"left off: {side['skip']}",
                                                "at": datetime.now().isoformat(timespec="seconds")})
            moved += 1
            continue
        if side.get("licence") and (side["licence"] != a.get("licence") or side.get("credit") != a.get("credit")):
            a.update(licence=side["licence"], credit=side.get("credit"), author=side.get("author"),
                     redistribute=bool(side.get("redistribute")))
            changed += 1
        keep.append(a)
    d["assets"] = keep
    save(d, cfg)
    log(f"{source}: {changed} licences updated, {moved} moved to refused, {dropped} unpacked the old way (to shelve again)")
    return {"changed": changed, "refused": moved, "dropped": dropped}


def add_built(rep: dict, eid: str, who: str = "", cfg: dict | None = None) -> dict:
    """A thing the rule kit built, onto the local shelf as `rulekit/<eid>` (so the world queue can take it like any shelf
    model). `rep` is rulekit.make's report."""
    d = load(cfg)
    d["assets"] = [a for a in d["assets"] if not (a["source"] == "rulekit" and a["id"] == eid)]
    glb = Path(rep["glb"])
    e = {"id": eid, "name": f"{rep['family'].replace('_', ' ')} (built by rule, seed {rep['seed']})", "kind": "model",
         "source": "rulekit", "licence": SOURCES["rulekit"]["licence"], "source_url": "forge/threed/rulekit.py",
         "files": [glb.name], "folder": _rel(glb.parent),
         "tags": [rep["family"]], "size_m": rep["size_m"], "picture": rep.get("picture"), "redistribute": True,
         "family": rep["family"], "params": rep.get("params"), "seed": rep["seed"], "surfaces": rep.get("surfaces"),
         "added": datetime.now().isoformat(timespec="seconds"), "by": who or "the rule kit"}
    if e["picture"]:
        e["picture"] = _rel(Path(e["picture"]))
    d["assets"].append(e)
    save(d, cfg)
    return e


def models(cfg: dict | None = None, sources=None) -> list[dict]:
    """The local shelf's models in the public shelf's shape (shelf_match.shelf_models): model_file, folder, key."""
    out = []
    for a in load(cfg)["assets"]:
        if a.get("kind") != "model" or (sources and a["source"] not in sources):
            continue
        folder = _abs(a["folder"])
        f = next((x for x in a.get("files") or [] if str(x).endswith((".glb", ".gltf"))), None)
        if f:
            out.append({**a, "folder": folder, "model_file": folder / f, "key": f"{a['source']}/{a['id']}"})
    return out


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
        return 0

    def opt(k, dflt=""):
        return a[a.index(f"--{k}") + 1] if f"--{k}" in a else dflt
    if a[0] == "sources":
        for k, v in SOURCES.items():
            print(f"{k:12} {v['site']:30} licence: {v['licence'] or 'per asset'}; redistribute: {v['redistribute']}; {v['how']}")
        return 0
    if a[0] == "list":
        src = opt("source")
        for m in models(sources=(src,) if src else None):
            print(f"{m['key']:60} {m['licence']}")
        d = load()
        if d.get("refused"):
            print(f"\nrefused ({len(d['refused'])}):")
            for r in d["refused"]:
                print(f"  {r['source']}/{r['id']}: {r['why']}")
        return 0
    if a[0] == "recheck":
        recheck(opt("source", "megascans"))
        return 0
    if a[0] == "shelve":
        src = opt("source", "all")
        who = opt("who", os.environ.get("FORGE_IDENTITY", ""))
        total = {"added": 0, "refused": 0, "failed": 0}
        for s in ([k for k in SOURCES if k != "rulekit"] if src == "all" else [src]):
            if not (libraries() / s).is_dir():
                continue
            print(f"{s}:")
            r = shelve(s, who)
            for k in total:
                total[k] += len(r[k])
            print(f"  {len(r['added'])} shelved, {len(r['refused'])} refused, {len(r['failed'])} failed, {r['skipped']} already done")
        print(f"\nDone: {total['added']} shelved, {total['refused']} refused (no allowed licence), {total['failed']} failed.")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main())
