"""The Desk section of the suite (BUILD 112 Part 2): boards for what a seat handed in, its picture requests, what it may
read and what it read. Its sidebar entry takes the seat's name from the game's desk/seats.json; nothing here names one.

GET  /api/suite/desk?id=<game>&seat=<id>              everything the boards show
GET  /api/suite/desk/proposal?id=&seat=&p=<C-001>     one proposal: the whole proposed files beside the files as they are
GET  /suite/deskpic?id=&seat=&p=<P-001>&f=<file>      a handed-in picture  (…&inbox=1&f=<file> for one in the inbox)
POST /api/suite/act/desk_*                            decide, mark read, ask, ask for a picture, pair, paste, copy, the list
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from ..desk import doorstate, reads, seats, store, view
from ..log import get
from . import games, settings

log = get("suite")


def _root(cfg: dict, gid: str) -> Path:
    r = games.game_root(cfg, gid)
    if not r or not Path(r).is_dir():
        raise seats.DeskError("this game's folder is not reachable from this computer")
    return Path(r)


def _seat(cfg: dict, gid: str, sid: str = "") -> store.Seat:
    root = _root(cfg, gid)
    ids = seats.seat_ids(root)
    if not ids:
        raise seats.DeskError("this game has no desk yet: its folder needs desk/seats.json (docs/DESK.md says how)")
    return store.Seat(root, sid if sid in ids else ids[0])


def area_name(cfg: dict, gid: str) -> str:
    """The sidebar's word for the Desk: the seat's own name when the game has one seat."""
    try:
        ss = seats.seats(_root(cfg, gid))
    except Exception:                                            # noqa: BLE001
        return ""
    return ss[0]["name"] if len(ss) == 1 else ""


def rename_area(areas_list: list[dict], cfg: dict, gid: str) -> list[dict]:
    name = area_name(cfg, gid)
    if name:
        for a in areas_list:
            if a.get("id") == "desk":
                a["name"] = name
    return areas_list


def get_view(cfg: dict, gid: str, sid: str = "") -> dict:
    try:
        st = _seat(cfg, gid, sid)
    except seats.DeskError as e:
        return {"seats": [], "message": str(e)}
    pics = view.pictures(st)
    return {"seats": seats.seats(st.root), "seat": st.seat, "proposals": view.proposals(st),
            "findings": view.findings(st), "pictures": pics, "asks": view.asks(st), "may_read": view.may_read(st),
            "reads": view.read_log(st)[-300:], "scoreboard": st.scoreboard(), "decisions": st.decisions()[-50:],
            "status": st.status(), "who_may_edit_list": True, "door": doorstate.state()}


def get_proposal(cfg: dict, gid: str, sid: str, pid: str) -> dict:
    st = _seat(cfg, gid, sid)
    rows = view.proposals(st, None, pid, with_files=True)
    if not rows:
        return {"error": f"no proposal {pid}"}
    r = rows[0]
    r["current"] = {f: view.current_file(st.root, f) for f in r.get("files") or []}
    return r


def picture_file(cfg: dict, gid: str, sid: str, pid: str, name: str, inbox: bool = False) -> Path:
    st = _seat(cfg, gid, sid)
    base = st.inbox() if inbox else st.folder("picture") / pid / "drop"
    if not inbox:
        st.meta("picture", pid)
    f = base / Path(name).name
    if not f.is_file() or f.suffix.lower() not in store.PICTURE_EXT:
        raise FileNotFoundError(name)
    return f


def act(cfg: dict, action: str, body: dict, who: str) -> dict:
    gid = str(body.get("game") or "")
    if not who:
        return {"ok": False, "message": "set who you are first (bottom left) — everything here is signed"}
    try:
        st = _seat(cfg, gid, str(body.get("seat") or ""))
        if action == "desk_decide":
            r = st.decide(str(body.get("kind")), str(body.get("id")), str(body.get("verdict")), str(body.get("reason") or ""), who)
            return {"ok": True, "message": f"{r['id']}: {r['verdict'].replace('_', ' ')}.", "decision": r}
        if action == "desk_reading":
            st.mark_reading(str(body.get("id")), who)
            return {"ok": True, "message": "Marked as being read."}
        if action == "desk_ask":
            files = [x.strip() for x in str(body.get("files") or "").replace(",", "\n").splitlines() if x.strip()]
            m = st.add_ask(who, str(body.get("kind") or "general"), files, str(body.get("look_for") or ""), str(body.get("title") or ""))
            return {"ok": True, "message": f"Asked {m['id']}.", "ask": m}
        if action == "desk_picture_ask":
            m = st.add_picture_request(who, str(body.get("words") or ""), count=int(body.get("count") or 1),
                                       size=str(body.get("size") or ""), for_id=str(body.get("for") or ""),
                                       title=str(body.get("title") or ""))
            return {"ok": True, "message": f"Picture request {m['id']}.", "request": m}
        if action == "desk_pair":
            r = st.accept_pair(str(body.get("file")), str(body.get("request")), who)
            return {"ok": True, "message": f"Paired with {r['request']}.", **r}
        if action == "desk_pair_all":
            done = []
            for g in st.pair_inbox():
                if g["guess"]:
                    done.append(st.accept_pair(g["file"], g["guess"], who))
            return {"ok": True, "message": f"Paired {len(done)} picture(s) by their guesses.", "paired": done}
        if action == "desk_paste":
            m = view.paste_finding(st, str(body.get("text") or ""), who, ask=str(body.get("ask") or ""),
                                   kind=str(body.get("kind") or "idea"))
            return {"ok": True, "message": f"Filed as {m['id']}.", "finding": m}
        if action == "desk_copy":
            k, iid = str(body.get("kind")), str(body.get("id"))
            text = view.copy_text_for_ask(st, iid) if k == "ask" else view.copy_text_for_picture(st, iid)
            return {"ok": True, "message": "Copied.", "text": text}
        if action == "desk_open_inbox":
            from . import osopen
            osopen.open_path(st.inbox())
            return {"ok": True, "message": "Opened the inbox folder."}
        if action == "desk_may_read_save":
            if settings.is_assistant(who):
                return {"ok": False, "message": "what a seat may read is the owner's to change — propose it in a letter"}
            new = body.get("list")
            if isinstance(new, str):
                new = json.loads(new)
            if not isinstance(new, dict) or not isinstance(new.get("may"), list) or not isinstance(new.get("never", []), list):
                return {"ok": False, "message": "the list needs \"may\" (a list) and \"never\" (a list)"}
            for m in new["may"]:
                if m.get("in") not in reads.TREES or not str(m.get("glob") or "").strip():
                    return {"ok": False, "message": f"each 'may' entry needs in: game|forge and a glob ({m})"}
            p = st.dir / "may_read.json"
            if p.exists():
                h = st.dir / "_history"
                h.mkdir(exist_ok=True)
                shutil.copy2(p, h / f"may_read_{store.now().replace(':', '')}.json")
            p.write_text(json.dumps(new, indent=1, ensure_ascii=False), encoding="utf-8")
            st.log(who, "changed what the seat may read")
            return {"ok": True, "message": "Saved. The seat sees the new list on its next call."}
    except (seats.DeskError, ValueError, KeyError, FileNotFoundError) as e:
        return {"ok": False, "message": str(e)}
    return {"ok": False, "message": f"unknown action {action}"}
