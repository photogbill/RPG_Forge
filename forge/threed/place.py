"""Places (BUILD 34): a place plan becomes a stage the game walks. Game-neutral: nothing here names a game.

A place plan (`<id>.place.json`) is the stage proof's scene plan grown up. Units are metres; x runs east and y south (the
floor plans' own axes); up is z.

    id, name, size [w, d]
    road        {"type": "dirt" | "gravel" | "street"}   dirt raises a puff of dust at the feet; the others do not
    ground      [{mat, rect [x, y, w, d] | ellipse [cx, cy, rx, ry] | poly [[x, y], ...], walk}]
    solids      [...]   plan-built: modelled whole by the compiler (forge/threed/blender/build_stage.py) — walls,
                        chimneys, furniture, fences — in the proof's format (rect or circle, h, z, mat, face); a round
                        hall's curved bands are an `arc` [cx, cy, r_in, r_out, a0, a1] and its rows of seats `seats`
                        (BUILD 44); a wall at any angle is a `poly` [[x, y], ...] with `h` or a sloped `tops` (BUILD 123);
                        (BUILD 44); a solid may stand below the ground (negative z) where the place sets `base_z`
    things      [{id, kind building|prop|vehicle|tree|panel|body, at [x, y], z, turn, footprint [x, y, w, d],
                  size_m {height|width|depth}, tier, words, species, seed, enter plan-built|shell|closed, listed_in,
                  door [x, y], closed_line, first {where, order}}]
                        generated things: each goes on the game's world list and stands in the stage as a labelled grey
                        box of its real size until its model is delivered
    lighting    {ambient, zones, lights [{id, at, z, colour, power, radius}]}   the plan's lamps are real lights
    anchors     {name: [x, y]}                                                   spawns, doors, where a cue stands
    floors      [{rect | arc | poly, z}]   where the floor is not at 0 (a stage, a pit, a tier): the game stands people
                                           and things there (BUILD 44); `base_z` is the lowest of them
    stage_model "res://…/<x>.stage.glb"   a stage model built before (a place's bones): copied whole instead of
                                           modelling the solids, which stay in the plan for walls and footing (BUILD 143)

Compiling a place (`compile_place`):
    (a) `<id>.stage.glb` — the ground's kerbs and the plan-built solids, modelled (Blender, no graphics card);
    (b) `games/<game>/wanted_3d/<id>.json` — every generated thing the place needs, in story order, with its tier and
        real size; a thing whose look nobody has written is held, with "needs_words" (the build guesses no looks);
    (c) `<id>.things.json` — what stands where: the model's world-list id, where, which way, its real size and the grey
        box's size until it is made.
`from_town()` writes a town's floor-plan layout (BUILD 29) out as a place plan.
"""
from __future__ import annotations

import json
import logging
import math
from pathlib import Path

log = logging.getLogger("forge.threed")

ROAD_TYPES = ("dirt", "gravel", "street")
ROAD_MATS = {"dirt": "dirt_road", "gravel": "gravel", "street": "asphalt"}
DUST = {"dirt": True, "gravel": False, "street": False}
THING_KINDS = ("building", "prop", "vehicle", "tree", "panel", "body")
ENTER = ("plan-built", "shell", "closed")
BOX_HEIGHT = {"building": 6.0, "prop": 1.0, "vehicle": 1.8, "tree": 9.0, "panel": 1.8, "body": 1.72}
WORLD_KIND = {"building": "building", "prop": "prop", "vehicle": "prop", "tree": "tree", "panel": "panel", "body": "body"}
WORLD_TIER = {"building": "large_prop", "vehicle": "large_prop", "tree": "large_prop", "panel": "large_prop",
              "prop": "small_prop", "body": "named"}


class PlaceError(ValueError):
    pass


# ------------------------------------------------------------------------------------------------ reading and checking
def load(path) -> dict:
    p = Path(path)
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise PlaceError(f"{p.name} can't be read: {e}") from e
    return d


def check(place: dict) -> list[str]:
    """What is wrong with a place plan, in words (empty = nothing)."""
    out = []
    if not place.get("id"):
        out.append("the place has no id")
    size = place.get("size") or []
    if len(size) != 2 or min(float(v) for v in size) <= 0:
        out.append("the place's size must be [width, depth] in metres")
    road = (place.get("road") or {}).get("type")
    if road and road not in ROAD_TYPES:
        out.append(f"road type must be one of {', '.join(ROAD_TYPES)} (not {road!r})")
    seen = set()
    for t in place.get("things") or []:
        tid = t.get("id")
        if not tid:
            out.append("a thing has no id")
            continue
        if tid in seen:
            out.append(f"{tid} is in the place twice")
        seen.add(tid)
        if t.get("kind") not in THING_KINDS:
            out.append(f"{tid}: kind must be one of {', '.join(THING_KINDS)}")
        if not (t.get("at") or t.get("footprint")):
            out.append(f"{tid}: where does it stand? (at or footprint)")
        if t.get("enter") and t["enter"] not in ENTER:
            out.append(f"{tid}: enter must be one of {', '.join(ENTER)}")
        if t.get("kind") == "building" and t.get("enter", "closed") == "closed" and t.get("door") and not t.get("closed_line"):
            out.append(f"{tid}: a door that doesn't open says why, in the town's own words (closed_line)")
    for s in place.get("solids") or []:
        if not s.get("mat") or not (s.get("rect") or s.get("circle") or s.get("cyl") or s.get("roof") or s.get("arc") or s.get("poly")):
            out.append(f"solid {s.get('id', '?')}: a solid needs a material and a rect, a circle (or the proof's cyl), an arc, a poly or a roof")
        if s.get("poly") is not None:                                    # BUILD 123: a prism over any polygon
            pts = s["poly"]
            ok = isinstance(pts, list) and len(pts) >= 3 and all(isinstance(q, (list, tuple)) and len(q) >= 2 for q in pts)
            if not ok:
                out.append(f"solid {s.get('id', '?')}: a poly is three or more corners [[x, y], ...]")
            elif s.get("tops") is not None and (not isinstance(s["tops"], list) or len(s["tops"]) != len(pts)):
                out.append(f"solid {s.get('id', '?')}: tops gives one height per corner of its poly ({len(pts)})")
            elif s.get("tops") is None and float(s.get("h", 0.0)) <= 0.0:
                out.append(f"solid {s.get('id', '?')}: a poly needs a height (h) or its tops")
        if s.get("arc") and (len(s["arc"]) < 6 or float(s["arc"][3]) < float(s["arc"][2]) or float(s["arc"][5]) <= float(s["arc"][4])):
            out.append(f"solid {s.get('id', '?')}: an arc is [cx, cy, r_in, r_out, a0, a1] with r_out ≥ r_in and a1 > a0")
        if s.get("show") and s.get("show") not in ("outside", "inside"):
            out.append(f"solid {s.get('id', '?')}: show is outside or inside (not {s.get('show')!r})")
        if s.get("show") and not s.get("building"):
            out.append(f"solid {s.get('id', '?')}: a solid shown only from {s.get('show')} names its building")
        if s.get("roof") and not (s["roof"].get("rect") and len(s["roof"]["rect"]) == 4):
            out.append(f"solid {s.get('id', '?')}: a roof needs its rect [x, y, w, d]")
    built = {t.get("id") for t in place.get("things") or [] if t.get("enter") == "plan-built"}
    for s in place.get("solids") or []:
        if s.get("building") and s["building"] not in built:
            out.append(f"solid {s.get('id', '?')}: building {s['building']!r} is not a plan-built thing of this place")
    return out


# ------------------------------------------------------------------------------------------------ the things
def _box(t: dict) -> list[float]:
    """The grey box's size (w, d, h in metres) until the model is delivered: from the footprint, else the real size."""
    s = t.get("size_m") or {}
    fp = t.get("footprint")
    if fp:
        w, d = float(fp[2]), float(fp[3])
    else:
        w = float(s.get("width") or s.get("depth") or (s.get("height") or 1.0) * 0.6)
        d = float(s.get("depth") or w)
    h = float(s.get("height") or BOX_HEIGHT.get(t.get("kind"), 1.0))
    return [round(w, 3), round(d, 3), round(h, 3)]


def _at(t: dict) -> list[float]:
    if t.get("at"):
        return [float(t["at"][0]), float(t["at"][1])]
    fp = t["footprint"]
    return [float(fp[0]) + float(fp[2]) / 2, float(fp[1]) + float(fp[3]) / 2]


def _turn(t: dict) -> float:
    """Degrees about the upright: a model's front faces south (toward +y) at 0; a door facing a street sets it."""
    if t.get("turn") is not None:
        return float(t["turn"])
    if t.get("door") and t.get("front"):
        dx, dy = t["front"][0] - t["door"][0], t["front"][1] - t["door"][1]
        return float((math.degrees(math.atan2(-dx, dy))) % 360)
    return 0.0


def world_id(place: dict, t: dict) -> str:
    """The model's id on the world list: its own `model` when it shares one (the court's houses can share a shell),
    else the place's id and the thing's."""
    return str(t.get("model") or f"{place['id']}_{t['id']}")


def wanted_entries(place: dict, start_order: float = 0.0) -> list[dict]:
    """Every generated thing the place needs, as world-list entries, in the order the place gives them. Plan-built things
    are not on it: the compiler models them. A thing with no words is held and says so (no look is guessed)."""
    out, seen = [], set()
    where = place.get("name") or place["id"]
    for k, t in enumerate(place.get("things") or []):
        if t.get("enter") == "plan-built" or t.get("plan_built"):
            continue
        if t.get("listed_in"):              # BUILD 44: its model is already on another world list (a set of its own)
            continue
        wid = world_id(place, t)
        if wid in seen:
            continue
        seen.add(wid)
        kind = WORLD_KIND[t["kind"]]
        e = {"id": wid, "kind": kind, "tier": t.get("tier") or WORLD_TIER[t["kind"]],
             "first": {"where": f"{where}" + (f": {t['first']['where']}" if (t.get("first") or {}).get("where") else ""),
                       "order": float((t.get("first") or {}).get("order", start_order + k / 100.0))},
             "from_place": place["id"]}
        size = dict(t.get("size_m") or {})
        if not size:
            w, d, h = _box(t)
            size = {"height": h} if kind in ("building", "tree") else {"width": max(w, d)}
        e["real_size_m"] = size
        if kind == "tree":
            e["species"] = t.get("species") or "broadleaf"
            e["seed"] = int(t.get("seed") or 11)
        elif kind == "panel":
            e["panel"] = dict(t.get("panel") or {})
        else:
            words = str(t.get("words") or "").strip()
            if words:
                e["words"] = words
            else:
                e.update(words="", hold=True, needs_words=f"the place plan doesn't say what {t.get('label') or t['id']} "
                                                        "looks like — ask (no look is guessed)")
        for k2 in ("glow", "flame", "back_words", "back_image", "adopt", "adopt_picture"):
            if t.get(k2):
                e[k2] = t[k2]
        out.append(e)
    return out


def with_height_fits(place: dict, place_path) -> dict:
    """BUILD 135 Part 1 (refit): a plan's own thing is fitted on the stage by its height, not its ground box, when its
    model's world entry gives its real size as a height (the rule BUILD 100 gave the dresser's things), or when the plan
    gives it a height and no ground size (the compiler's box is then a guess: 0.6 × the height, square). Scaled evenly to
    its real size, its footprint is what the model is. Never a building, a tree, a body, a vehicle or an animal (a vehicle
    whose height is wrong is a model to swap, not to refit). The plan itself is never changed."""
    tall = _sized_by_height(Path(place_path))
    out, n = [], 0
    for t in place.get("things") or []:
        if (not isinstance(t, dict) or t.get("fit") or t.get("enter") == "plan-built"
                or str(t.get("kind")) in ("building", "tree", "body", "vehicle", "animal")):
            out.append(t)
            continue
        s = t.get("size_m") if isinstance(t.get("size_m"), dict) else {}
        h = float(s.get("height") or 0)
        ground = bool(t.get("footprint") or s.get("width") or s.get("depth"))
        wid = str(t.get("model") or world_id(place, t))
        if wid in tall or (h > 0 and not ground):
            t = {**t, "fit": "height", "size_m": {**s, "height": h or tall[wid]}}
            n += 1
        out.append(t)
    if n:
        log.info("  %d of the plan's things fitted by their height (their real size is a height)", n)
    return {**place, "things": out} if n else place


def with_dressing_out(place: dict, place_path) -> dict:
    """BUILD 97 Part 2 / BUILD 98: the dresser's things (`<id>.dressing_out.json` beside the plan, written by
    forge/threed/dresser.py) stand on the stage like the plan's own: a grey box until each model is delivered. Their models
    are on the kit's own world list, so none is added to the place's list. The plan itself is never changed."""
    p = Path(place_path).with_name(f"{place['id']}.dressing_out.json")
    if not p.exists():
        return place
    try:
        items = json.loads(p.read_text(encoding="utf-8")).get("items") or []
    except (OSError, ValueError) as e:
        log.warning("dressing_out for %s can't be read (%s): the stage is compiled without it", place["id"], e)
        return place
    have = {t.get("id") for t in place.get("things") or []}
    extra = []
    # BUILD 100: a thing the world list sizes by its height (a utility pole, a lamp post, a flagpole) is fitted on the stage
    # by its height, not by its ground box: a pole whose crossarm came out 4 m wide was otherwise shrunk to a fifth
    tall = _sized_by_height(Path(place_path))
    for it in items:
        if not isinstance(it, dict) or it.get("id") in have or not it.get("model") or not it.get("at"):
            continue
        kind = it.get("kind") if it.get("kind") in WORLD_KIND else "prop"
        w, d = (list(it.get("box_m") or [1.0, 1.0]) + [1.0])[:2]
        e = {"id": it["id"], "kind": kind, "model": it["model"], "at": it["at"], "turn": float(it.get("turn") or 0),
             "size_m": {"width": float(w), "depth": float(d)}, "label": it.get("label") or it["id"],
             "listed_in": "dressing kit", "by": it.get("by") or "dresser"}
        # BUILD 100 (the interior dresser): a thing hung on a wall keeps its height; a thing of some states only (Bill's
        # house: peace_a, peace_b, peace_c) says which; a crowd (booths, desks) is not a repeat; what it stands for is kept
        # BUILD 105: and the dresser's "scale" (a single shrub set down 0.86-1.12, so no two neighbours match); the game's
        # placer honours it (Stage.gd, StageLifeModel.thing_scale), default 1
        for k2 in ("z", "states", "alt", "crowd", "stands_for", "room", "scale"):
            if it.get(k2) not in (None, "", [], False):
                e[k2] = it[k2]
        if it.get("height_m"):
            e["size_m"]["height"] = float(it["height_m"])
        if str(it["model"]) in tall and kind not in ("tree", "body"):
            e["size_m"]["height"] = tall[str(it["model"])]
            e["fit"] = "height"
        extra.append(e)
    if not extra:
        return place
    out = dict(place)
    out["things"] = list(place.get("things") or []) + extra
    return out


def _sized_by_height(place_path: Path) -> dict:
    """model id -> height (m), for world-list entries whose real size is given as a height and no width (the game's
    wanted_3d lists beside the places folder). BUILD 100."""
    wanted = Path(place_path).resolve().parent.parent / "wanted_3d"
    out: dict = {}
    if not wanted.exists():
        return out
    for q in wanted.glob("*.json"):
        if q.name.startswith("_"):
            continue
        try:
            rows = json.loads(q.read_text(encoding="utf-8")).get("entries") or []
        except (OSError, ValueError, AttributeError):
            continue
        for e in rows:
            rs = e.get("real_size_m") if isinstance(e, dict) else None
            if isinstance(rs, dict) and rs.get("height") and not rs.get("width") and not rs.get("depth"):
                out.setdefault(str(e.get("id")), float(rs["height"]))
    return out


def delivered_models(games_root, gid: str) -> set:
    """The model ids delivered into the game (games/<game>/delivered.json, newest last; an undo takes one back)."""
    if games_root is None:
        return set()
    p = Path(games_root) / gid / "delivered.json"
    try:
        rows = json.loads(p.read_text(encoding="utf-8")).get("entries") or []
    except (OSError, ValueError):
        return set()
    have: set = set()
    for r in rows:
        mid = str(r.get("wanted") or "").rsplit("/", 1)[-1]
        if not mid:
            continue
        if str(r.get("action") or "").startswith("undo") or r.get("undone"):
            have.discard(mid)
        elif r.get("action") == "delivered":
            have.add(mid)
    return have


def stood_for_delivered(place: dict, place_path, games_root, gid: str) -> set:
    """The plan solids whose stand-in model is delivered: the dressing's things that name `stands_for` (BUILD 100)."""
    p = Path(place_path).with_name(f"{place['id']}.dressing_out.json")
    if not p.exists():
        return set()
    try:
        items = json.loads(p.read_text(encoding="utf-8")).get("items") or []
    except (OSError, ValueError):
        return set()
    have = delivered_models(games_root, gid)
    gone: set = set()
    for it in items:
        if isinstance(it, dict) and it.get("stands_for") and str(it.get("model") or "") in have:
            gone |= set(it["stands_for"])
    if gone:
        log.info("  %d greybox solids give way to their delivered models: %s", len(gone), ", ".join(sorted(gone)))
    return gone


def things_list(place: dict) -> dict:
    """What stands where on the stage: the game reads this beside the compiled model."""
    rows = []
    for t in place.get("things") or []:
        rows.append({"id": t["id"], "kind": t["kind"], "model": None if t.get("enter") == "plan-built" else world_id(place, t),
                     "label": t.get("label") or t["id"].replace("_", " "), "at": _at(t), "turn": round(_turn(t), 2),
                     "box_m": _box(t), "enter": t.get("enter") or ("closed" if t["kind"] == "building" else None),
                     "door": t.get("door"), "closed_line": t.get("closed_line"), "plan_built": t.get("enter") == "plan-built",
                     **({"rooms": t["rooms"]} if t.get("rooms") else {}),
                     **({"states": list(t["states"])} if t.get("states") else {}),
                     **({"fit": t["fit"]} if t.get("fit") else {}),
                     **({"z": float(t["z"])} if t.get("z") is not None else {})})
    return {"place": place["id"], "name": place.get("name") or place["id"], "size": place.get("size"),
            "road": (place.get("road") or {}).get("type"), "dust": DUST.get((place.get("road") or {}).get("type") or "", False),
            "things": rows, "anchors": place.get("anchors") or {}, "lights": (place.get("lighting") or {}).get("lights") or []}


def write_wanted(games_root: Path, gid: str, place: dict, start_order: float = 0.0, hold: bool = False) -> Path:
    """`games/<game>/wanted_3d/<place>.json`. What a person changed on an entry that is already there (rank, hold, words
    written in, a tier) is kept: the compiler only adds what is new and refreshes where and how big. With `hold`, every
    NEW entry is written held (the world queue never makes it until a person releases it) — for a compile made while the
    queue is running and nothing is to be made yet (William, 2026-11-17: "Start no generation")."""
    p = Path(games_root) / gid / "wanted_3d" / f"{place['id']}.json"
    old = {}
    if p.exists():
        try:
            old = {e["id"]: e for e in json.loads(p.read_text(encoding="utf-8")).get("entries") or [] if isinstance(e, dict)}
        except (OSError, ValueError):
            old = {}
    fresh = wanted_entries(place, start_order)
    # BUILD 98: a model already on another of the game's world lists (a hand-placed pass, a dressing kit) is not listed
    # again here: the list read first would win, and a held copy here would stop the real one being made.
    elsewhere = set()
    for q in sorted((Path(games_root) / gid / "wanted_3d").glob("*.json")):
        if q.name == p.name or q.name.startswith("_"):
            continue
        try:
            elsewhere |= {e["id"] for e in json.loads(q.read_text(encoding="utf-8")).get("entries") or []
                          if isinstance(e, dict) and e.get("id")}
        except (OSError, ValueError, AttributeError):
            continue
    fresh = [e for e in fresh if e["id"] not in elsewhere]
    out = []
    for e in fresh:
        if hold and not e.get("hold"):
            e = dict(e, hold=True, held_by="compiled with nothing to be made yet — release it in 3D → World list")
        o = old.pop(e["id"], None)
        if o:
            keep = dict(o)
            keep.update(first=e["first"], real_size_m=e["real_size_m"], from_place=place["id"])
            if keep.get("words"):
                keep.pop("needs_words", None)
            out.append(keep)
        else:
            out.append(e)
    for o in old.values():                       # gone from the plan: kept, held, and said so — never dropped silently
        o = dict(o, hold=True, gone_from_place=f"no longer in {place['id']}'s plan")
        out.append(o)
    p.parent.mkdir(parents=True, exist_ok=True)
    doc = {"_about": f"What the place '{place.get('name') or place['id']}' needs (written by compile_place, BUILD 34). Every "
                     "generated thing the stage shows as a grey box until its model is delivered. Words you write in are "
                     "kept when the place is compiled again.", "entries": out}
    p.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return p


# ------------------------------------------------------------------------------------------------ where a game's stages go
def stage_dir(cfg: dict | None, gid: str, place_id: str) -> Path | None:
    """Where a game keeps a compiled place: `<asset_root>/stages/<id>/` from its forge.game.json (the game reads it from
    there; the forge may write nowhere else in a game). None when the game names no asset folder."""
    if not gid:
        return None
    try:
        from ..suite import games
        gcfg = games.game_cfg(cfg or {}, gid)
    except Exception:  # noqa: BLE001 — a forge without the suite still compiles into its own out/
        return None
    root = gcfg.get("asset_root")
    if not root:
        return None
    try:                                         # a computer that keeps the game somewhere else (Settings → the game folder)
        here = games.game_root(cfg or {}, gid)
        there = str(gcfg.get("game_root") or "")
        if here is not None and there and str(root).lower().startswith(there.lower()) and str(here) != there:
            root = str(here) + str(root)[len(there):]
    except Exception:  # noqa: BLE001
        pass
    return Path(root) / "stages" / place_id


# ------------------------------------------------------------------------------------------------ compiling
def stage_model_of(place: dict, place_path, out_dir) -> Path | None:
    """BUILD 143: a plan's "stage_model" — a stage model built before (the place's bones), taken whole instead of modelling
    the plan's solids. "res://…" is read from the game's project folder (the folder above the asset root that holds
    `stages/<id>/`); any other path is read beside the plan. None when it is not there."""
    ref = str(place.get("stage_model") or "")
    if not ref:
        return None
    if ref.startswith("res://"):
        p = Path(out_dir).resolve().parent.parent.parent / ref[len("res://"):]
    else:
        p = Path(ref) if Path(ref).is_absolute() else Path(place_path).resolve().parent / ref
    return p if p.is_file() else None


def run_build_stage(env, plan_path: Path, out: Path, minutes: float = 15, python=None) -> dict:
    """The plan-built solids, modelled by forge/threed/blender/build_stage.py in the rigging tools' Blender."""
    from .env import run_blender
    code, lines = run_blender(env, "build_stage.py", ["--plan", str(plan_path), "--out", str(out)], minutes, log=log,
                              python=python)
    line = next((ln for ln in lines if ln.startswith("STAGE ")), "")
    if line and Path(out).exists():
        return {"ok": True, **json.loads(line[6:])}
    tail = [ln for ln in lines if ln.strip()][-4:]
    return {"ok": False, "error": (f"exit {code}: " if code not in (-2,) else "") + " / ".join(tail)[:600]}


# BUILD 63 — the look's switches a place plan may set for the compiler (forge/threed/blender/build_stage.py, "LOOK"):
#   "windows": "open" (real openings with glass and curtains) · "trim": true (crown, wainscot) · "bevel": 1.6 (bevel scale)
#   · "pictures": "engine" (the game hangs the pictures) · "dressing": "<file>" (the small things, beside the plan)
LOOK_SWITCHES = ("windows", "trim", "bevel", "pictures")
DRESSING_KINDS = ("mug", "book_stack", "book_row", "newspaper", "clock", "candlestick", "photo", "plant", "coffee_maker", "kettle",
                  "jars", "fruit_bowl", "cushion", "toolbox", "parts", "desk_lamp", "cable", "rope", "logs", "box")


def dressing_of(place: dict, place_path) -> dict | None:
    """A place's dressing list: "dressing" names a file beside the plan (or <id>.dressing.json is there). None if it has
    none. A kind the compiler doesn't know is kept (it is skipped there) and reported by check_dressing."""
    name = place.get("dressing")
    base = Path(place_path).parent
    cand = [base / str(name)] if name else []
    cand.append(base / f"{place.get('id', '')}.dressing.json")
    for c in cand:
        if c.is_file():
            try:
                d = json.loads(c.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                return None
            return d if isinstance(d, dict) else None
    return None


def check_dressing(d: dict) -> list[str]:
    """What is wrong with a dressing list: an unknown kind, an item with no place, a cable with fewer than two points."""
    out = []
    for i, it in enumerate(d.get("items") or []):
        if not isinstance(it, dict):
            out.append(f"item {i}: not a table")
            continue
        k = it.get("kind")
        if k not in DRESSING_KINDS:
            out.append(f"item {i}: kind '{k}' is not one the compiler makes ({', '.join(DRESSING_KINDS)})")
        if k == "cable":
            if len(it.get("pts") or []) < 2:
                out.append(f"item {i}: a cable needs two or more points")
        elif not (isinstance(it.get("at"), list) and len(it["at"]) >= 2):
            out.append(f"item {i}: no 'at' [x, y]")
        if k == "box" and not all(key in it for key in ("w", "d", "h", "mat")):
            out.append(f"item {i}: a box needs w, d, h and mat")
    return out


def compile_place(cfg: dict | None, gid: str, place_path, out_dir, env=None, python=None, games_root=None,
                  minutes: float = 15, hold: bool = False) -> dict:
    """(a) the stage model, (b) the world-list entries, (c) the placed-things list, and (d) a copy of the plan beside
    them (`<id>.place.json` — the game reads its floor, its walls and its doors from the plan). Returns a report."""
    place = load(place_path)
    if env is None:
        from .env import from_cfg
        env = from_cfg(cfg)
    probs = check(place)
    if probs:
        return {"ok": False, "error": "; ".join(probs), "problems": probs}
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    model = out / f"{place['id']}.stage.glb"
    things = out / f"{place['id']}.things.json"
    # the compiler reads the proof's format: solids, plus the ground's kerbs and the plan-built things' own solids
    plan = {k: place.get(k) for k in ("id", "size", "ground", "solids", "lighting", "anchors")}
    plan["solids"] = list(place.get("solids") or [])
    # BUILD 100: a delivered model that stands for greybox solids of the plan (Bill's couch for couch_back and couch_seat,
    # a diner booth for its benches and table) takes their place on the stage; until it is delivered the solids stand
    gone = stood_for_delivered(place, place_path, games_root, gid)
    if gone:
        plan["solids"] = [s_ for s_ in plan["solids"] if s_.get("id") not in gone]
    # BUILD 63: the look's compiler switches pass through (windows open, trim, bevel, pictures left to the engine), and a
    # place's dressing list (its small things) is copied beside the stage — the game lights its lit candles and lamps.
    for k in LOOK_SWITCHES:
        if k in place:
            plan[k] = place[k]
    dressing = dressing_of(place, place_path)
    dress_copy = out / f"{place['id']}.dressing.json"
    if dressing is not None:
        dress_copy.write_text(json.dumps(dressing, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        plan["dressing"] = str(dress_copy)
    # BUILD 60: a place with land (`terrain`) gets its height picture beside the stage, and the compiler draws no flat
    # ground slabs (the terrain draws the ground and is painted with the plan's ground words; the plan copy keeps them
    # for the floor's footsteps). The copy beside the stage carries the game's `terrain` block (the picture, its range).
    land = None
    if place.get("terrain") is not None:
        from . import ground as landmod
        lp = landmod.check(place)
        if lp:
            return {"ok": False, "error": "; ".join(lp), "problems": lp}
        land = landmod.make(place, out, place_dir=Path(place_path).parent)
        plan["ground"] = []
        plan["terrain"] = True
    plan_path = out / f"{place['id']}.compile_plan.json"
    plan_path.write_text(json.dumps(plan, indent=1), encoding="utf-8")
    rep = {"ok": True, "place": place["id"], "lines": []}
    if land is not None:
        rep["terrain"] = land
        rep["lines"].append(f"Land: {land['pixels'][0]}×{land['pixels'][1]} heights over {land['size_m'][0]:.0f} × "
                            f"{land['size_m'][1]:.0f} m, {land['range_m'][0]:.1f} to {land['range_m'][1]:.1f} m, levelled "
                            f"under {land['flat']} footprints ({land['height']}).")
    if dressing is not None:
        rep["dressing"] = str(dress_copy)
        rep["lines"].append(f"Dressing: {len(dressing.get('items') or [])} small things ({dress_copy.name}).")
    if any(k in place for k in LOOK_SWITCHES):
        rep["lines"].append("The look's compiler switches: " + ", ".join(f"{k} {place[k]}" for k in LOOK_SWITCHES if k in place) + ".")
    taken = stage_model_of(place, place_path, out) if place.get("stage_model") else None
    if place.get("stage_model") and taken is None:
        return {"ok": False, "error": f"stage_model {place['stage_model']!r} is not there", "place": place["id"]}
    if taken is not None:
        # BUILD 143: the stage model is one built before (a place's bones, built and walked in Blender by the place run):
        # it is copied whole, and its plan's solids and floors stay in the plan copy for the game's walls and footing.
        import shutil
        if taken.resolve() != model.resolve():
            shutil.copyfile(taken, model)
        rep.update(model=str(model))
        rep["lines"].append(f"Stage model: taken whole from {taken} (built before; its {len(plan['solids'])} solids are "
                            f"not modelled again).")
        log.info("compile %s: stage model taken from %s", place["id"], taken)
    elif plan["solids"]:
        r = run_build_stage(env, plan_path, model, minutes=minutes, python=python)
        if not r["ok"]:
            return {"ok": False, "error": r["error"], "place": place["id"]}
        rep.update(model=str(model), faces=r.get("faces"), meshes=r.get("meshes"))
        rep["lines"].append(f"Stage model: {r.get('faces', '?')} faces in {r.get('meshes', '?')} meshes, from "
                            f"{len(plan['solids'])} plan-built solids.")
    else:
        rep["lines"].append("No plan-built solids: the stage is its ground and its generated things.")
    tl = things_list(with_dressing_out(with_height_fits(place, place_path), place_path))   # BUILD 135 Part 1
    things.write_text(json.dumps(tl, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    plan_copy = out / f"{place['id']}.place.json"
    if land is not None:
        copy = dict(place)
        copy["terrain"] = dict(place["terrain"], **{k: land[k] for k in ("height", "size_m", "range_m", "pixels", "origin_m")})
        plan_copy.write_text(json.dumps(copy, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    elif Path(place_path).resolve() != plan_copy.resolve():
        plan_copy.write_text(json.dumps(place, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    rep["plan"] = str(plan_copy)
    rep["things"] = str(things)
    rep["lines"].append(f"Placed things: {len(tl['things'])} ({sum(1 for t in tl['things'] if t['plan_built'])} plan-built, "
                        f"the rest grey boxes until their models are delivered).")
    if games_root is not None:
        w = write_wanted(Path(games_root), gid, place, start_order=float(place.get("story_order") or 0.0), hold=hold)
        n = len(json.loads(w.read_text(encoding="utf-8"))["entries"])
        held = sum(1 for e in json.loads(w.read_text(encoding="utf-8"))["entries"] if e.get("needs_words"))
        rep["wanted"] = str(w)
        rep["lines"].append(f"World list: {n} things in {w.name}" + (f" ({held} held: nobody has written what they look like)"
                                                                     if held else "") + ".")
    for ln in rep["lines"]:
        log.info("  %s", ln)
    return rep


# ------------------------------------------------------------------------------------------------ a town's layout
def _rects(rows: list[list[str]], want: set) -> list[list[int]]:
    """Cells of the wanted kinds merged into rectangles (greedy: runs along x, then grown down while they match)."""
    H = len(rows)
    W = len(rows[0]) if H else 0
    used = [[False] * W for _ in range(H)]
    out = []
    for y in range(H):
        x = 0
        while x < W:
            if rows[y][x] in want and not used[y][x]:
                k = rows[y][x]
                x1 = x
                while x1 + 1 < W and rows[y][x1 + 1] == k and not used[y][x1 + 1]:
                    x1 += 1
                y1 = y
                while y1 + 1 < H and all(rows[y1 + 1][i] == k and not used[y1 + 1][i] for i in range(x, x1 + 1)):
                    y1 += 1
                for yy in range(y, y1 + 1):
                    for xx in range(x, x1 + 1):
                        used[yy][xx] = True
                out.append([x, y, x1 - x + 1, y1 - y + 1, k])
                x = x1 + 1
            else:
                x += 1
    return out


def from_town(layout: dict, grid: list[list[str]], sheet: dict | None = None, metres_per_tile: float = 1.0,
              entities: list | None = None) -> dict:
    """A town's floor-plan layout (BUILD 29: the layout record, its grid of tile kinds, its entities) written out as a
    place plan. Ground and roads by the town's road type; every building a thing with an id, a footprint, a facing and a
    real size; fences as plan-built solids; spawns and doors as anchors. Looks come from the town's sheet only: a
    building the sheet says nothing about has no words (and is held on the world list)."""
    sheet = sheet or {}
    m = float(metres_per_tile)
    road = str(sheet.get("road") or sheet.get("road_type") or "street").lower()
    road = road if road in ROAD_TYPES else "street"
    ground_mat = str(sheet.get("ground") or "grass")
    mats = {"road": ROAD_MATS[road], "path": "path", "ground": ground_mat, "field": "field", "floor": "plank",
            "rubble": "rubble", "bridge": "plank", "glass": "glass_fused", "water": "water", "door": "path"}
    walk = {"water": False}
    ground = []
    for x, y, w, h, k in _rects(grid, set(mats)):
        ground.append({"mat": mats[k], "rect": [x * m, y * m, w * m, h * m], **({"walk": False} if not walk.get(k, True) else {})})
    solids = []
    for i, (x, y, w, h, k) in enumerate(_rects(grid, {"fence"})):
        solids.append({"id": f"fence_{i + 1}", "mat": "fence", "rect": [x * m, y * m, w * m, h * m], "h": 1.1})
    looks = sheet.get("looks") or {}
    storey = float(sheet.get("storey_m") or 3.2)
    things = []
    for k, b in enumerate(layout.get("buildings") or []):
        x, y, w, h = b["rect"]
        storeys = int((sheet.get("storeys") or {}).get(b["kind"], 1))
        t = {"id": b["id"], "kind": "building", "label": b.get("label") or b["kind"],
             "footprint": [x * m, y * m, w * m, h * m], "size_m": {"height": round(storeys * storey + 1.5, 2)},
             "enter": "shell" if b.get("interior") else "closed", "first": {"order": k / 100.0}}
        if b.get("door"):
            t["door"] = [(b["door"][0] + 0.5) * m, (b["door"][1] + 0.5) * m]
            if b.get("front"):
                t["front"] = [(b["front"][0] + 0.5) * m, (b["front"][1] + 0.5) * m]
            if not b.get("interior"):
                cl = (sheet.get("closed_lines") or {}).get(b["kind"])
                if cl:
                    t["closed_line"] = cl
        words = looks.get(b["id"]) or looks.get(b["kind"])
        if words:
            t["words"] = words
        things.append(t)
    anchors = {}
    for e in entities or []:
        if e.get("type") == "spawn" and e.get("x") is not None:
            anchors[str(e.get("name") or "start")] = [(e["x"] + 0.5) * m, (e["y"] + 0.5) * m]
        if e.get("type") == "door" and e.get("x") is not None:
            anchors[str(e.get("id"))] = [(e["x"] + 0.5) * m, (e["y"] + 0.5) * m]
    H, W = len(grid), (len(grid[0]) if grid else 0)
    unknown = []
    if not sheet.get("road"):
        unknown.append("road type: the town's sheet doesn't say (dirt, gravel or street) — street used until it's asked")
    if not sheet.get("looks"):
        unknown.append("what the buildings look like: the town's sheet doesn't say — every building is held until it's asked")
    return {"id": layout.get("id") or sheet.get("id") or "place", "name": layout.get("name") or sheet.get("name") or "",
            "_from": f"forge.threed.place.from_town: layout {layout.get('id')} (seed {layout.get('seed')}, attempt "
                     f"{layout.get('attempt')}), {m} m a tile",
            "size": [W * m, H * m], "road": {"type": road}, "ground": ground, "solids": solids, "things": things,
            "lighting": {"lights": []}, "anchors": anchors, "unknowns": unknown}
