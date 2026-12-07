"""Start a forge .bat in its own window, detached from whatever started this (BUILD 134, Claude Opus, 2026-12-04).

Run by blender.run (Blender's Python is the one thing a chat can start on William's PC), so a session can start
blender_build_all.bat without anyone at the keyboard; the .bat then lives on its own, needs no chat, and is what William
double-clicks himself if it ever stops.
    blender.run {script: forge/threed/blender/start_detached.py, args: ["--bat", "blender_build_all.bat"]}
Only a .bat in the forge's top folder can be started this way.
"""
import os
import subprocess
import sys

FORGE = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
args = sys.argv[1:]
bat = args[args.index("--bat") + 1] if "--bat" in args else ""
path = os.path.join(FORGE, os.path.basename(bat))
result = {"bat": path, "started": False}
if bat and os.path.isfile(path) and path.lower().endswith(".bat"):
    DETACHED, NEWGROUP, BREAKAWAY, NEWCONSOLE = 0x00000008, 0x00000200, 0x01000000, 0x00000010
    cmd = ["cmd.exe", "/c", "start", "", "/D", FORGE, path]
    for flags in (NEWGROUP | BREAKAWAY | DETACHED, NEWGROUP | DETACHED):
        try:
            p = subprocess.Popen(cmd, cwd=FORGE, creationflags=flags, close_fds=True)
            result.update(started=True, pid=p.pid, flags=flags)
            break
        except OSError as ex:
            result["error"] = f"{type(ex).__name__}: {ex}"
else:
    result["error"] = "not a .bat in the forge's top folder"
print("START_DETACHED", result, flush=True)
