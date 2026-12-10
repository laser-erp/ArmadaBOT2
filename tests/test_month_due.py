"""До 5-го: аренда и наличные (utils/rent, utils/month_due). Запуск: python tests/test_month_due.py"""
import datetime
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STORE = {}
sys.modules['utils.bank_store'] = types.SimpleNamespace(load=lambda k: STORE.get(k), save=STORE.__setitem__)
import utils  # noqa: E402
utils.bank_store = sys.modules['utils.bank_store']
from utils import rent, month_due  # noqa: E402

D = datetime.date(2026, 12, 2)
assert len(rent.months_due(D)) == 11 and rent.months_due(D)[-1] == (2026, 11)
bank = [['01.12.2026', 'ИП Нечаев', '1', '7000', 'Платёж'], ['03.12.2026', 'Стукалова Анна Николаевна', '', '5 000,00', 'аренда']]
st = rent.state(bank, D)
assert st['accrued'] == 55000 and st['paid'] == 5000 and st['debt'] == 50000, st
rent.add_offset('03.12.2026', 7500, 'Ракета — оплата на карту Стукаловой')
assert rent.state(bank, D)['debt'] == 42500
main = [['', '', '17.11.2026', 'М277НО198', 'Наволоцкий', 'Мидиал', '', '', '', '', '', '', '', '', '', '', '20 000,00'],
        ['', '', '17.11.2026', '', '', '', 'Итог дня', '', '', '', '', '', '', '', '', '', '20 000,00'],
        ['', '', '18.11.2026', 'М277НО198', 'Наволоцкий', 'Евгений Ф', '', '', '', '', '', '', '', '', '', '', '3 500,00'],
        ['', '', '01.12.2026', 'М277НО198', 'Наволоцкий', 'Ракета', '', '', '', '', '', '', '', '', '', '', '7 500,00'],
        ['', '', '16.11.2026', 'М277НО198', 'Наволоцкий', 'Тестовый заказ', '', '', '', '', '', '', '', '', '', '', '9']]
total, items = month_due.cash_month(main, 2026, 11)
assert total == 23500 and len(items) == 2, (total, items)
t = month_due.text(main, bank, D)
assert t.startswith('📅 До 5 декабря:') and '42 500 ₽' in t and '23 500 ₽' in t and 'личный кабинет АУСН' in t, t
print('OK')
