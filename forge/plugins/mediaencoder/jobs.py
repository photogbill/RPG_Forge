"""The Media Encoder and Theora jobs (see __init__.py)."""
from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path

from forge import config as cfgmod
from forge.log import get

log = get("mediaencoder")

VIDEO = (".mp4", ".mov", ".mxf", ".avi", ".mkv", ".webm", ".m4v", ".mpg", ".mpeg", ".wav", ".png")
TEST_WAIT = None                   # tests shorten the polling


def watch_root(cfg) -> Path:
    return Path(cfg.get("_root") or cfgmod.ROOT) / "engines" / "media_encoder" / "watch"


def presets(cfg) -> list[str]:
    r = watch_root(cfg)
    return sorted(p.name for p in r.iterdir() if p.is_dir()) if r.is_dir() else []


def _ame_exe(cfg):
    from forge import toolsreg
    t = next((x for x in toolsreg.load() if x["id"] == "media_encoder"), None)
    return toolsreg.find(t, cfg) if t else None


def _ame_running() -> bool:
    try:
        p = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Adobe Media Encoder.exe", "/NH"], capture_output=True, text=True,
                           timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return "Adobe Media Encoder.exe" in (p.stdout or "")
    except Exception:  # noqa: BLE001
        return False


def _theora(src: Path, dst: Path, q: int = 7, aq: int = 6) -> None:
    from forge.film.encode import ffmpeg
    exe = ffmpeg()
    if not exe:
        raise FileNotFoundError("ffmpeg is not on this computer's PATH — the forge's film tools need it too")
    cmd = [exe, "-y", "-i", str(src), "-c:v", "libtheora", "-q:v", str(int(q)), "-c:a", "libvorbis", "-q:a", str(int(aq)), str(dst)]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
    if p.returncode != 0 or not dst.exists():
        raise RuntimeError("ffmpeg could not make the .ogv: " + (p.stderr or "")[-600:])


def theora(job: dict, ctx, out: Path) -> dict:
    from forge.jobs.common import write_prov
    out = Path(out)
    src = ctx.resolve(job["input"])
    if not src.exists():
        raise FileNotFoundError(f"no video at {src}")
    dst = out / f"{src.stem}.ogv"
    _theora(src, dst, job.get("theora_quality") or 7, job.get("audio_quality") or 6)
    write_prov(out, job, op="theora", made_by="ffmpeg (libtheora, libvorbis)", inputs=[str(src)])
    return {"outputs": [dst.name]}


def ame_encode(job: dict, ctx, out: Path) -> dict:
    from forge.jobs.common import write_prov
    out = Path(out)
    src = ctx.resolve(job["input"])
    if not src.exists():
        raise FileNotFoundError(f"no video at {src}")
    preset = str(job.get("preset") or "h264_master")
    folder = watch_root(ctx.cfg) / preset
    if not folder.is_dir():
        raise FileNotFoundError(f"no watch folder for '{preset}' ({folder}). Watch folders on file: {', '.join(presets(ctx.cfg)) or 'none'} "
                                "— add one in Media Encoder once (docs/MEDIA_ENCODER.md)")
    if os.name == "nt" and TEST_WAIT is None and not _ame_running():
        exe = _ame_exe(ctx.cfg)
        if exe is None:
            raise FileNotFoundError("Adobe Media Encoder is not where forge/tools/registry.json looks")
        log.info("mediaencoder: starting %s", exe)
        subprocess.Popen([str(exe)], close_fds=True)
    stamp = f"{job.get('id') or time.strftime('%H%M%S')}"[-12:]
    name = f"{src.stem}__{stamp}{src.suffix.lower()}"
    outdir = folder / "Output"
    before = {p.name for p in outdir.iterdir()} if outdir.is_dir() else set()
    shutil.copyfile(src, folder / name)
    log.info("mediaencoder: %s put in watch folder %s", name, preset)
    t0, limit, step = time.time(), float(job.get("minutes") or 60) * 60, (TEST_WAIT or 10)
    made = None
    while time.time() - t0 < limit:
        if outdir.is_dir():
            new = [p for p in outdir.iterdir() if p.name not in before and p.stem.startswith(Path(name).stem)
                   and not p.name.endswith((".tmp", ".part"))]
            settled = [p for p in new if time.time() - p.stat().st_mtime > (TEST_WAIT or 15)]
            if settled:
                made = max(settled, key=lambda p: p.stat().st_size)
                break
        time.sleep(step)
    if made is None:
        raise TimeoutError(f"Media Encoder made nothing from {name} within {limit / 60:.0f} minutes — is it open, with the "
                           f"watch folder '{preset}' added and auto-encoding on? (docs/MEDIA_ENCODER.md)")
    dst = out / made.name.replace(f"__{stamp}", "")
    shutil.copyfile(made, dst)
    outputs = [dst.name]
    if job.get("theora"):
        ogv = out / f"{dst.stem}.ogv"
        _theora(dst, ogv, job.get("theora_quality") or 7)
        outputs.append(ogv.name)
    write_prov(out, job, op="ame_encode", made_by=f"Adobe Media Encoder, watch folder '{preset}'", inputs=[str(src)],
               returned=str(made), theora=bool(job.get("theora")))
    return {"outputs": outputs, "preset": preset}


HANDLERS = {"ame_encode": ame_encode, "theora": theora}
