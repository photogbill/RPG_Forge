"""VectorCraft in the round trip (BUILD 116 Part 3): a vector file saved into a round trip's work folder (.svg, .vectorcraft,
.pdf, .ai) is turned into a PNG at the size of the picture that went out, by VectorCraft's own command line; the vector file
itself is kept in taken/ beside it (the source of an icon stays a vector)."""
from __future__ import annotations

from pathlib import Path

from . import apps
from .jobs import _run

BACK_EXTS = (".svg", ".vectorcraft", ".pdf", ".ai")


def convert(cfg: dict, rec: dict, saved: Path, out: Path) -> list[Path]:
    exe = apps.cli(cfg, "vectorcraft")
    if exe is None:
        raise RuntimeError("VectorCraft's command line is not here — run get_craft_apps.bat")
    from PIL import Image
    out.mkdir(parents=True, exist_ok=True)
    env = {"VECTORCRAFT_NO_PREFS": "1"}
    probe = out / "_probe.png"
    _run([exe, "run", "--in", saved.resolve(), "--export", probe.resolve(), "--scale", "1"], out, env)
    with Image.open(probe) as im:
        w, h = im.size
    probe.unlink()
    tw, th = (rec["source"].get("size") or [w, h])
    dst = out / f"{saved.stem}.png"
    _run([exe, "run", "--in", saved.resolve(), "--export", dst.resolve(), "--scale", f"{max(tw / w, th / h):.6f}"], out, env)
    return [dst]
