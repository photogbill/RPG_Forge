r"""William's camera into the game (BUILD 98 Part 3): photo textures and object scans, straight onto the Libraries shelf.

✦ William, 2026-11-21: "I can take pictures of texture with the R5, macro lenses, etc. That's easy for me."

    python -m forge.scans list                  what is waiting in scans/incoming/ and what each became
    python -m forge.scans intake [<folder>]     every waiting folder (or one): develop, make seamless, make the maps, shelve

A folder is `scans/incoming/<date>_<subject>/` (e.g. 2026-11-22_oak_bark). Its kind is guessed from the subject and the
number of frames: a scan has many frames of one object (more than 40, or "scan" in the name); anything else is a texture.

Raw files (CR3, CR2, DNG) are developed by William's own Photographic Studio through its command line (studio-cli.bat
edit, a neutral 16-bit sRGB TIFF; its docs/CLI.md), found at D:\Analyst_Toolkit\Photographic Denoiser (or STUDIO_DIR);
forge.json tools -> photographic_studio -> develop overrides the command ({in} and {out} are filled in). Developed
TIFF/PNG/JPG files he exports into the same folder are used as they are. Nothing is ever written beside his originals except the intake's own `_intake/` folder.

A texture becomes: the frame with the least blur, cropped square at its middle, made seamless (forge/night4/tileable.py, the
same method the Filter Forge sets use), at 2048 px: colour, normal (from the detail), height, roughness and AO, each a PNG,
then a shelf entry with "William's own (his R5 photograph)" as its licence. A scan is checked (frames, overlap of names)
and handed to RealityScan's command line when tools.list finds it; otherwise it waits and says why.

BUILD 99 part 5 (2026-11-23) — the Studio's measured maps, not guesses. William's Studio now measures a surface from a
hand-held focus stack (focus + Dual Pixel): height, normal, AO, cavity, curvature, ORM, an albedo with the light taken
out, and maps of where its two measures agree. So a texture folder of raws goes to the Studio as ONE job in its queue
(`studio-cli.bat queue add intake <folder> --out <folder>/_intake/studio`); `intake` answers at once with the job id and
the next `intake` (or `poll`) shelves what it made. What the Studio made is shelved as "William's own", each map carrying
how it was known — measured (cyan) or estimated (amber) — from the Studio's own surface JSON. `maps_from()` stays only
for a plain JPEG/PNG photo with nothing measured, and says so (every map "estimated").

    python -m forge.scans shelve-studio <folder>    shelve every surface and leaf set the Studio already made under a folder
                                                    (William's "Studio surfaces"): the game's files only, never the raws
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
RAW = {".cr3", ".cr2", ".dng", ".nef", ".arw"}
DEVELOPED = {".tif", ".tiff", ".png", ".jpg", ".jpeg"}
LICENCE = "William's own (his R5 photograph)"
STUDIO_LICENCE = "William's own (his R5 photographs, measured by his Photographic Studio)"
GAME_EXTS = {".png", ".json", ".glb", ".jpg", ".tif", ".tiff"}        # what goes on the shelf (no .blend, no raws)
STUDIO_DIR = os.environ.get("STUDIO_DIR") or r"D:\Analyst_Toolkit\Photographic Denoiser"


def incoming_dir(cfg: dict | None = None) -> Path:
    return ROOT / "scans" / "incoming"


def folders(cfg=None) -> list[Path]:
    d = incoming_dir(cfg)
    return sorted(p for p in d.iterdir() if p.is_dir() and not p.name.startswith("_")) if d.exists() else []


def kind_of(folder: Path) -> str:
    n = sum(1 for p in folder.iterdir() if p.suffix.lower() in RAW | DEVELOPED)
    return "scan" if ("scan" in folder.name.lower() or n > 40) else "texture"


def state(folder: Path) -> dict:
    raws = sorted(p.name for p in folder.iterdir() if p.suffix.lower() in RAW)
    dev = sorted(p.name for p in folder.iterdir() if p.suffix.lower() in DEVELOPED)
    done = (folder / "_intake" / "done.json")
    return {"folder": folder.name, "kind": kind_of(folder), "raw": len(raws), "developed": len(dev),
            "done": json.loads(done.read_text(encoding="utf-8")) if done.exists() else None}


# ------------------------------------------------------------------------------------------------ develop
def develop(folder: Path, cfg: dict | None = None) -> list[Path]:
    """Developed frames for a folder: his exports if there are any, else the Studio's command line, else none."""
    have = sorted(p for p in folder.iterdir() if p.suffix.lower() in DEVELOPED)
    if have:
        return have
    cmd = (((cfg or {}).get("tools") or {}).get("photographic_studio") or {}).get("develop")
    if not cmd:
        # William's Studio has a command line made for the forge (its docs/CLI.md): a raw becomes a 16-bit sRGB TIFF,
        # neutral, with no automatic brightness (his rule: nothing automatic unless asked).
        cli = Path(STUDIO_DIR) / "studio-cli.bat"
        if cli.exists():
            cmd = [str(cli), "edit", "{in}", "--out", "{out}", "--format", "tiff", "--space", "srgb", "--bits", "16", "--json"]
    if not cmd:
        return []
    out = folder / "_intake" / "developed"
    out.mkdir(parents=True, exist_ok=True)
    for raw in sorted(p for p in folder.iterdir() if p.suffix.lower() in RAW):
        args = [str(a).replace("{in}", str(raw)).replace("{out}", str(out)) for a in cmd]
        subprocess.run(args, capture_output=True, text=True, timeout=600)
    return sorted(p for p in out.iterdir() if p.suffix.lower() in DEVELOPED)


# ------------------------------------------------------------------------------------------------ maps
def sharpness(im: Image.Image) -> float:
    g = np.asarray(im.convert("L").resize((512, int(512 * im.height / max(im.width, 1)))), np.float32)
    lap = g[1:-1, 1:-1] * 4 - g[:-2, 1:-1] - g[2:, 1:-1] - g[1:-1, :-2] - g[1:-1, 2:]
    return float(lap.var())


def square(im: Image.Image, size: int = 2048) -> Image.Image:
    s = min(im.width, im.height)
    l, t = (im.width - s) // 2, (im.height - s) // 2
    return im.crop((l, t, l + s, t + s)).resize((size, size), Image.LANCZOS)


def grey_balance(im: Image.Image) -> Image.Image:
    """A gentle grey-world balance (the grey card's frame is for William's eye and the Studio; this only takes off a cast)."""
    a = np.asarray(im.convert("RGB"), np.float32)
    m = a.reshape(-1, 3).mean(0)
    a = a * (m.mean() / np.maximum(m, 1e-3))
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def maps_from(colour: Image.Image) -> dict:
    g = np.asarray(colour.convert("L"), np.float32) / 255.0
    low = np.asarray(colour.convert("L").filter(ImageFilter.GaussianBlur(24)), np.float32) / 255.0
    height = np.clip(0.5 + (g - low) * 1.6, 0, 1)
    hgt = Image.fromarray((height * 255).astype(np.uint8))
    h = np.asarray(hgt.filter(ImageFilter.GaussianBlur(1.2)), np.float32) / 255.0
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 4.0
    dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * 4.0
    n = np.dstack([-dx, dy, np.ones_like(h)])            # OpenGL-style normal (Godot's convention)
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    normal = Image.fromarray(((n * 0.5 + 0.5) * 255).astype(np.uint8))
    detail = np.abs(g - low)
    rough = np.clip(0.55 + detail * 2.2 - (g - 0.5) * 0.25, 0.25, 1.0)
    cav = np.asarray(hgt.filter(ImageFilter.GaussianBlur(6)), np.float32) / 255.0
    ao = np.clip(1.0 - np.maximum(cav - h, 0) * 3.0, 0, 1)
    return {"normal": normal, "height": hgt, "roughness": Image.fromarray((rough * 255).astype(np.uint8)),
            "ao": Image.fromarray((ao * 255).astype(np.uint8))}


def texture(folder: Path, frames: list[Path], size: int = 2048) -> dict:
    best = max(frames, key=lambda p: sharpness(Image.open(p)))
    im = grey_balance(square(Image.open(best).convert("RGB"), size))
    try:
        from .night4 import tileable
        tiled = tileable.blend(im, band=0.12)
    except Exception:  # noqa: BLE001 — the healing method is unavailable: keep the square crop, say so
        tiled = im
    out = folder / "_intake" / "texture"
    out.mkdir(parents=True, exist_ok=True)
    subject = re.sub(r"^\d{4}-\d{2}-\d{2}_", "", folder.name)
    files = {"colour": out / f"{subject}_colour.png"}
    tiled.save(files["colour"])
    for k, im2 in maps_from(tiled).items():
        files[k] = out / f"{subject}_{k}.png"
        im2.save(files[k])
    return {"subject": subject, "from_frame": best.name, "files": {k: str(v) for k, v in files.items()}}


# ------------------------------------------------------------------------------------------------ BUILD 99: the Studio's maps
def studio_cli() -> Path:
    return Path(STUDIO_DIR) / "studio-cli.bat"


def studio_assets(root: Path) -> list[dict]:
    """Every surface and leaf set the Studio made under a folder: [{"subject", "kind": texture|foliage, "json", "dir"}].
    The subject is the folder the Studio wrote into (William names those: asphalt_cracked, fig_leaf, ...)."""
    root = Path(root)
    found = []
    for j in sorted(root.rglob("*_surface_Studio.json")) + sorted(root.rglob("*_foliage_Studio.json")):
        if any(part.startswith(".") for part in j.parts):
            continue
        kind = "texture" if j.name.endswith("_surface_Studio.json") else "foliage"
        subject = j.parent.name if j.parent != root else re.sub(r"_(surface|foliage)_Studio$", "", j.stem)
        found.append({"subject": subject, "kind": kind, "json": j, "dir": j.parent})
    return found


def map_hows(d: dict) -> dict:
    """{map: {"file", "how", "known": "measured"|"estimated"|"picture"}} from a Studio surface JSON's own words."""
    out = {}
    for k, m in (d.get("maps") or {}).items():
        if not isinstance(m, dict):
            continue
        colour = str(m.get("colour") or "").lower()
        known = "measured" if colour == "cyan" else "estimated" if colour in ("amber", "violet") else "picture"
        out[k] = {"file": m.get("file"), "how": m.get("how"), "known": known, "space": m.get("space")}
    for k, f in (d.get("files") or {}).items():          # maps the JSON lists by file only (an older Studio)
        out.setdefault(k, {"file": f, "how": "not said", "known": "estimated"})
    return out


def shelve_studio_asset(a: dict, cfg: dict | None = None, who: str = "William") -> dict:
    """One Studio surface or leaf set onto the Libraries shelf as William's own, with its maps' measured/estimated."""
    from . import library
    d = json.loads(Path(a["json"]).read_text(encoding="utf-8"))
    subject = re.sub(r"[^a-z0-9_]+", "_", a["subject"].lower()).strip("_")
    aid = f"william_{subject}"
    folder = library.shelf_dir(cfg) / "william" / aid
    folder.mkdir(parents=True, exist_ok=True)
    wanted: list[str] = [Path(a["json"]).name]
    if a["kind"] == "texture":
        hows = map_hows(d)
        wanted += [m["file"] for m in hows.values() if m.get("file")]
    else:
        hows = {}
        for lf in d.get("leaves") or []:
            wanted += list((lf.get("files") or {}).values()) + ([lf["glb"]] if lf.get("glb") else [])
        for k, v in (d.get("atlas") or {}).items() if isinstance(d.get("atlas"), dict) else []:
            if isinstance(v, str):
                wanted.append(v)
        wanted += [p.name for p in Path(a["dir"]).glob("*atlas*_Studio.*") if p.suffix.lower() in GAME_EXTS]
    files = []
    for name in dict.fromkeys(wanted):
        src = Path(a["dir"]) / str(name)
        if src.is_file() and src.suffix.lower() in GAME_EXTS:
            shutil.copy2(src, folder / src.name)
            files.append(src.name)
    measured = sorted(k for k, m in hows.items() if m["known"] == "measured")
    estimated = sorted(k for k, m in hows.items() if m["known"] == "estimated")
    entry = {"id": aid, "name": a["subject"].replace("_", " "), "kind": a["kind"], "source": "william",
             "licence": STUDIO_LICENCE, "source_url": str(a["dir"]), "files": files,
             "tags": [a["subject"].replace("_", " "), "william's own", "photo " + a["kind"], "r5", "studio"],
             "added": datetime.now().isoformat(timespec="seconds"), "by": who,
             "studio": {"json": Path(a["json"]).name, "method": d.get("method"), "tileable": d.get("tileable"),
                        "maps": hows, "measured": measured, "estimated": estimated, "godot": d.get("godot"),
                        "coverage": d.get("coverage"), "light_fit_ok": (d.get("light") or {}).get("ok"),
                        "leaves": len(d.get("leaves") or []) if a["kind"] == "foliage" else None}}
    return library._add(entry, cfg)


def shelve_studio(root: Path, cfg: dict | None = None, who: str = "William") -> list[dict]:
    """Every surface and leaf set under `root` onto the shelf (the set William shot on 2026-11-21: Studio surfaces\)."""
    out = []
    for a in studio_assets(root):
        try:
            e = shelve_studio_asset(a, cfg, who)
            out.append({"subject": a["subject"], "kind": a["kind"], "shelf_id": e["id"], "files": len(e["files"]),
                        "measured": e["studio"]["measured"], "estimated": e["studio"]["estimated"]})
        except Exception as ex:  # noqa: BLE001 — one subject's trouble does not stop the rest
            out.append({"subject": a["subject"], "kind": a["kind"], "error": f"{type(ex).__name__}: {ex}"[:300]})
    return out


def studio_queue(args: list[str], timeout: float = 120) -> dict:
    """One call of the Studio's job queue (answers at once). {} when the Studio is not there."""
    cli = studio_cli()
    if not cli.exists():
        return {}
    p = subprocess.run([str(cli), "queue", "--json"] + [str(a) for a in args], capture_output=True, text=True, timeout=timeout)
    line = next((ln for ln in reversed((p.stdout or "").strip().splitlines()) if ln.startswith("{")), "")
    try:
        return json.loads(line) if line else {"ok": False, "error": (p.stderr or "")[-600:]}
    except ValueError:
        return {"ok": False, "error": line[:600]}


def studio_intake(folder: Path, cfg: dict | None = None, who: str = "William") -> dict:
    """A folder of raws through the Studio as one queue job; polled on the next call, shelved when it is done."""
    rec = folder / "_intake" / "studio_job.json"
    out = folder / "_intake" / "studio"
    if rec.exists():
        job = json.loads(rec.read_text(encoding="utf-8"))
        st = studio_queue(["status", str(job.get("id"))])
        state = str((st.get("job") or st).get("state") or st.get("state") or "")
        if state in ("done", "finished", "ok") or (studio_assets(out) and state not in ("running", "waiting", "queued")):
            shelved = shelve_studio(out, cfg, who)
            done = {"state": "on the shelf", "kind": "texture", "from": "the Studio (measured maps)", "shelved": shelved,
                    "studio_job": job.get("id"), "at": datetime.now().isoformat(timespec="seconds")}
            (folder / "_intake" / "done.json").write_text(json.dumps(done, indent=1), encoding="utf-8")
            return done
        if state in ("failed", "error", "cancelled"):
            return {"state": "the Studio's job failed", "studio_job": job.get("id"), "status": st,
                    "next": "add it again: delete _intake/studio_job.json and run the intake again"}
        return {"state": "in the Studio's queue", "studio_job": job.get("id"), "studio_state": state or "unknown"}
    out.mkdir(parents=True, exist_ok=True)
    r = studio_queue(["add", "intake", str(folder), "--out", str(out)])
    jid = r.get("id") or (r.get("job") or {}).get("id")
    if not jid:
        return {"state": "not queued", "why": r.get("error") or r.get("problems") or "the Studio did not answer with a job id"}
    rec.write_text(json.dumps({"id": jid, "at": datetime.now().isoformat(timespec="seconds"), "by": who}, indent=1),
                   encoding="utf-8")
    return {"state": "in the Studio's queue", "studio_job": jid}


# ------------------------------------------------------------------------------------------------ the intake
def intake(folder: Path | None = None, cfg: dict | None = None, who: str = "William") -> list[dict]:
    from . import library, toolsreg
    res = []
    for f in ([folder] if folder else folders(cfg)):
        st = state(f)
        if st["done"]:
            res.append({"folder": f.name, "state": "already done", **st["done"]})
            continue
        # BUILD 99: raws of a texture go to the Studio as one queue job — measured maps, not guessed ones
        if st["kind"] == "texture" and st["raw"] and studio_cli().exists() and \
                not (((cfg or {}).get("tools") or {}).get("photographic_studio") or {}).get("develop"):
            res.append({"folder": f.name, **studio_intake(f, cfg, who)})
            continue
        frames = develop(f, cfg)
        if not frames:
            res.append({"folder": f.name, "state": "waiting for development",
                        "why": "raw files only, and forge.json has no tools.photographic_studio.develop yet — export TIFFs "
                               "from the Studio into the folder, or tell Claude the Studio's command line"})
            continue
        if st["kind"] == "texture":
            t = texture(f, frames)
            entry = library.import_folder(str(Path(t["files"]["colour"]).parent), "scan", LICENCE,
                                          name=t["subject"], kind="texture", who=who, cfg=cfg,
                                          tags=[t["subject"].replace("_", " "), "photo texture", "r5"])
            done = {"state": "on the shelf", "kind": "texture", "shelf_id": entry["id"], "from_frame": t["from_frame"],
                    "maps": "estimated (a plain photo: nothing measured)",
                    "at": datetime.now().isoformat(timespec="seconds")}
        else:
            rs = next((r for r in toolsreg.listing(cfg) if r["id"] == "realityscan"), None)
            if not rs or rs["state"] != "found":
                res.append({"folder": f.name, "state": "waiting for RealityScan",
                            "why": "RealityScan is not installed (Epic Games Launcher -> RealityScan, free under US$1M)",
                            "frames": len(frames)})
                continue
            done = {"state": "ready for RealityScan", "kind": "scan", "frames": len(frames),
                    "at": datetime.now().isoformat(timespec="seconds"),
                    "next": "its command line run is the next piece (scans.reconstruct): align, mesh, texture, then "
                            "CurioMesh retopology and a bake through blender.run's retopo_bake profile"}
        (f / "_intake").mkdir(exist_ok=True)
        (f / "_intake" / "done.json").write_text(json.dumps(done, indent=1), encoding="utf-8")
        res.append({"folder": f.name, **done})
    return res


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    if not a or a[0] == "list":
        print(json.dumps([state(f) for f in folders()], indent=1))
        return 0
    if a[0] == "shelve-studio" and len(a) > 1:
        cfg = None
        try:
            from . import config as cfgmod
            cfg = cfgmod.load()
        except Exception:  # noqa: BLE001
            pass
        print(json.dumps(shelve_studio(Path(a[1]), cfg), indent=1))
        return 0
    if a[0] == "intake":
        cfg = None
        try:
            from . import config as cfgmod
            cfg = cfgmod.load()
        except Exception:  # noqa: BLE001
            pass
        print(json.dumps(intake(Path(a[1]) if len(a) > 1 else None, cfg), indent=1))
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main())
