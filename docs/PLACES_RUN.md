# The overnight place build (`blender_build_all.bat`)

*BUILD 134, Claude Opus, 2026-12-04. Generic: nothing here names a game.*

**What it does.** It reads a game's register of places (`games/<game>/places/register.json`) and builds, one after another
in Blender on the processor, the structure of every place that is marked to build and has a script for its kind:
ground, floors, walls with real openings, roofs, stairs, rooms that connect. Structure only: no dressing, no people, no
look. Every place gets `out/places_run/<game>/<id>/`: `<id>.blend`, `<id>.glb`, `stage.json` (entrances, exits, spawns,
doors, rooms, the walkable area), `report.json`, five pictures and `contact.png`, stamped *greybox — structure only, not
the game*.

**Double-click `blender_build_all.bat`** to start it or to carry on. It needs no chat. Run twice, the second one says the
first is running and stops. A place that was being built when the PC stopped is built again once. A place that fails or
takes longer than 40 minutes is marked and skipped. When only places whose kind has no script yet are left, it waits ten
minutes and looks again, so a kind added later is picked up. To stop it after the place in hand, put a file called
`STOP` in `out/places_run/<game>/`.

**Where to look.** `out/places_run/<game>/PROGRESS.md` (also copied to the game's `Builds/BUILD_134_PROGRESS.md`):
the count by kind and state, the hours, what failed. `run_log.txt` beside it has one line a place. The proofs' sheets (one
a kind) are in `out/places_run/<game>/proofs/`.

**Kinds.** `forge/threed/blender/kinds/kinds.json` says which script builds which kind (`"<kind>"` or
`"<kind>:<variant>"`). The scripts share `_common_v1.py` (geometry, the shelf's real surfaces, the checks, the pictures,
the export). **A script the run is using is never edited**: a new version is a new file (`house_v2.py`, `_common_v2.py`)
and a new pointer in `kinds.json`. Written so far: `roadside_service_v1`+`v2`, `house_v1`, `underground_v1`+`v2`, `buildings_v1` (civic, industry, military, one_of_a_kind),
`show_cave_v1` (underground:show_cave), `open_land_v1`.

**Checks on every place** (BUILD 134 Part 3): scale against a person 1.75 m tall (doors 2.0–2.2 m, stair rise 0.15–0.20 m,
counters), floor on both sides of every door, a walkable grid on every level with every entrance, exit and spawn on one
walkable piece, rays up from every room that must meet a roof, nothing under the ground, the triangle budget, and loose
pieces (the forge's own piece-finding with a place's rule of support: on the ground, or touching what is).

**Priority.** The run never waits for a Blender turn and runs at normal priority; it renders its pictures with Cycles on
the CPU, so the graphics card stays with the art queue. If the two get in each other's way, the art queue is the one that
waits (`art.pause`).

**Commands.** `python -m forge.placesrun run|status|recheck|sheet <id>` (`--game`, `--only id,id`, `--once`,
`--retry-failed`, `--minutes`). `forge/threed/blender/start_detached.py` lets a session start the .bat in its own window
through `blender.run`.
