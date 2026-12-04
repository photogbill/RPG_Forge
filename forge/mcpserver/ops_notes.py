"""Connector operations for notes in, canon out (BUILD 131 Part 4). Loaded with every ops_*.py.

    notes.list     read    the notes taken in, with how many wait to be sorted, new names, possible contradictions
    notes.show     read    one note: its names (canon / new / may contradict, with the line) and its passages to sort
    notes.take_in  change  everything in the game's notes_in/_drop folder taken in
    notes.press    change  canon | later | not_used on one passage — an assistant only while "Don't wait for me" is on,
                           and never an assistant's own words to canon
    notes.undo     change  a press taken back
"""
from __future__ import annotations


def install(ns) -> None:
    op, done, error, refused = ns.op, ns.done, ns.error, ns.refused

    def _ctx(c):
        from ..suite import games
        root = games.game_root(c.cfg, c.gid)
        return root, (games.adapter(c.cfg, c.gid) if games.has_adapter(c.cfg, c.gid) else None)

    @op("notes.list", "read", "The owner's notes taken in (Story -> Notes): each with how many passages wait to be sorted, "
        "its new names and the names that may contradict canon.", {})
    def _list(c, inp):
        from ..suite import notes_in
        root, _ = _ctx(c)
        return done({"notes": notes_in.listing(root), "drop": str(notes_in.drop_dir(root))})

    @op("notes.show", "read", "One note: every name in it (already canon / new / may contradict, with the canon line) and "
        "its passages to sort, each marked as the owner's words or the assistant's.", {"note": "required"})
    def _show(c, inp):
        from ..suite import notes_in
        root, _ = _ctx(c)
        try:
            return done(notes_in.load(root, str(inp.get("note") or "")))
        except FileNotFoundError:
            return error("not_found", "no such note", "notes.list")

    def _take_dry(c, inp):
        from ..suite import notes_in
        root, _ = _ctx(c)
        files = [p.name for p in notes_in.drop_dir(root).iterdir() if p.is_file()]
        return {"status": "dry_run", "would": f"take in {len(files)} file(s): {', '.join(files[:20])}", "files_written": 0}

    @op("notes.take_in", "change", "Take in everything in the game's notes_in/_drop folder (text, Markdown, PDF).", {},
        dry=_take_dry)
    def _take(c, inp):
        from ..suite import notes_in
        root, adp = _ctx(c)
        return done(notes_in.take_in_drop(root, adp, c.who))

    def _press_dry(c, inp):
        return {"status": "dry_run", "would": f"press {inp.get('choice')} on {inp.get('note')} {inp.get('p')}", "files_written": 0}

    @op("notes.press", "change", "Sort one passage of a note: canon (a line in the rulings book with its source and date, "
        "its names in the claims register), later (the seeds file), not_used. An assistant may press only while the owner's "
        "\"Don't wait for me\" is on, and never makes an assistant's words canon.",
        {"note": "required", "p": "required: the passage id", "choice": "required: canon | later | not_used",
         "words": "optional: the line to record, when it should be shorter than the passage"}, dry=_press_dry)
    def _press(c, inp):
        from ..suite import notes_in
        root, adp = _ctx(c)
        try:
            p = notes_in.press(root, adp, str(inp.get("note")), str(inp.get("p")), str(inp.get("choice")), c.who,
                               note_words=str(inp.get("words") or ""))
        except PermissionError as ex:
            return refused(str(ex), "Settings -> Don't wait for me")
        except ValueError as ex:
            return error("invalid_input", str(ex))
        return done(p)

    @op("notes.undo", "change", "Take a press back (seeds and claims lines it wrote are taken out; a ruling is retired by a "
        "person in the rulings book).", {"note": "required", "p": "required"})
    def _undo(c, inp):
        from ..suite import notes_in
        root, adp = _ctx(c)
        try:
            return done(notes_in.undo(root, adp, str(inp.get("note")), str(inp.get("p")), c.who))
        except ValueError as ex:
            return error("invalid_input", str(ex))
