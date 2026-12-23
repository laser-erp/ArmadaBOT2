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


def armada_points(track_id):
    """Точки из заказа Армады (источник истины; логист мог переставить/отменить точки)."""
    try:
        from utils import armada_track_map, armada_sync
        oid = armada_track_map.mapped(track_id)
        if not oid:
            return []
        order = armada_sync._get_order(oid) or {}
        pts = []
        for p in (order.get("routePoints") or []):
            if not isinstance(p, dict):
                continue
            kind = "unload" if p.get("kind") in ("unloading", "unload") else "load"
            addr = str(p.get("address") or "").strip()
            if addr:
                pts.append({"kind": kind, "address": addr, "id": p.get("id")})
        return pts
    except Exception:
        return []


def track_points(track_id):
    """Упорядоченные точки рейса [{'kind': 'load'|'unload', 'address': str}, …].
    Сначала заказ Армады (логист мог поменять порядок), иначе — заявка бота."""
    pts = armada_points(track_id)
    if pts:
        return pts
    meta = _meta_for_track(track_id)
    if not meta:
        return []
    return build_points(meta.get("fields") or {})


def point_kind_label(point):
    return "выгрузка" if (point or {}).get("kind") == "unload" else "загрузка"
