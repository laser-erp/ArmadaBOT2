"""Признак «акт выставлен»: бот создаёт акт в Точке → ставит docs.act.status='ready' в заказе Армады.
Акт Точки — закрывающий документ; долг в Армаде считается только по заказам с этим признаком.
API Точки не отдаёт список закрывающих документов — источник ID акта: bank_store docs['act']."""
import datetime
import logging

from utils import armada_sync


def _stamp():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')


def _orders_map():
    """sequentialNumber → заказ Армады (только id/номер)."""
    st = armada_sync._call('GET', f"/admin/super/spaces/{armada_sync.space_id()}/state") or {}
    p = st.get('payload') or st
    out = {}
    for o in (p.get('orders') or []):
        seq = str(o.get('sequentialNumber') if o.get('sequentialNumber') is not None else '')
        if seq:
            out[seq] = o
    return out


def mark_tracks(track_ids, orders=None):
    """Отметить акт выставленным у заказов с этими номерами. Ошибки не ломают выставление акта."""
    ids = sorted({str(x) for x in (track_ids or []) if str(x or '').strip()})
    if not ids:
        return {'marked': [], 'skipped': []}
    marked, skipped = [], []
    try:
        om = orders if orders is not None else _orders_map()
    except Exception:
        logging.exception('акт Точки: не получил заказы Армады')
        return {'marked': [], 'skipped': ids}
    for tid in ids:
        o = om.get(tid)
        if not o or not o.get('id'):
            skipped.append(tid)
            continue
        try:
            cur = armada_sync._get_order(o['id']) or {}
            docs = dict(cur.get('docs') or {})
            act = dict(docs.get('act') or {})
            if act.get('status') == 'ready':
                skipped.append(tid)
                continue
            act['status'] = 'ready'
            act['updatedAt'] = _stamp()
            docs['act'] = act
            cur['docs'] = docs
            armada_sync._call('PATCH', f"/admin/orders/{o['id']}", {'order': cur})
            marked.append(tid)
        except Exception:
            logging.exception('акт Точки: не отметил заказ %s', tid)
            skipped.append(tid)
    return {'marked': marked, 'skipped': skipped}


def sync_existing():
    """Разовая сверка: все сохранённые в боте акты Точки → ready в Армаде."""
    from utils import bank_store
    docs = bank_store.load('docs') or {}
    tracks = []
    for rec in docs.values():
        if rec and rec.get('act') and rec.get('track_id') is not None:
            tracks.append(rec.get('track_id'))
    return mark_tracks(tracks)
