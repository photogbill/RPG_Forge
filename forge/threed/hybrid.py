"""BUILD 99 part 2 — no failure loops, and a hybrid CPU/GPU lane for what the card can't hold.

William, 2026-11-22 12:50: "We should organize everything that fails on gpu only into a cpu/gpu hybrid thread." Standing:
"Quality first over time" · "I have tons of system ram" (2026-11-12).

What happened (2026-11-22): a row of shrubs failed three times running at the same step, VaeDecodeShapeTrellis (turning the sampled
shape into a mesh at 1024), with CUDA out of memory: 11.27 GiB held, 3.91 GiB more asked, 16 GiB card. Each try took
935 s and the daily redo put it back each time. That step's memory grows with how much surface a thing has: a row of
arborvitae is long and covered in fine foliage.

  1. An out-of-memory error is its own kind of failure (`oom`, read from ComfyUI's own words). It is never tried again
     on the GPU-only path.
  2. It moves to the hybrid lane (state `hybrid_wanted` on the world list) at its full 1024, never made smaller. There
     it is made again from its own picture with the shape and texture decoders swapped for the forge's hybrid decoders
     (forge/threed/comfy_nodes/forge_hybrid_decode.py, put into engines/ComfyUI/custom_nodes/ by install_node): everything else is put away first, the decode is tried on
     the card with the card to itself, and if it still does not fit it runs on the processor in system memory. Slower —
     possibly hours a thing — and accepted.
     · One card, so one thing at a time: the lane runs when the normal list is empty, or one hybrid thing after every
       `every` normal ones (forge.json threed.hybrid; default 6). It never runs two GPU jobs at once: it is the same
       loop, taking its turn.
     · The hybrid decoders are loaded when ComfyUI starts. Until ComfyUI has them, a hybrid thing waits and `status`
       says why (it is never tried the old way again).
  3. A thing that fails in the hybrid lane with out of memory again is held, reason "oom even offloaded", for a person.

Nothing here names a game.
"""
from __future__ import annotations

import re

STATE = "hybrid_wanted"
HELD_WHY = "oom even offloaded"
NODES = {"VaeDecodeShapeTrellis": "VaeDecodeShapeTrellisHybrid", "VaeDecodeTextureTrellis": "VaeDecodeTextureTrellisHybrid"}
DEFAULTS = {"every": 6, "when_empty": True, "minutes": 480, "first_guess_hours": 2.0}

_OOM = re.compile(r"OutOfMemoryError|out of memory|CUDA error: out of memory|would exceed allowed memory|"
                  r"CUBLAS_STATUS_ALLOC_FAILED|not enough memory: you tried to allocate|DefaultCPUAllocator: can't allocate",
                  re.IGNORECASE)
_STEP = re.compile(r"\n?\s*([A-Za-z0-9_]+) \(node \d+\):")


def is_oom(text: str | None) -> bool:
    """Whether a failure's words say the memory ran out (ComfyUI's own error text, as the world list keeps it)."""
    return bool(text) and bool(_OOM.search(str(text)))


def step_of(text: str | None) -> str:
    """The ComfyUI node a failure happened in ("VaeDecodeShapeTrellis"), or ""."""
    m = _STEP.search(str(text or ""))
    return m.group(1) if m else ""


def kind_of(text: str | None) -> str:
    """A failure's kind, for comparing two failures: "oom at <step>", "timeout", or its first words."""
    t = str(text or "")
    if is_oom(t):
        return "oom" + (f" at {step_of(t)}" if step_of(t) else "")
    if "no answer after" in t or "TimeoutError" in t:
        return "timeout"
    first = t.split("ComfyUI reported an error:")[-1].strip().splitlines()
    return (first[0] if first else t)[:60]


def settings(cfg: dict | None) -> dict:
    return {**DEFAULTS, **(((cfg or {}).get("threed") or {}).get("hybrid") or {})}


# ------------------------------------------------------------------------------------------------ the world list's side
def after_failure(st: dict, res: dict, hybrid_run: bool) -> dict:
    """What a failed making becomes. Out of memory on the GPU-only path -> the hybrid lane (nothing retried the old way);
    out of memory in the hybrid lane -> held for a person. Anything else stays failed, as before."""
    err = str(res.get("error") or "")
    if res.get("state") != "failed" or not is_oom(err):
        return res
    step = step_of(err) or "a step"
    if hybrid_run:
        return {**res, "state": "held", "held_by": "hybrid lane", "hybrid": True,
                "why": [f"Held: {HELD_WHY} — out of memory at {step} even with the models in system memory and the decode "
                        f"on the processor. For a person: split it into smaller things, or say it may be made smaller."],
                "oom": {"step": step, "hybrid": True}}
    return {**res, "state": STATE, "hybrid": True, "retry_after": 0,
            "why": [f"Out of memory at {step} on the card alone (16 GB): moved to the hybrid lane (CPU/GPU) at its full "
                    f"resolution — never tried again on the card alone."],
            "oom": {"step": step, "hybrid": False}}


def waiting(items: list[dict]) -> list[dict]:
    return [e for e in items if e.get("state") == STATE and not e.get("hold")]


def pick(items: list[dict], normal_since: int, cfg: dict | None, normal_next: dict | None, ready: bool = True) -> dict | None:
    """The hybrid thing to make now, or None: the first waiting one when the normal list is empty, or after `every`
    normal things in a row. Not while ComfyUI lacks the hybrid decoders (ready=False)."""
    if not ready:
        return None
    w = waiting(items)
    if not w:
        return None
    s = settings(cfg)
    if normal_next is None and s.get("when_empty", True):
        return w[0]
    if int(s.get("every") or 0) > 0 and normal_since >= int(s["every"]):
        return w[0]
    return None


def nodes_ready(info: dict | None) -> bool:
    """Whether ComfyUI knows the hybrid decoders (they load when ComfyUI starts)."""
    return bool(info) and all(n in info for n in NODES.values())


def swap(prompt: dict, info: dict | None = None) -> tuple[dict, list[str]]:
    """The same request with the shape and texture decoders swapped for the hybrid ones (same inputs). Returns the new
    request and what was swapped. With `info` given, a decoder ComfyUI does not know is left alone (and not listed)."""
    out, swapped = {}, []
    for k, n in prompt.items():
        n = dict(n)
        new = NODES.get(n.get("class_type"))
        if new and (info is None or new in info):
            n["class_type"] = new
            n["inputs"] = {**(n.get("inputs") or {}), "offload": "gpu_then_cpu"}
            swapped.append(f"{k}:{new}")
        out[k] = n
    return out, swapped


def summary(items: list[dict], cfg: dict | None = None, ready: bool | None = None, speeds: dict | None = None) -> dict:
    """For status: {"waiting", "hours", "line", "ready"} — "hybrid: 1 waiting, ~2 h"."""
    w = waiting(items)
    per = float((speeds or {}).get("hybrid_seconds") or settings(cfg)["first_guess_hours"] * 3600)
    hours = round(len(w) * per / 3600, 1)
    held = [e["id"] for e in items if e.get("state") == "held" and (e.get("st") or {}).get("held_by") == "hybrid lane"]
    line = f"hybrid: {len(w)} waiting, ~{hours:g} h" if w else "hybrid: nothing waiting"
    if w and ready is False:
        line += " (waiting for ComfyUI's next start, which loads the hybrid decoders)"
    if held:
        line += f"; {len(held)} held ({HELD_WHY})"
    return {"waiting": [e["id"] for e in w], "hours": hours, "line": line, "ready": ready, "held": held}


def install_node(cfg: dict | None = None) -> dict:
    """Put the forge's hybrid decoders where the art ComfyUI loads custom nodes (a new file of the forge's own; ComfyUI
    loads it at its next start). Left alone when the same file is already there. {"installed", "path", "why"}."""
    import shutil
    from pathlib import Path
    src = Path(__file__).with_name("comfy_nodes") / "forge_hybrid_decode.py"
    root = Path((cfg or {}).get("_root") or Path(__file__).resolve().parents[2])
    dst_dir = root / "engines" / "ComfyUI" / "custom_nodes"
    if not dst_dir.is_dir():
        return {"installed": False, "path": None, "why": f"no ComfyUI custom_nodes folder at {dst_dir}"}
    dst = dst_dir / src.name
    if dst.exists() and dst.read_bytes() == src.read_bytes():
        return {"installed": False, "path": str(dst), "why": "already there"}
    tmp = dst.with_name(dst.name + ".part")
    shutil.copyfile(src, tmp)
    tmp.replace(dst)
    return {"installed": True, "path": str(dst), "why": "copied; ComfyUI loads it at its next start"}
