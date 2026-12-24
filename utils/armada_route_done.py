"""Отметка пройденной точки кругорейса в заказе Армады.

Карточка в /a показывает «Сейчас: точка N из M» по routePoints (doneAt/status=done).
Бот ведёт точки у себя — при переходе точки отмечаем её и в заказе Армады (24.12)."""
import logging


def mark(track_id, index, at=''):
    try:
        from utils import armada_sync, armada_track_map
        oid = armada_track_map.mapped(track_id)
        if not oid:
            return False
        order = armada_sync._get_order(oid) or {}
        pts = order.get('routePoints') or []
        if not isinstance(pts, list) or not (0 <= int(index) < len(pts)):
            return False
        p = pts[int(index)]
        if not isinstance(p, dict) or p.get('doneAt') or p.get('status') == 'done':
            return False
        # Только факт — время прохождения точки. Статус (пройдена/сейчас/дальше) считает Армада.
        p['doneAt'] = at or p.get('doneAt') or ''
        if not p['doneAt']:
            return False
        armada_sync._patch(oid, order)
        return True
    except Exception:
        logging.exception('АРМАДА: отметка точки %s (заказ бота %s)', index, track_id)
        return False
