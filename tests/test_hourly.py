"""7.12: почасовая ставка в заявке «1 200р. без НДС (4+2)» — 4 ч работы + 2 ч подачи. Запуск: python tests/test_hourly.py"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import hourly  # noqa: E402

h = hourly.parse('18. Стоимость перевозки 1(одного) а\\м\n1 200р. без НДС (4+2) по оригиналу счета, акта,')
assert h == {'rate': 1200, 'work': 4, 'feed': 2}, h
assert hourly.total(h) == 7200 and hourly.total(h, 8) == 12000 and hourly.total(h, 3) == 7200
assert hourly.parse('4+2 по 1200') == {'rate': 1200, 'work': 4, 'feed': 2}
assert hourly.parse('(4 + 1) по 1 500 р.') == {'rate': 1500, 'work': 4, 'feed': 1}
assert hourly.parse('Ставка 12 000 руб. без НДС, оплата 5-7 р/д') is None
assert hourly.parse('Сумма 15000 руб (2+1)') is None  # 15 000 — не ставка за час
assert hourly.label(h) == '4+2 ч × 1 200 ₽'
print('OK')
