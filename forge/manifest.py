"""The asset manifest (roadmap F4): what the game wants vs. what the forge has made, and `approve`.

    python -m forge wanted [--refresh] [--kind scene] [--missing] [--game <id>]
    python -m forge approve <job-id> --as <wanted-name> [--file scene_2.png | --pick 2] [--dry-run]
    python -m forge models licence <file> "<licence>" yes|no [note]     record a licence you checked yourself
    python -m forge licences                                            the licence chain of every approved asset

wanted.json is exported from the game (games/<game>/export_wanted.py, read-only on the game). `approve` copies one
output of a finished job to the game path the manifest names — by path, no game code changes — with a provenance
record beside it in the game's `_provenance` folder, after checking that **every model that touched the pixels**
is known and commercial-OK (the job's own prov.json, the steps of a pipeline, and any earlier forge job whose
output it was made from). Anything unknown or non-commercial is refused, with the line to fix it. What was there
before is backed up to out/_approved_backup/ first. Approvals are recorded in games/<game>/approved.json (and in the
batch file's `approved` list) so the next session knows.
"""
from __future__ import annotations
import hashlib, json, re, shutil
from datetime import datetime
from pathlib import Path

from . import config as cfgmod
from .jobs.common import Context, licence_chain


class ApproveError(RuntimeError):
    pass


# ------------------------------------------------------------------ wanted
def game_dir(cfg: dict, game: str) -> Path:
    return cfgmod.path_of(cfg, "games") / game


def load_wanted(cfg: dict, game: str) -> dict:
    p = game_dir(cfg, game) / "wanted.json"
    if not p.exists():
        raise FileNotFoundError(f"{p} not found — run wanted.bat --refresh (python -m forge wanted --refresh)")
    return json.loads(p.read_text(encoding="utf-8"))


def refresh_wanted(cfg: dict, game: str, scan_root: str | None = None) -> dict:
    """Export wanted.json. `scan_root` reads the game from another path (tests, a mapped drive); the file always
    records the configured game_root, which is where `approve` writes."""
    gcfg = cfgmod.game_config(cfg, game)
    root = gcfg.get("game_root")
    if not root:
        raise ValueError(f"games/{game}/forge.game.json has no game_root")
    script = game_dir(cfg, game) / "export_wanted.py"
    if not script.exists():
        raise FileNotFoundError(f"{script} not found")
    import importlib.util
    spec = importlib.util.spec_from_file_location(f"export_wanted_{game}", script)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    data = mod.export(scan_root or root)
    data["game_root"] = root
    if scan_root:
        data["scanned_from"] = str(scan_root)
    (game_dir(cfg, game) / "wanted.json").write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
    return data


def load_approved(cfg: dict, game: str) -> dict:
    p = game_dir(cfg, game) / "approved.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def status(cfg: dict, game: str) -> list[dict]:
    """Every wanted item with `state`: approved · stale (approved, but the file on disk changed since — e.g. a
    placeholder regenerator overwrote it) · missing (nothing approved yet)."""
    wanted = load_wanted(cfg, game)
    approved = load_approved(cfg, game)
    root = Path(cfgmod.game_config(cfg, game).get("game_root") or wanted.get("game_root", ""))
    rows = []
    for name, w in sorted(wanted["items"].items()):
        a = approved.get(name)
        state = "missing"
        if a:
            p = root / w["path"]
            state = "approved" if p.exists() and sha256(p) == a.get("sha256") else "stale"
        rows.append({**w, "state": state, "approval": a})
    return rows


# ------------------------------------------------------------------ provenance
MODEL_KEYS = ("checkpoint", "upscale_model")


def _job_dir(cfg: dict, job_id: str) -> Path:
    return cfgmod.path_of(cfg, "out") / job_id


def _out_root(cfg: dict) -> Path:
    return cfgmod.path_of(cfg, "out")


def collect_models(cfg: dict, prov_dir: Path, seen: set | None = None) -> tuple[dict, list[str]]:
    """Every model file named by prov.json files in prov_dir (and its pipeline step folders), following inputs
    that came from other forge jobs. Returns ({role#n: file}, [the prov.json paths read])."""
    seen = seen if seen is not None else set()
    parts: dict[str, str] = {}
    read: list[str] = []
    out_root = _out_root(cfg)
    provs = [prov_dir / "prov.json"] + sorted(prov_dir.glob("[0-9][0-9]_*/prov.json"))
    for pp in provs:
        if not pp.exists() or str(pp) in seen:
            continue
        seen.add(str(pp))
        read.append(str(pp))
        d = json.loads(pp.read_text(encoding="utf-8"))
        n = len(parts)
        for k in MODEL_KEYS:
            if d.get(k):
                parts[f"{k}#{n}"] = d[k]
                n += 1
        for lo in d.get("loras") or []:
            if isinstance(lo, dict) and lo.get("name"):
                parts[f"lora#{n}"] = lo["name"]
                n += 1
        for lic in d.get("licences") or []:
            if lic.get("file"):
                parts[f"{lic.get('role', 'model')}#{n}"] = lic["file"]
                n += 1
        for r in d.get("renders") or []:          # portrait sets
            if r.get("checkpoint"):
                parts[f"checkpoint#{n}"] = r["checkpoint"]
                n += 1
        # inputs that are other forge jobs' outputs
        refs = list(d.get("inputs") or []) + [d.get("init")] + [((d.get("control") or {}).get("image"))]
        for ref in refs:
            if not ref:
                continue
            p = Path(str(ref))
            p = p if p.is_absolute() else cfgmod.ROOT / p
            try:
                rel = p.resolve().relative_to(out_root.resolve())
            except (ValueError, OSError):
                continue
            src = out_root / rel.parts[0]
            sub, more = collect_models(cfg, src, seen)
            for k, v in sub.items():
                parts[f"{k}<{rel.parts[0]}"] = v
            read += more
    return parts, read


def _pick_file(job: dict, out_dir: Path, file: str | None, pick: int | None) -> Path:
    outs = [o for o in (job.get("result") or {}).get("outputs") or []]
    if file:
        p = out_dir / file
        if not p.exists():
            raise ApproveError(f"{file} is not in out/{job['id']}/ (outputs: {', '.join(outs) or 'none listed'})")
        return p
    if pick is not None:
        if not 1 <= pick <= len(outs):
            raise ApproveError(f"--pick {pick}: the job has {len(outs)} output(s): {', '.join(outs)}")
        return out_dir / outs[pick - 1]
    if len(outs) == 1:
        return out_dir / outs[0]
    if not outs:
        raise ApproveError(f"job {job['id']} lists no outputs; name one with --file")
    raise ApproveError(f"job {job['id']} has {len(outs)} outputs — choose one with --pick N or --file NAME: " + ", ".join(outs))


def _inside(p: Path, root: Path) -> bool:
    try:
        p.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def approve(cfg: dict, job_id: str, wanted_name: str, game: str | None = None, file: str | None = None,
            pick: int | None = None, dry_run: bool = False) -> dict:
    jobs = cfgmod.path_of(cfg, "jobs")
    jp = jobs / "done" / f"{job_id}.json"
    if not jp.exists():
        if (jobs / "failed" / f"{job_id}.json").exists():
            raise ApproveError(f"job {job_id} failed — nothing to approve")
        raise ApproveError(f"no finished job {job_id} in jobs/done/")
    job = json.loads(jp.read_text(encoding="utf-8"))
    game = game or job.get("game") or cfgmod.default_game(cfg)
    gcfg = cfgmod.game_config(cfg, game)
    wanted = load_wanted(cfg, game)
    if wanted_name not in wanted["items"]:
        close = [n for n in wanted["items"] if wanted_name.split("/")[-1] in n][:6]
        raise ApproveError(f"'{wanted_name}' is not in games/{game}/wanted.json" + (f" — did you mean: {', '.join(close)}" if close else ""))
    w = wanted["items"][wanted_name]
    out_dir = _job_dir(cfg, job_id)
    src = _pick_file(job, out_dir, file, pick)
    # licence chain — every model that touched the pixels, checked against today's registry
    ctx = Context(cfg=cfg, root=cfgmod.ROOT)
    parts, read = collect_models(cfg, out_dir)
    chain, ok = licence_chain(ctx, parts)
    if not parts:
        raise ApproveError(f"job {job_id}: no model is recorded in its provenance ({', '.join(read) or 'no prov.json'}) — "
                           "the forge cannot tell what made this picture, so it will not ship it")
    if not ok:
        bad = [c for c in chain if c.get("commercial_ok") is not True]
        lines = [f"  {c['file']}: {c.get('license')} (commercial_ok={c.get('commercial_ok')})" for c in bad]
        fix = ("If you have checked a licence yourself (e.g. the Civitai page), record it:\n"
               "  licence.bat \"<file>\" \"<licence name>\" yes \"<where you checked>\"\n"
               "Non-commercial models can never ship.")
        raise ApproveError(f"refused — not every model behind this picture is known commercial-OK:\n" + "\n".join(lines) + "\n" + fix)
    root = Path(gcfg.get("game_root") or wanted.get("game_root", ""))
    asset_root = Path(gcfg.get("asset_root") or (root / "project" / "assets"))
    dest = root / w["path"]
    if not _inside(dest, asset_root):
        raise ApproveError(f"refused — {dest} is outside the game's asset folder {asset_root}")
    prov_dir = Path(gcfg.get("provenance_dir") or (asset_root / "_provenance"))
    prov_dest = prov_dir / (wanted_name.replace("/", "__") + ".json")
    if not _inside(prov_dest, asset_root):
        raise ApproveError(f"refused — provenance folder {prov_dir} is outside {asset_root}")
    if src.suffix.lower() != Path(dest).suffix.lower():
        raise ApproveError(f"refused — {src.name} is {src.suffix}, the game wants {Path(dest).suffix}")
    from PIL import Image
    with Image.open(src) as im:
        got = list(im.size)
    plan = {"job": job_id, "file": str(src), "wanted": wanted_name, "dest": str(dest), "provenance": str(prov_dest),
            "size": got, "target_size": w.get("target_size"), "licences": chain,
            "size_note": None if not w.get("target_size") or got == w["target_size"] else
            f"size {got[0]}×{got[1]} differs from the target {w['target_size'][0]}×{w['target_size'][1]} — the game scales it; resize first if it must match"}
    if dry_run:
        plan["dry_run"] = True
        return plan
    # back up what is there, then copy
    backup = None
    if dest.exists():
        bdir = _out_root(cfg) / "_approved_backup" / wanted_name.replace("/", "__")
        bdir.mkdir(parents=True, exist_ok=True)
        backup = bdir / f"{datetime.now():%Y%m%d-%H%M%S}_{dest.name}"
        shutil.copyfile(dest, backup)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dest)
    digest = sha256(dest)
    prov_dir.mkdir(parents=True, exist_ok=True)
    record = {"asset": w["path"], "wanted": wanted_name, "approved": datetime.now().isoformat(timespec="seconds"),
              "job_id": job_id, "file": src.name, "sha256": digest, "licences": chain, "commercial_ok": True,
              "made_by": "RPG_Forge (AI-generated with the models listed; see licences)",
              "prov": [json.loads(Path(p).read_text(encoding="utf-8")) for p in read]}
    prov_dest.write_text(json.dumps(record, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
    approved = load_approved(cfg, game)
    approved[wanted_name] = {"job_id": job_id, "file": src.name, "sha256": digest, "dest": w["path"],
                             "provenance": str(prov_dest), "date": record["approved"], "licences": chain}
    (game_dir(cfg, game) / "approved.json").write_text(json.dumps(approved, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
    _note_in_batch(cfg, game, job, wanted_name, src.name)
    _ledger(cfg, game, wanted_name, job_id, src.name, w["path"], dest, digest, chain, backup)
    plan["sha256"] = digest
    return plan


def _ledger(cfg, game, wanted_name, job_id, file, rel, dest, digest, chain, backup) -> None:
    """Night 4 (F3): approve copies into the game, so it is a delivery too — record it in delivered.json so a redo can
    be traced (feedback_in) and undone (deliver undo). Never lets a ledger problem fail an approval."""
    try:
        import hashlib
        from .night4 import deliver as _dl
        _dl.ledger_add(cfg, game, {"action": "approved", "wanted": wanted_name, "job_id": job_id, "file": file,
                                   "dest": rel, "sha256": digest, "sha1": hashlib.sha1(Path(dest).read_bytes()).hexdigest()[:16],
                                   "licences": chain, "replaced": str(backup) if backup else None})
    except Exception as e:  # noqa: BLE001
        import logging
        logging.getLogger("forge.manifest").warning("could not write the delivery ledger: %s", e)


# ------------------------------------------------------------------ approve a set (N4)
SET_SLOTS = ("", "_n", "_e", "_back", "_over", "_depth")


def _licence_gate(cfg: dict, job_id: str, out_dir: Path) -> tuple[list[dict], list[str]]:
    ctx = Context(cfg=cfg, root=cfgmod.ROOT)
    parts, read = collect_models(cfg, out_dir)
    if not parts:
        raise ApproveError(f"job {job_id}: no model is recorded in its provenance ({', '.join(read) or 'no prov.json'}) — "
                           "the forge cannot tell what made this picture, so it will not ship it")
    chain, ok = licence_chain(ctx, parts)
    # one line per distinct file: a set's steps name the same checkpoint more than once
    uniq, seen = [], set()
    for c in chain:
        if c["file"] not in seen:
            seen.add(c["file"])
            uniq.append(c)
    if not ok:
        bad = [c for c in uniq if c.get("commercial_ok") is not True]
        lines = [f"  {c['file']}: {c.get('license')} (commercial_ok={c.get('commercial_ok')})" for c in bad]
        raise ApproveError("refused — not every model behind this set is known commercial-OK; NOTHING was copied:\n"
                           + "\n".join(lines) + "\nIf you have checked a licence yourself (e.g. the Civitai page), record it:\n"
                           "  licence.bat \"<file>\" \"<licence name>\" yes \"<where you checked>\"\nNon-commercial models can never ship.")
    return uniq, read


def approve_set(cfg: dict, job_id: str, wanted_name: str, game: str | None = None, dry_run: bool = False) -> dict:
    """Approve every slot file of a scene_kit job (painting, _n, _e, _back, _over, _depth) as one set:
    one licence check for the whole chain (the depth model included), all-or-nothing — if any file is refused,
    nothing is copied. One provenance record per file."""
    jobs = cfgmod.path_of(cfg, "jobs")
    jp = jobs / "done" / f"{job_id}.json"
    if not jp.exists():
        if (jobs / "failed" / f"{job_id}.json").exists():
            raise ApproveError(f"job {job_id} failed — nothing to approve")
        raise ApproveError(f"no finished job {job_id} in jobs/done/")
    job = json.loads(jp.read_text(encoding="utf-8"))
    game = game or job.get("game") or cfgmod.default_game(cfg)
    gcfg = cfgmod.game_config(cfg, game)
    wanted = load_wanted(cfg, game)
    items = wanted["items"]
    if wanted_name not in items:
        close = [n for n in items if wanted_name.split("/")[-1] in n and not items[n].get("set_of")][:6]
        raise ApproveError(f"'{wanted_name}' is not in games/{game}/wanted.json" + (f" — did you mean: {', '.join(close)}" if close else ""))
    if items[wanted_name].get("set_of"):
        raise ApproveError(f"'{wanted_name}' is one slot of {items[wanted_name]['set_of']} — approve the set by the painting's name")
    out_dir = _job_dir(cfg, job_id)
    top = out_dir / "prov.json"
    prov = json.loads(top.read_text(encoding="utf-8")) if top.exists() else {}
    slots = prov.get("slots") or (job.get("result") or {}).get("slots")
    if not prov.get("set") or not slots:
        raise ApproveError(f"job {job_id} is not a scene set (made by {job.get('type')}); use approve without --set, "
                           "or make the set with a scene_kit job")
    chain, read = _licence_gate(cfg, job_id, out_dir)
    root = Path(gcfg.get("game_root") or wanted.get("game_root", ""))
    asset_root = Path(gcfg.get("asset_root") or (root / "project" / "assets"))
    prov_dir = Path(gcfg.get("provenance_dir") or (asset_root / "_provenance"))
    main_path = items[wanted_name]["path"]
    stem = main_path[:-4] if main_path.lower().endswith(".png") else main_path
    from PIL import Image
    rows, problems = [], []
    main_size = None
    for sfx in SET_SLOTS:
        fname = slots.get(sfx or "_main")
        if not fname:
            continue
        src = out_dir / fname
        name = wanted_name + sfx
        w = items.get(name) or {"path": f"{stem}{sfx}.png", "target_size": None}     # an older wanted.json: derive the path
        dest = root / w["path"]
        pdest = prov_dir / (name.replace("/", "__") + ".json")
        if not src.exists():
            problems.append(f"{fname}: not in out/{job_id}/")
            continue
        if not _inside(dest, asset_root) or not _inside(pdest, asset_root):
            problems.append(f"{name}: {dest} is outside the game's asset folder {asset_root}")
            continue
        with Image.open(src) as im:
            size = list(im.size)
        if sfx == "":
            main_size = size
        rows.append({"slot": sfx or "(painting)", "wanted": name, "file": str(src), "dest": str(dest), "provenance": str(pdest),
                     "size": size, "target_size": w.get("target_size"), "replaces": dest.exists()})
    if "" not in [r["wanted"][len(wanted_name):] for r in rows]:
        problems.append("the set has no painting (slot '')")
    for r in rows:
        sfx = r["wanted"][len(wanted_name):]
        if main_size and sfx not in ("", "_back") and r["size"] != main_size:
            problems.append(f"{Path(r['file']).name} is {r['size'][0]}×{r['size'][1]}, the painting is {main_size[0]}×{main_size[1]} — the contract wants them equal")
        if main_size and sfx == "_back" and (r["size"][1] != main_size[1] or r["size"][0] < main_size[0]):
            problems.append(f"{Path(r['file']).name} is {r['size'][0]}×{r['size'][1]} — _back must be the painting's height and at least its width")
    missing = [s for s in SET_SLOTS if (s or "_main") not in slots]
    if problems:
        raise ApproveError("refused — NOTHING was copied:\n  " + "\n  ".join(problems))
    plan = {"job": job_id, "wanted": wanted_name, "set": True, "rows": rows, "licences": chain,
            "missing_slots": [wanted_name + s for s in missing], "conditions": licence_conditions(cfg, chain),
            "size_note": None if not items[wanted_name].get("target_size") or main_size == items[wanted_name]["target_size"] else
            f"painting {main_size[0]}×{main_size[1]} differs from the target {items[wanted_name]['target_size'][0]}×{items[wanted_name]['target_size'][1]} — the game scales it"}
    if dry_run:
        plan["dry_run"] = True
        return plan
    stamp = f"{datetime.now():%Y%m%d-%H%M%S}"
    approved = load_approved(cfg, game)
    prov_dir.mkdir(parents=True, exist_ok=True)
    provs = [json.loads(Path(p).read_text(encoding="utf-8")) for p in read]
    for r in rows:
        dest, src = Path(r["dest"]), Path(r["file"])
        backup = None
        if dest.exists():
            bdir = _out_root(cfg) / "_approved_backup" / r["wanted"].replace("/", "__")
            bdir.mkdir(parents=True, exist_ok=True)
            backup = bdir / f"{stamp}_{dest.name}"
            shutil.copyfile(dest, backup)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
        digest = sha256(dest)
        rel = str(dest.relative_to(root)).replace("\\", "/") if _inside(dest, root) else str(dest)
        _ledger(cfg, game, r["wanted"], job_id, src.name, rel, dest, digest, chain, backup)
        record = {"asset": rel, "wanted": r["wanted"], "set": wanted_name, "slot": r["slot"],
                  "approved": datetime.now().isoformat(timespec="seconds"), "job_id": job_id, "file": src.name,
                  "sha256": digest, "licences": chain, "commercial_ok": True,
                  "made_by": "RPG_Forge (AI-generated with the models listed; see licences)", "prov": provs}
        Path(r["provenance"]).write_text(json.dumps(record, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
        approved[r["wanted"]] = {"job_id": job_id, "file": src.name, "sha256": digest, "dest": rel, "set": wanted_name,
                                 "provenance": r["provenance"], "date": record["approved"], "licences": chain}
        r["sha256"] = digest
    (game_dir(cfg, game) / "approved.json").write_text(json.dumps(approved, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
    _note_in_batch(cfg, game, job, wanted_name, "(set) " + ", ".join(Path(r["file"]).name for r in rows))
    return plan


def licence_conditions(cfg: dict, chain: list[dict], root: Path | None = None) -> list[str]:
    """Conditions attached to commercial use (e.g. a revenue cap), from models/models.json
    `licence_condition` — printed wherever such a model is in a chain. Night 3B: also the `licence_condition` of an
    entry in models/licences.json (an outside tool recorded with `handoff tool add`)."""
    root = Path(root or cfgmod.ROOT)
    out = []
    files = {c.get("file") for c in chain}
    reg = root / "models" / "models.json"
    if reg.exists():
        data = json.loads(reg.read_text(encoding="utf-8")).get("models", {})
        for mname, m in data.items():
            cond = m.get("licence_condition")
            if not cond:
                continue
            names = {Path(x).name for x in m.get("files", [])} | set((m.get("save_as") or {}).values()) | set(m.get("aliases") or [])
            hit = sorted(files & names)
            if hit:
                out.append(f"{hit[0]} ({mname}): {cond}")
    local = root / "models" / "licences.json"
    if local.exists():
        try:
            recs = json.loads(local.read_text(encoding="utf-8"))
        except ValueError:
            recs = {}
        for key in sorted(files & set(recs)):
            cond = (recs.get(key) or {}).get("licence_condition")
            if cond:
                out.append(f"{key} ({recs[key].get('kind') or 'licence on file'}): {cond}")
    return out


def _note_in_batch(cfg: dict, game: str, job: dict, wanted_name: str, file: str) -> None:
    b = job.get("batch")
    if not b or not re.fullmatch(r"[\w.\-]+", str(b)):
        return
    p = game_dir(cfg, game) / "batches" / f"{b}.json"
    if not p.exists():
        return
    data = json.loads(p.read_text(encoding="utf-8"))
    lst = data.setdefault("approved", [])
    lst[:] = [x for x in lst if not (isinstance(x, dict) and x.get("wanted") == wanted_name)]
    lst.append({"wanted": wanted_name, "job": job["id"], "name": job.get("name"), "file": file})
    p.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")


# ------------------------------------------------------------------ licences
def record_licence(cfg: dict, file: str, licence: str, commercial_ok: bool, note: str = "") -> Path:
    """models/licences.json — a licence a person checked (a Civitai checkpoint or LoRA). The forge never guesses one."""
    p = cfgmod.ROOT / "models" / "licences.json"
    data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    data[Path(file).name] = {"license": licence, "commercial_ok": bool(commercial_ok),
                             "checked": f"{datetime.now():%Y-%m-%d}" + (f" — {note}" if note else "")}
    p.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
    return p


def licence_report(cfg: dict, game: str) -> str:
    approved = load_approved(cfg, game)
    lines = [f"# Licences of approved assets — {game}", "", f"Generated {datetime.now():%Y-%m-%d %H:%M} by `python -m forge licences`.", ""]
    if not approved:
        lines.append("Nothing approved yet.")
    for name, a in sorted(approved.items()):
        lines.append(f"## {name}")
        lines.append(f"`{a['dest']}` — job `{a['job_id']}` / {a['file']} — approved {a['date']}")
        for c in a.get("licences") or []:
            lines.append(f"- {c.get('role')}: `{c.get('file')}` — {c.get('license')} — commercial OK: {c.get('commercial_ok')}")
        for cond in licence_conditions(cfg, a.get("licences") or []):
            lines.append(f"- ⚠ **condition:** {cond}")
        lines.append("")
    lines += outside_tool_lines()                       # BUILD 116: the outside tools' own licence records
    return "\n".join(lines) + "\n"


def outside_tool_lines(root: Path | None = None) -> list[str]:
    """The licence record of every outside tool on file in models/licences.json (Filter Forge's, for one): what its
    results may be used for, and on whose word. These lines are what each result's prov.json carries."""
    f = Path(root or cfgmod.ROOT) / "models" / "licences.json"
    try:
        table = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    rows = [(k, r) for k, r in table.items() if isinstance(r, dict) and r.get("kind") == "outside tool"]
    if not rows:
        return []
    out = ["## Outside tools on file", "", "Each result an outside tool makes carries this line in its prov.json.", ""]
    for k, r in sorted(rows):
        cover = f" (covers every {r.get('tool') or k} {r['covers_major']}.x)" if r.get("covers_major") else ""
        out.append(f"- **{k}**{cover} — {r.get('license')} — commercial OK: {r.get('commercial_ok')}")
        if r.get("licence_condition"):
            out.append(f"  - ⚠ condition: {r['licence_condition']}")
        if r.get("checked"):
            out.append(f"  - recorded: {r['checked']}")
    return out + [""]
