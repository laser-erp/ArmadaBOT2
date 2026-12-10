"""Заправка → ЕТО: заказ №11 при итогах месяца «11» выше в столбце Z (24.11: «Не нашёл сегодняшнее ЕТО»).
Запуск: python3 tests/test_eto_fuel.py"""
import datetime
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TODAY = datetime.datetime.now().strftime('%d.%m.%Y')


class Cell:
    def __init__(self, row, value=None): self.row, self.value = row, value


class WS:
    def __init__(self, rows): self.rows = rows  # {row: {col: value}}
    def _match(self, v, col): return [Cell(r) for r in sorted(self.rows) if self.rows[r].get(col) == v]
    def find(self, v, in_column): m = self._match(v, in_column); return m[0] if m else None
    def findall(self, v, in_column): return self._match(v, in_column)
    def cell(self, r, c): return Cell(r, self.rows.get(r, {}).get(c))
    def update(self, a1, v): self.rows.setdefault(int(a1[1:]), {})[11] = v


ORDERS = WS({652: {26: '11'}, 796: {4: 'М277НО198', 26: '10'}, 797: {4: 'М277НО198', 26: '11'}})
ETO = WS({800: {2: '23.11.2026', 3: 'М277НО198'}, 801: {2: TODAY, 3: 'М277НО198', 11: '10'}})
book = types.SimpleNamespace(sheet1=ORDERS, worksheet=lambda name: ETO)
gs = types.ModuleType('gs.gs'); gs._book = lambda: book
gs.find_id = lambda i: ORDERS.findall(str(i), 26)[-1].row
sys.modules['gs.gs'] = gs
sys.modules['config'] = types.ModuleType('config')
from utils import bank_store  # 8.12: метки повторов не пишем в настоящую папку files/bank
bank_store.load = lambda n: {}
bank_store.save = lambda n, d: None
from gs.eto_fuel import add_refuel_liters

ok, car = add_refuel_liters(11, 50)
assert ok and car == 'М277НО198' and ETO.rows[801][11] == 60, (ok, car, ETO.rows[801])
assert add_refuel_liters(99, 5) == (False, None)
print('OK')
