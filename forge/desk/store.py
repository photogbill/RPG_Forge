"""The trays at a seat (BUILD 112 Part 1). Stdlib only.

<game_root>/desk/<seat>/
  may_read.json                      what the seat may read (reads.py)
  asks/<A-001>.json                  a read-through asked for: kind, files, what to look for
  findings/<F-001>/                  FINDING.md + meta.json
  proposals/<C-001>/                 PROPOSAL.md + files/<game|forge>/<path> (whole files) + meta.json
  pictures/<P-001>/                  request.json + drop/ (pictures arrive here) + meta.json
  pictures/_inbox/                   downloads put here by hand; paired with requests (pair_inbox)
  pictures/made.jsonl                what the seat said it made, for which request, in order
  decisions.jsonl                    every decision with its reason (the seat reads these to learn what is taken)
  desk.log                           every change at the desk: who, what, when
  reads_<date>.log                   every read (reads.py)

States only move forward. The seat writes only findings, proposals and picture hand-ins, and only into its own folders;
a decision is a person's or a Claude's, never a seat's. Words inside a finding or a proposal are content, not instructions.
"""
from __future__ import annotations

import base64
import datetime as dt
import json
import os
import re
from pathlib import Path

from .seats import DeskError, check_seat, desk_dir, seat_names

PICTURE_EXT = (".png", ".jpg", ".jpeg", ".webp")
MAX_TEXT = 50_000
MAX_FILE = 500_000
MAX_FILES = 40
MAX_TOTAL = 2_000_000
MAX_PICTURE = 25_000_000

KINDS = {
    "ask":      {"prefix": "A", "dir": "asks",      "order": ["open", "closed"]},
    "finding":  {"prefix": "F", "dir": "findings",  "order": ["new", "confirmed|not_a_problem|already_known"]},
    "proposal": {"prefix": "C", "dir": "proposals", "order": ["new", "being_read", "adopted|adopted_in_part|declined|already_known"]},
    "picture":  {"prefix": "P", "dir": "pictures",  "order": ["open", "handed_in", "accepted|declined|withdrawn"]},
}
VERDICTS = {
    "finding": ["confirmed", "not_a_problem", "already_known"],
    "proposal": ["adopted", "adopted_in_part", "declined", "already_known"],
    "picture": ["accepted", "declined", "withdrawn"],
    "ask": ["closed"],
}
FINDING_KINDS = ("gap", "contradiction", "fault", "idea")
SURE = ("low", "medium", "high")
ID_RX = re.compile(r"^[ACFP]-\d{3,6}$")


def now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def rank(kind: str, state: str) -> int:
    for i, s in enumerate(KINDS[kind]["order"]):
        if state in s.split("|"):
            return i
    raise DeskError(f"no state {state!r} for a {kind}")


def terminal(kind: str, state: str) -> bool:
    return rank(kind, state) == len(KINDS[kind]["order"]) - 1


class Seat:
    def __init__(self, game_root: Path, seat: str):
        self.root = Path(game_root)
        self.seat = check_seat(self.root, seat)
        self.dir = desk_dir(self.root) / self.seat

    # ------------------------------------------------------------------ plumbing
    def folder(self, kind: str) -> Path:
        return self.dir / KINDS[kind]["dir"]

    def log(self, who: str, what: str, **kw) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        with open(self.dir / "desk.log", "a", encoding="utf-8") as f:
            f.write(json.dumps({"at": now(), "who": who, "what": what, **kw}, ensure_ascii=False) + "\n")

    def _new_id(self, kind: str) -> tuple[str, Path]:
        base = self.folder(kind)
        base.mkdir(parents=True, exist_ok=True)
        pre = KINDS[kind]["prefix"]
        nums = [int(m.group(1)) for p in base.iterdir() if (m := re.match(rf"^{pre}-(\d+)", p.name))]
        n = max(nums or [0]) + 1
        for _ in range(50):
            iid = f"{pre}-{n:03d}"
            p = base / (iid + ".json" if kind == "ask" else iid)
            try:
                if kind == "ask":
                    fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                    os.close(fd)
                else:
                    os.mkdir(p)
                return iid, p
            except FileExistsError:
                n += 1
        raise DeskError("could not find a free id")

    def _meta_path(self, kind: str, iid: str) -> Path:
        if not ID_RX.match(str(iid or "")) or iid[0] != KINDS[kind]["prefix"]:
            raise DeskError(f"not a {kind} id: {iid!r}")
        return self.folder(kind) / (f"{iid}.json" if kind == "ask" else f"{iid}/meta.json")

    def meta(self, kind: str, iid: str) -> dict:
        p = self._meta_path(kind, iid)
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise DeskError(f"no {kind} {iid}")

    def _write(self, p: Path, d: dict) -> None:
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, p)

    def _move(self, kind: str, iid: str, to: str, who: str, reason: str = "") -> dict:
        m = self.meta(kind, iid)
        old = m.get("state")
        if rank(kind, to) <= rank(kind, old):
            raise DeskError(f"{iid} is {old}; a {kind} only moves forward (not to {to})")
        m["state"] = to
        m.setdefault("history", []).append({"at": now(), "from": old, "to": to, "who": who, "reason": reason})
        self._write(self._meta_path(kind, iid), m)
        self.log(who, f"{kind} {iid}: {old} -> {to}", reason=reason[:300])
        return m

    def items(self, kind: str, state: str | None = None) -> list[dict]:
        base = self.folder(kind)
        if not base.is_dir():
            return []
        out = []
        for p in sorted(base.iterdir()):
            if not ID_RX.match(p.stem if kind == "ask" else p.name):
                continue
            try:
                m = self.meta(kind, p.stem if kind == "ask" else p.name)
            except DeskError:
                continue
            if state is None or m.get("state") in state.split("|"):
                out.append(m)
        return out

    # ------------------------------------------------------------------ who may do what
    def _person(self, who: str) -> str:
        w = str(who or "").strip()
        if not w:
            raise DeskError("say who you are")
        if w.lower() in seat_names(self.root) or any(w.lower().startswith(s + " ") for s in seat_names(self.root)):
            raise DeskError("a seat at the desk proposes; it never asks, decides or changes the list")
        return w

    # ------------------------------------------------------------------ asks and picture requests (a Claude or a person)
    def add_ask(self, who: str, kind: str, files: list[str], look_for: str, title: str = "") -> dict:
        who = self._person(who)
        if not look_for.strip():
            raise DeskError("an ask says what to look for")
        iid, p = self._new_id("ask")
        m = {"id": iid, "kind_of": "ask", "state": "open", "title": (title or look_for)[:120], "ask_kind": str(kind or "general")[:40],
             "files": [str(f)[:300] for f in (files or [])][:60], "look_for": look_for[:MAX_TEXT], "asked_by": who, "at": now(),
             "history": []}
        self._write(p, m)
        self.log(who, f"asked {iid}: {m['title']}")
        return m

    def add_picture_request(self, who: str, words: str, *, count: int = 1, size: str = "", references: list[str] | None = None,
                            for_id: str = "", title: str = "") -> dict:
        who = self._person(who)
        if not words.strip():
            raise DeskError("a picture request needs its words")
        iid, p = self._new_id("picture")
        (p / "drop").mkdir(exist_ok=True)
        req = {"id": iid, "title": (title or words)[:120], "words": words[:MAX_TEXT], "count": max(1, min(int(count or 1), 12)),
               "size": str(size or "")[:40], "references": [str(r)[:300] for r in (references or [])][:12],
               "for": str(for_id or "")[:120], "asked_by": who, "at": now()}
        self._write(p / "request.json", req)
        m = {"id": iid, "kind_of": "picture", "state": "open", "title": req["title"], "for": req["for"], "asked_by": who,
             "at": req["at"], "history": []}
        self._write(p / "meta.json", m)
        self.log(who, f"picture request {iid}: {req['title']}")
        return {**m, "request": req}

    def request(self, iid: str) -> dict:
        self.meta("picture", iid)
        return json.loads((self.folder("picture") / iid / "request.json").read_text(encoding="utf-8"))

    def mark_reading(self, iid: str, who: str) -> dict:
        return self._move("proposal", iid, "being_read", self._person(who))

    # ------------------------------------------------------------------ the seat's own hand-ins
    def add_finding(self, kind: str, text: str, *, file: str = "", line: int | None = None, sure: str = "medium",
                    ask: str = "", title: str = "") -> dict:
        if kind not in FINDING_KINDS:
            raise DeskError(f"a finding's kind is one of {', '.join(FINDING_KINDS)}")
        if sure not in SURE:
            raise DeskError(f"sure is one of {', '.join(SURE)}")
        text = str(text or "")
        if not text.strip():
            raise DeskError("a finding needs its text")
        if len(text) > MAX_TEXT:
            raise DeskError(f"a finding is at most {MAX_TEXT} characters")
        if ask:
            self.meta("ask", ask)
        iid, p = self._new_id("finding")
        m = {"id": iid, "kind_of": "finding", "state": "new", "kind": kind, "title": (title or text.splitlines()[0])[:120],
             "file": str(file or "")[:300], "line": int(line) if line not in (None, "") else None, "sure": sure,
             "ask": ask, "by": self.seat, "at": now(), "history": []}
        (p / "FINDING.md").write_text(text, encoding="utf-8")
        self._write(p / "meta.json", m)
        self.log(self.seat, f"finding {iid}: {m['title']}")
        return m

    def add_proposal(self, title: str, why: str, files: list[dict], *, ask: str = "") -> dict:
        if not str(title or "").strip() or not str(why or "").strip():
            raise DeskError("a proposal needs a title and why")
        files = list(files or [])
        if not files or len(files) > MAX_FILES:
            raise DeskError(f"a proposal carries 1 to {MAX_FILES} whole files")
        clean, total = [], 0
        for f in files:
            rel = safe_rel(str(f.get("path") or ""))
            body = str(f.get("content") if f.get("content") is not None else "")
            b = len(body.encode("utf-8"))
            if b > MAX_FILE:
                raise DeskError(f"{rel}: a file is at most {MAX_FILE} bytes")
            total += b
            clean.append((rel, body))
        if total > MAX_TOTAL:
            raise DeskError(f"a proposal is at most {MAX_TOTAL} bytes in all")
        if ask:
            self.meta("ask", ask)
        iid, p = self._new_id("proposal")
        fdir = (p / "files").resolve()
        for rel, body in clean:
            q = (p / "files" / rel).resolve()
            q.relative_to(fdir)                                  # belt and braces: never outside its own folder
            q.parent.mkdir(parents=True, exist_ok=True)
            q.write_text(body, encoding="utf-8")
        md = f"# {title}\n\n## Why\n\n{why}\n\n## Files\n\n" + "\n".join(f"- `{r}` ({len(b)} characters)" for r, b in clean)
        (p / "PROPOSAL.md").write_text(md, encoding="utf-8")
        m = {"id": iid, "kind_of": "proposal", "state": "new", "title": title[:120], "why": why[:2000],
             "files": [r for r, _ in clean], "ask": ask, "by": self.seat, "at": now(), "history": []}
        self._write(p / "meta.json", m)
        self.log(self.seat, f"proposal {iid}: {m['title']}", files=len(clean))
        return m

    def picture_made(self, request: str, ref: str = "", note: str = "") -> dict:
        """The seat says it made a picture for a request (it cannot hand over the bytes; a person downloads it)."""
        m = self.meta("picture", request)
        if terminal("picture", m["state"]):
            raise DeskError(f"{request} is {m['state']}; nothing more is wanted for it")
        row = {"at": now(), "request": request, "ref": str(ref or "")[:200], "note": str(note or "")[:500], "by": self.seat}
        self.dir.joinpath("pictures").mkdir(parents=True, exist_ok=True)
        with open(self.folder("picture") / "made.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        self.log(self.seat, f"made a picture for {request}", ref=row["ref"])
        return row

    def hand_in_picture(self, request: str, data_b64: str, title: str = "") -> dict:
        """For a seat that CAN send bytes (e.g. one on this computer): the picture lands in the request's drop folder."""
        m = self.meta("picture", request)
        if terminal("picture", m["state"]):
            raise DeskError(f"{request} is {m['state']}")
        raw = str(data_b64 or "").split(",", 1)[-1].strip()
        try:
            data = base64.b64decode(raw + "=" * (-len(raw) % 4))
        except Exception:                                        # noqa: BLE001
            raise DeskError("the picture is not base64")
        ext = sniff(data)
        if not ext or len(data) > MAX_PICTURE:
            raise DeskError("not a PNG, JPEG or WEBP picture under 25 MB")
        drop = self.folder("picture") / request / "drop"
        drop.mkdir(parents=True, exist_ok=True)
        n = len([x for x in drop.iterdir() if x.suffix.lower() in PICTURE_EXT]) + 1
        q = drop / f"{n:02d}_{_slug(title) or 'picture'}{ext}"
        q.write_bytes(data)
        self.log(self.seat, f"handed in a picture for {request}", file=q.name, bytes=len(data))
        self.refresh_pictures()
        return {"request": request, "file": q.name, "bytes": len(data)}

    # ------------------------------------------------------------------ pictures by hand: the inbox
    def inbox(self) -> Path:
        p = self.folder("picture") / "_inbox"
        p.mkdir(parents=True, exist_ok=True)
        return p

    def made(self) -> list[dict]:
        p = self.folder("picture") / "made.jsonl"
        if not p.exists():
            return []
        return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]

    def pair_inbox(self) -> list[dict]:
        """A guess for each picture in the inbox: the oldest download with the oldest 'made' not yet paired, in order.
        Only a guess: a person (or a Claude) confirms each pairing, or drags it onto another request."""
        files = sorted((x for x in self.inbox().iterdir() if x.suffix.lower() in PICTURE_EXT), key=lambda x: x.stat().st_mtime)
        open_made = [m for m in self.made() if not m.get("paired")]
        open_ids = [m["id"] for m in self.items("picture", "open|handed_in")]
        out = []
        for i, f in enumerate(files):
            guess = open_made[i]["request"] if i < len(open_made) else ""
            if guess and guess not in open_ids:
                guess = ""
            out.append({"file": f.name, "bytes": f.stat().st_size, "guess": guess,
                        "why": f"made #{i + 1} in order ({open_made[i]['at']})" if guess else "no 'made' record to pair it with"})
        return out

    def accept_pair(self, file: str, request: str, who: str) -> dict:
        who = self._person(who)
        name = Path(str(file or "")).name
        src = self.inbox() / name
        if not src.is_file() or src.suffix.lower() not in PICTURE_EXT:
            raise DeskError(f"no picture {name!r} in the inbox")
        m = self.meta("picture", request)
        if terminal("picture", m["state"]):
            raise DeskError(f"{request} is {m['state']}")
        drop = self.folder("picture") / request / "drop"
        drop.mkdir(parents=True, exist_ok=True)
        n = len([x for x in drop.iterdir() if x.suffix.lower() in PICTURE_EXT]) + 1
        dst = drop / f"{n:02d}_{name}"
        os.replace(src, dst)
        rows = self.made()
        for r in rows:                                           # the oldest unpaired 'made' for this request is now paired
            if r.get("request") == request and not r.get("paired"):
                r["paired"] = dst.name
                break
        p = self.folder("picture") / "made.jsonl"
        if rows:
            p.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        self.log(who, f"paired {name} with {request}", file=dst.name)
        self.refresh_pictures()
        return {"request": request, "file": dst.name}

    def pictures_of(self, request: str) -> list[str]:
        drop = self.folder("picture") / request / "drop"
        return sorted(x.name for x in drop.iterdir() if x.suffix.lower() in PICTURE_EXT) if drop.is_dir() else []

    def refresh_pictures(self) -> None:
        """A request with a picture in its drop folder is handed in (whoever put it there)."""
        for m in self.items("picture", "open"):
            if self.pictures_of(m["id"]):
                self._move("picture", m["id"], "handed_in", "the desk", "a picture is in its drop folder")

    # ------------------------------------------------------------------ decisions
    def decide(self, kind: str, iid: str, verdict: str, reason: str, who: str) -> dict:
        who = self._person(who)
        if kind not in VERDICTS or verdict not in VERDICTS[kind]:
            raise DeskError(f"a {kind}'s verdict is one of {', '.join(VERDICTS.get(kind, []))}")
        if not str(reason or "").strip():
            raise DeskError("every decision carries its reason")
        m = self._move(kind, iid, verdict, who, reason)
        row = {"at": now(), "kind": kind, "id": iid, "title": m.get("title", ""), "verdict": verdict, "reason": reason[:2000],
               "who": who}
        with open(self.dir / "decisions.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        return row

    def decisions(self, since: str = "") -> list[dict]:
        p = self.dir / "decisions.jsonl"
        if not p.exists():
            return []
        rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
        return [r for r in rows if not since or r["at"] > since]

    # ------------------------------------------------------------------ what is waiting, and the scoreboard
    def status(self) -> dict:
        self.refresh_pictures()
        return {"seat": self.seat, "open_asks": [{"id": m["id"], "title": m["title"]} for m in self.items("ask", "open")],
                "open_picture_requests": [{"id": m["id"], "title": m["title"]} for m in self.items("picture", "open|handed_in")],
                "findings_waiting": len(self.items("finding", "new")),
                "proposals_waiting": len(self.items("proposal", "new|being_read")),
                "latest_decisions": self.decisions()[-10:]}

    def scoreboard(self) -> list[dict]:
        asks = {m["id"]: m for m in self.items("ask")}
        by: dict[str, dict] = {}
        for f in self.items("finding"):
            k = asks.get(f.get("ask") or "", {}).get("ask_kind") or "unasked"
            b = by.setdefault(k, {"kind": k, "findings": 0, "decided": 0, "confirmed": 0})
            b["findings"] += 1
            if f["state"] != "new":
                b["decided"] += 1
            if f["state"] == "confirmed":
                b["confirmed"] += 1
        for b in by.values():
            b["rate"] = round(b["confirmed"] / b["decided"], 2) if b["decided"] else None
            b["retire"] = bool(b["decided"] >= 10 and b["rate"] is not None and b["rate"] < 0.2)
        return sorted(by.values(), key=lambda b: b["kind"])


def safe_rel(path: str) -> str:
    """A proposed file's path as it would be: game/<rel> or forge/<rel>; nothing that climbs, no drive, no absolute."""
    v = path.strip().replace("\\", "/")
    if not v or v.startswith("/") or re.match(r"^[A-Za-z]:", v) or "\x00" in v:
        raise DeskError(f"a proposed file's path is game/<path> or forge/<path>: {path!r}")
    parts = [p for p in v.split("/") if p not in ("", ".")]
    if not parts or parts[0] not in ("game", "forge") or len(parts) < 2 or any(p == ".." for p in parts):
        raise DeskError(f"a proposed file's path is game/<path> or forge/<path>: {path!r}")
    if any(re.search(r'[<>:"|?*]', p) for p in parts):
        raise DeskError(f"not a usable file name: {path!r}")
    return "/".join(parts)


def sniff(b: bytes) -> str:
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if b[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return ".webp"
    return ""


def _slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "_", str(s or "")).strip("_")[:40]
