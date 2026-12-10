"""Ставка и цена литра пишутся в таблицу числом (24.11: были текстом — SUBTOTAL их не видел).
Запуск: python3 tests/test_order_write.py"""
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sent = []
ws = types.SimpleNamespace(update=lambda a1, v: sent.append((a1, v)))
gs = types.ModuleType('gs.gs'); gs._book = lambda: types.SimpleNamespace(sheet1=ws); gs.find_id = lambda i: 795
sys.modules['gs.gs'] = gs
from gs.order_write import number, write_admin, write_oil_price, write_number

assert number('6000') == 6000 and number("'9000") == 9000 and number('6 000') == 6000 and number('62,5') == 62.5
assert number('7 000 руб.') == 7000 and number('₽ 1500') == 1500 and number('договорная') == 'договорная'
write_admin('10', {'customer': 'ООО «АТП-15 Логистика»', 'money': '6000', 'type': 'nnds'})
assert sent == [('F795', 'ООО «АТП-15 Логистика»'), ('P795', [[6000]])], sent
write_oil_price('62,5', '10')
assert sent[-1] == ('N795', [[62.5]])
write_number(10, 'Q', '3 500')
assert sent[-1] == ('Q795', [[3500]])
print('OK')
