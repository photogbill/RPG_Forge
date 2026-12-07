"""Blender: one downloaded model (FBX, OBJ or .blend) to one .glb with its surfaces, at real size (BUILD 108).

Run by `forge.threed.shelf_local` through `forge.blenderrun` (its turns; --factory-startup; the processor only):
    blender --background --factory-startup --python profile_boot.py -- --script to_glb.py -- <in> <out.glb> [<folder>]

* Only the first level of detail is kept (objects named ..._LOD1.._LOD9 are removed: a scanned asset often carries six).
* A material with no picture is wired from the pictures beside the model, by their names: albedo / basecolor / diffuse,
  normal (OpenGL; a DirectX normal has its green flipped), roughness (or gloss, inverted), metalness, AO, opacity
  (cut-out leaves). Displacement is not used (the game does not tessellate).
* A BlenderKit asset's own record (`asset_data` on the object, the add-on's field) gives its licence; the line printed
  at the end carries it so the shelf can refuse what is not allowed.
Prints one line `TO_GLB {json}` and ends with os._exit (some Blenders fall over while shutting down).
"""
import json
import os
import re
import sys
from pathlib import Path

import bpy  # noqa: E402  (Blender only)

argv = sys.argv[1:]
src, dst = Path(argv[0]), Path(argv[1])
folder = Path(argv[2]) if len(argv) > 2 else src.parent
result = {"in": str(src), "out": str(dst), "ok": False, "notes": []}


def say(s):
    result["notes"].append(s)


try:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ext = src.suffix.lower()
    if ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=str(src))
    elif ext == ".obj":
        try:
            bpy.ops.wm.obj_import(filepath=str(src))
        except AttributeError:
            bpy.ops.import_scene.obj(filepath=str(src))
    elif ext == ".blend":
        with bpy.data.libraries.load(str(src), link=False) as (data_from, data_to):
            data_to.objects = list(data_from.objects)
        for ob in data_to.objects:
            if ob is not None:
                bpy.context.scene.collection.objects.link(ob)
    elif ext in (".gltf", ".glb"):
        bpy.ops.import_scene.gltf(filepath=str(src))
    else:
        raise SystemExit(f"cannot read {ext}")

    # licence a BlenderKit asset carries on itself
    for ob in bpy.data.objects:
        ad = ob.get("asset_data")
        if ad:
            try:
                ad = ad.to_dict()
            except AttributeError:
                pass
            lic = (ad or {}).get("license") if isinstance(ad, dict) else None
            if lic:
                result["licence_found"] = {"royalty_free": "BlenderKit Royalty-Free", "cc_zero": "CC0"}.get(lic, lic)
                result["asset_name"] = (ad or {}).get("name")
                break

    lod = re.compile(r"_LOD[1-9]\b|_lod[1-9]\b|LOD[1-9]$")
    removed = 0
    for ob in list(bpy.data.objects):
        if lod.search(ob.name):
            bpy.data.objects.remove(ob, do_unlink=True)
            removed += 1
    if removed:
        say(f"kept the first level of detail ({removed} lower ones left out)")

    pics = [p for p in folder.rglob("*") if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".tga", ".tif", ".tiff", ".exr")]
    # a pack keeps many assets in one folder: keep the pictures that share the model's own id word (a scanned asset's
    # files share one, e.g. "..._yhejbjh_LOD0.fbx" and "yhejbjh_2K_Albedo.jpg")
    common = {"lod0", "lod1", "high", "medium", "low", "raw", "mesh", "model", "fbx", "obj", "var1", "var2", "var3"}
    words = [w for w in re.split(r"[_\-. ]+", src.stem.lower()) if len(w) >= 5 and w not in common]
    own = [p for p in pics if any(w in p.stem.lower() for w in words)]
    if own:
        pics = own

    def pick(*keys, avoid=()):
        best = None
        for p in pics:
            n = p.stem.lower()
            if any(k in n for k in keys) and not any(a in n for a in avoid):
                if best is None or len(p.stem) < len(best.stem):
                    best = p
        return best

    maps = {"colour": pick("albedo", "basecolor", "base_color", "diffuse", "_col", "color"),
            "normal": pick("normal", "_nrm", "_nor", avoid=("bump",)),
            "rough": pick("roughness", "_rough"), "gloss": pick("gloss"),
            "metal": pick("metalness", "metallic", "_metal"), "ao": pick("_ao", "occlusion", "ambientocclusion"),
            "opacity": pick("opacity", "alpha", "mask")}
    # BUILD 137: the one-letter endings many game-asset packs use (T_Gun_C, _N, _R, _M, _AO)
    ends = {"colour": ("_c", "_bc", "_d", "_basecolour"), "normal": ("_n", "_nm"), "rough": ("_r",), "metal": ("_m", "_mt")}
    for ch, es in ends.items():
        if not maps.get(ch):
            maps[ch] = next((p for p in pics if any(p.stem.lower().endswith(e) for e in es)), None)
    dx = bool(maps["normal"] and ("dx" in maps["normal"].stem.lower() or "directx" in maps["normal"].stem.lower()))

    def wire(mat):
        mat.use_nodes = True
        nt = mat.node_tree
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
            out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None) or nt.nodes.new("ShaderNodeOutputMaterial")
            nt.links.new(bsdf.outputs[0], out.inputs[0])
        if bsdf.inputs["Base Color"].is_linked:
            return False

        def tex(path, colour=True):
            t = nt.nodes.new("ShaderNodeTexImage")
            t.image = bpy.data.images.load(str(path), check_existing=True)
            if not colour:
                t.image.colorspace_settings.name = "Non-Color"
            return t
        if maps["colour"]:
            nt.links.new(tex(maps["colour"]).outputs["Color"], bsdf.inputs["Base Color"])
        if maps["rough"]:
            nt.links.new(tex(maps["rough"], False).outputs["Color"], bsdf.inputs["Roughness"])
        elif maps["gloss"]:
            inv = nt.nodes.new("ShaderNodeInvert")
            nt.links.new(tex(maps["gloss"], False).outputs["Color"], inv.inputs["Color"])
            nt.links.new(inv.outputs["Color"], bsdf.inputs["Roughness"])
        if maps["metal"]:
            nt.links.new(tex(maps["metal"], False).outputs["Color"], bsdf.inputs["Metallic"])
        if maps["normal"]:
            nm = nt.nodes.new("ShaderNodeNormalMap")
            t = tex(maps["normal"], False)
            if dx:
                sep = nt.nodes.new("ShaderNodeSeparateColor")
                comb = nt.nodes.new("ShaderNodeCombineColor")
                inv = nt.nodes.new("ShaderNodeMath")
                inv.operation = "SUBTRACT"
                inv.inputs[0].default_value = 1.0
                nt.links.new(t.outputs["Color"], sep.inputs["Color"])
                nt.links.new(sep.outputs[0], comb.inputs[0])
                nt.links.new(sep.outputs[1], inv.inputs[1])
                nt.links.new(inv.outputs[0], comb.inputs[1])
                nt.links.new(sep.outputs[2], comb.inputs[2])
                nt.links.new(comb.outputs["Color"], nm.inputs["Color"])
            else:
                nt.links.new(t.outputs["Color"], nm.inputs["Color"])
            nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
        if maps["opacity"]:
            nt.links.new(tex(maps["opacity"], False).outputs["Color"], bsdf.inputs["Alpha"])
            try:
                mat.blend_method = "CLIP"
            except (AttributeError, TypeError):
                pass
        return True

    wired = 0
    for ob in bpy.data.objects:
        if ob.type != "MESH":
            continue
        if not ob.data.materials:
            ob.data.materials.append(bpy.data.materials.new(ob.name + "_mat"))
        for m in ob.data.materials:
            if m and wire(m):
                wired += 1
    if wired:
        say(f"surfaces wired from the pictures beside it ({', '.join(k for k, v in maps.items() if v)}"
            + ("; DirectX normal turned to OpenGL" if dx else "") + ")")

    meshes = [ob for ob in bpy.data.objects if ob.type == "MESH"]
    if not meshes:
        raise SystemExit("no mesh in the file")
    dst.parent.mkdir(parents=True, exist_ok=True)
    kw = dict(filepath=str(dst), export_format="GLB", use_selection=False, export_apply=True,
              export_draco_mesh_compression_enable=False)
    try:
        bpy.ops.export_scene.gltf(export_image_format="AUTO", **kw)
    except TypeError:
        bpy.ops.export_scene.gltf(**kw)
    result.update(ok=dst.exists(), meshes=len(meshes))
except BaseException as ex:  # noqa: BLE001 — the line below says what went wrong
    result["error"] = f"{type(ex).__name__}: {ex}"
print("TO_GLB " + json.dumps(result), flush=True)
rd = os.environ.get("FORGE_RUN_DIR")
if rd:
    try:
        Path(rd, "result.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    except OSError:
        pass
sys.stdout.flush()
os._exit(0)
