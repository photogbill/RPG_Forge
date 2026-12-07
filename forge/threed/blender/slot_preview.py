"""Material candidates on a built place's named surfaces (BUILD 137 Part 3) — a Blender script, run by forge.blenderrun
with the place's .blend open:

    python -m forge.blenderrun run forge/threed/blender/slot_preview.py --blend <place>.blend --wait -- \
        --sets <sets.json> --stage <stage.json> [--views 2] [--samples 24] [--width 720] [--height 450]

sets.json is a list of sets, each one picture of the place with one candidate on every named surface:
    [{"label": "candidate 1", "slots": {"<material name>": {"colour": png, "normal": png, "rough": png, "tile_m": 2.0}}}]
A surface a set does not name keeps what it has. The pictures are taken on the processor (Cycles, CPU), from where a
player stands (the stage's spawns and entrances, looking at the middle), lit by the rooms' own lamps. Each set's textures
are projected from the object's own coordinates (box projection, `tile_m` metres a repeat), so a surface reads at its
real scale whatever its UVs. Writes <out>/<set>_v<k>.png and preview.json. Nothing is saved into the .blend.
Nothing here names a game.
"""
from __future__ import annotations

import json
import math
import os
import re
import sys
import time
from pathlib import Path

import bpy
from mathutils import Vector


def _args() -> dict:
    a, out = sys.argv[1:], {}
    i = 0
    while i < len(a):
        if a[i].startswith("--") and i + 1 < len(a):
            out[a[i][2:]] = a[i + 1]
            i += 2
        else:
            i += 1
    return out


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(s).lower()).strip("_")[:40] or "set"


def _img(path: str, non_colour: bool):
    im = bpy.data.images.load(str(path), check_existing=True)
    if non_colour:
        try:
            im.colorspace_settings.name = "Non-Color"
        except Exception:  # noqa: BLE001
            pass
    return im


def dress(mat, ch: dict) -> None:
    """Replace a material's nodes with the candidate's channels, box-projected at tile_m metres a repeat."""
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    s = 1.0 / max(0.05, float(ch.get("tile_m") or 2.0))
    mp.inputs["Scale"].default_value = (s, s, s)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    def tex(path, non_colour):
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = _img(path, non_colour)
        t.projection = "BOX"
        t.projection_blend = 0.25
        nt.links.new(mp.outputs["Vector"], t.inputs["Vector"])
        return t
    if ch.get("colour"):
        nt.links.new(tex(ch["colour"], False).outputs["Color"], bsdf.inputs["Base Color"])
    if ch.get("rough"):
        nt.links.new(tex(ch["rough"], True).outputs["Color"], bsdf.inputs["Roughness"])
    if ch.get("normal"):
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = float(ch.get("normal_strength") or 1.0)
        nt.links.new(tex(ch["normal"], True).outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])


def setup(sc, stage: dict, samples: int, w: int, h: int) -> list:
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = samples
    try:
        sc.cycles.use_denoising = True
        sc.cycles.denoiser = "OPENIMAGEDENOISE"
    except Exception:  # noqa: BLE001
        pass
    sc.cycles.max_bounces = 4
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = w, h, 100
    sc.render.image_settings.file_format = "PNG"
    try:
        sc.view_settings.view_transform = "AgX"
    except Exception:  # noqa: BLE001
        pass
    if sc.world is None:
        sc.world = bpy.data.worlds.new("world")
    sc.world.use_nodes = True
    bg = sc.world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.01, 0.01, 0.012, 1)
        bg.inputs["Strength"].default_value = 0.2
    helpers, k = [], 0
    step = 10.0                                        # a lamp every 10 m along each room, so a big hall is lit through
    for r in (stage.get("rooms") or []):
        x0, y0, x1, y1 = r["rect"][:4]
        nx, ny = max(1, round((x1 - x0) / step)), max(1, round((y1 - y0) / step))
        for i in range(nx):
            for j in range(ny):
                if k >= 240:
                    break
                L = bpy.data.lights.new(f"pv_lamp{k}", "POINT")
                L.energy, L.color, L.shadow_soft_size = 900.0, (1.0, 0.9, 0.78), 0.6
                o = bpy.data.objects.new(f"pv_lamp{k}", L)
                o.location = (x0 + (i + 0.5) * (x1 - x0) / nx, y0 + (j + 0.5) * (y1 - y0) / ny,
                              r.get("z", 0) + min(r.get("h", 3.0), 6.0) - 0.5)
                sc.collection.objects.link(o)
                helpers.append(o)
                k += 1
    return helpers


def views(stage: dict, n: int) -> list:
    """From where a player stands: down the room the spawn is in (its long way), then across it at the nearer wall."""
    b = stage.get("bounds") or [-10, -10, 0, 10, 10, 3]
    cx, cy = (b[0] + b[3]) / 2, (b[1] + b[4]) / 2
    out = []
    for p in list(stage.get("spawns") or []) + list(stage.get("entrances") or []):
        if len(out) >= n:
            break
        z = (p[2] if len(p) > 2 else 0) + 1.6
        room = next((r for r in stage.get("rooms") or [] if r["rect"][0] <= p[0] <= r["rect"][2] and r["rect"][1] <= p[1] <= r["rect"][3]), None)
        if room is None:
            out.append(((p[0], p[1], z), (cx, cy, z - 0.4)))
            continue
        x0, y0, x1, y1 = room["rect"][:4]
        if x1 - x0 >= y1 - y0:                         # long way along x: look to the farther end, then at the nearer side wall
            fx = x1 if (x1 - p[0]) > (p[0] - x0) else x0
            out.append(((p[0], p[1], z), (fx, (y0 + y1) / 2, z - 0.6)))
            wy = y1 if (y1 - p[1]) < (p[1] - y0) else y0
            out.append(((p[0], p[1], z), (p[0] + 2.0, wy, z - 0.8)))
        else:
            fy = y1 if (y1 - p[1]) > (p[1] - y0) else y0
            out.append((((p[0], p[1], z)), ((x0 + x1) / 2, fy, z - 0.6)))
            wx = x1 if (x1 - p[0]) < (p[0] - x0) else x0
            out.append(((p[0], p[1], z), (wx, p[1] + 2.0, z - 0.8)))
    out = out[:n]
    while len(out) < n:
        ang = math.radians(225 + 90 * len(out))
        rr = max(b[3] - b[0], b[4] - b[1]) * 0.35
        out.append(((cx + rr * math.cos(ang), cy + rr * math.sin(ang), 1.6), (cx, cy, 1.2)))
    return out


def main() -> int:
    a = _args()
    out = Path(os.environ.get("FORGE_RUN_DIR") or a.get("out") or ".")
    sets = json.loads(Path(a["sets"]).read_text(encoding="utf-8"))
    stage = json.loads(Path(a["stage"]).read_text(encoding="utf-8"))
    sc = bpy.context.scene
    setup(sc, stage, int(a.get("samples", 24)), int(a.get("width", 720)), int(a.get("height", 450)))
    cams = []
    for k, (eye, target) in enumerate(views(stage, int(a.get("views", 2)))):
        c = bpy.data.cameras.new(f"pv_eye{k}")
        c.lens, c.clip_start, c.clip_end = 18, 0.05, 1000
        o = bpy.data.objects.new(f"pv_eye{k}", c)
        o.location = eye
        o.rotation_euler = (Vector(target) - Vector(eye)).to_track_quat("-Z", "Y").to_euler()
        sc.collection.objects.link(o)
        cams.append(o)
    have = {m.name for m in bpy.data.materials}
    report = {"sets": [], "missing_slots": []}
    for st in sets:
        missing = [s for s in st.get("slots") or {} if s not in have]
        report["missing_slots"] += [s for s in missing if s not in report["missing_slots"]]
        for slot, ch in (st.get("slots") or {}).items():
            if slot in have:
                dress(bpy.data.materials[slot], ch)
        pics = []
        for k, cam in enumerate(cams):
            sc.camera = cam
            f = out / f"{_slug(st.get('label'))}_v{k + 1}.png"
            sc.render.filepath = str(f)
            t = time.time()
            bpy.ops.render.render(write_still=True)
            pics.append({"file": f.name, "s": round(time.time() - t, 1)})
        report["sets"].append({"label": st.get("label"), "pictures": pics})
        print(f"slot_preview: {st.get('label')}: {len(pics)} picture(s)", flush=True)
    (out / "preview.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    main()
