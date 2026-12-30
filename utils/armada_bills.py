"""Счёт/аванс по заказу — по АРМАДЕ (Евгений 30.12, правило 35): счёт могли выставить через Армаду,
и тогда локальный docs.json бота пуст. Порядок проверки: счёт (GET /spaces/{sid}/invoices, наличие
tochkaBillId/Number) → аванс контрагента и оплата из аванса (GET /payments/advances, активные разнесения).
Армада недоступна/выключена → None: вызывающий берёт локальный docs.bill (как раньше)."""
import logging

from utils import armada_sync, armada_track_map


def _enabled():
    return bool(armada_sync.cfg().get('enabled'))


def _main(inv):
    return not (inv.get('invoiceKind') == 'supplement' or inv.get('parentInvoiceId')
                or inv.get('kind') == 'supplement')


def _invoices(sid):
    """{orderId: {'bill': inv|None, 'act': inv|None, 'any': inv|None}}; None — Армада недоступна."""
    try:
        data = armada_sync._call('GET', f'/spaces/{sid}/invoices') or {}
    except Exception as e:
        logging.info('АРМАДА: счета по space не прочитаны: %s', str(e)[:200])
        return None
    out = {}
    for inv in data.get('invoices') or []:
        if not inv or inv.get('deletedAt') or not _main(inv):
            continue
        oid = str(inv.get('orderId') or '')
        if not oid:
            continue
        cur = out.setdefault(oid, {'bill': None, 'act': None, 'any': None})
        cur['any'] = cur['any'] or inv
        if not cur['bill'] and (inv.get('tochkaBillId') or inv.get('tochkaBillNumber')):
            cur['bill'] = inv
        if not cur['act'] and (inv.get('tochkaActId') or inv.get('tochkaActNumber')):
            cur['act'] = inv
    return out


def _advances(sid):
    """({orderId: активный аванс, коп.}, [авансы]) ; (None, None) — Армада недоступна."""
    try:
        data = armada_sync._call('GET', f'/payments/advances?spaceId={sid}') or {}
    except Exception as e:
        logging.info('АРМАДА: авансы по заказам не прочитаны: %s', str(e)[:200])
        return None, None
    advs = [a for a in (data.get('advances') or []) if a]
    by_order = {}
    for adv in advs:
        for a in adv.get('allocations') or []:
            if a and not a.get('cancelledAt') and a.get('orderId'):
                oid = str(a['orderId'])
                by_order[oid] = by_order.get(oid, 0) + max(0, int(a.get('amountKop') or 0))
    return by_order, advs


def _norm(s):
    return ' '.join(str(s or '').lower().replace('«', '').replace('»', '').replace('"', '').replace("'", '').split())


def _client_advance(advs, client_id, client_name):
    """Сумма авансов контрагента в Армаде (по clientId, иначе по нормализованному имени)."""
    cid, cname = str(client_id or '').strip(), _norm(client_name)
    total = 0
    for adv in advs or []:
        if adv.get('cancelledAt'):
            continue
        aid, aname = str(adv.get('clientId') or '').strip(), _norm(adv.get('clientName'))
        if (cid and aid and cid == aid) or (cname and aname and cname == aname):
            total += max(0, int(adv.get('amountKop') or 0))
    return total


def states(track_ids, advance=False, clients=None):
    """{трек: {'bill','act','invoice','orderId','amountKop','advanceKop','paidFromAdvance','clientAdvanceKop'}}.
    advance=True — дополнительно читать /payments/advances (аванс контрагента и оплата заказа из аванса).
    None — Армада недоступна (вызывающий падает на локальный docs)."""
    tracks = [str(t) for t in dict.fromkeys(track_ids or []) if t]
    if not tracks or not _enabled():
        return None
    try:
        sid = armada_sync.space_id()
    except Exception as e:
        logging.info('АРМАДА: space не определён: %s', str(e)[:200])
        return None
    invs = _invoices(sid)
    if invs is None:
        return None
    by_order, advs = ({}, [])
    if advance:
        by_order, advs = _advances(sid)
        by_order, advs = by_order or {}, advs or []
    out = {}
    for t in tracks:
        try:
            oid = armada_track_map.mapped(t)
        except Exception as e:
            logging.info('АРМАДА: заказ по треку %s не найден: %s', t, str(e)[:200])
            oid = ''
        cur = invs.get(oid) or {}
        inv = cur.get('bill') or cur.get('any') or {}
        cl = (clients or {}).get(t) or {}
        cid = inv.get('customerId') or cl.get('clientId') or ''
        cname = inv.get('customerName') or cl.get('name') or ''
        amount_kop = int(round(float(inv.get('amount') or 0) * 100))
        alloc = int(by_order.get(oid) or 0) if advance else 0
        out[t] = {
            'bill': cur.get('bill'), 'act': cur.get('act'), 'invoice': cur.get('any'),
            'orderId': oid, 'amountKop': amount_kop, 'advanceKop': alloc,
            'paidFromAdvance': bool(advance and alloc and (amount_kop <= 0 or alloc >= amount_kop)),
            'clientAdvanceKop': _client_advance(advs, cid, cname) if advance else 0,
        }
    return out


def for_track(track_id, advance=False, client=None):
    """Состояние одного заказа по Армаде; None — недоступна/не настроена."""
    if not track_id:
        return None
    cl = {str(track_id): client} if client else None
    return (states([track_id], advance=advance, clients=cl) or {}).get(str(track_id))


def bill(st):
    return (st or {}).get('bill')


def act(st):
    return (st or {}).get('act')


def paid_from_advance(st):
    """Счёт заказа оплачен из аванса заказчика (активное разнесение покрывает сумму)."""
    return bool(st and st.get('paidFromAdvance'))
