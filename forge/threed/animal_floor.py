"""The floor measure for an animal's keyed rest moves (BUILD 116 part 4): read from the very .glb the game loads.

A sit or a lie is good enough to ship when, on EVERY frame of the clip (the way down, the held pose and the way up):
- nothing goes through the floor: no vertex of the body is below the floor by more than SINK x the shoulder height
  (the floor is the lowest point of the body as it stands at rest);
- the paws that carry the pose are on the floor in the held pose (each within TOUCH x the shoulder height), so a sit is
  not hovering;
- the skin holds (the same stretch measure as the clips: animal_check).

    python -m forge.threed.animal_floor <moves.glb> [--clips sit,lie] [--shoulder 0.5] [--json out.json]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from .skinned import Skinned

SINK = 0.01            # ◆ 1% of the shoulder height: a paw may press into the ground by a few millimetres, no more
TOUCH = 0.03           # ◆ a carrying paw is "down" when its lowest point is within 3% of the shoulder height of the floor
STRETCH = 1.6
STRETCH_SHARE = 0.01
VISIBLE = 0.005
RATE = 30.0
FEET = ("FrontFoot.L", "FrontFoot.R", "BackFoot.L", "BackFoot.R")
TOES = {"FrontFoot": "FrontToe", "BackFoot": "BackToe"}
# which paws must be down in the held pose of each rest move (a bird lists its own)
CARRY = {"sit": FEET, "lie": FEET, "loaf": FEET, "graze_step": FEET, "groom": ("FrontFoot.R", "BackFoot.L", "BackFoot.R")}


def _sets(s: Skinned, feet) -> dict:
    names = s.bone_names()
    dom = s.dominant()
    out = {}
    for f in feet:
        base, side = (f.split(".") + [""])[:2]
        want = {names.index(n) for n in (f, TOES.get(base, "-") + "." + side) if n in names}
        out[f] = np.nonzero(np.isin(dom, list(want)))[0]
    return out


def measure(glb, clips=None, shoulder: float | None = None, feet=FEET, carry: dict | None = None) -> dict:
    s = Skinned.load(glb)
    bind = s.pose(None)
    floor = float(bind[:, 1].min())
    if shoulder is None:
        fit = Path(str(glb)[:-4] + ".fit.json")
        shoulder = json.loads(fit.read_text(encoding="utf-8")).get("shoulder_m") if fit.exists() else None
    h = float(shoulder or 0.75 * (bind[:, 1].max() - floor))
    sets = _sets(s, feet)
    E = np.unique(np.sort(np.r_[s.F[:, [0, 1]], s.F[:, [1, 2]], s.F[:, [2, 0]]], axis=1), axis=0)
    L0 = np.linalg.norm(bind[E[:, 0]] - bind[E[:, 1]], axis=1)
    k = L0 > 1e-7
    E, L0 = E[k], L0[k]
    carry = dict(CARRY, **(carry or {}))
    rj = Path(str(glb)[:-4] + ".rest.json")
    if rj.exists():                     # cattle lie with the front legs folded under, a cat loafs: those paws are tucked
        style = (json.loads(rj.read_text(encoding="utf-8")).get("moves", {}).get("lie") or {}).get("style")
        if style in ("tuck", "loaf"):
            carry["lie"] = ("BackFoot.L", "BackFoot.R")
    have = s.clips()
    res = {"file": str(glb), "shoulder_m": round(h, 4), "floor_m": round(floor, 4), "clips": {}}
    for clip in (clips or [c for c in have if c.split("_")[0] in carry]):
        if clip not in have:
            res["clips"][clip] = {"ok": False, "why": "not in the file"}
            continue
        T = have[clip]
        n = max(2, int(round(T * RATE)) + 1)
        worst_sink, at, where, share_max = 0.0, 0.0, "", 0.0
        last = None
        for t in np.linspace(0, T, n):
            P = s.pose(clip, t)
            low = float(floor - P[:, 1].min())
            if low > worst_sink:
                i = int(np.argmin(P[:, 1]))
                where = next((f for f, ix in sets.items() if i in set(ix.tolist())), "body")
                worst_sink, at = low, float(t)
            L1 = np.linalg.norm(P[E[:, 0]] - P[E[:, 1]], axis=1)
            share_max = max(share_max, float(((L1 / L0 > STRETCH) & (L1 - L0 > VISIBLE * h)).mean()))
            last = P
        base = clip.replace("_down", "").replace("_up", "")
        held = base == clip                      # the held loop (sit, lie): its paws must be down
        need = carry.get(base.split("_")[0], ()) if held else ()
        paws = {f: round((float(np.percentile(last[ix, 1], 2)) - floor) / h, 4) for f, ix in sets.items() if len(ix) >= 3}
        hovering = [f for f in need if paws.get(f, 1.0) > TOUCH]
        c = {"seconds": round(T, 3), "sink": round(worst_sink / h, 4), "sink_at": round(at, 3), "sink_where": where,
             "paws_above_floor": paws, "hovering": hovering, "stretch_share": round(share_max, 5),
             "limits": {"sink": SINK, "touch": TOUCH, "stretch_share": STRETCH_SHARE}}
        why = []
        if c["sink"] > SINK:
            why.append(f"{where} {c['sink'] * 100:.1f}% through the floor at {at:.2f}s (limit {SINK * 100:.0f}%)")
        if hovering:
            why.append("paws not on the floor: " + ", ".join(f"{f} {paws[f] * 100:.1f}%" for f in hovering))
        if share_max > STRETCH_SHARE:
            why.append(f"stretch {share_max * 100:.1f}% (limit {STRETCH_SHARE * 100:.0f}%)")
        c["ok"] = not why
        c["why"] = "; ".join(why)
        res["clips"][clip] = c
    res["ok"] = all(c.get("ok") for c in res["clips"].values()) and bool(res["clips"])
    return res


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    if not a:
        print(__doc__); return 2
    opt = {a[i]: a[i + 1] for i in range(1, len(a) - 1, 2)}
    m = measure(a[0], clips=[c for c in opt.get("--clips", "").split(",") if c] or None,
                shoulder=float(opt["--shoulder"]) if "--shoulder" in opt else None)
    txt = json.dumps(m, indent=1)
    if "--json" in opt:
        Path(opt["--json"]).write_text(txt, encoding="utf-8")
    print(txt)
    return 0 if m["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
