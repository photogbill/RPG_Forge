"""Start the overnight place build (what blender_build_all.bat runs) as its own process, and return at once.
BUILD 136 (Claude Opus, 2026-12-04): a session that can reach William's PC only through the forge's blender.run uses this
to start `python -m forge.placesrun run [--only ids]` the same way he would. It changes nothing itself: the builder keeps
its own rules (one run at a time; a STOP file stops it; logs/places_run.log). Run by Blender's own Python or any Python:
    blender --background --python tools/start_place_build.py -- --only a,b        (or: python tools/start_place_build.py --only a,b)
"""
import os
import subprocess
import sys
from pathlib import Path

FORGE = Path(__file__).resolve().parents[1]
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
only = ""
if "--only" in argv:
    only = argv[argv.index("--only") + 1]
py = FORGE / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
cmd = [str(py), "-m", "forge.placesrun", "run"] + (["--only", only] if only else [])
flags = 0
if os.name == "nt":
    flags = 0x00000008 | 0x00000200          # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP: it outlives this caller
log = open(FORGE / "logs" / "start_place_build.log", "a", encoding="utf-8")
log.write(f"starting: {' '.join(cmd)}\n")
log.flush()
p = subprocess.Popen(cmd, cwd=str(FORGE), stdout=log, stderr=subprocess.STDOUT, creationflags=flags)
print(f"started the place build, process {p.pid}: {' '.join(cmd)}")
