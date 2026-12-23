"""Кругорейс (23.12.2026): точки маршрута заказа для водителя в боте.

Точки берём из заявки (meta.fields: points | loadPoints/unloadPoints) по номеру заказа.
Пока — чтение и счётчик текущей точки; шаги водителя по точкам подключаются в unload_facts/guard.
"""
from utils.route_points import build_points


def _meta_for_track(track_id):
    try:
        from utils import zayavka_queue as zq
        zid, meta = zq.for_track(track_id)
        return meta or None
    except Exception:
        return None


def track_points(track_id):
    """Упорядоченные точки рейса [{'kind': 'load'|'unload', 'address': str}, …]."""
    meta = _meta_for_track(track_id)
    if not meta:
        return []
    return build_points(meta.get("fields") or {})


def point_kind_label(point):
    return "выгрузка" if (point or {}).get("kind") == "unload" else "загрузка"
