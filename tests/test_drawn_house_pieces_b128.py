"""BUILD 128: the drawn house's separate pieces (forge/threed/drawn_house_pieces.py). Plain asserts."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from forge.threed import drawn_house_model as M


def _drawing(pieces):
    return {"id": "t", "wings": [{"id": "a", "shape": {"poly": [[-5, -4], [5, -4], [5, 4], [-5, 4]]},
            "walls": {"thickness": 0.3, "names": {"north": 0, "east": 1, "south": 2, "west": 3}},
            "roof": {"kind": "flat", "height": 3.0}}],
            "openings": [{"wing": "a", "face": "south", "at": {"x": 0}, "kind": "glazed", "sill": 1.0, "width": 0.9, "height": 0.8},
                         {"wing": "a", "face": "south", "at": {"x": 3}, "kind": "glazed", "sill": 1.0, "width": 2.0, "height": 1.2}],
            "pieces": pieces}


def test_shutters_two_states_only_small_windows():
    _, r, _ = M.build(_drawing({"shutters": [{"faces": [["a", "south"]], "max_width": 1.0}]}))
    assert r["shutters"]["count"] == 1
    assert "shutters_shut" in r["objects"] and "shutters_open" in r["objects"]


def test_pieces_are_named_objects_and_mast_left_out_of_box():
    d = _drawing({"glazed_rooms": [{"id": "watch_room", "rect": [-1, -1, 1, 1], "z0": 3.0, "sill_z": 3.5, "z1": 5.0}],
                  "masts": [{"id": "mast", "at": [6, 0], "height": 20.0}],
                  "hatches": [{"id": "bulkhead", "wing": "a", "face": "north", "at": {"x": 0}, "width": 1.2, "out": 1.5, "high": 0.7, "low": 0.3}],
                  "lamps": [{"id": "ne", "at": [5, -4], "z": 2.6, "toward": [1, -1]}],
                  "cameras": [{"id": "ne", "at": [5, -4], "z": 2.8, "toward": [1, -1]}],
                  "canopies": [{"id": "porch", "rect": [-1, 4, 1, 6], "z": 2.5, "posts": [[-0.9, 5.9], [0.9, 5.9]]}]})
    d["export"] = {"leave_out_of_box": ["mast"]}
    _, r, _ = M.build(d)
    for name in ("watch_room", "mast", "bulkhead", "light_ne", "camera_ne", "porch"):
        assert name in r["objects"], name
    assert r["box"]["z"][1] < 6.0                 # the 20 m mast is not in the box
    assert r["box"]["y"][0] < -5.4                # the hatch stands out from the north face


if __name__ == "__main__":
    test_shutters_two_states_only_small_windows()
    test_pieces_are_named_objects_and_mast_left_out_of_box()
    print("2/2 ok")
