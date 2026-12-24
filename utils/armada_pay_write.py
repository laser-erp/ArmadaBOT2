"""Запись в платёжный календарь АРМАДЫ по ключам строк адаптера (armada_pay_rows):
обещанная дата оплаты (promisedDate) и отметка оплаты (идемпотентно). Ошибки — наверх, решает вызывающий."""
import datetime

from utils import armada_pay_rows as A


def _raw_by_key(key, raw=None):
    raw = A.raw_rows() if raw is None else raw
    for r in raw or []:
        if A.key_of(r) == str(key):
            return r
    return None


def set_promised(keys, d):
    """Обещанная дата оплаты (P) → promisedDate в АРМАДЕ по externalKey. Возвращает найденные ключи."""
    from utils.armada_paycal import _api as api_fn
    iso = d.isoformat() if isinstance(d, (datetime.date, datetime.datetime)) else str(d or '')[:10]
    if not iso:
        return []
    raw = A.raw_rows()
    found = []
    for key in A._keys(keys):
        r = _raw_by_key(key, raw)
        ext = str((r or {}).get('externalKey') or '')
        if not ext:
            continue
        api_fn()._call('POST', '/payments/calendar/bot/upsert', {
            'spaceId': A.space(), 'externalKey': ext, 'promisedDate': iso})
        found.append(key)
    return found


def _has_payment(r, amount_kop, paid):
    for p in list((r or {}).get('payments') or []) + list((r or {}).get('legacyPayments') or []):
        if int(round(float(p.get('amountKop') or 0))) == int(amount_kop) and str(p.get('paidAt') or '')[:10] == paid:
            return True
    return False


def _docs_paid(no, paid, how, invoice_id=''):
    from utils import bank_store
    if not invoice_id:
        return
    for key, d in (bank_store.load('docs') or {}).items():
        if d.get('status') == 'paid' or not d.get('bill'):
            continue
        if str(d.get('bill')) == invoice_id or (not d.get('bill') and str(d.get('bill_no') or '') == no):
            bank_store.save_doc(key, status='paid', paid=paid, paid_at=paid, paid_by=how or 'календарь')


def mark_paid(key, amount_kop=None, paid_at=None, comment='', external_id=None, how=None):
    """Оплата строки в АРМАДЕ (/payments/calendar/bot/payments), идемпотентно по сумме/дате и externalId."""
    from utils.armada_paycal import _api as api_fn
    raw = _raw_by_key(key)
    if not raw:
        return {'ok': False, 'why': 'not_found'}
    if raw.get('paymentState') == 'paid':
        return {'ok': True, 'idempotent': True, 'row': raw}
    remaining = int(raw.get('remainingKop') or 0)
    amount = int(amount_kop) if amount_kop is not None else (remaining or int(raw.get('amountKop') or 0))
    if remaining > 0:
        amount = min(amount, remaining)
    if amount <= 0:
        return {'ok': True, 'idempotent': True, 'row': raw}
    paid = str(paid_at or datetime.date.today().isoformat())[:10]
    if _has_payment(raw, amount, paid):
        return {'ok': True, 'idempotent': True, 'row': raw}
    no = str(raw.get('externalInvoiceNo') or '').strip()
    ext = str(raw.get('externalKey') or '')
    eid = external_id or (f'bill:{no}:{paid}:{amount}' if no else f'bot:{ext}:{paid}:{amount}')
    api_fn()._call('POST', '/payments/calendar/bot/payments', {
        'spaceId': A.space(), 'externalKey': ext, 'externalId': eid,
        'amountKop': amount, 'paidAt': paid,
        'comment': comment or (f'Оплата по счёту №{no} (бот)' if no else 'Оплата по платёжному календарю (бот)')})
    if no:
        _docs_paid(no, paid, how, str(raw.get('externalInvoiceId') or ''))
    return {'ok': True, 'idempotent': False, 'amountKop': amount, 'paidAt': paid}
