# Find first, make last: the local shelf, the rule kit, the routes and the polish list

The rule: **find → build by rule → generate.** A thing a game needs is taken from a shelf when one fits, built by rule
when it is a kind the rule kit makes, and only otherwise generated on the graphics card, overnight. Until it is made, the
place shows a stand-in, so a game never waits on the card. Every found model and every stand-in is on the **polish list**:
the last 10%, where a game's own art replaces what was found.

## 1. The local shelf (`forge/threed/shelf_local.py`)

The public shelf (`library/library.json`) is tracked in the repository and holds only what may be redistributed
(Poly Haven, ambientCG: CC0). Everything else lives beside the forge in `local/libraries/` (git-ignored), never pushed:

| source | licence | how it arrives |
|---|---|---|
| `megascans` (and other Fab listings) | Fab Standard License; some Fab listings are CC-BY | Fab in the Epic Games Launcher, by hand; never Quixel Bridge, never a script (Fab's terms forbid "automated means") |
| `blenderkit` | CC0 or BlenderKit Royalty-Free (per asset, read from the asset) | BlenderKit's own add-on in Blender, signed in by the person |
| `sketchfab` | CC0, or CC-BY with its credit | Sketchfab's Data API and Download API, the person's token typed for that run only |
| `smithsonian` | CC0-marked items only | the Smithsonian Open Access API, the person's api.data.gov key for that run only |
| `basemesh` | CC0 | by hand |
| `rulekit` | the forge's own (MIT), surfaces CC0 | the rule kit |

    python -m forge.threed.shelf_local shelve [--source …|all]    shelve what has been downloaded (shelve_new_downloads.bat)
    python -m forge.threed.shelf_local list | sources

Every folder that holds a model is one asset (a pack's folder of many: each model is one); a zip is unpacked beside
itself. FBX, OBJ and .blend become one .glb through Blender (`forge/threed/blender/to_glb.py`, run by `forge.blenderrun`:
its turns, the processor, `--factory-startup`). It keeps the first level of detail and wires surfaces from the pictures
beside the model by their names (albedo, normal (DirectX turned to OpenGL), roughness or gloss, metalness, AO, opacity).
Each asset gets a front and three-quarter picture and its real size.

**No licence, no shelf.** An asset is shelved only with a licence on the allowed list (`forge/library.py`): the source's
own, a `licence.json` beside it or in a folder above it (written by the downloaders, or by the assistant who looked up
the listing), or the licence a BlenderKit asset carries. A `licence.json` may say `"skip": "<why>"` (low-poly, stylised,
somebody's brand): the asset stays off the shelf, listed as refused with the reason. A CC-BY asset's `credit` travels
with it into the licence line and the credits.

## 2. The rule kit (`forge/threed/rulekit.py`, job `threed_rule`)

24 families, numpy and Pillow only, seconds each, no card, no Blender: crate, pallet, cardboard, barrel, fence (picket,
rail, chain-link), gate, railing, shelving, workbench, sign, pipes, cables, sandbags, jersey_barrier, roadblock, rubble,
table, chair, bench, bookshelf (filled), ivy, and three flat-and-glass families: **panel** (a flat thing carrying its
picture), **lettered_sign** (a blank sign the forge letters from text) and **glass_case** (dark, clear glass, never the
white mirror the checks hold). Sizes, wear, colour and a seed are settings, so no two copies match. Surfaces are Libraries
shelf sets (BUILD 104's route A), packed at 1024 px.

    python -m forge.threed.rulekit families | build <family> --param k=v … | sheet

## 3. The routes (`forge/threed/find_first.py`)

    python -m forge.threed.find_first plan --game <id> [--sheets]   route every open thing; contact sheets for candidates
    python -m forge.threed.find_first build --game <id>             build rule things and stand-ins onto the local shelf
    python -m forge.threed.find_first apply --game <id>             merge the proposed rule picks into the picks file

* **found**: a shelf model, picked by eye (`_shelf_picks.json`; a name match is only a candidate);
* **rule**: the rule kit builds the thing itself (proposed in `_shelf_picks_proposed.json`, merged by `apply`);
* **stand-in, then generate**: the rule kit stands in (`_standins.json`, never a pick: a pick would end the making) and
  the card still makes the real one;
* **generate**: the card.

The family comes from the thing's head noun (the last words of its name, not a word inside it: a "table radio" is not a
table, a "fence-line boulder" is not a fence). It is only a stand-in when the words ask for more than a rule gives: what
it holds, a list after a colon, things added "with …", a hero or named thing, a material the rule doesn't make. The plan
is a proposal file; the world list is never rewritten; nothing is approved or delivered.

## 4. The polish list (`forge/threed/polish.py`; Art → Polish in the Workbench)

    python -m forge.world polish --game <id>            (= python -m forge.threed.polish write)
    python -m forge.threed.polish keep|priority …

`POLISH_LIST.md` and `.json` in the game's folder: every found model, rule-built thing and stand-in, grouped by place,
with what it is, how it stands, its source and licence, and why ours would be better. The person's choices (keep the
found one; priority 1 to 5) are kept when it is written again. A line leaves when the thing's own made version is
approved, or when it is kept.

## 5. The open-licence downloader (`forge/threed/fetch_open3d.py`)

Sketchfab and Smithsonian only, through their official APIs, one request a second; never Fab, never BlenderKit.
`local/libraries/open3d_wanted.json` is the list of searches; `choose()` keeps the name's own noun and refuses low-poly,
stylised, fan art and whole rooms. Keys are read from the environment for one run and never stored.

## Hair has a shelf of its own (BUILD 115 Part 0, 2026-11-27)

Hair is no longer left off as "clothing or hair for somebody else's characters". A downloaded hair asset gets its licence looked up like any other, and its `licence.json` says `"kind": "hair"` and `"shelf": "hair"`. A body's `hair` piece is offered from that shelf. Hair is never offered as a prop. Until the shelf code reads `"shelf"` (BUILD 115 Part 1), each hair `licence.json` keeps a `skip` that says so. The old skip is kept under `"was"`. Clothing stays left off. Licences allowed on the hair shelf: CC0, our own, Fab Standard License, and CC-BY with its credit line. Not allowed: non-commercial, or anything marked for Unreal Engine only. Hair that is low poly or "Roblox-styled" by its own name stays skipped, with that reason.
