"""Adobe Fonts may be used in a picture (a title logo), never embedded in a game (BUILD 116 Part 2.5).

`check(path)` says whether a font file may go into a delivery. Refused: a font synced by the Adobe Fonts service (it lives
in Adobe's CoreSync "livetype" folder, usually under a number for a name) and any font whose own name table does not carry
an open licence. Let through: a font whose licence record (OpenType name ID 13/14) says SIL Open Font License — Adobe's own
Source fonts are OFL and may ship. In-game text needs an embeddable open licence (SIL OFL).

    python -m forge.plugins.photoshop.fonts <font file>...
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

FONT_EXTS = (".otf", ".ttf", ".ttc", ".woff", ".woff2")
OPEN = ("sil open font license", "openfontlicense", "scripts.sil.org/ofl", "apache license", "ubuntu font licence")


class FontRefused(Exception):
    pass


def _names(data: bytes) -> dict[int, str]:
    """The name table's strings by name ID (Windows Unicode records first)."""
    try:                                          # .otf / .ttf only (a collection or a web font has no name read: refused)
        num = struct.unpack(">H", data[4:6])[0]
        for k in range(num):
            tag, _, off, ln = struct.unpack(">4sIII", data[12 + 16 * k:28 + 16 * k])
            if tag == b"name":
                t = data[off:off + ln]
                cnt, so = struct.unpack(">HH", t[2:6])
                out: dict[int, str] = {}
                for r in range(cnt):
                    pid, eid, lid, nid, l2, o2 = struct.unpack(">6H", t[6 + 12 * r:18 + 12 * r])
                    raw = t[so + o2:so + o2 + l2]
                    s = raw.decode("utf-16-be", "replace") if pid in (0, 3) else raw.decode("latin-1", "replace")
                    if nid not in out or pid == 3:
                        out[nid] = s
                return out
    except struct.error:
        pass
    return {}


def check(path) -> dict:
    p = Path(path)
    low = str(p).replace("\\", "/").lower()
    if "coresync/plugins/livetype" in low or "/livetype/" in low:
        return {"ok": False, "why": f"{p.name} is synced by the Adobe Fonts service — it may be used in a picture, never "
                                    "embedded in a game. Use an SIL OFL font for in-game text."}
    names = _names(p.read_bytes()[:4_000_000]) if p.suffix.lower() in (".otf", ".ttf") else {}
    lic = " ".join(names.get(i, "") for i in (13, 14)).lower()
    maker = " ".join(names.get(i, "") for i in (0, 8, 9)).lower()
    if any(w in lic for w in OPEN):
        return {"ok": True, "why": f"{p.name}: open licence in the font itself ({names.get(13, '')[:80]})"}
    if "adobe" in maker:
        return {"ok": False, "why": f"{p.name} is an Adobe font without an open licence in it — pictures only, never in a game"}
    return {"ok": False, "why": f"{p.name} carries no open licence in its own name table — the forge does not guess one; "
                                "in-game text needs an SIL OFL font"}


def refuse_in_delivery(files) -> None:
    """Raise FontRefused if any font file in a delivery may not ship."""
    bad = [check(f)["why"] for f in files if Path(f).suffix.lower() in FONT_EXTS and not check(f)["ok"]]
    if bad:
        raise FontRefused("refused: " + "; ".join(bad))


if __name__ == "__main__":
    for f in sys.argv[1:]:
        r = check(f)
        print(("OK   " if r["ok"] else "NO   ") + r["why"])
