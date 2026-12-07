"""Material candidates for named surfaces (BUILD 137 Part 3): a few candidates for each surface, made in Filter Forge and
Material Maker, put side by side on one sheet and on the built places that use those surfaces, for a person to pick.

A game lists what it wants in games/<id>/materials/slot_candidates/<name>.json:

    {"places": ["<built place id>", ...],                    the places to show them on (out/places_run/<game>/<id>/)
     "size": 1024, "final_size": 4096,                       candidates are judged at `size`; the picks are made at final_size
     "slots": {"<material name>": {"tile_m": 2.0,            metres a repeat on the place
                                   "candidates": [{"ff": "<filter number>", "preset": 0}, {"mm": "<graph>", "setting": "<state>"}]}},
     "picked": {"<material name>": "ff:<number>" | "mm:<graph>:<state>"}}    filled in by whoever picks

    python -m forge.materials candidates --name <name> [--size N]   make every candidate, show them on the places, the sheet
    python -m forge.materials candidates --name <name> --sheet      only the sheet (and the places), from what is made
    python -m forge.materials candidates --name <name> --final      make the picks again at final_size

The filters and graphs are judged by the pictures they make, never by their names. Each candidate is a job of the
forge's own kinds (ff_channels, mm_material) under this name's batch, run in this window, so the art worker and the
world queue are left alone; what is made already is never made again. The pictures on the places come from Blender on
the processor (forge/threed/blender/slot_preview.py, through forge.blenderrun's turns): candidate k of every surface
together, from where a player stands. The sheet is out/materials/<game>/candidates/<name>/sheet.png, stamped as
candidates, with the report beside it. Nothing here names a game.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from .. import config as cfgmod

SCRIPT = "forge/threed/blender/slot_preview.py"


class CandidatesError(ValueError):
    pass


# ------------------------------------------------------------------------------------------------ the game's list
def spec_path(cfg: dict, game: str, name: str) -> Path:
    return cfgmod.path_of(cfg, "games") / game / "materials" / "slot_candidates" / f"{name}.json"


def load(cfg: dict, game: str, name: str) -> dict:
    p = spec_path(cfg, game, name)
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as ex:
        raise CandidatesError(f"no candidates list at {p} ({ex})")
    if not isinstance(d.get("slots"), dict) or not d["slots"]:
        raise CandidatesError(f"{p.name} names no surfaces (slots)")
    return d


def key(c: dict) -> str:
    if c.get("ff"):
        return f"ff:{c['ff']}"
    if c.get("forge"):
        return f"forge:{c['forge']}:{c.get('setting') or ''}".rstrip(":")
    if c.get("mm"):
        return f"mm:{c['mm']}:{c.get('setting') or ''}".rstrip(":")
    raise CandidatesError(f"a candidate is neither a filter (ff), a graph (mm) nor a forge recipe (forge): {c}")


def _safe(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(s))[:48]


def job_name(name: str, c: dict, size: int) -> str:
    k = key(c).replace(":", "_")
    return _safe(f"cand_{name}_{k}_{size}")


def out_root(cfg: dict, game: str, name: str) -> Path:
    return cfgmod.path_of(cfg, "out") / "materials" / game / "candidates" / name


# ------------------------------------------------------------------------------------------------ the jobs
def _ff_record(cfg: dict, game: str, fid: str) -> dict:
    from . import ffpalette as P
    pl = P.places(cfg, game)
    r = P.load_library(pl).get(str(fid))
    if not r or not r.get("path"):
        raise CandidatesError(f"filter {fid} is not in the installed Filter Forge library")
    if r.get("kind") != "texture":
        raise CandidatesError(f"filter {fid} ({r.get('name')}) is not a texture filter")
    return r


def jobs(cfg: dict, game: str, name: str, spec: dict, size: int, only: list[dict] | None = None) -> list[dict]:
    """One job a candidate (every surface's candidates, or `only` these), at `size` pixels."""
    batch = f"materials/candidates_{name}"
    out, seen = [], set()
    cands = only if only is not None else [c for s in spec["slots"].values() for c in s.get("candidates") or []]
    for c in cands:
        k = key(c)
        if k in seen or c.get("forge"):              # a forge recipe is made here, in numpy, not as a job
            continue
        seen.add(k)
        meta = {"suite": "materials", "category": f"candidates_{name}", "prompt_id": k, "lora": None, "seed": 0}
        if c.get("ff"):
            r = _ff_record(cfg, game, c["ff"])
            seam = list(r.get("seamless") or [])
            preset = int(c.get("preset", r.get("palette_preset", seam[0] if seam else 0)))
            ok = preset in seam
            out.append({"type": "ff_channels", "game": game, "name": job_name(name, c, size), "batch": batch,
                        "filter": r["path"], "preset": preset, "size": [size, size], "seamless": ok, "tileable": ok,
                        "slot_name": "material", "meta": {**meta, "checkpoint": "filter_forge:Library_" + str(c["ff"]),
                                                          "filter_name": r.get("name"), "preset": preset}})
        else:
            out.append({"type": "mm_material", "name": job_name(name, c, size), "batch": batch, "graph": c["mm"],
                        "setting": c.get("setting"), "size": size, "slot_name": _safe(f"{c['mm']}_{c.get('setting') or 'as_is'}"),
                        "meta": {**meta, "checkpoint": "material_maker"}})
    return out


def forge_folder(cfg: dict, c: dict, size: int) -> Path:
    return cfgmod.path_of(cfg, "out") / "materials" / "_forge" / _safe(f"{c['forge']}_{c.get('setting') or 'as_is'}_{size}")


def make_forge(cfg: dict, c: dict, size: int, seed: int = 7) -> dict:
    """A forge recipe (forge/materials/procedural.py) made here, in numpy, seamless."""
    from . import procedural
    folder = forge_folder(cfg, c, size)
    files = procedural.save_set(procedural.make(c["forge"], c.get("setting") or "", size, int(c.get("seed") or seed)),
                                folder, "material")
    (folder / "made.json").write_text(json.dumps({"recipe": c["forge"], "setting": c.get("setting"), "size": size,
                                                  "made_by": "forge/materials/procedural.py (numpy), the forge's own",
                                                  "licence": "the forge's own (its licence)", "files": files}, indent=1),
                                      encoding="utf-8")
    return files


def made(cfg: dict, name: str, c: dict, size: int) -> dict | None:
    """The finished job's channel files for a candidate at a size: {"colour", "normal", "rough", "height", "folder",
    "job"}, or None when it is not made (yet)."""
    if c.get("forge"):
        f = forge_folder(cfg, c, size)
        if not (f / "material.png").is_file():
            return None
        out = {k: str(f / f"material{e}.png") for k, e in (("colour", ""), ("normal", "_n"), ("rough", "_rough"),
                                                            ("height", "_height")) if (f / f"material{e}.png").is_file()}
        out.update(folder=str(f), job=None, tool="the forge (numpy)")
        return out
    jn = job_name(name, c, size)
    done = cfgmod.path_of(cfg, "jobs") / "done"
    hits = sorted(done.glob(f"*-{jn}-*.json"))
    if not hits:
        return None
    jid = hits[-1].stem
    folder = cfgmod.path_of(cfg, "out") / jid
    try:
        job = json.loads(hits[-1].read_text(encoding="utf-8"))
    except (OSError, ValueError):
        job = {}
    slot = job.get("slot_name") or "material"
    files = {"colour": folder / f"{slot}.png", "normal": folder / f"{slot}_n.png", "rough": folder / f"{slot}_rough.png",
             "height": folder / f"{slot}_height.png"}
    if not files["colour"].is_file():
        return None
    out = {k: str(v) for k, v in files.items() if v.is_file()}
    out.update(folder=str(folder), job=jid, tool=((job.get("result") or {}).get("tool") or
                                                   ("Filter Forge" if c.get("ff") else "Material Maker")))
    return out


def make(cfg: dict, game: str, name: str, spec: dict, size: int, final: bool = False, say=print) -> list[dict]:
    """Queue and run, here, every candidate not made yet (or, final=True, the picks at final_size)."""
    from .__main__ import submit_and_run
    if final:
        picked = spec.get("picked") or {}
        if not picked:
            raise CandidatesError("nothing is picked yet: write the picks into the list's 'picked' first")
        by_key = {key(c): c for s in spec["slots"].values() for c in s.get("candidates") or []}
        only = [by_key[k] for k in picked.values() if k in by_key]
        size = int(spec.get("final_size") or 4096)
        js = jobs(cfg, game, name, spec, size, only=only)
    else:
        only = [c for s in spec["slots"].values() for c in s.get("candidates") or []]
        js = jobs(cfg, game, name, spec, size)
    done_forge = set()
    for c in only:
        if c.get("forge") and key(c) not in done_forge and (final or made(cfg, name, c, size) is None):
            say(f"  {key(c)} at {size} px (the forge, numpy) ...")
            make_forge(cfg, c, size)
            done_forge.add(key(c))
    say(f"{len(js)} candidate(s) for '{name}' at {js[0]['size'] if js else size} px "
        "(Filter Forge on the processor; Material Maker waits for the graphics card between two models)")
    return submit_and_run(cfg, js, f"materials/candidates_{name}")


# ------------------------------------------------------------------------------------------------ on the places
def sets_for(cfg: dict, name: str, spec: dict, size: int) -> list[dict]:
    """Set k = candidate k of every surface (a surface whose candidate k is not made is left out of that set)."""
    n = max(len(s.get("candidates") or []) for s in spec["slots"].values())
    out = []
    for k in range(n):
        slots = {}
        for slot, s in spec["slots"].items():
            cs = s.get("candidates") or []
            if k < len(cs):
                m = made(cfg, name, cs[k], size)
                if m:
                    slots[slot] = {"colour": m["colour"], "normal": m.get("normal"), "rough": m.get("rough"),
                                   "tile_m": float(s.get("tile_m") or 2.0)}
        if slots:
            out.append({"label": f"candidate {k + 1}", "slots": slots})
    return out


def show_on_places(cfg: dict, game: str, name: str, spec: dict, size: int, say=print) -> dict:
    """Blender pictures of every set on every place: {place: {"candidate 1": [png, ...], ...}}."""
    from .. import blenderrun
    sets = sets_for(cfg, name, spec, size)
    res: dict = {}
    if not sets:
        say("  nothing is made yet to show on the places")
        return res
    od = out_root(cfg, game, name)
    od.mkdir(parents=True, exist_ok=True)
    sp = od / "sets.json"
    sp.write_text(json.dumps(sets, indent=1), encoding="utf-8")
    runs = cfgmod.path_of(cfg, "out") / "places_run" / game
    for place in spec.get("places") or []:
        blend, stage = runs / place / f"{place}.blend", runs / place / "stage.json"
        if not blend.is_file() or not stage.is_file():
            say(f"  {place}: not built (no .blend or stage.json) - left out")
            continue
        say(f"  {place}: {len(sets)} set(s) in Blender on the processor ...")
        st = blenderrun.start(SCRIPT, blend=str(blend), args=["--sets", str(sp), "--stage", str(stage), "--views", "2",
                                                              "--samples", "24"],
                              name=f"candidates_{name}_{place}", who="materials candidates", cfg=cfg, wait=True, minutes=45)
        folder = Path(st.get("folder") or (blenderrun.runs_dir(cfg) / st.get("id", "")))
        pics = {}
        for s in sets:
            stem = re.sub(r"[^a-z0-9]+", "_", s["label"].lower()).strip("_")
            pics[s["label"]] = [str(p) for p in sorted(folder.glob(f"{stem}_v*.png"))]
        res[place] = pics
        if not any(pics.values()):
            say(f"  {place}: Blender made no pictures - see {folder / 'log.txt'}")
    return res


# ------------------------------------------------------------------------------------------------ the sheet
def _label_of(cfg: dict, game: str, c: dict) -> str:
    if c.get("ff"):
        try:
            return f"FF {c['ff']} {_ff_record(cfg, game, c['ff']).get('name') or ''}".strip()
        except CandidatesError:
            return f"FF {c['ff']}"
    if c.get("forge"):
        return f"Forge {c['forge']} ({c.get('setting') or 'as is'})"
    return f"MM {c['mm']} ({c.get('setting') or 'as is'})"


def _palette_thumb(cfg: dict, game: str, c: dict) -> Path | None:
    if not c.get("ff"):
        return None
    try:
        from . import ffpalette as P
        return P.thumb_file(cfg, game, str(c["ff"]))
    except Exception:  # noqa: BLE001 - a sheet never fails for want of a preview
        return None


def brightest(files: list[str]):
    """Of a set's pictures from the place, the one that shows most (the best lit): a view into a dark shaft says little."""
    from PIL import Image, ImageStat
    ims = [Image.open(f).convert("RGB") for f in files]
    return max(ims, key=lambda im: ImageStat.Stat(im.convert("L")).mean[0])


def sheet(cfg: dict, game: str, name: str, spec: dict, size: int, places: dict | None = None) -> Path:
    from PIL import Image, ImageDraw, ImageFont
    try:
        font = ImageFont.truetype("arial.ttf", 15)
        big = ImageFont.truetype("arial.ttf", 22)
    except OSError:
        font = big = ImageFont.load_default()
    cell, strip, pad = 240, 40, 12
    slots = list(spec["slots"].items())
    ncol = max(len(s.get("candidates") or []) for _, s in slots)
    lab_w = 170
    W = lab_w + ncol * (cell + pad) + pad
    place_rows = [(p, pics) for p, pics in (places or {}).items() if any(pics.values())]
    pw = (W - pad * (ncol + 1)) // max(1, ncol)
    ph = int(pw * 450 / 720)
    H = 60 + len(slots) * (cell + strip + 34 + pad) + len(place_rows) * (ph + 40) + 50
    img = Image.new("RGB", (W, H), (24, 24, 26))
    d = ImageDraw.Draw(img)
    d.text((pad, 14), f"{name}: candidates for each surface - a person picks one a row (not the game yet)", fill=(240, 220, 120), font=big)
    y = 60
    for slot, s in slots:
        d.text((pad, y + cell // 2 - 10), slot, fill=(230, 230, 230), font=font)
        d.text((pad, y + cell // 2 + 10), f"{s.get('tile_m', 2.0)} m a repeat", fill=(160, 160, 160), font=font)
        for k, c in enumerate(s.get("candidates") or []):
            x = lab_w + pad + k * (cell + pad)
            m = made(cfg, name, c, size)
            if m:
                img.paste(Image.open(m["colour"]).convert("RGB").resize((cell, cell)), (x, y))
                sx = 0
                for ch in ("rough", "normal", "height"):
                    if m.get(ch):
                        img.paste(Image.open(m[ch]).convert("RGB").resize((cell // 3, strip)), (x + sx, y + cell))
                    sx += cell // 3
            else:
                d.rectangle([x, y, x + cell, y + cell + strip], fill=(60, 60, 64))
                thumb = _palette_thumb(cfg, game, c)
                if thumb:                              # the filter's palette picture, until its full render is made
                    img.paste(Image.open(thumb).convert("RGB").resize((cell, cell)), (x, y))
                    d.text((x + 6, y + cell + 12), "palette picture - not rendered yet", fill=(220, 170, 90), font=font)
                else:
                    d.text((x + 10, y + cell // 2), "not made yet", fill=(200, 120, 120), font=font)
            d.text((x, y + cell + strip + 4), f"{k + 1}. {_label_of(cfg, game, c)}"[:34], fill=(220, 220, 220), font=font)
            if (spec.get("picked") or {}).get(slot) == key(c):
                d.rectangle([x - 3, y - 3, x + cell + 3, y + cell + strip + 3], outline=(90, 220, 90), width=3)
        y += cell + strip + 34 + pad
    d.text((lab_w + pad, y - 4), "below: rough · normal · height under each picture; then candidate k of every surface together, on each place",
           fill=(150, 150, 150), font=font)
    y += 18
    for place, pics in place_rows:
        d.text((pad, y + ph // 2), place, fill=(230, 230, 230), font=font)
        for k in range(ncol):
            lst = pics.get(f"candidate {k + 1}") or []
            x = lab_w + pad + k * (cell + pad)
            if lst:
                im = brightest(lst)
                img.paste(im.resize((cell, int(cell * im.height / im.width))), (x, y))
        y += int(cell * 450 / 720) + 40
    d.text((pad, H - 32), f"made {time.strftime('%Y-%m-%d %H:%M')} · Filter Forge renders and forge recipes at {size} px · "
                          "candidates only: nothing here is in the game", fill=(150, 150, 150), font=font)
    od = out_root(cfg, game, name)
    od.mkdir(parents=True, exist_ok=True)
    p = od / "sheet.png"
    img.save(p)
    return p


def report(cfg: dict, game: str, name: str, spec: dict, size: int, sheet_path: Path, places: dict) -> Path:
    lines = [f"# {name}: material candidates ({time.strftime('%Y-%m-%d %H:%M')})", "", f"Sheet: `{sheet_path}`", ""]
    for slot, s in spec["slots"].items():
        lines.append(f"## {slot} ({s.get('tile_m', 2.0)} m a repeat)")
        for k, c in enumerate(s.get("candidates") or []):
            m = made(cfg, name, c, size)
            lines.append(f"{k + 1}. `{key(c)}` {_label_of(cfg, game, c)} — " + (f"made: `{m['folder']}`" if m else "not made yet"))
        lines.append("")
    for place, pics in (places or {}).items():
        lines.append(f"- on {place}: " + ", ".join(f"{lab}: {len(v)} picture(s)" for lab, v in pics.items()))
    lines += ["", "To pick: write each surface's choice into the list's `picked` (\"ff:<number>\" or \"mm:<graph>:<state>\"), "
              "then `candidates --name " + name + " --final` makes the picks at the final size."]
    p = out_root(cfg, game, name) / "REPORT.md"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p


def run(cfg: dict, game: str, name: str, size: int | None = None, sheet_only: bool = False, final: bool = False,
        say=print) -> dict:
    spec = load(cfg, game, name)
    size = int(size or spec.get("size") or 1024)
    rows = []
    if not sheet_only:
        rows = make(cfg, game, name, spec, size, final=final, say=say)
    if final:
        return {"rows": rows}
    places = show_on_places(cfg, game, name, spec, size, say=say)
    sp = sheet(cfg, game, name, spec, size, places)
    rp = report(cfg, game, name, spec, size, sp, places)
    say(f"Sheet: {sp}\nReport: {rp}")
    return {"rows": rows, "sheet": str(sp), "report": str(rp), "places": places}
