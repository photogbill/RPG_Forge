"""BUILD 112 — a desk for another assistant: it reads what it is allowed to and hands work in; it changes nothing.

Everything runs against a game folder made in a temporary folder (never a real game). The connector tests need the MCP
library (venv_mcp) and are skipped without it.
"""
from __future__ import annotations

import ast
import base64
import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

from forge.desk import reads, seats, store, view

REPO = Path(__file__).resolve().parents[1]
PNG = base64.b64decode(b"iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")


@pytest.fixture()
def game(tmp_path):
    g = tmp_path / "game"
    (g / "desk" / "helper").mkdir(parents=True)
    (g / "desk" / "seats.json").write_text(json.dumps({"seats": [{"id": "helper", "name": "Helper"}]}), encoding="utf-8")
    (g / "desk" / "helper" / "may_read.json").write_text(json.dumps({
        "may": [{"in": "game", "glob": "*.md"}, {"in": "game", "glob": "project/data/**"}, {"in": "forge", "glob": "docs/**"}],
        "never": ["game/mail/**", "game/project/data/secret_plans/**"]}), encoding="utf-8")
    (g / "bible.md").write_text("line one\nline two\nthe word lantern\n", encoding="utf-8")
    (g / "mail").mkdir()
    (g / "mail" / "letter.md").write_text("private", encoding="utf-8")
    (g / "project" / "data" / "secret_plans").mkdir(parents=True)
    (g / "project" / "data" / "items.json").write_text('{"lantern": 1}\n', encoding="utf-8")
    (g / "project" / "data" / "secret_plans" / "x.json").write_text("{}", encoding="utf-8")
    (g / "project" / "data" / "blob.bin").write_bytes(b"\x00\x01\x02" * 10)
    (g / "project" / "data" / "cache").mkdir()
    (g / "project" / "data" / "cache" / "c.json").write_text("{}", encoding="utf-8")
    (g / ".gitignore").write_text("project/data/cache/\n", encoding="utf-8")
    (g / "project" / "src").mkdir()
    (g / "project" / "src" / "main.gd").write_text("extends Node\n", encoding="utf-8")
    return g


def _guard(g):
    st = store.Seat(g, "helper")
    return st, reads.Guard(g, st.dir, REPO)


def _log(st):
    return [json.loads(l) for p in st.dir.glob("reads_*.log") for l in p.read_text(encoding="utf-8").splitlines()]


def test_the_guard_reads_what_is_allowed_and_refuses_the_rest_and_logs_both(game):
    st, g = _guard(game)
    r = g.read("game/bible.md", 2, 1)
    assert r["text"] == "2: line two" and r["more"] and r["next_start_line"] == 3
    for bad, why in [("game/../outside.md", "climbs"), ("game/mail/letter.md", "never-list"),
                     ("game/project/data/secret_plans/x.json", "never-list"), ("game/project/src/main.gd", "not on this seat"),
                     ("game/project/data/cache/c.json", "git-ignored"), ("game/desk/helper/may_read.json", "never-list"),
                     ("forge/local/private_words.txt", "never-list"), ("C:/Windows/win.ini", "not a desk path"),
                     ("/etc/passwd", "not a desk path"), ("game/project/data/blob.bin", "not a text file")]:
        with pytest.raises(seats.DeskError) as e:
            g.read(bad)
        assert why in str(e.value), (bad, str(e.value))
    rows = _log(st)
    assert any(x.get("path") == "game/bible.md" and x.get("bytes") for x in rows)
    assert sum(1 for x in rows if x.get("refused")) >= 7          # every refusal that reached a path is on file


def test_a_link_is_refused(game, tmp_path):
    outside = tmp_path / "outside.md"
    outside.write_text("not yours", encoding="utf-8")
    try:
        os.symlink(outside, game / "linked.md")
    except (OSError, NotImplementedError):
        pytest.skip("this computer cannot make a link without rights")
    _, g = _guard(game)
    with pytest.raises(seats.DeskError):
        g.read("game/linked.md")


def test_listing_and_search_see_only_the_allowed_files(game):
    _, g = _guard(game)
    files = g.listing("game")["files"]
    assert "game/bible.md" in files and "game/project/data/items.json" in files
    assert not any("mail" in f or "secret" in f or "cache" in f or f.endswith(".gd") for f in files)
    hits = g.search("lantern")["hits"]
    assert {h["path"] for h in hits} == {"game/bible.md", "game/project/data/items.json"}


def test_no_list_means_nothing_may_be_read(game):
    (game / "desk" / "helper" / "may_read.json").unlink()
    _, g = _guard(game)
    with pytest.raises(seats.DeskError):
        g.read("game/bible.md")


def test_states_only_move_forward_and_a_decision_needs_a_reason_and_a_person(game):
    st = store.Seat(game, "helper")
    f = st.add_finding("gap", "Something is missing.", file="game/bible.md", line=2, sure="high")
    with pytest.raises(seats.DeskError):
        st.decide("finding", f["id"], "confirmed", "", "Claude Opus")            # no reason
    with pytest.raises(seats.DeskError):
        st.decide("finding", f["id"], "confirmed", "yes", "Helper")             # a seat never decides
    with pytest.raises(seats.DeskError):
        st.decide("finding", f["id"], "adopted", "wrong verdict", "Claude Opus")
    d = st.decide("finding", f["id"], "confirmed", "It is missing.", "Claude Opus")
    assert d["verdict"] == "confirmed" and st.meta("finding", f["id"])["state"] == "confirmed"
    with pytest.raises(seats.DeskError):
        st.decide("finding", f["id"], "not_a_problem", "changed my mind", "Claude Opus")   # never backwards or sideways
    p = st.add_proposal("Tidy", "Because.", [{"path": "game/project/src/main.gd", "content": "extends Node2D\n"}])
    st.mark_reading(p["id"], "Bill")
    with pytest.raises(seats.DeskError):
        st.mark_reading(p["id"], "Bill")
    st.decide("proposal", p["id"], "adopted_in_part", "The idea, not the file.", "Bill")
    assert [x["id"] for x in st.decisions()] == [f["id"], p["id"]]


def test_a_proposals_files_land_only_under_its_own_folder(game):
    st = store.Seat(game, "helper")
    for bad in ["../x.gd", "game/../../x.gd", "C:/x.gd", "/x.gd", "x.gd", "game", "game/a/../../b"]:
        with pytest.raises(seats.DeskError):
            st.add_proposal("Bad", "No.", [{"path": bad, "content": "x"}])
    p = st.add_proposal("Good", "Yes.", [{"path": "game/project/src/new.gd", "content": "extends Node\n"},
                                         {"path": "forge/forge/x.py", "content": "print(1)\n"}])
    folder = st.folder("proposal") / p["id"] / "files"
    assert (folder / "game/project/src/new.gd").is_file() and (folder / "forge/forge/x.py").is_file()
    assert not (game / "project" / "src" / "new.gd").exists()                   # nothing is copied in


def test_pictures_by_hand_are_paired_by_order_and_a_seat_with_bytes_hands_in(game):
    st = store.Seat(game, "helper")
    a = st.add_picture_request("Claude Opus", "A red chair.")
    b = st.add_picture_request("Claude Opus", "A blue lamp.")
    st.picture_made(a["id"], "img_1")
    st.picture_made(b["id"], "img_2")
    (st.inbox() / "Generated_aaa.png").write_bytes(PNG)
    os.utime(st.inbox() / "Generated_aaa.png", (1000, 1000))
    (st.inbox() / "Generated_bbb.png").write_bytes(PNG)
    os.utime(st.inbox() / "Generated_bbb.png", (2000, 2000))
    guesses = {x["file"]: x["guess"] for x in st.pair_inbox()}
    assert guesses == {"Generated_aaa.png": a["id"], "Generated_bbb.png": b["id"]}
    st.accept_pair("Generated_aaa.png", a["id"], "Bill")
    assert st.meta("picture", a["id"])["state"] == "handed_in" and st.pictures_of(a["id"])
    r = st.hand_in_picture(b["id"], base64.b64encode(PNG).decode())
    assert r["file"].endswith(".png") and st.meta("picture", b["id"])["state"] == "handed_in"
    with pytest.raises(seats.DeskError):
        st.hand_in_picture(b["id"], base64.b64encode(b"not a picture").decode())


def test_the_paste_for_an_ask_names_refused_files_and_never_includes_them(game):
    st = store.Seat(game, "helper")
    a = st.add_ask("Claude Opus", "missing", ["game/bible.md", "game/mail/letter.md", "game/project/data/**"], "What is missing?")
    t = view.copy_text_for_ask(st, a["id"], REPO)
    assert "the word lantern" in t and '"lantern": 1' in t
    assert "private" not in t and "game/mail/letter.md: not included" in t


def test_the_scoreboard_retires_a_kind_of_ask_under_one_in_five(game):
    st = store.Seat(game, "helper")
    a = st.add_ask("Claude Opus", "same_lines", ["game/bible.md"], "Lines that sound alike.")
    for i in range(10):
        f = st.add_finding("idea", f"finding {i}", ask=a["id"])
        st.decide("finding", f["id"], "confirmed" if i == 0 else "not_a_problem", "judged", "Claude Opus")
    sb = {s["kind"]: s for s in st.scoreboard()}
    assert sb["same_lines"]["rate"] == 0.1 and sb["same_lines"]["retire"]


def test_a_whole_cycle_changes_nothing_outside_the_desk(game):
    def snap():
        return {p.relative_to(game).as_posix(): hashlib.md5(p.read_bytes()).hexdigest()
                for p in game.rglob("*") if p.is_file() and "desk" not in p.relative_to(game).parts}
    before = snap()
    st, g = _guard(game)
    g.read("game/bible.md")
    g.search("lantern")
    a = st.add_ask("Claude Opus", "missing", ["game/bible.md"], "Look.")
    f = st.add_finding("fault", "A fault.", file="game/bible.md", line=1, ask=a["id"])
    p = st.add_proposal("Fix", "Why.", [{"path": "game/bible.md", "content": "rewritten"}])
    q = st.add_picture_request("Claude Opus", "A chair.")
    st.hand_in_picture(q["id"], base64.b64encode(PNG).decode())
    for k, i, v in [("finding", f["id"], "confirmed"), ("proposal", p["id"], "declined"), ("picture", q["id"], "accepted"),
                    ("ask", a["id"], "closed")]:
        st.decide(k, i, v, "reason", "Claude Opus")
    assert snap() == before


def test_the_desk_imports_nothing_that_approves_delivers_or_queues():
    allowed_forge = {"forge.desk", "forge.desk.reads", "forge.desk.seats", "forge.desk.store", "forge.desk.view", "forge.desk.doorstate", "forge.config"}
    for folder in ("desk", "deskserver"):
        for f in (REPO / "forge" / folder).glob("*.py"):
            tree = ast.parse(f.read_text(encoding="utf-8"))
            for n in ast.walk(tree):
                mods = []
                if isinstance(n, ast.Import):
                    mods = [a.name for a in n.names]
                elif isinstance(n, ast.ImportFrom):
                    if n.level == 0:
                        base = n.module or ""
                    else:
                        base = {1: "forge." + folder, 2: "forge"}[n.level] + ("." + n.module if n.module else "")
                    mods = [f"{base}.{a.name}" if base in ("forge", "forge.desk", "forge." + folder) else base for a in n.names]
                for m in mods:
                    if m.startswith("forge"):
                        assert m in allowed_forge or m.startswith("forge.deskserver"), f"{f.name} imports {m}"


def test_nothing_in_the_new_forge_files_names_a_game_or_an_assistant():
    files = list((REPO / "forge" / "desk").glob("*.py")) + list((REPO / "forge" / "deskserver").glob("*.py")) + [
        REPO / "forge" / "mcpserver" / "ops_desk.py", REPO / "forge" / "suite" / "desk.py", REPO / "forge" / "suite" / "desk.js"]
    for f in files:
        t = f.read_text(encoding="utf-8").lower()
        assert "gemini" not in t, f.name


def test_claude_gets_the_desk_operations_in_the_forge_connector():
    from forge.mcpserver import ops
    for name in ("desk.status", "desk.ask", "desk.picture.ask", "desk.findings", "desk.proposals", "desk.pictures",
                 "desk.decide", "desk.may_read", "desk.reads", "desk.pair", "desk.reading"):
        assert name in ops.OPS, name
    assert "desk.may_read_save" not in ops.OPS                                 # the list is the owner's alone


def test_only_a_person_changes_what_a_seat_may_read(game, monkeypatch):
    from forge.suite import desk as section
    monkeypatch.setattr(section, "_root", lambda cfg, gid: game)
    r = section.act({}, "desk_may_read_save", {"game": "g", "list": {"may": [], "never": []}}, "Claude Opus")
    assert not r["ok"]
    r = section.act({}, "desk_may_read_save", {"game": "g", "list": {"may": [{"in": "game", "glob": "*.md"}], "never": []}}, "Bill")
    assert r["ok"] and json.loads((game / "desk" / "helper" / "may_read.json").read_text(encoding="utf-8"))["never"] == []
    assert list((game / "desk" / "helper" / "_history").glob("may_read_*.json"))


def test_the_seats_connector_offers_only_desk_tools(game, monkeypatch):
    pytest.importorskip("mcp")
    pytest.importorskip("pydantic")
    import anyio
    from forge.deskserver import server
    monkeypatch.setattr(server.seats, "game_root", lambda gid, fr=None: game)
    d = server.Desk("g", "helper", REPO)
    srv = server.build_server(d)
    tools = anyio.run(srv.list_tools)
    names = sorted(t.name for t in tools)
    assert names == server.TOOL_NAMES and all(n.startswith("desk_") for n in names)
    ro = {t.name: t.annotations.read_only_hint for t in tools}
    assert ro["desk_read"] and not ro["desk_finding"] and not ro["desk_proposal"]
    out = json.loads(d.call("desk_read", lambda **k: d.guard().read(**k), vpath="game/mail/letter.md"))
    assert "refused" in out
    out = json.loads(d.call("desk_proposal", d.proposal, title="t", why="w",
                            files=[server.ProposedFile(path="game/project/src/a.gd", content="x")]))
    assert out["state"] == "new"


# ---------------------------------------------------------------- Part 3: the door (tested on 127.0.0.1; no tunnel)
def test_the_doors_state_is_shut_unless_its_heartbeat_is_fresh(tmp_path):
    pytest.importorskip("mcp")
    from forge.deskserver import door
    assert door.state(tmp_path)["open"] is False
    (tmp_path / "state.json").write_text(json.dumps({"open": True, "beat": 0, "address": "https://x/secret/mcp"}), encoding="utf-8")
    s = door.state(tmp_path)
    assert s["open"] is False and "address" not in s
    import time as _t
    (tmp_path / "state.json").write_text(json.dumps({"open": True, "beat": _t.time(), "address": "https://x/s/mcp"}), encoding="utf-8")
    assert door.state(tmp_path)["open"] is True and "address" not in door.state(tmp_path)


def test_the_door_passes_only_the_secret_path_caps_calls_and_its_outside_test_refuses_the_never_list(game, monkeypatch, tmp_path):
    pytest.importorskip("mcp")
    uvicorn = pytest.importorskip("uvicorn")
    import socket
    import threading
    import time as _t
    from forge.deskserver import door, server
    monkeypatch.setattr(server.seats, "game_root", lambda gid, fr=None: game)
    monkeypatch.setattr(door, "DOOR", tmp_path / "door")
    secret = "s" * 43
    app = door.build_app(server.Desk("g", "helper", REPO), secret)
    with socket.socket() as so:
        so.bind(("127.0.0.1", 0))
        port = so.getsockname()[1]
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    th = threading.Thread(target=srv.run, daemon=True)
    th.start()
    for _ in range(50):
        if srv.started:
            break
        _t.sleep(0.1)
    try:
        os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"
        r = door.self_test(f"http://127.0.0.1:{port}", secret, tries=2, wait_s=0.2)
        assert r["passed"], r
        rows = [json.loads(l) for l in (tmp_path / "door" / "calls.jsonl").read_text(encoding="utf-8").splitlines()]
        assert any(x.get("allowed") is False and x.get("path") == "/mcp" for x in rows)
        assert not any(secret in json.dumps(x) for x in rows)                    # the secret is never written down
        app.per_minute = 0                                                       # the cap answers 429
        import urllib.error
        import urllib.request
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/{secret}/mcp", data=b"{}", method="POST"), timeout=10)
        assert e.value.code == 429
    finally:
        srv.should_exit = True
        th.join(5)


def test_the_door_finds_a_new_address_through_public_dns_when_this_pcs_dns_cannot_see_it(monkeypatch):
    pytest.importorskip("mcp")
    import io
    import socket
    import urllib.request
    from forge.deskserver import door

    def no_dns(*a, **k):
        raise socket.gaierror(11001, "getaddrinfo failed")
    asked = []

    def doh(req, timeout=10):
        asked.append(req.full_url)
        return io.BytesIO(json.dumps({"Answer": [{"type": 5, "data": "x."}, {"type": 1, "data": "104.16.0.1"}]}).encode())
    monkeypatch.setattr(socket, "getaddrinfo", no_dns)
    monkeypatch.setattr(urllib.request, "urlopen", doh)
    ip, how = door.resolve("new-name.trycloudflare.com")
    assert ip == "104.16.0.1" and how.startswith("Cloudflare") and asked[0].startswith("https://1.1.1.1/")
