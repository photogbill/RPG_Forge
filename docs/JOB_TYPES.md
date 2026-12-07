# Job types

Generated from `forge/schema.py` — do not edit by hand.

## `scene_card`  (GPU)

A painted scene card (a cutscene vignette, a location card, a record sleeve): text → image via ComfyUI → downscale to card_size → optional palette snap. Output: card.png, raw.png, prov.json.

Required: `prompt`

Optional (default): `negative` (None), `seed` (-1), `card_size` (None), `render_scale` (None), `palette` (None), `snap` (True), `style_prefix` (None), `workflow` (None), `checkpoint` (None), `steps` (28), `cfg` (6.0), `game` (None), `variants` (1)

## `concept`  (GPU)

A location concept painting — the single image a kit is derived from (the gas station at dusk, the inn's common room). Rendered large; no palette snap. Output: concept.png, prov.json.

Required: `prompt`

Optional (default): `negative` (None), `seed` (-1), `size` ([1536, 864]), `style_prefix` (None), `workflow` (None), `checkpoint` (None), `steps` (30), `cfg` (6.0), `game` (None), `variants` (2)

## `portrait`  (GPU)

A seed-locked portrait set: one seed, one base prompt, a list of expression/stance phrases; each phrase renders once with the same seed so the face holds. Output: <expr>.png ×N + contact sheet.

Required: `prompt`, `expressions`

Optional (default): `negative` (None), `seed` (12345), `size` ([768, 768]), `out_size` ([128, 128]), `palette` (None), `snap` (False), `style_prefix` (None), `workflow` (None), `checkpoint` (None), `steps` (30), `cfg` (6.0), `game` (None)

## `prop`  (GPU)

A prop sprite (gas pump, bed, counter): rendered on a flat key colour → background removed → trimmed → downscaled to target_h → palette snap. Output: prop.png (RGBA), raw.png, prov.json.

Required: `prompt`

Optional (default): `negative` (None), `seed` (-1), `size` ([768, 768]), `target_h` (64), `key_color` ('#ff00ff'), `palette` (None), `snap` (True), `style_prefix` (None), `workflow` (None), `checkpoint` (None), `steps` (28), `cfg` (6.0), `game` (None), `variants` (3)

## `tile_texture`  (GPU)

A tileable surface (asphalt, siding, grass): rendered → made seamless → downscaled to tile_size → palette snap → seam score + N jittered variants. Output: tile.png, variants.png, raw.png, prov.json.

Required: `prompt`

Optional (default): `negative` (None), `seed` (-1), `size` ([512, 512]), `tile_size` (32), `palette` (None), `snap` (True), `style_prefix` (None), `workflow` (None), `checkpoint` (None), `steps` (28), `cfg` (6.0), `game` (None), `variants` (4)

## `render`  (GPU)

A raw render with any checkpoint + LoRA chain, no post-processing — the bake-off's unit and the thing to reach for when you want to see what a model does. `graph` picks the engine graph: 'sdxl' (default; checkpoint + LoraLoader chain), 'flux2_klein' (FLUX.2 [klein] 4B: `checkpoint` is the diffusion-model file, `text_encoder`/`vae` default from forge.json comfy.flux2, `distilled` auto from the name, `cfg`/`steps` default 5/20 base or 1/4 distilled) or 'flux1' (FLUX.1 dev/schnell + fine-tunes: `clip_l`/`t5`/`vae`/`guidance` from comfy.flux1; `all_in_one` for a checkpoint with CLIP+VAE baked in; cfg is always 1). Output: render.png (+ _2…), prov.json.

Required: `prompt`

Optional (default): `negative` (None), `seed` (-1), `size` ([1024, 1024]), `steps` (25), `cfg` (6.0), `sampler` ('dpmpp_2m'), `scheduler` ('karras'), `checkpoint` (None), `loras` ([]), `clip_skip` (0), `count` (1), `style_prefix` (''), `game` (None), `meta` ({}), `graph` ('sdxl'), `text_encoder` (None), `vae` (None), `clip_l` (None), `t5` (None), `guidance` (None), `distilled` (None), `all_in_one` (False)

## `scene_paint`  (GPU)

A painted scene background at game resolution (roadmap F1): render at `size` (default 1344×768) → upscale model (`upscale`, default forge.json comfy.upscale_model = RealESRGAN_x4plus, BSD-3) → cover-fit to `target` (default the game's `scene_size` or 1920×1080; 2560×1080 for a scrolling street) → `refine` (hires-fix repaint at the final size, denoise 0.3; false to skip) → `face_fix` (Impact Pack FaceDetailer; true or {denoise, threshold, guide_size}). Optional `init` + `denoise` start from a picture (img2img), `control` {type: canny|depth|lineart|tile…, image, strength 0.6, start, end} pins the layout with the SDXL union ControlNet (canny is computed on the CPU), `freeu` true adds FreeU_V2 (SDXL). Any `graph` (sdxl · flux1 · flux2_klein). Output: scene.png, raw.png, prov.json (+ control.png, control_overlay.png, contact.png for variants). prov.json lists every model that touched the pixels and `commercial_ok`.

Required: `prompt`

Optional (default): `negative` (None), `seed` (-1), `size` ([1344, 768]), `target` (None), `crop` ('center'), `init` (None), `denoise` (None), `control` (None), `upscale` (True), `refine` (True), `face_fix` (False), `freeu` (False), `graph` ('sdxl'), `checkpoint` (None), `loras` (None), `steps` (None), `cfg` (None), `sampler` (None), `scheduler` (None), `style_prefix` (None), `game` (None), `variants` (1)

## `repaint`  (GPU)

Image-to-image from a greybox (roadmap F2): `init` is required and the painting comes back at the init's exact pixel size (stretched, never cropped) so walk polygons, doors and spawns stay valid. `denoise` (default 0.55) may be a list, e.g. [0.45, 0.55, 0.65] — one painting per value, same seed, on one contact sheet labelled with denoise and a layout-agreement score. Takes `control`, `refine`, `face_fix`, `freeu`, `upscale` like scene_paint. Output: scene[_dNNN].png, raw*.png, contact.png, prov.json. BUILD 126: `set` (a paint-source set's folder, out/paint_source/<game>/<place>/<camera>_<nn>) may stand for `init`: the set's colour.png is the start and its own depth.png the depth lock as it is (control type depth, preprocessed; strength 0.85 unless `control` says), and prov.json names the set.

Required: `prompt` (and `init` or `set`)

Optional (default): `init` (None), `set` (None), `negative` (None), `seed` (-1), `denoise` (0.55), `size` (None), `megapixels` (1.0), `target` (None), `control` (None), `upscale` (True), `refine` (True), `face_fix` (False), `freeu` (False), `graph` ('sdxl'), `checkpoint` (None), `loras` (None), `steps` (None), `cfg` (None), `sampler` (None), `scheduler` (None), `style_prefix` (None), `game` (None)

## `upscale`  (GPU)

Upscale images with an upscale model (default comfy.upscale_model) to an exact `fit` [w, h] (crop 'center' = cover-fit, 'disabled' = stretch) or by `factor` (default 2). Output: <name>.png per input. The inputs' own provenance still decides whether they can ship.

Required: `inputs`

Optional (default): `model` (None), `fit` (None), `factor` (2), `crop` ('center')

## `icon`  (GPU)

An inventory icon (roadmap F6): `prop` on a square canvas — render on a key colour → background removed → trimmed → centred on a transparent `canvas` (256 default; 512 for hi-res) with `padding` → optional palette snap. Default checkpoint/LoRA from the game's checkpoints_by_job.icon / loras_by_job.icon. Output: icon.png (+ icon_N.png, contact.png), raw*.png, prov.json.

Required: `prompt`

Optional (default): `negative` (None), `seed` (-1), `size` ([1024, 1024]), `canvas` (256), `padding` (0.08), `key_color` ('#ff00ff'), `snap` (False), `palette` (None), `graph` ('sdxl'), `checkpoint` (None), `loras` (None), `steps` (None), `cfg` (None), `style_prefix` (None), `game` (None), `variants` (1)

## `sleeve`  (GPU)

A record sleeve (roadmap F7): square art by the model (no lettering asked of it) + typography set by PIL — `title`, `artist`, optional `label` — in `layout` 'band' (a title band across the bottom) or 'corner' (stacked type in the top-left). Fonts: `font` / `font_bold` paths, else the game's assets/fonts, else a built-in fallback. Output: sleeve.png (`out_size`, default 1024), art.png, prov.json.

Required: `prompt`, `title`

Optional (default): `artist` (''), `label` (''), `layout` ('band'), `out_size` (1024), `size` ([1024, 1024]), `font` (None), `font_bold` (None), `negative` (None), `seed` (-1), `graph` ('sdxl'), `checkpoint` (None), `loras` (None), `steps` (None), `cfg` (None), `style_prefix` (None), `game` (None), `refine` (False)

## `pipeline`  (GPU)

A chain of jobs run as one (roadmap F5): `steps` is a list of job objects ({type, …}); a string '$prev.outputs[0]' (or '$prev.outputs', '$steps[N].outputs[K]') is replaced with the matching output path of an earlier step. Each step writes to out/<id>/NN_<type>/; the chain stops at the first failing step and the error names it. `game`, `batch` and `name` are passed down to every step. Needs the GPU worker only when a step does.

Required: `steps`

Optional (default): `game` (None), `contact` (True)

## `palette_snap`  (CPU)

Snap one or more images to a palette in OKLab (nearest perceptual colour), alpha preserved. Output: <name>.png per input + report.json (colour counts).

Required: `inputs`

Optional (default): `palette` (None), `dither` (None), `hysteresis` (0.0), `game` (None)

## `pixelize`  (CPU)

Turn a large generated image into pixel art: detect the pixel grid (or take `scale`), downscale cell-by-cell (mode/median/center), optional palette snap. Output: <name>.png + report.json.

Required: `inputs`

Optional (default): `scale` (None), `method` ('mode'), `palette` (None), `snap` (False), `target` (None), `game` (None)

## `remove_bg`  (CPU)

Flood-fill a flat background from the corners to alpha, trim, optionally pad to a size. Output: <name>.png (RGBA).

Required: `inputs`

Optional (default): `key_color` (None), `tolerance` (28), `trim` (True), `pad_to` (None), `anchor` ('bottom')

## `contact_sheet`  (CPU)

A labelled grid of images for review (this is how Claude looks at a batch). Output: contact.png.

Required: `inputs`

Optional (default): `cols` (4), `cell` ([288, 162]), `labels` (None), `title` (None)

## `pack_sheet`  (CPU)

Pack frames into a sprite sheet with uniform cells (row-major), e.g. 8 facings × N frames. Output: sheet.png + sheet.json (cell size, order).

Required: `inputs`

Optional (default): `cols` (8), `cell` (None), `anchor` ('bottom')

## `godot_tileset`  (CPU)

Write a Godot 4 TileSet .tres for a tile strip PNG (which tiles collide). Output: <name>.tres.

Required: `png`, `tile_size`, `blocking`

Optional (default): `res_path` (None)

## `canny`  (CPU)

Canny edges (white on black) of each input — the ControlNet canny image, computed in numpy. `low`/`high` are fractions of the strongest gradient. Output: <name>.png.

Required: `inputs`

Optional (default): `low` (0.08), `high` (0.2), `sigma` (1.2)

## `normal_map`  (CPU)

A tangent-space normal map for the game's `<id>_n.png` slot, OpenGL convention (Godot). `source` 'luminance' (F11: height = brightness) or 'depth' (N1: from a depth map — `depth` is one path per input; `detail` 0..1 blends the luminance normals back in for brush texture; `flatten` 0..1 (default 0.85) removes the depth's slow trend first so a receding floor does not read as one big slope; `smooth` (default 1.0) blurs the height first; Output: <name>_n.png, <name>_lit.png (a lit-from-the-left preview), contact.png (with source 'depth', both kinds side by side unless `compare` is false).

Required: `inputs`

Optional (default): `source` ('luminance'), `depth` (None), `strength` (2.0), `smooth` (1.0), `detail` (0.0), `flatten` (0.85), `invert_y` (False), `preview` (True), `compare` (None)

## `emissive_mask`  (CPU)

The glowing parts of each painting — bright AND saturated pixels (screens, neon, cores) plus any near `colors` — on black, for the game's additive `<id>_e.png` slot (roadmap F11). Output: <name>_e.png + report.json (fraction lit).

Required: `inputs`

Optional (default): `threshold` (0.85), `min_saturation` (0.25), `colors` ([]), `tolerance` (40), `feather` (1.5)

## `depth_map`  (GPU)

A depth map per input (roadmap N1): Depth Anything V2 **Small** (Apache-2.0 — the forge always names it; the node's own default, Large, is CC-BY-NC) through comfyui_controlnet_aux (install_comfy_aux.bat). Output: <name>_depth.png, 16-bit grey, white = near, at the input's exact size. `resolution` is the model's working size (default 1024); `invert` flips near/far.

Required: `inputs`

Optional (default): `resolution` (1024), `invert` (False)

## `scene_layers`  (CPU)

Parallax planes from a painting and its depth map (roadmap N2). `depth`: one path per input. `cuts` [a, b] (0 < a < b < 1) or 'auto' (Otsu valleys of the depth histogram). Output per input: <name>_back.png (opaque, holes filled by edge extension, wider by `overscan` px each side), <name>_over.png (RGBA, soft edge `feather` px), <name>_mid_alpha.png (extra: the mid plane's own pixels), <name>_slide.png (the planes sliding ±`preview_shift` px; magenta would be a hole), layers.json (cuts, parallax 0.94/1.0/1.06, coverage). The painting itself is the mid plane and is never changed; a plane under 2% of the frame is dropped with a note. `fill`: 'extend' (default; CPU) or 'inpaint' — the back plane's holes are repainted by the inpaint graph (the far background continued; the real pixels stay bit-identical; `prompt`, `checkpoint`, `loras`, `seed` are used) — this needs the GPU worker, and a CPU-only worker that claims it fails with that message.

Required: `inputs`, `depth`

Optional (default): `cuts` ('auto'), `feather` (3.0), `overscan` (48), `fill` ('extend'), `preview_shift` (40), `prompt` (None), `checkpoint` (None), `loras` (None), `seed` (-1)

## `scene_kit`  (GPU)

A whole painted scene as the game's six-file set, in one job (roadmap N3): scene_paint (or repaint when `init` is given) → depth_map → normal_map (source depth) → emissive_mask → scene_layers. Takes every scene_paint / repaint field, plus `normals` {strength, smooth, detail}, `glow` {threshold, colors, …}, `layers` {cuts, overscan, feather}, `depth_resolution`, `slot_name` (default 'scene'). `big: true` (needs `target`) paints with scene_big — the greybox as `init`, plus its `tile`, `overlap`, `max_step`, `source`, `init_denoise`, `tile_strength`, `canny_strength` — for scenes larger than one pass; give `depth_resolution: 2048` there so depth isn't soft. Output at the top of out/<id>/: scene.png, scene_n.png, scene_e.png, scene_back.png, scene_over.png, scene_depth.png, layers.json, contact.png (painting · depth · lit · glow · planes); each step's files in NN_<type>/. One prov.json whose licence chain covers every model, the depth model included. Approve with `approve <id> --as scenes/<map> --set`.

Required: `prompt`

Optional (default): `init` (None), `denoise` (None), `target` (None), `size` (None), `seed` (-1), `control` (None), `normals` (None), `glow` (None), `layers` (None), `depth_resolution` (None), `slot_name` ('scene'), `big` (False), `graph` ('sdxl'), `checkpoint` (None), `loras` (None), `game` (None)

## `overworld`  (CPU)

PLANNED — pull public-domain layers (Natural Earth, TIGER, GNIS, 3DEP, NLCD), compress the scale, emit a biome/road/town map in the game's format. Submitting one today returns 'not implemented'.

Required: `region`

Optional (default): `scale` ('fe6'), `layers` (['naturalearth'])

## `filter_forge`  (CPU)

Render with Filter Forge's command-line renderer (plug-in, forge/night3b/ffdriver.py; needs forge.json tools.filter_forge.exe — the public repo works without it, the job then fails with a plain message). `filter` = path of an .ffxml (never copied — the forge stores paths), `preset` = the preset number (0 = the filter's first preset), `input` = a picture for an effect filter (omit for a texture filter), `size` [w, h] for a texture (default [1024, 1024]). A channel (normal, height, …) is a preset you save in Filter Forge with that channel chosen in its Render Channels menu: `channels` {"final": 0, "normal": 9} renders one task per channel (a list like ["final"] uses `preset`). (BUILD 87: that only works for a filter of your own — Filter Forge's command line skips presets a person added to a LIBRARY filter. For every channel of any filter, with nothing saved by hand, use the job type ff_channels.) `seamless: true` checks the preset has Seamless Tiling on (when the forge can read it) and measures the wrap seam of the result. Normal maps come out in OpenGL convention (NormalMapFlipY true; checked against the height/bump channel when one is rendered too) and are also written as <slot>_n.png. `tileable: true` (Night 4) makes every channel tile in the forge afterwards (offset + heal, the same geometry for all channels) → <file>_tile.png, measured before/after. Outputs: <slot>_<channel>.png (16-bit), <slot>_n.png, tasks.xml, render.log, contact.png.

Required: `filter`

Optional (default): `preset` (0), `input` (None), `size` ([1024, 1024]), `channels` (['final']), `seamless` (False), `slot_name` ('texture'), `normal_flip_y` (True), `bit_depth` (16), `timeout_sec` (900), `seam_limit` (1.5), `tileable` (False), `tile_band` (0.12)

## `handoff_file`  (CPU)

File a picture that came back from an outside tool (plug-in, forge/night3b/handoff_jobs.py; made by `handoff in`): `input` = the returned picture, `source_job` = the forge job it was made from, `tool` = the tool's key in the tool register (`handoff tool add`). The picture becomes this job's own output under the source's file name; provenance follows the source's models and adds the tool as a licence line. Outputs: <name>.png, contact.png (the forge's own version beside the tool's).

Required: `input`, `source_job`, `tool`

Optional (default): `slot_name` (None), `target` (None)

## `handoff_kit`  (GPU)

A scene kit rebuilt on a picture that came back from an outside tool (plug-in; made by `handoff in` when the source was a scene_kit): the returned picture is the painting; depth (Depth Anything V2 Small), normals, glow and layers are built from it with the source kit's settings. Same six files as a kit, so `kit check` and `approve --set` work on it. Provenance: the source's models + the depth model + the tool.

Required: `input`, `source_job`, `tool`

Optional (default): `slot_name` (None), `target` (None), `depth_resolution` (None)

## `inpaint`  (GPU)

Repaint only the masked part of a picture (plug-in, forge/night3/inpaint.py): `init` + `mask` (white = repaint; `mask_grow`/`mask_feather` optional) + a prompt for that part. SDXL with the job's own checkpoint (SetLatentNoiseMask; `method: encode_for_inpaint` for inpaint checkpoints). Outside the mask the output is bit-identical to the init. Outputs: inpaint.png, mask.png, contact.png (base · mask · result · difference).

Required: `init`, `mask`, `prompt`

Optional (default): `checkpoint` (None), `loras` (None), `seed` (-1), `steps` (None), `cfg` (None), `sampler` (None), `scheduler` (None), `negative` (None), `graph` ('sdxl'), `freeu` (False), `denoise` (0.9), `method` ('noise_mask'), `grow_mask_by` (0), `pad` (96), `min_side` (768), `megapixels` (1.0), `style_prefix` (None), `controlnet` (None), `canny_strength` (0.5), `mask_grow` (0), `mask_feather` (0)

## `scene_state`  (GPU)

A state of a painted room (plug-in): `base` (a painting, or a scene_kit folder) + `mask` or `greybox_base` + `greybox_state` (the mask is what changed, grown and feathered; refused over 35 % of the frame) + a prompt for only the changed part. Outside the mask the state is bit-identical to the base; for a kit, the companions are rebuilt and changed only inside the mask. Outputs: scene.png, mask.png, contact.png, difference.png (+ scene_n/_e/_depth/_over/_back/_mid_alpha for a kit).

Required: `base`, `prompt`

Optional (default): `checkpoint` (None), `loras` (None), `seed` (-1), `steps` (None), `cfg` (None), `sampler` (None), `scheduler` (None), `negative` (None), `graph` ('sdxl'), `freeu` (False), `denoise` (0.9), `method` ('noise_mask'), `grow_mask_by` (0), `pad` (96), `min_side` (768), `megapixels` (1.0), `style_prefix` (None), `controlnet` (None), `canny_strength` (0.5), `mask` (None), `greybox_base` (None), `greybox_state` (None), `threshold` (12), `grow` (24), `feather` (12.0), `max_share` (0.35), `control` (True), `companions` (True), `mask_grow` (0), `mask_feather` (0)

## `ff_channel_proof`  (CPU)

Find out, by rendering, which number in a Filter Forge preset chooses which render channel (plug-in, forge/materials/ffchannels.py). For `filter` + `preset` it writes working copies of the filter in this job's own folder — one a number, every preset's `map_type` set to it — renders each small, and names what came back by what the picture is (a normal map is blue, a height map's slopes agree with the normal map, …) checked against the order of Filter Forge's own Render Channels menu. The result is kept in local/ff_channels.json for this filter type; `ff_channels` jobs use it. Outputs: proof.png (every number's picture with its name), proof.json, tasks.xml, render.log. The working copies are removed afterwards.

Required: `filter`

Optional (default): `preset` (0), `size` ([256, 256]), `numbers` (12), `timeout_sec` (1800), `keep_copy` (False), `slot_name` ('proof')

## `ff_channels`  (CPU)

A true channel set from Filter Forge (plug-in, forge/materials/ffchannels.py): the final picture plus its normal, height, roughness and occlusion channels (metal too where the filter has any), all from one preset at one size, so they sit exactly on each other. Needs the proof for the filter's type (job type ff_channel_proof, or materials_ff_channels.bat); without it the job proves the filter itself first. `variation` renders another seed of the same preset. `tileable: true` heals the wrap seam of every channel with ONE geometry taken from the final picture. A legacy surface filter has no roughness channel: it is worked out from its two specular channels and the report says so. `beside` + `beside_stem`: also put the set beside an existing picture (<stem>_ffnormal.png, _height.png, _rough.png, _ao.png) — only when this job's final picture matches the one already there, and never over a file that exists. Outputs: <slot>.png, <slot>_n.png (OpenGL), <slot>_height.png, <slot>_rough.png, <slot>_ao.png, channels.json (which channel is true, worked out, or missing), contact.png, moving_light.png.

Required: `filter`

Optional (default): `preset` (0), `size` ([1024, 1024]), `variation` (None), `seamless` (True), `tileable` (False), `tile_band` (0.12), `slot_name` ('material'), `want` (['normal', 'height', 'roughness', 'ambient_occlusion']), `beside` (None), `beside_stem` (None), `match` (None), `timeout_sec` (14400), `keep_copy` (False), `bit_depth` (16), `map_types` (None)

## `mm_material`  (GPU)

A material from a Material Maker graph (plug-in, forge/materials/mm.py; needs Material Maker in engines/material_maker or forge.json tools.material_maker.exe). `graph` = a .ptex file, or the name of one of the forge's own graphs (forge/materials/graphs/). `setting` picks one of the graph's named states (its side file <graph>.json lists them); `parameters` {name: 0..1} sets named parameters one by one; `seed` moves every random node together. The graph is checked against the installed node library before anything runs, a patched copy is written into this job's folder, and Material Maker exports it at `size` — holding the forge's card lock, so it runs between the 3D queue's items. Outputs: <slot>.png (colour), <slot>_n.png (OpenGL), <slot>_height.png, <slot>_rough.png, <slot>_ao.png, <slot>_metal.png / <slot>_emission.png when the graph has them, <slot>.ptex (what was exported), channels.json, contact.png, moving_light.png.

Required: `graph`

Optional (default): `setting` (None), `parameters` ({}), `seed` (0.0), `size` (2048), `slot_name` (None), `target` ('Godot/Godot 4 ORM'), `timeout_sec` (900), `wait_card_minutes` (720), `use_card_lock` (True)

## `material_mix`  (CPU)

No repeats (plug-in, forge/materials/mix.py): three seeds of one material — `inputs`, three colour pictures whose channel files sit beside them — mixed by a smooth noise mask into one set `repeat` times as wide, so the eye finds no tile. The mask follows the height where there is one (the higher surface wins the edge). Also writes the mask itself (<slot>_mixmask.png: red, green, blue = the three seeds' share) for an engine that would rather mix live. Outputs: <slot>.png and its channels, <slot>_mixmask.png, contact.png (one tile against the mix, both laid out 3 by 3).

Required: `inputs`

Optional (default): `repeat` (2), `seed` (7), `blobs` (3.0), `softness` (0.18), `slot_name` ('mix'), `size` (None)

## `material_decal`  (CPU)

Wear as a layer (plug-in, forge/materials/mix.py): one picture of scorch, cracks, grime or rust becomes a decal — colour with see-through (<slot>_decal.png), its own normal map (<slot>_decal_n.png) and roughness (<slot>_decal_rough.png) — that fades to nothing at its edge, so it can be laid over any ground and taken off again. `alpha_from`: 'alpha' (the picture's own), 'dark' (soot and grime: darker than its surroundings is more solid), 'light' (smoke on black, ash, chalk), 'key' (how far from the border colour), 'streaks' (runs the forge draws itself, trailing down: rust under a bolt). `tint` [r, g, b] gives the whole decal one colour (soot is black whatever colour the smoke was). `relief`: 'cut' (cracks: cut into the ground), 'raised' (ash, mud: lying on it), 'picture', 'flat'; `height` / `normal`: true channel files when there are any. Outputs: the three files, decal.json, contact.png (the decal alone, and over a mid-grey ground under a raking light).

Required: `input`

Optional (default): `alpha_from` ('dark'), `strength` (1.0), `edge` (0.18), `height` (None), `normal` (None), `roughness` (None), `rough_value` (0.9), `slot_name` ('wear'), `size` (None), `depth` (6.0), `tint` (None), `relief` ('cut'), `seed` (3)

## `model_icon`  (CPU)

An icon of a made 3D model (plug-in, forge/threed/modelpics.py; Blender's Cycles on the processor — no graphics card): `model` = a .glb. Clear background, `size` 512, three-quarter view (`az` 35, `el` 22), one fixed key light — the same for every thing. `auto_view` (on) applies one rule to all: the longer ground side is laid across the frame (a long thing along its diagonal), and a thing lying flat is looked at from above. Give `az` / `el` with `auto_view: false` for one thing's own view. `world_id` + `game` record which world-list thing it is, so the picture carries that model's licence lines. Outputs: <slot>.png (RGBA), contact.png (on dark, on light, and at 64 and 32 pixels).

Required: `model`

Optional (default): `size` (512), `slot_name` ('icon'), `az` (35.0), `el` (22.0), `auto_view` (True), `margin` (0.07), `samples` (40), `light` (None), `world_id` (None), `minutes` (15)

## `model_portrait`  (CPU)

A head-and-shoulders portrait of a made body (plug-in, forge/threed/modelpics.py; Cycles on the processor): `model` = a rigged .glb. The body is put at rest (`clip`, default its idle motion, first frame), its head set upright (`level_head`), its faces smoothed, and framed by its head bone. Light: one warm key close to the face falling off to dark, and a faint rim behind in `rim` [r, g, b] (a character's own colour, where it has one). One more picture for every expression (shape key) the body carries, if any. Outputs: <slot>.png (RGBA, `size` 768), <slot>_<expression>.png, contact.png.

Required: `model`

Optional (default): `size` (768), `slot_name` ('portrait'), `rim` (None), `light` (None), `clip` ('Idle_Loop'), `frame` (0), `az` (14.0), `el` (2.0), `level_head` (True), `smooth` (True), `expressions` (None), `margin` (0.06), `samples` (48), `world_id` (None), `minutes` (15)

## `portrait_paint`  (GPU)

A portrait painted again from what the forge already has (plug-in, forge/threed/portraitpaint.py): `portrait` = a body portrait (a `model_portrait` picture), `picture` = the picture that body was made from (optional). FLUX.2 [klein] 4B's reference editing through ComfyUI's core ReferenceLatent (Apache-2.0; nothing to download). Three `ways`, each with every seed in `seeds`: `over` (the body portrait alone is the reference: the same pose, framing, clothes and light, real skin and eyes), `picture` (the body's own picture alone: its true face, the framing asked for in words), `both` (the face from the body's picture, the pose and light from the body portrait). Without `picture` only `over` is made. New pictures start 'Fantastic Realism, Hyperrealistic,'; the light is one warm key close to the face falling to dark, with a faint rim in `rim` [r, g, b] where a character owns a colour. Every result is measured against the body portrait (did the layout hold, did the colours hold — rough tripwires, never a judge of likeness) and one is proposed by those numbers, or named with `pick` ('<way>__<seed>'). It takes the card lock and waits its turn. Outputs: <slot>__<way>__<seed>.png (1024), <slot>.png (the proposed one, `out_size` 768), <slot>_384.png, contact.png.

Required: `portrait`

Optional (default): `picture` (None), `ways` (None), `seeds` ([1001, 2002]), `rim` (None), `who` (None), `also` (None), `pick` (None), `size` (1024), `out_size` (768), `slot_name` ('portrait'), `world_id` (None), `unet` (None), `layout_min` (0.5), `colour_min` (0.6), `use_card_lock` (True), `wait_card_minutes` (720)

## `sprite_intake`  (CPU)

A character sheet from any outside tool → the game's sprite contract (plug-in, forge/night4/intake.py). `input` = the sheet (any grid, any backdrop: flat, white, painted checkerboard or real alpha; labels between rows are dropped), `character` (+ `variant`). Figures are found as connected shapes, numbered in reading order and mapped to facings/frames by `mapping` (default games/<game>/intake/<character>[__<variant>]/<sheet>.intake.json — the first run writes the forge's guess there; a person fixes it and reruns). One scale, feet on one baseline, centred on the feet. `tool` = "<name version>" of the program that made the sheet (its licence line comes from the tool register). Outputs: sheet.png (one row, 8 facings S…SE, cell 144×216 — the contract), anim.png (rows = facings, columns = frames, when there are frames), numbers.png, frames/, turntable.gif, anim_<facing>.gif, edges.md, report.json.

Required: `input`, `character`

Optional (default): `variant` (None), `mapping` (None), `tool` (None), `cell` ([144, 216]), `figure_height` (0.92), `baseline` (6), `scale` ('uniform'), `key` (None), `tolerance` (30)

## `character_set`  (GPU)

One character variant → its set (plug-in, forge/night4/charset.py): portrait moods on the variant's locked seed (same face, one `{{mood.<m>}}` block each), a battle pose (`{{pose.battle}}`), and a turnaround with the variant's sheet LoRA(s) → cut and packed through sprite_intake into the same sheet contract as a drawn sheet. Everything inherits the registry (games/<game>/characters/<id>.json); job keys win. `parts` picks a subset: ["moods", "battle", "turnaround"]. Outputs: moods/<m>.png, battle.png, turnaround.png, sheet.png (+ the intake files), contact.png.

Required: `character`

Optional (default): `variant` (None), `parts` (None), `moods` (None), `portrait_size` ([896, 1152]), `battle_size` ([832, 1216]), `turnaround_size` ([1536, 768]), `sheet_lora` (None), `sheet_lora_strength` (0.8), `mapping` (None)

## `tileable`  (CPU)

Make a texture tile seamlessly (plug-in, forge/night4/tileable.py): offset by half, heal the cross seam — inpainted on the job's checkpoint when a GPU worker runs it (`heal: inpaint`), a blend otherwise (`heal: blend`, CPU) — and verify with the wrap-seam score before/after; refused (the input kept) if it got worse. `input` = picture or a job folder. Outputs: tile.png, tiled_2x2.png, compare.png, report.json.

Required: `input`

Optional (default): `heal` ('auto'), `band` (0.12), `prompt` (None), `checkpoint` (None), `denoise` (0.6), `seed` (-1), `limit` (1.5)

## `icon_batch`  (GPU)

Many item icons in one job (plug-in, forge/night4/icons.py): `items` = [{"id", "name", "description", "category"}] (produce/brief fill it from wanted.json), one family seed per category so a category looks drawn by one hand; each is rendered square, cut out (transparent), saved at `size` and 2×. Prompt template `prompt` with {name} {description} in it (default: "{{icon.house}}, {{icon.<category>}}, {name}: {description}" — the blocks are Fable's). Outputs: icons/<id>.png, icons@2x/<id>.png, contact_<category>.png.

Required: `items`

Optional (default): `prompt` (None), `size` ([256, 256]), `render_size` ([1024, 1024]), `seeds` (None), `checkpoint` (None), `loras` (None), `steps` (None), `cfg` (None), `sampler` (None), `scheduler` (None), `negative` (None), `key` ('#ff00ff'), `tolerance` (40)

## `photo_plate`  (GPU)

One of William's photographs → a painted plate (plug-in, forge/night4/photo.py). `photo` is a PATH (never copied into the repo); it must be listed in the git-ignored games/<game>/refs.local.json with `people: none` or `people: william` (his cameo ruling) or the job refuses. img2img on the scene checkpoint at `target` with `denoise` and ControlNet depth/canny from the photo, then the kit companions (depth, normals, glow, layers) so it lights like any painted scene. Provenance: "William's own photograph" + the path.

Required: `photo`, `prompt`

Optional (default): `target` ([1920, 1080]), `denoise` (0.55), `control` ('canny'), `control_strength` (0.5), `checkpoint` (None), `loras` (None), `seed` (-1), `steps` (None), `cfg` (None), `sampler` (None), `scheduler` (None), `negative` (None), `companions` (True), `graph` ('sdxl')

## `ping`  (CPU)

Plug-in health check (forge/plugins/ping.py): writes ping.txt. If a worker runs it, that worker picks up new plug-in job types without a restart. Output: ping.txt.

Required: 

Optional (default): `say` (None)

## `compile_place`  (CPU)

A place plan (`place`: a path under the forge or the game, `<id>.place.json`) compiled into a walkable stage: <id>.stage.glb (the plan-built solids, modelled in Blender), <id>.things.json (what stands where, the grey boxes' sizes until each model is delivered) and, with `game`, games/<game>/wanted_3d/<id>.json (every generated thing in story order; a thing nobody has described is held, no look guessed; with `hold`, every new entry is held). Output folder: `out` (e.g. the game's assets/stages/<id>) or the job's own. prov.json, report.json.

Required: `place`

Optional (default): `game` (None), `minutes` (15), `out` (None), `hold` (False)

BUILD 63 (the look): a plan may set the compiler's switches — `"windows": "open"` (real openings, glass, curtains), `"trim": true` (crown, wainscot), `"bevel": 1.6`, `"pictures": "engine"` (the game hangs them) — and name a dressing list (`"dressing": "<id>.dressing.json"`, beside the plan: the small things, docs/DRESSING_KINDS.md), which is copied beside the stage as <id>.dressing.json. A plan that sets none compiles as before.

## `scene_big`  (GPU)

A painting larger than one pass (plug-in, forge/night3/big.py): small whole-scene paint from the greybox (`init`) or prompt — or start from `source`, an existing painting — → upscale to `target` → tiled img2img refine (ControlNet tile, + canny from the greybox) → feathered merge → seam scores. Outputs: scene.png, small.png, upscaled.png, tiles/, seams.json, seam_sheet.jpg, contact.png.

Required: `prompt`, `target`

Optional (default): `init` (None), `source` (None), `size` (None), `megapixels` (1.0), `init_denoise` (0.65), `tile` ([1344, 768]), `overlap` (128), `max_step` (2.0), `denoise` (0.3), `tile_strength` (0.6), `canny_strength` (0.4), `checkpoint` (None), `loras` (None), `seed` (-1), `steps` (None), `cfg` (None), `sampler` (None), `scheduler` (None), `negative` (None), `graph` ('sdxl'), `freeu` (False), `upscale_model` (None), `controlnet` (None), `control` (None), `style_prefix` (None)

## `facings_pack`  (CPU)

Single-pose pictures → one facings sheet (plug-in, forge/ops/sprites.py): `input` = a folder of poses named by facing (…_S.png, …_NW.png) or exactly eight in S,SW,W,NW,N,NE,E,SE order. Background removed, one common figure height, feet on one baseline, centred per cell (default 144×216), `mirror` fills a facing from its opposite (['W→E']). Outputs: sheet.png (1152×216), report.json (edge touches), turntable.gif.

Required: `input`

Optional (default): `cell` ([144, 216]), `mirror` (None), `figure_height` (0.92), `baseline` (6), `key` (None), `tolerance` (28)

## `anim_preview`  (CPU)

A sprite sheet → GIF per facing (rows) and a turntable (plug-in). `input` = the sheet, `cell`, `layout` auto|rows|facings, `fps`. Outputs: anim_<facing>.gif, turntable.gif.

Required: `input`

Optional (default): `cell` ([144, 216]), `layout` ('auto'), `fps` (8.0), `turntable_fps` (2.0)

## `turnaround_split`  (CPU)

A 3- or 8-view turnaround sheet → the separate views (plug-in), cut at empty columns. Outputs: view_NN.png.

Required: `input`

Optional (default): `min_gap` (6), `min_width` (12), `key` (None), `tolerance` (28)

## `model_3d`  (GPU)

A picture or a description -> one 3D model, through the art ComfyUI's own TRELLIS.2 / Pixal3D nodes (✦ 1024; TRELLIS.2 for people and everyday things, Pixal3D for buildings). With `image` (a path under the forge, e.g. a picture you picked from a render job) that picture is used; otherwise the picture is painted first with FLUX.2 klein from `prompt` + `always` (default: the game's pose.threed_body / layout.threed_thing block, else the forge's). `kind` body|prop|building picks those defaults. `real_size_m` {height|width|depth} with `tidy` (default true for props and buildings) welds it, removes loose scraps and sets its real size (Blender). Holds the card lock. Output: <name>__<model>.glb, picture.png, prov.json, report.json (+ <name>__<model>_raw.glb when tidied).

Required: 

Optional (default): `image` (None), `prompt` (''), `always` (None), `negative` (None), `kind` ('body'), `model` (None), `seed` (1001), `size` (1024), `unet` ('flux-2-klein-4b.safetensors'), `resolutions` ([1024]), `faces` (60000), `texture` (2048), `seed3d` (None), `texture_conditioning` (None: below 1024 the texture stage reads the first shape stage's conditioning; "upsample" keeps the upsample stage at 1024 for its conditioning), `minutes` (60), `real_size_m` (None), `tidy` (None), `scraps` (0.02), `game` (None), `character` (None), `try_id` (None)

## `rig_body`  (GPU)

A 3D body -> a skeleton (Mixamo-named), in the rigging ComfyUI (engines/rig, port 8189), which it starts and stops itself. `kind` people (default): Make-It-Animatable with the finger bones kept; animal: the seams are welded first (Blender), then UniRig. `glb` is the body (a path under the forge, e.g. a model_3d job's .glb). Holds the card lock (and asks the art ComfyUI to put its models away first). Output: <name>__<rigger>.fbx, <name>__<rigger>_preview.glb, <name>__orientation.png, prov.json, report.json.

Required: `glb`

Optional (default): `kind` ('people'), `use_normal` (False), `no_fingers` (False), `minutes` (30), `game` (None), `character` (None), `try_id` (None)

## `fit_motions`  (CPU)

A rigged body (`fbx`, from rig_body) -> the motion library fitted to it: one .glb with every motion by name, standing on the floor in metres, and a sheet of each motion's length, loop and ground speed (metres a second, measured from the library's root motion and scaled to the body's legs). `height` in metres. `skip`: motions this character never does. `library` / `travel` default to forge.json threed.motion_library / motion_travel (the Quaternius Universal Animation Library, CC0). Blender's Python (the rigging environment's) or threed.blender_exe. Output: <name>_moves.glb, <name>_moves.json, prov.json.

Required: `fbx`

Optional (default): `height` (1.72), `skip` ([]), `clips` ([]), `library` (None), `travel` (None), `minutes` (20), `game` (None), `character` (None), `try_id` (None)

## `grow_tree`  (CPU)

A tree grown by rule from a species sheet and a seed (one seed = one tree, the next seed its sibling). `species`: a sheet's name (the forge's species/ or the game's games/<id>/threed/species/) or a sheet itself ({"name", "numbers": {...}}). `count` trees from `seed` up; `bare` leaves the leaves off. Blender on the processor. Output: <name>_seed<N>[_bare].glb and a picture of each, prov.json.

Required: 

Optional (default): `species` ('broadleaf'), `seed` (11), `count` (1), `bare` (False), `views` (1), `size` (360), `samples` (16), `minutes` (20), `game` (None)

## `line_3d`  (GPU)

The whole 3D line for a list, unattended (what the overnight cast run did): picture -> 3D body -> skeleton -> motions for every body in `list` (a list file, the same format the 2026-11-13 runs read), one report. A body that fails a step is left out of the next; every step skips what is made, so it can be run again. Writes into out/3d/<batch>/ (pictures, models, rig, moves, run.log, REPORT.txt); the job's own folder gets result.json. Approves nothing.

Required: `list`

Optional (default): `only` (None), `skip` ([]), `game` (None)

## `nine_slice`  (CPU)

A painted panel or frame → a nine-slice (plug-in, forge/ops/ui_pieces.py): trimmed, corners/edges detected (or `margins` {left,top,right,bottom}), centre made tileable, `key` (auto or [r,g,b]) removes a flat background first, margins snapped to a multiple of 3 (UI is 640×360 ×3), `scale` to resize. Outputs: piece.png, piece.json (Godot NinePatchRect patch_margin_*), preview.png (stretched to three sizes).

Required: `input`

Optional (default): `margins` (None), `scale` (1.0), `snap` (3), `tileable` (True), `key` (None)

## `button_states`  (CPU)

One button picture → normal / hover / pressed / disabled by tone only (plug-in). Outputs: <name>_normal.png … and states.png.

Required: `input`

## `lipsync`  (CPU)

BUILD 71: a recording (and its line) → <name>.mouth.json by Rhubarb Lip Sync.

Required: `sound`

Optional (default): `text` (''), `language` ('en'), `out` (None)

## `hear`  (CPU)

BUILD 71: a recording → the words Whisper large-v3 hears, a time on each; with a script, the words that differ.

Required: `sound`

Optional (default): `script` (''), `language` ('en'), `device` ('cpu'), `names` (None)

## `speak`  (CPU)

BUILD 71: a line in a voice from a voice engine (its own environment).

Required: `engine`, `text`

Optional (default): `voice` (None), `seed` (1), `device` ('cpu')
