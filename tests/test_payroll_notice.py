"""28.12: уведомление о ЗП из Армады — один раз на заказ/сумму, текст и состояние.
Запуск: PYTHONPATH=/tmp/pylibs:. python3 tests/test_payroll_notice.py"""
import os
import sys
import tempfile
import time
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[111], employees=0, token='', GS_table='', GS_macros='', TOCHKA_JWT='x')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_store  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
from utils import armada_payroll_pull as P, payroll_notice as N  # noqa: E402
from utils import service  # noqa: E402

SENT = []
service.notify = lambda users, text, keyboard=None, skip=(): SENT.append((users, text))


def set_order(counted=True, amount=3000, oid='ord-33'):
    P.order = lambda track_id, force=False: (
        {'orderId': oid, 'counted': counted, 'driverPay': amount, 'plannedPay': amount} if amount is not None else {})


def test_text():
    assert N.text(33, 3000) == '💰 Начислено ЗП: заказ №33 — 3 000 ₽'
    assert N.text(33, 3500, 3000) == '💰 ЗП за заказ №33 изменилась: 3 500 ₽ (было 3 000 ₽)'
    print('OK: текст')


def test_once():
    bank_store.save(N.KEY, {})
    SENT.clear()
    set_order()
    assert N.notify_once(33, force=True) == 'sent'
    assert SENT and 'Начислено ЗП: заказ №33 — 3 000 ₽' in SENT[-1][1]
    assert bank_store.load(N.KEY)['33']['amount'] == 3000
    assert N.notify_once(33, force=True) == 'same' and len(SENT) == 1
    set_order(amount=3500)
    assert N.notify_once(33, force=True) == 'changed'
    assert 'изменилась' in SENT[-1][1] and '3 500' in SENT[-1][1] and 'было 3 000' in SENT[-1][1]
    assert bank_store.load(N.KEY)['33']['amount'] == 3500
    assert N.notify_once(33, force=True) == 'same' and len(SENT) == 2
    print('OK: один раз на заказ/сумму')


def test_states():
    bank_store.save(N.KEY, {})
    SENT.clear()
    set_order(counted=False)
    assert N.notify_once(33, force=True) == 'not_ready'
    set_order(amount=0)
    assert N.notify_once(33, force=True) == 'no_pay'
    P.order = lambda track_id, force=False: {}
    assert N.notify_once(33, force=True) == 'not_ready'
    assert SENT == []
    print('OK: не начислили — молчим')


def test_start():
    bank_store.save(N.KEY, {})
    SENT.clear()
    set_order()
    N.start(33, attempts=1, delay=0)
    for _ in range(20):
        if SENT:
            break
        time.sleep(0.05)
    assert SENT and 'Начислено ЗП' in SENT[-1][1]
    print('OK: фон после закрытия')


if __name__ == '__main__':
    test_text(); test_once(); test_states(); test_start()
