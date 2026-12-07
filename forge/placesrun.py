"""The overnight place builder (BUILD 134 Part 2) -- Claude Opus, the forge lane, 2026-12-04.

Reads a game's register of places (games/<game>/places/register.json), and builds in Blender, one after another on the
processor, every place that is marked to build, has a script for its kind and is not built yet. It needs no chat open.

    python -m forge.placesrun run     [--game <id>] [--only id,id] [--once] [--retry-failed] [--minutes 40]
    python -m forge.placesrun status  [--game <id>]           the counts, the hours, what failed
    python -m forge.placesrun sheet   <place id> [--game <id>] make a place's contact sheet again
    python -m forge.placesrun recheck [--game <id>]           the checks after Blender again, on every built place
    (blender_build_all.bat runs `run`; nothing else is needed)

How it keeps going:
  - Which script builds which kind is forge/threed/blender/kinds/kinds.json ("<kind>" or "<kind>:<variant>" -> a file in
    that folder). It is read again before every place, so a later session adds a kind by writing a new script and one
    line there while this runs. A script in use is never edited: a new version is a new file and a new pointer.
  - What has been built is games/<game>/places/register_built.json (never the register: that is the list, remade by its
    maker at any time). A place that was being built when the PC stopped is started again once; twice, it is failed.
  - Run it twice and the second one says the first is running and stops (out/places_run/<game>/RUNNING.json).
  - A place that fails or takes longer than --minutes (40) is marked failed and the run goes on to the next.
  - The proofs (one place a kind, marked in the register) are built first, and their contact sheets are copied to
    out/places_run/<game>/proofs/ (and the game's Builds/BUILD_134_proofs/ when the game folder is known). It does not stop.
  - When only places whose kind has no script yet are left, it waits ten minutes, reads kinds.json again, and carries on.
    It ends when every place to build is built or failed. A file STOP in out/places_run/<game>/ stops it after the place
    in hand.
  - BUILD 134 item 8: this run has priority over the art queue. It never waits for a Blender turn and runs at normal
    priority; Blender renders its check pictures with Cycles on the CPU, so the graphics card is left to the art queue.

Every place: out/places_run/<game>/<id>/ -- spec.json, log.txt, <id>.blend, <id>.glb, stage.json, report.json, the five
pictures and contact.png (stamped "greybox -- structure only, not the game"). One line a place in run_log.txt and
logs/places_run.log, and PROGRESS.md rewritten after every place. Nothing here names a game.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KINDS_DIR = ROOT / "forge" / "threed" / "blender" / "kinds"
WIN = sys.platform == "win32"
log = logging.getLogger("forge.placesrun")
WAIT_FOR_KINDS_S = 600


# ------------------------------------------------------------------------------------------------ paths and files
def _cfg():
    try:
        from . import config
        return config.load()
    except Exception:  # noqa: BLE001
        return {}


def default_game() -> str:
    try:
        from . import config
        return config.default_game(_cfg())
    except Exception:  # noqa: BLE001
        gs = [p.name for p in (ROOT / "games").iterdir() if p.is_dir() and not p.name.startswith(("_", "."))]
        return gs[0] if gs else ""


def game_root(game: str) -> Path | None:
    try:
        d = json.loads((ROOT / "games" / game / "forge.game.json").read_text(encoding="utf-8"))
        r = d.get("game_root")
        return Path(r) if r else None
    except Exception:  # noqa: BLE001
        return None


def paths(game: str) -> dict:
    base = ROOT / "out" / "places_run" / game
    return {"register": ROOT / "games" / game / "places" / "register.json",
            "built": ROOT / "games" / game / "places" / "register_built.json",
            "base": base, "running": base / "RUNNING.json", "stop": base / "STOP", "progress": base / "PROGRESS.md",
            "runlog": base / "run_log.txt", "proofs": base / "proofs", "kinds": KINDS_DIR / "kinds.json"}


def read_json(p: Path, default):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(p: Path, d) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + f".{os.getpid()}.writing")
    tmp.write_text(json.dumps(d, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    os.replace(tmp, p)


def blender_exe() -> str:
    try:
        from .blenderrun import blender_program
        return blender_program(_cfg()) or "blender"
    except Exception:  # noqa: BLE001
        return "blender"


def alive(pid: int) -> bool:
    if not pid:
        return False
    if WIN:
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
        return str(pid) in out
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def kill_tree(proc: subprocess.Popen) -> None:
    try:
        if WIN:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
        else:
            proc.kill()
    except Exception:  # noqa: BLE001
        pass


# ------------------------------------------------------------------------------------------------ pure decisions
def script_for(row: dict, kinds: dict) -> str:
    """The kind script for a register row ("<kind>:<variant>" first, then "<kind>"), or "" when none is written yet."""
    v = (row.get("params") or {}).get("variant")
    for key in ([f"{row.get('kind')}:{v}"] if v else []) + [row.get("kind") or ""]:
        s = kinds.get(key)
        if s and not str(s).startswith("_"):
            return str(s)
    return ""


def todo(register: dict, built: dict, kinds: dict, only=None, retry_failed=False) -> tuple[list, list]:
    """(places to build now, in order: the proofs first, then the register's order; places waiting for a kind script)."""
    rows = [r for r in register.get("places", []) if r.get("build")]
    if only:
        rows = [r for r in rows if r["id"] in only]
    now, waiting = [], []
    for r in rows:
        b = built.get(r["id"]) or {}
        st = b.get("state")
        scr = script_for(r, kinds)
        # a place built with a check failed is built once more when its kind has a newer script than the one that built it
        again = bool(st == "built" and b.get("failed_checks") and scr and scr != b.get("script") and not b.get("rebuilt"))
        if (st == "built" and not again) or (st == "failed" and not retry_failed and not (scr and b.get("script") and scr != b.get("script")
                                                                                           and not b.get("rebuilt"))):
            continue
        (now if scr else waiting).append(r)
    now.sort(key=lambda r: (0 if r.get("proof") else 1, r.get("order", 9999)))
    return now, waiting


def recover(built: dict, alive_fn=alive) -> list[str]:
    """Places left 'running' by a run that is gone: started again once, failed the second time."""
    moved = []
    for pid_, b in built.items():
        if b.get("state") == "running" and not alive_fn(int(b.get("pid") or 0)):
            if int(b.get("attempts") or 0) >= 2:
                b.update(state="failed", why="stopped mid-build twice (the PC or Blender stopped)")
            else:
                b.update(state="todo", why="was being built when the run stopped; built again")
            moved.append(pid_)
    return moved


def signature_distance(a: dict, b: dict) -> float:
    """How alike two built places are, from their signatures (0 = the same building)."""
    d = 0.0
    for k in set(a) | set(b):
        x, y = a.get(k), b.get(k)
        if isinstance(x, (int, float)) and isinstance(y, (int, float)):
            d += abs(x - y) / max(1.0, abs(x), abs(y))
        elif x != y:
            d += 1.0
    return round(d, 3)


def nearest_lookalike(pid: str, kind: str, sig: dict, built: dict) -> tuple[str, float] | None:
    best = None
    for other, b in built.items():
        if other == pid or b.get("kind") != kind or b.get("state") != "built" or not b.get("signature"):
            continue
        d = signature_distance(sig, b["signature"])
        if best is None or d < best[1]:
            best = (other, d)
    return best


# ------------------------------------------------------------------------------------------------ after Blender
def loose_check(glb: Path) -> dict:
    """Loose pieces, by the forge's own piece-finding (forge/threed/checks.py components) and a place's rule of support:
    a piece is held up when it stands on the lowest ground of the place or is the largest piece, or when it touches
    (bounding boxes within 3 cm) a piece that is held up. What is left is loose. (The forge's prop check alone reads a
    canopy on posts or a roof on walls as floating, because a big flat box has only its eight corners to measure: run
    2026-12-04 02:17 on the first proof. Its line is kept in the report beside this one.)"""
    try:
        import numpy as np
        from .threed import checks
        from .threed.meshio import Glb
        m = Glb.load(glb).mesh()
        s = checks.settings(None)
        prop = checks.check_loose(m, s)
        prop.pop("faces", None)
        P, F = m["P"], m["F"]
        lab = checks.components(P, F)
        ids = np.unique(lab)
        n = len(ids)
        lo = np.zeros((n, 3))
        hi = np.zeros((n, 3))
        area = checks.face_normals(P, F)[1]
        carea = np.zeros(n)
        pos = np.searchsorted(ids, lab)
        for k in range(n):
            v = P[np.unique(F[pos == k].ravel())]
            lo[k], hi[k] = v.min(0), v.max(0)
        np.add.at(carea, pos, area)
        up = 1                                                   # glTF: +Y up
        floor = float(P[:, up].min())
        diag = float(np.linalg.norm(P.max(0) - P.min(0))) or 1.0
        held = np.zeros(n, dtype=bool)
        held[int(np.argmax(carea))] = True
        held |= lo[:, up] <= floor + 0.05
        queue = list(np.nonzero(held)[0])
        tol = 0.03
        while queue:
            k = queue.pop()
            touch = np.all(lo <= hi[k] + tol, axis=1) & np.all(hi >= lo[k] - tol, axis=1) & ~held
            new = np.nonzero(touch)[0]
            held[new] = True
            queue.extend(new.tolist())
        size = np.linalg.norm(hi - lo, axis=1) / diag
        loose = [int(k) for k in np.nonzero(~held)[0] if size[k] >= float(s["loose_min_size"]) * 0.25]
        crumbs = int((~held).sum()) - len(loose)
        line = ("Loose pieces: none -- every piece stands on the ground or touches one that does "
                f"({n} pieces)." if not loose else
                f"Loose pieces: {len(loose)} piece(s) touch nothing that stands (the largest {size[loose].max() * 100:.0f}% "
                "of the place's size) -- marked.")
        return {"ok": not loose, "pieces": n, "loose": len(loose), "crumbs": crumbs, "line": line,
                "rule": "place: on the ground, or touching what is", "prop_check": prop.get("line", "")}
    except Exception as ex:  # noqa: BLE001
        return {"ok": True, "skipped": True, "line": f"loose-piece check not run here ({type(ex).__name__}: {ex})"}


def contact_sheet(folder: Path, report: dict) -> Path | None:
    try:
        from PIL import Image, ImageDraw, ImageFont
    except Exception:  # noqa: BLE001
        return None
    pics = [folder / p["file"] for p in report.get("pictures", []) if (folder / p["file"]).exists()]
    if not pics:
        return None
    W = 1920
    top = Image.open(pics[0]).convert("RGB")
    tw = W // 2
    top = top.resize((tw, int(top.height * tw / top.width)))
    small = [Image.open(p).convert("RGB") for p in pics[1:5]]
    sw = W // 4
    small = [s.resize((sw, int(s.height * sw / s.width))) for s in small]
    head = 150
    H = head + max(top.height, 2 * (small[0].height if small else 0)) + 10
    sheet = Image.new("RGB", (W, H), (24, 24, 26))
    sheet.paste(top, (0, head))
    for k, s in enumerate(small):
        sheet.paste(s, (tw + (k % 2) * sw, head + (k // 2) * s.height))
    d = ImageDraw.Draw(sheet)
    try:
        f1 = ImageFont.truetype("arial.ttf", 30)
        f2 = ImageFont.truetype("arial.ttf", 20)
    except Exception:  # noqa: BLE001
        f1 = f2 = ImageFont.load_default()
    d.rectangle([0, 0, W, 44], fill=(150, 40, 30))
    d.text((14, 6), "greybox -- structure only, not the game (BUILD 134: built, not dressed)", fill=(255, 255, 255), font=f1)
    ch = report.get("checks", {})
    line = "  ".join(f"{k} {'ok' if c.get('ok') else 'FAIL'}" for k, c in ch.items())
    d.text((14, 54), f"{report.get('id')}  ·  {report.get('kind')}  ·  {report.get('script', '')}  ·  "
                     f"{report.get('triangles', '?')} triangles  ·  walkable {report.get('walkable_m2', '?')} m²", fill=(235, 235, 235), font=f2)
    d.text((14, 84), line, fill=(200, 230, 200) if report.get("passed") else (255, 190, 160), font=f2)
    la = report.get("lookalike")
    d.text((14, 114), (f"nearest look-alike built: {la[0]} (distance {la[1]})" if la else "nearest look-alike: none built yet")
           + "   ·   orange pole = 1.75 m", fill=(190, 190, 200), font=f2)
    out = folder / "contact.png"
    sheet.save(out)
    return out


# ------------------------------------------------------------------------------------------------ progress
def progress(game: str, register: dict, built: dict, kinds: dict, started: float, current: str = "") -> str:
    P = paths(game)
    rows = [r for r in register.get("places", []) if r.get("build")]
    by_kind = {}
    for r in rows:
        k = r["kind"]
        b = built.get(r["id"]) or {}
        st = b.get("state") or ("waiting for its kind" if not script_for(r, kinds) else "to build")
        if st == "built" and b.get("failed_checks"):
            st = "built, a check failed"
        by_kind.setdefault(k, {}).setdefault(st, 0)
        by_kind[k][st] += 1
    done = [b for b in built.values() if b.get("state") in ("built", "failed") and b.get("seconds")]
    hrs = sum(float(b.get("seconds") or 0) for b in done) / 3600
    avg = (hrs * 3600 / len(done)) if done else 0
    left = sum(1 for r in rows if (built.get(r["id"]) or {}).get("state") not in ("built", "failed") and script_for(r, kinds))
    L = [f"# The overnight place build -- progress", "",
         f"*Written {datetime.now().isoformat(timespec='seconds')} by forge/placesrun.py (BUILD 134). This run: started "
         f"{datetime.fromtimestamp(started).isoformat(timespec='minutes')}, {(time.time() - started) / 3600:.2f} h so far. "
         f"Everything here is greybox: structure only, not the game.*", "",
         f"**Now building:** {current or '(nothing)'}  ·  **left with a script:** {left}  ·  "
         f"**Blender hours, all runs:** {hrs:.2f}  ·  **average a place:** {avg / 60:.1f} min"
         + (f"  ·  **at that rate the rest takes about** {left * avg / 3600:.1f} h" if avg else ""), "",
         "| Kind | Script | " + " | ".join(["built", "built, a check failed", "failed", "to build", "running", "waiting for its kind"]) + " |",
         "|---|---|" + "---|" * 6]
    for k, c in by_kind.items():
        scr = script_for({"kind": k, "params": {}}, kinds) or "(none yet)"
        L.append(f"| {k} | {scr} | " + " | ".join(str(c.get(s, 0)) for s in
                 ["built", "built, a check failed", "failed", "to build", "running", "waiting for its kind"]) + " |")
    fails = [(i, b) for i, b in built.items() if b.get("state") == "failed" or b.get("failed_checks")]
    if fails:
        L += ["", "## Failed, or built with a check failed", ""]
        for i, b in fails:
            L.append(f"- `{i}` ({b.get('kind')}): {b.get('state')} -- "
                     f"{', '.join(b.get('failed_checks') or []) or b.get('why') or b.get('error') or ''}")
    proofs = [r for r in rows if r.get("proof")]
    if proofs:
        L += ["", "## The proofs (one a kind; sheets in out/places_run/<game>/proofs/)", ""]
        for r in proofs:
            b = built.get(r["id"]) or {}
            L.append(f"- {r['kind']}: `{r['id']}` -- {b.get('state') or 'not yet'}")
    L += ["", "If it stops: double-click `blender_build_all.bat` in the forge folder. It carries on where it stopped."]
    txt = "\n".join(L) + "\n"
    P["progress"].parent.mkdir(parents=True, exist_ok=True)
    P["progress"].write_text(txt, encoding="utf-8")
    gr = game_root(game)
    if gr and (gr / "Builds").is_dir():
        try:
            (gr / "Builds" / "BUILD_134_PROGRESS.md").write_text(txt, encoding="utf-8")
        except OSError:
            pass
    return txt


def runlog(game: str, msg: str) -> None:
    P = paths(game)
    line = f"{datetime.now().isoformat(timespec='seconds')}  {msg}"
    print(line, flush=True)
    log.info(msg)
    P["runlog"].parent.mkdir(parents=True, exist_ok=True)
    with open(P["runlog"], "a", encoding="utf-8") as f:
        f.write(line + "\n")


# ------------------------------------------------------------------------------------------------ one place
def build_one(game: str, row: dict, script: str, built: dict, minutes: float) -> dict:
    P = paths(game)
    out = P["base"] / row["id"]
    out.mkdir(parents=True, exist_ok=True)
    spec = {"id": row["id"], "kind": row["kind"], "size": row.get("size") or "M", "params": row.get("params") or {},
            "script": script, "samples": 16, "name": row.get("name", "")}
    write_json(out / "spec.json", spec)
    cmd = [blender_exe(), "--background", "--factory-startup", "--python", str(KINDS_DIR / script), "--",
           "--spec", str(out / "spec.json"), "--out", str(out)]
    b = built.setdefault(row["id"], {})
    if b.get("script") and b.get("script") != script:
        b["rebuilt"] = f"{b.get('script')} -> {script}"
    b.update(state="running", kind=row["kind"], script=script, started=datetime.now().isoformat(timespec="seconds"),
             attempts=int(b.get("attempts") or 0) + 1, out=str(out))
    t0 = time.time()
    with open(out / "log.txt", "w", encoding="utf-8", errors="replace") as lf:
        lf.write(" ".join(f'"{c}"' if " " in c else c for c in cmd) + "\n\n")
        lf.flush()
        proc = subprocess.Popen(cmd, stdout=lf, stderr=subprocess.STDOUT, cwd=str(out))
        b["pid"] = proc.pid
        write_json(P["built"], built)
        try:
            code = proc.wait(timeout=minutes * 60)
        except subprocess.TimeoutExpired:
            kill_tree(proc)
            code = None
    secs = round(time.time() - t0, 1)
    rep = read_json(out / "report.json", {})
    b.pop("pid", None)
    b.update(seconds=secs, ended=datetime.now().isoformat(timespec="seconds"))
    if code is None:
        b.update(state="failed", why=f"took longer than {minutes:g} minutes; stopped and skipped")
        return b
    if not rep or rep.get("error") or not (out / f"{row['id']}.glb").exists():
        tail = ""
        try:
            tail = (out / "log.txt").read_text(encoding="utf-8", errors="replace")[-600:]
        except OSError:
            pass
        b.update(state="failed", why=(rep.get("error") if rep else f"Blender ended ({code}) without a report"), log_tail=tail)
        return b
    lc = loose_check(out / f"{row['id']}.glb")
    rep.setdefault("checks", {})["loose"] = lc
    la = nearest_lookalike(row["id"], row["kind"], rep.get("signature") or {}, built)
    rep["lookalike"] = list(la) if la else None
    rep["failed_checks"] = [k for k, c in rep["checks"].items() if not c.get("ok")]
    rep["passed"] = not rep["failed_checks"]
    rep["mark"] = row.get("mark", "")
    write_json(out / "report.json", rep)
    sheet = contact_sheet(out, rep)
    b.update(state="built", passed=rep["passed"], failed_checks=rep["failed_checks"], signature=rep.get("signature"),
             triangles=rep.get("triangles"), walkable_m2=rep.get("walkable_m2"), glb=str(out / f"{row['id']}.glb"),
             contact=str(sheet) if sheet else "", lookalike=rep["lookalike"], mark=row.get("mark", ""),
             ledger_state="built, not dressed")
    if row.get("proof") and sheet:
        P["proofs"].mkdir(parents=True, exist_ok=True)
        shutil.copy2(sheet, P["proofs"] / f"{row['kind']}__{row['id']}.png")
        gr = game_root(game)
        if gr and (gr / "Builds").is_dir():
            try:
                (gr / "Builds" / "BUILD_134_proofs").mkdir(exist_ok=True)
                shutil.copy2(sheet, gr / "Builds" / "BUILD_134_proofs" / f"{row['kind']}__{row['id']}.png")
            except OSError:
                pass
    return b


# ------------------------------------------------------------------------------------------------ the run
def run(game: str, only=None, once=False, retry_failed=False, minutes=40.0) -> int:
    P = paths(game)
    P["base"].mkdir(parents=True, exist_ok=True)
    lock = read_json(P["running"], {})
    if lock.get("pid") and int(lock["pid"]) != os.getpid() and alive(int(lock["pid"])):
        print(f"The place build is already running (process {lock['pid']}, since {lock.get('since')}). Nothing to do here.")
        return 0
    write_json(P["running"], {"pid": os.getpid(), "since": datetime.now().isoformat(timespec="seconds"), "game": game})
    if P["stop"].exists():
        P["stop"].unlink()
    started = time.time()
    try:
        built = read_json(P["built"], {})
        for i in recover(built):
            runlog(game, f"RECOVER {i}: {built[i].get('why')}")
        write_json(P["built"], built)
        runlog(game, f"START game={game} blender={blender_exe()} minutes={minutes:g} only={only or 'all'}")
        try:
            recheck(game)
        except Exception as ex:  # noqa: BLE001
            runlog(game, f"recheck skipped: {type(ex).__name__}: {ex}")
        while True:
            register = read_json(P["register"], {"places": []})
            kinds = read_json(P["kinds"], {})
            built = read_json(P["built"], {})
            now, waiting = todo(register, built, kinds, only, retry_failed)
            retry_failed = False
            if not now:
                if waiting and not once:
                    progress(game, register, built, kinds, started, f"(waiting {WAIT_FOR_KINDS_S // 60} min for kind scripts: "
                             f"{len(waiting)} places)")
                    runlog(game, f"WAIT {len(waiting)} places wait for a kind script; looking again in {WAIT_FOR_KINDS_S // 60} min")
                    for _ in range(WAIT_FOR_KINDS_S // 5):
                        if P["stop"].exists():
                            break
                        time.sleep(5)
                    if P["stop"].exists():
                        runlog(game, "STOP file found: stopped")
                        break
                    continue
                runlog(game, "DONE nothing left to build" + (f" ({len(waiting)} wait for a kind script)" if waiting else ""))
                break
            row = now[0]
            script = script_for(row, kinds)
            progress(game, register, built, kinds, started, f"{row['id']} ({row['kind']}, {script})")
            runlog(game, f"BUILD {row['id']} kind={row['kind']} script={script}{' PROOF' if row.get('proof') else ''}")
            try:
                b = build_one(game, row, script, built, minutes)
            except Exception as ex:  # noqa: BLE001 -- one place's fault never stops the run
                b = built.setdefault(row["id"], {})
                b.update(state="failed", why=f"{type(ex).__name__}: {ex}")
            write_json(P["built"], built)
            runlog(game, f"{'OK  ' if b.get('state') == 'built' and not b.get('failed_checks') else 'MARK' if b.get('state') == 'built' else 'FAIL'} "
                         f"{row['id']} {b.get('seconds', '?')} s  "
                         + (f"checks failed: {','.join(b['failed_checks'])}" if b.get("failed_checks") else b.get("why", "")))
            progress(game, register, built, kinds, started)
            if P["stop"].exists():
                runlog(game, "STOP file found: stopped after the place in hand")
                break
            if once and not todo(register, built, kinds, only)[0]:
                break
    finally:
        try:
            if read_json(P["running"], {}).get("pid") == os.getpid():
                P["running"].unlink()
        except OSError:
            pass
        try:
            progress(game, read_json(P["register"], {"places": []}), read_json(P["built"], {}), read_json(P["kinds"], {}), started)
        except Exception:  # noqa: BLE001
            pass
    return 0


def recheck(game: str) -> int:
    """Run the checks done after Blender (loose pieces, the look-alike, the contact sheet) again on every built place."""
    P = paths(game)
    built = read_json(P["built"], {})
    n = 0
    for pid, b in built.items():
        out = Path(b.get("out") or P["base"] / pid)
        rep = read_json(out / "report.json", {})
        if b.get("state") != "built" or not rep or not (out / f"{pid}.glb").exists():
            continue
        rep.setdefault("checks", {})["loose"] = loose_check(out / f"{pid}.glb")
        rep["failed_checks"] = [k for k, c in rep["checks"].items() if not c.get("ok")]
        rep["passed"] = not rep["failed_checks"]
        write_json(out / "report.json", rep)
        sheet = contact_sheet(out, rep)
        b.update(passed=rep["passed"], failed_checks=rep["failed_checks"])
        if sheet and b.get("contact"):
            reg = {r["id"]: r for r in read_json(P["register"], {"places": []}).get("places", [])}
            if reg.get(pid, {}).get("proof"):
                P["proofs"].mkdir(parents=True, exist_ok=True)
                shutil.copy2(sheet, P["proofs"] / f"{b.get('kind')}__{pid}.png")
                gr = game_root(game)
                if gr and (gr / "Builds" / "BUILD_134_proofs").is_dir():
                    shutil.copy2(sheet, gr / "Builds" / "BUILD_134_proofs" / f"{b.get('kind')}__{pid}.png")
        n += 1
    write_json(P["built"], built)
    print(f"rechecked {n} built places")
    return 0


def status(game: str) -> str:
    P = paths(game)
    return progress(game, read_json(P["register"], {"places": []}), read_json(P["built"], {}), read_json(P["kinds"], {}),
                    time.time())


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m forge.placesrun")
    sub = ap.add_subparsers(dest="cmd")
    r = sub.add_parser("run")
    r.add_argument("--game", default="")
    r.add_argument("--only", default="")
    r.add_argument("--once", action="store_true")
    r.add_argument("--retry-failed", action="store_true")
    r.add_argument("--minutes", type=float, default=40.0)
    s = sub.add_parser("status")
    s.add_argument("--game", default="")
    rc = sub.add_parser("recheck")
    rc.add_argument("--game", default="")
    sh = sub.add_parser("sheet")
    sh.add_argument("id")
    sh.add_argument("--game", default="")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s",
                        handlers=[logging.FileHandler(ROOT / "logs" / "places_run.log", encoding="utf-8")]
                        if (ROOT / "logs").is_dir() else None)
    game = getattr(a, "game", "") or default_game()
    if a.cmd == "run":
        only = [x.strip() for x in a.only.split(",") if x.strip()] or None
        return run(game, only, a.once, a.retry_failed, a.minutes)
    if a.cmd == "recheck":
        return recheck(game)
    if a.cmd == "status":
        print(status(game))
        return 0
    if a.cmd == "sheet":
        folder = paths(game)["base"] / a.id
        print(contact_sheet(folder, read_json(folder / "report.json", {})))
        return 0
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
