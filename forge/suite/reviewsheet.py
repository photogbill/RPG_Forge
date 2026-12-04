"""Review by the sheet (BUILD 131 Part 3): a whole page as contact sheets, 24 a sheet, each thing with its id and its
measured flags printed under it, so 400 waiting take about seventeen looks instead of four hundred.

    sheets(cfg, gid, page)            review (the 3D models waiting) or world (what Approve everything here would release):
                                      the sheets as files, and which ids are on which sheet, numbered
    resolve_ids(cfg, gid, page, ids, except_ids)
                                      "everything on the page except these" for approvals.all
    safe_setting / set_safe / safe_ids
                                      low-risk classes (by default: small props that pass every measured check, nothing put
                                      right, nothing mended) the owner may mark "safe to approve unseen". Off by default,
                                      and only the person the approvals are for can switch it on.

The flags are read from each try's own check lines: colour (its brightness against its picture), level, size against
what was asked, loose pieces, mended, put right by the queue, built by rule, and a licence not known commercial-OK.
Red is a miss or a thing put right that a person should glance at; grey is a pass. Nothing here names a game.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from ..log import get

log = get("reviewsheet")

PER = 24
SAFE_DEFAULT = {"on": False, "classes": ["small_prop"], "set_by": None, "set_at": None}


def _root(cfg) -> Path:
    from ..threed import world
    return world.root_of(cfg)


def flags(t: dict) -> list[tuple[str, bool]]:
    """(flag, worth a glance) from a try's check lines; the first few that say the most."""
    out = []
    for ln in t.get("checks") or []:
        low = ln.lower()
        bad = "held back" in low or "fail" in low or "not checked" in low
        if low.startswith("mended"):
            out.append((re.sub(r"\. the model as made.*", "", ln.split(":", 1)[1].strip(), flags=re.I)[:34], True))
        elif low.startswith("route:"):
            out.append(("built by rule", False))
        elif low.startswith("colours hold"):
            m = re.search(r"(\d+)% (as bright as|of) its picture", ln)
            if m:
                out.append((f"colour {m.group(1)}%", bad or not 60 <= int(m.group(1)) <= 160))
        elif low.startswith("sits level"):
            m = re.search(r"([\d.]+)° off", ln)
            if "picked by" in low or "proposed by" in low:
                out.append(("up picked", True))
            elif m:
                out.append((f"level {m.group(1)}°", bad))
        elif low.startswith("proportions"):
            pct = re.findall(r"\((\d+)%\)", ln)
            out.append((f"size {'/'.join(pct)}%" if pct else "size ok", bad))
        elif low.startswith("loose pieces") and "taken off by the queue" in low:
            out.append(("crumbs off", True))
        elif "matched to the picture by" in low or "given a dark glass" in low or "straightened by the queue" in low:
            out.append(("put right", True))
        elif bad:
            out.append((ln.split(":", 1)[0][:20] + " MISS", True))
    if t.get("commercial_ok") is False:
        out.append(("licence?", True))
    return out[:5]


def _items(cfg, gid: str, page: str, state=None) -> list[dict]:
    """[{id, label, picture, flags, kind, tier}] for every thing the page's Approve everything here would act on."""
    from . import approve_all, threed
    from ..threed import world
    root = _root(cfg)
    rows = []
    if page == "review":
        p = approve_all.review_plan(cfg, gid, state)
        waiting = {x["id"]: x for x in threed.review_list(cfg, gid)["waiting"]}
        for tid in list(p.get("models") or []):
            try:
                t = threed.load_try(cfg, gid, tid)
            except Exception:  # noqa: BLE001
                t = waiting.get(tid) or {}
            t.setdefault("commercial_ok", (waiting.get(tid) or {}).get("commercial_ok"))
            pic = t.get("check_picture")
            rows.append({"id": tid, "label": t.get("world_id") or tid, "picture": str(root / pic) if pic else None,
                         "flags": flags(t), "kind": t.get("kind"), "tier": t.get("tier"), "checks": t.get("checks") or []})
    elif page == "world":
        p = approve_all.world_plan(cfg, gid)
        for g in ("match_bodies", "match_things", "as_made_bodies", "as_made_things", "straighten"):
            for eid in (p.get("groups") or {}).get(g) or []:
                st = world.read_state(cfg, gid, eid)
                pic = st.get("check_picture")
                rows.append({"id": eid, "label": f"{eid} ({g.replace('_', ' ')})", "picture": str(root / pic) if pic else None,
                             "flags": flags({"checks": st.get("checks")}), "kind": None, "tier": None,
                             "checks": st.get("checks") or []})
    else:
        raise ValueError("page is review or world")
    return rows


def draw(rows: list[dict], out: Path, title: str, cols: int = 6, cell: int = 220) -> Path:
    """One sheet: each thing's picture, a number, its id and its flags (red: worth a glance)."""
    from PIL import Image, ImageDraw
    rws = (len(rows) + cols - 1) // cols
    H = cell + 46
    sheet = Image.new("RGB", (cols * cell, 22 + rws * H), (248, 248, 246))
    d = ImageDraw.Draw(sheet)
    d.text((6, 5), title, fill=(30, 30, 30))
    for i, r in enumerate(rows):
        x, y = (i % cols) * cell, 22 + (i // cols) * H
        if r.get("picture") and Path(r["picture"]).exists():
            try:
                im = Image.open(r["picture"]).convert("RGB")
                im.thumbnail((cell - 6, cell - 6))
                sheet.paste(im, (x + 3 + (cell - 6 - im.width) // 2, y + 3))
            except OSError:
                d.text((x + 8, y + 90), "(no picture)", fill=(150, 0, 0))
        else:
            d.text((x + 8, y + 90), "(no check picture)", fill=(150, 0, 0))
        d.text((x + 4, y + cell), f"{r['n']}. {r['label'][:32]}", fill=(10, 10, 10))
        fx = x + 4
        for k, (f, warn) in enumerate(r["flags"]):
            col = (170, 20, 20) if warn else (110, 110, 110)
            fy = y + cell + 14 + 12 * (k // 2)
            d.text((fx + (k % 2) * (cell // 2 - 2), fy), f[:19], fill=col)
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, quality=86)
    return out


def sheets(cfg, gid: str, page: str = "review", per: int = PER, state=None) -> dict:
    """The page as numbered contact sheets under out/review_sheets/<game>/<date>/ ."""
    rows = _items(cfg, gid, page, state)
    for n, r in enumerate(rows, 1):
        r["n"] = n
    stamp = f"{datetime.now():%Y%m%d_%H%M}"
    d = _root(cfg) / "out" / "review_sheets" / gid / stamp
    files, index = [], []
    for k in range(0, len(rows), per):
        part = rows[k: k + per]
        f = draw(part, d / f"{page}_sheet_{k // per + 1:02d}.jpg",
                 f"{page}: {k + 1}-{k + len(part)} of {len(rows)} — approvals.all {{except: [ids]}} approves the rest")
        files.append(str(f))
        index.append({"sheet": f.name, "things": [{"n": r["n"], "id": r["id"], "flags": [x for x, _ in r["flags"]]} for r in part]})
    (d / f"{page}_index.json").write_text(json.dumps(index, indent=1, ensure_ascii=False), encoding="utf-8")
    safe = safe_ids(cfg, gid, rows)
    return {"page": page, "count": len(rows), "sheets": files, "index": index, "safe_unseen": safe,
            "line": f"{len(rows)} on {len(files)} sheet{'s' if len(files) != 1 else ''}"
                    + (f"; {len(safe)} of them safe to approve unseen by the owner's setting" if safe else "") + "."}


def resolve_ids(cfg, gid: str, page: str, ids=None, except_ids=None, state=None) -> list[str] | None:
    """What approvals.all should act on: `ids` as given, or everything on the page except `except_ids` (None = all)."""
    if not except_ids:
        return list(ids) if ids else None
    skip = {str(x) for x in except_ids}
    if page == "review":
        from . import approve_all
        everything = list(approve_all.review_plan(cfg, gid, state).get("models") or [])
    else:
        from . import approve_all
        everything = [i for g in (approve_all.world_plan(cfg, gid).get("groups") or {}).values() for i in g]
    base = list(ids) if ids else everything
    return [i for i in base if i not in skip]


# ------------------------------------------------------------------------------------------------ safe to approve unseen
def _safe_path(cfg, gid: str) -> Path:
    from ..threed import world
    return world.games_dir(cfg) / gid / "approvals_safe.json"


def safe_setting(cfg, gid: str) -> dict:
    p = _safe_path(cfg, gid)
    try:
        return {**SAFE_DEFAULT, **json.loads(p.read_text(encoding="utf-8"))} if p.exists() else dict(SAFE_DEFAULT)
    except (OSError, ValueError):
        return dict(SAFE_DEFAULT)


def set_safe(cfg, gid: str, on: bool, who: str, classes: list[str] | None = None) -> dict:
    """Only the person the approvals are for may switch it (never an assistant)."""
    from . import approve_all
    owner = str(approve_all.setting(cfg, gid).get("for") or "")
    if not who or not owner or who.strip().lower() != owner.strip().lower():
        raise approve_all.ApproveRefused(f"only {owner or 'the owner'} may say what is safe to approve unseen (Settings)")
    s = {**safe_setting(cfg, gid), "on": bool(on), "set_by": who, "set_at": datetime.now().isoformat(timespec="seconds")}
    if classes:
        s["classes"] = [str(c) for c in classes]
    _safe_path(cfg, gid).write_text(json.dumps(s, indent=1), encoding="utf-8")
    log.info("safe to approve unseen: %s by %s (%s)", "on" if on else "off", who, ", ".join(s["classes"]))
    return s


def safe_ids(cfg, gid: str, rows: list[dict]) -> list[str]:
    """The ids on a page that the owner's setting calls safe to approve unseen: the right class, every check a pass, nothing
    put right, mended, picked or built by rule. None while the setting is off."""
    s = safe_setting(cfg, gid)
    if not s.get("on"):
        return []
    out = []
    for r in rows:
        if r.get("tier") not in s["classes"]:
            continue
        if any(w for _, w in r["flags"]):
            continue
        low = " ".join(r.get("checks") or []).lower()
        if any(k in low for k in ("held back", "mended", "by the queue", "picked by", "route:", "not checked")):
            continue
        out.append(r["id"])
    return out
