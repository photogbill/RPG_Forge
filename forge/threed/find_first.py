"""Find first, make last (BUILD 108 Parts 2 and 4): for every thing the world list wants, the route that gets it into the
game soonest — found on a shelf, built by rule, or generated on the card — and a stand-in for every place meanwhile.

    python -m forge.threed.find_first plan  --game <id> [--who …] [--sheets]     route every wanted, held, failed and held-back thing
    python -m forge.threed.find_first build --game <id> [--who …]                build the rule kit's things and stand-ins onto the local shelf
    python -m forge.threed.find_first apply  --game <id>                         merge the proposed picks (after the waiting package)
    python -m forge.threed.find_first counts --game <id>

The routes (✦ the person, 2026-11-24: "we make everything with what we can find first, and then as a final polishing
step we can introduce our own art"):
1. **found** — a model on a shelf (the public one: Poly Haven, ambientCG; the local one: Megascans, BlenderKit, The Base
   Mesh, Smithsonian, Sketchfab) whose words and size fit. A name match is only a candidate: a person or an assistant
   looks at the contact sheet and decides (BUILD 103's rule; `_shelf_picks.json` holds the decisions).
2. **rule** — a kind the rule kit builds (forge/threed/rulekit.py) and the words ask for nothing the rule can't give:
   built on the processor in seconds; that model is the thing (it still goes through Review).
3. **stand-in, then generate** — the rule kit (or a found model) can stand in, but the words carry what only a made
   model gives (contents, a particular object, a hero piece): the stand-in goes in now; the card makes the real one later.
4. **generate** — nothing stands in yet; the card makes it overnight.

The plan is a proposal file in the game's folder (`wanted_3d/_route_plan.json`): the world list itself is never
rewritten, and nothing is approved or delivered. Rule-built things and stand-ins go onto the local shelf as
`rulekit/<entry id>`, and their picks are written to `wanted_3d/_shelf_picks_proposed.json` — merged into the real
picks file only once the forge reads the local shelf (the waiting package `2026-11-27_b108_local_shelf`), so the world
queue never meets a pick it can't find.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLAN_FILE = "_route_plan.json"
PROPOSED_PICKS = "_shelf_picks_proposed.json"
STANDINS = "_standins.json"

# family rules: (pattern on the head noun — the last words of the thing's name — family, fixed params)
RULES = [
    (r"sandbags?|sandbag (wall|position|ring)", "sandbags", {}),
    (r"jersey barriers?|concrete (road )?barriers?", "jersey_barrier", {}),
    (r"sawhorse( barrier)?|road ?blocks?|barricades?|road barrier", "roadblock", {}),
    (r"pallets?", "pallet", {}),
    (r"crates?", "crate", {}),
    (r"cardboard boxe?s?|cardboard", "cardboard", {}),
    (r"(oil |steel |fuel )?drums?|barrels?", "barrel", {}),
    (r"chain-?link( fence)?", "fence", {"kind": "chainlink"}),
    (r"picket fence", "fence", {"kind": "picket"}),
    (r"fence|fencing", "fence", {"kind": "rail"}),
    (r"gate", "gate", {}),
    (r"railing|handrail", "railing", {}),
    (r"bookcase|bookshelf|bookshelves", "bookshelf", {}),
    (r"shelving( unit)?|shelf unit|shelves|rack", "shelving", {}),
    (r"workbench", "workbench", {}),
    (r"sign|signboard|sign board|placard|notice board", "sign", {}),
    (r"pipes?|pipe run", "pipes", {}),
    (r"power lines?", "cables", {}),
    (r"rubble|rubble (heap|pile)|debris", "rubble", {}),
    (r"table", "table", {}),
    (r"chairs?|stool", "chair", {}),
    (r"bench", "bench", {}),
    (r"ivy", "ivy", {}),
    (r"poster|framed (picture|photograph|print|painting)|painting", "panel", {}),
    (r"glass (display )?case|display case", "glass_case", {}),
]
QUANTITY = re.compile(r"^(pair|row|stack|set|run|section|sheet|bale|bank|line|pile|heap|bundle|string|length|span|"
                      r"stretch|cluster|group|couple|few|number)s? of ", re.I)
MADE_OF = re.compile(r"^(wood|oak|pine|cedar|steel|iron|concrete|plywood|brick|canvas|stone|granite|timber|planks?|"
                     r"rough|old|weathered|grey|gray|white|black|red|green|blue|yellow|painted|plain)\b", re.I)
COUNTED = {"cardboard", "sandbags", "fence", "rubble", "pipes", "cables", "ivy"}   # families that take a count or a length
# words that say the thing is particular — the rule gives a stand-in, the card the real one
PARTICULAR = re.compile(r"\b(full of|filled with|holding|stacked with|crammed|loaded with|heaped|piled with|stuffed|"
                        r"hung with|stocked|covered in|on (it|top)|beside it|rows of|row on row|dozens|hundreds)\b", re.I)
CONTENT_WORDS = re.compile(r"(s|pottery|food|junk|clothing|equipment|gear|cookware|merchandise|produce|glassware|paper|"
                           r"china|crockery|linen|laundry|tackle)$", re.I)


def head(words: str) -> str:
    w = re.sub(r"^(fantastic realism|hyperrealistic)[,.]?\s*(hyperrealistic\.)?\s*", "", (words or "").strip(), flags=re.I)
    w = re.sub(r"^a single\s+", "", w, flags=re.I)
    return re.split(r"[,:;.]| with | holding | on a | in a | in | under a | beside | standing | lying | leaning | hanging ", w,
                    maxsplit=1)[0].lower().strip()


def rule_for(e: dict) -> tuple[str, dict, str] | None:
    """(family, fixed params, why it is only a stand-in — '' when the rule IS the thing), or None."""
    if e.get("kind") not in ("prop",):
        return None
    words = e.get("words") or ""
    h = head(words) or e["id"].replace("_", " ")
    reasons = []
    m = QUANTITY.match(h)
    if m:
        h = h[m.end():]
        reasons.append(f"a {m.group(1)} of them")
    noun, contents = h, ""
    if " of " in h:
        noun, contents = h.split(" of ", 1)
        if MADE_OF.match(contents) or not CONTENT_WORDS.search(contents.strip()):
            contents = ""
    last = " ".join(noun.split()[-3:])
    for pat, fam, fixed in RULES:
        if re.search(rf"(^|\s|-)({pat})$", last):
            if contents:
                reasons.append(f"what it holds ({contents[:40]})")
            if ":" in words:
                reasons.append("the words list what is on or in it")
            plain = re.sub(r"^(fantastic realism|hyperrealistic)[,.]?\s*(hyperrealistic\.)?\s*", "", words, flags=re.I)
            rest = plain.split(",", 1)[0]
            if re.search(r" with (a|an|two|three|four|five|six|some|several|its|one)\b", rest, re.I) and plain.count(",") >= 1:
                reasons.append("the words add things to it")
            if PARTICULAR.search(words):
                reasons.append("the words ask for its contents")
            if fam in ("chair", "table") and re.search(r"\b(steel|chrome|metal|plastic|wicker|cane|leather|upholster|vinyl|"
                                                         r"aluminium|aluminum|marble|glass|wingback|shell)", words, re.I):
                reasons.append(f"not a plain wooden {fam}")
            if e.get("tier") in ("hero", "named"):
                reasons.append(f"a {e.get('tier')} thing")
            if m and fam in COUNTED:
                reasons = [r for r in reasons if not r.startswith("a ")]
            return fam, dict(fixed), "; ".join(reasons)
    return None


def params_for(e: dict, family: str, fixed: dict) -> dict:
    """A family's settings from the entry's measures (metres) and words."""
    s = e.get("real_size_m") or {}
    p = dict(fixed)
    w = (e.get("words") or "").lower()
    wear = 0.75 if re.search(r"\b(rust|rusted|weathered|broken|burnt|scorched|old|worn|faded|battered)\b", w) else 0.3
    p["wear"] = wear
    long_side = s.get("width") or s.get("length") or s.get("depth")
    if family in ("fence", "railing", "jersey_barrier") and long_side:
        p["length"] = float(long_side)
    if family == "fence" and s.get("height"):
        p["height"] = float(s["height"])
    if family in ("crate", "cardboard", "shelving", "workbench", "table", "bookshelf", "glass_case", "panel", "sign"):
        for k in ("width", "height", "depth"):
            if s.get(k):
                p[k] = float(s[k])
    if family == "sandbags":
        if "horseshoe" in w or "ring" in w:
            p["layout"] = "horseshoe"
        if long_side:
            p["length" if p.get("layout") != "horseshoe" else "radius"] = float(long_side) if p.get("layout") != "horseshoe" else float(long_side) / 2
    if family == "barrel":
        if "wood" in w:
            p["kind"] = "wood"
        if s.get("height"):
            p["height"] = float(s["height"])
    if family == "rubble":
        if long_side:
            p["radius"] = float(long_side) / 2
        if "brick" in w:
            p["kind"] = "brick"
    if family == "sign":
        for word, rgb in (("yellow", (232, 196, 40)), ("white", (236, 234, 226)), ("green", (40, 100, 60)),
                          ("red", (170, 40, 35)), ("black", (30, 30, 30)), ("blue", (40, 70, 140))):
            if re.search(rf"\b{word}\b", w):
                p["ground"] = list(rgb)
                break
        if "post" not in w and "posts" not in w:
            p["kind"] = "wall"
        else:                                     # the entry measures the whole sign; the board is its top part
            total = float(s.get("height") or 1.8)
            p["height"] = round(min(0.8, total * 0.35), 3)
            p["post_height"] = round(max(0.3, total - p["height"]), 3)
            p["width"] = round(min(float(s.get("width") or 0.6), 2.4), 3)
            p.pop("depth", None)
    if family == "bench" and re.search(r"\b(steel|metal|iron|powder)", w):
        p["kind"] = "park"
    if family == "bench" and long_side:
        p["length"] = float(long_side)
    if family == "pallet" and long_side:
        p["width"] = float(long_side)
    return p


def _shelf_models(cfg):
    from . import shelf_local, shelf_match
    pub = shelf_match.shelf_models(cfg, sources=("polyhaven", "ambientcg"))
    loc = shelf_local.models(cfg, sources=tuple(k for k in shelf_local.SOURCES if k != "rulekit"))
    return pub + loc


def plan(cfg: dict | None, gid: str, who: str = "", sheets: bool = False, log=print) -> dict:
    from . import shelf_match, world
    items, _ = world.merged(cfg, gid)
    picks = shelf_match.load_picks(cfg, gid)
    models = _shelf_models(cfg)
    rows, counts = [], {"found_picked": 0, "found_candidate": 0, "rule": 0, "standin_then_generate": 0, "generate": 0,
                        "made_or_done": 0, "not_a_prop": 0}
    sheet_rows = []
    for e in items:
        shown = e["shown"]
        open_ = shown in ("wanted", "on hold", "held", "failed")
        if not open_:
            counts["made_or_done"] += 1
            continue
        r = {"id": e["id"], "kind": e["kind"], "tier": e.get("tier"), "shown": shown,
             "where": (e.get("first") or {}).get("where"), "head": head(e.get("words") or "")}
        pk = picks.get(e["id"]) or {}
        if shelf_match.pick_of(picks, e["id"]):
            r.update(route="found", pick=pk["from_shelf"], why="picked by eye (BUILD 103)")
            counts["found_picked"] += 1
            rows.append(r)
            continue
        cands = shelf_match.candidates(e, models, top=3) if shelf_match.kind_ok(e) and e.get("words") else []
        if pk.get("no_fit"):
            # a person already looked at the old shelf's candidates: only a NEW source's model is worth another look
            cands = [c for c in cands if c.get("source") not in ("polyhaven", "ambientcg")]
        fam = rule_for(e)
        if fam:
            family, fixed, particular = fam
            r.update(family=family, params=params_for(e, family, fixed))
            if particular:
                r.update(route="standin_then_generate", why=f"the rule kit's {family} stands in ({particular}); the card makes the real one")
                counts["standin_then_generate"] += 1
            else:
                r.update(route="rule", why=f"a plain {family}: the rule kit builds it")
                counts["rule"] += 1
            if cands:
                r["candidates"] = cands
        elif cands:
            r.update(route="found_candidate", candidates=cands, why="a shelf model might be it: to be looked at")
            counts["found_candidate"] += 1
            sheet_rows.append({"entry": e, "picture": None, "cands": [{"name": c["name"], "model_file": next(
                (m["model_file"] for m in models if m["key"] == c["key"]), None), "scale": c["scale"]} for c in cands]})
        elif e["kind"] in ("prop", "building", "tree", "cloth", "panel"):
            r.update(route="generate", why="nothing on any shelf, and no rule for it: the card makes it")
            counts["generate"] += 1
        else:
            r.update(route="generate", why="a person or an animal: the card makes it (no shelf ever holds our people)")
            counts["generate"] += 1
            counts["not_a_prop"] += 1
        rows.append(r)
    out = {"made": datetime.now().isoformat(timespec="seconds"), "by": who or "the forge", "game": gid, "counts": counts,
           "rows": rows,
           "_comment": "BUILD 108 Parts 2 and 4: a proposal, never the world list. found = picked by eye; found_candidate = "
                       "to be looked at; rule = the rule kit builds it; standin_then_generate = a rule-built stand-in now, "
                       "the card later; generate = the card."}
    p = world.list_dir(cfg, gid) / PLAN_FILE
    p.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    log(f"route plan: {p}")
    log("  " + ", ".join(f"{k} {v}" for k, v in counts.items()))
    if sheets and sheet_rows:
        folder = ROOT / "out" / "find_first" / datetime.now().strftime("%Y%m%d")
        folder.mkdir(parents=True, exist_ok=True)
        for i in range(0, len(sheet_rows), 8):
            f = folder / f"candidates_{i // 8 + 1:02d}.png"
            shelf_match.sheet(sheet_rows[i:i + 8], f"Found candidates {i + 1}–{min(i + 8, len(sheet_rows))}: to be looked at", f)
            log(f"  sheet {f}")
        out["sheets"] = str(folder)
    return out


def build(cfg: dict | None, gid: str, who: str = "", only: list[str] | None = None, log=print) -> dict:
    """Build every rule and stand-in thing in the plan onto the local shelf, and propose its pick."""
    from . import rulekit, shelf_local, world
    p = world.list_dir(cfg, gid) / PLAN_FILE
    pl = json.loads(p.read_text(encoding="utf-8"))
    prop_p = world.list_dir(cfg, gid) / PROPOSED_PICKS
    try:
        proposed = json.loads(prop_p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        proposed = {}
    made, failed = [], []
    for r in pl["rows"]:
        if r.get("route") not in ("rule", "standin_then_generate") or (only and r["id"] not in only):
            continue
        out = shelf_local.libraries(cfg) / "rulekit" / r["id"]
        seed = sum(ord(c) for c in r["id"]) % 9973 + 1
        try:
            rep = rulekit.make(r["family"], out, name=r["id"], seed=seed, params=r.get("params") or {})
            shelf_local.add_built(rep, r["id"], who=who)
        except Exception as ex:  # noqa: BLE001 — one family failing never stops the rest
            failed.append({"id": r["id"], "why": f"{type(ex).__name__}: {ex}"})
            log(f"  failed {r['id']}: {ex}")
            continue
        if r["route"] == "rule":
            proposed[r["id"]] = {"from_shelf": f"rulekit/{r['id']}", "by": who or "the forge",
                                 "at": datetime.now().isoformat(timespec="seconds"), "why": r["why"],
                                 **({"scale": "own"} if r["family"] in ("ivy", "cables", "pipes") else {})}
        else:
            mark_standin(cfg, gid, r["id"], f"rulekit/{r['id']}", who, r["why"])
        made.append(r["id"])
        log(f"  built {r['id']} ({r['family']}{', stand-in' if r['route'] != 'rule' else ''})")
    prop_p.write_text(json.dumps(proposed, indent=1, ensure_ascii=False), encoding="utf-8")
    return {"built": made, "failed": failed, "proposed_file": str(prop_p)}


def apply_proposed(cfg: dict | None, gid: str, who: str = "") -> dict:
    """Merge the proposed rule-kit picks into the real picks file — only once the forge's shelf reads the local shelf
    (the waiting package 2026-11-27_b108_local_shelf), and never over a decision already there."""
    from . import shelf_match, world
    if not hasattr(shelf_match, "_site"):
        raise RuntimeError("the forge does not read the local shelf yet: put the waiting package in first "
                           "(put_in_waiting_changes.bat), then apply")
    prop = _read_json(world.list_dir(cfg, gid) / PROPOSED_PICKS, {})
    p = shelf_match.picks_path(cfg, gid)
    raw = _read_json(p, {})
    picks = raw.get("picks") if isinstance(raw, dict) and "picks" in raw else raw
    added = []
    for eid, v in prop.items():
        if eid in picks:
            continue                                     # a person's decision stands
        picks[eid] = {**v, "by": v.get("by") or who}
        added.append(eid)
    p.write_text(json.dumps(raw, indent=1, ensure_ascii=False), encoding="utf-8")
    return {"added": added}


def _read_json(p: Path, default):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def standins(cfg: dict | None, gid: str) -> dict:
    from . import world
    try:
        return json.loads((world.list_dir(cfg, gid) / STANDINS).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def mark_standin(cfg: dict | None, gid: str, eid: str, key: str, who: str, why: str) -> dict:
    """A stand-in for a thing the card will still make: the place shows it until the real one is approved. Never a pick
    (a pick ends the thing's making); kept in wanted_3d/_standins.json."""
    from . import world
    d = standins(cfg, gid)
    d[eid] = {"model": key, "by": who or "the forge", "at": datetime.now().isoformat(timespec="seconds"), "why": why}
    (world.list_dir(cfg, gid) / STANDINS).write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
    return d[eid]


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    from .. import config
    cfg = config.load()
    gid = a[a.index("--game") + 1] if "--game" in a else config.default_game(cfg)
    who = a[a.index("--who") + 1] if "--who" in a else ""
    if a[0] == "plan":
        plan(cfg, gid, who, sheets="--sheets" in a)
    elif a[0] == "build":
        r = build(cfg, gid, who)
        print(f"{len(r['built'])} built, {len(r['failed'])} failed; picks proposed in {r['proposed_file']}")
    elif a[0] == "apply":
        print(apply_proposed(cfg, gid, who))
    elif a[0] == "counts":
        from . import world
        pl = json.loads((world.list_dir(cfg, gid) / PLAN_FILE).read_text(encoding="utf-8"))
        print(json.dumps(pl["counts"], indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
