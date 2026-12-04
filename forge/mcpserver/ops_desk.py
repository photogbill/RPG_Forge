"""The desk, from Claude's side (BUILD 112 Part 1): ask a seat for a read-through or a picture, read what it handed in,
decide each with a reason. Loaded by ops.py like every ops_*.py beside it.

    desk.status · desk.asks · desk.findings · desk.proposals · desk.pictures · desk.may_read · desk.reads   (read)
    desk.ask · desk.picture.ask · desk.reading · desk.decide · desk.pair                               (change, signed)

The seat itself never gets these: it has its own connector (forge/deskserver) with desk_* tools only. What a seat may read
is the owner's to change (in the suite); no operation here changes it.
"""
from __future__ import annotations


def install(ns) -> None:
    op, done, error, refused = ns.op, ns.done, ns.error, ns.refused

    def _seat(c, inp):
        from ..desk import store, seats
        root = ns._game_root(c)
        sid = str(inp.get("seat") or "")
        if not sid:
            ids = seats.seat_ids(root)
            if len(ids) != 1:
                raise seats.DeskError(f"say which seat: {ids or 'the game has no desk/seats.json yet'}")
            sid = ids[0]
        return store.Seat(root, sid)

    def _run(fn):
        from ..desk.seats import DeskError
        try:
            return fn()
        except DeskError as ex:
            return refused(str(ex), "Desk")
        except FileNotFoundError as ex:
            return error("not_found", str(ex), "tell the owner")

    SEAT = "optional: the seat id (only needed when the game has more than one)"

    @op("desk.status", "read", "The game's desk: each seat (another assistant that reads and proposes), what it has handed "
        "in that waits for a decision, its open asks and picture requests, pictures waiting in its inbox.")
    def _status(c, inp):
        from ..desk import view
        return _run(lambda: done(view.overview(ns._game_root(c))))

    @op("desk.asks", "read", "The read-throughs asked of a seat.", {"seat": SEAT, "state": "optional: open | closed | all"})
    def _asks(c, inp):
        from ..desk import view
        st = inp.get("state") or "open"
        return _run(lambda: done(view.asks(_seat(c, inp), None if st == "all" else st)))

    @op("desk.findings", "read", "A seat's findings with their text (gap, contradiction, fault, idea; file and line; how sure).",
        {"seat": SEAT, "state": "optional: new (default) | confirmed | not_a_problem | already_known | all"})
    def _findings(c, inp):
        from ..desk import view
        st = inp.get("state") or "new"
        return _run(lambda: done(view.findings(_seat(c, inp), None if st == "all" else st)[:ns.RESULT_LIMIT]))

    @op("desk.proposals", "read", "A seat's code proposals. With id: the whole proposed files and the files as they are now.",
        {"seat": SEAT, "state": "optional: new|being_read (default) | all | a verdict", "id": "optional: one proposal, e.g. C-001"})
    def _proposals(c, inp):
        from ..desk import view

        def go():
            s = _seat(c, inp)
            st = inp.get("state") or ("all" if inp.get("id") else "new|being_read")
            rows = view.proposals(s, None if st == "all" else st, inp.get("id") or "", with_files=bool(inp.get("id")))
            for r in rows:
                if "current" in r:
                    r["current"] = {f: view.current_file(s.root, f) for f in r.get("files") or []}
            return done(rows)
        return _run(go)

    @op("desk.pictures", "read", "A seat's picture requests, the pictures handed in for each, and the inbox (downloads put "
        "there by hand) with a guess of which request each belongs to.", {"seat": SEAT})
    def _pictures(c, inp):
        from ..desk import view
        return _run(lambda: done(view.pictures(_seat(c, inp))))

    @op("desk.may_read", "read", "What a seat may read and what it never may (only the owner changes this, in the suite).",
        {"seat": SEAT})
    def _may(c, inp):
        from ..desk import view
        return _run(lambda: done(view.may_read(_seat(c, inp))))

    @op("desk.reads", "read", "Every file a seat read (what left this PC), newest last.", {"seat": SEAT, "days": "optional: 7"})
    def _reads(c, inp):
        from ..desk import view
        return _run(lambda: done(view.read_log(_seat(c, inp), int(inp.get("days") or 7))[-300:]))

    @op("desk.ask", "change", "Ask a seat for a read-through: which files (game/... or forge/... paths or globs) and what to "
        "look for. It answers with findings.",
        {"seat": SEAT, "kind": "required: a short kind, e.g. writeup_vs_lyrics, same_sounding_lines, missing, lost_player",
         "files": "required: a list of paths or globs", "look_for": "required: what to look for, in plain words",
         "title": "optional"})
    def _ask(c, inp):
        return _run(lambda: done(_seat(c, inp).add_ask(c.who, inp["kind"], list(inp["files"]), inp["look_for"],
                                                       inp.get("title") or "")))

    @op("desk.picture.ask", "change", "Ask a seat for a picture (e.g. a picture a 3D model will be made from).",
        {"seat": SEAT, "words": "required: the picture in plain words", "count": "optional: 1", "size": "optional: e.g. 1024x1024",
         "references": "optional: a list of paths", "for": "optional: the world-list id it is for", "title": "optional"})
    def _pask(c, inp):
        return _run(lambda: done(_seat(c, inp).add_picture_request(
            c.who, inp["words"], count=int(inp.get("count") or 1), size=inp.get("size") or "",
            references=inp.get("references") or [], for_id=inp.get("for") or "", title=inp.get("title") or "")))

    @op("desk.reading", "change", "Mark a proposal as being read (so it is not read twice).", {"seat": SEAT, "id": "required"})
    def _reading(c, inp):
        return _run(lambda: done(_seat(c, inp).mark_reading(inp["id"], c.who)))

    @op("desk.decide", "change", "Decide one hand-in, always with a reason the seat will read. Findings: confirmed | "
        "not_a_problem | already_known. Proposals: adopted | adopted_in_part | declined | already_known (adopting changes no "
        "file: the lane that owns the file writes the change itself, with its tests). Pictures: accepted | declined | "
        "withdrawn. Asks: closed.",
        {"seat": SEAT, "kind": "required: finding | proposal | picture | ask", "id": "required", "verdict": "required",
         "reason": "required"})
    def _decide(c, inp):
        return _run(lambda: done(_seat(c, inp).decide(inp["kind"], inp["id"], inp["verdict"], inp["reason"], c.who)))

    @op("desk.pair", "change", "Pair a picture in the seat's inbox with a picture request (moves it into the request's drop "
        "folder).", {"seat": SEAT, "file": "required: the file name in the inbox", "request": "required: e.g. P-001"})
    def _pair(c, inp):
        return _run(lambda: done(_seat(c, inp).accept_pair(inp["file"], inp["request"], c.who)))
