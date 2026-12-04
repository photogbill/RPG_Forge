"""The Craft apps (BUILD 116 Part 3): TextureCraft, EffectCraft and VectorCraft — what is pinned, and getting them.

    python -m forge.plugins.craft.apps get      (get_craft_apps.bat) download the pinned releases, check them, unpack
    python -m forge.plugins.craft.apps status   which are here, their versions, their licences

Pinned 2026-11-27 from each project's own GitHub releases (github.com/storytold/<app>), each the latest release that
day. The sha256 is the project's own SHA256SUMS.txt line, checked against the download; the md5 is ours. The licence is
what the release's own files say: LICENSE-MIT and LICENSE-APACHE, "dual-licensed under MIT or Apache-2.0, at your
option" (the outline said Apache-2.0 only). The ArtCraft name and logos are a separate brand licence: never in
anything we ship.

Each app is unpacked as its portable build into engines/craft/<app>/<version>/, with its portable.txt kept where it
ships one (EffectCraft, VectorCraft): their settings then live beside them on D:. TextureCraft's build has no portable
mode: its window keeps its settings in %APPDATA%\\TextureCraft — the forge's files are never put there, and its command
line (what the forge runs) writes nothing outside the folders it is given.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import zipfile
from datetime import datetime
from pathlib import Path

from forge import config as cfgmod
from forge.log import get

log = get("craft")

BASE = "https://github.com/storytold/{app}/releases/download/v{version}/{file}"
LICENCE = ("MIT OR Apache-2.0, at the user's option (the release's LICENSE-MIT and LICENSE-APACHE); bundled fonts OFL / "
           "Ubuntu Font Licence (its ATTRIBUTION.md). The ArtCraft name and logos are not covered and never ship")

PINS = {
    "texturecraft": {"name": "TextureCraft", "version": "0.6.1", "commit": "34a196190fe2daa2f43017a0f32b254cca4836f2",
                     "file": "texturecraft-0.6.1-windows-x64-portable.zip", "bytes": 43265538,
                     "sha256": "0f17a4be9464f4280f7a930bd06ca99b22bd99db5c0b2fc61ea15253a7e96024",
                     "md5": "4835445bd3df224045eeaba58f359d48", "exe": "texturecraft.exe", "cli": "texturecraft-cli.exe",
                     "portable": False, "for": "painting on a 3D model: mend what a made model got wrong (a face, a seam, "
                     "lettering) on its own colour map; the forge prepares the project and takes the paint back"},
    "effectcraft": {"name": "EffectCraft", "version": "0.25.1", "commit": "f5ce0dc56803a47ea9e483f400ab1c24426caa50",
                    "file": "effectcraft-0.25.1-windows-x64-portable.zip", "bytes": 93964264,
                    "sha256": "5bd2918c107962d741cabe8501886c73cb9757d1539d239e4293513edce63bae",
                    "md5": "4f441336d2da00189f859dfa895e3305", "exe": "effectcraft.exe", "cli": "effectcraft-cli.exe",
                    "portable": True, "for": "drawn motion: hit and spell effects as flipbooks, title motion, transitions "
                    "(Effekseer keeps the live particles)"},
    "vectorcraft": {"name": "VectorCraft", "version": "0.24.1", "commit": "f4922aa7ac99a4f6d56fc68a83a44945207ec610",
                    "file": "vectorcraft-0.24.1-windows-x64-portable.zip", "bytes": 162939900,
                    "sha256": "589d1c9c7090a05a033462af04042ee0a9dd3a188d7440a9f965799d2d66161d",
                    "md5": "0458929ec7ef17d2f93174c64702f5b7", "exe": "vectorcraft.exe", "cli": "vectorcraft-cli.exe",
                    "portable": True, "for": "vector art: menu icons and symbols, gamepad and map symbols, exported as PNG "
                    "at the game's sizes and kept as vector sources"},
}


def root(cfg: dict) -> Path:
    return Path(cfg.get("_root") or cfgmod.ROOT)


def folder(cfg: dict, app: str) -> Path:
    p = PINS[app]
    return root(cfg) / "engines" / "craft" / app / p["version"]


def cli(cfg: dict, app: str) -> Path | None:
    """The app's command line: forge.json -> tools -> <app> -> cli, the pinned one under engines/craft, or one the owner
    installed himself (forge/tools/registry.json -> <app> -> cli, the first path that exists)."""
    from forge import toolsreg
    over = (((cfg.get("tools") or {}).get(app)) or {}).get("cli")
    cands = [Path(over)] if over else []
    if app in PINS:
        cands.append(folder(cfg, app) / PINS[app]["cli"])
    t = next((x for x in toolsreg.load() if x["id"] == app), None)
    for c in ((t or {}).get("cli") or []):
        cands.append(toolsreg._abs(str(c), root(cfg)))
    for q in cands:
        if q.exists():
            return q
    return None


def cli_version(cfg: dict, app: str) -> str:
    """What the installed command line says its version is ("" if it will not say)."""
    import subprocess
    exe = cli(cfg, app)
    if exe is None:
        return ""
    try:
        p = subprocess.run([str(exe), "--version"], capture_output=True, text=True, timeout=30,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        import re as _re
        m = _re.search(r"(\d+\.\d+\.\d+[\w.-]*)", (p.stdout or "") + (p.stderr or ""))
        return m.group(1) if m else ""
    except Exception:  # noqa: BLE001
        return ""


def tool_key(app: str) -> str:
    p = PINS[app]
    return f"{p['name']} {p['version']}"


def _hashes(p: Path) -> tuple[str, str]:
    s, m = hashlib.sha256(), hashlib.md5()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            s.update(b)
            m.update(b)
    return s.hexdigest(), m.hexdigest()


def check(p: Path, pin: dict) -> str | None:
    """None when the file is the pinned one; else what is wrong, in plain words."""
    if not p.exists():
        return f"{p.name} is not there"
    s, m = _hashes(p)
    if s != pin["sha256"] or m != pin["md5"]:
        return f"{p.name} is not the pinned release (sha256 {s[:12]}…, md5 {m}) — it was not unpacked"
    return None


def unpack(cfg: dict, app: str, zp: Path) -> Path:
    pin = PINS[app]
    dst = folder(cfg, app)
    if (dst / pin["exe"]).exists():
        return dst
    tmp = dst.with_name(dst.name + ".unpacking")
    if tmp.exists():
        shutil.rmtree(tmp)
    with zipfile.ZipFile(zp) as z:
        for n in z.namelist():
            rel = n.split("/", 1)[1] if "/" in n else n
            if not rel or n.endswith("/") or ".." in Path(rel).parts:
                continue
            out = tmp / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            with z.open(n) as src, open(out, "wb") as f:
                shutil.copyfileobj(src, f)
    (tmp / "PINNED.json").write_text(json.dumps({**pin, "app": app, "unpacked": datetime.now().isoformat(timespec="seconds"),
                                                 "licence": LICENCE}, indent=1), encoding="utf-8")
    tmp.rename(dst)
    return dst


def register_licence(app: str) -> str:
    """The licence line in the person's tool register, as the release's own files state it (not a guess)."""
    from forge import handoff
    key = tool_key(app)
    if key not in handoff.load_tools():
        handoff.add_tool(PINS[app]["name"], PINS[app]["version"], True,
                         "the program's own name and logos (ArtCraft) never appear in anything delivered",
                         f"github.com/storytold/{app} release v{PINS[app]['version']}, LICENSE-MIT + LICENSE-APACHE, read "
                         "2026-11-27", licence=LICENCE)
    return key


def get(cfg: dict, say=print, fetch=None) -> dict:
    """Download (only what is missing), check, unpack, record the licence. `fetch(url, dest)` is for tests."""
    dl = root(cfg) / "_xfer" / "craft_dl"
    dl.mkdir(parents=True, exist_ok=True)
    report = {}
    for app, pin in PINS.items():
        if (folder(cfg, app) / pin["exe"]).exists():
            say(f"{pin['name']} {pin['version']}: already here ({folder(cfg, app)})")
            report[app] = "here"
            register_licence(app)
            continue
        zp = dl / pin["file"]
        if check(zp, pin):
            url = BASE.format(app=app, version=pin["version"], file=pin["file"])
            say(f"{pin['name']} {pin['version']}: downloading {pin['bytes'] / 1e6:.0f} MB from {url}")
            part = zp.with_name(zp.name + ".part")
            try:
                (fetch or _fetch)(url, part)
                part.replace(zp)
            except Exception as e:  # noqa: BLE001
                say(f"  could not download it: {e}")
                report[app] = f"not downloaded: {e}"
                continue
        bad = check(zp, pin)
        if bad:
            say("  " + bad)
            report[app] = bad
            continue
        d = unpack(cfg, app, zp)
        register_licence(app)
        say(f"  checked (sha256 and md5 as pinned) and unpacked into {d}" + ("" if pin["portable"] else
            " — this one has no portable mode: its window keeps its own settings in %APPDATA%\\" + pin["name"]))
        log.info("craft: %s %s unpacked into %s", app, pin["version"], d)
        report[app] = "unpacked"
    return report


def _fetch(url: str, dest: Path) -> None:
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "RPG_Forge get_craft_apps"})
    with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as f:
        total, n, last = int(r.headers.get("Content-Length") or 0), 0, 0
        for b in iter(lambda: r.read(1 << 20), b""):
            f.write(b)
            n += len(b)
            if total and n - last > total // 10:
                last = n
                print(f"    {100 * n // total}%", flush=True)


def status(cfg: dict) -> list[dict]:
    rows = []
    for app, pin in PINS.items():
        d = folder(cfg, app)
        rows.append({"app": app, "name": pin["name"], "version": pin["version"], "here": (d / pin["exe"]).exists(),
                     "folder": str(d), "cli": str(cli(cfg, app) or ""), "licence": LICENCE, "portable": pin["portable"],
                     "for": pin["for"]})
    return rows


def main(argv=None) -> int:
    a = sys.argv[1:] if argv is None else argv
    cfg = cfgmod.load()
    from forge.log import setup
    setup(cfgmod.path_of(cfg, "logs"))
    if a[:1] == ["get"]:
        r = get(cfg)
        print("\n" + "\n".join(f"{PINS[k]['name']}: {v}" for k, v in r.items()))
        return 0 if all(v in ("here", "unpacked") for v in r.values()) else 1
    for r in status(cfg):
        print(f"{'OK ' if r['here'] else '-- '}{r['name']} {r['version']}: {'here' if r['here'] else 'not here (get_craft_apps.bat)'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
