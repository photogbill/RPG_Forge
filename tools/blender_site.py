"""Give Blender's own Python the packages the forge's checks need (BUILD 128): Pillow, pinned.
The wheel is fetched once into _xfer/blender_site_dl/, checked against its md5, and unpacked into local/blender_site/,
which profile_boot.py puts on Blender's path. Nothing is written into Blender's install, C:, or a user folder.
    python tools/blender_site.py        (blender_site.bat runs this)
Pillow is MIT-CMU (HPND) licensed: its LICENSE stays in local/blender_site/pillow-*.dist-info/licenses/."""
import hashlib
import sys
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WHEEL = "pillow-12.0.0-cp313-cp313-win_amd64.whl"           # Blender 5.3's Python is 3.13
MD5 = "4f92da41501b692d42004a4f4c7ec643"


def main():
    dl = ROOT / "_xfer" / "blender_site_dl"
    dl.mkdir(parents=True, exist_ok=True)
    w = dl / WHEEL
    if not w.exists():
        print("fetching", WHEEL, "with pip (download only; nothing is installed into this Python)")
        subprocess.run([sys.executable, "-m", "pip", "download", "pillow==12.0.0", "--no-deps", "--only-binary=:all:",
                        "--platform", "win_amd64", "--python-version", "3.13", "--implementation", "cp",
                        "--no-cache-dir", "-d", str(dl)], check=True)
    got = hashlib.md5(w.read_bytes()).hexdigest()
    if got != MD5:
        print("md5 does not match:", got, "expected", MD5, "- not unpacked")
        return 1
    site = ROOT / "local" / "blender_site"
    site.mkdir(parents=True, exist_ok=True)
    if (site / "pillow-12.0.0.dist-info").is_dir() and (site / "PIL").is_dir():
        print("Pillow 12.0.0 is already in", site, "- nothing to do")
        return 0
    zipfile.ZipFile(w).extractall(site)
    print("Pillow 12.0.0 unpacked into", site)
    print("check it: the forge's blender.run with forge/threed/blender/site_check.py prints 'PIL 12.0.0'")
    return 0


if __name__ == "__main__":
    sys.exit(main())
