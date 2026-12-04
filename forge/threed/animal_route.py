"""Animals that move (BUILD 102 part 3): an animal body already made gets the skeleton and motions of its kind's pack
animal - fitted inside it in Blender on the processor (blender/animal_rig.py), measured from the file it writes
(animal_check), judged against the pack animal's own clips (blender/animal_pack_baseline.py), and sent to Art -> Review &
approve beside its still figure. Nothing is painted, nothing is remade, the graphics card is never asked for.

    python -m forge.threed.animal_route move <id> [<id> ...] [--game <id>] [--who "<name>"]
    python -m forge world-fix animals-move <id> [<id> ...]                     (the same, from the approvals command)

The five motions every animal must carry: stand, walk, run, strike, fall. An animal whose five pass is sent on with
every other clip that also passes (a clip that fails is left out of the file and named in its sheet). One whose five do
not all pass is held with the numbers - its still figure stays as it is - never retried in a loop: the daily redo
reads `motion_hold` as a hold with reasons (BUILD 99 part 2's rule).
"""
from __future__ import annotations

import json
import logging
import shutil
import sys
from pathlib import Path

from . import animal_check, animal_floor, animal_library
from .meshio import Glb

log = logging.getLogger("forge.threed.animal_route")
REQUIRED = ("stand", "walk", "run", "strike", "fall")
TAIL_CALM = 0.4          # a second fit with the tail swinging less, when the first tears (a tail grown onto a leg)


def pack_dir(cfg: dict | None, root: Path) -> Path:
    t = (cfg or {}).get("threed") or {}
    p = Path(t.get("animal_library") or (root / "local" / "libraries" / "quaternius_animals"))
    return p if p.is_absolute() else root / p


def _score(m: dict) -> tuple:
    c = m.get("clips") or {}
    req = sum(1 for k in REQUIRED if (c.get(k) or {}).get("ok"))
    allp = sum(1 for x in c.values() if x.get("ok"))
    worst = max([x.get("stretch_share") or 0 for x in c.values()] or [0])
    return (req, allp, -worst)


def baseline(env, cfg, root: Path, src: str, gltf: Path, out_root: Path, python=None) -> dict | None:
    """The pack animal's own clips, measured once and kept (out/3d/animal_baselines/<animal>.json)."""
    from .env import run_blender
    d = out_root / "animal_baselines"
    js = d / f"{src}.json"
    if js.exists():
        return json.loads(js.read_text(encoding="utf-8"))
    d.mkdir(parents=True, exist_ok=True)
    glb = d / f"{src}.glb"
    code, lines = run_blender(env, "animal_pack_baseline.py", ["--pack", str(gltf), "--out", str(glb)], 15, log=log, python=python)
    if not glb.exists():
        log.warning("the pack animal %s could not be written as a baseline (exit %s); clips are judged by the plain limits", src, code)
        return None
    m = animal_check.measure(glb)
    js.write_text(json.dumps(m, indent=1), encoding="utf-8")
    return m


def fit_one(env, cfg, root: Path, e: dict, body: Path, out: Path, python=None, title: str = "") -> dict:
    """Fit, measure, and (if the five do not pass) fit once more with a calmer tail; keep the better. Never raises."""
    from .env import run_blender
    src, why = animal_library.source_for(e)
    if not src and animal_library.kind_of(e) in BIRDS:
        return bird_one(env, cfg, root, e, body, out, python=python, title=title)
    if not src:
        return {"ok": False, "why": [why], "held": True}
    pdir = pack_dir(cfg, root)
    gltf = (pdir / "glTF" / f"{src}.gltf") if (pdir / "glTF").is_dir() else (pdir / f"{src}.gltf")
    if not gltf.exists():
        return {"ok": False, "why": [f"the animal pack is not on the shelf ({gltf})"], "held": True}
    if not body.exists():
        return {"ok": False, "why": [f"its body is not there ({body})"], "held": True}
    out.mkdir(parents=True, exist_ok=True)
    base = baseline(env, cfg, root, src, gltf, out.parents[3] if len(out.parents) > 3 else out, python)
    tries = []
    for tail in (1.0, TAIL_CALM):
        tgt = out / f"{e['id']}_moves_tail{int(tail * 10)}.glb"
        code, lines = run_blender(env, "animal_rig.py", ["--pack", str(gltf), "--body", str(body), "--out", str(tgt),
                                                         "--tail", f"{tail}"], 20, log=log, python=python)
        held = next((ln[5:] for ln in lines if ln.startswith("HELD ")), None)
        if held:
            return {"ok": False, "why": [held], "held": True, "source": src}
        if not tgt.exists():
            tries.append({"tail": tail, "error": f"exit {code}: " + " / ".join(lines[-3:])[:400]})
            continue
        m = animal_check.measure(tgt, body=body, baseline=base)
        tries.append({"tail": tail, "file": tgt, "m": m})
        if all((m["clips"].get(k) or {}).get("ok") for k in REQUIRED):
            break
    good = [t for t in tries if "m" in t]
    if not good:
        return {"ok": False, "why": [t.get("error", "") for t in tries], "source": src}
    best = max(good, key=lambda t: _score(t["m"]))
    m = best["m"]
    final = out / f"{e['id']}_moves.glb"
    failing = [k for k, c in m["clips"].items() if not c["ok"]]
    req_fail = [k for k in REQUIRED if k in failing or k not in m["clips"]]
    shutil.copyfile(best["file"], out / f"{e['id']}_moves_all_clips.glb")
    g = Glb.load(best["file"])
    g.j["animations"] = [a for a in g.j.get("animations", []) if a.get("name") not in failing]
    g.save(final)
    fitrep = Path(str(best["file"])[:-4] + ".fit.json")
    fit = json.loads(fitrep.read_text(encoding="utf-8")) if fitrep.exists() else {}
    sheet = {"_comment": "Written by the forge's animal route (BUILD 102). speed = metres a second the ground passes under a "
                         "gait played in place, so its feet do not slide.",
             "source": src, "pack": animal_library.PACK_NAME, "credit": animal_library.CREDIT, "licence": "CC0-1.0",
             "kind": animal_library.kind_of(e), "tail_calm": best["tail"] < 1.0, "fit": fit,
             "motions": {k: {"seconds": c["seconds"], "loop": k in ("stand", "stand_2", "head_low", "eat", "walk", "run"),
                             **({"speed": c["ground_speed_mps"]} if c.get("ground_speed_mps") else {})}
                         for k, c in m["clips"].items() if c["ok"]},
             "left_out": {k: _why(m["clips"][k]) for k in failing}}
    (out / f"{e['id']}_moves.json").write_text(json.dumps(sheet, indent=1), encoding="utf-8")
    (out / f"{e['id']}_measure.json").write_text(json.dumps(m, indent=1), encoding="utf-8")
    strip = out / f"{e['id']}_strip.png"
    try:
        animal_check.strip(best["file"], strip, title=title or e["id"])
    except Exception as ex:  # noqa: BLE001
        log.warning("the strip could not be drawn: %s", ex)
    res = {"source": src, "moves": final, "sheet": out / f"{e['id']}_moves.json", "strip": strip, "measure": m,
           "left_out": sheet["left_out"]}
    if req_fail:
        return {**res, "ok": False, "why": [f"{k}: {_why(m['clips'].get(k) or {})}" for k in req_fail]}
    if ((cfg or {}).get("threed") or {}).get("animal_rest_moves", True):
        res["rest"] = rest_moves(env, e, final, sheet, out, m.get("shoulder_m"), base, python)
    return {**res, "ok": True}


BIRDS = ("bird", "hen", "chicken", "rooster")


def rest_moves(env, e: dict, final: Path, sheet: dict, out: Path, shoulder, base, python=None) -> dict:
    """BUILD 116: sit, lie, graze_step, the cat's own moves and the tails and ears at rest, keyed on the animal's fitted
    skeleton and put into its moves file only where they pass the floor measure. Never raises."""
    from . import animal_moves
    try:
        kind = animal_moves.kind_for(animal_library.kind_of(e) or "")
        r = animal_moves.add_rest_moves(env, final, out / f"{e['id']}_moves_rest.glb", kind, e["id"], shoulder, base,
                                        python=python)
    except Exception as ex:  # noqa: BLE001
        log.warning("rest moves for %s failed: %s", e.get("id"), ex)
        return {"ok": False, "why": str(ex)}
    if r.get("took"):
        shutil.copyfile(final, out / f"{e['id']}_moves_before_rest.glb")
        shutil.copyfile(r["file"], final)
        from .skinned import Skinned
        clips = Skinned.load(final).clips()
        for c in r["took"]:
            sheet["motions"][c] = {"seconds": round(clips.get(c, 0.0), 3),
                                   "loop": c in ("stand", "stand_2", "head_low", "eat", "walk", "run", "sit", "lie"),
                                   "keyed_by": "the forge" if c not in sheet["motions"] else "the pack, with tail and ears at rest"}
        sheet["rest_left_out"] = r.get("left_out", {})
        (out / f"{e['id']}_moves.json").write_text(json.dumps(sheet, indent=1), encoding="utf-8")
    return {"ok": bool(r.get("took")), "took": r.get("took", []), "left_out": r.get("left_out", {})}


def bird_one(env, cfg, root: Path, e: dict, body: Path, out: Path, python=None, title: str = "") -> dict:
    """A bird: the forge's own two-legged skeleton (blender/animal_bird.py), measured like the four-legged ones (two feet).
    The five it must carry: stand, walk, run, peck, fall."""
    from .env import run_blender
    if not body.exists():
        return {"ok": False, "why": [f"its body is not there ({body})"], "held": True}
    out.mkdir(parents=True, exist_ok=True)
    tgt = out / f"{e['id']}_moves_all_clips.glb"
    code, lines = run_blender(env, "animal_bird.py", ["--body", str(body), "--out", str(tgt), "--seed", e["id"]], 20,
                              log=log, python=python)
    held = next((ln[5:] for ln in lines if ln.startswith("HELD ")), None)
    if held or not tgt.exists():
        return {"ok": False, "why": [held or f"exit {code}: " + " / ".join(lines[-3:])[:400]], "held": True, "source": "forge bird"}
    m = animal_check.measure(tgt, legs=("Toe.L", "Toe.R"))
    fl = animal_floor.measure(tgt, clips=list(m["clips"]), feet=("Toe.L", "Toe.R"), carry={"stand": ("Toe.L", "Toe.R")})
    for c, f in fl["clips"].items():
        if c in m["clips"] and f.get("sink", 0) > animal_floor.SINK:
            m["clips"][c]["ok"] = False
            m["clips"][c]["through_floor"] = f["sink"]
    need = ("stand", "walk", "run", "peck", "fall")
    failing = [k for k, c in m["clips"].items() if not c["ok"]]
    final = out / f"{e['id']}_moves.glb"
    g = Glb.load(tgt)
    g.j["animations"] = [a for a in g.j.get("animations", []) if a.get("name") not in failing]
    g.save(final)
    sheet = {"source": "forge bird skeleton", "licence": "made by the forge", "kind": "bird",
             "motions": {k: {"seconds": c["seconds"], "loop": k in ("stand", "walk", "run"),
                             **({"speed": c["ground_speed_mps"]} if c.get("ground_speed_mps") else {})}
                         for k, c in m["clips"].items() if c["ok"]},
             "left_out": {k: _why(m["clips"][k]) + (f"; {m['clips'][k]['through_floor']*100:.1f}% through the floor"
                                                    if m["clips"][k].get("through_floor") else "") for k in failing}}
    (out / f"{e['id']}_moves.json").write_text(json.dumps(sheet, indent=1), encoding="utf-8")
    (out / f"{e['id']}_measure.json").write_text(json.dumps(m, indent=1), encoding="utf-8")
    strip = out / f"{e['id']}_strip.png"
    try:
        animal_check.strip(tgt, strip, frames=[("stand", 0.2), ("peck", 0.5), ("walk", 0.0), ("walk", 0.25), ("walk", 0.5),
                                               ("walk", 0.75), ("run", 0.3), ("fall", 1.0)], title=title or e["id"])
    except Exception as ex:  # noqa: BLE001
        log.warning("the strip could not be drawn: %s", ex)
    req_fail = [k for k in need if k in failing or k not in m["clips"]]
    res = {"source": "forge bird", "moves": final, "sheet": out / f"{e['id']}_moves.json", "strip": strip, "measure": m,
           "left_out": sheet["left_out"]}
    if req_fail:
        return {**res, "ok": False, "why": [f"{k}: {sheet['left_out'].get(k) or 'not made'}" for k in req_fail]}
    return {**res, "ok": True}


def _why(c: dict) -> str:
    if not c:
        return "not in the pack animal's clips"
    bits = []
    lim = c.get("limits") or {}
    for k in ("lift", "slide", "stretch_share"):
        if c.get(k) is not None and lim.get(k) is not None and c[k] > lim[k]:
            bits.append(f"{k.replace('_share', '')} {c[k] * 100:.1f}% (limit {lim[k] * 100:.1f}%)")
    if c.get("kind") == "gait" and c.get("legs_moving") not in (None, 4):
        bits.append(f"{c['legs_moving']} legs move")
    return "; ".join(bits) or "failed its measure"


def animals_move(cfg: dict | None, gid: str, ids: list[str], who: str, env=None, blender_python=None) -> dict:
    """Give motions to animals already made, from the body on disk. Each moving animal goes to Review & approve as a new
    try; its still figure's try stays where it is (whichever is approved later replaces the other in the game)."""
    from . import world
    from .env import from_cfg
    if not who:
        raise world.WorldError("say who you are first")
    env = env or from_cfg(cfg)
    bp = world.blender_python_of(cfg, blender_python)
    root = world.root_of(cfg)
    entries = {x["id"]: x for x in world.load(cfg, gid)[0]}
    moved, held, left = [], [], []
    for eid in [world.slug(i) for i in ids]:
        e, st = entries.get(eid), world.read_state(cfg, gid, eid)
        if e is None or not world.is_animal(e):
            left.append({"id": eid, "why": "not an animal on the list"}); continue
        if not st.get("model") or st.get("moves") not in ("none yet", "made", None):   # None: a still bird, straightened
            left.append({"id": eid, "why": f"not made as an animal yet ({st.get('state') or 'wanted'})"}); continue
        body = root / (st.get("model_still") or st["model"])
        out = world.item_dir(cfg, gid, eid) / "moves"
        r = fit_one(env, cfg, root, e, body, out, python=bp, title=e.get("name") or eid)
        rel = (lambda p: world._rel(cfg, p) if p else None)
        if r.get("ok"):
            st.update(model_still=st.get("model_still") or st["model"], model=rel(r["moves"]), sheet=rel(r["sheet"]),
                      motion_strip=rel(r["strip"]), moves="made", rig=f"pack:{r['source']}", motion_hold=None,
                      motions_left_out=r["left_out"])
            st.pop("motion_note", None)
            st.setdefault("history", []).append({"at": world._now(), "state": f"given motions ({r['source']})", "by": who})
            st["try"] = world.to_review(cfg, gid, e, st)
            moved.append({"id": eid, "source": r["source"], "left_out": r["left_out"]})
        else:
            st.update(motion_hold={"why": r.get("why"), "at": world._now(), "by": who,
                                   "strip": rel(r.get("strip")) if r.get("strip") else None})
            st.setdefault("history", []).append({"at": world._now(), "state": "motions held", "by": who})
            held.append({"id": eid, "why": r.get("why")})
        world.write_state(cfg, gid, eid, st)
    msg = (f"{len(moved)} animal{'s' if len(moved) != 1 else ''} given motions and sent to Art → Review & approve"
           + (f"; {len(held)} held with their numbers" if held else "") + (f"; {len(left)} left as they were" if left else "") + ".")
    return {"ok": not held and not left, "moved": moved, "held": held, "left": left, "message": msg}


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    if not a or a[0] != "move":
        print(__doc__); return 2
    from .. import config as cfgmod
    cfg = cfgmod.load()
    gid = a[a.index("--game") + 1] if "--game" in a else None
    who = a[a.index("--who") + 1] if "--who" in a else None
    ids = [x for i, x in enumerate(a[1:], 1) if not x.startswith("--") and a[i - 1] not in ("--game", "--who")]
    if gid is None:
        gid = cfgmod.default_game(cfg)
    if who is None:
        import os
        who = os.environ.get("FORGE_IDENTITY") or "the forge"
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    r = animals_move(cfg, gid, ids, who)
    print(json.dumps(r, indent=1, default=str))
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
