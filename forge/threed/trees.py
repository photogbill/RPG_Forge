"""Trees grown by rule, not guessed from a picture (✦ "trees by rule", 2026-11-12): a species sheet (numbers) and a seed.
One seed is one tree; the next seed is its sibling, never its copy. Bare (winter, or dead) or in leaf.

Species sheets: the forge ships one broadleaf sheet (species/broadleaf.json — the defaults the grower was proven with);
a game keeps its own in games/<id>/threed/species/<name>.json, and the Trees tab's sliders write them. A sheet is
{"name", "about", "numbers": {height, trunk_radius, ...}}; `SLIDERS` says what each number means and its range.

BUILD 99 part 1 (2026-11-22): a sheet may also have
  numbers.crown_shape   the crown's outline (cone, tiers, columnar, vase, round_spreading, weeping, multi_stem; see
                        blender/tree_form.py) — without it the tree grows exactly as before
  season                {"spring": {...}, "autumn": {...}, "winter": {...}}: what each season changes (any number, plus
                        bare, blossom, blossom_share, leaf_share, fruit, fruit_share, sprig_green); summer is the numbers
  reference             the real tree to hold it against: a photo path (the game's ref/trees/, or William's own)
  looked_at             {"by", "at"}: somebody looked at the species sheet beside its reference. The world queue grows a
                        tree whose sheet is not marked, then holds it ("not looked at yet") until it is.
The forge paints the leaf and blossom cards (Pillow) before Blender is started, for the kinds and seasons the grower's own
painter does not draw (needles, scale sprays, fronds, blossom, autumn colour, fruit), or uses William's own leaf card
(numbers.leaf_image). `python -m forge.threed.trees sheet <species>` makes the sheet: three seeds in every season it has,
beside its reference.
"""
from __future__ import annotations

import importlib.util
import json
import logging
import sys
import time
from datetime import datetime
from pathlib import Path

from .env import RigEnv, run_blender

log = logging.getLogger("forge.threed.trees")
SHIPPED = Path(__file__).with_name("species")

# number -> (plain words, smallest, largest, step)
SLIDERS: dict[str, tuple[str, float, float, float]] = {
    "height": ("height, roots to the top of the crown (m)", 2, 40, 0.5),
    "trunk_radius": ("trunk radius at chest height (m)", 0.05, 2.0, 0.05),
    "fork_height": ("where the heavy limbs leave the trunk (m)", 0.5, 12, 0.25),
    "limbs": ("heavy low limbs", 1, 12, 1),
    "crown_centre_z": ("height of the crown's middle (m)", 1, 30, 0.25),
    "crown_radius": ("crown width, to the side (m)", 0.5, 20, 0.25),
    "crown_half_height": ("crown half-height (m)", 0.5, 20, 0.25),
    "crown_floor": ("no leaves below (m)", 0, 20, 0.25),
    "masses": ("separate masses of leaf in the crown", 1, 60, 1),
    "attractors": ("how finely the crown is filled", 500, 15000, 100),
    "step": ("length of one piece of twig (m)", 0.1, 1.0, 0.05),
    "reach": ("how far a twig sees free room (m)", 1, 10, 0.25),
    "close": ("room counts as taken within (m)", 0.1, 2, 0.02),
    "twig_radius": ("twig radius (m)", 0.005, 0.08, 0.001),
    "pipe": ("pipe-rule exponent (how fast limbs thin)", 1.5, 3.5, 0.05),
    "cards_per_twig": ("leaf cards per twig", 1, 10, 1),
    "whorls": ("level whorls of limbs (tiers; 0 = from the gap)", 0, 14, 1),
    "limbs_per_whorl": ("limbs at each whorl (tiers)", 2, 9, 1),
    "stems": ("trunks from the ground (multi_stem)", 1, 9, 1),
    "weep": ("how far the strands hang (weeping, m)", 0, 10, 0.25),
    "fluting": ("grooves in the foot (share of the radius)", 0, 0.6, 0.02),
    "bark_peel": ("share of the bark peeling", 0, 0.8, 0.05),
}
CROWN_SHAPES = ("ellipsoid", "cone", "tiers", "columnar", "vase", "round_spreading", "weeping", "multi_stem")
PAINTED_KINDS = ("needle", "scale", "feather")       # leaf kinds the forge paints when the sheet has a crown_shape


def tree_form():
    """blender/tree_form.py (pure numpy; Pillow for the paintings), loaded from beside the grower."""
    mod = sys.modules.get("forge_tree_form")
    if mod is None:
        spec = importlib.util.spec_from_file_location("forge_tree_form", Path(__file__).with_name("blender") / "tree_form.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules["forge_tree_form"] = mod
        spec.loader.exec_module(mod)
    return mod


def looked_at(sheet: dict | None) -> dict | None:
    """{"by", "at"} when somebody has looked at this species beside its reference (BUILD 99's gate), else None."""
    la = (sheet or {}).get("looked_at")
    return la if isinstance(la, dict) and la.get("by") and la.get("at") else None


def seasons(sheet: dict) -> list[str]:
    return tree_form().seasons_of(sheet or {})


def game_trees(game_dir: Path | None) -> dict:
    """games/<id>/threed/trees.json: {"seasons": [...], "gate": true|false} (BUILD 99), {} when there is none."""
    if not game_dir:
        return {}
    p = Path(game_dir) / "threed" / "trees.json"
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except (OSError, ValueError):
        log.warning("trees: %s could not be read", p)
        return {}


def gate_on(game_dir: Path | None) -> bool:
    """Whether the world queue holds a grown tree until its species sheet is looked at (the game says, trees.json "gate")."""
    return bool(game_trees(game_dir).get("gate"))


def default_seasons(game_dir: Path | None) -> list[str]:
    """The seasons a game grows its trees in when a world-list entry does not say (games/<id>/threed/trees.json
    {"seasons": [...]}; the first is the one the game places). [] = the sheet's numbers only, as before."""
    return [str(x) for x in (game_trees(game_dir).get("seasons") or [])]


def paints_cards(sheet: dict, numbers: dict, look: dict) -> bool:
    """Whether the forge paints this tree's cards (a sheet without a shape, a season or a leaf picture grows as before)."""
    return bool(numbers.get("crown_shape") or (sheet or {}).get("season") or numbers.get("leaf_image")
                or look.get("blossom") or look.get("sprig_green") or look.get("fruit"))


def paint_cards(sheet: dict, numbers: dict, look: dict, out_dir: Path, tag: str, game_dir: Path | None = None) -> dict:
    """The leaf card (and blossom card) for one tree in one season: William's own leaf picture first (numbers.leaf_image),
    else painted here for the kinds the grower does not draw, else left to the grower. Returns {"leaf"?, "blossom"?}."""
    tf = tree_form()
    out = {}
    kind = str(numbers.get("leaf") or "heart")
    img = numbers.get("leaf_image")
    if img:
        cand = [Path(img)] + ([Path(game_dir) / img] if game_dir else []) + [Path(__file__).resolve().parents[2] / img]
        hit = next((c for c in cand if c.exists()), None)
        if hit is not None:
            out["leaf"] = str(hit)
        else:
            log.warning("trees: %s names a leaf picture that is not there (%s) — painted instead", tag, img)
    if "leaf" not in out and not look.get("bare") and (kind in PAINTED_KINDS or look.get("sprig_green") or look.get("fruit")):
        try:
            out["leaf"] = str(tf.paint_sprig(Path(out_dir) / f"{tag}_sprig.png", kind, green=look.get("sprig_green"),
                                             fruit=look.get("fruit"), fruit_share=float(look.get("fruit_share") or 0)))
        except ImportError:
            log.warning("trees: no Pillow here — the grower paints its own sprig for %s", tag)
    if look.get("blossom") and not look.get("bare"):
        try:
            out["blossom"] = str(tf.paint_blossom(Path(out_dir) / f"{tag}_blossom_card.png", str(look["blossom"])))
        except ImportError:
            log.warning("trees: no Pillow here — %s grows without its blossom", tag)
    return out


def sheets(game_dir: Path | None = None) -> list[dict]:
    """Every species sheet: the forge's own, then the game's (a game's sheet of the same name wins)."""
    found: dict[str, dict] = {}
    for folder, where in ((SHIPPED, "forge"), ((Path(game_dir) / "threed" / "species") if game_dir else None, "game")):
        if folder is None or not folder.is_dir():
            continue
        for p in sorted(folder.glob("*.json")):
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
            except ValueError:
                continue
            d.setdefault("name", p.stem)
            d["file"], d["where"] = str(p), where
            found[p.stem] = d
    return list(found.values())


def grow(env: RigEnv, out_dir: Path, sheet: dict | None, seed: int, bare: bool = False, name: str | None = None,
         views: int = 1, size: int = 360, samples: int = 16, minutes: float = 20, python: str | None = None,
         season: str | None = None, game_dir: Path | None = None) -> dict:
    """Grow one tree (in one season, BUILD 99). Returns {ok, glb, views, stats | error}."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    name = name or (sheet or {}).get("name") or "tree"
    tag = f"{name}_seed{int(seed)}" + (f"_{season}" if season and season != "summer" else "") + ("_bare" if bare else "")
    args = [str(out_dir), "--seed", str(int(seed)), "--name", name, "--views", str(int(views)), "--size", str(int(size)),
            "--samples", str(int(samples))]
    if bare:
        args.append("--bare")
    if sheet:
        numbers, look = dict(sheet.get("numbers") or {}), {}
        if season or sheet.get("season"):
            numbers, look = tree_form().for_season(sheet, season)
        body = {"name": name, "numbers": numbers}
        if paints_cards(sheet, numbers, look):
            body["_look"] = look
            body["_sprigs"] = paint_cards(sheet, numbers, look, out_dir, tag, game_dir)
            args += ["--tag", tag]
        sp = out_dir / f"{name}.sheet.json"
        sp.write_text(json.dumps(body, indent=1), encoding="utf-8")
        args += ["--sheet", str(sp)]
    elif season and season != "summer":
        args += ["--tag", tag]
    t0 = time.time()
    code, lines = run_blender(env, "grow_tree.py", args, minutes, log=log, python=python)
    g = out_dir / f"{tag}.glb"
    if g.exists() and g.stat().st_mtime >= t0 - 2:
        stats = next((ln[len("TREE "):] for ln in lines if ln.startswith("TREE ")), "")
        return {"ok": True, "glb": str(g), "views": sorted(str(p) for p in out_dir.glob(f"{tag}_*.png")), "stats": stats,
                "seconds": round(time.time() - t0)}
    tail = [ln for ln in lines if ln.strip()][-4:]
    return {"ok": False, "error": f"exit {code}: " + " / ".join(tail)[:600]}



# ------------------------------------------------------------------------------------------------ BUILD 99: the gate
def game_sheet_path(game_dir: Path, name: str) -> Path:
    return Path(game_dir) / "threed" / "species" / f"{name}.json"


def mark_looked_at(game_dir: Path, name: str, who: str, note: str = "") -> dict:
    """Mark a species as looked at beside its reference (Claude Fable or William, from 3D -> Trees). The game's own copy
    of the sheet carries the mark (the forge's sheet is copied there first when the game has none), so the forge's shipped
    sheets are never written. Returns the sheet as it is now."""
    if not who or not str(who).strip():
        raise ValueError("say who looked (a name)")
    have = {s["name"]: s for s in sheets(game_dir)}
    if name not in have:
        raise ValueError(f"there is no species sheet called {name!r}")
    sheet = {k: v for k, v in have[name].items() if k not in ("file", "where")}
    sheet["looked_at"] = {"by": str(who).strip(), "at": datetime.now().isoformat(timespec="seconds"),
                          **({"note": note} if note else {})}
    p = game_sheet_path(game_dir, name)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".part")
    tmp.write_text(json.dumps(sheet, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)
    log.info("trees: %s marked as looked at by %s", name, who)
    return sheet


def reference_of(sheet: dict, game_dir: Path | None = None) -> Path | None:
    ref = (sheet or {}).get("reference")
    if not ref:
        return None
    for c in [Path(ref)] + ([Path(game_dir) / ref, Path(game_dir) / "ref" / "trees" / ref] if game_dir else []):
        if c.exists():
            return c
    return None


def compose_sheet(sheet: dict, rows: list[tuple[str, list[Path]]], out: Path, reference: Path | None = None,
                  cell: int = 420) -> Path:
    """One picture: a row a season, three seeds each, and the reference beside them (or a box saying none is named yet)."""
    from PIL import Image, ImageDraw
    cols = max([len(r[1]) for r in rows] + [1])
    W, H = cell * (cols + 1) + 20, cell * len(rows) + 90
    im = Image.new("RGB", (W, H), (236, 236, 232))
    d = ImageDraw.Draw(im)
    d.text((14, 12), f"{sheet.get('name')} — {str(sheet.get('about') or '')[:150]}", fill=(30, 30, 30))
    la = looked_at(sheet)
    d.text((14, 32), ("looked at by " + la["by"] + " " + la["at"]) if la else "NOT LOOKED AT YET — mark it in 3D -> Trees once it reads as its species",
           fill=(20, 110, 40) if la else (170, 40, 30))
    d.text((14, 52), f"crown_shape: {(sheet.get('numbers') or {}).get('crown_shape') or 'ellipsoid (the old crown)'}"
                     f"   leaf: {(sheet.get('numbers') or {}).get('leaf') or 'heart'}", fill=(60, 60, 60))
    for r, (season, pics) in enumerate(rows):
        y = 80 + r * cell
        d.text((14, y + 4), season, fill=(30, 30, 30))
        for c, pic in enumerate(pics):
            try:
                t = Image.open(pic).convert("RGB")
                t.thumbnail((cell - 10, cell - 24))
                im.paste(t, (10 + c * cell, y + 20))
            except Exception:  # noqa: BLE001
                d.rectangle([10 + c * cell, y + 20, c * cell + cell, y + cell - 4], outline=(170, 40, 30))
                d.text((20 + c * cell, y + 40), "not grown", fill=(170, 40, 30))
    x = 10 + cols * cell
    if reference is not None:
        try:
            t = Image.open(reference).convert("RGB")
            t.thumbnail((cell - 10, H - 110))
            im.paste(t, (x, 80))
            d.text((x, H - 22), "reference: " + reference.name[:48], fill=(30, 30, 30))
        except Exception:  # noqa: BLE001
            reference = None
    if reference is None:
        d.rectangle([x, 80, x + cell - 10, 80 + cell - 10], outline=(170, 40, 30))
        d.text((x + 10, 100), "no reference photo named yet\n(sheet: \"reference\")", fill=(170, 40, 30))
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out)
    return out


def make_sheet(env: RigEnv, name: str, game_dir: Path | None, out_root: Path, seeds=(11, 12, 13), size: int = 420,
               samples: int = 24, python: str | None = None) -> dict:
    """The gate that was skipped (BUILD 99 part 1.5): the species in every season it has, three seeds each, beside its
    reference. Returns {ok, sheet, grown, failed}."""
    sheet = next((s for s in sheets(game_dir) if s["name"] == name), None)
    if sheet is None:
        raise ValueError(f"there is no species sheet called {name!r}")
    out = Path(out_root) / "trees" / "sheets" / f"{name}_{datetime.now():%Y%m%d-%H%M%S}"
    rows, failed = [], []
    for season in seasons(sheet):
        pics = []
        for seed in seeds:
            r = grow(env, out / season, sheet, seed, name=name, views=1, size=size, samples=samples, python=python,
                     season=season, game_dir=game_dir)
            if r["ok"] and r["views"]:
                pics.append(Path(r["views"][0]))
            else:
                failed.append({"season": season, "seed": seed, "error": r.get("error")})
                pics.append(out / "missing.png")
        rows.append((season, pics))
    pic = compose_sheet(sheet, rows, out / f"{name}_sheet.png", reference_of(sheet, game_dir), cell=size)
    return {"ok": not failed, "sheet": str(pic), "grown": sum(len(r[1]) for r in rows) - len(failed), "failed": failed}


def main(argv=None) -> int:
    """python -m forge.threed.trees sheet <species> [--game <id>]   ·   ... mark <species> --who "<name>" [--game <id>]"""
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] not in ("sheet", "mark", "list"):
        print(main.__doc__)
        return 2
    from .. import config as cfgmod
    from .env import from_cfg, out_root
    cfg = cfgmod.load()
    gid = argv[argv.index("--game") + 1] if "--game" in argv else cfgmod.default_game(cfg)
    game_dir = (cfgmod.path_of(cfg, "games") / gid) if gid else None
    if argv[0] == "list":
        for s in sheets(game_dir):
            la = looked_at(s)
            print(f"{s['name']:<20} {(s.get('numbers') or {}).get('crown_shape') or 'ellipsoid':<16} "
                  f"{'looked at by ' + la['by'] if la else 'not looked at'}")
        return 0
    if len(argv) < 2:
        print(main.__doc__)
        return 2
    if argv[0] == "mark":
        who = argv[argv.index("--who") + 1] if "--who" in argv else ""
        from . import world
        print(world.sheet_looked_at(cfg, gid, argv[1], who)["message"])
        return 0
    r = make_sheet(from_cfg(cfg), argv[1], game_dir, out_root(cfg))
    print(json.dumps(r, indent=1))
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
