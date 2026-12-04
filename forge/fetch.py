"""The pack downloader: many CC0 assets at once from Poly Haven and ambientCG, onto the Libraries shelf, each with its
licence line (BUILD 98's shelf, `forge/library.py`, takes one asset at a time; this takes a whole pack).

    fetch_assets.bat                                    the questions, one at a time, then the plan, then Y to download
    python -m forge.fetch categories polyhaven [--kind texture|hdri|model]
    python -m forge.fetch plan polyhaven --kind texture --category floor --limit 40 --res 2k [--words "brick red"]
    python -m forge.fetch plan ambientcg --kind material --words "concrete" --limit 40 --res 2K [--format PNG]
    python -m forge.fetch plan list my_pack.json                 [{"source": "polyhaven", "id": "brick_wall_001"}, ...]
    python -m forge.fetch run <plan name>                         downloads it; run it again to carry on where it stopped
    python -m forge.fetch status [<plan name>]
    python -m forge.fetch credits                                  -> out/reports/CREDITS_ASSETS.md
    python -m forge.fetch needs [--file needs.json]                 plan everything on the needs list (most useful first)
    python -m forge.fetch needs run                                 fetch it (again: carries on)

The needs list is the game's own (games/<id>/fetch/needs.json) or, without one, the forge's broad default
(forge/fetch_needs_default.json): entries of {"label", "source", "kind", "category", "words", "limit" (0 = all), "res"},
in the order they should arrive. An asset is planned once, under the first entry that wants it.

How it behaves, whatever asks it:
- Only the sites' own APIs, never their web pages. Poly Haven's terms forbid scraping the site and allow the API for
  any use, commercial included, if the product credits Poly Haven: `credits` writes that line. Every request carries
  one fixed User-Agent naming the tool, as Poly Haven asks. ambientCG through its v3 API.
- A plan first: what would be fetched, how many megabytes, what is already on the shelf (skipped). Nothing is
  downloaded until `run`.
- One file at a time, a pause between assets, three tries with a growing wait (and the server's Retry-After on 429).
  Poly Haven's checksums are checked; a file that does not match is fetched again, then refused.
- Resumable: the plan's own file under library/_fetch/ says what is done. Ctrl+C finishes nothing half-way: a partial
  file is left as .part and fetched again next time. A file named STOP in library/_fetch/ stops it after the asset in hand.
- It refuses to start when the shelf's drive would have less than 10 GB free afterwards.
- Every asset lands as the shelf has them: library/<source>/<id>/ with LICENCE.txt, one line in library/library.json.
- Logs to logs/fetch_<date>.log in the forge folder. Nothing is written outside the forge folder.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path

from . import library

ROOT = Path(__file__).resolve().parents[1]
UA = {"User-Agent": "RPG-Forge pack downloader (open-source game development suite)"}
POLYHAVEN_API = "https://api.polyhaven.com"
AMBIENTCG_API = "https://ambientcg.com/api/v3"
MIN_FREE_GB = 10.0
PAUSE_S = 1.0
TRIES = 3
PH_KINDS = {"texture": "textures", "hdri": "hdris", "model": "models"}
PH_TYPE = {0: "hdri", 1: "texture", 2: "model"}
# Poly Haven's map keys -> the shelf's role names (the same names library.import_polyhaven uses)
PH_MAPS = {"Diffuse": "colour", "nor_gl": "normal", "Rough": "roughness", "Displacement": "height", "AO": "ao", "arm": "arm"}
ACG_KINDS = {"texture": "material", "material": "material", "hdri": "hdri", "model": "3d-model", "decal": "decal",
             "terrain": "terrain", "atlas": "atlas"}

log = logging.getLogger("forge.fetch")


class FetchError(Exception):
    pass


# ------------------------------------------------------------------------------------------------ plumbing
def fetch_dir(cfg=None) -> Path:
    return library.shelf_dir(cfg) / "_fetch"


def _setup_log() -> None:
    if any(isinstance(h, logging.FileHandler) for h in log.handlers):
        return
    d = ROOT / "logs"
    d.mkdir(parents=True, exist_ok=True)
    fh = logging.FileHandler(d / f"fetch_{datetime.now():%Y%m%d}.log", encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(fh)
    log.setLevel(logging.INFO)


def _request(url: str, timeout: float = 120):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout)


def _with_tries(what: str, fn, tries: int = TRIES, sleep=time.sleep):
    """fn() with up to `tries` attempts: a growing wait, or the server's own Retry-After on 429/503."""
    last = None
    for k in range(tries):
        try:
            return fn()
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (400, 401, 403, 404):
                raise FetchError(f"{what}: the server said {e.code} {e.reason}") from e
            wait = float(e.headers.get("Retry-After") or 0) if e.headers else 0
            wait = wait or 5.0 * (k + 1)
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            last = e
            wait = 5.0 * (k + 1)
        log.warning("%s: try %d of %d failed (%s); waiting %.0f s", what, k + 1, tries, last, wait)
        if k + 1 < tries:
            sleep(wait)
    raise FetchError(f"{what}: failed {tries} times ({last})")


def get_json(url: str):
    def go():
        with _request(url, 60) as r:
            return json.loads(r.read().decode("utf-8"))
    return _with_tries(f"reading {url}", go)


def download(url: str, dest: Path, md5: str | None = None, size: int | None = None) -> int:
    """One file to dest, through dest.part; the checksum checked when the site gives one. Returns its bytes."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")

    def go():
        h = hashlib.md5()
        with _request(url, 600) as r, open(part, "wb") as f:
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                f.write(b)
                h.update(b)
        if md5 and h.hexdigest() != md5:
            part.unlink(missing_ok=True)
            raise ConnectionError(f"checksum did not match ({h.hexdigest()} against {md5})")
        if size and part.stat().st_size != size:
            got = part.stat().st_size
            part.unlink(missing_ok=True)
            raise ConnectionError(f"size did not match ({got} bytes against {size})")
        os.replace(part, dest)
        return dest.stat().st_size
    return _with_tries(f"downloading {url}", go)


def _safe_extract(z: zipfile.ZipFile, folder: Path) -> list[str]:
    out = []
    base = folder.resolve()
    for n in z.namelist():
        if n.endswith("/"):
            continue
        target = (folder / n).resolve()
        if base not in target.parents:
            raise FetchError(f"refused: the zip has a file that would land outside its folder ({n})")
        target.parent.mkdir(parents=True, exist_ok=True)
        with z.open(n) as src, open(target, "wb") as dst:
            shutil.copyfileobj(src, dst)
        out.append(n)
    return out


def _on_shelf(cfg, source: str, aid: str, res: str) -> bool:
    for a in library.load(cfg)["assets"]:
        if a.get("source") == source and a.get("id") == aid and str(a.get("res", "")).lower() == res.lower():
            folder = library.shelf_dir(cfg) / source / aid
            return all((folder / f).exists() for f in a.get("files") or [])
    return False


# ------------------------------------------------------------------------------------------------ Poly Haven
def ph_categories(kind: str = "texture", api: str = POLYHAVEN_API) -> dict:
    return get_json(f"{api}/categories/{PH_KINDS[kind]}")


def ph_list(kind: str = "texture", category: str = "", words: str = "", limit: int = 40,
            api: str = POLYHAVEN_API) -> list[dict]:
    q = f"{api}/assets?t={PH_KINDS[kind]}" + (f"&c={urllib.parse.quote(category)}" if category else "")
    d = get_json(q)
    ws = [w for w in re.split(r"\W+", (words or "").lower()) if w]
    rows = []
    for aid, a in d.items():
        hay = " ".join([aid, a.get("name", ""), " ".join(a.get("tags") or []), " ".join(a.get("categories") or [])]).lower()
        if all(w in hay for w in ws):
            rows.append({"source": "polyhaven", "id": aid, "name": a.get("name") or aid, "kind": kind,
                         "tags": list(a.get("tags") or []) + list(a.get("categories") or []),
                         "popular": int(a.get("download_count") or 0)})
    rows.sort(key=lambda r: -r["popular"])
    return rows[:limit] if limit else rows


def ph_files(aid: str, kind: str, res: str, fmt: str, api: str = POLYHAVEN_API) -> list[dict]:
    """The files one asset needs at one resolution: [{url, name, md5, size}]."""
    files = get_json(f"{api}/files/{aid}")
    out = []
    fmts = [fmt, "png", "jpg", "exr"] if kind == "texture" else ["hdr", "exr"]
    if kind == "texture":
        for key, role in PH_MAPS.items():
            node = (files.get(key) or {}).get(res) or {}
            f = next((node[x] for x in fmts if x in node), None)
            if f and f.get("url"):
                out.append({"url": f["url"], "name": f"{aid}_{role}_{res}{Path(urllib.parse.urlparse(f['url']).path).suffix}",
                            "md5": f.get("md5"), "size": f.get("size")})
    elif kind == "hdri":
        node = (files.get("hdri") or {}).get(res) or {}
        f = next((node[x] for x in fmts if x in node), None)
        if f:
            out.append({"url": f["url"], "name": f"{aid}_{res}{Path(urllib.parse.urlparse(f['url']).path).suffix}",
                        "md5": f.get("md5"), "size": f.get("size")})
    else:
        node = ((files.get("gltf") or {}).get(res) or {}).get("gltf")
        if node:
            out.append({"url": node["url"], "name": Path(urllib.parse.urlparse(node["url"]).path).name,
                        "md5": node.get("md5"), "size": node.get("size")})
            for rel, inc in (node.get("include") or {}).items():
                out.append({"url": inc["url"], "name": rel, "md5": inc.get("md5"), "size": inc.get("size")})
    for f in out:
        if ".." in Path(f["name"]).parts or Path(f["name"]).is_absolute():
            raise FetchError(f"refused: {aid} names a file outside its folder ({f['name']})")
    return out


# ------------------------------------------------------------------------------------------------ ambientCG
def acg_list(kind: str = "material", words: str = "", limit: int = 40, sort: str = "popular",
             api: str = AMBIENTCG_API) -> list[dict]:
    typ = ACG_KINDS.get(kind, kind)
    rows, offset = [], 0
    page = min(max(int(limit or 100), 1), 500)
    while True:
        q = (f"{api}/assets?type={urllib.parse.quote(typ)}&sort={sort}&limit={page}&offset={offset}"
             f"&include=downloads,title,tags" + (f"&q={urllib.parse.quote(words)}" if words else ""))
        d = get_json(q)
        for a in d.get("assets") or []:
            rows.append({"source": "ambientcg", "id": a["id"], "name": a.get("title") or a["id"], "kind": kind,
                         "tags": list(a.get("tags") or []), "downloads": a.get("downloads") or []})
            if limit and len(rows) >= limit:
                return rows
        if not d.get("nextPageHttp") or not d.get("assets"):
            return rows
        offset += page


def acg_pick(downloads: list[dict], res: str, fmt: str) -> dict | None:
    """The download for one resolution and format (e.g. 2K and PNG): exact first, then the same size in another format."""
    want = f"{res.upper()}-{fmt.upper()}"
    by = {str(d.get("attributes") or d.get("attribute") or "").upper(): d for d in downloads}
    if want in by:
        return by[want]
    same = [d for k, d in by.items() if k.startswith(res.upper() + "-")]
    return same[0] if same else None


# ------------------------------------------------------------------------------------------------ plans
def _plan_path(cfg, name: str) -> Path:
    return fetch_dir(cfg) / f"{re.sub(r'[^A-Za-z0-9_.-]+', '_', name)}.json"


def make_plan(cfg, source: str, kind: str = "texture", category: str = "", words: str = "", limit: int = 40,
              res: str = "", fmt: str = "", name: str = "", rows: list[dict] | None = None, who: str = "",
              ph_api: str = POLYHAVEN_API, acg_api: str = AMBIENTCG_API, seen: set | None = None) -> dict:
    """What would be fetched and how big it is. Writes the plan; downloads nothing."""
    _setup_log()
    if source == "polyhaven":
        res, fmt = (res or "2k").lower(), (fmt or "png").lower()
        rows = rows if rows is not None else ph_list(kind, category, words, limit, ph_api)
    elif source == "ambientcg":
        res, fmt = (res or "2K").upper(), (fmt or "PNG").upper()
        rows = rows if rows is not None else acg_list(kind, words, limit, api=acg_api)
    else:
        raise FetchError(f"unknown source {source!r}: polyhaven or ambientcg")
    items = []
    total = 0
    for r in rows:
        it = {"source": source, "id": r["id"], "name": r.get("name") or r["id"], "kind": r.get("kind") or kind,
              "tags": r.get("tags") or [], "state": "wanted"}
        if seen is not None and (source, r["id"]) in seen:
            it["state"] = "in an earlier plan"
        elif _on_shelf(cfg, source, r["id"], res):
            it["state"] = "on the shelf"
        elif source == "polyhaven":
            try:
                it["files"] = ph_files(r["id"], it["kind"], res, fmt, ph_api)
                it["bytes"] = sum(int(f.get("size") or 0) for f in it["files"])
                if not it["files"]:
                    it["state"] = f"no {res} files"
            except FetchError as e:
                it["state"], it["why"] = "not available", str(e)
        else:
            d = acg_pick(r.get("downloads") or [], res, fmt)
            if d is None:
                it["state"] = f"no {res} download"
            else:
                it["files"] = [{"url": d["url"], "name": f"{r['id']}_{d.get('attributes') or res}.zip", "size": d.get("size")}]
                it["bytes"] = int(d.get("size") or 0)
        if it["state"] == "wanted":
            total += int(it.get("bytes") or 0)
            if seen is not None:
                seen.add((source, r["id"]))
        items.append(it)
    name = name or f"{source}_{kind}_{(category or words or 'list').strip().replace(' ', '_')}_{res}"
    plan = {"name": name, "source": source, "kind": kind, "category": category, "words": words, "res": res, "fmt": fmt,
            "made": datetime.now().isoformat(timespec="seconds"), "by": who, "items": items, "bytes_to_fetch": total,
            "licence": "CC0", "credit": CREDIT[source]}
    p = _plan_path(cfg, name)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(plan, indent=1, ensure_ascii=False), encoding="utf-8")
    log.info("plan %s: %d to fetch (%.1f MB), %d already on the shelf, %d in an earlier plan, %d not available",
             name, sum(1 for i in items if i["state"] == "wanted"), total / 1e6,
             sum(1 for i in items if i["state"] == "on the shelf"),
             sum(1 for i in items if i["state"] == "in an earlier plan"),
             sum(1 for i in items if i["state"] not in ("wanted", "on the shelf", "in an earlier plan")))
    return plan


def plan_from_list(cfg, path: Path, res: str = "", fmt: str = "", who: str = "", name: str = "",
                   ph_api: str = POLYHAVEN_API, acg_api: str = AMBIENTCG_API) -> list[dict]:
    """A list file of [{"source", "id", "kind"?}] -> one plan a source. Returns the plans."""
    want = json.loads(Path(path).read_text(encoding="utf-8"))
    want = want.get("assets", want) if isinstance(want, dict) else want
    plans = []
    for source in ("polyhaven", "ambientcg"):
        rows = [w for w in want if w.get("source") == source]
        if not rows:
            continue
        if source == "ambientcg":
            ids = ",".join(w["id"] for w in rows)
            d = get_json(f"{acg_api}/assets?id={urllib.parse.quote(ids)}&limit=500&include=downloads,title,tags")
            got = {a["id"]: a for a in d.get("assets") or []}
            rows = [{"id": w["id"], "kind": w.get("kind", "material"), "name": (got.get(w["id"]) or {}).get("title"),
                     "tags": (got.get(w["id"]) or {}).get("tags") or [], "downloads": (got.get(w["id"]) or {}).get("downloads") or []}
                    for w in rows]
        else:
            got = []
            for w in rows:
                try:
                    info = get_json(f"{ph_api}/info/{urllib.parse.quote(w['id'])}")
                except FetchError:
                    info = {}
                got.append({"id": w["id"], "kind": w.get("kind") or PH_TYPE.get(int(info.get("type", 1)), "texture"),
                            "name": w.get("name") or info.get("name"),
                            "tags": list(info.get("tags") or []) + list(info.get("categories") or [])})
            rows = got
        plans.append(make_plan(cfg, source, rows[0]["kind"], res=res, fmt=fmt, rows=rows, who=who,
                               name=(name or Path(path).stem) + f"_{source}", ph_api=ph_api, acg_api=acg_api))
    return plans


# ------------------------------------------------------------------------------------------------ running a plan
def free_gb(path: Path) -> float:
    path.mkdir(parents=True, exist_ok=True)
    return shutil.disk_usage(path).free / 1e9


def run_plan(cfg, name: str, who: str = "", pause: float = PAUSE_S, min_free_gb: float = MIN_FREE_GB, say=print) -> dict:
    """Fetch what the plan still wants. Safe to run again: what is done stays done."""
    _setup_log()
    p = _plan_path(cfg, name)
    if not p.exists():
        raise FetchError(f"no plan called {name!r} (python -m forge.fetch status lists them)")
    plan = json.loads(p.read_text(encoding="utf-8"))
    todo = [i for i in plan["items"] if i["state"] in ("wanted", "failed")]
    need = sum(int(i.get("bytes") or 0) for i in todo) / 1e9
    free = free_gb(library.shelf_dir(cfg))
    if free - need < min_free_gb:
        raise FetchError(f"refused: {need:.1f} GB to fetch and {free:.1f} GB free would leave less than {min_free_gb:.0f} GB")
    stop = fetch_dir(cfg) / "STOP"
    done = failed = 0
    say(f"{len(todo)} to fetch ({need * 1000:.0f} MB) from {plan['source']} at {plan['res']}.")
    log.info("run %s by %s: %d to fetch", name, who or "-", len(todo))
    for n, it in enumerate(todo, 1):
        if stop.exists():
            say("STOP found in library/_fetch - stopped after the asset in hand. Delete STOP and run again to carry on.")
            log.info("run %s: stopped by STOP", name)
            break
        say(f"[{n}/{len(todo)}] {it['source']} {it['id']} ({int(it.get('bytes') or 0) / 1e6:.0f} MB)")
        try:
            entry = _fetch_one(cfg, plan, it, who)
            it.update(state="done", at=datetime.now().isoformat(timespec="seconds"), files_on_shelf=entry["files"])
            it.pop("why", None)
            done += 1
            log.info("  %s %s: on the shelf (%d files)", it["source"], it["id"], len(entry["files"]))
        except (FetchError, library.LibraryError, zipfile.BadZipFile) as e:
            it.update(state="failed", why=str(e))
            failed += 1
            say(f"   failed: {e}")
            log.error("  %s %s: %s", it["source"], it["id"], e)
        p.write_text(json.dumps(plan, indent=1, ensure_ascii=False), encoding="utf-8")
        if pause and n < len(todo):
            time.sleep(pause)
    left = sum(1 for i in plan["items"] if i["state"] in ("wanted", "failed"))
    msg = f"{done} fetched, {failed} failed, {left} still to fetch."
    say(msg)
    log.info("run %s: %s", name, msg)
    return {"ok": failed == 0, "done": done, "failed": failed, "left": left, "message": msg}


def _fetch_one(cfg, plan: dict, it: dict, who: str) -> dict:
    source, aid, res = it["source"], it["id"], plan["res"]
    folder = library.shelf_dir(cfg) / source / aid
    names = []
    if source == "polyhaven":
        for f in it.get("files") or []:
            download(f["url"], folder / f["name"], md5=f.get("md5"), size=f.get("size"))
            names.append(f["name"])
        url = f"https://polyhaven.com/a/{aid}"
    else:
        f = (it.get("files") or [None])[0]
        if not f:
            raise FetchError("nothing to download")
        z = folder / f["name"]
        download(f["url"], z, size=f.get("size"))
        with zipfile.ZipFile(z) as zz:
            names = _safe_extract(zz, folder)
        z.unlink()
        url = f"https://ambientcg.com/view?id={aid}"
    if not names:
        raise FetchError("no files came")
    kind = {"material": "texture", "3d-model": "model"}.get(it["kind"], it["kind"])
    return library._add({"id": aid, "name": it.get("name") or aid, "kind": kind, "source": source, "licence": "CC0",
                         "source_url": url, "files": names, "tags": list(it.get("tags") or []),
                         "added": datetime.now().isoformat(timespec="seconds"), "by": who, "res": res,
                         "fetched_by": f"pack downloader, plan {plan['name']}"}, cfg)


# ------------------------------------------------------------------------------------------------ status and credits
CREDIT = {"polyhaven": "Textures, HDRIs and models from Poly Haven (polyhaven.com), CC0.",
          "ambientcg": "Materials from ambientCG (ambientcg.com), CC0."}


def status(cfg, name: str = "") -> list[dict]:
    out = []
    for p in sorted(fetch_dir(cfg).glob("*.json")):
        plan = json.loads(p.read_text(encoding="utf-8"))
        if name and plan["name"] != name:
            continue
        c = {}
        for i in plan["items"]:
            c[i["state"]] = c.get(i["state"], 0) + 1
        out.append({"name": plan["name"], "source": plan["source"], "res": plan["res"], "counts": c,
                    "mb_planned": round(plan.get("bytes_to_fetch", 0) / 1e6), "made": plan.get("made")})
    return out


def credits(cfg, out: Path | None = None) -> Path:
    """Every Poly Haven and ambientCG asset on the shelf, with the line each site asks for. Poly Haven's API terms
    ask a product that uses the API to credit Poly Haven; ambientCG and the CC0 licence ask nothing, but it is kind."""
    assets = [a for a in library.load(cfg)["assets"] if a.get("source") in CREDIT]
    out = Path(out or (ROOT / "out" / "reports" / "CREDITS_ASSETS.md"))
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# Asset credits", "", "*Written by `python -m forge.fetch credits`. Every asset below is CC0.*", ""]
    for src in CREDIT:
        mine = [a for a in assets if a["source"] == src]
        if not mine:
            continue
        lines += [f"## {CREDIT[src]}", ""] + [f"- {a.get('name') or a['id']} — {a.get('source_url', '')}" for a in
                                              sorted(mine, key=lambda a: a["id"])] + [""]
    out.write_text("\n".join(lines), encoding="utf-8")
    return out


# ------------------------------------------------------------------------------------------------ everything a game may need
DEFAULT_NEEDS = ROOT / "forge" / "fetch_needs_default.json"


def needs_path(cfg=None) -> Path:
    """The game's own list (games/<id>/fetch/needs.json) when it has one, else the forge's broad default."""
    try:
        from . import config as cfgmod
        gid = cfgmod.default_game(cfg)
        p = cfgmod.path_of(cfg or cfgmod.load(), "games") / gid / "fetch" / "needs.json"
        if p.exists():
            return p
    except Exception:  # noqa: BLE001
        pass
    return DEFAULT_NEEDS


def plan_needs(cfg, path: Path | None = None, who: str = "", say=print,
               ph_api: str = POLYHAVEN_API, acg_api: str = AMBIENTCG_API) -> dict:
    """One plan for every entry of the needs list, in its order (what matters most first), each asset planned once.
    Writes library/_fetch/needs_order.json. Downloads nothing."""
    path = Path(path or needs_path(cfg))
    needs = json.loads(path.read_text(encoding="utf-8"))
    entries = needs.get("entries", needs) if isinstance(needs, dict) else needs
    seen: set = set()
    names, total, count = [], 0, 0
    for k, e in enumerate(entries, 1):
        label = e.get("label") or e.get("category") or e.get("words") or e["kind"]
        name = f"needs_{k:02d}_{re.sub(r'[^A-Za-z0-9]+', '_', label).strip('_').lower()}_{e['source']}"
        say(f"Planning {k}/{len(entries)}: {label} ({e['source']}) …")
        try:
            p = make_plan(cfg, e["source"], e.get("kind", "texture"), e.get("category", ""), e.get("words", ""),
                          int(e.get("limit", 0)), e.get("res", ""), e.get("format", ""), name=name, who=who,
                          ph_api=ph_api, acg_api=acg_api, seen=seen)
        except FetchError as ex:
            say(f"   could not plan it: {ex}")
            continue
        n = sum(1 for i in p["items"] if i["state"] == "wanted")
        say(f"   {n} to fetch, {p['bytes_to_fetch'] / 1e9:.2f} GB")
        if not p["items"]:
            say("   nothing on the site matched those words: try other words for this entry in the needs list "
                "(ambientCG wants them apart, 'painted metal' not 'paintedmetal')")
            log.warning("needs entry %s: nothing matched %r on %s", label, e.get("words", ""), e["source"])
        names.append(name)
        total += p["bytes_to_fetch"]
        count += n
    order = {"from": str(path), "made": datetime.now().isoformat(timespec="seconds"), "plans": names,
             "assets": count, "bytes": total}
    fetch_dir(cfg).mkdir(parents=True, exist_ok=True)
    (fetch_dir(cfg) / "needs_order.json").write_text(json.dumps(order, indent=1), encoding="utf-8")
    return order


def run_needs(cfg, who: str = "", say=print) -> dict:
    """Every needs plan in order; run it again after a stop and it carries on."""
    p = fetch_dir(cfg) / "needs_order.json"
    if not p.exists():
        raise FetchError("no needs plan yet: plan it first (fetch_assets.bat, choice 1)")
    order = json.loads(p.read_text(encoding="utf-8"))
    done = failed = 0
    for name in order["plans"]:
        if (fetch_dir(cfg) / "STOP").exists():
            say("STOP found in library/_fetch - stopped.")
            break
        say(f"\n== {name}")
        r = run_plan(cfg, name, who=who, say=say)
        done += r["done"]
        failed += r["failed"]
    credits(cfg)
    msg = f"Everything planned: {done} fetched, {failed} failed this time. Run it again to carry on or to retry the failed."
    say(msg)
    return {"ok": failed == 0, "done": done, "failed": failed, "message": msg}


# ------------------------------------------------------------------------------------------------ the questions (the .bat)
def ask(cfg=None, inp=input, say=print) -> int:
    """fetch_assets.bat: one question at a time, a plan shown, Y to download."""
    def choose(q, options, default):
        say(q)
        for k, (label, _) in enumerate(options, 1):
            say(f"  {k}. {label}")
        a = (inp(f"Your choice [{default}]: ") or str(default)).strip()
        try:
            return options[int(a) - 1][1]
        except (ValueError, IndexError):
            say("Not one of the numbers - taking the default.")
            return options[default - 1][1]
    what = choose("What would you like?", [
        ("Everything the game may need (recommended: planned from the game's needs list, most useful first)", "needs"),
        ("Carry on with the last 'everything' download", "carry"),
        ("Choose a site and a kind myself", "own")], 1)
    who = os.environ.get("FORGE_IDENTITY", "William")
    if what == "carry":
        r = run_needs(cfg, who=who, say=say)
        return 0 if r["ok"] else 1
    if what == "needs":
        say(f"Reading the needs list: {needs_path(cfg)}")
        say("Planning reads each site's list (a few minutes for Poly Haven's whole library); nothing is downloaded yet.")
        order = plan_needs(cfg, who=who, say=say)
        free = free_gb(library.shelf_dir(cfg))
        say(f"\nAll of it: {order['assets']} assets, {order['bytes'] / 1e9:.1f} GB. Free on the drive now: {free:.0f} GB.")
        say("It downloads the most useful first, one file at a time; you can close the window at any time and carry on later "
            "(choice 2).")
        if (inp("Download it all now? (Y/N): ").strip().lower() or "n")[0] != "y":
            say("Not downloaded. The plan is kept: run fetch_assets.bat again and choose 2 to start it.")
            return 0
        r = run_needs(cfg, who=who, say=say)
        say("The credits list is out\\reports\\CREDITS_ASSETS.md.")
        return 0 if r["ok"] else 1
    source = choose("Which site?", [("Poly Haven (textures, HDRIs, models)", "polyhaven"), ("ambientCG (materials, HDRIs)", "ambientcg")], 1)
    kind = choose("What kind?", [("Textures / materials", "texture"), ("HDRI skies", "hdri"), ("3D models", "model")], 1)
    category = ""
    if source == "polyhaven":
        try:
            cats = ph_categories(kind)
            top = [c for c in cats if c != "all"][:30]
            say("Poly Haven's categories: " + ", ".join(f"{c} ({cats[c]})" for c in top))
        except FetchError as e:
            say(f"(could not read the categories: {e})")
        category = inp("A category from that list, or Enter for all: ").strip()
    words = inp("Words to match (e.g. brick red, or Enter for none): ").strip()
    try:
        limit = int(inp("How many at most? [20]: ").strip() or 20)
    except ValueError:
        limit = 20
    res = inp(f"Resolution? [{'2k' if source == 'polyhaven' else '2K'}] (1k, 2k, 4k, 8k): ").strip() or "2k"
    plan = make_plan(cfg, source, kind, category, words, limit, res=res)
    want = [i for i in plan["items"] if i["state"] == "wanted"]
    say(f"\nThe plan '{plan['name']}': {len(want)} to fetch, {plan['bytes_to_fetch'] / 1e6:.0f} MB; "
        f"{sum(1 for i in plan['items'] if i['state'] == 'on the shelf')} already on the shelf.")
    for i in want[:40]:
        say(f"  - {i['id']}  ({int(i.get('bytes') or 0) / 1e6:.0f} MB)")
    if not want:
        say("Nothing to fetch.")
        return 0
    if (inp("Download them now? (Y/N): ").strip().lower() or "n")[0] != "y":
        say(f"Not downloaded. The plan is kept: python -m forge.fetch run {plan['name']}")
        return 0
    r = run_plan(cfg, plan["name"], who=os.environ.get("FORGE_IDENTITY", "William"), say=say)
    credits(cfg)
    say("The credits list is out\\reports\\CREDITS_ASSETS.md.")
    return 0 if r["ok"] else 1


# ------------------------------------------------------------------------------------------------ command line
def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
        return 0

    def opt(k, d=""):
        return a[a.index(f"--{k}") + 1] if f"--{k}" in a and a.index(f"--{k}") + 1 < len(a) else d
    who = opt("who", os.environ.get("FORGE_IDENTITY", ""))
    try:
        if a[0] == "ask":
            return ask()
        if a[0] == "needs":
            if len(a) > 1 and a[1] == "run":
                return 0 if run_needs(None, who=who)["ok"] else 1
            o = plan_needs(None, Path(opt("file")) if opt("file") else None, who=who)
            print(f"{o['assets']} assets, {o['bytes'] / 1e9:.1f} GB in {len(o['plans'])} plans. Run: python -m forge.fetch needs run")
        elif a[0] == "categories":
            print(json.dumps(ph_categories(opt("kind", "texture")), indent=1))
        elif a[0] == "plan":
            if a[1] == "list":
                for p in plan_from_list(None, Path(a[2]), opt("res"), opt("format"), who, opt("name")):
                    print(f"{p['name']}: {sum(1 for i in p['items'] if i['state'] == 'wanted')} to fetch, "
                          f"{p['bytes_to_fetch'] / 1e6:.0f} MB")
            else:
                p = make_plan(None, a[1], opt("kind", "texture"), opt("category"), opt("words"), int(opt("limit", "40")),
                              opt("res"), opt("format"), opt("name"), who=who)
                print(f"{p['name']}: {sum(1 for i in p['items'] if i['state'] == 'wanted')} to fetch, "
                      f"{p['bytes_to_fetch'] / 1e6:.0f} MB. Run it: python -m forge.fetch run {p['name']}")
        elif a[0] == "run":
            r = run_plan(None, a[1], who=who)
            return 0 if r["ok"] else 1
        elif a[0] == "status":
            print(json.dumps(status(None, a[1] if len(a) > 1 else ""), indent=1))
        elif a[0] == "credits":
            print(credits(None))
        else:
            print(__doc__)
            return 2
    except FetchError as e:
        print(e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
