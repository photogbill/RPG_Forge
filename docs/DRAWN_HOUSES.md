# Drawn houses: a building from a drawing, built in Blender

A picture-to-3D model is one sealed lump. A **drawn house** is built from a plan: wings, walls, openings and roofs in
metres, written as a JSON file. Its windows are real holes with glass in them, its walls have thickness and an inside,
its doors are where the drawing puts them, and its objects are kept apart and named, so a later build can lift the roof
and walk in. The report gives every door, window and post back in the drawing's own frame, so a map can be laid round it
to the centimetre.

## The files

| file | what it is |
|---|---|
| `forge/threed/drawn_house_model.py` | the geometry, pure Python (no Blender): drawing in, polygons and the report out |
| `forge/threed/blender/drawn_house.py` | Blender: the polygons as named meshes, shelf surfaces, bevels, the .glb, the pictures |
| `forge/threed/drawn_house_review.py` | the model to Review & approve as a try (the forge's checks, then a waiting try) |
| `tests/test_drawn_house.py` | the geometry's tests (plain asserts; run with pytest or `python tests/test_drawn_house.py`) |
| `games/<game>/houses/<id>.drawing.json` | a game's drawings |

## Run it

From the forge's connector or the Workbench:

    blender.run {script: forge/threed/blender/drawn_house.py, profile: buildings,
                 args: ["--drawing", "games/<game>/houses/<id>.drawing.json", "--out", "out/drawn_houses/<id>/try1"]}

Add `"--game", "<game>", "--world-id", "<world list id>", "--who", "<your name>"` to send it to Review & approve as a try
(never approved, never delivered). Add `"--beside", "<another .glb>", "--beside-size", "w,d"` for a picture of the house
next to another model at the same scale, fitted the way the game fits a delivered model (its longest ground side).
Camera settings for the pictures: `--yaw 10 --pitch 35 --fov 26 --dist 24` (the defaults; give your game's own).

Just the numbers, no Blender: `python forge/threed/drawn_house_model.py <drawing>` prints the box, triangles, materials
and objects.

What it writes in `--out`: `<id>.glb`, `<id>.blend`, `<id>_report.json` (also `report.json`), and pictures:
`plan_top.png`, `game_camera.png` (the whole house at the game camera's pitch, yaw and lens), `game_camera_near.png`
(the same at the camera's own distance: what a player sees), `south.png`, `east.png`, `north.png`, `west.png`,
`beside.png` (if asked) and `night.png` (dark; a warm lamp in each room the drawing lists and one lamp of the drawing's
`night.hers_colour` inside the opening it marks `"hers": true`).

## The frame

x east, y south, z up, metres. The .glb is glTF +Y up with the drawing's +y (south) on glTF +Z, so at turn 0 the house's
south faces the map's south. Its origin is the middle of its ground box, on the floor; the report's
`origin.model_origin_in_drawing` is that point in the drawing's frame (drawing point = model point + it). The box leaves
out what `export.leave_out_of_box` names (a mast).

## What a drawing holds

```json
{
 "id": "my_house",
 "wings": [
  {"id": "west_wing", "shape": {"poly": [[-13, -9], [-8.4, -9], [-8.4, 5], [-10.7, 9], [-13, 5]]},
   "walls": {"thickness": 0.6, "names": {"north": 0, "east": 1, "point_se": 2, "point_sw": 3, "west": 4},
             "plinth": {"height": 1.4, "batter_deg": 12, "surface": "fieldstone"},
             "cladding": {"surface": "timber"}, "inside": "timber"},
   "floors": [{"z": 0.15, "surface": "floor_stone"}, {"z": 3.2, "axis": "y", "to": 1.0, "surface": "floor_timber"}],
   "roof": {"kind": "mono", "high": {"y": -9, "height": 7.0}, "low": {"y": 5, "height": 4.2}, "overhang": 0.45,
            "surface": "solar", "edge": "bronze"}},
  {"id": "curve", "shape": {"arc": {"centre": [16, 0], "r_in": 9, "r_out": 14.5, "from_deg": 218, "to_deg": 142, "segments": 10}},
   "walls": {"thickness": 0.45, "faces": {"inner": {"plinth": {"height": 0.3, "batter_deg": 0}}}},
   "roof": {"kind": "mono", "low": {"face": "inner", "height": 3.2}, "high": {"face": "outer", "height": 5.4},
            "overhang_inner": 0.6, "overhang_outer": 0.3, "surface": "solar"}},
  {"id": "link", "shape": {"link": {"from_x": -8.4, "y": [1.5, 6.5], "to": {"wing": "curve", "face": "outer"}}},
   "walls": {"kind": "glass", "kerb": 0.3, "posts_m": 1.3}, "roof": {"kind": "glass", "height": 3.0, "bars_m": 1.3}}
 ],
 "openings": [ ... ], "towers": [ ... ], "porches": [ ... ], "rooms": [ ... ],
 "surfaces": { ... }, "detail": {"bevel": 1.6}, "export": {"triangle_budget": 70000, "leave_out_of_box": ["mast"]}
}
```

**Wings.** A `poly` wing's faces are its edges in order (0 = first point to second); name them with `walls.names`.
An `arc` wing is built as straight segments; angles run from +x toward +y (90 is south); its faces are `outer` and
`inner` (one per segment, 1 at the `from` end), `end_from` and `end_to`. A `link` wing runs east from `from_x` between
two lines of y until it meets another wing's face, cut to that face's segments. **A face that lies on an earlier wing's
face has no wall of its own there** (the first wing keeps the shared wall), so list the solid wings first.

**Walls.** `thickness`; `plinth` {height, batter_deg, surface} (a battered plinth stands out by height × tan(batter) at
the ground, flush at its top); `cladding.surface` above it; `inside` for the inner skin; `faces` to change any of these
on one face (`"inner"`, `"end_from"`, or one segment as `"outer#3"`). `"kind": "glass"` makes a glass wall: a stone kerb,
steel posts at `posts_m` centres, glass between, a steel head. The top of every wall follows its roof.

**Roofs.** `mono` (a plane between a `high` and a `low` line of constant x or y, or for an arc wing between its `inner`
and `outer` faces; carried on past the low line over anything beyond it), `flat` {height}, `glass` {height, bars_m}.
`overhang` (or `overhang_inner`, `overhang_outer`, `overhang_ends` on an arc), `thickness`, `surface`, `edge` (the fascia),
`under` (the soffit).

**Openings.** `{"wing", "face", "at", "kind", "sill", "width", "height"}`. `at` is metres along the face from its start,
`{"x": v}` or `{"y": v}` (where that line crosses the face), or `"middle"`; on an arc face give `"seg": n`, or
`"segments": [..] | "all"` with `"post"` to repeat it on each segment at the segment's width less `post` at each end;
`"x_from"`/`"x_to"` give a span. Kinds: `glazed`, `band`, `embrasure` (`splay_in_m`: wider inside by twice it), `slit`,
`door` (`side_lights`, `leaf`), `garage`, `doorway` (an open way through). `"under_roof": 0.2` lowers the sill (not below
`min_sill`) where the roof would cut the top. `"seat"` puts a window seat inside. `"hers": true` marks the opening the
night picture lights in its own colour. An opening that does not fit its face is refused, not squeezed.

**Towers.** `centre`, `radius` (at the top), `height`, `batter_deg` (wider at the ground), `wall`, `segments`, `slits`
(climbing a quarter-turn each from `first_slit_deg`), `cap` `dome` | `flat`, `cap_surface`, `slot_m` and `slot_deg` (a
shutter slot from rim to crown), `mast_m`.

**Porches** (on an arc wing's inner side): `depth`, `deck_z`, `post_r`, `post_m`, `"roof": "pergola"` with `high` at the
wall and `low` at the posts, `pergola` {w, d, centres}, `step`.

**Rooms** are for the report only (not built): a name and segments of an arc wing, a polygon, or a wing cut by `from`/`to`.

**Surfaces.** Each name → a Libraries shelf set (`"shelf": "polyhaven/<id>"`, `second` if the first is missing),
`tile_m`, `tint` (sRGB: the surface's average colour; its light and dark are kept), `tint_level`, `upkeep` (the house
kit's weathering), `metal`, `rough`; or a plain `rgb`; or `"glass": true` (named `glass`, the plan compiler's word, so
the engine can dress it like a stage's glass); or `"solar": true` (a picture made by the script: one slot per roof,
`high` colour at each roof's high edge running to `low`, panels `panel_m` with dark `joint_m`, cells `cell_m`).
`same_as` shares another surface's material. A shelf set that is missing is said in the report, never swapped.

## Before you hand it on

1. The report's box against what you meant (it counts overhangs and batters; `box.walls_only` is the footprint alone).
2. `triangles` within `export.triangle_budget`; `materials_in_model` within your limit.
3. The checks the Review try carries (sits level, loose pieces, blank glass).
4. The pictures, from the game's own camera. The numbers never decide; the pictures do.

## Dressing (the "dress" section)

Walls and roofs alone make a diagram of a house. A drawing's optional `"dress"` section adds what makes it read as built:
`buttresses`, `battens`, `surrounds`, `mullions`, `roof_frames`, `roof_ribs`, `chimneys`, `portals`, `cutwaters`,
`skylights`; and a tower may carry a `gallery`, a `lantern_m` (a glazed storey that lifts the dome), a `dome_over` and an
`array` on its mast. Each is placed by the drawing's own numbers. The geometry is `forge/threed/drawn_house_dress.py`
(pure Python, no `bpy`); its header lists every key. Masonry goes to `walls_dress` (bevelled), small trim to `trim`.
What a first build usually lacks, in the order it shows from a high camera: a roof with an edge and a frame; a tower with
a crown; an entrance that is an event; stone that rises above head height on the closed sides; relief on flat cladding.
A house may also carry its own site: `dress.site` holds `paving` (a polygon, or a straight path at an angle round a centre),
`rings` (a paved annulus) and `pools` (a round raised pool: stone rim, floor, water in the tool's glass). `benches` stand
where the drawing puts them. A solar surface with `"sweep": "y"` and a `sweep_range` lays one run of colour across every
roof instead of one per roof; an arc roof may be laid in more facets than its walls (`roof.segments`).

## The inside as a stage (BUILD 123)

A drawn house can be walked inside. The game's adapter writes a place plan from the drawing (`games/<game>/places/make_<house>.py`) using this module's own `compile_wings`, `resolve_openings`, `_face_walls`, `miter` and `roof_height_fn`, so the inside stands on the outside's lines. Its walls are the stage compiler's `poly` solids (`forge/threed/blender/build_stage.py`, BUILD 123): an upright prism over any polygon, its top level (`h`) or sloped per corner (`tops`). A drawing may carry `partitions` (inner walls with a door; ignored by the outside) and `stage` (what the inside reads beyond the house: a stair, a stage-only door, the exterior report it is checked against).

## Pieces, ridges, board direction, pictures (BUILD 128)

- **`pieces`** (`forge/threed/drawn_house_pieces.py`, pure geometry): things a game lights, hides or swaps on their own, each its own named object. `glazed_rooms` (a small glazed room on a roof: curb, corner posts, glass, roof slab), `masts` (a three-legged lattice, tapering, with rungs; `vane`, `aerials`; object `mast` so `leave_out_of_box` finds it), `hatches` (a sloping cellar hatch against a face: curb, two steel leaves), `shutters` (for every window on the named faces no wider than `max_width`, twice: `shutters_shut` and `shutters_open`; a game shows one), `lamps` (`light_<id>`), `cameras` (`camera_<id>`), `canopies` (a flat porch roof on posts). The report gains `pieces` and `shutters`. Test: `tests/test_drawn_house_pieces_b128.py`.
- **A gable** is two `mono` wings sharing their high line, each roof with `"ridge": true` (no overhang past the high line, so the slabs meet and do not cross).
- **A mono roof takes its own `surface`.** Only `"solar"` uses the solar atlas (before this, every mono roof was solar).
- **`"uv_turn": 90`** on a surface turns its picture a quarter turn (boards running the other way).
- **`"pictures": {"hide": [object names]}`** leaves objects out of the pictures. The model keeps them (e.g. one of two shutter states).
- Review's "loose pieces" check holds back a house with pieces, by design. The approver decides.
- **Pillow for Blender's own Python** (the "blank glass" check needs it): `blender_site.bat` (`tools/blender_site.py`) fetches the pinned wheel (Pillow 12.0.0, cp313 win_amd64, md5 in the script; licence MIT-CMU) into `_xfer/blender_site_dl/` and unpacks it into `local/blender_site/`, which `profile_boot.py` puts on Blender's path. Nothing goes into Blender's install, C: or a user folder. Check: `blender.run` with `forge/threed/blender/site_check.py`.
