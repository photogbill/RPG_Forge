"""Fetch open-licence 3D models for the local shelf through the sources' own official APIs (BUILD 108).

    python -m forge.threed.fetch_open3d plan  [--wants local/libraries/open3d_wanted.json]   search only: writes the plan
    python -m forge.threed.fetch_open3d fetch [--wants …] [--per-line 1]                        download what the plan found

Only sources whose terms allow a program to download are here, each through its documented API:
* **Sketchfab** — Data API v3 search (`/v3/search?type=models&downloadable=true&license=cc0`), then the Download API
  (`/v3/models/<uid>/download`, the person's own API token in SKETCHFAB_TOKEN). CC0 only by default; CC-BY only when the
  wants file says `"allow_cc_by": true`, and then the credit line is written beside the model. Never NC, never Editorial.
* **Smithsonian Open Access** — the Open Access API (api.si.edu, the person's own api.data.gov key in SI_API_KEY);
  only items whose usage says CC0, and only their 3D files.

**Never Fab** (its terms forbid scripts and crawlers; Megascans come through the Launcher, by hand) and never BlenderKit
(its add-on, in Blender, is the way). Keys and tokens are read from the environment for this run only: nothing here
stores one. Every model lands in `local/libraries/<source>/<slug>/` with a `licence.json` (licence, author, address,
credit), so `shelf_local shelve` can shelve it — or refuse it. One request a second; a polite program.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path

from .shelf_local import libraries, slug

UA = {"User-Agent": "RPG-Forge open3d fetch (game asset intake; one request a second)"}
SKETCHFAB = "https://api.sketchfab.com/v3"
SI = "https://api.si.edu/openaccess/api/v1.0"
ALLOWED_SKETCHFAB = {"cc0": "CC0"}
CC_BY = {"by": "CC-BY 4.0"}


def _get(url: str, headers: dict | None = None) -> dict:
    time.sleep(1.0)
    req = urllib.request.Request(url, headers={**UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def _download(url: str, dest: Path) -> Path:
    time.sleep(1.0)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=600) as r, open(tmp, "wb") as f:
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b)
    os.replace(tmp, dest)
    return dest


def sketchfab_search(words: str, allow_cc_by: bool = False, count: int = 6) -> list[dict]:
    lic = ["cc0"] + (["by"] if allow_cc_by else [])
    out = []
    for l in lic:
        q = urllib.parse.urlencode({"type": "models", "q": words, "downloadable": "true", "license": l, "count": count})
        d = _get(f"{SKETCHFAB}/search?{q}")
        for m in d.get("results") or []:
            slug_ = ((m.get("license") or {}).get("slug") or l).lower()
            if slug_ not in ALLOWED_SKETCHFAB and not (allow_cc_by and slug_ in CC_BY):
                continue
            out.append({"source": "sketchfab", "uid": m.get("uid"), "name": m.get("name"),
                        "author": (m.get("user") or {}).get("displayName") or (m.get("user") or {}).get("username"),
                        "url": m.get("viewerUrl"), "licence": ALLOWED_SKETCHFAB.get(slug_) or CC_BY.get(slug_),
                        "faces": m.get("faceCount"), "words": words})
    return out


def sketchfab_fetch(item: dict, token: str) -> Path:
    d = _get(f"{SKETCHFAB}/models/{item['uid']}/download", {"Authorization": f"Token {token}"})
    pick = d.get("glb") or d.get("gltf")
    if not pick or not pick.get("url"):
        raise RuntimeError("Sketchfab gave no glTF for it")
    folder = libraries() / "sketchfab" / slug(f"{item['name']}_{item['uid'][:6]}")
    ext = ".glb" if d.get("glb") else ".zip"
    f = _download(pick["url"], folder / f"model{ext}")
    if ext == ".zip":
        with zipfile.ZipFile(f) as z:
            z.extractall(folder)
    credit = None if item["licence"] == "CC0" else f"\"{item['name']}\" by {item['author']} ({item['url']}), {item['licence']}"
    (folder / "licence.json").write_text(json.dumps({"licence": item["licence"], "name": item["name"], "author": item["author"],
                                                     "url": item["url"], "credit": credit, "redistribute": True,
                                                     "fetched": datetime.now().isoformat(timespec="seconds")}, indent=1),
                                         encoding="utf-8")
    return folder


def smithsonian_search(words: str, key: str, rows: int = 10) -> list[dict]:
    q = urllib.parse.urlencode({"q": f'{words} AND online_media_type:"3D Images"', "rows": rows, "api_key": key})
    d = _get(f"{SI}/search?{q}")
    out = []
    for row in ((d.get("response") or {}).get("rows") or []):
        c = row.get("content") or {}
        dn = c.get("descriptiveNonRepeating") or {}
        usage = ((dn.get("metadata_usage") or {}).get("access") or "").upper()
        if usage != "CC0":
            continue
        files = []
        for m in ((dn.get("online_media") or {}).get("media") or []):
            for r in (m.get("resources") or []):
                u = r.get("url") or ""
                if re.search(r"\.(glb|gltf|zip)(\?|$)", u, re.I):
                    files.append(u)
        if files:
            files.sort(key=lambda u: (0 if ".glb" in u.lower() else 1, len(u)))
            out.append({"source": "smithsonian", "id": row.get("id"), "name": row.get("title"), "licence": "CC0",
                        "url": dn.get("record_link") or dn.get("guid"), "file": files[0], "words": words})
    return out


def smithsonian_fetch(item: dict) -> Path:
    folder = libraries() / "smithsonian" / slug(f"{item['name']}_{str(item['id'])[-6:]}")
    ext = ".glb" if ".glb" in item["file"].lower() else (".gltf" if ".gltf" in item["file"].lower() else ".zip")
    f = _download(item["file"], folder / f"model{ext}")
    if ext == ".zip":
        with zipfile.ZipFile(f) as z:
            z.extractall(folder)
    (folder / "licence.json").write_text(json.dumps({"licence": "CC0", "name": item["name"], "url": item["url"], "credit": None,
                                                     "redistribute": True,
                                                     "fetched": datetime.now().isoformat(timespec="seconds")}, indent=1),
                                         encoding="utf-8")
    return folder


NOT_FOR_US = re.compile(r"low[- ]?poly|\bpsx\b|\blowpoly\b|stylized|stylised|cartoon|toon\b|minecraft|voxel|nuka|"
                        r"anime|little nightmares|fortnite|pokemon|disney|marvel|star wars|fallout|half-life|resident evil|"
                        r"\bgta\b|zelda|mario|sonic|\bwip\b|diorama|interior|room\b|scene\b", re.I)


def choose(found: list[dict], words: str, n: int = 1) -> list[dict]:
    """The best of a search for the game camera: the name carries the thing's own word; nothing low-poly or stylised,
    nothing from somebody else's game or film (fan art is still their character), no whole rooms; a polygon count a
    real-looking prop has (1,500 to 400,000 faces). CC0 first when it is as good."""
    noun = [w for w in re.split(r"\W+", words.lower()) if len(w) > 2]
    key = noun[-1] if noun else ""
    out = []
    for it in found:
        name = (it.get("name") or "").lower()
        if NOT_FOR_US.search(name):
            continue
        overlap = sum(1 for w in noun if w.rstrip("s") in name)
        if key and key.rstrip("s") not in name and overlap < 2:
            continue
        faces = it.get("faces") or 0
        if faces and not (1500 <= faces <= 400000):
            continue
        out.append((-overlap, 0 if it.get("licence") == "CC0" else 1, abs((faces or 30000) - 40000), it))
    out.sort(key=lambda t: t[:3])
    return [t[3] for t in out[:n]]


def plan(wants_path: Path, log=print) -> dict:
    w = json.loads(Path(wants_path).read_text(encoding="utf-8"))
    out = {"made": datetime.now().isoformat(timespec="seconds"), "lines": []}
    key, token = os.environ.get("SI_API_KEY", ""), os.environ.get("SKETCHFAB_TOKEN", "")
    for line in w.get("sketchfab") or []:
        try:
            found = sketchfab_search(line["words"], bool(w.get("allow_cc_by")))
        except Exception as ex:  # noqa: BLE001 — one search failing is said, the rest go on
            found, err = [], str(ex)
        else:
            err = None
        out["lines"].append({"source": "sketchfab", "words": line["words"], "for": line.get("for"), "found": found, "error": err})
        log(f"sketchfab  {line['words']!r}: {len(found)} found" + (f" ({err})" if err else ""))
    for line in w.get("smithsonian") or []:
        if not key:
            out["lines"].append({"source": "smithsonian", "words": line["words"], "found": [], "error": "no SI_API_KEY"})
            continue
        try:
            found, err = smithsonian_search(line["words"], key), None
        except Exception as ex:  # noqa: BLE001
            found, err = [], str(ex)
        out["lines"].append({"source": "smithsonian", "words": line["words"], "for": line.get("for"), "found": found, "error": err})
        log(f"smithsonian {line['words']!r}: {len(found)} found" + (f" ({err})" if err else ""))
    p = libraries() / "open3d_plan.json"
    p.write_text(json.dumps(out, indent=1), encoding="utf-8")
    log(f"plan written: {p}")
    return out


def fetch(per_line: int = 1, log=print) -> dict:
    p = libraries() / "open3d_plan.json"
    pl = json.loads(p.read_text(encoding="utf-8"))
    token = os.environ.get("SKETCHFAB_TOKEN", "")
    got, failed = [], []
    for line in pl["lines"]:
        for item in choose(line["found"], line["words"], per_line):
            try:
                if item["source"] == "sketchfab":
                    if not token:
                        raise RuntimeError("no SKETCHFAB_TOKEN for this run")
                    f = sketchfab_fetch(item, token)
                else:
                    f = smithsonian_fetch(item)
                got.append(str(f))
                log(f"  got {item['source']}: {item['name']} ({item['licence']})")
            except Exception as ex:  # noqa: BLE001
                failed.append({"item": item.get("name"), "why": str(ex)})
                log(f"  failed {item.get('name')}: {ex}")
    return {"got": got, "failed": failed}


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    wants = Path(a[a.index("--wants") + 1]) if "--wants" in a else libraries() / "open3d_wanted.json"
    if a[0] == "plan":
        plan(wants)
    elif a[0] == "fetch":
        r = fetch(int(a[a.index("--per-line") + 1]) if "--per-line" in a else 1)
        print(f"\n{len(r['got'])} downloaded, {len(r['failed'])} failed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
