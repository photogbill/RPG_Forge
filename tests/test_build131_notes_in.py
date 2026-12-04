"""BUILD 131 Part 4 — notes in, canon out: a chat split into the owner's words and the assistant's, names checked against
canon, three presses, an assistant's limits, and undo."""
from __future__ import annotations

import json

import pytest

from forge.suite import notes_in as N
from forge.suite import nowait, rulings

CHAT = """My notes on the caverns

User prompt: I want the Great Stalacpipe Organ in the caverns. Old Maren is the keeper of the organ.

Response: Great idea! The Hollow Choir could gather there, led by Brother Ashcombe of the Hollow Choir.
The Hollow Choir sings only at night.

User prompt: Keep Ashcombe for later.
"""


class Adp:
    def owner(self):
        return "Owner"

    def notes_canon_files(self):
        return ("*.md",)

    def claims_files(self):
        return ("claims/*.jsonl",)

    def seeds_file(self):
        return "later/SEEDS.md"


@pytest.fixture
def game(tmp_path, monkeypatch):
    (tmp_path / "bible.md").write_text("# Bible\nOld Maren is a ferryman on the river.\nThe caverns are dark.\n", encoding="utf-8")
    (tmp_path / "claims").mkdir()
    (tmp_path / "claims" / "a.jsonl").write_text(json.dumps({"kind": "place", "id": "luray_caverns", "name": "Luray Caverns"}) + "\n")
    monkeypatch.setattr(nowait, "get", lambda path=None: {"mode": "wait", "defer_to": None})
    return tmp_path


def test_a_chat_is_split_by_its_markers_and_a_plain_note_is_all_his():
    kind, parts = N.split(CHAT)
    assert kind == "chat" and [p["who"] for p in parts] == ["owner", "owner", "assistant", "owner"]
    assert parts[2]["text"].startswith("Great idea!")
    assert N.split("Just my own thoughts about the Organ.")[0] == "plain"


def test_names_and_coined_terms_are_found_and_ordinary_words_are_not():
    t = N.terms("I want the Great Stalacpipe Organ. Old Maren keeps it. The STATIC ORCHARD play. We go Monday.")
    assert "Great Stalacpipe Organ" in t and "Old Maren" in t and "STATIC ORCHARD" in t
    assert "Monday" not in t and "We" not in t and "The" not in t


def test_already_canon_new_and_may_contradict(game):
    c = N.canon_corpus(game, Adp())
    assert N.status_of("Luray Caverns", c, "")["status"] == "canon"
    assert N.status_of("Hollow Choir", c, "")["status"] == "new"
    r = N.status_of("Old Maren", c, "Old Maren is the keeper of the organ.")
    assert r["status"] == "contradicts" and "ferryman" in r["line"]


def test_a_note_taken_in_proposes_what_is_new_with_whose_words_it_is(game):
    n = N.add(game, Adp(), None, "Owner", text=CHAT, title="caverns")
    st = {t["term"]: t["status"] for t in n["terms"]}
    assert st["Great Stalacpipe Organ"] == "new" and st["Old Maren"] == "contradicts" and st["Hollow Choir"] == "new"
    froms = {p["from"] for p in n["proposals"]}
    assert froms == {"owner", "assistant"}
    assert N.listing(game)[0]["waiting"] == len(n["proposals"])


def test_canon_later_and_not_used_and_undo(game):
    n = N.add(game, Adp(), None, "Owner", text=CHAT, title="caverns")
    mine = next(p for p in n["proposals"] if p["from"] == "owner" and "Great Stalacpipe Organ" in p["terms"])
    p = N.press(game, Adp(), n["id"], mine["id"], "canon", "Owner")
    book = rulings.search(game, "Stalacpipe")
    assert book and "caverns" in (book[0].get("source") or "")
    claims = (game / "notes_in" / "claims.jsonl").read_text(encoding="utf-8")
    assert "Great Stalacpipe Organ" in claims
    theirs = next(p for p in n["proposals"] if p["from"] == "assistant")
    with pytest.raises(PermissionError):
        N.press(game, Adp(), n["id"], theirs["id"], "canon", "Owner")            # the assistant's words: look again first
    N.press(game, Adp(), n["id"], theirs["id"], "later", "Owner")
    seeds = (game / "later" / "SEEDS.md").read_text(encoding="utf-8")
    assert "Hollow Choir" in seeds and "put here by Owner" in seeds
    r = N.undo(game, Adp(), n["id"], theirs["id"], "Owner")
    assert "Hollow Choir" not in (game / "later" / "SEEDS.md").read_text(encoding="utf-8") and r["ok"]
    r = N.undo(game, Adp(), n["id"], p["id"], "Owner")
    assert any("stays in the book" in s for s in r["said"])
    assert "Great Stalacpipe Organ" not in (game / "notes_in" / "claims.jsonl").read_text(encoding="utf-8")


def test_an_assistant_waits_unless_dont_wait_for_me_is_on_and_never_makes_its_own_words_canon(game, monkeypatch):
    n = N.add(game, Adp(), None, "Owner", text=CHAT, title="caverns")
    mine = next(p for p in n["proposals"] if p["from"] == "owner")
    theirs = next(p for p in n["proposals"] if p["from"] == "assistant")
    with pytest.raises(PermissionError):
        N.press(game, Adp(), n["id"], mine["id"], "canon", "Claude Fable")
    monkeypatch.setattr(nowait, "get", lambda path=None: {"mode": "defer", "defer_to": "Claude Fable"})
    N.press(game, Adp(), n["id"], mine["id"], "canon", "Claude Fable")
    e = rulings.search(game, mine["terms"][0])[0]
    assert e["by"] == "Owner" and e.get("recorded_by") == "Claude Fable"
    with pytest.raises(PermissionError):
        N.press(game, Adp(), n["id"], theirs["id"], "canon", "Claude Fable", second_look=True)


def test_notes_in_names_no_game():
    from pathlib import Path
    low = Path(N.__file__).read_text(encoding="utf-8").lower()
    assert not any(w in low for w in ("turing", "linden", "sarah", "valkyrie"))
