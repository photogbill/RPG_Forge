# Every area checked

`python -m forge areas check <place>` (or `forge_area` through the connector) writes `out/areas/<game>/<place>/report.md`.
Each line is **pass**, **flag** (with the things) or **not measurable** (with why) — never a pass by default.

| # | Check | How |
|---|---|---|
| 1 | Scale | each thing as placed (its plan box) against its kind's range; a door a person must duck through |
| 2 | Stretch | the plan box against the model's own proportions: fitted unevenly past 1.35× → re-fit or remake |
| 3 | Grounding | the delivered model's lowest point against its floor (rocks, trees, rubble may sink) |
| 4 | Clipping | footprints standing inside each other by more than 15% of the smaller |
| 5 | Sharpness | texture pixels a metre against the area's median and what the map camera needs |
| 6 | Repeats | (BUILD 97/98) |
| 7 | Dressing | (BUILD 97/98) |
| 8 | Delivered | nothing still a stand-in |
| 9 | The look | a look picture for every look profile the game lists |
| 10 | Finished | its people described, its signature, its music |

Not measured yet, and said so in every report: BUILD 79's look check on the pictures and the frame rate; the stage's own
ground heights. Limits: `forge/threed/area_rules.json → measured`, under the game's own file. Code:
`forge/threed/areacheck_more.py`.

## Check 9, finished: the look check and the frame rate

The game measures both on the PC with its own tools; the forge reads what they wrote (`forge/threed/area_look.py`,
through the game's adapter: `look_check_list`, `look_check_report`, `frame_rate_reports`).

- **The look holds:** every picture the game's look-check list names for this place was taken again in the newest run
  and none MOVED. Listed but never taken, or not listed: *not measured*, never a pass.
- **The frame rate:** the newest run on this place (Forward+, the default setting or above before Low; a painted 2D map
  of the same name does not count) against 60 frames a second at 1080p, or `area_rules.json` →
  `"measured": {"fps_budget": ..}`. A run older than 7 days is said to be old. The fight proofs count for their stage.

It joins `areas.check` when the waiting package `_xfer\waiting\2026-12-03_b131_p7_look_and_frame_rate` goes in
(the area-check files were held by another lane when it was written).
