"""Downloaded packs onto the Libraries shelf: the drop folder for what is fetched by hand (Kenney, Quaternius,
texture.ninja and other free packs), read for its licence, unpacked safely, shelved with its licence line.

    packs_intake.bat              everything in local\\downloads_in\\ (a zip, or a folder already unpacked)
    packs_intake.bat list         what is waiting there and what licence each one shows, changing nothing
    python -m forge.packs_intake [list] [--who NAME]

The licence is read from the pack itself (License.txt, LICENSE, Licence.txt, readme): CC0 / public domain and CC-BY
are taken (CC-BY with a credit line); anything non-commercial or without a licence the intake can read is held, not
shelved: it is moved to local\\downloads_in\\_held\\ with a note saying why, so nothing unlicensed reaches the game.
A pack's own site can stand in for a missing licence file only for the sites in SITES below, whose terms were read.

Each pack becomes one shelf entry, library/<source>/<pack id>/ with LICENCE.txt, through forge.library. The original
zip moves to local\\downloads_in\\_done\\ once shelved (nothing is deleted). A report of each run is written to
out/reports/PACKS_INTAKE.md and the log to logs/packs_intake_<date>.log.
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import sys
import zipfile
from datetime import datetime
from pathlib import Path

from . import library

ROOT = Path(__file__).resolve().parents[1]
log = logging.getLogger("forge.packs_intake")

# Sites whose own terms were read (2026-11-23) and say the whole site is CC0 / public domain. Used only when a pack
# carries no licence file of its own; the pack's own file always wins.
SITES = {
    "kenney": ("kenney", "CC0 1.0 (Kenney: every game asset on kenney.nl is CC0)", "https://kenney.nl/assets"),
    "quaternius": ("quaternius", "CC0 1.0 (Quaternius: every pack is CC0)", "https://quaternius.com/"),
    "texture.ninja": ("texture_ninja", "CC0 / public domain (texture.ninja: a collection of public-domain textures)",
                      "https://texture.ninja/"),
    "textureninja": ("texture_ninja", "CC0 / public domain (texture.ninja: a collection of public-domain textures)",
                     "https://texture.ninja/"),
}
LICENCE_FILES = re.compile(r"^(licen[cs]e|copying|readme|read_me|terms)[^/\\]*\.(txt|md|html?)$|^(licen[cs]e)$", re.I)
MODEL_EXTS = {".glb", ".gltf", ".fbx", ".obj", ".blend", ".dae", ".3ds", ".stl"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".tga", ".exr", ".tif", ".tiff", ".webp"}
AUDIO_EXTS = {".wav", ".ogg", ".mp3", ".flac"}


class IntakeError(Exception):
    pass


def drop_dir(cfg=None) -> Path:
    return ROOT / "local" / "downloads_in"


def _setup_log():
    d = ROOT / "logs"
    d.mkdir(parents=True, exist_ok=True)
    if not any(isinstance(h, logging.FileHandler) for h in log.handlers):
        h = logging.FileHandler(d / f"packs_intake_{datetime.now():%Y%m%d}.log", encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        log.addHandler(h)
        log.setLevel(logging.INFO)


def read_licence(text: str) -> tuple[str, str]:
    """('ok'|'held', licence line or reason) from the words of a licence file."""
    t = text.lower()
    if any(w in t for w in ("non-commercial", "noncommercial", "cc by-nc", "cc-by-nc", "personal use only",
                            "not for commercial")):
        return "held", "the pack's licence forbids commercial use"
    if "cc0" in t or "creative commons zero" in t or "public domain" in t or "publicdomain/zero" in t:
        return "ok", "CC0 1.0"
    if re.search(r"\bcc[ -]by[ -]4\.0\b|creativecommons\.org/licenses/by/4\.0|attribution 4\.0", t):
        return "ok", "CC-BY 4.0 (credit the author)"
    if re.search(r"\bmit license\b|permission is hereby granted, free of charge", t):
        return "ok", "MIT"
    return "held", "a licence file is there but the intake cannot tell what it allows; read it and shelve by hand"


def _site_of(name: str, text: str = "") -> tuple[str, str, str] | None:
    k = (name + " " + text[:4000]).lower()
    for key, row in SITES.items():
        if key in k:
            return row
    return None


def _names_in(item: Path) -> list[str]:
    if item.is_dir():
        return [str(p.relative_to(item)).replace("\\", "/") for p in item.rglob("*") if p.is_file()]
    with zipfile.ZipFile(item) as z:
        return [n for n in z.namelist() if not n.endswith("/")]


def _read_member(item: Path, name: str) -> str:
    if item.is_dir():
        return (item / name).read_text(encoding="utf-8", errors="replace")
    with zipfile.ZipFile(item) as z:
        return z.read(name).decode("utf-8", errors="replace")


def look(item: Path) -> dict:
    """What a dropped pack is and what licence it shows; changes nothing."""
    names = _names_in(item)
    lic_files = [n for n in names if LICENCE_FILES.match(Path(n).name)]
    lic_files.sort(key=lambda n: (not Path(n).name.lower().startswith("licen"), n.count("/"), len(n)))
    text = ""
    verdict, line, from_file = "held", "no licence file in the pack and the site is not one the intake knows", ""
    for n in lic_files:
        t = _read_member(item, n)
        v, l = read_licence(t)
        if v == "ok" or "forbids" in l:
            verdict, line, from_file, text = v, l, n, t
            break
        text = text or t
        if not from_file:
            verdict, line, from_file = v, l, n
    site = _site_of(item.name, text)
    has_licence_file = any(Path(n).name.lower().startswith(("licen", "copying")) for n in lic_files)
    if verdict == "held" and "forbids" not in line and not has_licence_file and site:
        verdict, line = "ok", site[1]                     # only a readme (or nothing): the site's own terms stand
    elif verdict == "ok" and from_file:
        line = f"{line} (from the pack's own {Path(from_file).name})"
    exts = {Path(n).suffix.lower() for n in names}
    kind = ("model" if exts & MODEL_EXTS else "texture" if exts & IMAGE_EXTS else "sound" if exts & AUDIO_EXTS
            else "other")
    stem = item.stem if item.is_file() else item.name
    pid = re.sub(r"[^a-z0-9_]+", "_", stem.lower()).strip("_")[:80] or "pack"
    return {"item": str(item), "name": stem, "id": pid, "source": (site[0] if site else "pack"),
            "source_url": (site[2] if site else ""), "verdict": verdict, "licence": line, "kind": kind,
            "files": len(names), "models": sum(1 for n in names if Path(n).suffix.lower() in MODEL_EXTS),
            "images": sum(1 for n in names if Path(n).suffix.lower() in IMAGE_EXTS)}


def _unpack(item: Path, folder: Path) -> list[str]:
    base = folder.resolve()
    out = []
    with zipfile.ZipFile(item) as z:
        for n in z.namelist():
            if n.endswith("/"):
                continue
            target = (folder / n).resolve()
            if base not in target.parents:
                raise IntakeError(f"refused: the zip has a file that would land outside its folder ({n})")
        for n in z.namelist():
            if n.endswith("/"):
                continue
            target = folder / n
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(n) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)
            out.append(n)
    return out


def _move_aside(item: Path, where: str, note: str = "") -> Path:
    d = drop_dir() / where
    d.mkdir(parents=True, exist_ok=True)
    dest = d / item.name
    k = 2
    while dest.exists():
        dest = d / f"{item.stem}_{k}{item.suffix}"
        k += 1
    shutil.move(str(item), str(dest))
    if note:
        Path(str(dest) + ".WHY.txt").write_text(note + "\n", encoding="utf-8")
    return dest


def intake_one(item: Path, who: str = "", cfg=None) -> dict:
    r = look(item)
    if r["verdict"] != "ok":
        r["moved_to"] = str(_move_aside(item, "_held", f"Held, not shelved: {r['licence']}."))
        log.warning("held %s: %s", item.name, r["licence"])
        return r
    if item.is_dir():
        e = library.import_folder(str(item), r["source"], r["licence"], name=r["id"], kind=r["kind"], who=who,
                                  cfg=cfg, tags=["pack"])
    else:
        folder = library.shelf_dir(cfg) / r["source"] / r["id"]
        files = _unpack(item, folder)
        e = library._add({"id": r["id"], "name": r["name"], "kind": r["kind"], "source": r["source"],
                          "licence": r["licence"], "source_url": r["source_url"] or item.name, "files": files,
                          "tags": ["pack"], "added": datetime.now().isoformat(timespec="seconds"), "by": who}, cfg)
    r["shelf"] = str(library.shelf_dir(cfg) / e["source"] / e["id"])
    r["moved_to"] = str(_move_aside(item, "_done"))
    log.info("shelved %s as %s/%s (%s, %d files)", item.name, e["source"], e["id"], r["licence"], r["files"])
    return r


def waiting() -> list[Path]:
    d = drop_dir()
    if not d.exists():
        return []
    return sorted(p for p in d.iterdir()
                  if not p.name.startswith(("_", ".")) and (p.is_dir() or p.suffix.lower() == ".zip")
                  and not p.name.endswith(".part"))


def run(who: str = "", cfg=None, say=print) -> list[dict]:
    _setup_log()
    rows = []
    items = waiting()
    if not items:
        say(f"Nothing waiting in {drop_dir()}. Put the downloaded zips (or unpacked folders) there and run it again.")
        return rows
    for item in items:
        say(f"{item.name} …")
        try:
            r = intake_one(item, who=who, cfg=cfg)
        except (IntakeError, library.LibraryError, zipfile.BadZipFile, OSError) as ex:
            r = {"item": str(item), "name": item.name, "verdict": "failed", "licence": str(ex)}
            log.error("could not take %s: %s", item.name, ex)
        say(f"   {'on the shelf: ' + r['shelf'] if r.get('shelf') else r['verdict'] + ': ' + r['licence']}")
        rows.append(r)
    _report(rows)
    return rows


def _report(rows: list[dict]) -> Path:
    d = ROOT / "out" / "reports"
    d.mkdir(parents=True, exist_ok=True)
    p = d / "PACKS_INTAKE.md"
    lines = [f"# Packs taken in, {datetime.now():%Y-%m-%d %H:%M}", "",
             "| Pack | Result | Licence | Files (models / images) |", "|---|---|---|---|"]
    for r in rows:
        res = "on the shelf" if r.get("shelf") else r["verdict"]
        lines.append(f"| {r['name']} | {res} | {r['licence']} | {r.get('files', '')} "
                     f"({r.get('models', '')} / {r.get('images', '')}) |")
    old = p.read_text(encoding="utf-8") if p.exists() else ""
    p.write_text("\n".join(lines) + "\n\n" + old, encoding="utf-8")
    return p


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    if a and a[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    who = a[a.index("--who") + 1] if "--who" in a and a.index("--who") + 1 < len(a) else os.environ.get(
        "FORGE_IDENTITY", "William")
    drop_dir().mkdir(parents=True, exist_ok=True)
    if a and a[0] == "list":
        items = waiting()
        if not items:
            print(f"Nothing waiting in {drop_dir()}.")
        for item in items:
            print(json.dumps(look(item), ensure_ascii=False))
        return 0
    rows = run(who=who)
    return 0 if all(r["verdict"] != "failed" for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
