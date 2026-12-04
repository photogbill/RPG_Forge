"""Paint-source sets (BUILD 126): finish what a game's paint-source still mode wrote, check it, and sheet it.

A set is one frame of a place for the painter, in its own folder (`<camera>_<nn>/`): `colour.png` (flat light, nobody in
it), `depth_rg.png` (the engine's depth, 16 bits carried in two bytes: red high, green low, near white), `what.png` (one
flat colour a pixel from the set's legend) and `set.json`. The game writes those; this finishes them:

    depth.png     16-bit grey, near white (65535 at near_m, 0 at far_m and the sky) — given to a repaint as its depth lock
                  as it is, never guessed again from the picture;
    what.png      snapped to the legend (a renderer's rounding can move a colour by a step; anything further is counted,
                  not hidden);
    set.json      + "checks": same size, every `what` pixel a legend colour, the sky where the depth is empty (colour,
                  depth and what line up to the pixel), nobody in it — and "finished".

`sheet(place_folder)` puts every set of a place on one contact sheet (colour | depth | what), stamped "greybox — stand-in
art" when the place has a GREYBOX.txt. Pure: Pillow + numpy, no engine, nothing named for a game.

    python -m forge.ops.paint_set <folder>      a set, a place (all its sets + the sheet), or a run (every place)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

SNAP = 6                 # how far (summed over the three channels) a `what` pixel may sit from its legend colour
SKY_CLASS = "sky_or_void"
EMPTY_CLASSES = ("sky_or_void", "void")   # BUILD 127: where nothing is drawn, an interior's what says void, the outdoors' sky
STAMP = "greybox — stand-in art"


def _read(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _rgb(p: Path) -> np.ndarray:
    with Image.open(p) as im:
        return np.asarray(im.convert("RGB"), dtype=np.uint8)


def depth16(rg: np.ndarray) -> np.ndarray:
    """The 16-bit depth carried in two bytes (red high, green low)."""
    return (rg[..., 0].astype(np.uint16) << 8) | rg[..., 1].astype(np.uint16)


def save16(arr: np.ndarray, p: Path) -> None:
    Image.fromarray(arr.astype(np.uint16)).save(p)


def load16(p: Path) -> np.ndarray:
    with Image.open(p) as im:
        return np.asarray(im, dtype=np.uint16) if im.mode.startswith("I") else (np.asarray(im.convert("L"), dtype=np.uint16) * 257)


def stretch8(a: np.ndarray) -> np.ndarray:
    """A 16-bit depth as 8 bits, stretched linearly over the frame's own nearest–farthest (a walking frame spans ~30 m of
    the camera's 240): near stays white, the empty sky stays black, nothing is guessed — only spread over 8 bits."""
    drawn = a > 0
    if not drawn.any():
        return np.zeros(a.shape, np.uint8)
    lo, hi = int(a[drawn].min()), int(a[drawn].max())
    out = np.zeros(a.shape, np.float32)
    out[drawn] = 1.0 + (a[drawn].astype(np.float32) - lo) / max(hi - lo, 1) * 254.0
    return np.clip(np.round(out), 0, 255).astype(np.uint8)


def depth8(p: Path, dest: Path) -> Path:
    """An 8-bit copy of a 16-bit depth (for a ControlNet that reads 8 bits): the engine's depth, stretched (stretch8)."""
    Image.fromarray(stretch8(load16(p))).convert("RGB").save(dest)
    return dest


def snap_what(what: np.ndarray, legend: dict, rows: int = 128) -> tuple[np.ndarray, dict]:
    names = list(legend)
    cols = np.array([legend[n] for n in names], dtype=np.int16)                       # (k, 3)
    h = what.shape[0]
    idx = np.empty(what.shape[:2], dtype=np.int16)
    best = np.empty(what.shape[:2], dtype=np.int16)
    for y in range(0, h, rows):                                                        # a band at a time: a 2048² tile
        part = what[y:y + rows].astype(np.int16)                                       # would be 300 MB at once
        d = np.zeros(part.shape[:2] + (len(names),), dtype=np.int16)
        for c in range(3):
            d += np.abs(part[..., c:c + 1] - cols[None, None, :, c])
        i = d.argmin(-1)
        idx[y:y + rows] = i
        best[y:y + rows] = np.take_along_axis(d, i[..., None], -1)[..., 0]
    out = cols[idx].astype(np.uint8)
    share = {names[i]: round(float((idx == i).mean()), 4) for i in range(len(names)) if (idx == i).any()}
    return out, {"exact": int((best == 0).sum()), "snapped": int(((best > 0) & (best <= SNAP)).sum()),
                 "off_legend": int((best > SNAP).sum()), "share": share, "_idx": idx}


def finish_set(folder: Path) -> dict:
    """Finish one set in place; returns its checks (also written into set.json)."""
    folder = Path(folder)
    meta = _read(folder / "set.json")
    legend = meta.get("legend") or {}
    colour = _rgb(folder / "colour.png")
    raw = folder / "what_raw.png"                  # the game's own what, kept: a second finish reads it, never the snapped one
    if not raw.exists() or meta.get("finished_take") != meta.get("taken"):      # a new take: its what is the game's
        Image.open(folder / "what.png").convert("RGB").save(raw)
    what = _rgb(raw)
    problems: list[str] = []
    if (folder / "depth_rg.png").exists():
        dq = depth16(_rgb(folder / "depth_rg.png"))
        save16(dq, folder / "depth.png")
    elif (folder / "depth.png").exists():
        dq = load16(folder / "depth.png")
    else:
        raise FileNotFoundError(f"{folder}: no depth_rg.png or depth.png")
    sizes = {"colour": list(colour.shape[1::-1]), "depth": list(dq.shape[1::-1]), "what": list(what.shape[1::-1])}
    same = len({tuple(v) for v in sizes.values()}) == 1 and list(colour.shape[1::-1]) == list(meta.get("size") or colour.shape[1::-1])
    if not same:
        problems.append(f"sizes differ: {sizes} (set.json says {meta.get('size')})")
    snapped, wc = snap_what(what, legend) if legend else (what, {"off_legend": -1, "_idx": None})
    if wc["off_legend"]:
        problems.append(f"what: {wc['off_legend']} pixels are no legend colour")
    Image.fromarray(snapped).save(folder / "what.png")
    lines = {}
    if same and legend and SKY_CLASS in legend:
        empty = dq == 0                                            # nothing drawn there: the sky (or past far)
        what_sky = np.isin(wc["_idx"], [list(legend).index(c) for c in EMPTY_CLASSES if c in legend])
        lines["empty_depth_not_sky_in_what"] = int((empty & ~what_sky).sum())
        bg = colour[empty]
        lines["empty_depth_pixels"] = int(empty.sum())
        if bg.size:
            ref = np.median(bg.reshape(-1, 3), axis=0)
            lines["empty_depth_not_sky_in_colour"] = int((np.abs(colour.astype(np.int16) - ref.astype(np.int16)).sum(-1)[empty] > 12).sum())
        else:
            lines["empty_depth_not_sky_in_colour"] = 0
        n = dq.size
        if lines["empty_depth_not_sky_in_what"] > 0.001 * n:
            problems.append(f"what and depth do not line up: {lines['empty_depth_not_sky_in_what']} empty-depth pixels are not sky in what")
        if lines["empty_depth_not_sky_in_colour"] > 0.001 * n:
            problems.append(f"colour and depth do not line up: {lines['empty_depth_not_sky_in_colour']} empty-depth pixels are not sky in colour")
    if int(meta.get("people_visible", 0)) != 0:
        problems.append(f"{meta.get('people_visible')} things of the people were drawn — somebody is in it")
    checks = {"sizes": sizes, "same_size": same, "what": {k: v for k, v in wc.items() if not k.startswith("_")},
              "lines_up": lines, "nobody": int(meta.get("people_visible", 0)) == 0,
              "depth_range": [int(dq.min()), int(dq.max())], "problems": problems, "ok": not problems}
    meta["checks"] = checks
    meta["finished"] = True
    meta["finished_take"] = meta.get("taken")
    meta.setdefault("files", {}).update({"colour": "colour.png", "depth": "depth.png (16-bit grey, near white)",
                                         "what": "what.png (on the legend)", "what_as_drawn": "what_raw.png",
                                         "depth_carried": "depth_rg.png"})
    (folder / "set.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return checks


def sets_of(place: Path) -> list[Path]:
    return sorted(p for p in Path(place).iterdir() if p.is_dir() and (p / "set.json").exists())


def _thumb(arr_or_img, h: int) -> Image.Image:
    im = arr_or_img if isinstance(arr_or_img, Image.Image) else Image.fromarray(arr_or_img)
    w = max(1, round(im.width * h / im.height))
    return im.resize((w, h), Image.NEAREST)


def sheet(place: Path, h: int = 150, per_row: int = 2) -> Path:
    """colour | depth | what for every set of a place, in rows; stamped greybox when the place is."""
    place = Path(place)
    rows = []
    for s in sets_of(place):
        c = _thumb(Image.open(s / "colour.png").convert("RGB"), h)
        dp = s / "depth.png"
        d = _thumb(Image.fromarray(stretch8(load16(dp))).convert("RGB"), h) if dp.exists() else Image.new("RGB", c.size)
        w = _thumb(Image.open(s / "what.png").convert("RGB"), h)
        ok = True
        try:
            ok = bool(_read(s / "set.json").get("checks", {}).get("ok", True))
        except (OSError, ValueError):
            pass
        rows.append((s.name + ("" if ok else "  (checks failed)"), [c, d, w]))
    if not rows:
        raise FileNotFoundError(f"{place}: no sets")
    gap, label = 6, 18
    cell_w = max(sum(i.width for i in r[1]) + 2 * gap for r in rows)
    n_rows = (len(rows) + per_row - 1) // per_row
    greybox = (place / "GREYBOX.txt").exists()
    top = 40 + (26 if greybox else 0)
    W = per_row * (cell_w + 2 * gap)
    H = top + n_rows * (h + label + gap)
    out = Image.new("RGB", (W, H), (24, 24, 28))
    dr = ImageDraw.Draw(out)
    dr.text((10, 8), f"{place.name} - paint source: colour | depth | what  ({len(rows)} sets)", fill=(235, 235, 235))
    if greybox:
        dr.text((10, 30), STAMP.replace("\u2014", "-") + " - this place has things not delivered yet (GREYBOX.txt)", fill=(255, 220, 90))
    for i, (name, ims) in enumerate(rows):
        x = (i % per_row) * (cell_w + 2 * gap) + gap
        y = top + (i // per_row) * (h + label + gap)
        dr.text((x, y), name, fill=(200, 200, 200))
        xx = x
        for im in ims:
            out.paste(im, (xx, y + label))
            xx += im.width + gap
    dest = place / "contact.png"
    out.save(dest)
    return dest


def finish_place(place: Path) -> dict:
    place = Path(place)
    res = {}
    for s in sets_of(place):
        try:
            res[s.name] = finish_set(s)
        except Exception as e:  # noqa: BLE001 — one broken set does not stop the rest
            res[s.name] = {"ok": False, "problems": [f"{type(e).__name__}: {e}"]}
    summary = {"place": place.name, "sets": len(res), "ok": sum(1 for r in res.values() if r.get("ok")),
               "failed": {k: r.get("problems") for k, r in res.items() if not r.get("ok")},
               "greybox": (place / "GREYBOX.txt").exists()}
    if res:
        summary["sheet"] = str(sheet(place))
    (place / "finished.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return summary


def finish(path: Path) -> list[dict]:
    """A set, a place, or a run's folder (every place in it)."""
    path = Path(path)
    if (path / "set.json").exists():
        return [{"set": path.name, **finish_set(path)}]
    if sets_of(path):
        return [finish_place(path)]
    return [finish_place(p) for p in sorted(path.iterdir()) if p.is_dir() and sets_of(p)]


if __name__ == "__main__":
    for r in finish(Path(sys.argv[1])):
        print(json.dumps({k: v for k, v in r.items() if k != "sheet"}, ensure_ascii=False))
