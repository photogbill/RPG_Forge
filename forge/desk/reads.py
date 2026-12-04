"""What a seat may read, and the path guard (BUILD 112 Part 1). Stdlib only.

A seat sees two trees by name: "game/..." (the game's folder) and "forge/..." (the forge's folder). Its list is
<game_root>/desk/<seat>/may_read.json:

    {"may":   [{"in": "game", "glob": "*.md"}, {"in": "game", "glob": "project/data/**"}, {"in": "forge", "glob": "docs/**"}],
     "never": ["game/mail/**", "**/.git/**", "**/*.key"],
     "skip_git_ignored": true, "max_bytes_per_read": 102400}

A path is read only when: it names one of the two trees; it does not climb out (no "..", no drive, no absolute path); no
part of it is a link or a junction, and it resolves inside its tree; it matches a "may" glob; it matches no "never" glob
and none of the built-in never-list (keys, secrets, .git, the desk itself); it is not git-ignored (when skip_git_ignored);
and it is text. Every read and every refusal is written to reads_<date>.log in the seat's folder: what, how big, when.
Whatever a seat reads leaves this computer — keep the list short.
"""
from __future__ import annotations

import datetime as dt
import functools
import json
import os
import re
import time
from pathlib import Path

from .seats import ROOT as FORGE_ROOT, DeskError

TREES = ("game", "forge")
BUILT_IN_NEVER = [
    "**/.git/**", "**/.git", "**/.env", "**/*.env", "**/*.key", "**/*.pem", "**/*.pfx", "**/*.p12", "**/id_rsa*",
    "**/*secret*", "**/*password*", "**/*token*", "**/credentials*", "**/*.kdbx",
    "game/desk/**", "forge/local/**", "forge/venv/**", "forge/venv_mcp/**", "forge/engines/**",
]
TEXT_SNIFF = 8192
DEFAULT_MAX_BYTES = 100 * 1024
MAX_LINES = 2000
LIST_MAX = 500
SEARCH_BUDGET_S = 20.0
SEARCH_FILE_MAX = 1_000_000
SEARCH_HITS = 100


class Refused(DeskError):
    pass


@functools.lru_cache(maxsize=4096)
def _rx(glob: str) -> re.Pattern:
    """A glob with ** (any depth), * (within one folder) and ?; case-insensitive (Windows names)."""
    g = glob.strip().replace("\\", "/")
    out, i = "", 0
    while i < len(g):
        if g.startswith("**/", i):
            out += r"(?:.*/)?"
            i += 3
        elif g.startswith("**", i):
            out += r".*"
            i += 2
        elif g[i] == "*":
            out += r"[^/]*"
            i += 1
        elif g[i] == "?":
            out += r"[^/]"
            i += 1
        else:
            out += re.escape(g[i])
            i += 1
    return re.compile(r"\A" + out + r"\Z", re.IGNORECASE)


def matches(path: str, glob: str) -> bool:
    return bool(_rx(glob).match(path))


class GitIgnore:
    """A conservative reading of .gitignore files: a negation (!x) never un-ignores, so the guard refuses more, not less."""

    def __init__(self, tree_root: Path):
        self.root = tree_root
        self._cache: dict[str, list[tuple[bool, bool, str]]] = {}

    def _rules(self, rel_dir: str) -> list[tuple[bool, bool, str]]:
        if rel_dir in self._cache:
            return self._cache[rel_dir]
        rules = []
        p = self.root / rel_dir / ".gitignore" if rel_dir else self.root / ".gitignore"
        try:
            for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                s = line.strip()
                if not s or s.startswith("#") or s.startswith("!"):
                    continue
                dir_only = s.endswith("/")
                s = s.rstrip("/")
                anchored = s.startswith("/") or "/" in s
                rules.append((anchored, dir_only, s.lstrip("/")))
        except OSError:
            pass
        self._cache[rel_dir] = rules
        return rules

    def ignored(self, rel: str, is_dir: bool = False) -> bool:
        parts = [x for x in rel.split("/") if x]
        for d in range(len(parts)):                              # .gitignore in the tree's root and in each folder on the way
            base = "/".join(parts[:d])
            sub = parts[d:]
            for anchored, dir_only, pat in self._rules(base):
                for i in range(1, len(sub) + 1):
                    target_is_dir = i < len(sub) or is_dir
                    if dir_only and not target_is_dir:
                        continue
                    if anchored:
                        if matches("/".join(sub[:i]), pat):
                            return True
                    elif matches(sub[i - 1], pat):
                        return True
        return False


class Guard:
    def __init__(self, game_root: Path, seat_dir: Path, forge_root: Path | None = None):
        self.trees = {"game": Path(game_root), "forge": Path(forge_root or FORGE_ROOT)}
        self.seat_dir = Path(seat_dir)
        self.cfg = load_list(self.seat_dir)
        self._gi = {k: GitIgnore(v) for k, v in self.trees.items()}

    # ------------------------------------------------------------------ the log
    def log(self, op: str, path: str, **kw) -> None:
        self.seat_dir.mkdir(parents=True, exist_ok=True)
        row = {"at": dt.datetime.now().isoformat(timespec="seconds"), "op": op, "path": path, **kw}
        with open(self.seat_dir / f"reads_{dt.date.today():%Y-%m-%d}.log", "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    # ------------------------------------------------------------------ the rules
    def _split(self, vpath: str) -> tuple[str, str]:
        v = str(vpath or "").strip().replace("\\", "/")
        if not v or v.startswith("/") or re.match(r"^[A-Za-z]:", v) or "\x00" in v:
            raise Refused(f"not a desk path: {vpath!r} (paths start with game/ or forge/)")
        parts = [p for p in v.split("/") if p not in ("", ".")]
        if not parts or parts[0] not in TREES:
            raise Refused(f"not a desk path: {vpath!r} (paths start with game/ or forge/)")
        if any(p == ".." for p in parts):
            raise Refused(f"refused: {vpath!r} climbs out of its folder")
        return parts[0], "/".join(parts[1:])

    def why_not(self, vpath: str, is_dir: bool = False) -> str:
        """'' when the path may be read (or, for a folder, walked); else the reason."""
        tree, rel = self._split(vpath)
        full = f"{tree}/{rel}".rstrip("/")
        for g in BUILT_IN_NEVER + list(self.cfg.get("never") or []):
            if matches(full, g) or (is_dir and matches(full + "/x", g) and g.endswith("/**")):
                return f"on the never-list ({g})"
        if rel and self.cfg.get("skip_git_ignored", True) and self._gi[tree].ignored(rel, is_dir):
            return "git-ignored (kept off the desk)"
        root = self.trees[tree]
        cur = root
        for part in [p for p in rel.split("/") if p]:
            cur = cur / part
            if os.path.islink(cur) or _is_junction(cur):
                return "a link or junction (refused)"
        try:
            real = cur.resolve(strict=False)
            real.relative_to(root.resolve())
        except (ValueError, OSError):
            return "outside its folder once resolved"
        if is_dir:
            if not any(_could_contain(full, m) for m in self._may(tree)):
                return "not on this seat's list"
            return ""
        if not any(matches(full, m) for m in self._may(tree)):
            return "not on this seat's list"
        return ""

    def _may(self, tree: str) -> list[str]:
        return [f"{tree}/{m.get('glob', '').lstrip('/')}" for m in (self.cfg.get("may") or []) if m.get("in") == tree]

    def real(self, vpath: str) -> Path:
        tree, rel = self._split(vpath)
        return self.trees[tree] / rel

    # ------------------------------------------------------------------ the three reads
    def read(self, vpath: str, start_line: int = 1, max_lines: int = 400) -> dict:
        reason = self.why_not(vpath)
        if reason:
            self.log("read", vpath, refused=reason)
            raise Refused(f"refused: {vpath} — {reason}")
        p = self.real(vpath)
        if not p.is_file():
            self.log("read", vpath, refused="no such file")
            raise Refused(f"no such file: {vpath}")
        raw = p.read_bytes()
        if b"\x00" in raw[:TEXT_SNIFF]:
            self.log("read", vpath, refused="not a text file")
            raise Refused(f"refused: {vpath} is not a text file")
        lines = raw.decode("utf-8", errors="replace").splitlines()
        start = max(1, int(start_line or 1))
        n = max(1, min(int(max_lines or 400), MAX_LINES))
        cap = int(self.cfg.get("max_bytes_per_read") or DEFAULT_MAX_BYTES)
        out, size, i = [], 0, start - 1
        while i < len(lines) and len(out) < n:
            b = len(lines[i].encode("utf-8")) + 1
            if out and size + b > cap:
                break
            out.append(lines[i][: cap])
            size += b
            i += 1
        end = start + len(out) - 1
        more = end < len(lines)
        self.log("read", vpath, bytes=size, lines=[start, end], total_lines=len(lines))
        return {"path": vpath, "start_line": start, "end_line": end, "total_lines": len(lines), "more": more,
                "next_start_line": end + 1 if more else None,
                "text": "\n".join(f"{start + k}: {l}" for k, l in enumerate(out))}

    def walk(self, vpath: str = "", glob: str = "", limit: int = LIST_MAX):
        """Every readable file under vpath (a tree or a folder in one), pruning refused folders as it goes."""
        roots = [vpath.strip("/")] if vpath.strip("/") else list(TREES)
        for top in roots:
            tree, rel = self._split(top)
            base = self.trees[tree] / rel if rel else self.trees[tree]
            if not base.is_dir() or (rel and self.why_not(f"{tree}/{rel}", is_dir=True)):
                continue
            for d, dirs, files in os.walk(base):
                rd = Path(d).relative_to(self.trees[tree]).as_posix()
                rd = "" if rd == "." else rd
                dirs[:] = sorted(x for x in dirs if not self.why_not(f"{tree}/{rd + '/' if rd else ''}{x}", is_dir=True))
                for f in sorted(files):
                    v = f"{tree}/{rd + '/' if rd else ''}{f}"
                    if glob and not matches(f, glob) and not matches(v, glob):
                        continue
                    if not self.why_not(v):
                        yield v
                        limit -= 1
                        if limit <= 0:
                            return

    def listing(self, vpath: str = "", glob: str = "", limit: int = LIST_MAX) -> dict:
        limit = max(1, min(int(limit or LIST_MAX), LIST_MAX))
        if vpath.strip("/"):
            self._split(vpath)
        files = list(self.walk(vpath, glob, limit + 1))
        self.log("list", vpath or "(all)", glob=glob, count=len(files[:limit]))
        return {"under": vpath or "(everything this seat may read)", "files": files[:limit], "more": len(files) > limit}

    def search(self, words: str, vpath: str = "", glob: str = "") -> dict:
        ws = [w.lower() for w in str(words or "").split() if w.strip()]
        if not ws:
            raise Refused("search needs words")
        t0, hits, scanned, stopped = time.time(), [], 0, ""
        for v in self.walk(vpath, glob, 100000):
            if time.time() - t0 > SEARCH_BUDGET_S:
                stopped = "time"
                break
            p = self.real(v)
            try:
                if p.stat().st_size > SEARCH_FILE_MAX:
                    continue
                raw = p.read_bytes()
            except OSError:
                continue
            if b"\x00" in raw[:TEXT_SNIFF]:
                continue
            scanned += 1
            for k, line in enumerate(raw.decode("utf-8", errors="replace").splitlines(), 1):
                low = line.lower()
                if all(w in low for w in ws):
                    hits.append({"path": v, "line": k, "text": line.strip()[:240]})
                    if len(hits) >= SEARCH_HITS:
                        stopped = "hits"
                        break
            if stopped == "hits":
                break
        self.log("search", vpath or "(all)", words=words[:200], files_scanned=scanned, hits=len(hits))
        return {"words": words, "hits": hits, "files_scanned": scanned,
                "stopped_early": {"time": "the time budget ran out — narrow it with a folder or a glob",
                                  "hits": f"the first {SEARCH_HITS} hits only — use more words"}.get(stopped, "")}


def _is_junction(p: Path) -> bool:
    try:
        return bool(getattr(os.path, "isjunction", lambda _p: False)(p))
    except OSError:
        return True


def _could_contain(dir_v: str, glob: str) -> bool:
    """Could anything under folder dir_v match glob? (prunes the walk; generous when unsure)."""
    gparts = glob.split("/")
    dparts = dir_v.split("/")
    for i, dp in enumerate(dparts):
        if i >= len(gparts):
            return False
        g = gparts[i]
        if g == "**":
            return True
        if not matches(dp, g):
            return False
    return len(gparts) > len(dparts)


def load_list(seat_dir: Path) -> dict:
    p = Path(seat_dir) / "may_read.json"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}                                                # no list: the seat may read nothing


def reads_log(seat_dir: Path, days: int = 7, limit: int = 500) -> list[dict]:
    rows = []
    for p in sorted(Path(seat_dir).glob("reads_*.log"))[-days:]:
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
    return rows[-limit:]
