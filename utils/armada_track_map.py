"""Трек бота → заказ Армады. Заявка может быть привязана к существующему заказу (armada_order_id),
поэтому bot-z-<zid> из старой карты не всегда правильный id. Сначала берём привязанный заказ."""
import logging
import os

from utils import armada_sync, bank_store, zayavka_store

KEY = 'armada_sync'


def _meta(zid):
    try:
        return zayavka_store.load(zid) or {}
    except Exception:
        return {}


def _linked(oid):
    oid = str(oid or '')
    if not oid.startswith('bot-z-'):
        return ''
    zid = oid[len('bot-z-'):]
    m = _meta(zid)
    linked = str(m.get('armada_order_id') or '')
    return linked if linked and linked != oid else ''


def _save(tid, oid):
    tid, oid = str(tid), str(oid)
    c = armada_sync.cfg()
    orders = dict(c.get('orders') or {})
    if orders.get(tid) == oid:
        return
    orders[tid] = oid
    bank_store.save(KEY, {**c, 'orders': orders})


def _scan(tid):
    best, best_score = '', None
    try:
        names = os.listdir(zayavka_store.BASE)
    except OSError:
        return ''
    for zid in names:
        m = _meta(zid)
        if str(m.get('track_id') or '') != str(tid):
            continue
        linked = str(m.get('armada_order_id') or '')
        oid = linked or ('bot-z-' + zid)
        score = (1 if linked else 0, str(zid))
        if best_score is None or score > best_score:
            best, best_score = oid, score
    return best


def mapped(tid):
    """ID заказа Армады по треку: карта → привязанный заказ заявки → новая заявка по track_id."""
    tid = str(tid)
    c = armada_sync.cfg()
    o = str((c.get('orders') or {}).get(tid) or '')
    linked = _linked(o)
    if linked:
        _save(tid, linked)
        return linked
    if o:
        return o
    found = _scan(tid)
    if found:
        _save(tid, found)
        return found
    if not o:
        logging.info('АРМАДА: не нашёл заказ по треку %s', tid)
    return ''
