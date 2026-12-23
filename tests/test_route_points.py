from utils.route_points import build_points, next_point, is_last_point


def test_roundtrip_two_loads_two_unloads():
    pts = build_points({"loadPoints": [{"address": "A"}, {"address": "B"}],
                        "unloadPoints": [{"address": "C"}, {"address": "D"}]})
    assert [p["kind"] for p in pts] == ["load", "unload", "load", "unload"]
    assert [p["address"] for p in pts] == ["A", "C", "B", "D"]
    assert is_last_point(pts, 3) and not is_last_point(pts, 2)
    assert next_point(pts, 2) == {"kind": "load", "address": "B"}


def test_single_load_unload_fallback():
    pts = build_points({"load": "A", "unload": "C"})
    assert pts == [{"kind": "load", "address": "A"}, {"kind": "unload", "address": "C"}]
    assert next_point(pts, 2) is None
