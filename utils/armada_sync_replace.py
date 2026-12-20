"""Новая версия заявки заменяет старый черновик заказа АРМАДЫ, а не плодит дубль.

Совпадение: тот же файл (src_hash) или та же дата + заказчик + маршрут.
Заказ уже с водителем/машиной/закрыт — не трогаем.
"""
import os

from utils import zayavka_store
from utils.zayavka_resend import digest

_KEEP = ('id', 'createdAt', 'sequentialNumber')
_LOCKED = ('driverName', 'vehiclePlate', 'closedAt', 'cancelledAt', 'acceptedAt')


def _norm(s):
    return ' '.join(str(s or '').replace('ё', 'е').lower().split())


def _hash(meta):
    return meta.get('src_hash') or digest(meta.get('src'))


def _sig(meta):
    f = meta.get('fields') or {}
    return (_norm(f.get('date')), _norm(f.get('load')), _norm(f.get('unload')),
            _norm(f.get('inn') or f.get('customer')))


def candidates(zid, meta, limit=8):
    """[(score, прежний zid, id заказа)] — сначала тот же файл, потом тот же маршрут."""
    h, sig = _hash(meta), _sig(meta)
    out = []
    try:
        names = os.listdir(zayavka_store.BASE)
    except OSError:
        return []
    for name in names:
        if name == zid:
            continue
        m = zayavka_store.load(name)
        if not m or m.get('cancelled') or m.get('done') or m.get('replaced_by'):
            continue
        if h and _hash(m) == h:
            score = 0
        elif all(sig) and _sig(m) == sig:
            score = 1
        else:
            continue
        oid = str(m.get('armada_order_id') or '').strip() or ('bot-z-' + name)
        out.append((score, name, oid))
    out.sort(key=lambda x: x[1], reverse=True)
    out.sort(key=lambda x: x[0])
    return out[:limit]


def replaceable(order):
    if any(order.get(k) for k in _LOCKED):
        return False
    return order.get('startOdometer') in (None, '')


def merge(existing, incoming, oid):
    """Берем данные новой заявки, но сохраняем номер, дату создания и всё, чего в новой нет."""
    out = dict(existing)
    for k, v in (incoming or {}).items():
        if k in _KEEP:
            continue
        if v not in ('', None, [], {}):
            out[k] = v
    out['id'] = oid
    return out
