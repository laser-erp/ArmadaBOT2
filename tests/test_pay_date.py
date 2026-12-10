"""2.12: дата оплаты из ответа заказчика. Запуск: python tests/test_pay_date.py"""
import datetime
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils.pay_date import parse  # noqa: E402
T = datetime.date(2026, 12, 2)  # среда
D = datetime.date
cases = {'Оплатим 05.12': (D(2026, 12, 5), 'exact'), 'оплата 5 декабря': (D(2026, 12, 5), 'exact'),
         'Завтра оплатим': (D(2026, 12, 3), 'exact'), 'в пятницу': (D(2026, 12, 4), 'exact'),
         'через 3 рабочих дня': (D(2026, 12, 7), 'exact'), 'в течение 2 дней': (D(2026, 12, 4), 'exact'),
         'на следующей неделе': (D(2026, 12, 11), 'approx'), 'до конца месяца': (D(2026, 12, 31), 'approx'),
         'в начале января': (D(2027, 1, 5), 'approx'), 'Передали в бухгалтерию': (None, None),
         'оплатим 03.01.2027': (D(2027, 1, 3), 'exact')}
for text, want in cases.items():
    assert parse(text, T) == want, (text, parse(text, T), want)
print('OK')
from utils.pay_date import parse_many  # noqa: E402
IT = [{'key': '807', 'bill': '78', 'amount': '7000'}, {'key': '803', 'bill': '', 'amount': '6000'}]
assert parse_many('Оплатим 05.12', IT, T) == ({'807': (D(2026, 12, 5), 'exact'), '803': (D(2026, 12, 5), 'exact')}, [])
assert parse_many('№78 — 05.12\n6 000 — 10.12', IT, T) == ({'807': (D(2026, 12, 5), 'exact'), '803': (D(2026, 12, 10), 'exact')}, [])
assert parse_many('№78 — 05.12, второй — 10.12', IT, T)[0]['807'] == (D(2026, 12, 5), 'exact')
assert parse_many('Добрый день, оплатим в пятницу\n\nСр, 2 дек. 2026 г. в 11:17, Армада <info@armada.sx> пишет:\n> до 02.12', IT, T) == \
    ({'807': (D(2026, 12, 4), 'exact'), '803': (D(2026, 12, 4), 'exact')}, [])
assert parse_many('Передали в бухгалтерию', IT, T) == ({}, ['807', '803'])
assert parse_many('одну оплатим 05.12, другую 10.12', IT, T) == ({}, ['807', '803'])
print('OK many')
IN = [{'key': '807', 'n': 1, 'bill': '78', 'amount': '7000'}, {'key': '803', 'n': 2, 'bill': '', 'amount': '6000'}]
assert parse_many('1 - 10.12 2 - 15.12', IN, T) == ({'807': (D(2026, 12, 10), 'exact'), '803': (D(2026, 12, 15), 'exact')}, [])
assert parse_many('1 — 10.12, 2 — 15.12', IN, T) == ({'807': (D(2026, 12, 10), 'exact'), '803': (D(2026, 12, 15), 'exact')}, [])
assert parse_many('1) 10.12\n2) 15 декабря', IN, T) == ({'807': (D(2026, 12, 10), 'exact'), '803': (D(2026, 12, 15), 'exact')}, [])
assert parse_many('10.12', IN, T) == ({'807': (D(2026, 12, 10), 'exact'), '803': (D(2026, 12, 10), 'exact')}, [])
print('OK numbers')
