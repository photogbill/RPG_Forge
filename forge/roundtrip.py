"""The round trip: a picture, a texture or a model's colour map goes out to a program on this computer, the person edits it
by hand and saves, and the forge takes it back as a NEW try beside the old one, with its record (BUILD 116 Part 2).

    python -m forge.roundtrip out picture <job id>  [--tool photoshop]     hand a finished picture out (and open it)
    python -m forge.roundtrip out texture <path>    [--tool photoshop]     any picture file under the forge's folder
    python -m forge.roundtrip out model   <try id>  [--tool photoshop]     a 3D try's colour map(s)
    python -m forge.roundtrip scan                                         take back everything saved since
    python -m forge.roundtrip list

Where it all lives: out/roundtrip/<id>/
    roundtrip.json    what went out (kind, source, the program, md5 of every working copy as handed out), every take-back
    work/             the working copies — never the original. Save here (same name, or Save As any name, .png .psd .tif .jpg)
    taken/            a copy of every save that was taken back, numbered. Nothing the person saved is replaced or tidied away
    README.txt        the same in plain words

What a take-back makes:
  * a picture or a texture -> a finished job of type `roundtrip_in` (it shows in Art -> Review & approve beside the
    one it came from, for the same wanted item), its prov.json saying "edited by <the person> in <program>", the source's
    licence lines plus the program's line from the person's own tool register (models/licences.json — handoff_tool_add.bat);
  * a model -> a copy of its .glb (and of its moving copy) with the painted map packed back in, the usual geometry checks
    run on the copy, and a new try in Review's 3D models section with the same record. The mesh is never changed.

A save is taken once it has sat still for SETTLE seconds (a program writes a big file in pieces). The same bytes are
never taken twice; a later save is another new try. Nothing here names a game or a product: a program is described by
the `tool` record its caller passes (forge/plugins/photoshop, forge/plugins/craft).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

from . import config as cfgmod
from .log import get

log = get("roundtrip")

KINDS = ("picture", "texture", "model")
BACK_EXTS = (".png", ".psd", ".tif", ".tiff", ".jpg", ".jpeg", ".webp", ".bmp")
SETTLE = 3.0                      # seconds a saved file must sit unchanged before it is taken
JOB_TYPE = "roundtrip_in"
ASPECT_TOLERANCE = 0.01


class RoundTripError(Exception):
    pass


# ------------------------------------------------------------------------------------------------ small helpers
def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def md5(p: Path) -> str:
    h = hashlib.md5()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _read(p: Path, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _write(p: Path, d) -> None:
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, p)


def _slug(s: str, n: int = 40) -> str:
    return (re.sub(r"[^A-Za-z0-9_\-]+", "_", str(s or "")).strip("_") or "thing")[:n]


def base(cfg: dict) -> Path:
    return cfgmod.path_of(cfg, "out") / "roundtrip"


def _rel(cfg: dict, p: Path) -> str:
    root = Path(cfg.get("_root") or cfgmod.ROOT)
    try:
        return Path(p).resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return str(p)


def _abs(cfg: dict, rel: str) -> Path:
    q = Path(str(rel))
    return q if q.is_absolute() else Path(cfg.get("_root") or cfgmod.ROOT) / q


def person() -> str:
    """Whose hand: the person signed in at this computer's Workbench (local/suite.json), never an assistant."""
    try:
        from .suite import settings
        who = settings.identity()
        if who and not settings.is_assistant(who):
            return who
    except Exception:  # noqa: BLE001
        pass
    return "the person"


def provenance_line(tool: dict, who: str | None = None) -> str:
    return f"{tool.get('verb') or 'edited'} by {who or person()} in {tool.get('name') or tool.get('key')}"


def _open_image(p: Path):
    from PIL import Image
    im = Image.open(p)
    im.load()                     # a .psd opens as its composite (Photoshop's "maximize compatibility", on by default)
    return im


# ------------------------------------------------------------------------------------------------ out
def _sources_picture(cfg: dict, ref: str) -> tuple[list[Path], dict]:
    from .handoff import find_main
    done = cfgmod.path_of(cfg, "jobs") / "done" / f"{ref}.json"
    job = _read(done, None)
    if job is None or job.get("tombstone"):
        raise RoundTripError(f"no finished picture job {ref!r} (looked for {done.name} in jobs/done)")
    od = cfgmod.path_of(cfg, "out") / ref
    main = find_main(od, job)
    if main is None:
        raise RoundTripError(f"job {ref} has no picture in {_rel(cfg, od)}")
    meta = {"job": ref, "name": job.get("name"), "game": job.get("game"), "batch": job.get("batch"),
            "wanted": job.get("_wanted") or (job.get("meta") or {}).get("wanted") or
                      (f"@{job['batch']}/{job['name']}" if job.get("batch") and job.get("name") else None),
            "file": _rel(cfg, main)}
    return [main], meta


def _sources_texture(cfg: dict, ref: str) -> tuple[list[Path], dict]:
    p = _abs(cfg, ref)
    root = Path(cfg.get("_root") or cfgmod.ROOT).resolve()
    try:
        p.resolve().relative_to(root)
    except ValueError:
        raise RoundTripError(f"{ref} is outside the forge's folder — copy it in first (the forge only edits its own copies)")
    if not p.is_file() or p.suffix.lower() not in BACK_EXTS:
        raise RoundTripError(f"{ref} is not a picture file the forge can read")
    return [p], {"file": _rel(cfg, p), "name": p.stem}


def model_glbs(cfg: dict, t: dict) -> list[str]:
    """The .glb files of a try that carry its colour map: the made model, and the moving copy (a body's skeleton and
    motions), each once."""
    st = t.get("steps") or {}
    out = []
    for k in ((st.get("motions") or {}).get("moves"), (st.get("motions") or {}).get("still"), (st.get("body") or {}).get("model")):
        if k and k not in out and _abs(cfg, k).exists():
            out.append(k)
    return out


def _sources_model(cfg: dict, gid: str, ref: str, work: Path) -> tuple[list[Path], dict]:
    from .suite import threed
    from .threed.meshio import Glb
    try:
        t = threed.load_try(cfg, gid, ref)
    except Exception as e:  # noqa: BLE001
        raise RoundTripError(f"no 3D try {ref!r} ({e})")
    glbs = model_glbs(cfg, t)
    if not glbs:
        raise RoundTripError(f"try {ref} has no model file yet")
    g = Glb.load(_abs(cfg, glbs[0]))
    maps, files = [], []
    for mi, mat in enumerate(g.j.get("materials") or []):
        ref_t = (mat.get("pbrMetallicRoughness") or {}).get("baseColorTexture")
        if not ref_t or any(m["texture"] == int(ref_t["index"]) for m in maps):
            continue
        img = g.texture_image(mat, "baseColorTexture")
        name = f"{_slug(t.get('who'))}__colour_{len(maps) + 1}.png"
        img.save(work / name, "PNG")
        maps.append({"texture": int(ref_t["index"]), "material": mi, "file": name, "size": list(img.size),
                     "mode": img.mode})
        files.append(work / name)
    if not maps:
        raise RoundTripError(f"try {ref}'s model has no colour map to paint (no baseColorTexture)")
    return files, {"try": ref, "who": t.get("who"), "who_name": t.get("who_name"), "kind": t.get("kind"), "glbs": glbs,
                   "maps": maps}


def hand_out(cfg: dict, gid: str, kind: str, ref: str, tool: dict, who: str | None = None) -> dict:
    """Make the working copy and the record. Returns the record (with its id and the working files' paths)."""
    if kind not in KINDS:
        raise RoundTripError(f"a round trip is one of {', '.join(KINDS)}, not {kind!r}")
    stamp = f"{datetime.now():%m%d_%H%M%S}"
    rid = f"{_slug(tool.get('key'), 16)}-{_slug(ref.rsplit('/', 1)[-1].rsplit(chr(92), 1)[-1], 40)}-{stamp}"
    d = base(cfg) / rid
    n = 1
    while d.exists():
        n += 1
        d = base(cfg) / f"{rid}-{n}"
    rid = d.name
    work = d / "work"
    work.mkdir(parents=True)
    (d / "taken").mkdir()
    if kind == "model":
        files, src = _sources_model(cfg, gid, ref, work)
    else:
        origs, src = (_sources_picture if kind == "picture" else _sources_texture)(cfg, ref)
        files = []
        for o in origs:
            name = f"{_slug(src.get('name') or o.stem)}{o.suffix.lower()}"
            shutil.copyfile(o, work / name)          # the working copy; the original is never opened by the program
            files.append(work / name)
            with _open_image(o) as im:
                src["size"], src["mode"] = list(im.size), im.mode
    rec = {"id": rid, "kind": kind, "ref": ref, "game": gid, "tool": tool, "source": src, "created": _now(),
           "by": who or person(), "state": "open", "work": _rel(cfg, work), "taken": [], "seen": {}}
    opens = files
    hooks = _hooks(tool)
    if hooks is not None and hasattr(hooks, "prepare"):      # a program that wants its own project file (TextureCraft)
        opens = list(hooks.prepare(cfg, rec, work, files))
        files = files + [f for f in opens if f not in files]
    rec["handed"] = {f.name: {"md5": md5(f), "mtime": f.stat().st_mtime} for f in files}
    rec["files"] = [_rel(cfg, f) for f in files]
    rec["open"] = [_rel(cfg, f) for f in opens]
    _write(d / "roundtrip.json", rec)
    (d / "README.txt").write_text(README.format(name=tool.get("name") or tool.get("key"), work=work, files="\n".join(
        f"  {f.name}" for f in files), kind=kind, ref=ref), encoding="utf-8", newline="\r\n")
    log.info("roundtrip out %s: %s %s -> %s (%s)", rid, kind, ref, tool.get("key"), ", ".join(f.name for f in files))
    return {**rec, "dir": _rel(cfg, d), "paths": [str(f) for f in opens]}


README = """A round trip to {name}

Edit the file(s) below in {name} and save them where they are:
{files}
in
  {work}

Save with the same name, or Save As any name in this same folder (.png .psd .tif .jpg). The forge takes every save back
by itself as a new try beside the old one ({kind} {ref}), with the line "edited by ... in {name}". Nothing you save is
ever replaced: a second save is a second try. The original was never handed out — this is a copy.
"""


# ------------------------------------------------------------------------------------------------ back
def records(cfg: dict, state: str | None = None) -> list[dict]:
    out = []
    b = base(cfg)
    if not b.is_dir():
        return out
    for p in sorted(b.glob("*/roundtrip.json"), reverse=True):
        r = _read(p, None)
        if r and (state is None or r.get("state") == state):
            out.append(r)
    return out


def load(cfg: dict, rid: str) -> dict:
    if not re.match(r"^[A-Za-z0-9_\-]+$", rid or ""):
        raise RoundTripError("no such round trip")
    r = _read(base(cfg) / rid / "roundtrip.json", None)
    if r is None:
        raise RoundTripError(f"no round trip {rid}")
    return r


def saves(cfg: dict, rec: dict, now: float | None = None) -> list[Path]:
    """Files in work/ that are new saves: changed from what went out, settled, and not taken before (by their bytes)."""
    now = time.time() if now is None else now
    work = _abs(cfg, rec["work"])
    taken = {t["md5"] for t in rec.get("taken") or []}
    seen = rec.setdefault("seen", {})
    exts = BACK_EXTS + tuple(x.lower() for x in (rec.get("tool") or {}).get("back_exts") or ())
    out = []
    for p in sorted(work.iterdir()) if work.is_dir() else []:
        if not p.is_file() or p.suffix.lower() not in exts or p.name.endswith((".tmp", ".part")):
            continue
        st = p.stat()
        if now - st.st_mtime < SETTLE:
            continue
        key = f"{st.st_size}:{st.st_mtime}"
        if seen.get(p.name, {}).get("key") == key:          # read before, unchanged since
            if seen[p.name].get("md5") in taken or seen[p.name].get("same"):
                continue
        h = md5(p)
        same = (rec["handed"].get(p.name) or {}).get("md5") == h
        seen[p.name] = {"key": key, "md5": h, "same": same}
        if same or h in taken:
            continue
        out.append(p)
    return out


def _target_for(rec: dict, p: Path) -> dict | None:
    """Which handed-out picture a save belongs to: its own name, else the name it starts with, else the only one."""
    if rec["kind"] != "model":
        return {"size": rec["source"].get("size")}
    maps = rec["source"]["maps"]
    stem = p.stem.lower()
    for m in maps:
        if stem == Path(m["file"]).stem.lower():
            return m
    for m in sorted(maps, key=lambda m: -len(m["file"])):
        if stem.startswith(Path(m["file"]).stem.lower()):
            return m
    return maps[0] if len(maps) == 1 else None


def _fit(im, size, notes: list, name: str):
    from PIL import Image
    if not size or list(im.size) == list(size):
        return im
    w, h = im.size
    tw, th = size
    if abs((w / h) - (tw / th)) / (tw / th) > ASPECT_TOLERANCE:
        raise RoundTripError(f"{name} is {w}x{h}, a different shape from the {tw}x{th} that went out — not taken. Save it "
                             f"at {tw}x{th} (or the same shape) and it is taken")
    notes.append(f"{name} came back {w}x{h}; scaled to {tw}x{th}")
    return im.resize((tw, th), Image.LANCZOS)


def take_back(cfg: dict, rid: str, run_job=None, now: float | None = None, who: str | None = None) -> dict:
    """Take every new save of one round trip back. Returns {"taken": [...], "notes": [...], "errors": [...]}.
    `who`: whose edit it was when not the person's hand (an assistant driving the program: "edited by Claude Opus in ...")."""
    d = base(cfg) / rid
    rec = load(cfg, rid)
    found = saves(cfg, rec, now)
    rec["_line"] = provenance_line(rec["tool"], who)
    report = {"id": rid, "taken": [], "notes": [], "errors": []}
    for p in found:
        n = len(rec.get("taken") or []) + 1
        h = md5(p)
        keep = d / "taken" / f"{n:02d}_{p.name}"
        shutil.copy2(p, keep)                           # exactly what was saved, kept
        entry = {"n": n, "file": p.name, "kept": _rel(cfg, keep), "md5": h, "at": _now(), "line": rec["_line"]}
        try:
            pics = [(p, keep)]
            if p.suffix.lower() not in BACK_EXTS:            # the program's own project: its hook turns it into pictures
                hooks = _hooks(rec["tool"])
                if hooks is None or not hasattr(hooks, "convert"):
                    raise RoundTripError(f"{p.name}: the forge cannot read this file — export a picture into the work folder")
                conv = hooks.convert(cfg, rec, keep, d / "converted" / f"{n:02d}")
                pics = [(q, q) for q in conv]
                entry["converted"] = [_rel(cfg, q) for q in conv]
            for src_p, kept in pics:
                if rec["kind"] == "model":
                    entry.update(_back_model(cfg, rec, src_p, kept, n, report["notes"]))
                else:
                    entry.update(_back_picture(cfg, rec, kept, n, report["notes"], run_job))
            report["taken"].append(entry)
        except Exception as e:  # noqa: BLE001 — a bad save is said plainly; the round trip stays open for the next save
            entry["error"] = f"{type(e).__name__}: {e}"
            report["errors"].append(f"{p.name}: {e}")
            log.warning("roundtrip %s: %s not taken back: %s", rid, p.name, e)
        rec.setdefault("taken", []).append(entry)
    if found:
        rec["state"] = "open"
        rec["last_back"] = _now()
    rec.pop("_line", None)
    _write(d / "roundtrip.json", rec)
    for t in report["taken"]:
        log.info("roundtrip back %s: %s -> %s", rid, t["file"], t.get("job") or t.get("try"))
    return report


def scan(cfg: dict, run_job=None) -> dict:
    """Every open round trip, once. What the Workbench calls while its page is open, and the connector's status."""
    out = {"taken": [], "errors": [], "open": 0}
    for rec in records(cfg, "open"):
        out["open"] += 1
        try:
            r = take_back(cfg, rec["id"], run_job)
        except Exception as e:  # noqa: BLE001
            out["errors"].append(f"{rec['id']}: {e}")
            continue
        out["taken"] += r["taken"]
        out["errors"] += r["errors"]
    return out


def close(cfg: dict, rid: str, who: str) -> dict:
    """Stop watching a round trip (nothing is deleted; its folder and every save stay)."""
    rec = load(cfg, rid)
    rec["state"] = "closed"
    rec["closed"] = {"by": who, "at": _now()}
    _write(base(cfg) / rid / "roundtrip.json", rec)
    return rec


# ------------------------------------------------------------------------------------------------ back: a picture
def _tool_licence(tool: dict) -> dict:
    """The program's line from the person's own tool register (models/licences.json, kind "outside tool")."""
    from . import handoff
    key = tool.get("licence_key") or tool.get("name")
    rec = handoff.load_tools().get(key or "")
    if rec:
        return {"role": "outside_tool", "file": key, "license": rec.get("license"), "commercial_ok": rec.get("commercial_ok"),
                **({"condition": rec["licence_condition"]} if rec.get("licence_condition") else {})}
    return {"role": "outside_tool", "file": key, "license": f"licence not on file — record \"{key}\" with handoff_tool_add.bat",
            "commercial_ok": None}


def _back_picture(cfg: dict, rec: dict, keep: Path, n: int, notes: list, run_job=None) -> dict:
    src = rec["source"]
    with _open_image(keep) as im:
        _fit(im, src.get("size"), notes, keep.name)        # refuse a wrong shape before a job is made
    job = {"type": JOB_TYPE, "name": f"{src.get('name') or 'picture'}_edit{n}", "batch": f"roundtrip/{rec['id']}",
           "input": _rel(cfg, keep), "roundtrip": rec["id"], "n": n, "tool": rec["tool"].get("name"),
           "line": rec.get("_line") or provenance_line(rec["tool"]), "target": src.get("size"), "priority": 50,
           **({"source_job": src["job"]} if src.get("job") else {"source_file": src.get("file")}),
           **({"game": src["game"]} if src.get("game") else {}),
           **({"_wanted": src["wanted"]} if src.get("wanted") else {})}
    jid = (run_job or run_own_job)(cfg, job)
    return {"job": jid}


def run_own_job(cfg: dict, job: dict, wait: float = 120.0) -> str:
    """Queue one job of a plug-in type and run it in this process (the art worker may take it first: then wait for it to
    finish). A failure fails that job only, with its reason in jobs/failed/, and is raised to the caller."""
    from .queue import Queue
    from .jobs.common import Context
    from . import schema
    from .plugins import load as load_plugins
    handlers = load_plugins(schema.JOB_TYPES)
    if job["type"] not in handlers:
        raise RoundTripError(f"job type {job['type']} is not loaded (forge/plugins) — the forge's log says why")
    q = Queue(cfgmod.path_of(cfg, "jobs"), cfgmod.path_of(cfg, "out"))
    jid = q.submit(job)
    got = q.claim(lambda j: j.get("id") == jid)
    if got is None:                                       # the worker took it: it runs the same handler
        t0 = time.time()
        while time.time() - t0 < wait:
            if (cfgmod.path_of(cfg, "jobs") / "done" / f"{jid}.json").exists():
                return jid
            if (cfgmod.path_of(cfg, "jobs") / "failed" / f"{jid}.json").exists():
                raise RoundTripError(f"job {jid} failed — jobs/failed/{jid}.json says why")
            time.sleep(1)
        return jid
    _, j = got
    j = schema.with_defaults(j)
    ctx = Context(cfg=cfg, palettes_dir=cfgmod.path_of(cfg, "palettes"), root=Path(cfg.get("_root") or cfgmod.ROOT))
    try:
        res = handlers[j["type"]](j, ctx, q.out_dir(jid)) or {}
        q.finish(jid, result=res)
    except Exception as e:
        import traceback
        q.finish(jid, error=f"{type(e).__name__}: {e}", tb=traceback.format_exc())
        raise
    return jid


def handle_in(job: dict, ctx, out: Path) -> dict:
    """The `roundtrip_in` job: the saved picture as a finished picture, beside the one it came from."""
    from .jobs.common import save_png, write_prov
    from .handoff import find_main
    out = Path(out)
    p = ctx.resolve(job["input"]) if hasattr(ctx, "resolve") else Path(job["input"])
    im = _open_image(p)
    notes: list = []
    im = _fit(im, job.get("target"), notes, p.name)
    im = im.convert("RGBA") if "A" in im.getbands() else im.convert("RGB")
    src_prov, src_main = {}, None
    if job.get("source_job"):
        sd = out.parent / str(job["source_job"])
        src_prov = _read(sd / "prov.json", {}) or {}
        src_main = find_main(sd)
    elif job.get("source_file"):
        src_main = Path(ctx.root) / str(job["source_file"])
        side = src_main.with_name(src_main.stem + ".prov.json")
        src_prov = _read(side, {}) or _read(src_main.parent / "prov.json", {}) or {}
    slot = (src_main.stem if src_main is not None else "picture")
    save_png(im, out / f"{slot}.png")
    rt = _read(Path(ctx.root) / "out" / "roundtrip" / str(job.get("roundtrip")) / "roundtrip.json", {}) or {}
    tool_rec = _tool_licence(rt.get("tool") or {"name": job.get("tool")})
    licences = list(src_prov.get("licences") or []) + [tool_rec]
    ok = all(r.get("commercial_ok") is True for r in licences)
    _side(src_main, im, out, job.get("line") or "edited by hand")
    write_prov(out, job, op=JOB_TYPE, edited=job.get("line"), tool=job.get("tool"), roundtrip=job.get("roundtrip"),
               source_job=job.get("source_job"), source_file=job.get("source_file"), returned=str(job["input"]),
               inputs=[str(src_main)] if src_main else [], licences=licences, commercial_ok=ok, size=list(im.size),
               notes=notes, **({"wanted": job["_wanted"]} if job.get("_wanted") else {}))
    return {"outputs": [f"{slot}.png", "contact.png"], "commercial_ok": ok, "edited": job.get("line"), "notes": notes}


def _side(src_main: Path | None, new, out: Path, line: str) -> None:
    from PIL import Image, ImageDraw
    tiles = []
    if src_main is not None and Path(src_main).exists():
        tiles.append(("before", Image.open(src_main).convert("RGB")))
    tiles.append((line, new.convert("RGB")))
    cw = 640
    rows = [(lab, t.resize((cw, max(1, int(cw * t.size[1] / max(1, t.size[0])))))) for lab, t in tiles]
    h = max(t.size[1] for _, t in rows) + 28
    sheet = Image.new("RGB", (cw * len(rows), h), (24, 24, 28))
    dr = ImageDraw.Draw(sheet)
    for i, (lab, t) in enumerate(rows):
        sheet.paste(t, (i * cw, 28))
        dr.text((i * cw + 8, 7), lab[:90], fill=(235, 235, 235))
    sheet.save(out / "contact.png")


# ------------------------------------------------------------------------------------------------ back: a model
def _back_model(cfg: dict, rec: dict, p: Path, keep: Path, n: int, notes: list) -> dict:
    """Pack the painted map into a copy of every .glb of the try, run the geometry checks, file a new try."""
    from .threed.meshio import Glb
    from .threed import checks
    from .suite import threed
    m = _target_for(rec, p)
    if m is None:
        raise RoundTripError(f"{p.name}: which colour map is it? Save it with the name it went out with "
                             f"({', '.join(x['file'] for x in rec['source']['maps'])})")
    with _open_image(keep) as im0:
        im = _fit(im0, m["size"], notes, p.name)
        im = im.convert(m.get("mode") if m.get("mode") in ("RGB", "RGBA") else ("RGBA" if "A" in im.getbands() else "RGB"))
    d = base(cfg) / rec["id"] / "models"
    d.mkdir(exist_ok=True)
    src = rec["source"]
    made, check_lines, ok_all = {}, [], True
    for rel in src["glbs"]:
        g = Glb.load(_abs(cfg, rel))
        before = g.mesh()
        idx = [i for i, mat in enumerate(g.j.get("materials") or [])
               if int(((mat.get("pbrMetallicRoughness") or {}).get("baseColorTexture") or {}).get("index", -1)) == m["texture"]]
        if not idx:
            notes.append(f"{Path(rel).name}: has no colour map {m['texture']} — left as it was")
            continue
        old = g.texture_image(g.j["materials"][idx[0]], "baseColorTexture")
        if list(old.size) != list(im.size):
            notes.append(f"{Path(rel).name}: its colour map is {old.size[0]}x{old.size[1]}, not {im.size[0]}x{im.size[1]} — left as it was")
            continue
        g.replace_image(m["texture"], im)
        dst = d / f"{Path(rel).stem}__painted_{n}.glb"
        g.save(dst)
        after = Glb.load(dst).mesh()
        if len(after["P"]) != len(before["P"]) or len(after["F"]) != len(before["F"]):
            raise RoundTripError(f"{dst.name}: the mesh changed while the map was packed in — not filed")
        made[rel] = _rel(cfg, dst)
    if not made:
        raise RoundTripError("no model took the painted map: " + "; ".join(notes[-3:]))
    first = next(iter(made.values()))
    res = checks.run(_abs(cfg, first), None, "prop", None, cfg, out_picture=d / f"checks_{n}.png",
                     only=("level", "loose", "glass"))
    line = rec.get("_line") or provenance_line(rec["tool"])
    check_lines = ["painted: " + line] + list(res.get("lines") or [])
    ok_all = bool(res.get("ok", True))
    t = threed.load_try(cfg, rec["game"], src["try"])
    new = json.loads(json.dumps(t))
    tid = f"rt-{_slug(t.get('who'), 30)}-{n}-{datetime.now():%m%d%H%M%S}"
    new.update({"id": tid, "parent": src["try"], "from": "roundtrip", "roundtrip": rec["id"], "created": _now(),
                "t_ns": time.time_ns(), "by": line, "edited": line,
                "checks": check_lines, "check_picture": _rel(cfg, d / f"checks_{n}.png"),
                "review": {"state": "waiting", "by": line, "at": _now(),
                           "note": f"{line}; the mesh is the same as try {src['try']}"
                                   + ("" if ok_all else " — a geometry check says something; look first")}})
    for step in (new.get("steps") or {}).values():         # these files are ours now: nothing refreshes them from a job
        if isinstance(step, dict):
            step.pop("job", None)
            for k in ("model", "moves", "still"):
                if step.get(k) in made:
                    step[k] = made[step[k]]
    keys = list(new.get("licence_keys") or [])
    lic = rec["tool"].get("licence_key") or rec["tool"].get("name")
    if keys is not None and f"tool:{lic}" not in keys:
        new["licence_keys"] = keys + [f"tool:{lic}"]
    new.pop("stage", None)
    new.pop("urls", None)
    threed._save_try(cfg, rec["game"], new)
    return {"try": tid, "models": list(made.values()), "checks_ok": ok_all}


# ------------------------------------------------------------------------------------------------ which program
def tool_record(cfg: dict, key: str) -> dict:
    """The program a round trip goes to, from the forge's tool list (forge/tools/registry.json): its id, the name it goes by
    on the record (the installed version's folder name when the path says it, e.g. "... 2026"), the exe, the licence key in
    the person's own tool register, and the verb of the provenance line ("edited" / "made")."""
    from . import toolsreg
    t = next((x for x in toolsreg.load() if x["id"] == key), None)
    if t is None:
        raise RoundTripError(f"no program {key!r} in forge/tools/registry.json")
    exe = toolsreg.find(t, cfg)
    name = t.get("short_name") or t["name"]
    if exe is not None and t.get("name_from_folder"):
        name = exe.parent.name if exe.parent.name.lower() != "bin" else exe.parent.parent.name
    rt = t.get("roundtrip") or {}
    return {"key": key, "name": name, "exe": str(exe) if exe else None, "verb": rt.get("verb") or "edited",
            "licence_key": rt.get("licence_key") or name, "version": t.get("version") or "",
            **({"hooks": rt["hooks"]} if rt.get("hooks") else {}), **({"back_exts": rt["back_exts"]} if rt.get("back_exts") else {})}


def _hooks(tool: dict):
    """A program's own steps around the round trip (a module with prepare() and/or convert()), named by the tool list."""
    name = (tool or {}).get("hooks")
    if not name:
        return None
    if not str(name).startswith("forge.plugins."):
        raise RoundTripError(f"round-trip steps must live in forge/plugins (not {name})")
    import importlib
    return importlib.import_module(name)


def open_in(cfg: dict, key: str, paths: list[str]) -> str:
    """Open the working copies in the program (a program that is already open takes them as new documents). Windows: the
    program's own exe with the files; elsewhere the files are only shown."""
    tool = tool_record(cfg, key)
    if not tool["exe"]:
        return f"{tool['name']} is not installed where the forge looks (forge/tools/registry.json) — open the files yourself: " + ", ".join(paths)
    if os.name != "nt":
        return f"{tool['name']} is opened on Windows only for now — open these yourself: " + ", ".join(paths)
    import subprocess
    subprocess.Popen([tool["exe"], *paths], close_fds=True)
    log.info("roundtrip: opened %s in %s", ", ".join(paths), tool["exe"])
    return f"Opened in {tool['name']}. Save it where it is; the forge takes it back by itself."


# ------------------------------------------------------------------------------------------------ command line
def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="python -m forge.roundtrip")
    sub = ap.add_subparsers(dest="cmd", required=True)
    o = sub.add_parser("out")
    o.add_argument("kind", choices=KINDS)
    o.add_argument("ref")
    o.add_argument("--tool", default="photoshop")
    o.add_argument("--no-open", action="store_true")
    sub.add_parser("scan")
    sub.add_parser("list")
    a = ap.parse_args(argv)
    cfg = cfgmod.load()
    from .log import setup
    setup(cfgmod.path_of(cfg, "logs"))
    gid = cfgmod.default_game(cfg)
    if a.cmd == "out":
        tool = tool_record(cfg, a.tool)
        r = hand_out(cfg, gid, a.kind, a.ref, tool)
        print(f"Handed out as {r['id']}. Working copy: {', '.join(r['paths'])}")
        if not a.no_open:
            print(open_in(cfg, a.tool, r["paths"]))
    elif a.cmd == "scan":
        r = scan(cfg)
        for t in r["taken"]:
            print(f"taken back: {t['file']} -> {t.get('job') or t.get('try')}")
        for e in r["errors"]:
            print("NOT taken:", e)
        print(f"{r['open']} round trip(s) open, {len(r['taken'])} taken back now.")
    else:
        for rec in records(cfg):
            print(f"{rec['id']:60s} {rec['state']:7s} {rec['kind']:8s} {rec['ref']}  ({len(rec.get('taken') or [])} back)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
