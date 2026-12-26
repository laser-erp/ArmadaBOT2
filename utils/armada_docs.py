"""Счёт/акт Точки через АРМАДУ (Евгений 26.12: «бот не может через Армаду это делать?»).

Армада сама создаёт документы: POST /finance/tochka/bill {spaceId, invoiceId, kind} —
счёт датой заявки, акт датой окончания перевозки, сохраняет toсhkaBillId/ActId и даты.
Бот обеспечивает счёт АРМАДЫ по заказу: ищет его в /spaces/{id}/invoices, а если нет —
создаёт с номером бота (96). Ошибки/недоступность → None: bank_docs делает прежний прямой
вызов Точки (даты в нём — по тому же правилу)."""
import datetime
import logging
import uuid

from utils import armada_sync, doc_dates


def _main(inv):
    return not (inv.get('invoiceKind') == 'supplement' or inv.get('parentInvoiceId')
                or inv.get('kind') == 'supplement')


def _find_invoice(sid, order_id):
    data = armada_sync._call('GET', f'/spaces/{sid}/invoices') or {}
    for inv in data.get('invoices') or []:
        if inv and not inv.get('deletedAt') and _main(inv) and str(inv.get('orderId') or '') == str(order_id):
            return inv
    return None


def _new_invoice(sid, order, info, number, total):
    now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.') + '000Z'
    inv = {
        'id': str(uuid.uuid4()),
        'number': str(number or '').strip(),
        'orderId': order['id'],
        'orderSeq': order.get('sequentialNumber') if order.get('sequentialNumber') is not None
                    else info.get('track_id'),
        'customerId': order.get('customerId') or '',
        'customerName': order.get('customer') or info.get('customer') or '',
        'customerInn': order.get('customerInn') or info.get('inn') or '',
        'spaceId': sid,
        'carrierId': order.get('ownCompanyId') or order.get('carrierCompanyId') or '',
        'carrierName': order.get('ownCompanyName') or order.get('carrierCompanyName') or '',
        'amount': total,
        'currency': 'RUB',
        'pricePending': False,
        'route': order.get('route') or info.get('route') or '',
        'invoiceDate': doc_dates.bill_day(order, info),
        'createdAt': now,
        'source': 'bot',
    }
    return {k: v for k, v in inv.items() if v not in (None, '')} | {'id': inv['id'], 'number': inv['number']}


def _create_invoice(sid, order, info, number, total):
    inv = _new_invoice(sid, order, info, number, total)
    res = armada_sync._call('POST', f'/spaces/{sid}/invoices', {'invoice': inv}) or {}
    if res.get('invoice'):
        return res['invoice']
    inv['id'] = str(res.get('invoiceId') or inv['id'])
    return inv


def ensure_invoice(order, info, number, total):
    """Счёт АРМАДЫ по заказу; нет — создать с номером бота. None при ошибке/недоступности."""
    if not (order and order.get('id')):
        return None
    sid = armada_sync.space_id()
    inv = _find_invoice(sid, order['id'])
    if inv:
        # счёт ещё не выставлен в Точке: номер оставляем за ботом (его выбрал админ/подсказал бот)
        if (not inv.get('tochkaBillId') and not inv.get('tochkaActId') and str(number or '').strip()
                and str(inv.get('number') or '') != str(number).strip()):
            next_inv = {**inv, 'number': str(number).strip()}
            res = armada_sync._call('PATCH', f"/invoices/{inv['id']}", {'invoice': next_inv}) or {}
            inv = res.get('invoice') or next_inv
        return inv
    return _create_invoice(sid, order, info, number, total)


def issue(kind, info, order, number, total):
    """Создать счёт/акт в Точке через АРМАДУ. Возвращает её ответ или None (нужен fallback)."""
    if kind not in ('bill', 'act', 'both') or not armada_sync.cfg().get('enabled'):
        return None
    if not (order and order.get('id')):
        return None
    try:
        sid = armada_sync.space_id()
        inv = ensure_invoice(order, info, number, total)
        bill_id = str(inv.get('tochkaBillId') or '')
        act_id = str(inv.get('tochkaActId') or '')
        need_bill = kind in ('bill', 'both') and not bill_id
        need_act = kind in ('act', 'both') and not act_id
        final_kind = ('both' if need_bill and need_act else 'bill' if need_bill
                      else 'act' if need_act else '')
        res = {}
        if final_kind:
            res = armada_sync._call('POST', '/finance/tochka/bill',
                                    {'spaceId': sid, 'invoiceId': inv['id'], 'kind': final_kind}) or {}
            if res.get('invoiceFieldsSaved') is False:
                logging.warning('АРМАДА: документы по заказу %s созданы, но поля Точки не сохранились',
                                order.get('id'))
        return {
            'invoiceId': str(inv.get('id') or res.get('invoiceId') or ''),
            'invoice': inv,
            'number': str(res.get('number') or inv.get('number') or inv.get('orderSeq') or number or '').strip(),
            'billId': str(res.get('billId') or bill_id or ''),
            'actId': str(res.get('actId') or act_id or ''),
            'kind': final_kind or kind,
        }
    except Exception as e:
        logging.warning('АРМАДА: счёт/акт через Армаду не создан (заказ %s): %s',
                        (order or {}).get('id') or '', str(e)[:300])
        return None
