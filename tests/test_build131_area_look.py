"""BUILD 131 Part 7, check 9 finished: BUILD 79's look check and the frame rate, read from what the game wrote."""
from __future__ import annotations

import json

from forge.threed import area_look as A

LIST = """# the look check's list
house__peace_evening|linden_mills_court:peace:peace_evening:film::26.5,26.9|quick
house__rain_night|linden_mills_court:peace:rain_night:film::26.5,26.9|
opera__lights_up|opera_house_stage:peace:play:film::0,0|
"""
REPORT = """2026-12-01 20:00 house__peace_evening same
2026-12-01 20:01 house__rain_night MOVED (2.1% of pixels)
"""
FR = """2026-11-18 17:12:41   BUILD 34 - Linden Mills court (stage) - night - Forward+       Forward+       1920x1055    52.0 frames a second    19.20 ms a frame (slowest  44.02; the card's own share 1.76)   41 draw calls   517 MB on the card   GPU
2026-11-18 17:11:00   BUILD 58 - Linden Mills street (painted) - Forward+            Forward+       1920x1055    815.7 frames a second     1.23 ms a frame (slowest   9.33; the card's own share 0.53)   12 draw calls   573 MB on the card   GPU
2026-11-18 17:18:00   BUILD 63 - Bill's house - power_cut - High                    Forward+       1920x1055    43.0 frames a second    23.00 ms a frame (slowest  27.00; the card's own share 1.0)   220 draw calls   1 MB on the card   GPU
2026-11-18 17:18:25   BUILD 63 - Bill's house - power_cut - Low                     Forward+       1920x1055    166.0 frames a second     6.00 ms a frame (slowest   8.00; the card's own share 1.0)   389 draw calls   1 MB on the card   GPU
"""


def test_the_look_check_says_same_moved_and_never_run(tmp_path):
    (tmp_path / "l.list").write_text(LIST)
    (tmp_path / "r.txt").write_text(REPORT)
    lst, ver = A.look_list(tmp_path / "l.list"), A.look_report(tmp_path / "r.txt")
    r = A.check_look_held("linden_mills_court", lst, ver)
    assert r["ok"] is False and "MOVED: house__rain_night" in r["line"]
    assert A.check_look_held("opera_house", lst, ver)["ok"] is None          # listed, never taken: not a pass
    assert A.check_look_held("augusta_ruin", lst, ver)["ok"] is None         # not listed
    assert A.check_look_held("linden_mills_court", lst, {})["ok"] is None    # the report missing


def test_the_frame_rate_is_read_for_the_right_place_and_against_the_budget(tmp_path):
    (tmp_path / "f.txt").write_text(FR)
    fights = [{"stage": "roadside_stop_stage", "title": "Flyers overhead", "frame_rate": {"mean_fps": 58.4, "low_fps": 42.8}}]
    (tmp_path / "f.json").write_text(json.dumps(fights))
    rows = A.frame_lines(tmp_path / "f.txt") + A.fight_lines(tmp_path / "f.json")
    court = A.check_frame_rate("linden_mills_court", "Linden Mills court", rows)
    assert court["ok"] is False and "52 frames" in court["line"] and court["old"]
    street = A.check_frame_rate("linden_mills_street", "Linden Mills -- the street: the strip mall", rows)
    assert street["ok"] is None                                            # only its painted 2D map was measured
    house = A.check_frame_rate("bills_house", "Bill's house -- the farmhouse", rows)
    assert house["measured"]["fps"] == 43.0                                # High, not the Low run beside it
    road = A.check_frame_rate("roadside_stop", "", rows)
    assert road["ok"] is False and "lowest 43" in road["line"]
    assert A.check_frame_rate("augusta_ruin", "Augusta", rows)["ok"] is None


def test_a_game_that_points_nowhere_is_not_measured():
    class NoGame:
        pass
    r = A.check_held(NoGame(), "anywhere")
    assert [x["ok"] for x in r] == [None, None]
