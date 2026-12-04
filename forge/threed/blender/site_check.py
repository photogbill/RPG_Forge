"""Runs inside Blender: which Python it is, and whether the forge's extra site folder (local/blender_site) gives it PIL.
    blender.run {script: forge/threed/blender/site_check.py}"""
import sys
print("PYVER", sys.version.replace("\n", " "), "|", f"cp{sys.version_info.major}{sys.version_info.minor}")
try:
    import PIL
    print("PIL", PIL.__version__, PIL.__file__)
except Exception as e:
    print("PIL missing:", e)
result = {"python": f"{sys.version_info.major}.{sys.version_info.minor}"}
