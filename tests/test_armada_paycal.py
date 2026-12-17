"""17.12: оплаты/документы бота → платёжный календарь АРМАДЫ. Без сети. Запуск: python tests/test_armada_paycal.py"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = __import__('types').ModuleType('config')
cfg.__dict__.update(admin=[1], GS_macros='', GS_table='')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: __import__('types').SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_store, armada_sync as A, armada_paycal as P  # noqa: E402

bank_store.BASE = tempfile.mkdtemp()
bank_store.save('armada_sync', {'enabled': True, 'url': 'http://x', 'login': '7802655283', 'pin': 'p', 'spaceId': 'sp1'})
DOC = {'bill_no': '91', 'name': "ООО 'Артдекор'", 'inn': '7814717600', 'amount': 10000.0, 'bill': 'a5883193',
       'doc_date': '2026-12-16', 'status': 'paid', 'paid': '2026-12-17', 'paid_at': '2026-12-17',
       'docs_sent': '2026-12-17', 'docs_got': '2026-12-17'}
bank_store.save('docs', {'k91': DOC})
ROWS = []
CALLS = []


def fake(method, path, body=None, token=''):
    CALLS.append((method, path, body))
    if method == 'GET' and path.startswith('/payments/calendar/bot/state'):
        return {'rows': ROWS}
    if method == 'POST' and path == '/payments/calendar/bot/upsert':
        return {'row': {'externalKey': body['externalKey'], 'payments': []}}
    if method == 'POST' and path == '/payments/calendar/bot/payments':
        return {'idempotent': False}
    raise AssertionError((method, path))


A._call = fake

# 1) строка найдена, оплаты нет → оплата + upsert дат (но статус paid: только payment; строку не создаём)
ROWS[:] = [{'externalKey': 'bot:bill:91', 'externalInvoiceNo': '91', 'amountKop': 1000000, 'payments': [], 'legacyPayments': []}]
CALLS.clear()
r = P._sync_doc('k91', 'paid')
assert r['ok'], r
assert any(p == '/payments/calendar/bot/payments' for _, p, _ in CALLS), CALLS
pay = next(b for m, p, b in CALLS if p == '/payments/calendar/bot/payments')
assert pay['amountKop'] == 1000000 and pay['paidAt'] == '2026-12-17' and pay['externalId'] == 'bill:91:2026-12-17:1000000', pay

# 2) повтор: такая оплата уже есть → не задваиваем
ROWS[:] = [{'externalKey': 'bot:bill:91', 'externalInvoiceNo': '91', 'amountKop': 1000000,
            'payments': [{'amountKop': 1000000, 'paidAt': '2026-12-17'}], 'legacyPayments': []}]
CALLS.clear()
r = P._sync_doc('k91', 'paid')
assert r['ok'] and r.get('idempotent'), r
assert not any(p == '/payments/calendar/bot/payments' for _, p, _ in CALLS), CALLS

# 3) даты документов → upsert
ROWS[:] = []
CALLS.clear()
r = P._sync_doc('k91', 'sent')
assert r['ok'], r
up = next(b for m, p, b in CALLS if p == '/payments/calendar/bot/upsert')
assert up['externalKey'] == 'bot:bill:91' and up['docsSentAt'] == '2026-12-17' and up['docsReceivedAt'] == '2026-12-17', up
assert up['amountKop'] == 1000000 and up['customerName'] == "ООО 'Артдекор'", up

print('test_armada_paycal OK')
