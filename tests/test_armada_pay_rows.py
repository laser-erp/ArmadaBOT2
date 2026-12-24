"""24.12: строки платёжного календаря АРМАДЫ → тот же формат, что ждали pay_view/pay_ask/pay_remind. Без сети.
Запуск: python tests/test_armada_pay_rows.py"""
import datetime
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from utils import bank_store  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
bank_store.save('armada_sync', {'enabled': True, 'url': 'http://x', 'login': '1', 'pin': 'p', 'spaceId': 'sp1'})
from utils import armada_sync as S, armada_pay_rows as A, armada_pay_write as W, pay_ask, pay_view  # noqa: E402
from utils.cash_word import is_cash  # noqa: E402

CALLS = []
RAW = [
    {'externalKey': 'bot:bill:101', 'externalInvoiceNo': '101', 'customerName': 'ООО «Ромашка»', 'amountKop': 1000000,
     'remainingKop': 1000000, 'dueDate': '2026-12-24', 'statusLabel': 'Просрочено', 'paymentState': 'unpaid',
     'isOpen': True, 'docsSentAt': '2026-12-18', 'docsReceivedAt': '2026-12-20', 'termDays': 5, 'legacy': {'trackId': '31'}},
    {'externalKey': 'bot:bill:102', 'externalInvoiceNo': '102', 'customerName': 'ООО «Ромашка»', 'amountKop': 500000,
     'remainingKop': 500000, 'dueDate': '2026-12-25', 'statusLabel': 'Должно поступить', 'paymentState': 'unpaid',
     'isOpen': True, 'docsReceivedAt': '2026-12-21'},
    {'externalKey': 'bot:bill:103', 'externalInvoiceNo': '103', 'customerName': 'Геотех', 'amountKop': 1500000,
     'remainingKop': 1500000, 'dueDate': '', 'statusLabel': 'Ожидает документы', 'paymentState': 'unpaid',
     'isOpen': True, 'docsSentAt': '2026-12-22'},
    {'externalKey': 'bot:bill:100', 'externalInvoiceNo': '100', 'customerName': 'Оплаченный', 'amountKop': 200000,
     'remainingKop': 0, 'dueDate': '2026-12-20', 'statusLabel': 'Оплачено', 'paymentState': 'paid',
     'isOpen': False, 'paidAt': '2026-12-19'},
    {'externalKey': 'bot:bill:105', 'externalInvoiceNo': '105', 'customerName': 'Частичный', 'amountKop': 1000000,
     'remainingKop': 600000, 'dueDate': '2026-12-28', 'statusLabel': 'Частично оплачен', 'paymentState': 'partial',
     'isOpen': True, 'docsReceivedAt': '2026-12-20'},
    {'externalKey': 'armada:order:bot-z-1:main', 'externalInvoiceNo': '', 'customerName': 'Наличный',
     'amountKop': 300000, 'remainingKop': 300000, 'statusLabel': 'Наличные', 'paymentState': 'unpaid',
     'isOpen': False, 'isCash': True, 'termKind': 'cash'},
    {'externalKey': 'bot:bill:106', 'externalInvoiceNo': '106', 'customerName': 'Обещал', 'amountKop': 700000,
     'remainingKop': 700000, 'dueDate': '2026-12-30', 'promisedDate': '2026-12-26', 'statusLabel': 'Срок идёт',
     'paymentState': 'unpaid', 'isOpen': True, 'docsReceivedAt': '2026-12-20'},
    {'externalKey': 'bot:bill:107', 'externalInvoiceNo': '107', 'customerName': 'Отменён', 'amountKop': 100000,
     'paymentState': 'unpaid', 'cancelledAt': '2026-12-20'},
    {'externalKey': 'bot:bill:108', 'externalInvoiceNo': '108', 'customerName': '', 'amountKop': 100000,
     'paymentState': 'unpaid'},
]


def fake(method, path, body=None, token=''):
    CALLS.append((method, path, body))
    if method == 'GET' and path.startswith('/payments/calendar/bot/state'):
        return {'rows': RAW}
    if method == 'POST' and path == '/payments/calendar/bot/payments':
        return {'idempotent': False}
    if method == 'POST' and path == '/payments/calendar/bot/upsert':
        return {'row': {}}
    raise AssertionError((method, path))


S._call = fake

TODAY = datetime.date(2026, 12, 25)
rows = A.rows()
assert len(rows) == 7 + 7, len(rows)  # без отменённой и строки без заказчика
assert all(len(r) >= 17 for r in rows)
one = rows[7]
assert one[2] == 'ООО «Ромашка»' and one[3] == '10 000 ₽' and one[4].startswith('Счёт №101;'), one[:6]
assert one[5] == '18.12.2026' and one[6] == '20.12.2026' and one[7] == '24.12.2026' and one[8] == '', one[:12]
assert one[9] == 'Просрочено' and one[10] == 5 and one[11] == A.key_of(RAW[0]) and len(one[11]) <= 6, one
assert A.track_ids([one[11]], rows) == '31'
assert rows[11][3] == '6 000 ₽' and rows[11][8] == '', rows[11][:9]  # частичная оплата: остаток, не «оплачено»
assert not str(rows[8][8]).strip() and rows[11][2] == 'Частичный'
paid = next(r for r in rows[7:] if r[2] == 'Оплаченный')
assert paid[8] == '19.12.2026'
cash = next(r for r in rows[7:] if r[2] == 'Наличный')
assert 'Наличные' in cash[4] and is_cash(cash[4])
assert A.key_of(RAW[0]) != A.key_of(RAW[1]) and A.key_of(RAW[0]) == A.key_of(dict(RAW[0]))

got = pay_view.items(rows, TODAY)
assert [(g, n, a) for g, d, n, a, note in got] == [
    ('late', 'ООО «Ромашка»', 10000.0), ('today', 'ООО «Ромашка»', 5000.0),
    ('docs', 'Геотех', 15000.0), ('wait', 'Частичный', 6000.0), ('wait', 'Обещал', 7000.0)], got
assert pay_view.text(rows, TODAY).startswith('💳 Ждём оплату: 43 000 ₽')
assert pay_ask.control(rows[13]) == datetime.date(2026, 12, 26)  # обещанная дата главнее срока
assert pay_ask.open_row(rows[7]) and not pay_ask.open_row(rows[10])  # ключ строки — не только цифры

# оплата: пишем в АРМАДУ, повтор не задваивает
CALLS.clear()
res = W.mark_paid(A.key_of(RAW[0]), paid_at='2026-12-25', comment='тест')
assert res['ok'] and not res.get('idempotent') and res['amountKop'] == 1000000, res
pay = next(b for m, p, b in CALLS if p == '/payments/calendar/bot/payments')
assert pay['externalKey'] == 'bot:bill:101' and pay['externalId'] == 'bill:101:2026-12-25:1000000', pay
assert pay['amountKop'] == 1000000 and pay['paidAt'] == '2026-12-25' and pay['comment'] == 'тест'
RAW[0]['payments'] = [{'amountKop': 1000000, 'paidAt': '2026-12-25'}]
CALLS.clear()
assert W.mark_paid(A.key_of(RAW[0]), paid_at='2026-12-25').get('idempotent') and CALLS and \
    not any(p == '/payments/calendar/bot/payments' for _, p, _ in CALLS), CALLS

# обещанная дата → promisedDate в АРМАДЕ
CALLS.clear()
assert W.set_promised([A.key_of(RAW[1])], datetime.date(2026, 12, 27)) == [A.key_of(RAW[1])]
up = next(b for m, p, b in CALLS if p == '/payments/calendar/bot/upsert')
assert up['externalKey'] == 'bot:bill:102' and up['promisedDate'] == '2026-12-27', up
print('test_armada_pay_rows OK')
