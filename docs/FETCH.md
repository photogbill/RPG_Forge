# The pack downloader (`forge/fetch.py`, `fetch_assets.bat`)

Many CC0 assets at once from **Poly Haven** (textures, HDRI skies, models) and **ambientCG** (materials, HDRIs,
decals, models) onto the Libraries shelf (`library/`), each with its licence line — the shelf of BUILD 98, which took
one asset at a time (`python -m forge.library import polyhaven|ambientcg <id>`).

## How to use it

Double-click `fetch_assets.bat`. The first question:

1. **Everything the game may need** (recommended). The needs list is read, every entry is planned (each asset once,
   under the first entry that wants it; what is already on the shelf skipped), the total is shown in GB beside the free
   space, and after **Y** it all comes down in the list's order — the most useful first. Close the window whenever you
   like; choice 2 carries on.
2. **Carry on** with the last "everything" download (also retries what failed).
3. **Choose myself**: one site, one kind, one category or words.

The needs list is the game's own, `games/<id>/fetch/needs.json`, or — for a game without one — the forge's broad
default, `forge/fetch_needs_default.json`. An entry: `{"label", "source": "polyhaven"|"ambientcg", "kind":
"texture"|"material"|"hdri"|"model"|"decal", "category"` (Poly Haven's own) `, "words"` (all must match) `, "limit"`
(0 = everything that matches) `, "res"}`. Planning reads Poly Haven's file list for every asset it plans, so planning
a whole library takes some minutes. Command line: `python -m forge.fetch needs` then `python -m forge.fetch needs run`.

For choice 3 it asks: which site, what kind, a category (Poly Haven lists its own), words to match,
how many at most, which resolution. It then shows the plan — every asset, its size, what is already on the shelf — and
downloads only after **Y**. Running it again carries on where it stopped.

    python -m forge.fetch plan polyhaven --kind texture --category floor --limit 40 --res 2k
    python -m forge.fetch plan ambientcg --kind material --words "concrete" --limit 40 --res 2K --format PNG
    python -m forge.fetch plan list my_pack.json --res 2k        a list: [{"source": "polyhaven", "id": "brick_wall_001"}, …]
    python -m forge.fetch run <plan name>
    python -m forge.fetch status
    python -m forge.fetch credits                                 out/reports/CREDITS_ASSETS.md

A game keeps its own lists in `games/<id>/` (what one game needs is never in the forge).

## The rules it keeps

- **The sites' APIs only, never their web pages.** Poly Haven's terms forbid scraping the website; its API is free for
  any use, commercial included, and asks that a product using it credit Poly Haven and that every request carry a
  User-Agent naming the tool. `credits` writes the line for every Poly Haven asset on the shelf. ambientCG through its
  v3 API (`/api/v3/assets`).
- **A plan before any download**, with sizes. One file at a time, a pause between assets, three tries with a growing
  wait (the server's Retry-After on 429). Poly Haven's checksums and every file's size are checked.
- **Resumable.** Plans live in `library/_fetch/<name>.json`; a half file is `.part` and fetched again. A file named
  `STOP` in `library/_fetch/` stops it after the asset in hand.
- **Disk:** refused when the shelf's drive would have under 10 GB free afterwards.
- **Zips** (ambientCG) are unpacked only inside the asset's own folder; a zip that names a path outside is refused.
- Every asset: `library/<source>/<id>/` with `LICENCE.txt`, one line in `library/library.json` (`fetched_by` names the
  plan). Logs: `logs/fetch_<date>.log`.

## Texture maps

Poly Haven textures come as `<id>_colour|normal|roughness|height|ao|arm_<res>.<png|jpg>` — the normal is OpenGL's
(`nor_gl`), which Godot and Blender use. ambientCG's zips keep their own names (`_Color`, `_NormalGL`, `_Roughness`,
`_Displacement`, `_AmbientOcclusion`).

Tests: `tests/test_fetch.py` (a stand-in of both APIs on this machine; the real sites are never called by a test).

## Packs downloaded by hand (packs_intake.bat)

Sites with no API, or packs fetched in a browser (Kenney, Quaternius, texture.ninja, any other free pack), go in
`local\downloads_in\`, as zips or as folders already unpacked. `packs_intake.bat` takes each one:

- **The licence is read from the pack** (License.txt, LICENSE, COPYING, readme). CC0, public domain, CC-BY 4.0 and MIT
  are taken; CC-BY gets a credit line. Anything non-commercial is held. A pack with no licence file is shelved only
  if it comes from a site whose own terms say everything there is CC0 (Kenney, Quaternius, texture.ninja); otherwise
  it is held.
- **Held** packs move to `local\downloads_in\_held\` with a `.WHY.txt` beside them. **Shelved** zips move to
  `local\downloads_in\_done\`. Nothing is deleted.
- Each pack is one shelf entry, `library\<source>\<pack id>\` with `LICENCE.txt`, unpacked only inside its own
  folder (a zip that names a path outside it is refused).
- `packs_intake.bat list` shows what is waiting and what each pack's licence says, changing nothing.
  Report: `out\reports\PACKS_INTAKE.md`; log: `logs\packs_intake_<date>.log`. Tests: `tests\test_packs_intake.py`.

## Needs-list words for ambientCG

ambientCG's search wants words apart: `painted metal` finds 23, `paintedmetal` finds nothing. An entry that finds
nothing is now named in the plan's output and the log, so it can be reworded.
