"""Connector operations for the Filter Forge palette (BUILD 116 Part 1). Loaded by forge/mcpserver/ops.py with every
ops_*.py beside it. No new rules: both go through forge/materials/ffpalette.py, the same functions ff_palette.bat and the
palette page use.

    filterforge.palette   read    the palette's index: by category, by search words; each filter's try and who rendered it
    filterforge.try       change  queue the ticked filters for one full-material try each (ff_channels, every channel)
"""
from __future__ import annotations


def _ids(raw) -> list[str]:
    if isinstance(raw, (list, tuple)):
        return [str(x) for x in raw if str(x).strip()]
    return [x for x in str(raw or "").replace(",", " ").split() if x]


def install(ns) -> None:
    op, done, error, refused = ns.op, ns.done, ns.error, ns.refused

    @op("filterforge.palette", "read", "The Filter Forge palette: every texture filter with a palette picture, by category "
        "and by search words (name, number, author, keywords). Each says which Filter Forge rendered its picture and how "
        "its full-material try stands (none, waiting, running, done, failed). Judge a filter by its picture "
        "(Art -> Filter Forge palette), never by its name.",
        {"words": "optional: search words, e.g. 'rust metal' or '871-2'", "category": "optional: one category's name",
         "limit": "optional: how many (default 40, at most 400)", "offset": "optional: where to start"})
    def _palette(c, inp):
        from ..materials import ffpalette as P
        try:
            v = P.view(c.cfg, c.gid, str(inp.get("words") or ""), str(inp.get("category") or ""),
                       max(1, min(400, int(inp.get("limit") or 40))), max(0, int(inp.get("offset") or 0)))
        except P.PaletteError as ex:
            return refused(str(ex), "ff_palette.bat makes the palette's index")
        return done(v, "filterforge.try {ids: [numbers]} queues a full-material try of the ones worth it")

    def _try_dry(c, inp):
        from ..materials import ffpalette as P
        try:
            r = P.try_filters(c.cfg, c.gid, _ids(inp.get("ids")), c.who or "dry run", bool(inp.get("again")), dry_run=True)
        except P.PaletteError as ex:
            return refused(str(ex))
        return {"status": "dry_run", "would": f"queue {len(r['would_queue'])} try(s) in batch {r['batch']} at priority "
                f"{r['priority']}: {', '.join(r['would_queue'][:40])}", "skipped": r["skipped"], "unknown": r["unknown"],
                "files_written": 0}

    @op("filterforge.try", "change", "Tick filters to try as a full material: one ff_channels job each (every channel, "
        "one preset, 1024 px, tiled when the preset is seamless), signed, at priority -10 so it waits behind everything "
        "else. They render the next time ff_palette.bat runs (or an art worker reaches them) and arrive in Review with "
        "the version of Filter Forge that rendered them and its licence line. A filter tried or waiting already is left "
        "alone unless again: true.",
        {"ids": "required: the filter numbers, e.g. ['871-2', '16211-1'] (#871-2 and Library_871-2 work too)",
         "again": "optional: true to try a filter once more"}, dry=_try_dry)
    def _try(c, inp):
        from ..materials import ffpalette as P
        ids = _ids(inp.get("ids"))
        if not ids:
            return error("invalid_input", "no filter numbers", "filterforge.palette finds them")
        try:
            r = P.try_filters(c.cfg, c.gid, ids, c.who, bool(inp.get("again")))
        except P.PaletteError as ex:
            return refused(str(ex))
        return done(r, "ff_palette.bat tries renders them; filterforge.palette shows each try's state")
