# Photoshop and the round trip (BUILD 116 Part 2)

> **Photoshop is a tool for Claude to drive, not for the person to paint in** (the owner, 2026-11-27 23:21). The way in
> is the connector's `photoshop.edit`: Claude writes an edit recipe (selections, content-aware fill, levels, hue, sharpen,
> crop, one of the person's Actions, generative fill), it runs in Photoshop on a finished picture or a 3D model's colour
> map, and the result arrives in Review & approve as a new try signed "edited by Claude Opus in Adobe Photoshop 2026".
> Only listed ops exist and every value is checked before a script is written (`jobs.check_steps`). Generative work
> spends the person's credits: Claude asks in chat first and passes his words as `credits_yes`, which go on the record.
> The person only switches the bridge on and off. The hand round trip below still works if he ever wants it.

Two things, built so that the first can be used without the second:

1. **The round trip** (`forge/roundtrip.py`) — any picture, texture or a 3D model's colour map goes out as a working copy;
   the person edits it by hand in a program on this computer and saves; the forge takes the save back as a **new try**
   beside the old one, with the line *"edited by &lt;person&gt; in &lt;program&gt;"* on its record. Generic: Photoshop
   today, the Craft apps (Part 3) the same way.
2. **The Photoshop bridge** (`forge/plugins/photoshop/`) — Photoshop driven through COM for jobs the forge runs by itself:
   `ps_alpha`, `ps_fill`, `ps_action`, `ps_layers`, `ps_expand`. **Only while the person has switched it on.**

## The round trip

| Where | What |
|---|---|
| Art → Review & approve → a picture | **Open in Photoshop** (and "Open in &lt;Craft app&gt;" once one is installed) |
| Art → Review & approve → 3D models | **Paint its colour map in Photoshop** on every waiting model |
| `python -m forge.roundtrip out picture|texture|model <ref>` | the same from a command line |
| connector `photoshop.open` | the same for an assistant (it does not open the program on his screen unless asked) |

`out/roundtrip/<id>/` holds `roundtrip.json` (the record), `work/` (the working copies — save here, same name or any
name, .png .psd .tif .jpg), `taken/` (every save that was taken back, numbered) and `README.txt`.

- A save is taken once it has sat still for 3 s. The same bytes are never taken twice; a second save is a second try.
- A picture comes back as a finished job of type `roundtrip_in`, for the same wanted item as the one it came from, so it
  sits beside it in Review. Its `prov.json`: `edited`, the source's licence lines, and the program's line from the
  person's own tool register (`models/licences.json`, `handoff_tool_add.bat`). Not on file → "licence not on file" and
  Approve asks first, as for every outside tool.
- A save of another shape is refused in plain words (the same shape at another size is scaled back).
- A model: the painted map is packed into a **copy** of every .glb of the try (the made model and its moving copy), the
  mesh is checked unchanged, the geometry checks (level, loose, glass) run on the copy, and a new try arrives in Review's
  3D models section (`from: roundtrip`, `parent: <old try>`, licence key `tool:<program>`). The key is read by
  `forge/threed/licences.py` once the waiting package `2026-11-27_b116_f2_hand_edited_models` is in.
- Who takes it back: the Workbench, on every look at `/api/suite/bridge` (Home, Outside tools and Review poll it every
  8 s while open), `photoshop.status`, `python -m forge.roundtrip scan`, or "Take back now". No background service.
- Nothing is deleted. "Done with it" only stops the watching.

## The bridge

- **The switch** is `local/photoshop_switch.json`, shown on Home and in Workshop → Outside tools. Only a person switches
  it on (he cannot use Photoshop while the forge drives it); an assistant may switch it off. Off, every `ps_*` job
  refuses before Photoshop is touched — so none can run in an overnight queue unless he switched it on.
- **How it drives Photoshop:** Python writes an ExtendScript `.jsx` and runs Windows' own script host (`cscript.exe`) on
  a four-line JScript runner: `new ActiveXObject("Photoshop.Application").DoJavaScriptFile(<jsx>)`. Nothing to install
  (no pywin32). ExtendScript + COM is still Adobe's documented route for driving Photoshop from another program; UXP
  scripts cannot be started from outside or take arguments (developer.adobe.com, read 2026-11-27). Every script and
  Photoshop's answer is kept in `out/photoshop/runs/<stamp>/`.
- On a Mac or Linux the page says "Photoshop is driven on Windows only for now" and nothing breaks.
- A script that fails comes back as Photoshop's own words; it fails that job only.

| Job | Does | Notes |
|---|---|---|
| `ps_alpha` | Select Subject → clean RGBA | **Clean cut-out** in Review makes it beside the Studio's `cutout` (free, needs no switch); he picks |
| `ps_fill` | Content-Aware Fill under a mask (white = fill) | the mask from Mark-up |
| `ps_action` | one of his recorded Actions over a folder | the folder is copied first; "Read my Actions" lists his sets from Photoshop |
| `ps_layers` | picture layers → layered PSD; a PSD → its layers | |
| `ps_expand` | Generative Expand (Firefly, online) | **spends his generative credits**: runs only on his yes, given in the last 30 minutes, never from the connector; a feature in `forge.json → tools → photoshop → beta_features` is refused unless he says `allow_beta`; the record keeps feature, date and his yes |

Least certain: `ps_expand` calls Photoshop's `syntheticFill` event, which Adobe does not document; if Photoshop refuses
it, the job fails with Photoshop's words and nothing is spent. Select Subject (`autoCutout`), Content-Aware Fill and the
Actions listing are long-standing, widely used calls.

## Also

- **Adobe Color**: `python -m forge.plugins.photoshop.swatches in <file.ase> [name]` → `palettes/<name>.hex`;
  `out <palette>` → `out/palettes/<palette>.ase`. Never overwrites a palette.
- **Adobe Fonts**: `forge/plugins/photoshop/fonts.py` — a font synced by Adobe Fonts, or any font without an open licence
  in its own name table, is refused for a delivery (`refuse_in_delivery`). Pictures may use them; games may not.
  No delivery carries font files today, so nothing calls it yet; it is the check to call when one does.
- **Character Animator**: not built (mouths come from Rhubarb, faces up close are planned). **Mixamo**: not part of this.
- `photoshop_proof.bat`: the real run, by the person — switch on, licence line once, a cut-out both ways, one of his
  Actions over copies of three real pictures, a model's colour map painted and taken back, switch off.
- Tests: `tests/test_build116_f2_roundtrip.py`, `tests/test_build116_f2_photoshop.py` (a stand-in for Photoshop).
