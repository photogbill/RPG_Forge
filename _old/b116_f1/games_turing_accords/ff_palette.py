"""The Filter Forge palette: one small picture of every texture filter installed, with its number, so nobody has to
screenshot the library (William, 2026-11-12: "there are so many").

    python games/turing_accords/ff_palette.py plan      writes batches/ff_palette_all.json and ref/ff_palette/library.json
    python games/turing_accords/ff_palette.py sheets    after the renders: thumbs, contact sheets, INDEX.md and index.html

plan   reads out/filter_forge_list.txt (ff_list_for_claude.bat writes it) and, when Filter Forge's own catalogue files can
       be read (LibraryStructure.xml: category, award, editor's pick; CachedInfos.xml: author, keywords, description —
       read only, nothing is written outside this folder), adds them. One 384 px render per texture filter that has a
       preset: its first seamless preset, else its first. Effect filters need a picture to work on and are left out.
sheets takes every finished render of the batch: ref/ff_palette/all/thumbs/<number>.jpg, contact sheets by category
       (48 a sheet, name and number under each) for a session to look at, and index.html for a person: every thumbnail,
       grouped by category, with a search box that also searches the keywords.

Nothing here names a game's content; it lives with the game only because its batch is the game's. It should become a
forge command.
"""
from __future__ import annotations
import html
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = HERE / "ref" / "ff_palette"
BATCH = "palette/ff_all"
SIZE = 384


def library() -> list[dict]:
    rows, folder = [], None
    listing = ROOT / "out" / "filter_forge_list.txt"
    if not listing.exists():
        raise SystemExit("out/filter_forge_list.txt is missing - run ff_list_for_claude.bat first")
    for line in open(listing, encoding="utf-8", errors="replace"):
        m = re.match(r"^(\S.*?):\s+([A-Za-z]:\\.*?)\s+\(\d+ filters\)", line)
        if m:
            folder = m.group(2)
            continue
        m = re.match(r"\s+(Library_([\d]+)-(\d+))\.ffxml\s+(\w+)\s+(\d+) presets\s+seamless: (\[.*?\]|-)\s+(.*)$", line)
        if m and folder:
            rows.append({"id": f"{m.group(2)}-{m.group(3)}", "family": int(m.group(2)), "kind": m.group(4),
                         "presets": int(m.group(5)), "seamless": json.loads(m.group(6)) if m.group(6) != "-" else [],
                         "name": m.group(7).strip(), "path": folder + "\\" + m.group(1) + ".ffxml"})
    seen, out = set(), []
    for r in rows:                                   # the same filter can be in the bundled and the downloaded folder
        if r["id"] not in seen:
            seen.add(r["id"]); out.append(r)
    return out


def catalogue_files(name: str) -> list[Path]:
    places = []
    if os.environ.get("APPDATA"):
        places += sorted(Path(os.environ["APPDATA"]).glob("Filter Forge */System/" + name), reverse=True)
    for pf in (os.environ.get("ProgramFiles"), os.environ.get("ProgramW6432")):
        if pf:
            places += sorted(Path(pf).glob("Filter Forge */Resources/System/" + name), reverse=True)
    return [p for p in places if p.exists()]


def enrich(rows: list[dict]) -> str:
    notes = []
    cats, fam = {}, {}
    for p in catalogue_files("LibraryStructure.xml"):
        try:
            s = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for name, cid in re.findall(r'<Category name-en="([^"]+)" id="(\d+)" group="1"/>', s):
            cats.setdefault(cid, name)
        for fid, cid, award, pick in re.findall(r'<Family id="(\d+)" category="(\d+)"[^>]*?award_status="(\w+)" editor_pick="(\w+)"', s):
            fam.setdefault(int(fid), (cid, award == "true", pick == "true"))
        notes.append(f"categories from {p}")
    info = {}
    for p in catalogue_files("CachedInfos.xml"):
        try:
            s = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for tag in re.findall(r"<Info [^>]*?/>", s):
            a = dict(re.findall(r'([\w\-]+)="([^"]*)"', tag))
            if a.get("id", "").startswith("Library_"):
                info.setdefault(a["id"][8:], a)
        notes.append(f"keywords from {p}")
    for r in rows:
        cid, award, pick = fam.get(r["family"], (None, False, False))
        r["category"] = cats.get(cid, "Uncategorised") if cid else "Uncategorised"
        r["award"], r["editors_pick"] = award, pick
        a = info.get(r["id"], {})
        r["author"] = html.unescape(a.get("author", ""))
        r["keywords"] = html.unescape(a.get("keywords-en", ""))
        r["description"] = html.unescape(a.get("description-en", ""))
    return "; ".join(notes) or "Filter Forge's own catalogue files were not readable: no categories or keywords"


def plan() -> int:
    rows = library()
    note = enrich(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = []
    for r in rows:
        if r["kind"] != "texture" or r["presets"] < 1:
            continue
        preset = r["seamless"][0] if r["seamless"] else 0
        ok = preset in r["seamless"]
        r["palette_preset"] = preset
        jobs.append({"type": "filter_forge", "game": "turing_accords", "name": f"ffp_{r['id']}", "batch": BATCH,
                     "filter": r["path"], "preset": preset, "size": [SIZE, SIZE], "channels": ["final"],
                     "seamless": bool(ok), "tileable": bool(ok), "slot_name": "texture", "priority": 0,
                     "meta": {"suite": "ff_palette", "category": "palette", "prompt_id": r["category"],
                              "checkpoint": "filter_forge:Library_" + r["id"], "filter_name": r["name"], "preset": preset,
                              "lora": None, "seed": 0}})
    (HERE / "batches").mkdir(exist_ok=True)
    (HERE / "batches" / "ff_palette_all.json").write_text(json.dumps({
        "batch": "ff_palette_all", "game": "turing_accords",
        "_comment": "One small render of every texture filter that has a preset (ff_palette.py plan). CPU only.",
        "jobs": jobs}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for r in rows:
        r.pop("path", None)
    (OUT / "library.json").write_text(json.dumps({"_comment": "Every Filter Forge filter installed, from the forge's list"
                                                  " and Filter Forge's own catalogue. " + note, "filters": rows},
                                                 indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    kinds = {}
    for r in rows:
        kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
    print(f"{len(rows)} filters ({kinds}); {len(jobs)} palette renders planned at {SIZE} px")
    print(note)
    return 0


def finished(batch: str = BATCH) -> dict[str, Path]:
    done = {}
    for f in (ROOT / "jobs" / "done").glob("*.json"):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if d.get("batch") != batch:
            continue
        outs = (d.get("result") or {}).get("outputs") or []
        pic = ROOT / "out" / str(d.get("id")) / outs[0] if outs else None
        fid = str((d.get("meta") or {}).get("checkpoint", "")).split("Library_")[-1]
        if pic and pic.exists() and fid:
            done[fid] = pic
    return done


def sheets(batch: str = BATCH) -> int:
    from PIL import Image, ImageDraw
    lib_file = OUT / "library.json"
    lib = {r["id"]: r for r in json.loads(lib_file.read_text(encoding="utf-8"))["filters"]} if lib_file.exists() else {}
    done = finished(batch)
    if not done:
        print(f"no finished renders in batch {batch} yet"); return 1
    all_dir = OUT / "all"
    (all_dir / "thumbs").mkdir(parents=True, exist_ok=True)
    T, COLS, ROWS, CAP = 200, 8, 6, 30
    by_cat: dict[str, list] = {}
    for fid, pic in done.items():
        r = lib.get(fid, {"id": fid, "name": fid, "category": "Uncategorised"})
        thumb = all_dir / "thumbs" / f"{fid}.jpg"
        if not thumb.exists():
            try:
                im = Image.open(pic).convert("RGB")
            except OSError:
                continue
            im.thumbnail((T, T), Image.LANCZOS)
            im.save(thumb, quality=86)
        by_cat.setdefault(r.get("category") or "Uncategorised", []).append(r)
    md = ["# The Filter Forge palette", "",
          f"{len(done)} texture filters, one render each (ff_palette.bat). Contact sheets by category; `index.html` is the",
          "same for a person, with a search box. A number is the installed filter: `Library_<number>.ffxml`.", ""]
    for cat in sorted(by_cat):
        items = sorted(by_cat[cat], key=lambda r: r["name"].lower())
        for n in range(0, len(items), COLS * ROWS):
            part = items[n:n + COLS * ROWS]
            sheet = Image.new("RGB", (COLS * T, ((len(part) + COLS - 1) // COLS) * (T + CAP)), (16, 16, 18))
            dr = ImageDraw.Draw(sheet)
            for i, r in enumerate(part):
                x, y = (i % COLS) * T, (i // COLS) * (T + CAP)
                try:
                    sheet.paste(Image.open(all_dir / "thumbs" / f"{r['id']}.jpg"), (x, y))
                except OSError:
                    pass
                dr.text((x + 3, y + T + 2), r["name"][:30], fill=(235, 235, 235))
                dr.text((x + 3, y + T + 15), "#" + r["id"] + ("  pick" if r.get("editors_pick") else ""), fill=(150, 200, 255))
            name = f"{re.sub(r'[^a-z0-9]+', '_', cat.lower())}_{n // (COLS * ROWS) + 1:02d}.jpg"
            sheet.save(all_dir / name, quality=85)
            md.append(f"- `{name}` — {cat}: {part[0]['name']} … {part[-1]['name']}")
    (all_dir / "INDEX.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    cards = []
    for cat in sorted(by_cat):
        cards.append(f"<h2>{html.escape(cat)} <small>({len(by_cat[cat])})</small></h2><div class=g>")
        for r in sorted(by_cat[cat], key=lambda r: r["name"].lower()):
            words = html.escape(" ".join([r["name"], r["id"], r.get("author", ""), r.get("keywords", ""), cat]).lower(), quote=True)
            cards.append(f"<figure data-w=\"{words}\" title=\"{html.escape(r.get('description', ''), quote=True)}\">"
                         f"<img loading=lazy src=\"thumbs/{r['id']}.jpg\"><figcaption>{html.escape(r['name'])}<br>"
                         f"<b>#{r['id']}</b>{' ★' if r.get('editors_pick') else ''}</figcaption></figure>")
        cards.append("</div>")
    page = ("<!doctype html><meta charset=utf-8><title>Filter Forge palette</title><style>"
            "body{background:#141416;color:#ddd;font:14px system-ui;margin:16px}h2{margin:22px 0 8px}small{color:#888}"
            ".g{display:flex;flex-wrap:wrap;gap:8px}figure{margin:0;width:200px}img{width:200px;height:200px;display:block;background:#222}"
            "figcaption{font-size:12px;padding:3px 2px;height:34px;overflow:hidden}b{color:#9cf;font-weight:500}"
            "input{position:sticky;top:8px;width:420px;padding:8px;font-size:15px;background:#222;color:#eee;border:1px solid #555}"
            "</style><input id=q placeholder='search: name, number, author, keyword (e.g. brick, rust, #9548)' autofocus>"
            + "".join(cards) +
            "<script>const q=document.getElementById('q');q.oninput=()=>{const t=q.value.toLowerCase().replace('#','').trim().split(/\\s+/);"
            "document.querySelectorAll('figure').forEach(f=>{f.style.display=t.every(x=>f.dataset.w.includes(x))?'':'none'})}</script>")
    (all_dir / "index.html").write_text(page, encoding="utf-8")
    print(f"{len(done)} thumbnails, {len(md) - 5} sheets -> {all_dir}")
    return 0


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else ""
    if what == "plan":
        raise SystemExit(plan())
    if what == "sheets":
        raise SystemExit(sheets(sys.argv[2] if len(sys.argv) > 2 else BATCH))
    print(__doc__)
    raise SystemExit(2)
