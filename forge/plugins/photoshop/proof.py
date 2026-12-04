"""photoshop_proof.bat — the real run of the Photoshop bridge, by the person, on this computer (BUILD 116 Part 2).

What it does, asking before each part (Enter = yes):
  1. switches the bridge on (it is you running this, so you are not using Photoshop yourself)
  2. asks once for Photoshop's licence line if your tool register has none (handoff_tool_add's question)
  3. talks to Photoshop through COM and prints its version
  4. a clean cut-out of one real picture from Review: Photoshop's Select Subject and the Studio's cutout, side by side
  5. reads your Actions; you pick one; it runs over copies of three real pictures
  6. switches the bridge off again, or leaves it on so Claude can drive Photoshop (photoshop.edit)
Painting and fixing are Claude's work through the connector, not yours.
Everything lands in Art -> Review & approve. Every step is logged (logs/forge_<date>.log) and nothing is deleted.
"""
from __future__ import annotations

import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

from forge import config as cfgmod
from forge import roundtrip
from forge.log import get
from . import driver

log = get("photoshop")


def say(s=""):
    print(s, flush=True)
    if s:
        log.info("proof: %s", s)


def yes(q: str) -> bool:
    a = input(q + " [Y/n] ").strip().lower()
    return a in ("", "y", "yes")


def recent_pictures(cfg, n=400) -> list[dict]:
    """The newest finished picture jobs made for a wanted item (what Review & approve shows), newest first."""
    done = cfgmod.path_of(cfg, "jobs") / "done"
    names = sorted((p.name for p in done.glob("2*.json")), reverse=True)[:n]
    out = []
    from forge.handoff import find_main
    for nm in names:
        try:
            j = json.loads((done / nm).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if j.get("tombstone") or j.get("type") in ("roundtrip_in", "ps_action", "ps_layers"):
            continue
        main = find_main(cfgmod.path_of(cfg, "out") / j["id"], j)
        if main is not None and main.suffix.lower() == ".png":
            out.append({"id": j["id"], "name": j.get("name"), "type": j.get("type"), "main": main})
    return out


def newest_model_try(cfg, gid):
    from forge.suite import threed
    w = threed.review_list(cfg, gid).get("waiting") or []
    for t in w:
        if t.get("kind") in ("prop", "building"):
            return t["id"], t.get("who_name")
    return (w[0]["id"], w[0].get("who_name")) if w else (None, None)


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    cfg = cfgmod.load()
    from forge.log import setup
    setup(cfgmod.path_of(cfg, "logs"))
    from forge.suite import settings
    gid = cfgmod.default_game(cfg)
    who = settings.identity()
    say("The Photoshop bridge — the real run (BUILD 116).")
    if not who or settings.is_assistant(who):
        say("Say who you are in the Workbench first (top right), then run this again.")
        return 1
    try:
        tool = roundtrip.tool_record(cfg, "photoshop")
    except roundtrip.RoundTripError as e:
        say(str(e)); return 1
    if not tool["exe"]:
        say("Photoshop is not where forge/tools/registry.json looks (2026, then 2025). Nothing done."); return 1
    say(f"Found {tool['name']} at {tool['exe']}.")

    # 1 the switch
    if not driver.is_on(cfg):
        if not yes("1. Switch the Photoshop bridge ON now (the forge will drive Photoshop until step 6)?"):
            say("Left off. Nothing else is done."); return 0
        driver.set_switch(cfg, True, who)
    say("1. The bridge is ON.")

    # 2 the licence line
    from forge import handoff
    if tool["licence_key"] not in handoff.load_tools():
        say(f"2. Your tool register has no line for \"{tool['licence_key']}\" yet. Pictures you edit in it carry that line.")
        name, ver = tool["licence_key"].rsplit(" ", 1) if " " in tool["licence_key"] else (tool["licence_key"], "")
        handoff.ask_tool(name=name, version=ver)
    else:
        say("2. Photoshop's licence line is on file.")

    # 3 COM
    try:
        st = driver.status(cfg)
    except driver.PhotoshopError as e:
        say(f"3. Photoshop could not be driven: {e}"); return 1
    say(f"3. Photoshop answered through COM: {st.get('name')} {st.get('version')}, {st.get('documents')} document(s) open.")

    pics = recent_pictures(cfg)
    # 4 the cut-out
    if pics and yes(f"4. A clean cut-out of '{pics[0]['name']}' ({pics[0]['id']}) — Photoshop's and the Studio's?"):
        src = pics[0]["id"]
        for job in ({"type": "ps_alpha", "name": f"{src[:40]}_ps_alpha", "batch": "proof/photoshop", "source_job": src, "game": gid},
                    {"type": "studio_cutout", "name": f"{src[:40]}_studio_cutout", "batch": "proof/photoshop", "source_job": src,
                     "args": ["--person", "person"], "game": gid}):
            try:
                jid = roundtrip.run_own_job(cfg, job, wait=1800)
                say(f"   {job['type']}: done -> {jid} (Review & approve)")
            except Exception as e:  # noqa: BLE001
                say(f"   {job['type']}: FAILED — {e}")

    # 5 his Action over a folder
    if yes("5. Read your Actions and run one over copies of three real pictures?"):
        try:
            sets = driver.action_sets(cfg)
        except driver.PhotoshopError as e:
            sets = []
            say(f"   could not read them: {e}")
        flat = [(s["set"], a) for s in sets for a in s["actions"]]
        for i, (s, a) in enumerate(flat, 1):
            say(f"   {i:3d}. {s} → {a}")
        pick = input("   Which number? (Enter = skip) ").strip()
        if pick.isdigit() and 1 <= int(pick) <= len(flat):
            s, a = flat[int(pick) - 1]
            folder = cfgmod.path_of(cfg, "out") / "photoshop" / "proof_folder" / f"{datetime.now():%Y%m%d-%H%M%S}"
            folder.mkdir(parents=True)
            for p in pics[1:4] or pics[:3]:
                shutil.copyfile(p["main"], folder / f"{p['id'][:40]}.png")
            try:
                jid = roundtrip.run_own_job(cfg, {"type": "ps_action", "name": f"{a} over proof folder", "batch": "proof/photoshop",
                                                  "folder": roundtrip._rel(cfg, folder), "set": s, "action": a, "game": gid}, wait=3600)
                say(f"   your Action ran: {jid} (Review & approve; the folder was {folder})")
            except Exception as e:  # noqa: BLE001
                say(f"   the Action FAILED — {e}")

    # 7 off
    if yes("6. Switch the Photoshop bridge off again? (Say n to leave it on so Claude can work in Photoshop.)"):
        driver.set_switch(cfg, False, who)
        say("6. Off.")
    say("Done. Everything above is in Art -> Review & approve; this window's lines are in logs/forge_<date>.log.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
