# The Craft apps: TextureCraft, EffectCraft, VectorCraft (BUILD 116 Part 3)

Three young, open-source apps from github.com/storytold. Each was tried before anything was built on it (2026-11-27):
its README and LICENSE read at the pinned release, its Windows portable build downloaded and checked against the
project's own SHA256SUMS.txt, and its Linux command line — the same engine as the Windows one — run on real work.

| | TextureCraft | EffectCraft | VectorCraft |
|---|---|---|---|
| Pinned | v0.6.1, commit 34a196190fe2 | v0.25.1, commit f5ce0dc56803 | v0.24.1, commit f4922aa7ac99 |
| Windows build | texturecraft-0.6.1-windows-x64-portable.zip, md5 4835445bd3df224045eeaba58f359d48 | effectcraft-0.25.1-windows-x64-portable.zip, md5 4f441336d2da00189f859dfa895e3305 | vectorcraft-0.24.1-windows-x64-portable.zip, md5 0458929ec7ef17d2f93174c64702f5b7 |
| Licence (its own files) | MIT OR Apache-2.0 | MIT OR Apache-2.0 | MIT OR Apache-2.0 |
| Bundled | fonts OFL / Ubuntu Font Licence; materials, brushes and meshes procedural | fonts OFL / Ubuntu Font Licence | fonts OFL; nothing non-commercial in ASSETS.md |
| Command line | texturecraft-cli.exe (in the zip): batch, export, render, mcp | effectcraft-cli.exe: render, exec, script, mcp | vectorcraft-cli.exe: run (headless export), mcp |
| Account | none | none ("no network access unless you ask") | none |
| Off C:? | its command line, yes; its **window keeps settings in %APPDATA%\TextureCraft** (no portable mode in this release) | portable mode (settings beside it); disk/media cache in %LOCALAPPDATA% unless set in Preferences > Disk | portable mode, fully |
| Its own word on maturity | ~93% of a texture artist's day, self-assessed | **alpha**; "not yet recommended for production client work"; Windows users have hit basic interaction bugs | **alpha**, ~65% ready for a mainstream illustrator |
| Measured here | a real made model (40k triangles, one 2048 colour map): project prepared in 1 s with the model's own colours as a fill layer; exported back, every texel the model uses identical | a 0.8 s composition rendered to 16 RGBA frames at quarter size in 0.2 s; sheet + .json in the forge's flipbook format | an SVG icon to PNG at 24, 48, 96 px, alpha clean |
| Verdict | **integrated** (round trip) | **integrated** (job type), window untested on Windows | **integrated** (job type + round trip) |

None wanted an account, phoned home or crashed. What was **not** tried: any of the three windows on Windows (that is
William's hand, below).

## Getting them

`get_craft_apps.bat` downloads the three pinned Windows portable builds from the projects' own releases into
`_xfer\craft_dl\`, checks sha256 and md5, and unpacks each into `engines\craft\<app>\<version>\` with a `PINNED.json`.
A file that does not match is left unpacked and said so. Their licence lines go into the person's tool register as the
releases state them. `doctor.bat` (and `python -m forge.toolsreg`) shows each installed or not, with its version.

## How the forge uses them

- **TextureCraft — the round trip.** Review & approve → 3D models → *Paint its colour map in TextureCraft*. The forge
  (`forge/plugins/craft/texturecraft.py`) makes `<who>.tcraft` from the model's .glb: the model's own colour map as a
  fill layer "As made", an empty paint layer "Your paint" on top. He paints and saves (Ctrl+S, same file). The forge
  exports the base colour at the map's own size and packs it into a copy of the model; the geometry checks run; a new
  try arrives in Review with "made by &lt;him&gt; in TextureCraft 0.6.1". Only the first colour map of a many-material
  model is prepared (the world queue's models have one).
- **EffectCraft — `craft_flipbook`** (connector `craft.flipbook`): an .ecproj's composition → RGBA frames → a sheet and
  `.json` like `forge/threed/blender/flipbook_bake.py`'s (grid × grid from the top left, frames, fps, frame size, how made,
  licence). Made by hand in its window; rendered by the forge.
- **VectorCraft — `craft_icons`** (connector `craft.icons`): vector sources → PNG at every size asked (the long side),
  sources kept with the pictures. In the round trip a saved .svg / .vectorcraft / .pdf / .ai is turned into a PNG at
  the size of the picture that went out (`forge/plugins/craft/vector.py`).
- Workshop → Outside tools lists each with its state; "Open in &lt;app&gt;" appears on a picture once the app is here.

## Not built yet (each needs a hand or an eye)

The three proofs the plan asks for — a held model's fault painted out in TextureCraft and passed by the checks; one hit
effect from EffectCraft beside the same hit from Effekseer; one set of menu icons from VectorCraft at the game's sizes —
are drawing work and the look is William's. The steps are in the BUILD 116 letter.

Tests: `tests/test_build116_f2_craft.py` (stand-in command lines).

## The rest of the family, tried 2026-11-28 (not integrated yet)

From PhotoCraft's list of Crafting Apps. All MIT OR Apache-2.0, all with a headless command line and an MCP server.

| App | For the forge | Tried | Verdict |
|---|---|---|---|
| **SolidCraft 0.51.2** (Tangency Labs, community app) | parametric 3D CAD: exact hard-surface props by script (crates, furniture, machinery, signs, parts) | a 600×400×400 mm open crate (extrude, shell, fillet) scripted and exported as .glb in 0.16 s; the forge loaded it at 0.6 × 0.4 × 0.4 m with UVs, and its level and loose-piece checks passed | **the best find**: props the image-to-3D step gets wrong, made exactly, on the processor; no paint of its own (the real-materials step would dress it) |
| **FigCraft 0.18.1** | UI design: the menu skin, HUD panels, icon sheets | command line answers; 400+ commands, render to PNG/SVG headless | useful for menu and HUD proposals (the look stays the owner's) |
| **PhotoCraft 0.24.0-rc.2** | headless PSD editing (reads/writes real PSD, batch actions) | README only | a fallback that needs no switch and never takes Photoshop from the owner; Photoshop stays first |
| **FilmCraft 0.20.1** | video editing, colour, sound: cutscenes and trailers | README only | worth it when cutscenes start: writes H.264, ProRes, DNxHR, PNG sequences, WAV; no Theora (ffmpeg makes the .ogv) |
| **SoundCraft 0.20.1** | audio editing | README only | calls itself pre-alpha: not yet |
| **CADCraft 0.20.1 nightly** | 2D CAD (DXF/DWG) | README only | could read real floor plans for buildings; early, only nightly builds: not yet |
| LightCraft, PdfCraft, DesignCraft, WordCraft, DeckCraft, GridCraft, Craft Anything | photo library, documents, slides, spreadsheets | — | nothing for the forge (the owner's Studio develops raw) |

## SolidCraft and FigCraft, integrated 2026-11-28 (installed by the owner)

Found where the owner installed them (C:\Program Files\SolidCraft, the ArtCraft folder for FigCraft; forge/tools/registry.json
-> cli). Job types `craft_solid` (a script of SolidCraft's CAD commands -> .glb -> level and loose checks -> a new 3D try,
licence key `tool:SolidCraft`) and `craft_fig` (a FigCraft script or file -> PNG and SVG); connector `craft.solid`, `craft.fig`.
First runs on the owner's PC: SolidCraft 0.51.2 made the crate and its try passed both checks; FigCraft 0.18.1 rendered a
panel to PNG and SVG. Their licence lines (MIT OR Apache-2.0) are in the owner's tool register. Tests:
`tests/test_build116_f2_solid_fig.py`.
