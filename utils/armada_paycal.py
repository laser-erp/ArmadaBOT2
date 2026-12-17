"""Оплаты/документы бота → платёжный календарь АРМАДЫ (этап 2).

Пишем в фоне после изменения docs.json/листа: оплата — в /bot/payments, даты документов — в /bot/upsert.
Ошибки АРМАДЫ не ломают бота, повтор не задваивает: оплаты идемпотентны по externalId, даты — по externalKey.
"""
import datetime
import logging
import threading
from urllib.parse import quote

from utils import bank_store

_LOCK = threading.Lock()


def _api():
    from utils import armada_sync
    return armada_sync


def _space():
    return _api().space_id()


def _state_rows(space):
    d = _api()._call('GET', f'/payments/calendar/bot/state?spaceId={quote(str(space))}')
    return (d or {}).get('rows') or []


def _find_row(rows, external_key, bill):
    for r in rows:
        if not r:
            continue
        if str(r.get('externalKey') or '') == external_key:
            return r
        if bill and str(r.get('externalInvoiceNo') or '') == str(bill):
            return r
    return None


def _has_payment(row, amount_kop, paid_at):
    for p in list((row or {}).get('payments') or []) + list((row or {}).get('legacyPayments') or []):
        if int(round(float(p.get('amountKop') or 0))) == int(amount_kop) and str(p.get('paidAt') or '')[:10] == str(paid_at)[:10]:
            return True
    return False


def _row_payload(space, key, bill, doc):
    inv_id = str(doc.get('bill') or '')
    return {
        'spaceId': space,
        'externalKey': key,
        'billNo': str(bill),
        'externalInvoice': {
            'no': str(bill),
            'id': inv_id,
            'date': doc.get('doc_date') or (str(doc.get('load_date') or '')),
        },
        'customerName': str(doc.get('name') or ''),
        'amountKop': int(round(float(doc.get('amount') or 0) * 100)),
        'docsSentAt': str(doc.get('docs_sent') or '')[:10],
        'docsReceivedAt': str(doc.get('docs_got') or '')[:10],
        'trackNo': str(doc.get('track') or ''),
    }


def _sync_doc(key, what=None, value=None):
    doc = (bank_store.load('docs') or {}).get(str(key), {})
    bill = str(doc.get('bill_no') or '').strip()
    if not bill:
        return {'ok': False, 'why': 'no_bill'}
    external_key = f'bot:bill:{bill}'
    space = _space()
    rows = _state_rows(space)
    row = _find_row(rows, external_key, bill)
    # даты документов/трек — всегда upsert (если строки ещё нет, она создастся)
    upsert = None
    if what in (None, 'sent', 'got', 'track') or (what == 'paid' and not row):
        payload = _row_payload(space, external_key, bill, doc)
        upsert = _api()._call('POST', '/payments/calendar/bot/upsert', payload)
        if upsert and isinstance(upsert, dict) and upsert.get('row'):
            row = upsert.get('row')
    if what in (None, 'paid') and str(doc.get('status') or '') == 'paid':
        paid_at = str(doc.get('paid_at') or doc.get('paid') or value or '')[:10]
        amount_kop = int(round(float(doc.get('amount') or 0) * 100))
        if paid_at and amount_kop > 0:
            row = row or _find_row(_state_rows(space), external_key, bill)
            if row and _has_payment(row, amount_kop, paid_at):
                return {'ok': True, 'idempotent': True, 'bill': bill}
            _api()._call('POST', '/payments/calendar/bot/payments', {
                'spaceId': space,
                'externalKey': external_key,
                'externalId': f'bill:{bill}:{paid_at}:{amount_kop}',
                'amountKop': amount_kop,
                'paidAt': paid_at,
                'comment': f'Оплата по счёту №{bill} (по данным бота)',
            })
    return {'ok': True, 'bill': bill}


def push(key, what=None, value=None):
    """Вызывать после изменения docs/календаря; в фоне."""
    def run():
        try:
            with _LOCK:
                _sync_doc(key, what, value)
        except Exception:
            logging.exception('АРМАДА: платёжный календарь, счёт %s (%s)', key, what)
    threading.Thread(target=run, daemon=True).start()


def push_all_bg():
    """Досылка текущих оплат/документов из docs.json (старт/обновление бота)."""
    def run():
        try:
            docs = bank_store.load('docs') or {}
            for key in list(docs.keys()):
                try:
                    with _LOCK:
                        _sync_doc(key, None)
                except Exception:
                    logging.exception('АРМАДА: досылка счёта %s', key)
        except Exception:
            logging.exception('АРМАДА: досылка платёжного календаря')
    if _api().cfg().get('enabled'):
        threading.Thread(target=run, daemon=True).start()
