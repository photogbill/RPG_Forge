"""godot.import — bring a game's Godot project up to date with its files (BUILD 118, Claude Opus, forge chat, 2026-11-28).

A Godot project has to *import* a new model, picture or sound before the game can load it: until then the game finds
nothing at that path (a scatter recipe draws its grey stand-in, a stage its grey box). The editor does it when it opens;
headless it is one command (`<godot console> --headless --path <project> --import`). A session working through the
connector could not run that command (its shell is not the game's machine), so new art sat unimported until the person
ran a .bat. Now the forge runs it, on the machine the forge runs on, for whichever game is open.

The game's adapter says how (`import_command()` → the command as a list); a game whose adapter has none is refused with
that reason. Nothing here names a game.

    python -m forge.godotops import [--game <id>] [--wait]
    python -m forge.godotops status [<run id>]

Every run gets out/godot/<stamp>_import/: the command (command.json), Godot's whole output (log.txt) and result.json
(how long, the exit code, how many files Godot says it imported, any errors). One import at a time per game.
"""
from __future__ import annotations

import json
import logging
import re
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

_log = logging.getLogger("forge.godotops")
_LOCK = threading.Lock()
_RUNNING: dict = {}          # game id -> run id


class GodotError(Exception):
    pass


def runs_dir(cfg: dict) -> Path:
    from . import config as cfgmod
    d = cfgmod.path_of(cfg, "out") / "godot"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _adapter(cfg: dict, gid: str):
    from .suite import games
    return games.adapter(cfg, gid)


def command(cfg: dict, gid: str) -> list:
    adp = _adapter(cfg, gid)
    fn = getattr(adp, "import_command", None) if adp is not None else None
    if not callable(fn):
        raise GodotError(f"the game {gid!r} has no import_command in its adapter — it can't be imported from the forge yet")
    try:
        cmd = fn()
    except ValueError as e:
        raise GodotError(str(e))
    if not cmd:
        raise GodotError("the game's adapter gave no import command")
    return [str(x) for x in cmd]


def _summarise(text: str) -> dict:
    lines = text.splitlines()
    errors = [l.strip() for l in lines if re.search(r"\b(ERROR|SCRIPT ERROR)\b", l)]
    imported = sum(1 for l in lines if re.search(r"\[\s*\d+%\s*\].*(import|Importing)|^\s*Importing", l, re.I))
    return {"lines": len(lines), "imported_lines": imported, "errors": errors[:40], "error_count": len(errors)}


LAYOUT_DONE = "loading_editor_layout"   # the last thing --import prints: past it, the import is finished
QUIET_AFTER_LAYOUT_S = 90                # 2026-11-28: a headless --import printed its editor layout and never quit (27
                                         # minutes); every file was imported. Past the layout and quiet this long, it is ended.
TIMEOUT_S = 1800


def _note_pid(folder: Path, pid: int) -> None:
    cj = folder / "command.json"
    try:
        d = json.loads(cj.read_text(encoding="utf-8"))
        d["pid"] = pid
        cj.write_text(json.dumps(d, indent=1), encoding="utf-8")
    except (OSError, ValueError):
        pass


def _watch(p, log_path: Path):
    """Wait for Godot; end it when it has finished importing but not quit, or after TIMEOUT_S."""
    t0 = time.time()
    while True:
        try:
            return p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass
        try:
            text = log_path.read_text(encoding="utf-8", errors="replace")
            quiet = time.time() - log_path.stat().st_mtime
        except OSError:
            text, quiet = "", 0.0
        if LAYOUT_DONE in text and "[ DONE ]" in text.split(LAYOUT_DONE)[-1] and quiet > QUIET_AFTER_LAYOUT_S:
            _log.warning("godot import: finished but did not quit (quiet %.0f s after its layout) — ending it", quiet)
            p.kill()
            p.wait(timeout=30)
            return "finished; Godot did not quit by itself and was ended"
        if time.time() - t0 > TIMEOUT_S:
            p.kill()
            p.wait(timeout=30)
            return "timeout (30 minutes)"


def _alive(pid) -> bool:
    if not pid:
        return False
    try:
        if sys.platform == "win32":
            out = subprocess.run(["tasklist", "/FI", f"PID eq {int(pid)}", "/NH"], capture_output=True, text=True, timeout=10).stdout
            return str(int(pid)) in out
        import os
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def _go(cfg: dict, gid: str, rid: str, folder: Path, cmd: list, cwd: str, who: str) -> dict:
    t0 = time.time()
    log_path = folder / "log.txt"
    code = None
    try:
        with open(log_path, "w", encoding="utf-8", errors="replace") as lf:
            flags = 0x00004000 if sys.platform == "win32" else 0          # BELOW_NORMAL_PRIORITY_CLASS
            p = subprocess.Popen(cmd, cwd=cwd or None, stdout=lf, stderr=subprocess.STDOUT, creationflags=flags)
            _note_pid(folder, p.pid)
            code = _watch(p, log_path)
    except OSError as e:
        code = f"could not start: {e}"
    text = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
    res = {"id": rid, "game": gid, "who": who, "exit": code, "seconds": round(time.time() - t0, 1),
           "finished": datetime.now().isoformat(timespec="seconds"), **_summarise(text)}
    (folder / "result.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    _log.info("godot import %s for %s: exit %s in %.0f s, %d error lines", rid, gid, code, res["seconds"], res["error_count"])
    with _LOCK:
        _RUNNING.pop(gid, None)
    return res


def start(cfg: dict, gid: str, who: str, wait: bool = False) -> dict:
    if not who:
        raise GodotError("say who is asking (who)")
    cmd = command(cfg, gid)
    with _LOCK:
        if gid in _RUNNING:
            return {"id": _RUNNING[gid], "state": "running", "message": "an import is already running for this game"}
        rid = datetime.now().strftime("%Y%m%d-%H%M%S") + "_import"
        _RUNNING[gid] = rid
    folder = runs_dir(cfg) / rid
    folder.mkdir(parents=True, exist_ok=True)
    adp = _adapter(cfg, gid)
    cwd = str(getattr(adp, "root", "") or "")
    (folder / "command.json").write_text(json.dumps({"cmd": cmd, "cwd": cwd, "game": gid, "who": who,
                                                     "started": datetime.now().isoformat(timespec="seconds")}, indent=1), encoding="utf-8")
    _log.info("godot import %s for %s by %s: %s", rid, gid, who, " ".join(cmd))
    if wait:
        r = _go(cfg, gid, rid, folder, cmd, cwd, who)
        return {"state": "done", **r, "folder": str(folder)}
    threading.Thread(target=_go, args=(cfg, gid, rid, folder, cmd, cwd, who), daemon=True).start()
    return {"id": rid, "state": "running", "folder": str(folder)}


def status(cfg: dict, rid: str = "") -> dict:
    d = runs_dir(cfg)
    folders = sorted([p for p in d.iterdir() if p.is_dir()], reverse=True)
    if rid:
        folders = [p for p in folders if p.name == rid]
        if not folders:
            raise GodotError(f"no import run {rid!r}")
    out = []
    for p in folders[:20]:
        r = p / "result.json"
        if r.exists():
            out.append({"state": "done", **json.loads(r.read_text(encoding="utf-8")), "folder": str(p)})
        else:
            tail = ""
            lg = p / "log.txt"
            if lg.exists():
                tail = "\n".join(lg.read_text(encoding="utf-8", errors="replace").splitlines()[-5:])
            pid = None
            try:
                pid = json.loads((p / "command.json").read_text(encoding="utf-8")).get("pid")
            except (OSError, ValueError):
                pass
            state = "running" if _alive(pid) else ("stopped without a result (the forge restarted, or Godot was ended)" if pid else "unknown (started before runs kept their pid)")
            out.append({"id": p.name, "state": state, "pid": pid, "folder": str(p), "log_tail": tail})
    return {"runs": out} if not rid else out[0]


def main(argv: list | None = None) -> int:
    from . import config as cfgmod
    a = list(sys.argv[1:] if argv is None else argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = cfgmod.load()
    if not a or a[0] not in ("import", "status"):
        print(__doc__)
        return 2
    try:
        if a[0] == "status":
            print(json.dumps(status(cfg, a[1] if len(a) > 1 else ""), indent=1))
            return 0
        if "--game" in a:
            gid = a[a.index("--game") + 1]
        else:
            from .suite.server import current_game
            gid = current_game(cfg)
        r = start(cfg, gid, "William", wait="--wait" in a)
        print(json.dumps(r, indent=1))
        return 0 if r.get("exit", 0) in (0, None) else 1
    except GodotError as e:
        print("godot import refused:", e)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
