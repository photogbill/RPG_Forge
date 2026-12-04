"""Pictures to paint from (BUILD 126): the game's paint-source still mode, run from the forge.

`places.paint_source {place, cameras}` starts the game's own still mode for one place (the adapter's
`paint_source_command`), one place at a time, in the background; when the game has quit, every set it wrote is finished
(forge.ops.paint_set: depth.png in 16 bits, what.png on the legend, the checks) and a contact sheet is made. The sets are
in `out/paint_source/<game>/<place>/<camera>_<nn>/` — colour.png, depth.png, what.png, set.json.

It refuses, with a plain reason, while another still is being taken (Take the pictures, or another paint source), while
something holds the graphics card's lock, or while the world queue is running.

A `repaint` job may name a set (`set`) instead of an `init`: it starts from the set's colour.png and is locked by the
set's own depth.png as it is (no depth guessed from the picture); the set's name goes into the painting's provenance
(`set_job` below does that; forge/jobs/paint.py calls it). Nothing here names a game.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from .. import config as cfgmod
from ..log import get
from ..ops import paint_set
from ..threed import world
from .threed import ThreeDRefused, _need, _sign

log = get("suite")

CAMERAS = ("walk", "ground")
_RUNNING: dict = {}                   # gid -> {"place", "started", "left"}


def out_dir(cfg: dict, gid: str) -> Path:
    return cfgmod.path_of(cfg, "out") / "paint_source" / gid


def busy(cfg: dict, gid: str) -> str | None:
    """Why the card is not free for a still now (None = it is)."""
    from . import places3d
    for (g, pid), st in places3d._TAKING.items():
        if g == gid and st.get("left"):
            return f"the look pictures of {pid} are being taken ({st['left']} left)"
    r = _RUNNING.get(gid)
    if r and r.get("left"):
        return f"the paint source of {r['place']} is being taken (since {r['started']})"
    try:
        from ..threed import cardlock
        cl = cardlock.state(cfg)
        if cl.get("held"):
            return f"the graphics card is held by {cl.get('holder')} (since {cl.get('since')})"
    except Exception as e:  # noqa: BLE001 — a lock that can't be read is not a reason to refuse
        log.info("paint_source: card lock unreadable (%s)", e)
    try:
        ls = world.launcher_state(cfg, gid)
        if ls.get("running"):
            return f"the world queue is running ({ls.get('item') or ls.get('step')}) — it has the card"
    except Exception as e:  # noqa: BLE001
        log.info("paint_source: world queue state unreadable (%s)", e)
    return None


def run(cfg: dict, gid: str, pid: str, cameras: list | None, who: str | None, wait: bool = False, runner=None) -> dict:
    """Take a place's paint-source sets in the background (or before returning, with `wait`). `runner` stands in for
    subprocess.run in the tests."""
    _need(who, "taking the paint source of a place")
    from . import places3d
    adp = places3d._adapter(cfg, gid)
    pid = world.slug(pid)
    maps = places3d._stage_maps(adp).get(pid, [])
    if not maps:
        raise ThreeDRefused(f"no map in the game shows {pid} yet — the game needs a stage map whose place is {pid}")
    fn = getattr(adp, "paint_source_command", None)
    if not callable(fn):
        raise ThreeDRefused("this game's adapter can't take a paint source (no paint_source_command)")
    cams = [c for c in (cameras or list(CAMERAS)) if c in CAMERAS]
    if not cams:
        raise ThreeDRefused(f"cameras are {', '.join(CAMERAS)}")
    why = busy(cfg, gid)
    if why:
        raise ThreeDRefused(f"not now: {why}. Try again when it is done.")
    dest = out_dir(cfg, gid)
    dest.mkdir(parents=True, exist_ok=True)
    try:
        cmd = fn(maps[0], cams, str(dest))
    except ValueError as e:
        raise ThreeDRefused(str(e))
    import subprocess
    state = {"place": pid, "started": time.strftime("%H:%M"), "left": 1, "result": None}
    _RUNNING[gid] = state
    go_run = runner or subprocess.run

    def go():
        try:
            r = go_run(cmd, cwd=str(getattr(adp, "root", cfgmod.ROOT)), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=3600)
            code = getattr(r, "returncode", 0)
            place = dest / pid
            state["result"] = paint_set.finish_place(place) if place.is_dir() and paint_set.sets_of(place) else \
                {"place": pid, "sets": 0, "note": f"the game wrote no sets (exit {code}); {dest / 'run_report.json'} says why"}
        except Exception as e:  # noqa: BLE001
            log.warning("paint_source: %s failed (%s)", pid, e)
            state["result"] = {"place": pid, "error": f"{type(e).__name__}: {e}"}
        finally:
            state["left"] = 0
        log.info("paint_source: %s: %s", pid, json.dumps(state["result"], ensure_ascii=False)[:400])

    _sign(cfg, gid, who, "pictures", f"3d:place:{pid}", note=f"took the paint source of {maps[0]} ({', '.join(cams)})")
    if wait:
        go()
    else:
        threading.Thread(target=go, daemon=True).start()
    return {"ok": True, "place": pid, "map": maps[0], "cameras": cams, "folder": str(dest / pid),
            "result": state["result"] if wait else None,
            "message": f"Taking the paint source of {maps[0]} ({', '.join(cams)}) — the game opens and closes by itself; the "
                       f"sets land in {dest / pid}, with contact.png when they are finished. Keep the graphics card free."}


# ------------------------------------------------------------------------------------------------ repaint from a set
def set_folder(path: Path) -> Path:
    p = Path(path)
    return p.parent if p.name == "set.json" else p


def set_job(job: dict, resolve, out: Path) -> dict:
    """A repaint job that names a set → the same job with the set's colour as its `init` and the set's own depth as its
    depth lock (`control` type depth, `preprocessed`: used as it is). The set's name is kept for the provenance."""
    sd = set_folder(resolve(job["set"]))
    if not (sd / "set.json").exists() or not (sd / "colour.png").exists():
        raise FileNotFoundError(f"set not found (no set.json and colour.png): {sd}")
    if not (sd / "depth.png").exists():
        if (sd / "depth_rg.png").exists():
            paint_set.finish_set(sd)
        else:
            raise FileNotFoundError(f"{sd}: the set has no depth (depth.png)")
    meta = json.loads((sd / "set.json").read_text(encoding="utf-8"))
    out.mkdir(parents=True, exist_ok=True)
    d8 = paint_set.depth8(sd / "depth.png", out / "set_depth.png")
    j = dict(job)
    j["init"] = str(sd / "colour.png")
    c = dict(job.get("control") or {})
    c.update({"type": "depth", "image": str(d8), "preprocessed": True})
    c.setdefault("strength", 0.85)
    j["control"] = c
    j["_paint_source_set"] = {"set": str(sd), "name": f"{meta.get('place')}/{meta.get('set')}", "camera": meta.get("camera"),
                              "game_commit": meta.get("game_commit"), "greybox": (sd / "GREYBOX.txt").exists(),
                              "depth": "the set's own depth.png (engine depth), stretched linearly to 8 bits over the frame's nearest–farthest — not guessed from the picture"}
    return j


# ------------------------------------------------------------------------------------------------ paint_source.bat
def main(argv: list[str]) -> int:
    """python -m forge.suite.paint_source <game> <place|all> [walk,ground] — one place, or every stage place of the game,
    one after another, each finished and sheeted before the next (paint_source.bat)."""
    import sys
    if len(argv) < 2:
        print("paint_source.bat <place|all> [walk,ground]")
        return 2
    cfg = cfgmod.load()
    gid, which = argv[0], argv[1]
    cams = argv[2].split(",") if len(argv) > 2 else list(CAMERAS)
    from . import places3d
    places = sorted(places3d._stage_maps(places3d._adapter(cfg, gid))) if which == "all" else [which]
    bad = 0
    for pid in places:
        try:
            r = run(cfg, gid, pid, cams, "William", wait=True)
            res = r.get("result") or {}
            print(f"{pid}: {res.get('sets', 0)} sets, {res.get('ok', 0)} pass" + ("  (greybox)" if res.get("greybox") else "")
                  + (f"  -> {res.get('sheet')}" if res.get("sheet") else f"  {res.get('note') or res.get('error') or ''}"))
        except ThreeDRefused as e:
            bad += 1
            print(f"{pid}: not taken — {e}")
    sys.stdout.flush()
    return 1 if bad else 0


if __name__ == "__main__":
    import sys
    raise SystemExit(main(sys.argv[1:]))
