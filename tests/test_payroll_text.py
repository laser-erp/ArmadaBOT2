"""28.12: строки ЗП в карточке заказа и блок «ЗП за период» — из Армады, без расчёта в боте.
Запуск: PYTHONPATH=/tmp/pylibs:. python3 tests/test_payroll_text.py"""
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
from utils import armada_payroll_pull as P, payroll_text as T  # noqa: E402
from utils import unload_text as UT, armada_order_pull as AOP  # noqa: E402

AOP.order = lambda track_id, force=False: {}


def test_order_line():
    P.order = lambda track_id, force=False: {'orderId': 'o', 'counted': True, 'driverPay': 3000, 'plannedPay': 3000}
    assert T.order_line(33) == '💰 ЗП водителя: 3 000 ₽ (из Армады)'
    P.order = lambda track_id, force=False: {'orderId': 'o', 'counted': False, 'driverPay': 0, 'plannedPay': 3000}
    assert T.order_line(33) == '💰 ЗП водителя: 3 000 ₽ (из Армады, после закрытия)'
    P.order = lambda track_id, force=False: {}
    assert T.order_line(33) == ''
    print('OK: строка карточки заказа')


def test_card_block():
    P.order = lambda track_id, force=False: {'orderId': 'o', 'counted': True, 'driverPay': 3000, 'plannedPay': 3000}
    blk = UT.admin_block(33)
    assert '🚚 Факт разгрузки:' in blk and '💰 ЗП водителя: 3 000 ₽ (из Армады)' in blk
    P.order = lambda track_id, force=False: {}
    assert 'ЗП водителя' not in UT.admin_block(33)
    print('OK: карточка заказа (order_card не меняли)')


def test_summary_lines():
    P.driver_by_name = lambda name, force=False: {'driverId': 'drv-1', 'name': name} if name else {}
    P.summary = lambda driver_id, period='', force=False: {
        'periodLabel': '16–31 декабря', 'accrued': 3000, 'paid': 1000, 'due': 2000,
    }
    txt = T.summary_lines('Наволоцкий Е.Н.')
    assert 'ЗП за 16–31 декабря (из Армады)' in txt
    assert 'Начислено: 3 000 ₽' in txt and 'Выплачено: 1 000 ₽' in txt and 'Остаток: 2 000 ₽' in txt
    assert T.summary_lines('') == ''
    P.driver_by_name = lambda name, force=False: {}
    assert T.summary_lines('Неизвестный') == ''
    print('OK: блок ЗП за период')


if __name__ == '__main__':
    test_order_line(); test_card_block(); test_summary_lines()
