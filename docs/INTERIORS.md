# Interiors: rooms measured and furnished (BUILD 100)

The outdoor dresser (`forge/threed/dresser.py`) keeps every floor clear on purpose. Rooms are the interior dresser's.

## The measure (`forge/threed/areacheck_dressing.py`, the areas board)
- A building's `rooms` (the plan) are interior zones; a place's rules may also cut rooms of their own:
  `"rooms": [{"id": "academy_foyer", "in": "academy", "rect": [x, y, w, h], "kind": "civic"}]`. Each room is measured by
  `interior_<kind>` (shop, home, bar, workshop, workroom, civic) in `forge/threed/area_rules.json`.
- The furniture a plan builds as solids (a booth, a counter, a bed: `h` ≤ 2.4 m inside a room) bounds a room's emptiness.
- Indoors nothing is a fence: a "drawer wall" counts as a thing.
- `"measure_state": "peace_a"`: things carrying `states` are measured in that state only.

## The interior dresser (`forge/threed/interiors.py`)
    python -m forge.threed.interiors dress <place> --places games/<id>/places --kit games/<id>/dressing/interiors/<town>.json
           --rules-game games/<id>/area_rules.json --wanted games/<id>/wanted_3d [--seed N] [--tries K]

The kit lists things with a `room`, a `role` and a `box_m`:

| role | laid |
|---|---|
| fixed | where the kit says (`at`: [x, y], a solid's id, or `anchor:<name>`; `off` shifts it; `places` for several) |
| wall · wall_high · corner | back to a wall facing in · hung (`z`) · into a corner; `near` picks the wall spot nearest a point |
| centre · aisle · aisle_end · rows · front · front_wall | free-standing · a shop's gondola · its end cap · a classroom's desks facing its front · the teacher's end |
| yard · yard_wall | a house's back or front yard, in the open or against a wall or fence |

Kept clear: anchors, doors, one walk (a tree from the doors to every anchor in a room), the openings between walled rooms,
the postcard's sight line to the hero thing (low things may stand in it), the plan's things and the solids not stood for.
`stands_for`: the plan solids a model replaces — the stage drops them once the model is delivered (`place.py`).
`states` / `alt`: a thing of some states only; alternates share one spot. `crowd`: booths, desks, lockers (not repeats).
`fill_repeat`: a plain thing (a shelf, a crate) may be laid twice in a view to fill a room; anything else once.
`--tries K` lays seeds from `--seed` and keeps the one whose rooms pass best (still repeatable).

## Two helpers
- `forge/threed/footprints.py`: what a delivered model really covers once the game fits it, and which two overlap.
- `forge/threed/not_metal.py`: models the image-to-3D step marked metal though their words name none (a corduroy couch,
  a cow) — `scan` lists them, `fix` takes the metal off one (written beside it). The queue's hook belongs after the glass
  fix in `world._put_right`.
