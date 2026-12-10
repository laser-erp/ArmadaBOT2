"""2.12: один платёж за несколько рейсов — по номерам счетов в назначении, по сумме (один вариант),
иначе — вопрос админу. Без сети. Запуск: python tests/test_pay_split.py"""
import os
import sys
import tempfile
import types
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_store, pay_split  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
ROWS = [[''] * 10 for _ in range(7)] + [
    ['1', '24.11.2026', 'ООО «АТП-15 Логистика»', '6 000 ₽', 'По оригиналам', '', '', '', ''],
    ['2', '25.11.2026', 'ООО АТП-15 ЛОГИСТИКА', '7 000 ₽', 'Счёт №78; 1–2 б.д.', '', '', '', ''],
    ['1', '30.11.2026', 'ИП Мирончук', '9 000 ₽', 'Счёт №79', '', '', '', ''],
    ['1', '01.12.2026', 'ИП Мирончук Константин Олегович', '10 000 ₽', 'Счёт №80', '', '', '', ''],
    ['1', '02.12.2026', 'ИП Мирончук', '10 000 ₽', 'Счёт №81', '', '', '', '']]
PAID = []
from gs import pay_calendar as pc  # noqa: E402
pc._ws = lambda: types.SimpleNamespace(get_all_values=lambda: ROWS)
pc.put = lambda row, what, val: PAID.append((row, val))
T = lambda i, amt, name, purpose='': {'id': i, 'amount': amt, 'date': '2026-12-03T10:00', 'name': name, 'inn': '', 'purpose': purpose}  # noqa: E731
out = pay_split.run([T('a', '13000.00', 'ООО "АТП-15 ЛОГИСТИКА"')], set())
assert sorted(PAID) == [(8, '2026-12-03'), (9, '2026-12-03')] and 'одним платежом' in out[0], (PAID, out)
PAID.clear()
out = pay_split.run([T('b', '19000.00', 'ИП Мирончук Константин Олегович', 'Оплата по сч. №79, 80')], set())
assert sorted(PAID) == [(10, '2026-12-03'), (11, '2026-12-03')], PAID  # по номерам счетов, хотя 9+10 и 10+... есть варианты
PAID.clear()
out = pay_split.run([T('c', '19000.00', 'ИП Мирончук', 'Оплата за перевозки')], set())
assert PAID == [] and out == [] and not bank_store.load('pay_pick')['c']['sent'], bank_store.load('pay_pick')  # 2 варианта
assert pay_split.run([T('c', '19000.00', 'ИП Мирончук')], set()) == []  # второй раз не спрашиваем
print('OK')
