"""BUILD 131 Part 6 — status in seconds (kept until what it reads changes), running only while the engine answers, who
stopped the queue in plain words, and playable minutes."""
from __future__ import annotations

import os
import time

from forge.suite import fast_status as F


def test_the_fingerprint_changes_when_a_file_changes_and_not_otherwise(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "s.json").write_text("{}")
    f1 = F.fingerprint([tmp_path])
    assert F.fingerprint([tmp_path]) == f1
    p = tmp_path / "a" / "s.json"
    p.write_text('{"state": "made"}')
    os.utime(p, (time.time() + 5, time.time() + 5))
    assert F.fingerprint([tmp_path]) != f1


def test_a_cached_part_is_worked_out_again_only_when_the_fingerprint_changes(tmp_path, monkeypatch):
    monkeypatch.setattr(F, "_root", lambda cfg: tmp_path)
    calls = []
    def compute():
        calls.append(1)
        return {"n": len(calls)}
    v1, h1 = F.cached({}, "g", "k", compute, fp="one")
    v2, h2 = F.cached({}, "g", "k", compute, fp="one")
    v3, h3 = F.cached({}, "g", "k", compute, fp="two")
    assert v1 == v2 == {"n": 1} and h2["cached"] and not h1["cached"] and v3 == {"n": 2} and len(calls) == 2


def test_running_only_while_the_engine_answers():
    assert F.engine_line(4, True)["running"] == 4
    r = F.engine_line(4, False)
    assert r["running"] == 0 and r["waiting_for_engine"] == 4 and "not answering" in r["line"]


def test_a_stop_by_the_person_is_said_as_not_a_fault_with_what_to_double_click():
    line = F.stop_line({"running": False, "last_stop": {"at": "2026-12-03T13:34:49", "how": "window closed", "gap_minutes": 232}})
    assert "13:34" in line and "closed by the person" in line and "not a fault" in line and "make_what_we_need.bat" in line
    assert F.stop_line({"running": True}) == ""


class _Adp:
    def __init__(self, places):
        self._p = places

    def playable_places(self):
        return self._p, "2026-12-04 01:43"


def test_playable_minutes_count_from_the_title_until_the_first_stand_in():
    places = [{"id": "a", "order": 1, "real": True, "minutes": 3}, {"id": "b", "order": 2, "real": True},
              {"id": "c", "order": 3, "real": False, "why": ["prop fence_a (grey box)"]}, {"id": "d", "order": 4, "real": True}]
    r = F.playable({}, "g", _Adp(places))
    assert r["minutes"] == 3 + F.MINUTES_PER_PLACE and r["places"] == 2 and r["stops_at"] == "c" and r["estimated"] == 1
    assert "fence_a" in r["line"] and "2026-12-04" in r["line"]
    assert F.playable({}, "g", object())["minutes"] is None
