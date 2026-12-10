"""1.12: два заказа одного заказчика, оригиналы не отправлены — одним письмом; календарь — у обоих. Без сети.
Запуск: python tests/test_pochta_group.py"""
import os
import sys
import types
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
import gs.gs  # noqa: E402
import gs.sheets  # noqa: E402
from gs import pay_calendar  # noqa: E402
from utils import pochta_group as pg  # noqa: E402

head = [[''] * 13 for _ in range(pay_calendar.FIRST - 1)]
cal = head + [
    ['1', '01.12.2026', 'ООО «ГЕОТЕХНОЛОГИЯ СПБ»', '8 400 ₽', '5 б/д', '', '', '', '', '', '5', '815', ''],
    ['1', '03.12.2026', 'ООО Геотехнология СПб', '9 000 ₽', '5 б/д', '', '', '', '', '', '5', '820', ''],
    ['1', '28.11.2026', 'ООО Геотехнология СПб', '7 000 ₽', '5 б/д', '29.11.2026', '', '', '', '', '5', '810', ''],  # уже ушло
    ['2', '01.12.2026', 'ООО «Ракета»', '7 500 ₽', 'карта', '', '', '', '', '', '2', '816', '']]
PUT = []
pay_calendar._ws = lambda: types.SimpleNamespace(get_all_values=lambda: cal)
pay_calendar.put = lambda row, what, value: PUT.append((row, what, value))
pay_calendar._main_row = lambda t: ({'16': 815, '18': 820}[str(t)], 1)
z = [''] * 830
z[814], z[819], z[809], z[815] = '16', '18', '14', '17'
gs.gs._book = lambda: None
gs.sheets.main = lambda book: types.SimpleNamespace(col_values=lambda n: z)
assert pg.siblings('16', 'ООО «ГЕОТЕХНОЛОГИЯ СПБ»') == ['18']
assert pg.siblings('17', 'ООО «Ракета»') == []
rows = pg.mark(['16', '18'], '80204028171018')
first = pay_calendar.FIRST
assert rows == [first, first + 1] and (first + 1, 'track', '80204028171018') in PUT, (rows, PUT)
print('OK')
