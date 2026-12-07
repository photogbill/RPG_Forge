"""BUILD 138: the playable line reads each place's own minutes (measured or estimated by the game's rule), counts
"not counted" things (an effect) as no stop, and carries the board of the next stops."""
from __future__ import annotations

from forge.suite import fast_status as F


class FakeAdapter:
    def __init__(self, places, board=None):
        self._places, self._board = places, board

    def playable_places(self):
        return self._places, "2026-12-05 23:00"

    def playable_board(self):
        return self._board or []


def test_a_place_with_its_own_minutes_is_counted_by_them_not_by_the_default():
    a = FakeAdapter([
        {"id": "a", "name": "A", "order": 1, "real": True, "why": [], "minutes": 7.5, "how": "estimated"},
        {"id": "b", "name": "B", "order": 2, "real": True, "why": [], "minutes": 4.0, "how": "measured"},
        {"id": "c", "name": "C", "order": 3, "real": True, "why": [], "minutes": None},
        {"id": "d", "name": "The fourth", "order": 4, "real": False, "why": ["the place itself is ASCII greybox"]},
    ])
    r = F.playable(None, "g", a)
    assert r["minutes"] == round(7.5 + 4.0 + F.MINUTES_PER_PLACE)
    assert (r["measured"], r["game_estimated"], r["estimated"]) == (1, 1, 1)
    assert r["measured_minutes"] == 4.0
    assert "4 minutes measured in 1" in r["line"] and "1 estimated by the game's rule" in r["line"]
    assert r["stops_at"] == "d" and "The fourth (`d`)" in r["line"]


def test_the_board_travels_with_the_line_and_is_cut_at_ten():
    board = [{"id": f"p{i}", "name": f"P{i}", "who": ["Fable"], "items": []} for i in range(14)]
    r = F.playable(None, "g", FakeAdapter([{"id": "x", "order": 1, "real": False, "why": []}], board))
    assert len(r["board"]) == 10 and r["board"][0]["id"] == "p0"


def test_an_adapter_without_a_board_still_gives_its_line():
    class Old:
        def playable_places(self):
            return [{"id": "x", "order": 1, "real": True, "why": [], "minutes": None}], None
    r = F.playable(None, "g", Old())
    assert r["minutes"] == round(F.MINUTES_PER_PLACE) and r["board"] == []
