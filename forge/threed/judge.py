"""Judge before the card (BUILD 131 Part 2): the faults that were already in the words or the picture, caught before
minutes of graphics-card time go into a model that will be held for them.

Measured on the review of 2026-12-03 (400 waiting): bodies made mid-stride (a walking body takes a skeleton badly), hands
busy in the picture (the body grows a second pair of arms), a shield or an aeroplane fused to a person, a sling under a
gun (it becomes a slab the gun sits on), a black gun on a pale ground (every edge lost), dark boxes with no detail, pale
shelving. Two steps:

  words_fix(words, entry)    before painting: the words a picture needs to come out right, added; the words that make a
                             fault, taken out (as `world.body_words` takes out a smile). Returns (words, notes).
  picture(picture, entry)    after painting, in the picture gate: a body mid-stride (its feet far apart), a thing that is
                             not alone (a second large shape), a thing cut off at the frame. Returns {"ok", "lines", "measures"}.
  colour_plan(entry)         dark things are lifted a stop for the 3D step and graded back; pale shelving and dark
                             things have their colours matched before Review instead of offered in it.

An entry may overrule any of it: "hands": "busy", "pose": "walking", "alone": false, "lift_stop": 0, "match_colours": false.
Every number is a setting (forge.json -> threed.judge). Nothing here names a game.
"""
from __future__ import annotations

import re

import numpy as np

DEFAULTS = {
    "stride_max": 0.30,          # feet further apart than this share of the figure's height: mid-stride
    "second_shape": 0.25,        # a second shape at least this share of the largest: not alone
    "edge_share": 0.06,          # the thing touches the frame along this share of two or more edges: cut off
}

BUSY = re.compile(r"\b(holding|carrying|clutching|gripping|wielding|aiming|brandishing|cradling|hugging|with (a|an|his|her|their) "
                  r"(rifle|gun|pistol|shotgun|shield|sword|knife|bag|briefcase|box|tray|bucket|tool|wrench|hammer|phone|cup|mug|"
                  r"bottle|book|clipboard|camera|guitar|umbrella|baby|dog|cat))\b[^,.;]*", re.I)
STRIDE = re.compile(r"\b(walking|running|jogging|striding|mid[- ]stride|mid[- ]step|in motion|on the move|marching|dancing|"
                    r"leaping|jumping)\b", re.I)
FUSED = re.compile(r"\b(beside|behind|in front of|next to|leaning (on|against)|standing (by|on|in front of)|sitting on)\s+"
                   r"(a|an|his|her|their|the)\s+[^,.;]*(plane|aeroplane|airplane|aircraft|helicopter|car|truck|motorcycle|"
                   r"bike|wall|door|tree|desk|counter|horse)\b[^,.;]*", re.I)
SLING = re.compile(r"\b(with|on) (a|an|its|the)?\s*(sling|strap|shoulder strap|carry strap)\b[^,.;]*", re.I)
DARK = re.compile(r"\b(black|jet[- ]black|matte black|dark|charcoal|ebony|blackened|obsidian|soot)\b", re.I)
SHELVES = re.compile(r"\b(shelf|shelves|shelving|gondola|endcap|end cap|aisle|rack of|display rack|cooler|bookcase|pegboard)\b", re.I)
LETTERS = re.compile(r"\b(sign|signs|signage|board|poster|label|labels|placard|banner|price tags?|hand-lettered|lettered|"
                     r"menu|notice)\b", re.I)
BODY_KINDS = ("body",)


def settings(cfg: dict | None) -> dict:
    s = dict(DEFAULTS)
    s.update(((cfg or {}).get("threed") or {}).get("judge") or {})
    return s


def _tidy(w: str) -> str:
    w = re.sub(r"\s+,", ",", re.sub(r",\s*,+", ",", re.sub(r"\s{2,}", " ", w)))
    return w.strip(" ,;")


def words_fix(words: str, entry: dict) -> tuple[str, list[str]]:
    """The words, put right before the picture is painted. Never on an entry with its own picture."""
    if entry.get("image") or not words:
        return words, []
    w, notes = words, []
    kind, tier = entry.get("kind"), entry.get("tier")
    if kind in BODY_KINDS and str(entry.get("rig_kind") or "") not in ("animal", "thing"):
        if str(entry.get("hands") or "") != "busy":
            m = [x.group(0) for x in BUSY.finditer(w)]
            if m:
                for x in m:
                    w = w.replace(x, "")
                notes.append("took " + "; ".join(f"“{x.strip()}”" for x in m) + " out of the body picture's words — hands busy "
                             "in the picture grow a second pair of arms (what it holds is its own prop)")
            if "empty hands" not in w.lower():
                w += ", empty hands, open and relaxed"
        if str(entry.get("pose") or "") != "walking":
            m = STRIDE.findall(w)
            if m:
                w = STRIDE.sub("", w)
                notes.append("took the walking words out — a body made mid-stride takes its skeleton badly; it walks "
                             "when it moves")
            if "both feet" not in w.lower():
                w += ", standing still, both feet on the ground"
        m = [x.group(0) for x in FUSED.finditer(w)]
        if m:
            for x in m:
                w = w.replace(x, "")
            notes.append("took " + "; ".join(f"“{x.strip()}”" for x in m) + " out — what stands beside a body in its picture "
                         "is fused to it (the shield, the aeroplane); it is its own thing on the list")
        w += ", alone, nothing beside the figure"
    elif kind in ("prop", "cloth"):
        if LETTERS.search(w) and str(entry.get("lettering") or "") != "baked" and "no lettering" not in w.lower():
            w += ", its sign and labels blank, no lettering"
            notes.append("asked with its lettering blank — the card bakes lettering into gibberish; the game letters it "
                         "(an entry with \"lettering\": \"baked\" keeps it)")
        m = [x.group(0) for x in SLING.finditer(w)]
        if m:
            for x in m:
                w = w.replace(x, "")
            notes.append("took " + "; ".join(f"“{x.strip()}”" for x in m) + " out — a sling in the picture becomes a slab the "
                         "thing sits on")
        if tier == "hand_prop":
            for add, test in ((", no sling, no strap", "no sling"), (", evenly lit", "evenly lit")):
                if test not in w.lower():
                    w += add
            if DARK.search(w) and "charcoal grey" not in w.lower():
                w = DARK.sub("charcoal grey", w, count=1)
                notes.append("black asked as charcoal grey — a black thing on a pale ground loses every edge in the 3D step; "
                             "its colours are matched back before Review")
    return _tidy(w), notes


def colour_plan(entry: dict) -> dict:
    """{"lift_stop": 0 or 1, "match_colours": bool, "why": [...]} for one entry (its own fields win)."""
    words = str(entry.get("words") or "")
    out = {"lift_stop": 0, "match_colours": False, "why": []}
    if entry.get("kind") not in ("prop", "building", "cloth") or entry.get("image"):
        return out
    if DARK.search(words):
        out.update(lift_stop=1, match_colours=True)
        out["why"].append("a dark thing: its picture is lifted a stop for the 3D step, and its colours matched back to the "
                          "picture before Review")
    if SHELVES.search(words):
        out["match_colours"] = True
        out["why"].append("shelving full of small goods comes back pale: its colours are matched before Review")
    if "lift_stop" in entry:
        out["lift_stop"] = int(entry.get("lift_stop") or 0)
    if "match_colours" in entry:
        out["match_colours"] = bool(entry.get("match_colours"))
    return out


def lift(src, dst, stops: float = 1.0) -> None:
    """A copy of the picture `stops` brighter in light (a stop is twice the light), its background left as it is."""
    from PIL import Image
    from . import checks
    im = Image.open(src).convert("RGB")
    a = np.asarray(im, dtype=np.float32) / 255.0
    lin = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4) * (2.0 ** stops)
    out = np.where(lin <= 0.0031308, lin * 12.92, 1.055 * np.power(np.clip(lin, 0, None), 1 / 2.4) - 0.055)
    mk = checks.picture_mask(im, size=max(im.size))
    if mk.shape != a.shape[:2]:
        mk = np.asarray(Image.fromarray(mk.astype(np.uint8) * 255).resize(im.size)) > 127
    res = np.where(mk[..., None], np.clip(out, 0, 1), a)
    Image.fromarray((res * 255 + 0.5).astype(np.uint8)).save(dst)


# ------------------------------------------------------------------------------------------------ the picture
def _components(m: np.ndarray) -> list[int]:
    """Sizes of the 4-connected shapes in a mask (plain numpy/python; the mask is small)."""
    h, w = m.shape
    seen = np.zeros_like(m, dtype=bool)
    sizes = []
    for y0, x0 in zip(*np.nonzero(m)):
        if seen[y0, x0]:
            continue
        stack, n = [(y0, x0)], 0
        seen[y0, x0] = True
        while stack:
            y, x = stack.pop()
            n += 1
            for yy, xx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if 0 <= yy < h and 0 <= xx < w and m[yy, xx] and not seen[yy, xx]:
                    seen[yy, xx] = True
                    stack.append((yy, xx))
        sizes.append(n)
    return sorted(sizes, reverse=True)


def picture(pic, entry: dict, cfg: dict | None = None, size: int = 160) -> dict:
    """The picture judged against its own words: alone, whole, and (a body) standing. Measures only; a miss holds it."""
    from PIL import Image
    from . import checks
    s = settings(cfg)
    img = pic if hasattr(pic, "convert") else Image.open(pic)
    m = checks.picture_mask(img, size=size)
    lines, ok, mz = [], True, {}
    if m.sum() < 0.01 * m.size:
        return {"ok": True, "lines": ["Picture judge: the thing couldn't be told from its background — not judged."],
                "measures": {}}
    words = str(entry.get("words") or entry.get("prompt") or "")
    sizes = _components(m)
    mz["shapes"] = len(sizes)
    big = [n for n in sizes if n >= float(s["second_shape"]) * sizes[0]]
    plural = re.search(r"\b(pair|set|row|stack|pile|group|two|three|several|some|crates|boxes|bags|cans)\b", words, re.I)
    if len(big) > 1 and entry.get("alone", True) is not False and not plural:
        ok = False
        lines.append(f"Picture judge — alone: {len(big)} separate large shapes (the second {big[1] / sizes[0] * 100:.0f}% of the "
                     "first); the words name one thing — something stands beside it, and would be fused to it. Made again.")
    else:
        lines.append("Picture judge — alone: one thing, as asked.")
    edges = {"top": m[0].mean(), "bottom": m[-1].mean(), "left": m[:, 0].mean(), "right": m[:, -1].mean()}
    mz["edges"] = {k: round(float(v), 3) for k, v in edges.items()}
    cut = [k for k, v in edges.items() if v >= float(s["edge_share"])]
    if len(cut) >= 2:
        ok = False
        lines.append(f"Picture judge — whole: it runs off the picture at the {' and '.join(cut)} — a model can't be "
                     "made of what isn't in the picture. Made again.")
    else:
        lines.append("Picture judge — whole: all of it is in the picture.")
    body = entry.get("kind") in ("body", "people", "principal", "named", "crowd") or entry.get("tier") in ("principal", "named", "crowd")
    if body and str(entry.get("pose") or "") != "walking":
        ys, xs = np.nonzero(m)
        h = float(ys.max() - ys.min() + 1)
        band = m[int(ys.max() - 0.08 * h): int(ys.max()) + 1]
        cols = np.nonzero(band.any(0))[0]
        stride = float(cols.max() - cols.min() + 1) / h if len(cols) else 0.0
        mz["stride"] = round(stride, 3)
        if stride > float(s["stride_max"]):
            ok = False
            lines.append(f"Picture judge — standing: the feet are {stride * 100:.0f}% of its height apart (standing is under "
                         f"{float(s['stride_max']) * 100:.0f}%) — mid-stride; a walking body takes its skeleton badly. Made again.")
        else:
            lines.append("Picture judge — standing: both feet down.")
    return {"ok": ok, "lines": lines, "measures": mz}
