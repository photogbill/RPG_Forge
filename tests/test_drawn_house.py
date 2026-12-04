"""A house from a drawing (BUILD 122): the pure geometry, no Blender. Plain asserts, so they also run without pytest."""
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from forge.threed import drawn_house_model as M  # noqa: E402


def _square_wing(wid="a", x0=0.0, x1=4.0, y0=0.0, y1=3.0, **kw):
    w = {"id": wid, "shape": {"poly": [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]},
         "walls": {"thickness": 0.3, "names": {"north": 0, "east": 1, "south": 2, "west": 3}},
         "roof": {"kind": "flat", "height": 3.0}}
    w.update(kw)
    return w


def _arc_drawing(n=10):
    return {"wings": [{"id": "c", "shape": {"arc": {"centre": [16.0, 0.0], "r_in": 9.0, "r_out": 14.5, "from_deg": 218,
                                                     "to_deg": 142, "segments": n}},
                       "walls": {"thickness": 0.45}, "roof": {"kind": "mono", "low": {"face": "inner", "height": 3.2},
                                                               "high": {"face": "outer", "height": 5.4}}}]}


def test_arc_points_count_and_ends():
    for n in (1, 10, 14):
        pts = M.arc_points((16.0, 0.0), 14.5, 218, 142, n)
        assert len(pts) == n + 1
        a0, a1 = math.radians(218), math.radians(142)
        assert abs(pts[0][0] - (16 + 14.5 * math.cos(a0))) < 1e-9 and abs(pts[0][1] - 14.5 * math.sin(a0)) < 1e-9
        assert abs(pts[-1][0] - (16 + 14.5 * math.cos(a1))) < 1e-9 and abs(pts[-1][1] - 14.5 * math.sin(a1)) < 1e-9
    # 218 deg is the north end (y negative, since y runs south)
    assert M.arc_points((16.0, 0.0), 9.0, 218, 142, 10)[0][1] < 0


def test_arc_wing_has_n_plus_one_points_on_each_radius():
    built, _ = M.compile_wings(_arc_drawing(10))
    poly = built["c"]["poly"]
    c = (16.0, 0.0)
    on_out = [p for p in poly if abs(math.hypot(p[0] - c[0], p[1] - c[1]) - 14.5) < 1e-6]
    on_in = [p for p in poly if abs(math.hypot(p[0] - c[0], p[1] - c[1]) - 9.0) < 1e-6]
    assert len(on_out) == 11 and len(on_in) == 11
    names = [f["name"] for f in built["c"]["faces"]]
    assert names.count("outer") == 10 and names.count("inner") == 10 and "end_from" in names and "end_to" in names
    segs = [f["seg"] for f in built["c"]["faces"] if f["name"] == "outer"]
    assert segs == list(range(1, 11))
    # inner segment 1 is at the from (north) end, like outer segment 1
    i1 = [f for f in built["c"]["faces"] if f["name"] == "inner" and f["seg"] == 1][0]
    o1 = [f for f in built["c"]["faces"] if f["name"] == "outer" and f["seg"] == 1][0]
    assert i1["a"][1] < 0 and o1["a"][1] < 0


def test_poly_faces_in_edge_order_and_area():
    d = {"wings": [{"id": "b", "shape": {"poly": [[-13.0, -9.0], [-8.4, -9.0], [-8.4, 5.0], [-10.7, 9.0], [-13.0, 5.0]]},
                    "walls": {"thickness": 0.6}, "roof": {"kind": "flat", "height": 3}}]}
    built, _ = M.compile_wings(d)
    faces = built["b"]["faces"]
    assert [f["i"] for f in faces] == [0, 1, 2, 3, 4]
    assert faces[0]["a"] == (-13.0, -9.0) and faces[0]["b"] == (-8.4, -9.0)
    expected = 4.6 * 14.0 + 0.5 * 4.6 * 4.0
    assert abs(M.area(built["b"]["poly"]) - expected) < 1e-9
    # outward normals: the north face looks north (-y), the east face east
    assert faces[0]["n"][1] < -0.99 and faces[1]["n"][0] > 0.99


def test_batter_wider_at_the_ground():
    h, b = 1.1, math.radians(12)
    assert abs(M.batter_at(0.0, h, b) - h * math.tan(b)) < 1e-12
    assert M.batter_at(h, h, b) == 0.0 and M.batter_at(2.0, h, b) == 0.0
    # and in the built wall: the outer skin at z = 0 stands out by h tan(batter) from the face line
    d = {"wings": [_square_wing(walls={"thickness": 0.3, "plinth": {"height": h, "batter_deg": 12, "surface": "stone"},
                                       "cladding": {"surface": "timber"}})]}
    parts, rep, built = M.build(d)
    ys = [v[1] for p in parts.objs["plinth_a"]["polys"] for v in p["pts"] if abs(v[2]) < 1e-9]
    assert abs(min(ys) - (-h * math.tan(b))) < 1e-6


def test_embrasure_narrower_outside_by_twice_its_splay():
    d = {"wings": [_square_wing(x1=6.0)],
         "openings": [{"wing": "a", "face": "south", "at": 3.0, "kind": "embrasure", "sill": 1.0, "width": 0.5, "height": 1.0,
                       "splay_in_m": 0.4}]}
    built, _ = M.compile_wings(d)
    (o,) = M.resolve_openings(d, built)
    assert abs((o["iu1"] - o["iu0"]) - (o["u1"] - o["u0"]) - 2 * 0.4) < 1e-9
    assert abs((o["u1"] - o["u0"]) - 0.5) < 1e-9


def test_mono_roof_between_low_and_high():
    d = {"wings": [{"id": "b", "shape": {"poly": [[-13.0, -9.0], [-8.4, -9.0], [-8.4, 5.0], [-10.7, 9.0], [-13.0, 5.0]]},
                    "walls": {"thickness": 0.6},
                    "roof": {"kind": "mono", "high": {"y": -9.0, "height": 7.0}, "low": {"y": 5.0, "height": 4.2}}}]}
    for y in (-9.0, -4.0, 0.0, 5.0):
        h = M.mono_height_between(d, "b", (-10.0, y))
        assert 4.2 - 1e-9 <= h <= 7.0 + 1e-9
    assert abs(M.mono_height_between(d, "b", (-10.0, 9.0)) - 3.4) < 1e-9      # carried on over the point
    built, _ = M.compile_wings(_arc_drawing())
    rf = M.roof_height_fn(built["c"])
    for r in (9.0, 11.0, 14.5):
        h = rf((16.0 - r, 0.0))
        assert 3.2 - 1e-9 <= h <= 5.4 + 1e-9


def test_shared_edge_makes_no_doubled_wall():
    d = {"wings": [_square_wing("a", 0, 4, 0, 3), _square_wing("b", 4, 7, 0, 2)]}
    built, _ = M.compile_wings(d)
    west_b = [f for f in built["b"]["faces"] if f["name"] == "west"][0]
    east_a = [f for f in built["a"]["faces"] if f["name"] == "east"][0]
    assert east_a["spans"] == [(0.0, 3.0)]                   # the first wing keeps its wall
    assert west_b["spans"] == []                              # b's west face lies wholly on a's east face
    d2 = {"wings": [_square_wing("a", 0, 4, 0, 3), _square_wing("b", 4, 7, 1, 5)]}
    built, _ = M.compile_wings(d2)
    west_b = [f for f in built["b"]["faces"] if f["name"] == "west"][0]
    (span,) = west_b["spans"]                                  # only y 3..5 is b's own (runs south to north: u 0..2)
    assert abs(span[0] - 0.0) < 1e-6 and abs(span[1] - 2.0) < 1e-6


def test_link_wing_meets_the_segments_not_the_true_arc():
    d = _arc_drawing()
    d["wings"].append({"id": "h", "shape": {"link": {"from_x": -8.4, "y": [1.5, 6.5], "to": {"wing": "c", "face": "outer"}}},
                       "walls": {"kind": "glass", "thickness": 0.1}, "roof": {"kind": "glass", "height": 3.0}})
    built, _ = M.compile_wings(d)
    x_n, x_s = built["h"]["extra"]["x_n"], built["h"]["extra"]["x_s"]
    assert 1.5 < x_n < 1.7 and 2.9 < x_s < 3.2
    # every east face of the link lies on the curved wing's outer face: no wall of its own there
    for f in built["h"]["faces"]:
        if f["name"] == "east":
            assert f["spans"] == []


def test_fitted_box_leaves_out_what_export_says():
    d = {"wings": [_square_wing()],
         "towers": [{"centre": [2.0, 1.5], "radius": 0.8, "height": 4.0, "cap": "flat", "mast_m": 12.0}],
         "export": {"leave_out_of_box": ["mast"]}}
    _, rep, _ = M.build(d)
    assert rep["box"]["z"][1] < 5.0
    d["export"]["leave_out_of_box"] = []
    _, rep2, _ = M.build(d)
    assert abs(rep2["box"]["z"][1] - 12.0) < 1e-6


def test_report_doors_lie_on_their_faces():
    d = {"wings": [_square_wing(x1=6.0)],
         "openings": [{"wing": "a", "face": "south", "at": {"x": 2.0}, "kind": "door", "width": 1.0, "height": 2.1, "id": "front"},
                      {"wing": "a", "face": "east", "at": "middle", "kind": "door", "width": 0.9, "height": 2.1}]}
    parts, rep, built = M.build(d)
    assert len(rep["doors"]) == 2
    for door in rep["doors"]:
        f = M.find_face(built["a"], door["face"])
        assert M.dist_to_segment((door["x"], door["y"]), f["a"], f["b"]) < 1e-3
    front = [x for x in rep["doors"] if x["id"] == "front"][0]
    assert abs(front["x"] - 2.0) < 1e-3 and abs(front["y"] - 3.0) < 1e-3


def test_opening_that_does_not_fit_is_refused():
    d = {"wings": [_square_wing()],
         "openings": [{"wing": "a", "face": "east", "at": 0.1, "kind": "glazed", "width": 1.0, "height": 1.0}]}
    built, _ = M.compile_wings(d)
    try:
        M.resolve_openings(d, built)
    except ValueError:
        return
    raise AssertionError("an opening hanging off its face was accepted")


def test_every_opening_is_a_hole():
    """No wall polygon covers the middle of an opening: an opening is a hole, not a picture of one."""
    d = {"wings": [_square_wing(x1=6.0)],
         "openings": [{"wing": "a", "face": "south", "at": 3.0, "kind": "glazed", "sill": 1.0, "width": 1.0, "height": 1.0}]}
    parts, rep, _ = M.build(d)
    for name in ("walls_a", "plinth_a"):
        for p in parts.objs.get(name, {"polys": []})["polys"]:
            xs = [v[0] for v in p["pts"]]
            ys = [v[1] for v in p["pts"]]
            zs = [v[2] for v in p["pts"]]
            if max(ys) - min(ys) < 1e-6 and abs(ys[0] - 3.0) < 1e-6:          # on the outer skin of the south face
                assert not (min(xs) <= 3.0 <= max(xs) and min(zs) <= 1.5 <= max(zs)), p
    assert any(p["mat"] == "glass" for p in parts.objs["glass"]["polys"])


def test_the_drawing_in_the_game_folder_builds():
    """The first drawing made with the tool builds, inside its budget, with the materials it names."""
    hits = list((ROOT / "games").glob("*/houses/*.drawing.json"))
    for h in hits:
        d = M.load(h)
        parts, rep, _ = M.build(d)
        assert rep["triangles"] <= int(d.get("export", {}).get("triangle_budget", 70000))
        mats = {m for m in rep["materials"]}
        merged = {k for k, v in d.get("surfaces", {}).items() if v.get("same_as")}
        assert len(mats - merged) <= int(d.get("export", {}).get("materials_max", 8))


if __name__ == "__main__":
    ok = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            ok += 1
            print("pass", name)
    print(f"{ok} passed")
