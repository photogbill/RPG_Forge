"""The right route for each thing (BUILD 131 Part 2, what was left of BUILD 113): flat things, lettered things and glass
never reach the graphics card.

  flat       a poster, a framed picture, a painting, a calendar, a screen's face: the picture is painted as usual, then the
             rule kit's `panel` carries it (frame and thickness from the entry). Image-to-3D made them thick and warped.
  lettered   a sign, a board, a placard, a menu: the rule kit's `lettered_sign`, lettered from the entry's `lettering`
             (left blank when it has none: the game letters it). Baked lettering came out as gibberish. An entry with
             "lettering": "baked" keeps the card.
  glass      a display case, a cooler's doors, a showcase: the rule kit's `glass_case` (dark clear glass, never the white
             mirror the checks hold). Glass that is not a case (a riot shield, a jug) is held with the reason: there is no
             glass route for it yet, and the card turns glass to white plastic.

`guess(entry)` reads the noun the words are about (find_first's reading, so "a painting easel" is an easel) and says why.
An entry's own "route" ("flat", "lettered", "glass" or "card") overrules the guess. `make(...)` is the world queue's route
for these: built on the processor, then the same checks, report, checks picture and Review try as a made model.
Nothing here names a game.
"""
from __future__ import annotations

import re
from pathlib import Path

from ..log import get

log = get("route")

ROUTES = ("flat", "lettered", "glass", "card")
FLAT = r"poster|framed (picture|photograph|photo|print|painting|portrait|certificate|map)|painting|photograph|calendar|wall map|" \
       r"map on the wall|tv screen|television screen|screen face|mural|certificate|diploma|pin-?up|print|canvas"
LETTERED = r"sign|signboard|sign board|placard|notice board|noticeboard|menu board|specials board|chalkboard|whiteboard|" \
           r"price board|banner|plaque|nameplate|name plate|door list|list of names|scoreboard|marquee|message board|bulletin board|" \
           r"years board|badge board|honou?r board|duty board|shadow board lettering"
GLASS_CASE = r"glass (display )?case|display case|showcase|vitrine|cooler doors?|glass-door(ed)? (cooler|fridge|cabinet)|" \
             r"glass (counter|cabinet)|trophy case|gun case|optics case|curio cabinet|shock case|borrow case"
GLASS_OTHER = r"riot shield|walk-in shower|shower|shower (stall|enclosure|door|screen)|glass (jug|pitcher|tray|jar|bowl|vase)|lemonade (tray|pitcher)|" \
              r"aquarium|fish tank|terrarium|window pane|glass door"


STYLE = re.compile(r"^\s*((fantastic realism|hyper-?realistic|photo-?realistic|high definition|highly detailed|ultra detailed|"
                   r"cinematic|8k|4k)[ ,.]*)+", re.I)
GLASS_FRONT = re.compile(r"\b(glass-fronted|glass-topped|glass-front|glass-doored|glass-lidded|with a glass (front|top|lid|door))"
                         r"\b[^.;]{0,40}\b(cabinet|case|pedestal|counter|cooler|fridge|display)\b|\bglass[^.;]{0,20}\b"
                         r"(cabinet|pedestal|showcase)\b", re.I)
PAPER = re.compile(r"\b(sheet of (lined |plain |notebook |printer )?paper|handwritten (list|note|sign|notice)|paper (sign|notice))\b", re.I)


def body_of(words: str) -> str:
    """The words without their style opening ("Fantastic realism, hyperrealistic, high definition.")."""
    return STYLE.sub("", words or "").lstrip(" .,")


def _last(words: str, eid: str) -> str:
    from .find_first import head, QUANTITY
    h = head(body_of(words)) or eid.replace("_", " ")
    h = re.split(r" (held|pinned|taped|tacked|stuck|hung|mounted|propped|nailed|fixed|screwed|glued|clipped) (to|on|against|up|onto|"
                 r"over|from|by)\b", h, maxsplit=1)[0]
    m = QUANTITY.match(h)
    if m:
        h = h[m.end():]
    noun = h.split(" of ", 1)[0]
    return " ".join(noun.split()[-3:])


def guess(entry: dict) -> dict:
    """{"route", "why", "by"}: by "entry" when the entry says, "words" when guessed, "kind" when its kind decides."""
    own = str(entry.get("route") or "").lower()
    if own in ROUTES and entry.get("route_by") in (None, "entry"):      # normalise's own guess is not the entry's say
        return {"route": own, "why": "the entry says so", "by": "entry"}
    if entry.get("off_words") and not (entry.get("from_shelf") or entry.get("adopt")):     # BUILD 137 Part 5
        rec = entry["off_words"] if isinstance(entry["off_words"], dict) else {}
        return {"route": "off_words", "why": rec.get("why") or "refused twice for the same wrong shape", "by": "refusals"}
    if entry.get("kind") not in ("prop",) or entry.get("from_shelf") or entry.get("adopt") or entry.get("wreck_of") \
            or entry.get("panel") or entry.get("image"):
        return {"route": "card", "why": "", "by": "kind"}
    words = str(entry.get("words") or "")
    last = _last(words, str(entry.get("id") or ""))
    low = body_of(words).lower()
    if re.search(rf"(^|\s|-)({GLASS_CASE})$", last) or re.search(rf"\b({GLASS_CASE})\b", low[:100]) or GLASS_FRONT.search(low[:120]):
        return {"route": "glass", "why": f"“{last}” is a glass case: built by rule with real glass", "by": "words"}
    if re.search(rf"(^|\s|-)({GLASS_OTHER})$", last):
        return {"route": "glass", "why": f"“{last}” is glass: the card turns glass to white plastic", "by": "words"}
    if (re.search(rf"(^|\s|-)({LETTERED})$", last) or PAPER.search(low[:100])) and str(entry.get("lettering") or "") != "baked":
        return {"route": "lettered", "why": f"“{last}” carries lettering: lettered by the forge, never baked by the card",
                "by": "words"}
    if re.search(rf"(^|\s|-)({FLAT})$", last):
        return {"route": "flat", "why": f"“{last}” is flat: a panel carrying its picture", "by": "words"}
    return {"route": "card", "why": "", "by": "words"}


def _params(entry: dict, family: str) -> dict:
    from .find_first import params_for
    p = params_for(entry, family, {})
    s = entry.get("real_size_m") or {}
    w = str(entry.get("words") or "").lower()
    if family == "glass_case":
        p["kind"] = "wall" if re.search(r"\b(wall|cooler doors?|door)\b", w) else ("tower" if "tower" in w else "counter")
    if family == "panel":
        p.setdefault("width", float(s.get("width") or s.get("length") or 0.6))
        p.setdefault("height", float(s.get("height") or 0.9))
        if re.search(r"\b(unframed|no frame|pinned|taped|tacked)\b", w):
            p["frame"] = 0.0
    if family == "lettered_sign":
        p["words"] = str(entry.get("lettering") or "")
        p.setdefault("width", float(s.get("width") or s.get("length") or 1.2))
        p.setdefault("height", float(s.get("height") or 0.6))
    return {k: v for k, v in p.items() if k != "wear" or family != "panel"}


def _paint_picture(cfg, gid, e, out: Path, art_url=None, use_lock=True) -> Path:
    """The thing's picture, painted as the queue paints any (its words, the standing words, the seed); no model."""
    from . import bodies, comfyapi, world
    target = out / "pictures" / f"{e['id']}.png"
    if target.exists():
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    p = world._paint_spec(cfg, gid, e, world.model_for(e["kind"]))
    url = art_url or ((cfg or {}).get("comfy") or {}).get("url") or "http://127.0.0.1:8188"
    if not comfyapi.is_up(url):
        raise RuntimeError(f"ComfyUI is not answering at {url}")
    from .cardlock import CardLock
    lock = CardLock(cfg, f"world list {gid}: {e['id']} (picture for a panel)", log=log, art_url=url, side="art") if use_lock else None
    if lock:
        lock.acquire()
    try:
        bodies.paint(url, p["spec"]["picture"], p["spec"]["objects"][0], target, p["spec"]["batch"], cfg)
    finally:
        if lock:
            lock.release()
    return target


CONTENTS = re.compile(r"\b(?:case|cabinet|pedestal|cooler|doors?|showcase|vitrine|counter)\b[^.;:]*?\b(?:of|holding|with|full of|"
                      r"filled with|displaying|showing|behind (?:it|them|the glass))\s+([^.;]+)", re.I)


def contents_words(words: str) -> str | None:
    """What a glass case holds, from its words ("a glass display case of rifle scopes and binoculars" -> "rifle scopes and
    binoculars"), or None."""
    m = CONTENTS.search(body_of(words))
    if not m:
        return None
    c = re.split(r",\s*(each|all|some|lit|its|the case|under)\b", m.group(1), maxsplit=1)[0].strip(" ,")
    return c if len(c) >= 4 else None


def _contents_card(cfg, gid, e, out: Path, art_url=None, use_lock=True) -> Path | None:
    """The contents painted alone on a plain ground and cut out (RGBA), to stand inside the case as a picture card."""
    from PIL import Image
    from . import checks
    c = contents_words(str(e.get("words") or ""))
    if not c:
        return None
    ce = {**e, "id": f"{e['id']}__contents", "words": f"Fantastic realism. {c}, laid out side by side, seen from the front, "
                                                      "on a plain light grey background, evenly lit"}
    pic = _paint_picture(cfg, gid, ce, out, art_url, use_lock)
    im = Image.open(pic).convert("RGB")
    mk = checks.picture_mask(im, size=max(im.size))
    if mk.shape != (im.size[1], im.size[0]):
        mk = __import__("numpy").asarray(Image.fromarray(mk.astype("uint8") * 255).resize(im.size)) > 127
    rgba = im.convert("RGBA")
    rgba.putalpha(Image.fromarray((mk * 255).astype("uint8")))
    bbox = rgba.getbbox()
    card = out / "pictures" / f"{e['id']}__contents_card.png"
    (rgba.crop(bbox) if bbox else rgba).save(card)
    return card


def make(cfg, gid, e, out, art_url=None, use_lock=True, beat=None, env=None, blender_python=None, **_) -> dict:
    """The world queue's route for a flat, lettered or glass thing (and the hold for a thing off the words route)."""
    from . import rulekit, world
    r = guess(e)
    route = r["route"]
    if route == "off_words":
        return {"state": "held", "held_by": "route", "route": "off_words", "why": off_words_reason(e)}
    out = Path(out)
    low = body_of(str(e.get("words") or "")).lower()
    if route == "glass" and not re.search(rf"\b({GLASS_CASE})\b", low) and not GLASS_FRONT.search(low) \
            and not re.search(rf"(^|\s|-)({GLASS_CASE})$", _last(str(e.get("words") or ""), e["id"])):
        return {"state": "held", "held_by": "route", "route": "glass",
                "why": [f"Route: {r['why']}. It is glass but not a case, and there is no glass route for it yet (the rule kit "
                        "builds cases); the card would turn it to white plastic, so it was not sent there. Make it by hand "
                        "in Blender, find it on a shelf, or give the entry \"route\": \"card\" to try anyway."]}
    family = {"flat": "panel", "lettered": "lettered_sign", "glass": "glass_case"}[route]
    params = _params(e, family)
    pic = None
    if beat:
        beat.set(step=f"by rule: {family}")
    if route == "flat":
        try:
            pic = _paint_picture(cfg, gid, e, out, art_url, use_lock)
        except Exception as ex:  # noqa: BLE001
            return {"state": "failed", "error": f"the picture for the panel was not painted: {ex}"[:600]}
        params["picture"] = str(pic)
    if route == "glass":
        try:
            card = _contents_card(cfg, gid, e, out, art_url, use_lock)
            if card:
                params["contents"] = [str(card)]
        except Exception as ex:  # noqa: BLE001 — an empty case is still a case; the report says so
            log.warning("%s: its contents were not painted (%s) — the case is built empty", e["id"], ex)
    rep = rulekit.make(family, out / "rule", name=e["id"], seed=int(e.get("seed") or 1), params=params)
    raw = Path(rep["glb"])
    line = f"Route: {r['why']} ({'the entry says so' if r['by'] == 'entry' else 'read from its words'}) — built by rule " \
           f"({family}) on the processor; the graphics card was not used for the model."
    res = world._check_and_place(cfg, gid, e, out, raw, pic, env, blender_python,
                                 extra={"engine": "forge_rulekit", "rule_family": family, "rule_params":
                                        {k: v for k, v in params.items() if k not in ("picture", "contents")},
                                        **({"picture": world._rel(cfg, Path(params["contents"][0]))} if params.get("contents") else {}),
                                        "notes": [line] + list(rep.get("lines") or [])})
    if res.get("checks") is not None:
        res["checks"] = [line] + list(res["checks"])
    res["route"] = route
    return res


NEXT_WORDS = {"shelf": "the shelf first (a collected model whose licence allows a game that is sold), else a person's picture",
              "picture": "a person's picture of exactly the view needed (a flat side profile for a long thing)",
              "hand": "built by hand in Blender from its concept",
              "rule": "built by rule (a plain block with the right materials), not generated"}


def off_words_reason(e: dict) -> list[str]:
    """BUILD 137 Part 5: refused twice for the same wrong shape, a thing leaves the words route. Words won't fix a shape."""
    rec = e.get("off_words") if isinstance(e.get("off_words"), dict) else {}
    nxt = rec.get("next") or "shelf"
    s = (f"Off the words route: {rec.get('why') or 'refused twice for the same wrong shape'}. Words won't fix the shape, so it "
         f"is not sent to the card again. Next: {NEXT_WORDS.get(nxt, nxt)}.")
    return [s + (f" ({rec['note']})" if rec.get("note") else "")]


def preview(items: list[dict]) -> dict:
    """What the routing says about a list of entries, nothing changed: {route: [ids]} and the reason for each."""
    out = {k: [] for k in ROUTES + ("off_words",)}
    why = {}
    for e in items:
        g = guess(e)
        out.setdefault(g["route"], []).append(e["id"])
        if g["why"]:
            why[e["id"]] = g["why"]
    return {"routes": out, "why": why, "counts": {k: len(v) for k, v in out.items()}}
