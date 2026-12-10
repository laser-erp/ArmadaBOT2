"""Итог дня: строка под последним заказом дня, SUBTOTAL, дата в C, D/E/F/Z пустые; второй раз не ставится.
Запуск: python3 tests/test_day_total.py"""
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for name in ('gs.gs', 'gs.row_fill'):  # без Google: модули таблицы не нужны
    m = types.ModuleType(name); m._book = m._settings = m.car_consumption = None; sys.modules[name] = m
sys.modules['gs.row_fill'].safe = lambda fn, *a: fn(*a)
from gs import day_total as dt


def r(c='', d='', e='', g='', z=''):
    row = [''] * 26
    row[2], row[3], row[4], row[6], row[25] = c, d, e, g, z
    return row


class WS:
    id = 1876439163

    def __init__(self, rows):
        self.rows, self.batches = rows, []
        self.spreadsheet = types.SimpleNamespace(batch_update=lambda body: self.batches.append(body),
                                                 fetch_sheet_metadata=self.fetch_sheet_metadata)

    def get_all_values(self): return self.rows
    def fetch_sheet_metadata(self, params=None):
        return {'sheets': [{'properties': {'sheetId': self.id}, 'rowGroups': []}]}
    def insert_row(self, values, index, value_input_option): self.rows.insert(index - 1, values)


ws = WS([r('Дата'), r('НОЯБРЬ 2026'),
         r('23.11.2026', 'М277НО198', 'Наволоцкий Е.Н.', 'Индустриальный 63', '9'),
         r('24.11.2026', 'М277НО198', 'Наволоцкий Е.Н.', 'Смолячкова 4', '10'),
         r('24.11.2026', 'М277НО198', 'Наволоцкий Е.Н.', 'пр-т 9-го Января', '11')])
row = dt.add(ws, '24.11.2026')
assert row == 6, row
t = ws.rows[5]
assert t[2] == '24.11.2026' and t[6] == 'Итог дня: 2 заказа' and t[3] == t[4] == t[5] == t[25] == '', t
assert t[8] == '=SUBTOTAL(9;I4:I5)' and t[23] == '=SUBTOTAL(9;X4:X5)', t
reqs = ws.batches[0]['requests']
assert reqs[0]['copyPaste']['destination']['startRowIndex'] == 5           # оформление — строки 6
assert dt.add(ws, '24.11.2026') is None and len(ws.rows) == 6              # второй раз не ставится
assert dt.add(ws, '25.11.2026') is None                                    # заказов нет — ничего
ws2 = WS([r('Дата'), r('16.11.2026', 'М277НО198', 'Н', 'Парнас', '1'), r('16.11.2026', 'М277НО198', 'Н', 'Бугры', '2')])
ws2.rows[1][5] = 'Тестовый заказ'
assert dt.add(ws2, '16.11.2026') == 4 and ws2.rows[3][6] == 'Итог дня: 1 заказ' and ws2.rows[3][8] == '=SUBTOTAL(9;I3:I3)'
assert dt._orders_word(1) == 'заказ' and dt._orders_word(5) == 'заказов' and dt._orders_word(22) == 'заказа'
# З/П по таблице итог дня не считает заказом (водителя в E нет)
from gs.salary_sheet import sums  # noqa: E402
ws.rows[3][8] = ws.rows[4][8] = '1800'
ws.rows[5][8] = '3600'  # значение формулы итога дня
assert sums(ws.rows, __import__('datetime').date(2026, 11, 24), __import__('datetime').date(2026, 11, 24)) == \
    {'Наволоцкий Е.Н.': {'total': 3600, 'paid': 2, 'no_pay': 0}}
print('OK')
