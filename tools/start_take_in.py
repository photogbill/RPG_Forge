"""Start places.take_in (python -m forge.placestakein [ids]) as its own process with the forge's Python, and return at once.
BUILD 136 follow-up (Claude Opus, 2026-12-05): a big place (a street of six-storey blocks) needs more memory than a chat's
shell has; this runs it on the PC the same way William would. Its lines go to logs/places_takein.log.
    blender --background --python tools/start_take_in.py -- detroit_dead_zone [more ids]     (or: python tools/start_take_in.py ...)
"""
import os
import subprocess
import sys
from pathlib import Path

FORGE = Path(__file__).resolve().parents[1]
ids = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
py = FORGE / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
cmd = [str(py), "-m", "forge.placestakein"] + [i for i in ids if not i.startswith("--out")]
flags = 0x00000008 | 0x00000200 if os.name == "nt" else 0
log = open(FORGE / "logs" / "start_take_in.log", "a", encoding="utf-8")
log.write(f"starting: {' '.join(cmd)}\n")
log.flush()
p = subprocess.Popen(cmd, cwd=str(FORGE), stdout=log, stderr=subprocess.STDOUT, creationflags=flags)
print(f"started the take-in, process {p.pid}")
