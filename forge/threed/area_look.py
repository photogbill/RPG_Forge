"""Every area checked, check 9 finished (BUILD 131 Part 7): BUILD 79's look check and the frame rate.

Both are measured by the game on the PC with its own tools (the forge never opens the game's window): the look check
(`look_check.bat`) takes the same pictures again and writes one line a picture, "same" or "MOVED"; the frame-rate runs
(`frame_rates.bat`, and the fight proofs) write frames a second for a place. The forge reads what they wrote, through
the game's adapter, and says for one place:

  * the look holds: every look picture of this place was taken again in the newest run and none MOVED;
  * the frame rate is within budget: the newest run on this place holds the budget (60 frames a second at 1080p by
    default; a game says its own in area_rules.json "measured": {"fps_budget": ..}), its slowest frame said beside it.

What was never run is said plainly as not measured (ok None), never as a pass.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

FPS_BUDGET = 60.0
OLD_DAYS = 7                   # a measurement older than this is said to be old


def _there(p) -> bool:
    try:
        return bool(p) and Path(p).exists()
    except OSError:                       # a path of another machine (a Windows path read elsewhere): not there
        return False
_STOP = {"the", "a", "an", "and", "of", "its", "his", "her", "place", "plan", "stage", "build", "3d", "first", "with"}


def _words(text: str) -> set[str]:
    t = re.sub(r"'s\b", "s", str(text or "").lower())
    return {w for w in re.findall(r"[a-z0-9]+", t) if len(w) > 2 and w not in _STOP}


def place_words(pid: str, name: str = "") -> set[str]:
    """What a place is called: its id's words and its plan's name before any dash (the rest is notes)."""
    head = re.split(r"\s+[-—–]+\s+|\(", str(name or ""))[0]
    return _words(pid.replace("_", " ")) | _words(head)


def matches(label: str, pid: str, name: str = "") -> bool:
    """A measurement's label is about this place when it carries the place's name words (or two of its id's words)."""
    lw = _words(label)
    head = re.split(r"\s+[-—–]+\s+|\(", str(name or ""))[0]
    hw = _words(head)
    if len(hw) >= 3 and hw <= lw:                     # a full name (a town's name alone is not a place)
        return True
    iw = _words(pid.replace("_", " "))
    return bool(iw) and iw <= lw                      # every word of its id (linden mills street is not the court)


# ------------------------------------------------------------------------------------------------ the look check
def look_list(path) -> list[dict]:
    """The game's look-check list: name | map:era:look:... | quick."""
    out = []
    p = Path(path) if path else None
    if not _there(p):
        return out
    for ln in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if not ln.strip() or ln.lstrip().startswith("#") or "|" not in ln:
            continue
        name, where = ln.split("|")[0].strip(), ln.split("|")[1].strip()
        out.append({"name": name, "map": where.split(":")[0], "where": where})
    return out


def look_report(path) -> dict[str, str]:
    """The newest verdict for each picture in the look check's report: name -> "same" | "MOVED" (later lines win)."""
    p = Path(path) if path else None
    if not _there(p):
        return {}
    out: dict[str, str] = {}
    for ln in p.read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.search(r"([A-Za-z0-9_]+__[A-Za-z0-9_]+)\b.*?\b(same|MOVED)\b", ln)
        if m:
            out[m.group(1)] = m.group(2)
    return out


def check_look_held(pid: str, listed: list[dict], verdicts: dict[str, str]) -> dict:
    mine = [x["name"] for x in listed if x["map"].removesuffix("_stage") == pid.removesuffix("_stage")]
    if not mine:
        return {"id": "look_held", "ok": None, "line": "BUILD 79's look check: this place has no pictures on the game's "
                "look-check list — not measured here."}
    seen = {n: verdicts[n] for n in mine if n in verdicts}
    if not seen:
        return {"id": "look_held", "ok": None, "line": f"BUILD 79's look check: {len(mine)} pictures listed for this place, "
                "none taken yet — run look_check.bat on the PC (the card must be free)."}
    moved = [n for n, v in seen.items() if v == "MOVED"]
    left = [n for n in mine if n not in seen]
    return {"id": "look_held", "ok": not moved and not left, "flags": [{"id": n, "why": "MOVED"} for n in moved] +
            [{"id": n, "why": "not taken"} for n in left],
            "line": f"BUILD 79's look check: {len(seen) - len(moved)} of {len(mine)} pictures the same"
                    + (f"; MOVED: {', '.join(moved)} (look_check\\latest\\<name>__diff.png shows how)" if moved else "")
                    + (f"; not taken: {len(left)}" if left else "") + "."}


# ------------------------------------------------------------------------------------------------ the frame rate
_FR = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\s+(.+?)\s{2,}(Compatibility|Forward\+|Mobile)\s+(\d+)x(\d+)\s+"
                 r"([\d.]+) frames a second\s+([\d.]+) ms a frame \(slowest\s+([\d.]+)")


def frame_lines(path) -> list[dict]:
    """The game's frame-rate report, one measurement a line."""
    p = Path(path) if path else None
    if not _there(p):
        return []
    out = []
    for ln in p.read_text(encoding="utf-8", errors="replace").splitlines():
        m = _FR.match(ln.strip())
        if m:
            draws = re.search(r"(\d+) draw calls", ln)
            out.append({"at": m.group(1), "label": m.group(2).strip(), "renderer": m.group(3), "w": int(m.group(4)),
                        "h": int(m.group(5)), "fps": float(m.group(6)), "slowest_ms": float(m.group(8)),
                        "draws": int(draws.group(1)) if draws else None, "from": "frame_rates"})
    return out


def fight_lines(path) -> list[dict]:
    """The fight proofs' frame rates (their stage is named, so they match by id)."""
    p = Path(path) if path else None
    if not _there(p):
        return []
    try:
        rows = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out = []
    for r in rows if isinstance(rows, list) else []:
        fr = r.get("frame_rate") or {}
        if fr.get("mean_fps"):
            out.append({"at": str(r.get("at") or ""), "label": f"fight {r.get('title') or r.get('fight')}",
                        "stage": str(r.get("stage") or "").removesuffix("_stage"), "renderer": "Forward+",
                        "fps": float(fr["mean_fps"]), "low_fps": float(fr.get("low_fps") or 0), "from": "fight proof"})
    return out


def check_frame_rate(pid: str, name: str, rows: list[dict], budget: float = FPS_BUDGET) -> dict:
    # a painted 2D map of the same name is not this 3D place
    mine = [r for r in rows if (r.get("stage") == pid) or (not r.get("stage") and "(painted)" not in r["label"]
                                                           and matches(r["label"], pid, name))]
    if not mine:
        return {"id": "frame_rate", "ok": None, "line": f"Frame rate: never measured on this place — not measured "
                f"(frame_rates.bat on the PC; budget {budget:.0f} frames a second)."}
    fwd = [r for r in mine if r.get("renderer") == "Forward+"] or mine
    def tier(r):                                     # the setting a player gets by default or above, before Low
        lab = r["label"].lower()
        return 0 if re.search(r"\b(low|light)\b", lab) else 1
    newest = max(fwd, key=lambda r: (tier(r), r.get("at") or ""))
    ok = newest["fps"] >= budget
    extra = (f", slowest frame {newest['slowest_ms']:.0f} ms" if newest.get("slowest_ms") else "") + \
            (f", {newest['draws']} draw calls" if newest.get("draws") else "") + \
            (f", lowest {newest['low_fps']:.0f}" if newest.get("low_fps") else "")
    old = ""
    try:
        import datetime as _dt
        days = (_dt.datetime.now() - _dt.datetime.fromisoformat(str(newest.get("at"))[:19].replace(" ", "T"))).days
        if days > OLD_DAYS:
            old = f" Measured {days} days ago: the place has changed since — measure it again."
    except ValueError:
        pass
    return {"id": "frame_rate", "ok": ok, "measured": newest, "old": bool(old),
            "flags": [] if ok else [{"id": pid, "why": f"{newest['fps']:.0f} frames a second, under {budget:.0f}"}],
            "line": f"Frame rate: {newest['fps']:.0f} frames a second ({newest['label']}, {newest['renderer']}, "
                    f"{newest.get('at') or 'undated'}{extra}) — " + ("within" if ok else "under") + f" the budget of {budget:.0f}."}


def check_held(adp, pid: str, name: str = "", budget: float | None = None) -> list[dict]:
    """Both checks for one place, from what the game's adapter points at (a game without these: not measured)."""
    def call(attr, default):
        f = getattr(adp, attr, None) if adp is not None else None
        try:
            return f() if callable(f) else default
        except Exception:  # noqa: BLE001 — what the game cannot say is said as not measured
            return default
    lst = look_list(call("look_check_list", None))
    ver = look_report(call("look_check_report", None))
    rows = []
    for kind, path in call("frame_rate_reports", []) or []:
        rows += fight_lines(path) if kind == "fights" else frame_lines(path)
    return [check_look_held(pid, lst, ver), check_frame_rate(pid, name, rows, float(budget or FPS_BUDGET))]
