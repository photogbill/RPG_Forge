"""What each built place needs to stop being a greybox (BUILD 137 Parts 1 and 2) -- the forge lane, 2026-12-04.

A built place (out/places_run/<game>/<id>/: spec.json, stage.json) is bare structure. This step reads it with its kind and
the game's register, and writes needs.json beside them, in three sections:

  1. fixtures     what the kind's rooms hold (a gas station's pumps and counter, a ward's beds), each slot with the size it
                  must be, taken from the stage (a shelf never taller than its room). Sizes are given up front, so nothing is
                  checked for size afterwards. A kind script may declare its own slots (FIXTURES = {...} in the script);
                  otherwise forge/places_needs_rules.json says.
  2. dressing     by floor area: things per 100 m2 for the room's class (a home, a shop, a works hall, a walkway), times the
                  era (peace, war, after). A 16,000 m2 hall and a 60 m2 shop do not get the same count. Errs on the side of more.
  3. this place   what makes it this place and no other: left empty, with the register's sentence beside it, for a writer.

Then, for every fixture and every dressing family, find first (Part 2):
  a. already delivered: a delivered model of the same kind whose words and size answer the slot is reused. Reuse is counted
     per place, and a model that would stand in more than three towns is held for a writer to vary.
  b. the shelf: a model on the Libraries shelf whose licence allows a game that is sold (forge/library.py's list; a licence
     in doubt is left out).
  c. only then a proposal, written per region to games/<game>/wanted_3d/_b137_proposals_<region>.json. Nothing is queued:
     the files start with "_", which the world list never reads. A writer rewrites the words and releases them.

    python -m forge.placesneeds run    [--game <id>] [--only id,id] [--no-shelf]    every built place (or these)
    python -m forge.placesneeds show   <place> [--game <id>]                        one place's needs, in words
    python -m forge.placesneeds report [--game <id>]                                the totals again

The report (out/places_needs/<game>/REPORT.md and report.json): per place, reused / from the shelf / proposed / left for the
writer, and what a full fill would cost on the world queue against its hours now. Nothing here names a game.
"""
from __future__ import annotations

import argparse
import ast
import json
import logging
import math
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RULES_FILE = Path(__file__).resolve().parent / "places_needs_rules.json"
KINDS_DIR = ROOT / "forge" / "threed" / "blender" / "kinds"
log = logging.getLogger("forge.placesneeds")

FUNCTION_PARAM = {"civic": "hall", "industry": "bay", "military": "yard", "one_of_a_kind": "family", "roadside_service": "template",
                  "house": "plan", "open_land": "use", "underground": "variant", "town_street": "use", "room_and_pillar": "district"}
GENERIC = {"unit", "set", "pack", "kit", "model", "piece", "asset", "high", "low", "poly", "mid", "game", "ready", "free",
           "pbr", "sm", "3d", "version", "lod", "lod0", "fbx", "source", "subd", "variant", "old", "new"}
TOWN_LIMIT = 3                     # a reused model standing in more than this many towns is held for a writer to vary
PROPOSALS = "_b137_proposals_{region}.json"
DEFAULT_SECONDS_PER_MODEL = 420.0  # the world queue's first guess for a prop when it has no history to go by


# ------------------------------------------------------------------------------------------------ files
def _read(p: Path, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _write(p: Path, data) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
    tmp.replace(p)


def _cfg():
    try:
        from . import config
        return config.load()
    except Exception:  # noqa: BLE001
        return {}


def default_game(cfg=None) -> str:
    try:
        from . import config
        return config.default_game(cfg or _cfg())
    except Exception:  # noqa: BLE001
        gs = [p.name for p in (ROOT / "games").iterdir() if p.is_dir() and not p.name.startswith(("_", "."))]
        return gs[0] if gs else ""


def games_dir(cfg) -> Path:
    try:
        from .threed import world
        return world.games_dir(cfg)
    except Exception:  # noqa: BLE001
        return ROOT / "games"


def runs_dir(cfg, game: str) -> Path:
    base = Path((cfg or {}).get("_root") or ROOT)
    try:
        from . import config
        if cfg and cfg.get("paths", {}).get("out"):
            return config.path_of(cfg, "out") / "places_run" / game
    except Exception:  # noqa: BLE001
        pass
    return base / "out" / "places_run" / game


def report_dir(cfg, game: str) -> Path:
    return runs_dir(cfg, game).parent.parent / "places_needs" / game


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(s or "").lower()).strip("_")[:48] or "unnamed"


# ------------------------------------------------------------------------------------------------ rules
def load_rules(path: Path | None = None) -> dict:
    d = _read(path or RULES_FILE, None)
    if not isinstance(d, dict):
        raise SystemExit(f"the needs rules are not readable: {path or RULES_FILE}")
    return d


def script_fixtures(script: str | None) -> dict:
    """A kind script's own FIXTURES = {...} (a literal dict: '<function>' or '*' -> list of slots), read without running
    the script. {} when it declares none."""
    if not script:
        return {}
    p = KINDS_DIR / script
    try:
        tree = ast.parse(p.read_text(encoding="utf-8"))
    except (OSError, SyntaxError):
        return {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "FIXTURES" for t in node.targets):
            try:
                v = ast.literal_eval(node.value)
                return v if isinstance(v, dict) else {}
            except ValueError:
                return {}
    return {}


def function_of(kind: str, params: dict) -> str:
    return str((params or {}).get(FUNCTION_PARAM.get(kind, "")) or "*")


def slots_for(rules: dict, kind: str, function: str, script: str | None = None) -> tuple[list[dict], str]:
    """The fixture slots for a kind and its function, and where they came from."""
    own = script_fixtures(script)
    if own.get(function) or own.get("*"):
        return list(own.get(function) or own.get("*")), f"the kind script {script}"
    f = rules.get("functions") or {}
    if f.get(f"{kind}:{function}"):
        return list(f[f"{kind}:{function}"]), f"rules {kind}:{function}"
    if f.get(f"{kind}:*"):
        return list(f[f"{kind}:*"]), f"rules {kind}:* (no slots of its own for {function!r})"
    return [], "no slots for this kind"


def class_of_room(rules: dict, kind: str, function: str, room: dict) -> str:
    name = str(room.get("name") or "").lower()
    stem = re.sub(rf"^{re.escape(function.replace('_', ' '))}\s+|^{re.escape(function)}\s+", "", name)
    for pat, cls in rules.get("room_classes") or []:
        if re.search(pat, stem) or re.search(pat, name):
            return cls
    fc = (rules.get("function_classes") or {}).get(kind) or {}
    if room.get("kind") == "hall" and kind in (rules.get("hall_classes") or {}) and function not in fc:
        return rules["hall_classes"][kind]
    return fc.get(function) or fc.get("*") or "interior_civic"


def _rect_m2(r: dict) -> float:
    x0, y0, x1, y1 = (r.get("rect") or [0, 0, 0, 0])[:4]
    return max(0.0, (x1 - x0) * (y1 - y0))


def union_m2(rooms: list[dict], cell: float = 1.0) -> float:
    """The floor the rooms cover together: halls that cross (a pillar grid's rows and lines) are counted once."""
    rs = [r.get("rect") for r in rooms if r.get("rect") and _rect_m2(r) > 0]
    if not rs:
        return 0.0
    if len(rs) == 1:
        return _rect_m2(rooms[0]) if rooms[0].get("rect") else 0.0
    x0, y0 = min(r[0] for r in rs), min(r[1] for r in rs)
    x1, y1 = max(r[2] for r in rs), max(r[3] for r in rs)
    nx, ny = int(math.ceil((x1 - x0) / cell)), int(math.ceil((y1 - y0) / cell))
    if nx * ny > 4_000_000:                     # too big to grid: the plain sum (says so by being larger)
        return sum(_rect_m2({"rect": r}) for r in rs)
    import numpy as np
    g = np.zeros((ny, nx), dtype=bool)
    for a, b, c, d in (r[:4] for r in rs):
        g[int((b - y0) / cell):int(math.ceil((d - y0) / cell)), int((a - x0) / cell):int(math.ceil((c - x0) / cell))] = True
    return float(g.sum()) * cell * cell


def _long_side(r: dict) -> float:
    x0, y0, x1, y1 = (r.get("rect") or [0, 0, 0, 0])[:4]
    return max(abs(x1 - x0), abs(y1 - y0))


# ------------------------------------------------------------------------------------------------ section 1: fixtures
def fixtures(rules: dict, kind: str, function: str, stage: dict, script: str | None = None) -> tuple[list[dict], str]:
    slots, source = slots_for(rules, kind, function, script)
    rooms = stage.get("rooms") or []
    marks = stage.get("marks") or []
    out = []
    for s in slots:
        per = str(s.get("per") or "place")
        n = float(s.get("n") or 1)
        w, d, h = (list(s.get("size") or [1, 1, 1]) + [1, 1, 1])[:3]
        rule, _, pat = per.partition(":")
        hit_rooms, count, why = [], 0, ""
        if rule == "place":
            count = math.ceil(n)
            why = "one set for the place"
        elif rule in ("room", "room_m2"):
            hit_rooms = [r for r in rooms if re.search(pat, str(r.get("name") or ""), re.I)]
            if rule == "room":
                count = math.ceil(n * len(hit_rooms))
                why = f"{n:g} a room × {len(hit_rooms)} room(s)"
            else:
                area = union_m2(hit_rooms)
                count = math.ceil(n * area / 100.0) if area > 0 else 0
                why = f"{n:g} per 100 m² × {area:.0f} m²"
        elif rule == "mark":
            hits = [m for m in marks if re.search(pat, str(m.get("what") or ""), re.I)]
            count = math.ceil(n * sum(int(m.get("count") or 1) for m in hits))
            why = f"{n:g} a mark × {len(hits)} mark(s)"
        elif rule == "door":
            count = math.ceil(n * len(stage.get("doors") or []))
            why = f"{n:g} a door"
        if count <= 0:
            continue
        fit_note = None
        if s.get("fit") == "under_ceiling" and hit_rooms:
            room_h = min(float(r.get("h") or 99) for r in hit_rooms)
            if h > room_h - 0.3:
                fit_note = f"height capped at the lowest room's {room_h:.2f} m less 0.3 m (was {h:g} m)"
                h = round(max(0.3, room_h - 0.3), 2)
        if s.get("fit") == "wall_run" and hit_rooms:
            w = round(max(0.6, min(_long_side(r) for r in hit_rooms) - 2.0), 2)
            fit_note = "width is the shortest matching room's long side less 2 m"
        row = {"slot": s["slot"], "what": s["what"], "count": count, "size_m": {"width": w, "depth": d, "height": h},
               "per": per, "why": why, "rooms": sorted({r.get("name") for r in hit_rooms})[:12]}
        if fit_note:
            row["fit"] = fit_note
        for k in ("route", "hero", "match"):
            if s.get(k):
                row[k] = s[k]
        out.append(row)
    return out, source


# ------------------------------------------------------------------------------------------------ section 2: dressing
def eras_of(reg: dict) -> list[str]:
    es = [str(e).lower() for e in (reg or {}).get("eras") or [] if str(e).strip()]
    return es or ["peace"]


def dressing(rules: dict, kind: str, function: str, stage: dict, eras: list[str]) -> dict:
    """{"areas": [{class, m2, rooms}], "families": [...], "placements": {era: n}}."""
    classes = rules.get("classes") or {}
    by_class: dict[str, dict] = {}
    rooms = stage.get("rooms") or []
    groups: dict[str, list] = {}
    for r in rooms:
        if _rect_m2(r) > 0:
            groups.setdefault(class_of_room(rules, kind, function, r), []).append(r)
    for c, rs in groups.items():
        by_class[c] = {"class": c, "m2": union_m2(rs), "rooms": len(rs)}
    room_m2 = union_m2([r for rs in groups.values() for r in rs])
    od = rules.get("outdoor") or {}
    oc = (od.get("class_by_kind") or {}).get(kind, "open_lot")
    if oc is None and not rooms:              # open ground, a cave walk: the walkable ground is the place
        oc = ((rules.get("function_classes") or {}).get(kind) or {}).get(function) or \
             ((rules.get("function_classes") or {}).get(kind) or {}).get("*") or "open_lot"
    outside = max(0.0, float(stage.get("walkable_m2") or 0) - room_m2)
    if oc and outside > 1:
        cap = float((od.get("cap_by_class") or {}).get(oc) or od.get("cap_m2") or 4000)
        b = by_class.setdefault(oc, {"class": oc, "m2": 0.0, "rooms": 0})
        b["m2"] += min(outside, cap)
        if outside > cap:
            b["capped_from_m2"] = round(outside)
    era_rules = rules.get("eras") or {}
    fams, totals = [], {e: 0 for e in eras}
    for c, b in by_class.items():
        cr = classes.get(c) or {}
        dens = float(cr.get("per_100m2") or 10)
        for e in eras:
            er = era_rules.get(e) or {"times": 1.0, "families": []}
            base = dens * b["m2"] / 100.0 * float(er.get("times") or 1.0)
            for f in list(cr.get("families") or []) + list(er.get("families") or []):
                n = math.ceil(base * float(f.get("share") or 0))
                if n <= 0:
                    continue
                key = f["family"]
                row = next((x for x in fams if x["family"] == key and x["class"] == c), None)
                if row is None:
                    row = {"family": key, "what": f["what"], "class": c, "m2": round(b["m2"], 1),
                           "size_m": dict(zip(("width", "depth", "height"), f.get("size") or [0.5, 0.5, 0.5])),
                           "wall": bool(f.get("wall")), "placements": {}}
                    fams.append(row)
                row["placements"][e] = row["placements"].get(e, 0) + n
                totals[e] += n
    areas = [{"class": b["class"], "m2": round(b["m2"], 1), "rooms": b["rooms"],
              **({"capped_from_m2": b["capped_from_m2"]} if b.get("capped_from_m2") else {}),
              "per_100m2": (classes.get(b["class"]) or {}).get("per_100m2")} for b in by_class.values()]
    return {"areas": sorted(areas, key=lambda a: -a["m2"]), "families": fams, "placements": totals}


# ------------------------------------------------------------------------------------------------ find first
def _noun(text: str) -> str:
    from .threed import shelf_match
    ws = [w for w in re.findall(r"[a-z0-9]+", str(text or "").lower()) if w not in shelf_match.STOP]
    return shelf_match._plural_root(ws[-1]) if ws else ""


def _items(what: str) -> list[str]:
    """A dressing family's items: the list in its brackets, else the words themselves."""
    m = re.search(r"\(([^)]*)\)", what or "")
    parts = re.split(r",| and | or ", m.group(1) if m else (what or ""))
    return [re.sub(r"^\s*(a|an|the|some)\s+", "", p.strip()) for p in parts if p.strip()]


class Finder:
    """What is already delivered and what is on the shelf, indexed once for a run."""

    def __init__(self, cfg, game: str, shelf: bool = True, log_=print):
        from .threed import shelf_match
        self.sm = shelf_match
        self.cfg, self.game, self.log = cfg, game, log_
        self.delivered = self._delivered()
        self.shelf = self._shelf() if shelf else []
        self.towns: dict[str, set] = {}               # model key -> towns it would stand in

    def _delivered(self) -> list[dict]:
        from .threed import world
        appr = _read(games_dir(self.cfg) / self.game / "threed" / "approved.json", {}) or {}
        try:
            entries = {e["id"]: e for e in world.load(self.cfg, self.game)[0]}
        except Exception as ex:  # noqa: BLE001
            self.log(f"  the world list was not read ({ex}); delivered models are matched by name only")
            entries = {}
        out = []
        for k, a in appr.items():
            kind, _, eid = k.partition("/")
            if kind not in ("prop", "building") or not a.get("delivered"):
                continue
            e = entries.get(eid) or {"id": eid, "words": eid.replace("_", " "), "real_size_m": {}}
            head = self.sm.entry_words(e)
            out.append({"key": f"delivered/{eid}", "id": eid, "name": eid.replace("_", " "), "kind": kind, "size": e.get("real_size_m") or {},
                        "_words": {"id": head["id"] | head["head"], "tags": head["rest"]}, "dest": a.get("dest")})
        self.log(f"  delivered models to reuse: {len(out)}")
        return out

    def _shelf(self) -> list[dict]:
        from . import library
        from .threed import shelf_local
        sources = tuple(dict.fromkeys(list(self.sm.DEFAULT_SOURCES) + list(shelf_local.SOURCES)))
        try:
            ms = self.sm.shelf_models(self.cfg, sources=sources)
        except Exception as ex:  # noqa: BLE001
            self.log(f"  the shelf was not read ({ex})")
            return []
        cache_p = report_dir(self.cfg, self.game) / "_shelf_sizes.json"
        cache = _read(cache_p, {}) or {}
        out, refused, read = [], 0, 0
        for m in ms:
            ok, _ = library.licence_ok(str(m.get("licence") or ""))
            if not ok:
                refused += 1
                continue
            size = m.get("size_m")
            if not size:
                if m["key"] in cache:
                    size = cache[m["key"]]
                else:
                    try:
                        lo, hi = self.sm.bounds(m["model_file"])
                        ext = [round(float(x), 3) for x in (hi - lo)]
                        size = {"width": ext[0], "depth": ext[2] if len(ext) > 2 else ext[1], "height": ext[1]}
                        read += 1
                    except Exception:  # noqa: BLE001 — a model that cannot be read is not offered
                        size = None
                    cache[m["key"]] = size
                    if read and read % 60 == 0:
                        _write(cache_p, cache)             # kept as it goes: a long first read is never lost
            if not size:
                continue
            mw = self.sm.model_words(m)
            out.append({"key": m["key"], "id": m["id"], "kind": "prop", "size": size, "_words": mw,
                        "licence": m.get("licence"), "source": m.get("source"), "name": m.get("name")})
        if read:
            _write(cache_p, cache)
        self.log(f"  shelf models a sold game may use: {len(out)} ({refused} left out for their licence)")
        return out

    def _fits(self, want: dict | None, have: dict, span: float) -> bool:
        if not want:
            return True
        a = max([float(v) for v in want.values() if v] or [0])
        b = max([float(v) for v in (have or {}).values() if v] or [0])
        if a <= 0 or b <= 0:
            return b > 0 or a <= 0
        return 1 / span <= a / b <= span

    def head_of(self, m: dict) -> str:
        """The noun a model is: the last word of its name (before any bracket), else of its id."""
        if "_head" not in m:
            name = re.sub(r"\(.*", "", str(m.get("name") or "")).strip()
            ws = [w for w in self.sm.words_of(name or str(m.get("id") or "").replace("_", " "))
                  if not w.isdigit() and w not in GENERIC]
            m["_head"] = self.sm._plural_root(ws[-1]) if ws else ""
        return m["_head"]

    def find(self, words: str, noun: str, size: dict | None, pool: list[dict], top: int, span: float,
             must: list[str] | None = None) -> list[dict]:
        pe = {"id": noun or "thing", "words": words, "kind": "prop"}
        ew = self.sm.entry_words(pe)
        root = self.sm._plural_root(noun) if noun else ""
        need = [self.sm._plural_root(w) for w in (must or []) if w and w not in self.sm.STOP]
        rows = []
        for m in pool:
            mw = m["_words"]
            idw = {self.sm._plural_root(w) for w in mw["id"]} | set(mw["id"])
            # the model IS the noun ("a stool" is never a seat row), or its own name carries every word asked for
            if root:
                head_ok = self.head_of(m) == root
                if len(need) <= 1 and not head_ok:
                    continue
                if len(need) > 1 and not (all(w in idw for w in need) or (head_ok and sum(w in idw for w in need) >= 2)):
                    continue
            sc, hits = self.sm.word_score(ew, mw)
            if sc < 4.0 or not self._fits(size, m["size"], span):
                continue
            rows.append((sc, m))
        rows.sort(key=lambda r: -r[0])
        best = rows[0][0] if rows else 0
        return [m for sc, m in rows[:top] if sc >= 0.75 * best]


def find_need(finder: Finder | None, words: str, noun: str, size: dict | None, want: int, span: float,
              must: list[str] | None = None) -> dict:
    """{"route": delivered|shelf|propose, "models": [...]} for one need."""
    if finder is None:
        return {"route": "propose", "models": []}
    got = finder.find(words, noun, size, finder.delivered, want, span, must)
    if got:
        return {"route": "delivered", "models": [{"key": m["key"], "id": m["id"]} for m in got]}
    got = finder.find(words, noun, size, finder.shelf, want, span, must)
    if got:
        return {"route": "shelf", "models": [{"key": m["key"], "id": m["id"], "licence": m.get("licence"),
                                             "source": m.get("source")} for m in got]}
    return {"route": "propose", "models": []}


# ------------------------------------------------------------------------------------------------ one place
def place_region(reg: dict, spec: dict) -> str:
    rp = str(reg.get("real_place") or "").strip()
    if rp:
        return slug(rp.split(",")[-1])
    return slug(str(spec.get("id") or reg.get("id") or "").split("_")[0])


def place_town(reg: dict, spec: dict) -> str:
    p = spec.get("params") or {}
    if p.get("town"):
        return slug(p["town"])
    rp = str(reg.get("real_place") or "").strip()
    if rp:
        return slug(rp.split(",")[-2] if rp.count(",") >= 1 else rp)
    return slug(str(spec.get("id") or "").split("_")[0])


def needs_for(rules: dict, spec: dict, stage: dict, reg: dict, finder: Finder | None) -> dict:
    kind, params = spec.get("kind"), spec.get("params") or {}
    function = function_of(kind, params)
    eras = eras_of(reg)
    fx, source = fixtures(rules, kind, function, stage, spec.get("script"))
    dr = dressing(rules, kind, function, stage, eras)
    span = float(rules.get("size_span") or 1.6)
    var = rules.get("variants") or {}
    town = place_town(reg, spec)
    counts = {"reused": 0, "shelf": 0, "proposed": 0, "for_writer": 0}
    for row in fx:
        if row.get("hero"):
            row["route"] = "for_writer"
            row["find"] = {"route": "for_writer", "why": "one of a kind: a writer says what it is"}
            counts["for_writer"] += row["count"]
            continue
        if row.get("route") in ("flat", "lettered", "glass", "rule"):
            row["note"] = f"built by rule ({row['route']}): never the card"
        f = find_need(finder, row["what"], row.get("match") or row["slot"].split("_")[-1], row["size_m"],
                      int(var.get("fixture") or 3), span, must=row["slot"].split("_"))
        row["find"] = f
        counts[{"delivered": "reused", "shelf": "shelf", "propose": "proposed"}[f["route"]]] += row["count"]
    for fam in dr["families"]:
        n = max(fam["placements"].values() or [0])
        want = int(var.get("dressing") or 5)
        found, notes = [], []
        for it in _items(fam["what"]):
            if len(found) >= want:
                break
            f = find_need(finder, it, _noun(it), fam["size_m"], 1, float(rules.get("dressing_size_span") or 3.0),
                          must=re.findall(r"[a-z0-9]+", it.lower()))
            if f["models"]:
                found.append({"item": it, "route": f["route"], **f["models"][0]})
            else:
                notes.append(it)
        fam["find"] = {"found": found, "not_found": notes, "variants_wanted": want,
                       "route": ("delivered" if any(x["route"] == "delivered" for x in found) else
                                 "shelf" if found else "propose")}
        share = len(found) / want
        covered = int(round(n * min(1.0, share)))
        dl = sum(1 for x in found if x["route"] == "delivered")
        counts["reused"] += int(round(covered * dl / max(1, len(found)))) if found else 0
        counts["shelf"] += covered - (int(round(covered * dl / max(1, len(found)))) if found else 0)
        counts["proposed"] += n - covered
    if finder is not None:
        for row in fx:
            for m in (row.get("find") or {}).get("models") or []:
                finder.towns.setdefault(m["key"], set()).add(town)
        for fam in dr["families"]:
            for m in fam["find"]["found"]:
                finder.towns.setdefault(m["key"], set()).add(town)
    return {"_about": "What this place needs to stop being a greybox (forge/placesneeds.py, BUILD 137). Section 1 asks for "
                      "fixtures with their sizes; section 2 dresses by floor area and era; section 3 is for a writer. Nothing "
                      "here is queued: new things are proposals in the game's wanted_3d/_b137_proposals_<region>.json.",
            "place": spec.get("id"), "name": spec.get("name"), "kind": kind, "function": function, "eras": eras,
            "region": place_region(reg, spec), "town": town, "made": datetime.now().isoformat(timespec="seconds"),
            "walkable_m2": stage.get("walkable_m2"), "state_of_the_stage": stage.get("state"),
            "fixtures": {"source": source, "slots": fx},
            "dressing": dr,
            "this_place_and_no_other": {"register_sentence": reg.get("name") or spec.get("name"),
                                         "real_place": reg.get("real_place") or "", "eras": reg.get("eras") or [],
                                         "from": reg.get("source") or "", "marks": [m.get("what") for m in stage.get("marks") or []],
                                         "things": [], "for": "a writer: what makes it this place and no other (left empty)"},
            "counts": counts}


# ------------------------------------------------------------------------------------------------ proposals
def _tier(size: dict) -> str:
    m = max([float(v) for v in size.values() if v] or [0.5])
    return "small_prop" if m <= 1.2 else "large_prop"


def proposal_words(what: str, size: dict) -> str:
    dims = " × ".join(f"{float(size[k]):g}" for k in ("width", "depth", "height") if size.get(k))
    return (f"Fantastic realism, hyperrealistic. {what[0].upper() + what[1:]}, about {dims} m (width × depth × height), "
            "standing alone on a plain light background, the whole thing in frame.")


def collect_proposals(needs: list[dict], rules: dict) -> dict:
    """{region: [entry, ...]} — one entry a fixture slot a region, one a dressing family a region; never a hero."""
    var = rules.get("variants") or {}
    out: dict[str, dict] = {}
    for nd in needs:
        reg = nd["region"]
        bucket = out.setdefault(reg, {})
        for row in nd["fixtures"]["slots"]:
            if row.get("hero") or (row.get("find") or {}).get("route") != "propose":
                continue
            eid = f"b137_{reg}_{row['slot']}"[:64]
            e = bucket.get(eid)
            if e is None:
                e = {"id": eid, "kind": "prop", "tier": _tier(row["size_m"]), "words": proposal_words(row["what"], row["size_m"]),
                     "real_size_m": dict(row["size_m"]), "first": {"where": nd["name"]},
                     "_b137": {"draft": True, "what": row["what"], "variants_wanted": min(int(var.get("fixture") or 3), row["count"]),
                               "placements": 0, "places": []}}
                if row.get("route") in ("flat", "lettered", "glass"):
                    e["route"] = row["route"]
                bucket[eid] = e
            e["_b137"]["placements"] += row["count"]
            e["_b137"]["variants_wanted"] = min(int(var.get("fixture") or 3), max(e["_b137"]["variants_wanted"], row["count"]))
            if nd["place"] not in e["_b137"]["places"]:
                e["_b137"]["places"].append(nd["place"])
        for fam in nd["dressing"]["families"]:
            f = fam.get("find") or {}
            want = int(f.get("variants_wanted") or var.get("dressing") or 5)
            short = want - len(f.get("found") or [])
            if short < (want + 1) // 2:            # most of the family is found: it is filled from what we have
                continue
            eid = f"b137_{reg}_{fam['family']}"[:64]
            e = bucket.get(eid)
            n = max(fam["placements"].values() or [0])
            if e is None:
                e = {"id": eid, "kind": "prop", "tier": _tier(fam["size_m"]), "words": proposal_words(fam["what"], fam["size_m"]),
                     "real_size_m": dict(fam["size_m"]), "first": {"where": nd["name"]},
                     "_b137": {"draft": True, "what": fam["what"], "family": True, "variants_wanted": short,
                               "items_not_found": list(f.get("not_found") or []), "placements": 0, "places": []}}
                bucket[eid] = e
            e["_b137"]["placements"] += n
            e["_b137"]["variants_wanted"] = max(e["_b137"]["variants_wanted"], short)
            if nd["place"] not in e["_b137"]["places"]:
                e["_b137"]["places"].append(nd["place"])
    return {r: list(b.values()) for r, b in out.items()}


def write_proposals(cfg, game: str, props: dict, log_=print) -> list[str]:
    d = games_dir(cfg) / game / "wanted_3d"
    written = []
    for reg, entries in sorted(props.items()):
        if not entries:
            continue
        p = d / PROPOSALS.format(region=reg)
        _write(p, {"_about": "BUILD 137 proposals: what the places of this region need that nothing delivered and nothing on the "
                             "shelf answers. NOT on the world list (the file starts with '_'), nothing queued. A writer rewrites "
                             "the words (they are drafts), sets how many variants each needs (_b137.variants_wanted) and "
                             "releases them into a list. Made by forge/placesneeds.py; run again to remake it.",
                   "region": reg, "made": datetime.now().isoformat(timespec="seconds"), "entries": entries})
        written.append(p.name)
    log_(f"  proposals written: {len(written)} file(s), {sum(len(v) for v in props.values())} entries")
    return written


# ------------------------------------------------------------------------------------------------ the queue's hours
def seconds_per_model(cfg, game: str) -> tuple[float, str, dict]:
    """(seconds a made prop takes on the world queue, where that came from, the queue's own figures now)."""
    now = {}
    try:
        from .suite import fast_status
        hit = _read(fast_status._cache_file(cfg, game, "status_slow"), {}) or {}
        v = hit.get("value") or {}
        if v.get("to_make"):
            now = {"to_make": v["to_make"], "hours_left": round(float(v.get("seconds") or 0) / 3600, 1), "at": hit.get("at")}
            return float(v["seconds"]) / float(v["to_make"]), f"the world queue's own pace ({hit.get('at')})", now
    except Exception:  # noqa: BLE001
        pass
    try:
        from .threed import world
        return float(world.FIRST_GUESS.get("prop", DEFAULT_SECONDS_PER_MODEL)), "the world queue's first guess for a prop", now
    except Exception:  # noqa: BLE001
        return DEFAULT_SECONDS_PER_MODEL, "a first guess", now


# ------------------------------------------------------------------------------------------------ the run
def built_places(cfg, game: str, only: list[str] | None = None) -> list[tuple[Path, dict, dict]]:
    base = runs_dir(cfg, game)
    out = []
    if not base.is_dir():
        return out
    for d in sorted(p for p in base.iterdir() if p.is_dir() and not p.name.startswith(("_", "."))):
        if only and d.name not in only:
            continue
        spec, stage = _read(d / "spec.json"), _read(d / "stage.json")
        if isinstance(spec, dict) and isinstance(stage, dict):
            out.append((d, spec, stage))
    return out


def register(cfg, game: str) -> dict:
    d = _read(games_dir(cfg) / game / "places" / "register.json", {}) or {}
    return {p["id"]: p for p in d.get("places") or [] if isinstance(p, dict) and p.get("id")}


def run(cfg=None, game: str | None = None, only: list[str] | None = None, shelf: bool = True, write: bool = True,
        log_=print) -> dict:
    cfg = cfg if cfg is not None else _cfg()
    game = game or default_game(cfg)
    rules = load_rules()
    reg = register(cfg, game)
    places = built_places(cfg, game, only)
    log_(f"places.needs: {len(places)} built place(s) of {game}")
    finder = Finder(cfg, game, shelf=shelf, log_=log_)
    needs = []
    for d, spec, stage in places:
        nd = needs_for(rules, spec, stage, reg.get(spec.get("id") or d.name) or {}, finder)
        needs.append(nd)
        if write:
            _write(d / "needs.json", nd)
    held = {k: sorted(v) for k, v in finder.towns.items() if len(v) > TOWN_LIMIT}
    for nd in needs:                               # a reused model in more than three towns: held for a writer to vary
        hs = set()
        for row in nd["fixtures"]["slots"]:
            for m in (row.get("find") or {}).get("models") or []:
                if m["key"] in held:
                    m["held_to_vary"] = True
                    hs.add(m["key"])
        for fam in nd["dressing"]["families"]:
            for m in fam["find"]["found"]:
                if m["key"] in held:
                    m["held_to_vary"] = True
                    hs.add(m["key"])
        nd["counts"]["models_held_to_vary"] = len(hs)
        if write and hs:
            _write(runs_dir(cfg, game) / nd["place"] / "needs.json", nd)
    props = collect_proposals(needs, rules)
    files = write_proposals(cfg, game, props, log_) if write else []
    rep = report(cfg, game, needs, props, held, write=write)
    rep["proposal_files"] = files
    log_(rep["headline"])
    return rep


def report(cfg, game: str, needs: list[dict], props: dict, held: dict, write: bool = True) -> dict:
    spm, basis, now = seconds_per_model(cfg, game)
    tot = {"reused": 0, "shelf": 0, "proposed": 0, "for_writer": 0}
    rows = []
    for nd in needs:
        c = nd["counts"]
        for k in tot:
            tot[k] += c.get(k, 0)
        heroes = sum(1 for r in nd["fixtures"]["slots"] if r.get("hero"))
        rows.append({"place": nd["place"], "name": nd["name"], "region": nd["region"], "kind": nd["kind"],
                     "function": nd["function"], "eras": nd["eras"], "walkable_m2": nd.get("walkable_m2"),
                     "placements": {k: c.get(k, 0) for k in ("reused", "shelf", "proposed", "for_writer")},
                     "dressing_placements": nd["dressing"]["placements"], "held_to_vary": c.get("models_held_to_vary", 0),
                     "for_writer": heroes + 1})
    entries = [e for es in props.values() for e in es]
    models = sum(int(e["_b137"]["variants_wanted"]) for e in entries)
    hours = models * spm / 3600.0
    headline = (f"places.needs: {len(needs)} places — placements: {tot['reused']} reused, {tot['shelf']} from the shelf, "
                f"{tot['proposed']} waiting on proposals, {tot['for_writer']} one-of-a-kind for a writer; "
                f"{len(entries)} proposals asking for {models} new models ≈ {hours:.1f} h on the world queue "
                f"({spm:.0f} s a model, {basis})"
                + (f"; the queue has {now['hours_left']} h ahead of it now" if now.get("hours_left") is not None else ""))
    rep = {"made": datetime.now().isoformat(timespec="seconds"), "game": game, "places": len(needs), "placements": tot,
           "proposals": len(entries), "new_models": models, "hours": round(hours, 1), "seconds_per_model": round(spm),
           "basis": basis, "queue_now": now, "held_to_vary": held, "rows": rows, "headline": headline,
           "by_region": {r: {"entries": len(es), "models": sum(int(e["_b137"]["variants_wanted"]) for e in es)}
                         for r, es in sorted(props.items())}}
    if write:
        out = report_dir(cfg, game)
        _write(out / "report.json", rep)
        (out / "REPORT.md").write_text(report_md(rep), encoding="utf-8", newline="\n")
    return rep


def report_md(rep: dict) -> str:
    t = rep["placements"]
    lines = [f"# What each place needs — {rep['places']} places ({rep['made'][:16]})", "",
             "Every built place's needs.json says what it lacks to stop being a greybox: fixtures with their sizes, dressing "
             "by floor area and era, and an empty section for what makes it this place. Find first: delivered models, then "
             "the shelf (licence allows a sold game), then a proposal. **Nothing is queued.**", "",
             f"- Placements: **{t['reused']}** reused · **{t['shelf']}** from the shelf · **{t['proposed']}** waiting on a "
             f"proposal · **{t['for_writer']}** one of a kind, for a writer",
             f"- Proposals: **{rep['proposals']}** entries asking for **{rep['new_models']}** new models",
             f"- A full fill costs about **{rep['hours']} hours** on the world queue ({rep['seconds_per_model']} s a model, "
             f"{rep['basis']})" + (f"; the queue has {rep['queue_now'].get('hours_left')} h ahead of it now." if rep.get("queue_now") else "."),
             f"- Models that would stand in more than {TOWN_LIMIT} towns, held for a writer to vary: {len(rep['held_to_vary'])}", "",
             "## By region", "", "| region | proposals | new models |", "|---|---:|---:|"]
    for r, v in rep["by_region"].items():
        lines.append(f"| {r} | {v['entries']} | {v['models']} |")
    lines += ["", "## By place", "", "| place | kind · function | m² | reused | shelf | proposed | writer | held to vary |",
              "|---|---|---:|---:|---:|---:|---:|---:|"]
    for r in sorted(rep["rows"], key=lambda r: (r["region"], r["place"])):
        p = r["placements"]
        lines.append(f"| {r['place']} | {r['kind']} · {r['function']} | {float(r['walkable_m2'] or 0):.0f} | {p['reused']} | "
                     f"{p['shelf']} | {p['proposed']} | {r['for_writer']} | {r['held_to_vary']} |")
    if rep["held_to_vary"]:
        lines += ["", "## Held to vary (would stand in more than three towns)", ""]
        for k, towns in sorted(rep["held_to_vary"].items()):
            lines.append(f"- `{k}` — {len(towns)} towns")
    return "\n".join(lines) + "\n"


def show(cfg, game: str, place: str) -> str:
    nd = _read(runs_dir(cfg, game) / place / "needs.json")
    if not nd:
        return f"{place}: no needs.json yet (run: python -m forge.placesneeds run --only {place})"
    out = [f"{nd['name']} ({nd['kind']} · {nd['function']}, {nd['eras']}, {float(nd.get('walkable_m2') or 0):.0f} m²)", "", "Fixtures:"]
    for r in nd["fixtures"]["slots"]:
        s = r["size_m"]
        out.append(f"  {r['count']:>4} × {r['what']} — {s['width']:g}×{s['depth']:g}×{s['height']:g} m — "
                   f"{(r.get('find') or {}).get('route')}" + (f" ({r['fit']})" if r.get("fit") else ""))
    out.append("Dressing:")
    for f in nd["dressing"]["families"]:
        out.append(f"  {max(f['placements'].values())} × {f['family']} [{f['class']}, {f['m2']:.0f} m²] — found "
                   f"{len(f['find']['found'])} of {f['find']['variants_wanted']}")
    out.append(f"This place and no other: {nd['this_place_and_no_other']['register_sentence']} — left for a writer.")
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m forge.placesneeds")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--game")
    r.add_argument("--only")
    r.add_argument("--no-shelf", action="store_true")
    s = sub.add_parser("show")
    s.add_argument("place")
    s.add_argument("--game")
    p = sub.add_parser("report")
    p.add_argument("--game")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    cfg = _cfg()
    game = a.game or default_game(cfg)
    if a.cmd == "run":
        only = [x.strip() for x in (a.only or "").split(",") if x.strip()] or None
        run(cfg, game, only=only, shelf=not a.no_shelf)
    elif a.cmd == "show":
        print(show(cfg, game, a.place))
    else:
        rep = _read(report_dir(cfg, game) / "report.json")
        print(rep["headline"] if rep else "no report yet: run first")
    return 0


if __name__ == "__main__":
    sys.exit(main())
