"""28.12: ЗП из Армады — API, кэш, ошибки, без сети.
Запуск: PYTHONPATH=/tmp/pylibs:. python3 tests/test_armada_payroll_pull.py"""
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[], employees=0, token='', GS_table='', GS_macros='', TOCHKA_JWT='x')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_store  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
from utils import armada_sync as A, armada_payroll_pull as P  # noqa: E402

TID, OID, SP = 33, 'bot-z-33', 'sp-1'
ORDER = {
    'orderId': OID, 'spaceId': SP, 'status': 'closed', 'counted': True,
    'driverId': 'drv-1', 'driverName': 'Наволоцкий Е.Н.', 'base': 10000, 'percent': 30,
    'bonus': 0, 'driverPay': 3000, 'plannedPay': 3000, 'closedAt': '2026-12-28T10:50:12.655Z',
    'cancelledAt': '', 'currency': 'RUB',
}
SUMMARY = {
    'spaceId': SP, 'driverId': 'drv-1', 'driverName': 'Наволоцкий Е.Н.', 'currency': 'RUB',
    'period': {'key': '2026-12-2', 'from': '2026-12-16', 'to': '2026-12-31', 'label': '16–31 декабря'},
    'accrued': 3000, 'paid': 1000, 'due': 2000, 'orders': 1, 'shifts': 0, 'hours': 0, 'km': 0,
    'ordersSum': 10000, 'parts': {'salary': 0, 'shift': 0, 'hour': 0, 'km': 0, 'percent': 3000, 'bonus': 0},
}
calls = []


def reset(enabled=True, order=None, summary=None, space=SP):
    P._order_cache.clear(); P._summary_cache.clear(); P._fail.clear()
    calls.clear()
    bank_store.save('armada_sync', {'enabled': enabled, 'orders': {str(TID): OID}, 'spaceId': space})
    A.space_id = lambda force=False: space

    def fake(method, path):
        calls.append(path)
        if path.startswith('/payroll/order/'):
            return order if order is not None else ORDER
        if path.startswith('/payroll/summary'):
            return summary if summary is not None else SUMMARY
        raise RuntimeError('неожиданный путь ' + path)
    A._call = fake


def test_order():
    reset()
    o = P.order(TID)
    assert o['orderId'] == OID and o['counted'] and o['driverPay'] == 3000
    assert calls == ['/payroll/order/' + OID], calls
    assert P.order(TID)['driverPay'] == 3000 and len(calls) == 1  # кэш
    assert P.normalize_order({}) == {} and P.normalize_order({'orderId': 'x'})['driverPay'] == 0
    print('OK: заказ, кэш, нормализация')


def test_summary():
    reset()
    s = P.summary('drv-1', period='2026-12-2')
    assert s['accrued'] == 3000 and s['paid'] == 1000 and s['due'] == 2000
    assert s['periodLabel'] == '16–31 декабря' and s['parts']['percent'] == 3000
    assert 'driverId=drv-1' in calls[0] and 'spaceId=sp-1' in calls[0] and 'period=2026-12-2' in calls[0]
    assert P.summary('drv-1', period='2026-12-2')['due'] == 2000 and len(calls) == 1
    assert P.normalize_summary({}) == {} and P.normalize_summary({'period': {}})['accrued'] == 0
    print('OK: период и нормализация')


def test_disabled_error():
    reset(enabled=False)
    assert P.order(TID) == {} and P.summary('drv-1') == {} and calls == []
    reset(enabled=True)

    def boom(method, path):
        calls.append(path)
        raise RuntimeError('нет связи')
    A._call = boom
    assert P.order(TID) == {} and P.summary('drv-1') == {}
    n = len(calls)
    assert P.order(TID) == {} and P.summary('drv-1') == {}
    assert len(calls) == n  # 30 с не дёргаем
    assert P.order(TID, force=True) == {} and len(calls) == n + 1
    print('OK: выключено/ошибка и пауза')


def test_driver_by_name():
    import utils
    fake = types.SimpleNamespace(find=lambda name, force=False: {'id': 'drv-1', 'name': 'Наволоцкий Е.Н.'})
    old = getattr(utils, 'armada_driver_pull', None)
    utils.armada_driver_pull = fake
    try:
        assert P.driver_by_name('Наволоцкий Е.Н.') == {'driverId': 'drv-1', 'name': 'Наволоцкий Е.Н.'}
        assert P.driver_by_name('') == {}
    finally:
        if old is None:
            delattr(utils, 'armada_driver_pull')
        else:
            utils.armada_driver_pull = old
    print('OK: водитель по ФИО')


if __name__ == '__main__':
    test_order(); test_summary(); test_disabled_error(); test_driver_by_name()
