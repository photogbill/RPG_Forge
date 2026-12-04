"""Notes in, canon out (BUILD 131 Part 4): the owner drops any text, Markdown or PDF — an exported chat, a page of his own
notes — and the forge sorts what is in it into canon, later, and not used.

  add(root, adp, src, who)       a note taken in: its text read (a PDF with no text layer is read by OCR), an exported chat
                                 split into the owner's words and the assistant's by its markers (a plain note is all his),
                                 every proper name and coined term listed and checked against the game's claims register
                                 and canon files: already canon · new · may contradict (with the line it may contradict),
                                 and one proposal for each passage that brings in something new
  press(root, adp, note, pid, choice, who)
                                 Canon — a line in the rulings book with its source and date (rulings.record), the names in
                                 the claims register; Later — two lines in the game's seeds file; Not used — kept, said so.
                                 Only the owner's own words go to Canon without a second look; an assistant's elaboration
                                 needs `second_look` and a person (it is never recorded as the owner's ruling by an assistant)
  undo(root, adp, note, pid, who)
                                 a press taken back: what it wrote in the seeds file or the claims register is taken out
                                 again; a ruling stays in the book (it is append-only) and a person retires it

An assistant may press only while the owner's "Don't wait for me" is on (nowait.py) and names it (or names nobody); every
press is signed. Where things go is the game adapter's: notes_canon_files(), claims_files(), claims_out_file(),
seeds_file() — defaults: the rulings book's files, none, notes_in/claims.jsonl, notes_in/LATER.md. Notes live in
<game_root>/notes_in/<id>/ (the source, text.txt, note.json). Nothing here names a game.
"""
from __future__ import annotations

import fnmatch
import json
import re
import secrets
import shutil
from datetime import datetime
from pathlib import Path

from ..log import get

log = get("notes_in")

CHOICES = ("canon", "later", "not_used")
OWNER_MARK = re.compile(r"^\s*(user prompt|user|you said|human|me|prompt|you|my question)\s*:\s*", re.I)
ASSIST_MARK = re.compile(r"^\s*(response|assistant|chatgpt said|chatgpt|gemini said|gemini|claude said|claude|model|ai|answer)"
                         r"\s*:\s*", re.I)
STOP = set("""a an and are as at be but by for from had has have he her his i if in into is it its me my no not of on or our
she so that the their them then there these they this to too was we were what when where which who why will with you your
also any are both can could did do does done each every first how just like may might more most much must new now off old
once one only other out over own same should since some still such than through under up upon very well while would yet
act acts chapter part scene overview title quest quests note notes design document game games final fantasy section level
monday tuesday wednesday thursday friday saturday sunday january february march april june july august september october
november december yes no ok okay here this that sure great good let lets thanks thank please key core main summary goal
goals idea ideas option options step steps phase phases player players story stories mission missions table figure version
""".split())
LEAD = set("a an the this that these those my our his her their its your some any every each".split())
TERM = re.compile(r"\b([A-Z][a-z'’]+(?:[ -](?:of |the |de |la |von |van )?[A-Z][a-z'’]+){1,4}|[A-Z]{3,}(?: [A-Z]{3,}){0,3}|"
                  r"[A-Z][a-z]+[A-Z][A-Za-z]+|[A-Z][a-z'’]{2,})\b")


# ------------------------------------------------------------------------------------------------ reading
def read_text(src: Path) -> dict:
    """{"text", "pages", "ocr_pages", "missing"}: a text or Markdown file as it is; a PDF by its text layer, and each page
    with almost none of it by OCR (rapidocr, offline) — or listed under "missing" when no OCR engine is installed
    (get_ocr.bat installs one)."""
    src = Path(src)
    if src.suffix.lower() != ".pdf":
        return {"text": src.read_text(encoding="utf-8", errors="replace"), "pages": 1, "ocr_pages": [], "missing": []}
    try:
        from pypdf import PdfReader
    except ImportError:
        return {"text": "", "pages": 0, "ocr_pages": [], "missing": ["pypdf is not installed (get_ocr.bat)"]}
    rd = PdfReader(str(src))
    texts, need = [], []
    for i, pg in enumerate(rd.pages):
        t = pg.extract_text() or ""
        texts.append(t)
        if len(t.strip()) < 80:
            need.append(i)
    ocr, missing = [], []
    if need:
        try:
            import pypdfium2 as pdfium
            from rapidocr_onnxruntime import RapidOCR
            eng, doc = RapidOCR(), pdfium.PdfDocument(str(src))
            for i in need:
                img = doc[i].render(scale=2.0).to_pil()
                import numpy as np
                res, _ = eng(np.asarray(img))
                texts[i] = "\n".join(r[1] for r in (res or []))
                ocr.append(i + 1)
        except ImportError:
            missing.append(f"{len(need)} page(s) have no text layer and no OCR engine is installed (get_ocr.bat): "
                           + ", ".join(str(i + 1) for i in need[:30]))
    return {"text": "\n\n".join(texts), "pages": len(texts), "ocr_pages": ocr, "missing": missing}


def split(text: str) -> tuple[str, list[dict]]:
    """("chat" | "plain", [{"who": "owner" | "assistant", "text"}]). A chat needs at least two markers of each side or
    one of each; anything before the first marker is the owner's (the title he gave it)."""
    lines = text.splitlines()
    marks = [(i, "owner") for i, ln in enumerate(lines) if OWNER_MARK.match(ln)] + \
            [(i, "assistant") for i, ln in enumerate(lines) if ASSIST_MARK.match(ln)]
    kinds = {k for _, k in marks}
    if len(kinds) < 2:
        return "plain", [{"who": "owner", "text": text.strip()}]
    marks.sort()
    parts = []
    head = "\n".join(lines[: marks[0][0]]).strip()
    if head:
        parts.append({"who": "owner", "text": head})
    for n, (i, who) in enumerate(marks):
        end = marks[n + 1][0] if n + 1 < len(marks) else len(lines)
        first = (OWNER_MARK if who == "owner" else ASSIST_MARK).sub("", lines[i])
        body = "\n".join([first] + lines[i + 1: end]).strip()
        if body:
            parts.append({"who": who, "text": body})
    return "chat", parts


def terms(text: str) -> dict:
    """Every proper name and coined term, with how often it comes: two-to-five capitalised words in a row, words in
    capitals, joined-up names, and a capitalised word that is not the first of its sentence (or comes twice)."""
    out: dict[str, int] = {}
    for sent in re.split(r"(?<=[.!?:\n])\s+", text):
        sent = sent.strip(" *#>-_`\"'“”")
        for m in TERM.finditer(sent):
            t = m.group(1).strip()
            words = t.split()
            if len(words) == 1:
                if t.lower() in STOP or len(t) < 3:
                    continue
                if m.start() == 0 and not t.isupper():
                    out.setdefault("__first__" + t, 0)
                    out["__first__" + t] += 1
                    continue
            while words and words[0].lower() in LEAD:
                words = words[1:]
            t = " ".join(words)
            if not t or t.lower() in STOP:
                continue
            out[t] = out.get(t, 0) + 1
    firsts = {k[9:]: v for k, v in out.items() if k.startswith("__first__")}
    res = {k: v for k, v in out.items() if not k.startswith("__first__")}
    for t, n in firsts.items():                       # a sentence-first word counts once it is seen elsewhere, or twice
        if t in res or n >= 2:
            res[t] = res.get(t, 0) + n
    return res


# ------------------------------------------------------------------------------------------------ what the game knows
def _adp_call(adp, name, default):
    f = getattr(adp, name, None) if adp is not None else None
    try:
        return f() if callable(f) else default
    except Exception:  # noqa: BLE001 — an adapter that can't say falls back to the default
        return default


def _glob(root: Path, pats) -> list[Path]:
    files, drop = [], [p[1:] for p in pats if str(p).startswith("!")]
    for p in pats:
        if str(p).startswith("!"):
            continue
        files += [f for f in root.glob(p) if f.is_file()]
    return sorted({f for f in files if not any(fnmatch.fnmatch(f.name, d) for d in drop)})


def canon_corpus(root: Path, adp=None) -> dict:
    """{"files": [rel], "text": lower-cased text of every canon file, "lines": [(rel, line)], "claims": {lower name or id: rec}}."""
    from . import rulings
    pats = _adp_call(adp, "notes_canon_files", None) or rulings.ruling_files(root, adp)
    files = _glob(root, pats)
    lines, chunks = [], []
    for f in files:
        try:
            t = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        rel = f.relative_to(root).as_posix()
        chunks.append(t.lower())
        lines += [(rel, ln) for ln in t.splitlines() if ln.strip()]
    claims = {}
    for f in _glob(root, _adp_call(adp, "claims_files", ()) or ()):
        for ln in f.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                c = json.loads(ln)
            except ValueError:
                continue
            for k in (c.get("name"), c.get("id")):
                if k:
                    claims[str(k).lower().replace("_", " ")] = {**c, "_file": f.relative_to(root).as_posix()}
    return {"files": [f.relative_to(root).as_posix() for f in files], "text": "\n".join(chunks), "lines": lines, "claims": claims}


def _content(phrases) -> set:
    return {w for x in phrases for w in x.split() if w not in STOP and len(w) > 2}


IS_A = re.compile(r"\b(?:is|was|are|were)\s+(?:a|an|the|his|her|their)\s+((?:[a-z'-]+\s){0,3}[a-z'-]+)")


def status_of(term: str, corpus: dict, note_text: str) -> dict:
    """already canon · new · may contradict (a "X is a …" in the note against a different "X is a …" in canon)."""
    low = term.lower()
    claim = corpus["claims"].get(low)
    found = claim is not None or re.search(rf"(?<![a-z0-9]){re.escape(low)}(?![a-z0-9])", corpus["text"]) is not None
    if not found:
        return {"status": "new"}
    out = {"status": "canon", "where": claim["_file"] if claim else None}
    mine = {m.group(1).strip() for s in re.split(r"(?<=[.!?])\s+", note_text) if term in s
            for m in IS_A.finditer(s.lower()[s.lower().find(low):][:160])}
    if mine:
        for rel, ln in corpus["lines"]:
            if term.lower() not in ln.lower():
                continue
            theirs = {m.group(1).strip() for m in IS_A.finditer(ln.lower()[ln.lower().find(low):][:160])}
            if theirs and mine and not (_content(theirs) & _content(mine)):
                return {"status": "contradicts", "where": rel, "line": ln.strip()[:300],
                        "says": sorted(mine)[0], "canon_says": sorted(theirs)[0]}
        out.setdefault("where", None)
    if out.get("where") is None:
        out["where"] = next((rel for rel, ln in corpus["lines"] if low in ln.lower()), None)
    return out


# ------------------------------------------------------------------------------------------------ the notes
def base(root: Path) -> Path:
    return Path(root) / "notes_in"


def _save(d: Path, note: dict) -> None:
    tmp = d / "note.json.tmp"
    tmp.write_text(json.dumps(note, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(d / "note.json")


def load(root: Path, nid: str) -> dict:
    return json.loads((base(root) / nid / "note.json").read_text(encoding="utf-8"))


def listing(root: Path) -> list[dict]:
    out = []
    for f in sorted(base(root).glob("*/note.json")):
        try:
            n = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        ps = n.get("proposals") or []
        out.append({"id": n["id"], "title": n["title"], "at": n["at"], "kind": n["kind"], "who": n["who"],
                    "proposals": len(ps), "waiting": sum(1 for p in ps if not p.get("press")),
                    "new_terms": sum(1 for t in n.get("terms") or [] if t["status"] == "new"),
                    "contradicts": sum(1 for t in n.get("terms") or [] if t["status"] == "contradicts"),
                    "missing": n.get("missing") or []})
    return sorted(out, key=lambda x: x["at"], reverse=True)


def _proposals(parts: list[dict], tl: list[dict]) -> list[dict]:
    """The owner's own paragraphs that name anything (his words are rulings to sort, whatever they name), and the
    assistant's paragraphs that bring in something new or something that may contradict canon."""
    new = {t["term"] for t in tl if t["status"] in ("new", "contradicts")}
    every = {t["term"] for t in tl}
    out = []
    for k, p in enumerate(parts):
        pool = every if p["who"] == "owner" else new
        for para in [x.strip() for x in re.split(r"\n\s*\n", p["text"]) if x.strip()]:
            hit = sorted({t for t in pool if re.search(rf"(?<![A-Za-z0-9]){re.escape(t)}(?![A-Za-z0-9])", para)})
            if hit:
                out.append({"id": f"p{len(out) + 1}", "from": p["who"], "part": k, "terms": hit,
                            "new": sorted(set(hit) & new), "text": para[:1600], "press": None})
    return out


def reread(root: Path, adp, nid: str) -> dict:
    """Read a note again against canon as it is now (after other presses); presses already made are kept."""
    d = base(root) / nid
    note = load(root, nid)
    text = (d / "text.txt").read_text(encoding="utf-8")
    kind, parts = split(text)
    corpus = canon_corpus(root, adp)
    seen = {}
    for p in parts:
        for t, n in terms(p["text"]).items():
            s = seen.setdefault(t, {"term": t, "count": 0, "in_owner": False})
            s["count"] += n
            s["in_owner"] = s["in_owner"] or p["who"] == "owner"
    tl = [{**s, **status_of(t, corpus, text)} for t, s in sorted(seen.items(), key=lambda kv: -kv[1]["count"])
          if s["count"] >= 2 or s["in_owner"]]
    pressed = {(p["part"], p["text"]): p for p in note.get("proposals") or [] if p.get("press") or p.get("undone")}
    props = _proposals(parts, tl)
    for p in props:
        old = pressed.get((p["part"], p["text"]))
        if old:
            p.update(press=old.get("press"), **({"undone": old["undone"]} if old.get("undone") else {}))
    note.update(kind=kind, terms=tl, proposals=props, reread=datetime.now().isoformat(timespec="seconds"),
                canon_files=len(corpus["files"]), claims=len(corpus["claims"]))
    _save(d, note)
    return note


def add(root: Path, adp, src, who: str, title: str | None = None, text: str | None = None) -> dict:
    """Take a note in (a file path, or `text` given straight)."""
    if not who:
        raise ValueError("a note is signed — set who you are first")
    root = Path(root)
    now = datetime.now()
    nid = f"n{now:%Y%m%d-%H%M%S}-{secrets.token_hex(2)}"
    d = base(root) / nid
    d.mkdir(parents=True, exist_ok=True)
    if text is None:
        src = Path(src)
        shutil.copyfile(src, d / ("source" + src.suffix.lower()))
        got = read_text(src)
        title = title or src.stem
    else:
        (d / "source.txt").write_text(text, encoding="utf-8")
        got = {"text": text, "pages": 1, "ocr_pages": [], "missing": []}
        title = title or (text.strip().splitlines() or ["a note"])[0][:80]
    (d / "text.txt").write_text(got["text"], encoding="utf-8")
    kind, parts = split(got["text"])
    corpus = canon_corpus(root, adp)
    owner_text = "\n".join(p["text"] for p in parts if p["who"] == "owner")
    seen = {}
    for p in parts:
        for t, n in terms(p["text"]).items():
            s = seen.setdefault(t, {"term": t, "count": 0, "in_owner": False})
            s["count"] += n
            s["in_owner"] = s["in_owner"] or p["who"] == "owner"
    tl = []
    for t, s in sorted(seen.items(), key=lambda kv: -kv[1]["count"]):
        if s["count"] < 2 and not s["in_owner"]:
            continue                                  # a name the assistant used once is not worth a line
        tl.append({**s, **status_of(t, corpus, got["text"])})
    proposals = _proposals(parts, tl)
    note = {"id": nid, "title": title, "at": now.isoformat(timespec="seconds"), "who": who, "kind": kind,
            "source": next((f.name for f in d.glob("source.*")), None), "pages": got["pages"],
            "ocr_pages": got["ocr_pages"], "missing": got["missing"], "parts": [{"who": p["who"], "chars": len(p["text"])}
                                                                               for p in parts],
            "canon_files": len(corpus["files"]), "claims": len(corpus["claims"]), "terms": tl, "proposals": proposals}
    _save(d, note)
    log.info("note %s taken in by %s: %s, %s, %d terms (%d new), %d proposals", nid, who, title, kind, len(tl),
             sum(1 for t in tl if t["status"] == "new"), len(proposals))
    return note


# ------------------------------------------------------------------------------------------------ pressing
def may_press(who: str, owner: str | None) -> tuple[bool, str]:
    from . import nowait, settings
    if not who:
        return False, "set who you are first"
    if not settings.is_assistant(who):
        return True, ""
    st = nowait.get()
    if st["mode"] == "wait":
        return False, (f"{who} may sort notes only while “Don't wait for me” is on (Settings); until then they wait for "
                       f"{owner or 'the owner'}")
    if st.get("defer_to") and st["defer_to"].lower() != who.lower():
        return False, f"“Don't wait for me” names {st['defer_to']}, not {who}"
    return True, ""


def _rel_out(root: Path, adp, name: str, default: str) -> Path:
    rel = _adp_call(adp, name, None) or default
    p = Path(root) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _append_line(p: Path, line: str) -> None:
    with p.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def _take_out(p: Path, line: str) -> bool:
    if not p.exists():
        return False
    ls = p.read_text(encoding="utf-8").splitlines()
    if line not in ls:
        return False
    ls.remove(line)
    p.write_text("\n".join(ls) + ("\n" if ls else ""), encoding="utf-8")
    return True


def press(root: Path, adp, nid: str, pid: str, choice: str, who: str, second_look: bool = False, owner: str | None = None,
          note_words: str = "") -> dict:
    from . import rulings, settings
    if choice not in CHOICES:
        raise ValueError(f"a press is one of {', '.join(CHOICES)}")
    owner = owner or _adp_call(adp, "owner", None) or "the owner"
    ok, why = may_press(who, owner)
    if not ok:
        raise PermissionError(why)
    d = base(root) / nid
    note = load(root, nid)
    p = next((x for x in note["proposals"] if x["id"] == pid), None)
    if p is None:
        raise ValueError(f"no proposal {pid} in {nid}")
    if p.get("press"):
        raise ValueError(f"{pid} was pressed {p['press']['choice']} by {p['press']['by']} — undo it first")
    when = datetime.now()
    source = f"{owner}'s notes: “{note['title']}” ({note['at'][:10]})" + (", the assistant's words in it" if p["from"] == "assistant" else "")
    wrote = {}
    if choice == "canon":
        if p["from"] == "assistant":
            if settings.is_assistant(who):
                raise PermissionError("an assistant's elaboration is never made canon by an assistant: "
                                      f"{owner} looks at it and presses it")
            if not second_look:
                raise PermissionError("this is the assistant's elaboration, not your own words — look again, then press "
                                      "with second_look")
        text = note_words.strip() or p["text"]
        e = rulings.record(root, who, text, by=owner, source=source, tags=["from notes", nid])
        wrote["ruling"] = e["id"]
        cp = _rel_out(root, adp, "claims_out_file", "notes_in/claims.jsonl")
        lines = []
        for t in p["terms"]:
            ln = json.dumps({"kind": "term", "id": re.sub(r"[^a-z0-9]+", "_", t.lower()).strip("_"), "name": t,
                             "words": text[:200], "lane": "notes", "by": f"{who}, from {source}"}, ensure_ascii=False)
            _append_line(cp, ln)
            lines.append(ln)
        wrote["claims"] = {"file": cp.relative_to(root).as_posix(), "lines": lines}
    elif choice == "later":
        sp = _rel_out(root, adp, "seeds_file", "notes_in/LATER.md")
        l1 = f"- **{', '.join(p['terms'])}** — {(note_words.strip() or p['text'])[:300].replace(chr(10), ' ')}"
        l2 = f"  *(from {source}; put here by {who}, {when:%Y-%m-%d})*"
        _append_line(sp, l1)
        _append_line(sp, l2)
        wrote["seeds"] = {"file": sp.relative_to(root).as_posix(), "lines": [l1, l2]}
    p["press"] = {"choice": choice, "by": who, "at": when.isoformat(timespec="seconds"), "wrote": wrote,
                  **({"second_look": True} if second_look else {})}
    _save(d, note)
    try:
        from . import journal
        journal.append(root, who, "note", "notes", note=f"{note['title']} {pid}: {choice} ({', '.join(p['terms'])})", when=when)
    except Exception:  # noqa: BLE001
        pass
    log.info("notes %s %s pressed %s by %s", nid, pid, choice, who)
    return p


def undo(root: Path, adp, nid: str, pid: str, who: str) -> dict:
    """Take a press back. Seeds and claims lines it wrote are taken out; a ruling stays (append-only) and is named so a
    person retires it."""
    if not who:
        raise ValueError("set who you are first")
    d = base(root) / nid
    note = load(root, nid)
    p = next((x for x in note["proposals"] if x["id"] == pid), None)
    if not p or not p.get("press"):
        raise ValueError(f"{pid} has not been pressed")
    w = p["press"].get("wrote") or {}
    said = []
    for k in ("seeds", "claims"):
        if w.get(k):
            f = Path(root) / w[k]["file"]
            n = sum(1 for ln in w[k]["lines"] if _take_out(f, ln))
            said.append(f"{n} line(s) taken out of {w[k]['file']}")
    if w.get("ruling"):
        said.append(f"the ruling {w['ruling']} stays in the book (it is never edited): retire it there (a person)")
    p.setdefault("undone", []).append({**p["press"], "undone_by": who, "undone_at": datetime.now().isoformat(timespec="seconds")})
    p["press"] = None
    _save(d, note)
    return {"ok": True, "said": said}


# ------------------------------------------------------------------------------------------------ the drop folder
TAKES = (".txt", ".md", ".markdown", ".pdf", ".text")


def drop_dir(root: Path) -> Path:
    d = base(root) / "_drop"
    d.mkdir(parents=True, exist_ok=True)
    return d


def take_in_drop(root: Path, adp, who: str) -> dict:
    """Every text, Markdown or PDF file in notes_in/_drop taken in; each moved to _drop/_taken after (never deleted)."""
    d = drop_dir(root)
    taken, skipped = [], []
    for f in sorted(p for p in d.iterdir() if p.is_file()):
        if f.suffix.lower() not in TAKES:
            skipped.append(f.name)
            continue
        n = add(root, adp, f, who)
        dest = d / "_taken"
        dest.mkdir(exist_ok=True)
        target = dest / f.name
        if target.exists():
            target = dest / f"{f.stem}__{n['id']}{f.suffix}"
        try:
            f.replace(target)
        except OSError as ex:
            log.warning("notes: %s taken in but not moved (%s)", f.name, ex)
        taken.append({"id": n["id"], "title": n["title"], "proposals": len(n["proposals"]), "missing": n["missing"]})
    return {"taken": taken, "skipped": skipped,
            "message": f"{len(taken)} note(s) taken in" + (f"; {len(skipped)} left (not text, Markdown or PDF)" if skipped else "") + "."}


def main(argv=None) -> int:
    """python -m forge.suite.notes_in <file> [<file> …] — notes_in.bat (drag files onto it)."""
    import sys
    from . import games
    from .. import config as cfgmod
    args = list(argv if argv is not None else sys.argv[1:])
    if not args:
        print("Drag text, Markdown or PDF files onto notes_in.bat (or put them in the game's notes_in\\_drop folder).")
        return 1
    cfg = cfgmod.load()
    from .server import current_game
    gid = current_game(cfg)
    root, adp = games.game_root(cfg, gid), (games.adapter(cfg, gid) if games.has_adapter(cfg, gid) else None)
    owner = _adp_call(adp, "owner", None) or "the owner"
    for a in args:
        n = add(root, adp, Path(a), owner)
        new = sum(1 for t in n["terms"] if t["status"] == "new")
        con = sum(1 for t in n["terms"] if t["status"] == "contradicts")
        print(f"{n['title']}: {n['kind']}, {len(n['terms'])} names ({new} new, {con} may contradict), "
              f"{len(n['proposals'])} to sort — Story -> Notes in the Workbench.")
        for m in n["missing"]:
            print("   " + m)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
