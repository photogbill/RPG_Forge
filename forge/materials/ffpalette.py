"""The Filter Forge palette, as a forge command (BUILD 116 Part 1): one small picture of every texture filter installed,
with its number, so nobody has to screenshot the library — and a tick beside any of them to try it as a full material.

    python -m forge filter-forge palette plan   [--game <id>] [--retry-failed] [--again]   what is rendered already,
                                                                          what is not; the batch of what is not
    python -m forge filter-forge palette render [--game <id>]             render what the plan left (its own window)
    python -m forge filter-forge palette tries  [--game <id>]             render the ticked tries (its own window)
    python -m forge filter-forge palette sheets [--game <id>]             thumbnails, contact sheets, INDEX.md, index.html
    python -m forge filter-forge palette find   [--game <id>]             only count the renders already made
    python -m forge filter-forge palette list   [words] [--category <c>]  search the index
    python -m forge filter-forge palette try <number> [<number> …] [--who "<name>"] [--again]
    python -m forge filter-forge palette status [--game <id>]             the ticked tries and how far each got

Where the batch and the pictures go is the game's: `games/<id>/ff_palette.py` may hold a dict PALETTE (keys as in
DEFAULTS below); without one the defaults hold. Nothing here names a game.

**Found, never made again.** A render is found from the finished jobs' file names alone (`<stamp>-<prefix><number>-<hash>
.json`); only a name not seen before is opened, once, and remembered in `<out>/found.json`. The newest render of a
filter wins (a run with a newer Filter Forge replaces an older one's picture on the page, never its job). `plan` puts
into the batch only what was not found.

**A try** is one `ff_channels` job (BUILD 87: every channel, one preset, one size) at priority `try_priority` (-10: after
everything else in the art queue; the world queue does not use that queue at all). It renders the next time
`palette tries` (ff_palette.bat) runs, or when an art worker reaches it. It arrives in Review like any finished job, with
the version of Filter Forge that rendered it and its licence line in its prov.json. A filter is judged from its picture,
never its name: the page shows the picture; nothing here chooses by name.

Nothing is written outside the forge and the game's own folder; Filter Forge's catalogue files are read, never written.
Everything is logged to logs/ffpalette.log.
"""
from __future__ import annotations

import html
import importlib.util
import json
import logging
import os
import re
import time
from pathlib import Path

from .. import config as cfgmod

log = logging.getLogger("forge.ffpalette")

DEFAULTS = {
    "out": "ref/ff_palette",                       # under the game's forge folder (games/<id>/)
    "batch_file": "batches/ff_palette_all.json",
    "batch": "palette/ff_all",
    "try_batch": "palette/ff_try",
    "prefix": "ffp_",
    "try_prefix": "fftry_",
    "size": 384,
    "try_size": 1024,
    "try_priority": -10,
    "listing": "filter_forge_list.txt",           # in the forge's out/ folder (ff_list_for_claude.bat / ff_palette.bat)
}
ID_RE = re.compile(r"^\d+-\d+$")


class PaletteError(Exception):
    pass


# ------------------------------------------------------------------ where things go (the game's adapter)
def _setup_log(cfg: dict) -> None:
    p = cfgmod.path_of(cfg, "logs") / "ffpalette.log"
    root = logging.getLogger("forge")
    if any(getattr(h, "baseFilename", "") == str(p) for h in root.handlers):
        return
    p.parent.mkdir(parents=True, exist_ok=True)
    h = logging.FileHandler(p, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root.addHandler(h)
    if root.level == logging.NOTSET or root.level > logging.INFO:
        root.setLevel(logging.INFO)


def games_dir(cfg: dict) -> Path:
    try:
        return cfgmod.path_of(cfg, "games")
    except (KeyError, TypeError):
        return cfgmod.ROOT / "games"


def game_dir(cfg: dict, game: str, root: Path | None = None) -> Path:
    if not game or not re.fullmatch(r"[A-Za-z0-9_\-]+", game):
        raise PaletteError(f"not a game id: {game!r}")
    d = (Path(root) / "games" if root else games_dir(cfg)) / game
    if not d.is_dir():
        raise PaletteError(f"there is no games/{game}/ folder in the forge")
    return d


def places(cfg: dict, game: str, root: Path | None = None) -> dict:
    """The palette's places for a game: DEFAULTS, overridden by PALETTE in games/<id>/ff_palette.py when there is one."""
    gd = game_dir(cfg, game, root)
    root = Path(root or cfgmod.ROOT)
    over: dict = {}
    f = gd / "ff_palette.py"
    if f.exists():
        try:
            spec = importlib.util.spec_from_file_location(f"_ffpalette_adapter_{game}", f)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)                     # the game's file defines PALETTE; its __main__ is not run
            over = dict(getattr(mod, "PALETTE", None) or {})
        except Exception as e:  # noqa: BLE001
            raise PaletteError(f"games/{game}/ff_palette.py could not be read: {type(e).__name__}: {e}")
    p = {**DEFAULTS, **{k: v for k, v in over.items() if k in DEFAULTS}}
    p["game"] = game
    p["root"] = root
    p["out_dir"] = gd / p["out"]
    p["batch_path"] = gd / p["batch_file"]
    p["listing_path"] = cfgmod.path_of(cfg, "out") / p["listing"]
    return p


# ------------------------------------------------------------------ the filters installed
def library(cfg: dict, pl: dict) -> list[dict]:
    """Every filter: from the forge's listing file when there is one (what `filter-forge list --all` printed), else read
    from the folders themselves. The same filter in two folders is listed once (the first)."""
    rows: list[dict] = []
    listing = pl["listing_path"]
    if listing.exists():
        folder = None
        for line in open(listing, encoding="utf-8", errors="replace"):
            m = re.match(r"^(\S.*?):\s+([A-Za-z]:\\.*?|/.*?)\s+\(\d+ filters\)", line)
            if m:
                folder = m.group(2)
                continue
            m = re.match(r"\s+(Library_(\d+)-(\d+))\.ffxml\s+(\w+)\s+(\d+) presets\s+seamless: (\[.*?\]|-)\s+(.*)$", line)
            if m and folder:
                sep = "\\" if "\\" in folder else "/"
                rows.append({"id": f"{m.group(2)}-{m.group(3)}", "family": int(m.group(2)), "kind": m.group(4),
                             "presets": int(m.group(5)), "seamless": json.loads(m.group(6)) if m.group(6) != "-" else [],
                             "name": m.group(7).strip(), "path": folder + sep + m.group(1) + ".ffxml"})
    else:
        from ..night3b import ffdriver
        for _where, items in ffdriver.list_filters(cfg).items():
            for r in items:
                m = re.match(r"Library_(\d+)-(\d+)\.ffxml$", r["file"])
                if m:
                    rows.append({"id": f"{m.group(1)}-{m.group(2)}", "family": int(m.group(1)), "kind": r["kind"],
                                 "presets": r["presets"], "seamless": r["seamless_presets"], "name": r["name"], "path": r["path"]})
    seen, out = set(), []
    for r in rows:
        if r["id"] not in seen:
            seen.add(r["id"])
            out.append(r)
    return out


def catalogue_files(name: str) -> list[Path]:
    """Filter Forge's own catalogue files (read only), newest version first."""
    places_ = []
    if os.environ.get("APPDATA"):
        places_ += sorted(Path(os.environ["APPDATA"]).glob("Filter Forge */System/" + name), reverse=True)
    for pf in (os.environ.get("ProgramFiles"), os.environ.get("ProgramW6432")):
        if pf:
            places_ += sorted(Path(pf).glob("Filter Forge */Resources/System/" + name), reverse=True)
    return [p for p in places_ if p.exists()]


def enrich(rows: list[dict], files=catalogue_files) -> str:
    notes = []
    cats, fam = {}, {}
    for p in files("LibraryStructure.xml"):
        try:
            s = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for name, cid in re.findall(r'<Category name-en="([^"]+)" id="(\d+)" group="1"/>', s):
            cats.setdefault(cid, name)
        for fid, cid, award, pick in re.findall(r'<Family id="(\d+)" category="(\d+)"[^>]*?award_status="(\w+)" editor_pick="(\w+)"', s):
            fam.setdefault(int(fid), (cid, award == "true", pick == "true"))
        notes.append(f"categories from {p}")
    info = {}
    for p in files("CachedInfos.xml"):
        try:
            s = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for tag in re.findall(r"<Info [^>]*?/>", s):
            a = dict(re.findall(r'([\w\-]+)="([^"]*)"', tag))
            if a.get("id", "").startswith("Library_"):
                info.setdefault(a["id"][8:], a)
        notes.append(f"keywords from {p}")
    for r in rows:
        cid, award, pick = fam.get(r["family"], (None, False, False))
        r["category"] = cats.get(cid, "Uncategorised") if cid else "Uncategorised"
        r["award"], r["editors_pick"] = award, pick
        a = info.get(r["id"], {})
        r["author"] = html.unescape(a.get("author", ""))
        r["keywords"] = html.unescape(a.get("keywords-en", ""))
        r["description"] = html.unescape(a.get("description-en", ""))
    return "; ".join(notes) or "Filter Forge's own catalogue files were not readable: no categories or keywords"


def load_library(pl: dict) -> dict[str, dict]:
    f = pl["out_dir"] / "library.json"
    try:
        return {r["id"]: r for r in json.loads(f.read_text(encoding="utf-8"))["filters"]}
    except (OSError, ValueError, KeyError):
        return {}


# ------------------------------------------------------------------ what is rendered already
def _name_of(stem: str) -> str:
    parts = stem.split("-")
    return "-".join(parts[2:-1]) if len(parts) >= 4 else ""


def found(cfg: dict, pl: dict, prefix: str | None = None, sub: str = "done") -> dict[str, dict]:
    """{filter number: {job, picture, tool, at}} for every finished render of the palette (or of the tries, with
    prefix=try_prefix). From the file names in jobs/<sub>/; a job is opened only the first time it is seen, and what it
    said is kept in <out>/found.json. The newest render of a filter wins."""
    prefix = prefix or pl["prefix"]
    jobs = cfgmod.path_of(cfg, "jobs") / sub
    outd = cfgmod.path_of(cfg, "out")
    cache_f = pl["out_dir"] / ("found.json" if prefix == pl["prefix"] else f"found_{prefix.strip('_')}.json")
    try:
        cache = json.loads(cache_f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    stems = sorted(f.stem for f in jobs.glob(f"*-{prefix}*.json"))
    best: dict[str, dict] = {}
    opened = 0
    for stem in stems:
        name = _name_of(stem)
        if not name.startswith(prefix):
            continue
        fid = name[len(prefix):]
        if not ID_RE.match(fid):
            continue
        rec = cache.get(stem)
        if rec is None:
            opened += 1
            rec = {"fid": fid, "picture": None, "tool": None}
            try:
                d = json.loads((jobs / f"{stem}.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                d = {}
            if d.get("batch") not in (pl["batch"], pl["try_batch"]) or d.get("tombstone"):
                rec["skip"] = "another batch" if d else "unreadable"
            else:
                res = d.get("result") or {}
                outs = [o for o in (res.get("outputs") or []) if str(o).endswith(".png")]
                pic = outs[0] if outs else None
                rec.update({"picture": f"{stem}/{pic}" if pic else None, "tool": res.get("tool"),
                            "licence_line": res.get("licence_line"), "at": d.get("finished_at"),
                            "true_channels": res.get("true_channels")})
            cache[stem] = rec
        if rec.get("skip") or not rec.get("picture"):
            continue
        if not (outd / rec["picture"]).exists():
            continue
        best[fid] = {**rec, "job": stem}                     # stems sort by time: the last one seen is the newest
    if opened:
        cache_f.parent.mkdir(parents=True, exist_ok=True)
        tmp = cache_f.with_suffix(".tmp")
        tmp.write_text(json.dumps(cache, indent=0, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, cache_f)
        log.info("ffpalette: %s opened %d new job file(s) of %d with %s", pl["game"], opened, len(stems), prefix)
    return best


def queued(cfg: dict, prefix: str) -> dict[str, str]:
    """{filter number: 'waiting' | 'running'} for jobs not finished yet (file names only)."""
    out = {}
    for sub, word in (("pending", "waiting"), ("running", "running"), ("paused", "paused")):
        for f in (cfgmod.path_of(cfg, "jobs") / sub).glob(f"*-{prefix}*.json"):
            n = _name_of(f.stem)
            if n.startswith(prefix) and ID_RE.match(n[len(prefix):]):
                out[n[len(prefix):]] = word
    return out


# ------------------------------------------------------------------ plan
def palette_job(pl: dict, r: dict) -> dict:
    preset = r["seamless"][0] if r["seamless"] else 0
    ok = preset in r["seamless"]
    return {"type": "filter_forge", "game": pl["game"], "name": f"{pl['prefix']}{r['id']}", "batch": pl["batch"],
            "filter": r["path"], "preset": preset, "size": [pl["size"], pl["size"]], "channels": ["final"],
            "seamless": bool(ok), "tileable": bool(ok), "slot_name": "texture", "priority": 0,
            "meta": {"suite": "ff_palette", "category": "palette", "prompt_id": r.get("category", "Uncategorised"),
                     "checkpoint": "filter_forge:Library_" + r["id"], "filter_name": r["name"], "preset": preset,
                     "lora": None, "seed": 0}}


def failed_ids(cfg: dict, prefix: str) -> dict[str, str]:
    """{filter number: newest failed job} from jobs/failed (file names only)."""
    out = {}
    for f in sorted((cfgmod.path_of(cfg, "jobs") / "failed").glob(f"*-{prefix}*.json")):
        n = _name_of(f.stem)
        if n.startswith(prefix) and ID_RE.match(n[len(prefix):]):
            out[n[len(prefix):]] = f.stem
    return out


RETRY_TIMEOUT_SEC = 2700        # a filter that ran out of time once gets three times the usual 15 minutes


def plan(cfg: dict, game: str, again: bool = False, retry_failed: bool = False, files=catalogue_files) -> dict:
    """library.json (every filter, with Filter Forge's own category and keywords) and the batch of what is NOT rendered
    yet. A filter whose palette render failed (Filter Forge ran out of time on it, most often) is left out unless
    retry_failed=True, which puts it back with a 45-minute limit. again=True puts every texture filter in the batch
    (a fresh palette with a new Filter Forge)."""
    _setup_log(cfg)
    pl = places(cfg, game)
    rows = library(cfg, pl)
    if not rows:
        raise PaletteError(f"no Filter Forge filters listed — {pl['listing_path']} is missing or empty and none could be read "
                           "from the folders (filter-forge check says why)")
    note = enrich(rows, files)
    have = {} if again else found(cfg, pl)
    waiting = queued(cfg, pl["prefix"])
    failed = failed_ids(cfg, pl["prefix"])
    todo, made, texture, left_failed = [], 0, 0, []
    for r in rows:
        if r["kind"] != "texture" or r["presets"] < 1:
            continue
        texture += 1
        r["palette_preset"] = r["seamless"][0] if r["seamless"] else 0
        if r["id"] in have:
            made += 1
            continue
        if r["id"] in waiting and not again:
            continue
        job = palette_job(pl, r)
        if r["id"] in failed and not again:
            if not retry_failed:
                left_failed.append({"id": r["id"], "name": r["name"], "job": failed[r["id"]]})
                continue
            job["timeout_sec"] = RETRY_TIMEOUT_SEC
        todo.append(job)
    pl["out_dir"].mkdir(parents=True, exist_ok=True)
    pl["batch_path"].parent.mkdir(parents=True, exist_ok=True)
    pl["batch_path"].write_text(json.dumps({
        "batch": pl["batch_path"].stem, "game": game,
        "_comment": "The Filter Forge palette's renders still to make: one small render of every texture filter with a preset "
                    "that has no render yet (python -m forge filter-forge palette plan). CPU only.",
        "jobs": todo}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (pl["out_dir"] / "library.json").write_text(json.dumps(
        {"_comment": "Every Filter Forge filter installed, from the forge's list and Filter Forge's own catalogue. " + note
                     + " `path` is where the filter is; the forge never copies a filter.", "filters": rows},
        indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    kinds: dict[str, int] = {}
    for r in rows:
        kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
    rep = {"filters": len(rows), "kinds": kinds, "texture_with_preset": texture, "rendered_already": made,
           "waiting_already": sum(1 for k in waiting if k), "to_render": len(todo), "failed_left_out": left_failed,
           "batch_file": str(pl["batch_path"]),
           "note": note}
    log.info("ffpalette plan %s: %s", game, json.dumps({k: v for k, v in rep.items() if k not in ("note", "failed_left_out")}
                                                       | {"failed_left_out": len(left_failed)}))
    return rep


# ------------------------------------------------------------------ render (its own window, its own batch)
def _handlers() -> dict:
    from ..plugins import filter_forge as ffplug, materials as matplug
    return {**ffplug.HANDLERS, **matplug.HANDLERS}


def run_batch(cfg: dict, jobs: list[dict], batch: str, handlers: dict | None = None, say=print) -> list[dict]:
    """Queue `jobs` (those not already waiting or done by name) under `batch` and run every waiting job of that batch,
    here, one after another. Only this batch's jobs are taken: the art worker, the world queue and every other waiting
    job are left exactly where they are. Every job's end is logged; a failure is written down and the run goes on."""
    import traceback
    from .. import schema
    from ..jobs.common import Context
    from ..queue import Queue
    from .__main__ import _done_names, _safe
    handlers = handlers or _handlers()
    schema.validate({"type": "ff_channels", "filter": "x.ffxml"})          # the schema learns the plug-ins' types
    schema.validate({"type": "filter_forge", "filter": "x.ffxml"})
    q = Queue(cfgmod.path_of(cfg, "jobs"), cfgmod.path_of(cfg, "out"))
    have = _done_names(cfg, batch)
    queued_n = 0
    for j in jobs:
        if _safe(j.get("name") or j["type"]) in have:
            continue
        q.submit({**j, "batch": batch})
        queued_n += 1
    say(f"  queued {queued_n} job(s) in batch '{batch}'" + (f" ({len(jobs) - queued_n} already waiting or done)" if queued_n != len(jobs) else ""))
    ctx = Context(cfg=cfg, palettes_dir=cfgmod.path_of(cfg, "palettes"), root=cfgmod.ROOT)
    rows = []
    while True:
        got = q.claim(lambda job: job.get("batch") == batch and job.get("type") in handlers and not job.get("tombstone"))
        if got is None:
            break
        jid, job = got
        job = schema.with_defaults(job)
        out = q.out_dir(jid)
        t0 = time.time()
        say(f"  {time.strftime('%H:%M:%S')}  {job.get('name')} ...")
        try:
            res = handlers[job["type"]](job, ctx, out) or {}
            res["seconds"] = round(time.time() - t0, 1)
            q.finish(jid, result=res)
            rows.append({"id": jid, "name": job.get("name"), "ok": True, "result": res})
            log.info("ffpalette done %s (%s) in %.0f s by %s", jid, job.get("name"), res["seconds"], res.get("tool"))
        except Exception as e:  # noqa: BLE001
            q.finish(jid, error=f"{type(e).__name__}: {e}", tb=traceback.format_exc())
            rows.append({"id": jid, "name": job.get("name"), "ok": False, "error": f"{type(e).__name__}: {e}"})
            say(f"      FAILED: {str(e)[:600]}")
            log.error("ffpalette FAILED %s (%s): %s", jid, job.get("name"), e)
        except BaseException:                       # Ctrl+C or the window closed: the job in hand is not left running
            q.finish(jid, error="stopped before it finished (Ctrl+C or the window was closed)")
            raise
    return rows


def render(cfg: dict, game: str, what: str = "palette", say=print) -> list[dict]:
    """Run the palette's batch (what='palette', from the plan's file) or the ticked tries (what='tries', those waiting
    in the queue) here, in this window."""
    _setup_log(cfg)
    pl = places(cfg, game)
    if what == "palette":
        try:
            jobs = json.loads(pl["batch_path"].read_text(encoding="utf-8")).get("jobs") or []
        except (OSError, ValueError):
            raise PaletteError(f"no plan yet: {pl['batch_path']} — run palette plan first")
        log.info("ffpalette render %s: %d palette job(s)", game, len(jobs))
        return run_batch(cfg, jobs, pl["batch"], say=say)
    log.info("ffpalette render %s: the waiting tries", game)
    return run_batch(cfg, [], pl["try_batch"], say=say)


# ------------------------------------------------------------------ the licence line, as recorded now
def licence_now(tool: str | None, root: Path | None = None) -> str:
    """The licence line the forge would write today for a result of this Filter Forge (a palette render made before its
    licence was recorded says 'not on file' in its own prov.json; the page shows both, never rewrites the old one)."""
    from ..night3b import ffdriver

    class _C:
        pass
    c = _C()
    c.root = Path(root or cfgmod.ROOT)
    try:
        return ffdriver.licence_words(ffdriver.licence_line(c, tool or ffdriver.TOOL_KEY_FALLBACK))
    except Exception as e:  # noqa: BLE001
        return f"(could not read the licence table: {e})"


# ------------------------------------------------------------------ sheets and the page
def sheets(cfg: dict, game: str) -> dict:
    from PIL import Image, ImageDraw
    _setup_log(cfg)
    pl = places(cfg, game)
    lib = load_library(pl)
    done = found(cfg, pl)
    if not done:
        raise PaletteError(f"no finished renders in batch {pl['batch']} yet")
    outd = cfgmod.path_of(cfg, "out")
    all_dir = pl["out_dir"] / "all"
    (all_dir / "thumbs").mkdir(parents=True, exist_ok=True)
    T, COLS, ROWS, CAP = 200, 8, 6, 30
    made_thumbs = 0
    by_cat: dict[str, list] = {}
    versions: dict[str, int] = {}
    for fid, rec in done.items():
        r = dict(lib.get(fid, {"id": fid, "name": fid, "category": "Uncategorised"}))
        r["tool"] = rec.get("tool")
        versions[str(rec.get("tool"))] = versions.get(str(rec.get("tool")), 0) + 1
        thumb = all_dir / "thumbs" / f"{fid}.jpg"
        pic = outd / rec["picture"]
        if not thumb.exists() or thumb.stat().st_mtime < pic.stat().st_mtime:
            try:
                im = Image.open(pic)
                if "A" in im.getbands():                  # see-through on grey, as the page always showed it
                    bg = Image.new("RGBA", im.size, (96, 96, 100, 255))
                    im = Image.alpha_composite(bg, im.convert("RGBA"))
                im = im.convert("RGB")
            except OSError:
                continue
            im.thumbnail((T, T), Image.LANCZOS)
            im.save(thumb, quality=86)
            made_thumbs += 1
        by_cat.setdefault(r.get("category") or "Uncategorised", []).append(r)
    md = ["# The Filter Forge palette", "",
          f"{len(done)} texture filters, one render each (ff_palette.bat). Contact sheets by category; `index.html` is the",
          "same for a person, with a search box. A number is the installed filter: `Library_<number>.ffxml`.",
          "Rendered by: " + ", ".join(f"{k} ({v})" for k, v in sorted(versions.items())) + ".", ""]
    n_sheets = 0
    for cat in sorted(by_cat):
        items = sorted(by_cat[cat], key=lambda r: r["name"].lower())
        for n in range(0, len(items), COLS * ROWS):
            part = items[n:n + COLS * ROWS]
            sheet = Image.new("RGB", (COLS * T, ((len(part) + COLS - 1) // COLS) * (T + CAP)), (16, 16, 18))
            dr = ImageDraw.Draw(sheet)
            for i, r in enumerate(part):
                x, y = (i % COLS) * T, (i // COLS) * (T + CAP)
                try:
                    sheet.paste(Image.open(all_dir / "thumbs" / f"{r['id']}.jpg"), (x, y))
                except OSError:
                    pass
                dr.text((x + 3, y + T + 2), r["name"][:30], fill=(235, 235, 235))
                dr.text((x + 3, y + T + 15), "#" + r["id"] + ("  pick" if r.get("editors_pick") else ""), fill=(150, 200, 255))
            name = f"{re.sub(r'[^a-z0-9]+', '_', cat.lower())}_{n // (COLS * ROWS) + 1:02d}.jpg"
            sheet.save(all_dir / name, quality=85)
            n_sheets += 1
            md.append(f"- `{name}` — {cat}: {part[0]['name']} … {part[-1]['name']}")
    (all_dir / "INDEX.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    lic = {t: licence_now(t) for t in versions}
    cards = []
    for cat in sorted(by_cat):
        cards.append(f"<h2>{html.escape(cat)} <small>({len(by_cat[cat])})</small></h2><div class=g>")
        for r in sorted(by_cat[cat], key=lambda r: r["name"].lower()):
            words = html.escape(" ".join([r["name"], r["id"], r.get("author", ""), r.get("keywords", ""), cat]).lower(), quote=True)
            tip = (r.get("description") or "") + f"\nRendered by {r.get('tool') or '?'} · licence now: {lic.get(str(r.get('tool')), '')}"
            cards.append(f"<figure data-w=\"{words}\" title=\"{html.escape(tip, quote=True)}\">"
                         f"<img loading=lazy src=\"thumbs/{r['id']}.jpg\"><figcaption>{html.escape(r['name'])}<br>"
                         f"<b>#{r['id']}</b>{' ★' if r.get('editors_pick') else ''}</figcaption></figure>")
        cards.append("</div>")
    page = ("<!doctype html><meta charset=utf-8><title>Filter Forge palette</title><style>"
            "body{background:#141416;color:#ddd;font:14px system-ui;margin:16px}h2{margin:22px 0 8px}small{color:#888}"
            ".g{display:flex;flex-wrap:wrap;gap:8px}figure{margin:0;width:200px}img{width:200px;height:200px;display:block;background:#222}"
            "figcaption{font-size:12px;padding:3px 2px;height:34px;overflow:hidden}b{color:#9cf;font-weight:500}"
            "input{position:sticky;top:8px;width:420px;padding:8px;font-size:15px;background:#222;color:#eee;border:1px solid #555}"
            "p.n{color:#aaa}</style><input id=q placeholder='search: name, number, author, keyword (e.g. brick, rust, #9548)' autofocus>"
            "<p class=n>To try a filter as a full material (every channel), tick it in the forge: Art &rarr; Filter Forge palette."
            " Rendered by: " + html.escape(", ".join(f"{k} ({v})" for k, v in sorted(versions.items()))) + ".</p>"
            + "".join(cards) +
            "<script>const q=document.getElementById('q');q.oninput=()=>{const t=q.value.toLowerCase().replace('#','').trim().split(/\\s+/);"
            "document.querySelectorAll('figure').forEach(f=>{f.style.display=t.every(x=>f.dataset.w.includes(x))?'':'none'})}</script>")
    (all_dir / "index.html").write_text(page, encoding="utf-8")
    rep = {"thumbnails": len(done), "thumbnails_made_now": made_thumbs, "sheets": n_sheets, "folder": str(all_dir),
           "rendered_by": versions}
    log.info("ffpalette sheets %s: %s", game, json.dumps(rep))
    return rep


def thumb_file(cfg: dict, game: str, fid: str) -> Path | None:
    if not ID_RE.match(str(fid or "")):
        return None
    f = places(cfg, game)["out_dir"] / "all" / "thumbs" / f"{fid}.jpg"
    return f if f.exists() else None


# ------------------------------------------------------------------ the index (page and connector)
def view(cfg: dict, game: str, words: str = "", category: str = "", limit: int = 0, offset: int = 0,
         thumbs_only: bool = True) -> dict:
    """The palette for a page or a connector: categories with counts, and the filters that match `words` (every word
    in the name, number, author, keywords or category) and `category`. Each says whether it has a picture, which
    Filter Forge rendered it, and how its try stands (none / waiting / running / done / failed)."""
    pl = places(cfg, game)
    lib = load_library(pl)
    have = found(cfg, pl)
    tried = found(cfg, pl, prefix=pl["try_prefix"])
    failed = found_failed(cfg, pl)
    waiting = queued(cfg, pl["try_prefix"])
    wl = [w for w in str(words or "").lower().replace("#", " ").split() if w]
    cats: dict[str, int] = {}
    rows = []
    for fid, r in lib.items():
        if r.get("kind") != "texture" or not r.get("presets"):
            continue
        if thumbs_only and fid not in have:
            continue
        cat = r.get("category") or "Uncategorised"
        cats[cat] = cats.get(cat, 0) + 1
        if category and cat != category:
            continue
        hay = " ".join([r.get("name", ""), fid, r.get("author", ""), r.get("keywords", ""), cat]).lower()
        if wl and not all(w in hay for w in wl):
            continue
        h = have.get(fid) or {}
        t = tried.get(fid)
        state = ("done" if t else waiting.get(fid) or ("failed" if fid in failed else "none"))
        rows.append({"id": fid, "name": r.get("name"), "category": cat, "author": r.get("author") or "",
                     "editors_pick": bool(r.get("editors_pick")), "seamless": bool(r.get("seamless")),
                     "rendered_by": h.get("tool"), "picture": bool(h),
                     "try": state, "try_job": (t or {}).get("job") or failed.get(fid),
                     "try_version": (t or {}).get("tool"), "try_licence": (t or {}).get("licence_line")})
    rows.sort(key=lambda r: (r["category"].lower(), (r["name"] or "").lower()))
    total = len(rows)
    if limit:
        rows = rows[offset:offset + limit]
    return {"game": game, "filters_total": total, "filters": rows, "categories": dict(sorted(cats.items())),
            "rendered": len(have), "tries": {"done": len(tried), "waiting": sum(1 for v in waiting.values() if v == "waiting"),
                                             "running": sum(1 for v in waiting.values() if v == "running"), "failed": len(failed)},
            "library_known": bool(lib)}


def found_failed(cfg: dict, pl: dict) -> dict[str, str]:
    out = {}
    for f in sorted((cfgmod.path_of(cfg, "jobs") / "failed").glob(f"*-{pl['try_prefix']}*.json")):
        n = _name_of(f.stem)
        if n.startswith(pl["try_prefix"]) and ID_RE.match(n[len(pl["try_prefix"]):]):
            out[n[len(pl["try_prefix"]):]] = f.stem
    return out


# ------------------------------------------------------------------ tick to try
def try_job(pl: dict, r: dict, who: str) -> dict:
    seam = list(r.get("seamless") or [])
    preset = r.get("palette_preset", seam[0] if seam else 0)
    ok = preset in seam
    return {"type": "ff_channels", "game": pl["game"], "name": f"{pl['try_prefix']}{r['id']}", "batch": pl["try_batch"],
            "filter": r["path"], "preset": int(preset), "size": [pl["try_size"], pl["try_size"]],
            "seamless": bool(ok), "tileable": bool(ok), "slot_name": "material", "priority": pl["try_priority"],
            "meta": {"suite": "ff_palette", "category": "try", "checkpoint": "filter_forge:Library_" + r["id"],
                     "filter_name": r.get("name"), "preset": int(preset), "ticked_by": who,
                     "ticked_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "lora": None, "seed": 0}}


def try_filters(cfg: dict, game: str, ids: list[str], who: str, again: bool = False, dry_run: bool = False) -> dict:
    """Queue one full-material try (ff_channels, every channel) for each ticked filter number. A filter already tried,
    or waiting, is left as it is unless again=True. Signed: `who` is written into each job and into ticked.jsonl."""
    _setup_log(cfg)
    who = str(who or "").strip()
    if not who:
        raise PaletteError("say who ticks (a person's or an assistant's own name): every try is signed")
    pl = places(cfg, game)
    lib = load_library(pl)
    if not lib:
        raise PaletteError("the palette has no index yet — run ff_palette.bat (palette plan) first")
    tried = found(cfg, pl, prefix=pl["try_prefix"])
    waiting = queued(cfg, pl["try_prefix"])
    queue_these, skipped, unknown = [], [], []
    paths: dict | None = None                     # an index written before BUILD 116 kept no paths: read them once
    for raw in ids:
        fid = str(raw).strip().lstrip("#")
        fid = fid[8:] if fid.startswith("Library_") else fid
        fid = fid[:-6] if fid.endswith(".ffxml") else fid
        r = lib.get(fid)
        if not r or not ID_RE.match(fid):
            unknown.append(str(raw))
            continue
        if not r.get("path"):
            if paths is None:
                paths = {x["id"]: x["path"] for x in library(cfg, pl)}
            r = {**r, "path": paths.get(fid)}
        if r.get("kind") != "texture" or not r.get("presets") or not r.get("path"):
            skipped.append({"id": fid, "why": "not a texture filter with a preset (an effect needs a picture to work on)"})
            continue
        if not again and fid in waiting:
            skipped.append({"id": fid, "why": f"its try is {waiting[fid]} already"})
            continue
        if not again and fid in tried:
            skipped.append({"id": fid, "why": f"tried already: job {tried[fid]['job']} (again: true to try once more)"})
            continue
        queue_these.append(try_job(pl, r, who))
    rep = {"queued": [], "would_queue": [j["name"] for j in queue_these] if dry_run else [], "skipped": skipped,
           "unknown": unknown, "batch": pl["try_batch"], "priority": pl["try_priority"]}
    if dry_run or not queue_these:
        return rep
    from .. import schema
    from ..queue import Queue
    schema.validate({"type": "ff_channels", "filter": "x.ffxml"})          # the schema learns the plug-in's types
    q = Queue(cfgmod.path_of(cfg, "jobs"), cfgmod.path_of(cfg, "out"))
    ticks = pl["out_dir"] / "ticked.jsonl"
    ticks.parent.mkdir(parents=True, exist_ok=True)
    with open(ticks, "a", encoding="utf-8") as f:
        for j in queue_these:
            jid = q.submit(j)
            rep["queued"].append({"id": j["name"][len(pl["try_prefix"]):], "job": jid, "filter_name": j["meta"]["filter_name"]})
            f.write(json.dumps({"at": j["meta"]["ticked_at"], "who": who, "filter": j["name"][len(pl["try_prefix"]):],
                                "job": jid}, ensure_ascii=False) + "\n")
    log.info("ffpalette try %s by %s: queued %s; skipped %s; unknown %s", game, who,
             [x["id"] for x in rep["queued"]], [x["id"] for x in skipped], unknown)
    return rep
