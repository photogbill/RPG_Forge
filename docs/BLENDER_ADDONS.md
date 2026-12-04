# Blender add-ons on William's PC (Blender 5.3)

*Inventory by Claude Opus, 2026-11-21 01:50 (William, 01:46: "Every tool I can give you to help, I will … take an inventory"). The forge's own background runs use `--factory-startup`, so none of these load there unless a job names a profile (BUILD 98 Part 1a). Keep this list current when anything is added or removed.*

## Installed by Opus, 2026-11-21 (extensions.blender.org, GPL, free)

| Profile | Add-ons |
|---|---|
| buildings | Archimesh, Arch Generator, HiFi Architecture Builder, Gorani, TRZX Megacity, Bagapie |
| interiors | Home Builder 5, Archimesh |
| trees | Sapling Tree Gen, Modular Tree, Easy Tree, Space Colonization Tree Generator, IvyGen, Tree Wind Paint |
| scatter | Place Helper, Scatter Objects, Bagapie |
| ruins | Cell Fracture, H-Style RBD Nodes |
| materials | BAM AutoMat, BAM Decalit, Mat-Baker, The Better Baker, Texture Mixer, Material Randomizer Pro, PropGon UV Trim, Texel Kit |
| retopo_bake | CurioMesh, Relief Rebake, LODGen, Bake To Single Material, NK Combine & Bake |
| terrain | Erosion Terrain, PTerrain, SRTM Terrain Importer, Terrain Mixer (2026-11-23) |
| godot_export | Goblend, OMI Physics Body glTF, Bezier Curves to Godot Path3D |
| animals / motion | Animal Animator, OpenVAT, Dynamic Skinning, AnimAll, Skinify Rig (2026-11-23) |
| cloth | ClothDrop Reborn |
| sky | Dynamic Sky, Sun Position, Easy Clouds (2026-11-23) |
| hard surface | CAD Sketcher, Bool Tool, Extra Mesh Objects, Edit Mesh Tools, F2, Snap Line, Tissue, Node Arrange |
| libraries | Poly Haven Lite, ambientCG Lite: in Blender 5.3 these are remote libraries in the Asset Browser, not add-ons (both CC0) |

## Installed by Opus from their authors, 2026-11-21 (William: "Go ahead an fetch each that you recommend")

- **BlenderKit** v3.21.7.261119 (github.com/BlenderKit; the free library: CC0 and Royalty-Free; RF is fine in the game as long as files aren't shipped loose). Kept: `_incoming\addons\blenderkit-v3.21.7.261119.zip` (sha256 762c731f…77c5).
- **BlenderGIS** (github.com/domlysz/BlenderGIS, master; GPL): OpenStreetMap, terrain, imagery for reference. On first enable it fetched its own FreeImage DLL (from domlysz/freeimage_bin) into the user's imageio folder. GDAL and PyProj are not present, so its reprojection is limited. Kept: `_incoming\addons\BlenderGIS-master.zip` (sha256 62fe4c73…316b).

## Installed 2026-11-21 01:55 from William's downloads (Gumroad)

- **blosm 2.8.1** (Prochitecture, GPL-3.0, extension): OpenStreetMap streets and buildings, terrain, imagery. Its data folder is set to `D:\RPG_Forge\local\blosm_data`. **Use OpenStreetMap only in the game.** blosm can also import Google 3D Tiles, whose terms don't allow use in a game. OpenStreetMap needs a credit line in the game's credits (ODbL).
- **Buildify 1.0** (Pavel Oliva): a geometry-nodes library in a .blend, not an add-on. It is kept at `D:\RPG_Forge\local\blender_assets\buildify\buildify_1.0.blend` and added to the Asset Browser as the **Buildify** library. Free for commercial work; the node graph itself may not be resold.

The downloads are kept in `D:\RPG_Forge\_incoming\addons\`.

## Installed by William (found 2026-11-21 01:48)

| Add-on | What it gives us |
|---|---|
| MPFB (MakeHuman for Blender) 2.0.18 | Human base bodies with clean topology and rigs, for NPCs and for fitting generated people. Check each asset pack's licence; the base assets are CC0. |
| CloudRig 2.2.32, Mixamo Rig 1.2.3, Wiggle Bones 1.1.2 | Rigging; Mixamo control rigs (William has Mixamo through Adobe); secondary motion for hair, capes, tails, ears |
| SMEAR 1.1.8 | Smear frames for fast moves (attack specials) |
| Brushstroke Tools 1.2.3 | Painterly strokes on 3D: candidates for the painted vistas (BUILD 98 Part 5) |
| ND 2.2.1, LoopTools 4.7.7, Cut Plane 1.2.0, EdgeFlow 1.1.2, PolyQuilt 1.46.8, Extra Curve Objects 0.2.0 | Hard-surface modelling and retopology: the motorcycle, the van, hero clean-up |
| Mio3 UV 2.2.0, UniV 4.0.0, Texel Density Checker | UV layout and texel density for hero assets |
| Ucupaint 3.0.2 | Layered texture painting (wear, dirt) |
| 3D Print Toolbox 1.5.0 | Mesh checks (non-manifold, thin walls, intersections): useful on generated models |
| A.N.T. Landscape 0.2.0 | Terrain look-dev |
| MCP 1.0.3 | The Blender connector Claude uses |

Built in and enabled: Cycles, glTF 2.0, FBX, BVH, SVG, UV Layout, Node Wrangler, Pose Library, Rigify.

## Review, 2026-11-21 02:45 (Claude Opus, BUILD 98 lane; William 02:22: "review all the new add-on's to blender")

Read live from William's Blender 5.3: **92 add-on modules, 78 enabled**, newest installed at 01:53 (Blosm). Nothing has been installed into this Blender since then; an add-on downloaded but not yet installed (or installed in another Blender) does not show here.

**Every enabled add-on now has a forge profile** (`forge\threed\blender\profiles.json`, 17 profiles: trees, buildings, interiors, scatter, ruins, materials, retopo_bake, terrain, osm, godot_export, animals, cloth, hard_surface, sky, people, painterly, uv). A job names one, and only that profile's add-ons load, through `blender.run` (connector) or `python -m forge.blenderrun run`. The forge's own world-queue Blender stays `--factory-startup` with none of them.

What each matters for in a game's first town, the ones that carry the most first:

| For | Add-ons | Notes |
|---|---|---|
| Trees and plants (98 Part 7) | Modular Tree, Sapling, Space Colonization, Easy Tree, IvyGen, **Tree Wind Paint** | Modular Tree for the hero species (dawn redwood, redwood, fruit trees); Sapling for quick bare-winter forms; Tree Wind Paint writes the wind colours Godot's sway shader reads |
| The house kit (98 Part 4) | **Buildify** (Asset Browser), Archimesh, Arch Generator, HiFi Architecture Builder, Bagapie | Buildify's modular graph is the base; Bagapie for railings, fences, ivy, arrays; Archimesh for windows and doors |
| Interiors | Home Builder 5 (with its own asset library), Archimesh | |
| Ground and dressing | Bagapie, Place Helper, Scatter Objects, BAM Decalit | |
| Materials from William's photos (Part 3) | **BAM AutoMat**, Texture Mixer, Material Randomizer Pro, PropGon UV Trim, Texel Kit, Ucupaint, the bakers | AutoMat makes a material from a folder of maps: the scans' last step |
| Generated models made game-ready | **CurioMesh**, PolyQuilt, EdgeFlow, LoopTools, Relief Rebake, **LODGen**, Bake To Single Material, NK Combine & Bake, **3D Print Toolbox** | 3D Print Toolbox's non-manifold and intersection checks are worth running on TRELLIS models (a future world-queue check) |
| Into Godot | **Goblend**, **OMI Physics Body** (collision shapes), Bezier Curves to Path3D | |
| Animals (Part 8) | Animal Animator (0.1.0, young: test before relying on it), OpenVAT, Dynamic Skinning, Wiggle Bones | OpenVAT also for laundry and flags |
| Painted vistas (Part 5) | Brushstroke Tools (+ its library), TRZX Megacity, Gorani, Dynamic Sky, Sun Position | Megacity is for big-city skylines, not for a rural horizon |
| The War layer | Cell Fracture, H-Style RBD Nodes, Bool Tool | |
| Hero vehicles (Part 2) | CAD Sketcher, ND, Bool Tool, F2, Snap Line, Tissue, Extra Mesh/Curve Objects, Cut Plane | |
| People | MPFB, CloudRig, Mixamo Rig, Rigify, SMEAR | MPFB's base assets are CC0; check each extra asset pack's own licence before use |
| Real places | Blosm, BlenderGIS, PTerrain, SRTM | OpenStreetMap only, credited (ODbL); never Blosm's Google 3D Tiles |

**Found while reviewing (nothing changed in Blender):**
- **"Blendkit" is BlenderKit, renamed** (June 2026, at the Blender Foundation's request; blendkit.com). The add-on, its repository entry `www.blendkit.com` and its bundled local client (`bk_client-windows-x86_64.exe`, which talks only to blendkit.com) are the real thing. Blendkit also released a **Godot add-on** in August 2026: worth a look for the game side, under the same CC0 / Royalty-Free rules.
- **Poly Haven Lite and ambientCG Lite now load** (they are remote Asset Browser libraries in 5.3, and the restart fixed them).
- **BlenderGIS** put a FreeImage DLL in Blender's user folder on C: when first enabled. That is Blender's own add-on folder, not forge data, so it is left as it is.
- The **User Library** asset folder is on OneDrive (`Documents\Blender\Assets`). Nothing of the forge's goes there; the forge's own Blender assets live in `D:\RPG_Forge\local\blender_assets\`.
- Two profiles were missing add-ons when first written; fixed: PolyQuilt, Cut Plane, EdgeFlow, LoopTools → retopo_bake; Extra Curve Objects, Cut Plane → hard_surface; SMEAR → animals and people; Node Arrange's module name.

## Installed by William, 2026-11-23 17:30–17:35 (extensions.blender.org, GPL, free; read live 18:05)

Ten add-ons. Nine are in profiles now (`forge\threed\blender\profiles.json`, now 19 profiles); one is left out on purpose.

| Add-on (module `bl_ext.blender_org.…`) | Profile | What it gives us |
|---|---|---|
| Easy Clouds 2.2.0 (`easy_clouds`) | sky | Volumetric cloud layers for the painted skies and the sky domes, alongside Dynamic Sky and Sun Position |
| Terrain Mixer 3.1.3 (`terrainmixer`) | terrain | Layered terrain shading by height and slope (grass to dirt to rock), so heightmaps from SRTM/PTerrain come out painted rather than one colour |
| Mesh Repair Tools 4.0.2 (`mesh_repair_tools`) | retopo_bake | Holes, flipped normals, loose parts and non-manifold edges fixed in one pass: the usual faults on generated (TRELLIS) models, before the bake |
| Material Library 0.6.0 (`material_library`) | materials | A browsable shelf of saved materials inside Blender: where the downloaded Poly Haven / ambientCG sets can be kept ready to drop on |
| AnimAll 0.14.0 (`animall`) | animals, people | Keys on vertices, shape keys and UVs, not only bones: blinks, breathing, ear flicks, mouth shapes |
| Skinify Rig 0.11.2 (`skinify_rig`) | animals | A quick skin mesh round an armature: a fast stand-in body to check an animal's motions before the real body is fitted |
| Lip Sync 2.3.2 (`iocgpoly_lip_sync`) | people | Mouth shapes keyed from a voice file, for talking heads in scenes. Installed but switched off in this Blender; a people job switches it on for that run only |
| Tri-lighting 0.2.1 (`tri_lighting`) | lighting (new) | Key, fill and rim lights in one click: the same light every time for review strips and portraits, so they compare fairly |
| Autodesk 3D Studio 3.0.2 (`autodesk_3ds_format`) | imports (new) | Reads old `.3ds` models, which some free packs still ship |

**Left out: IKEA Browser 0.4.0 (`ikea_browser`).** The add-on is fine, but the models it fetches are IKEA's own product models, with no licence to put them in a game we ship. It stays installed in William's Blender for his own use; no profile loads it, and `profiles.json` says why under `licences`. For furniture the forge uses the CC0 sets (Poly Haven models, Kenney's furniture kits, Quaternius) and its own generated pieces.


## Hair, read live 2026-11-27 17:20 (Claude Opus, BUILD 115 Part 0)

Blender 5.3 now has **108 add-on modules, 95 enabled**. What is there for hair, and what is new since 2026-11-23:

| Add-on (module) | Version | Licence | What it gives hair |
|---|---|---|---|
| MPFB (`bl_ext.blender_org.mpfb`) | 2.0.18 | GPL-3.0 (code), base assets CC0 | Human bodies; hair comes in MakeHuman **asset packs**, and **none is installed** (its user-data folder is empty; the system data holds only the base mesh, rigs, poses and skin node trees). Used here for a plain CC0 head to try hair on |
| Wiggle Bones (`wiggle_bones`) | 1.1.2 | GPL-3.0 | Bone jiggle in Blender (a fixed Wiggle 2 for 5.x): a preview of sway, bakeable |
| **Wiggle 2: RTX Edition** (`wiggle_2`), new 11-23 18:55 | 2.4.0 | GPL-3.0 | The same, newer. Not in the 11-23 table |
| **VRM format** (`vrm`), new 11-26 14:43 | 4.10.5 | MIT or GPL-3.0 | VRM's **spring bones** (hair/skirt chains with colliders) in Blender. The nearest thing installed to "hair bones that sway"; a reference for our own spring, not a dependency |
| Adobe Substance 3D (`Substance3DInBlender`), new 11-26 | 3.1.0 | GPL-3.0 (bundled gpl-3.0.txt) | .sbsar materials: could paint hair-card textures if a hair .sbsar is ever bought; none is |
| Substance Textures Importer (`substance_textures_importer`), new 11-26 | 7.2.0 | GPL-3.0 | Hooks a folder of maps to a material by name: useful on downloaded hair whose maps came loose |
| AnimAll, Rigify, CloudRig, Mixamo Rig | — | GPL | Keys on shape keys (a hair pose as a shape), rigs |
| Built in: hair curves + `procedural_hair_node_assets.blend` | 5.3 | GPL | Generate, clump, curl, frizz, braid curves on a surface. Curves do not reach a game as they are: they must be laid into cards (strips) |

Also new, not hair: **Blendkit** 3.21.7 reinstalled 11-24, **Archipack** 1.3.8 (11-24, switched off), **Mixamo Rig** 1.11.11 installed again as a scripts add-on (switched off; the profiles load the extension).

**No add-on in this Blender grooms hair**: no hair-card tool, groom tool or wig library. So there is no route D. The installed help is for the *motion* (Wiggle Bones, Wiggle 2, VRM spring bones) and for a head to try on (MPFB).

**Profile `hair`** (in `profiles.json`): MPFB, Wiggle Bones, Wiggle 2, VRM, AnimAll, Rigify.

**The 23 hair downloads from Fab** (`local\libraries\megascans\`): licences looked up on each listing by hand, 2026-11-27: the eleven **Pocolov Hair** are **CC-BY 4.0** (credit line in each `licence.json`); the other twelve are **Fab Standard License** (Akonyh.91, NoEdge, 1.imkali, allpolovinkina). None is marked for Unreal Engine only. Each `licence.json` now says `"shelf": "hair"` and keeps a `skip` so no hair is ever offered as a prop; Part 1 makes the hair shelf read them. Six NoEdge downloads carry a whole Character Creator–style base body (Body, Eye, EyeOcclusion, TearLine, Teeth, Tongue) under the hair: only the hair mesh would ever be used, and that is a question for William.
