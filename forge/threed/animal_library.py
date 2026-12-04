"""An animated animal pack on the shelf, read without Blender (BUILD 102 part 1), and which pack animal stands in for
which kind of animal.

    python -m forge.threed.animal_library read <pack folder>        -> writes <pack folder>/library_sheet.json, prints it
    python -m forge.threed.animal_library kind "<id>" "<words>"     -> the source animal for an entry, or why it is held

A pack (the first: Quaternius' *Ultimate Animated Animals*, July 2021, CC0 1.0) is a folder of .gltf files, one animal
each, bones named alike across the pack. For every animal the sheet says: its bone chains (spine, neck, head, the four
legs by front/back and side, tail, ears), its rest measurements (shoulder height, body length, leg segment lengths,
neck length) and its clips with their lengths. Ground speeds are measured from the feet by the animal check
(`animal_check.measure` on the pack animal written by blender/animal_pack_baseline.py) and added to the sheet when the
baseline has been made. Bones that never ship are listed (the pole targets); the pack's foot bones are IK helpers in
the pack but carry the paws and hooves, so they ship renamed (IKFrontLeg -> FrontFoot, FF -> FrontToe, ...).

The table goes by KIND of animal, never by a game's id: an entry may say `"animal_kind": "cat"` or force a source with
`"motion_source": "Fox"`; with neither, the kind is read from its id and words, and an animal whose kind cannot be told
is held with that reason, never guessed onto a cow.
"""
from __future__ import annotations

import base64
import json
import re
import sys
from pathlib import Path

import numpy as np

from .meshio import Glb

PACK_NAME = "Ultimate Animated Animals (Quaternius, July 2021)"
CREDIT = "Animal motions: Quaternius (CC0)"
NEVER_SHIPPED = ("PoleTarget",)
SHIP_RENAME = {"IKFrontLeg": "FrontFoot", "FF": "FrontToe", "IKBackLeg": "BackFoot", "FFB": "BackToe"}

# kind -> (pack animal, note). Order of KIND_WORDS matters: the first kind whose word is found wins.
TABLE = {
    "dog_large": ("Husky", "shepherd may take Wolf if its back line fits better (not measured yet)"),
    "dog": ("Husky", ""),
    "dog_small": ("ShibaInu", ""),
    "wolf": ("Wolf", ""), "coyote": ("Wolf", ""), "feral_dog": ("Wolf", ""),
    "fox": ("Fox", ""),
    "cat": ("Fox", "nearest build and tail in the pack; the cat's own moves are keyed on top"),
    "cow": ("Cow", ""),
    "bull": ("Bull", "the pack's bull and cow share one skeleton and one set of clips"),
    "deer": ("Deer", ""), "stag": ("Stag", ""),
    "horse": ("Horse", ""),
    "mule": ("Donkey", ""), "donkey": ("Donkey", ""),
    "alpaca": ("Alpaca", ""),
    "pig": (None, "no motion source in the pack for a pig or hog"),
    "bear": (None, "no motion source in the pack for a bear"),
    "bird": (None, "no motion source in the pack for a bird: the forge's own two-legged skeleton (part 5)"),
    "snake": (None, "a snake is not rigged: three keyed poses (part 5)"),
}
KIND_WORDS = [
    ("feral_dog", r"feral dog|wild dog"), ("coyote", r"coyote"), ("wolf", r"wolf|wolves"), ("fox", r"\bfox"),
    ("cat", r"\bcats?\b|kitten|tabby|calico|tomcat|\btom\b"),
    ("dog_small", r"small dog|yappy|chihuahua|terrier|\bpug\b|dachshund|poodle|shiba"),
    ("dog_large", r"shepherd|great dane|mastiff|husky|malamute|rottweiler"),
    ("dog", r"\bdogs?\b|hound|puppy|labrador|\blab\b|beagle|retriever|collie|spaniel|mutt"),
    ("stag", r"\bstag\b|\bbuck\b"), ("deer", r"\bdeer\b|\bdoe\b|fawn"),
    ("bull", r"\bbull\b|\bsteer\b|longhorn|\box\b|oxen"), ("cow", r"\bcows?\b|cattle|heifer|\bcalf\b|angus|hereford|jersey|holstein"),
    ("mule", r"\bmule"), ("donkey", r"donkey|burro"), ("horse", r"horse|mustang|\bmare\b|stallion|\bpony\b|colt|filly"),
    ("alpaca", r"alpaca|llama"),
    ("pig", r"\bpigs?\b|\bhogs?\b|boar|\bsow\b|piglet"), ("bear", r"\bbears?\b"),
    ("bird", r"chicken|\bhens?\b|rooster|\bbirds?\b|duck|goose|turkey|crow"),
    ("snake", r"snake|rattler|viper|serpent"),
]


def kind_of(entry: dict) -> str | None:
    if entry.get("animal_kind"):
        return str(entry["animal_kind"]).lower()
    # the id and name first: words describe looks ("deer-like eyes" on a Jersey cow) and can name another animal
    for text in (" ".join([str(entry.get("id", "")).replace("_", " "), str(entry.get("name", ""))]).lower(),
                 str(entry.get("words", "")).lower()):
        for kind, pat in KIND_WORDS:
            if re.search(pat, text):
                return kind
    return None


def source_for(entry: dict) -> tuple[str | None, str | None]:
    """(pack animal, None) or (None, why it is held)."""
    if entry.get("motion_source"):
        return str(entry["motion_source"]), None
    k = kind_of(entry)
    if k is None:
        return None, "held: its kind of animal could not be told from its id or words — say \"animal_kind\" in its entry"
    src, note = TABLE.get(k, (None, f"no motion source in the pack for a {k}"))
    return (src, None) if src else (None, note)


# ------------------------------------------------------------------------------------------------ reading a pack
def load_gltf(path: Path) -> Glb:
    """A .gltf with its buffer inside it (as the pack's are), as a Glb."""
    j = json.loads(Path(path).read_text(encoding="utf-8"))
    bufs = j.get("buffers") or []
    data = b""
    if bufs:
        uri = bufs[0].get("uri", "")
        if uri.startswith("data:"):
            data = base64.b64decode(uri.split(",", 1)[1])
        elif uri:
            data = (Path(path).parent / uri).read_bytes()
        bufs[0].pop("uri", None)
    return Glb(j, data)


def chains(names: list[str]) -> dict:
    def pick(pat):
        return [n for n in names if re.fullmatch(pat, n)]
    out = {"spine": pick(r"Body|Back|Torso\d*"), "neck": pick(r"Neck\d*"), "head": pick(r"Head"),
           "tail": sorted(pick(r"Tail\d+"), key=lambda n: int(re.sub(r"\D", "", n))),
           "ears": pick(r"Ear\d+\.[LR]")}
    for fb in ("Front", "Back"):
        for side in ("L", "R"):
            ik = "IKFrontLeg" if fb == "Front" else "IKBackLeg"
            toe = "FF" if fb == "Front" else "FFB"
            out[f"leg_{fb.lower()}_{side}"] = pick(rf"{fb}(Shoulder|Leg|UpperLeg|LowerLeg)\.{side}") + pick(rf"{ik}\.{side}") + pick(rf"{toe}\.{side}")
    return out


def read_animal(path: Path) -> dict:
    g = load_gltf(path)
    nodes = g.j["nodes"]
    W = g.world_matrices()
    skin = g.j["skins"][0]
    joints = skin["joints"]
    names = [nodes[i].get("name", str(i)) for i in joints]
    pos = {nodes[i].get("name"): W[i][:3, 3] for i in joints}
    ch = chains(names)
    up = 1                                                          # glTF: y up
    mesh = g.mesh()
    P = mesh["P"]
    floor = float(P[:, up].min()) if len(P) else 0.0

    def seglen(a, b):
        return float(np.linalg.norm(pos[a] - pos[b])) if a in pos and b in pos else None
    rest = {"shoulder_height": round(float(pos["FrontShoulder.L"][up] - floor), 4) if "FrontShoulder.L" in pos else None,
            "body_length": round(float(np.ptp(P[:, 2])), 4) if len(P) else None,
            "front_upper": seglen("FrontUpperLeg.L", "FrontLowerLeg.L"), "front_lower": seglen("FrontLowerLeg.L", "IKFrontLeg.L"),
            "back_upper": seglen("BackUpperLeg.L", "BackLowerLeg.L"), "back_lower": seglen("BackLowerLeg.L", "IKBackLeg.L"),
            "neck": seglen("Neck1", "Head")}
    clips = {}
    for a in g.j.get("animations", []):
        name = re.sub(r"_(Animal)?Armature$", "", a.get("name", ""))
        t = max(float(g.accessor(s["input"]).max()) for s in a["samplers"])
        clips[name] = {"seconds": round(t, 3)}
    return {"file": Path(path).name, "bones": names, "chains": ch, "rest": {k: (round(v, 4) if isinstance(v, float) else v) for k, v in rest.items()},
            "clips": clips, "never_shipped": [n for n in names if n.startswith(NEVER_SHIPPED)],
            "ship_renamed": {n: SHIP_RENAME[n.split(".")[0]] + "." + n.split(".")[1] for n in names if n.split(".")[0] in SHIP_RENAME}}


def read(pack_dir: Path, write: bool = True) -> dict:
    pack_dir = Path(pack_dir)
    folder = pack_dir / "glTF" if (pack_dir / "glTF").is_dir() else pack_dir
    sheet = {"pack": PACK_NAME, "licence": "CC0 1.0", "credit": CREDIT, "animals": {}}
    for f in sorted(folder.glob("*.gltf")):
        sheet["animals"][f.stem] = read_animal(f)
    if write:
        (pack_dir / "library_sheet.json").write_text(json.dumps(sheet, indent=1), encoding="utf-8")
    return sheet


def sheet(pack_dir: Path) -> dict:
    """The sheet, read once and kept beside the pack."""
    p = Path(pack_dir) / "library_sheet.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return read(pack_dir)


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    if a and a[0] == "read":
        s = read(Path(a[1]))
        print(json.dumps({k: {"bones": len(v["bones"]), "clips": sorted(v["clips"]), "shoulder": v["rest"]["shoulder_height"]}
                          for k, v in s["animals"].items()}, indent=1))
        return 0
    if a and a[0] == "kind":
        print(source_for({"id": a[1], "words": " ".join(a[2:])}))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
