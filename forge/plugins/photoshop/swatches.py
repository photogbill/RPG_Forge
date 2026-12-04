"""Adobe Color swatches in and out of the forge's palettes (BUILD 116 Part 2.4) — the .ase file format, read and written
by hand (it is a small, public binary layout: "ASEF", version 1.0, blocks of colour entries in RGB / CMYK / LAB / Gray).

    python -m forge.plugins.photoshop.swatches in  <file.ase> [name]     -> palettes/<name>.hex  (one rrggbb a line)
    python -m forge.plugins.photoshop.swatches out <palette>  [file.ase] -> out/palettes/<palette>.ase

CMYK and LAB swatches are turned into sRGB by the plain formulas (no colour profile), and the file says so in its notes.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

from forge import config as cfgmod

SIG = b"ASEF"


class SwatchError(Exception):
    pass


def _lab_to_rgb(L, a, b):
    fy = (L + 16) / 116
    fx, fz = fy + a / 500, fy - b / 200

    def f(t):
        return t ** 3 if t ** 3 > 0.008856 else (t - 16 / 116) / 7.787
    X, Y, Z = 0.95047 * f(fx), 1.0 * f(fy), 1.08883 * f(fz)
    r = 3.2406 * X - 1.5372 * Y - 0.4986 * Z
    g = -0.9689 * X + 1.8758 * Y + 0.0415 * Z
    bb = 0.0557 * X - 0.2040 * Y + 1.0570 * Z

    def gam(c):
        c = max(0.0, min(1.0, c))
        return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055
    return gam(r), gam(g), gam(bb)


def read_ase(data: bytes) -> list[dict]:
    """[{name, hex, model}] — groups are flattened, in file order."""
    if data[:4] != SIG:
        raise SwatchError("not an Adobe swatch exchange file (.ase): it does not start with ASEF")
    n = struct.unpack(">I", data[8:12])[0]
    i, out = 12, []
    for _ in range(n):
        btype, blen = struct.unpack(">HI", data[i:i + 6])
        body = data[i + 6:i + 6 + blen]
        i += 6 + blen
        if btype != 0x0001:            # 0xC001 group start, 0xC002 group end
            continue
        nl = struct.unpack(">H", body[:2])[0]
        name = body[2:2 + nl * 2].decode("utf-16-be").rstrip("\x00")
        j = 2 + nl * 2
        model = body[j:j + 4].decode("ascii").strip()
        j += 4
        if model == "RGB":
            r, g, b = struct.unpack(">3f", body[j:j + 12])
        elif model == "CMYK":
            c, m, y, k = struct.unpack(">4f", body[j:j + 16])
            r, g, b = (1 - c) * (1 - k), (1 - m) * (1 - k), (1 - y) * (1 - k)
        elif model == "LAB":
            L, a, bb = struct.unpack(">3f", body[j:j + 12])
            r, g, b = _lab_to_rgb(L * 100, a, bb)
        elif model == "Gray":
            r = g = b = struct.unpack(">f", body[j:j + 4])[0]
        else:
            continue
        out.append({"name": name, "model": model,
                    "hex": "".join(f"{max(0, min(255, round(v * 255))):02x}" for v in (r, g, b))})
    return out


def write_ase(colours: list[dict]) -> bytes:
    blocks = b""
    for c in colours:
        name = (str(c.get("name") or c["hex"]) + "\x00").encode("utf-16-be")
        r, g, b = (int(c["hex"][k:k + 2], 16) / 255 for k in (0, 2, 4))
        body = struct.pack(">H", len(name) // 2) + name + b"RGB " + struct.pack(">3f", r, g, b) + struct.pack(">H", 2)
        blocks += struct.pack(">HI", 0x0001, len(body)) + body
    return SIG + struct.pack(">HHI", 1, 0, len(colours)) + blocks


def read_palette(p: Path) -> list[dict]:
    out = []
    for ln in Path(p).read_text(encoding="utf-8").splitlines():
        s = ln.strip().lstrip("#")
        if len(s) >= 6 and all(ch in "0123456789abcdefABCDEF" for ch in s[:6]):
            out.append({"hex": s[:6].lower(), "name": s[6:].strip(" ;-") or s[:6].lower()})
    return out


def ase_in(cfg: dict, ase: Path, name: str | None = None) -> Path:
    cols = read_ase(Path(ase).read_bytes())
    if not cols:
        raise SwatchError(f"{ase} holds no colours the forge can read")
    dst = cfgmod.path_of(cfg, "palettes") / f"{name or Path(ase).stem}.hex"
    if dst.exists():
        raise SwatchError(f"{dst.name} is already a palette — give another name (nothing is overwritten)")
    dst.write_text("\n".join(c["hex"] for c in cols) + "\n", encoding="utf-8")
    return dst


def ase_out(cfg: dict, palette: str, dst: Path | None = None) -> Path:
    p = cfgmod.path_of(cfg, "palettes") / palette
    if not p.exists():
        p = p.with_suffix(".hex")
    if not p.exists():
        raise SwatchError(f"no palette {palette} in palettes/")
    dst = Path(dst) if dst else cfgmod.path_of(cfg, "out") / "palettes" / f"{p.stem}.ase"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(write_ase(read_palette(p)))
    return dst


def main(argv=None) -> int:
    a = sys.argv[1:] if argv is None else argv
    cfg = cfgmod.load()
    if len(a) >= 2 and a[0] == "in":
        print("written", ase_in(cfg, Path(a[1]), a[2] if len(a) > 2 else None))
    elif len(a) >= 2 and a[0] == "out":
        print("written", ase_out(cfg, a[1], Path(a[2]) if len(a) > 2 else None))
    else:
        print(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main())
