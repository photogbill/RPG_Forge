"""The Workbench's side of the Photoshop bridge and the round trip (BUILD 116 Part 2, Part 3 uses the round trip too).

    GET  /api/suite/bridge            the switch, Photoshop found or not, the round trips (each open one is checked for a
                                      new save on every call, so a save comes back while the page is open), his Actions
    POST /api/suite/act/bridge_*      switch · open · take · close · actions · run · cutout

The server calls `get(cfg, gid)` and `act(cfg, gid, action, body, who)`; nothing else of the server is touched. Jobs the
person starts here run in their own thread of the Workbench (forge.roundtrip.run_own_job), never in the art worker's
overnight queue, and each fails alone.
"""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime
from pathlib import Path

from forge import config as cfgmod
from forge import roundtrip
from forge.log import get
from . import driver

log = get("photoshop")

TOOLS_FOR_ROUNDTRIP = ("photoshop", "texturecraft", "vectorcraft", "effectcraft")
_running: dict[str, dict] = {}             # job id -> {"type", "started", "state", "error"} for this Workbench session


def _actions_file(cfg) -> Path:
    return Path(cfg.get("_root") or cfgmod.ROOT) / "local" / "photoshop_actions.json"


def _tool(cfg, key):
    try:
        return roundtrip.tool_record(cfg, key)
    except roundtrip.RoundTripError:
        return None


def get(cfg: dict, gid: str) -> dict:
    sc = {"taken": [], "errors": []}
    try:
        sc = roundtrip.scan(cfg)
    except Exception as e:  # noqa: BLE001
        sc["errors"].append(str(e))
    recs = roundtrip.records(cfg)
    try:
        acts = json.loads(_actions_file(cfg).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        acts = {}
    tools = {k: t for k in TOOLS_FOR_ROUNDTRIP if (t := _tool(cfg, k))}
    return {"windows": os.name == "nt", "windows_note": None if os.name == "nt" else driver.WINDOWS_ONLY,
            "switch": driver.switch(cfg), "photoshop": tools.get("photoshop"),
            "tools": [{"key": k, "name": t["name"], "found": bool(t["exe"])} for k, t in tools.items()],
            "open": [_row(r) for r in recs if r.get("state") == "open"][:40],
            "recent": [_row(r) for r in recs if r.get("state") != "open"][:12],
            "just_taken": sc["taken"], "errors": sc["errors"], "actions": acts,
            "running": [{"id": k, **v} for k, v in sorted(_running.items(), key=lambda kv: kv[1]["started"], reverse=True)][:12]}


def _row(r: dict) -> dict:
    return {"id": r["id"], "kind": r["kind"], "ref": r["ref"], "tool": (r.get("tool") or {}).get("name"), "state": r["state"],
            "created": r.get("created"), "by": r.get("by"), "files": r.get("files"), "work": r.get("work"),
            "taken": [{"n": t["n"], "file": t["file"], "at": t["at"], "job": t.get("job"), "try": t.get("try"),
                       "error": t.get("error")} for t in r.get("taken") or []]}


def _start(cfg: dict, job: dict) -> str:
    """Run one job in a thread of the Workbench; returns at once with the job's batch name."""
    key = f"{job['type']}-{datetime.now():%H%M%S%f}"
    _running[key] = {"type": job["type"], "name": job.get("name"), "started": datetime.now().isoformat(timespec="seconds"),
                     "state": "running"}

    def go():
        try:
            jid = roundtrip.run_own_job(cfg, job, wait=3600)
            _running[key].update(state="done", job=jid)
        except Exception as e:  # noqa: BLE001 — a crash fails this job, never the Workbench or a queue
            _running[key].update(state="failed", error=f"{type(e).__name__}: {e}"[:800])
            log.warning("photoshop job %s failed: %s", job["type"], e)
    threading.Thread(target=go, name=f"forge-{key}", daemon=True).start()
    return key


def act(cfg: dict, gid: str, action: str, body: dict, who: str | None) -> dict:
    try:
        return _act(cfg, gid, action, body, who)
    except (roundtrip.RoundTripError, driver.PhotoshopError, PermissionError, FileNotFoundError, ValueError) as e:
        return {"ok": False, "message": str(e)}


def _act(cfg, gid, action, body, who):
    from forge.suite import settings
    if not who:
        return {"ok": False, "message": "Say who you are first (top right)."}
    if action == "bridge_switch":
        d = driver.set_switch(cfg, bool(body.get("on")), who)
        return {"ok": True, "message": ("Photoshop bridge ON — the forge may drive Photoshop now. Switch it off before you use "
                                        "Photoshop yourself." if d["on"] else "Photoshop bridge off — the forge leaves Photoshop alone."),
                "switch": d}
    if action == "bridge_open":
        key = str(body.get("tool") or "photoshop")
        tool = roundtrip.tool_record(cfg, key)
        r = roundtrip.hand_out(cfg, gid, str(body.get("kind") or "picture"), str(body.get("ref") or ""), tool,
                               who=None if settings.is_assistant(who) else who)
        said = roundtrip.open_in(cfg, key, r["paths"])
        return {"ok": True, "message": said + f" (round trip {r['id']}: save into {r['work']})", "roundtrip": r["id"],
                "work": r["work"], "files": r["files"]}
    if action == "bridge_take":
        r = roundtrip.take_back(cfg, str(body.get("id") or ""))
        n = len(r["taken"])
        return {"ok": not r["errors"], "message": (f"{n} save(s) taken back as new tries." if n else "No new save yet.")
                + (" Not taken: " + "; ".join(r["errors"]) if r["errors"] else ""), "report": r}
    if action == "bridge_close":
        roundtrip.close(cfg, str(body.get("id") or ""), who)
        return {"ok": True, "message": "Stopped watching it. Its folder and every save stay where they are."}
    if action == "bridge_actions":
        sets = driver.action_sets(cfg)
        d = {"read": datetime.now().isoformat(timespec="seconds"), "sets": sets}
        p = _actions_file(cfg)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
        return {"ok": True, "message": f"{sum(len(s['actions']) for s in sets)} Actions in {len(sets)} sets read from Photoshop.",
                "actions": d}
    if action == "bridge_run":
        return run_job(cfg, gid, body, who)
    if action == "bridge_cutout":
        return cutout(cfg, gid, body, who)
    return {"ok": False, "message": f"no such bridge action {action}"}


def run_job(cfg, gid, body, who) -> dict:
    """A Photoshop job, started by a click. Off switch: refused here, before anything is queued."""
    job = build_job(cfg, gid, body, who)
    if "message" in job:
        return {"ok": False, **job}
    key = _start(cfg, job)
    return {"ok": True, "message": f"Started {job['type']} in Photoshop — it lands in Review & approve when done.", "running": key}


def build_job(cfg, gid, body, who) -> dict:
    """One Photoshop job, checked. Off switch: refused before anything is queued. Generative work (ps_expand, or a
    ps_edit with generative_fill) needs the person's yes: his click in the Workbench, or — when an assistant drives — his
    words in chat, given in the last 30 minutes and passed as credits_yes = {"said": <his words>, "at": <when>}."""
    from forge.suite import settings
    from . import jobs
    t = str(body.get("type") or "")
    if t not in ("ps_alpha", "ps_fill", "ps_action", "ps_layers", "ps_expand", "ps_edit"):
        return {"message": f"no Photoshop job {t!r}"}
    driver.need_on(cfg)
    fields = {k: v for k, v in (body.get("fields") or {}).items() if k not in ("type", "asked", "allow_beta", "who")}
    job = {"type": t, "name": str(body.get("name") or fields.get("source_job") or t)[:60], "batch": f"photoshop/{t}",
           "game": gid, **jobs.source_meta(cfg, fields.get("source_job")), **fields, "who": who}
    spends = t == "ps_expand" or any((s or {}).get("op") in jobs.SPENDS_CREDITS for s in (fields.get("steps") or []))
    st = jobs.standing(cfg)
    if spends and st.get("generative") and st.get("by"):
        job["asked"] = {"by": st["by"], "standing": True, "said": st.get("said"), "given": st.get("at"),
                        "at": datetime.now().isoformat(timespec="seconds"), "via": who, "credits": True}
        if st.get("beta"):
            job["allow_beta"] = True
    elif spends:
        yes = body.get("credits_yes")
        if settings.is_assistant(who):
            if not isinstance(yes, dict) or not str(yes.get("said") or "").strip():
                return {"message": "This spends the person's Adobe generative credits: ask him in chat first, then pass his yes "
                                   "as credits_yes = {\"said\": <his words>, \"at\": <when he said it>}."}
            person = settings.identity()
            if not person or settings.is_assistant(person):
                return {"message": "no person is signed in at this Workbench to say yes for"}
            job["asked"] = {"by": person, "via": who, "said": str(yes["said"])[:300],
                            "at": str(yes.get("at") or datetime.now().isoformat(timespec="seconds")), "credits": True}
        else:
            if yes is not True:
                return {"message": "Generative work spends your Adobe generative credits. It runs only when you press its "
                                   "button and answer yes yourself."}
            job["asked"] = {"by": who, "at": datetime.now().isoformat(timespec="seconds"), "credits": True}
        if body.get("allow_beta") is True and not settings.is_assistant(who):
            job["allow_beta"] = True
    return job


def cutout(cfg, gid, body, who) -> dict:
    """A clean cut-out two ways, side by side in Review: the Studio's cutout (free, no switch) and, while the bridge is on,
    Photoshop's Select Subject. The person picks."""
    src = str(body.get("source_job") or "")
    if not src:
        return {"ok": False, "message": "which picture? (a finished job)"}
    keys = [_start(cfg, {"type": "studio_cutout", "name": f"{src[:40]}_studio_cutout", "batch": "cutout/studio",
                         "source_job": src, "args": body.get("studio_args") or ["--person", "person"], "game": gid})]
    said = "The Studio's cut-out is being made"
    if driver.is_on(cfg) and os.name == "nt":
        keys.append(_start(cfg, {"type": "ps_alpha", "name": f"{src[:40]}_ps_alpha", "batch": "cutout/photoshop",
                                 "source_job": src, "game": gid}))
        said += ", and Photoshop's Select Subject beside it"
    else:
        said += " (the Photoshop bridge is off, so Photoshop's is not made — switch it on for both)"
    return {"ok": True, "message": said + ". Both land in Review & approve; pick the better edge.", "running": keys}
