"""Факт «Принял заказ»: заявка принята водителем (meta.accepted_at) → acceptedAt в заказ Армады (24.12).

Нужен для «Хронологии рейса» (вкладка «Время по статусам»): строка «Принял заказ». Оболочка (бот) передаёт только факт."""
import logging


def _iso(v):
    s = str(v or '').strip()
    if not s:
        return ''
    if len(s) == 16 and s[10] == ' ':
        s = s[:10] + 'T' + s[11:] + ':00'
    elif len(s) == 16 and s[10] == 'T':
        s += ':00'
    if len(s) == 19 and s[4] == '-':
        s += '+03:00'
    return s


def push(zid):
    try:
        from utils import armada_sync, zayavka_store
        m = zayavka_store.load(zid) or {}
        at = _iso(m.get('accepted_at'))
        if not at:
            return False
        oid = str(m.get('armada_order_id') or '').strip() or ('bot-z-' + zid)
        o = armada_sync._get_order(oid) or {}
        if not o or o.get('acceptedAt'):
            return False
        o['acceptedAt'] = at
        armada_sync._patch(oid, o)
        return True
    except Exception:
        logging.exception('АРМАДА: «Принял заказ» %s', zid)
        return False
