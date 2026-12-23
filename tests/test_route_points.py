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


def test_points_for_meta_and_done_count():
    from utils.route_points import points_for_meta, done_count_from
    meta = {"fields": {"loadPoints": [{"address": "A"}, {"address": "B"}],
                       "unloadPoints": [{"address": "C"}, {"address": "D"}]}}
    assert len(points_for_meta(meta)) == 4
    assert done_count_from(meta, ["A", "C"]) == 2
    assert done_count_from(meta, ["A"]) == 1
    assert done_count_from(meta, []) == 0


def test_two_loads_one_unload():
    pts = build_points({"loadPoints": [{"address": "A"}, {"address": "B"}],
                        "unloadPoints": [{"address": "C"}]})
    assert [(p["kind"], p["address"]) for p in pts] == [("load", "A"), ("load", "B"), ("unload", "C")]


def test_one_load_two_unloads():
    pts = build_points({"loadPoints": [{"address": "A"}],
                        "unloadPoints": [{"address": "C"}, {"address": "D"}]})
    assert [(p["kind"], p["address"]) for p in pts] == [("load", "A"), ("unload", "C"), ("unload", "D")]


def test_explicit_points_order_from_manual_order():
    from utils.route_points import build_points
    f = {"points": [{"kind": "unloading", "address": "C"}, {"kind": "loading", "address": "A"},
                    {"kind": "unloading", "address": "D"}]}
    assert [(p["kind"], p["address"]) for p in build_points(f)] == [("unload", "C"), ("load", "A"), ("unload", "D")]


def test_inline_markers_mironchuk():
    from utils.zayavka_points import attach
    text = "г.Спб, проспект Большевиков, 64к8с3 (загрузка)\nг.Спб, Большевиков 52 к9 (выгрузка/ загрузка) -\nНовоселье, Институтская улица, 1к1 (выгрузка)"
    f = attach({}, text)
    assert [(p["kind"], p["address"].split(",")[0]) for p in f["points"]] == [
        ("loading", "г.Спб"), ("unloading", "г.Спб"), ("loading", "г.Спб"), ("unloading", "Новоселье")]
    from utils.route_points import build_points
    assert [p["kind"] for p in build_points(f)] == ["load", "unload", "load", "unload"]
