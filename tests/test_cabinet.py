"""Личный кабинет: тексты (utils/cabinet_text.py). Запуск: python tests/test_cabinet.py"""
import datetime
import os
import sys
from types import SimpleNamespace as T

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import cabinet_text as ct

tracks = [T(id=1, time='24.11.2026', status='active', track='Индустриальный пр. 44 - Смолячкова 4', salary=None),
          T(id=2, time='22.11.2026', status='payment', track='пр-т 9-го Января 15 - Сертолово', salary=3500),
          T(id=3, time='23.11.2026', status='unpay', track='Смолячкова 4 - Московский 65', salary=None),
          T(id=4, time='20.11.2024', status='payment', track='Старый ноябрь', salary=9999),
          T(id=5, time='15.10.2026', status='payment', track='Октябрь', salary=2000),
          T(id=6, time='', status='payment', track='без даты', salary=1)]
today = datetime.date(2026, 11, 24)
c = ct.cabinet('Наволоцкий Е.Н.', 29289, tracks, today, datetime.date(2026, 11, 25))
print(c)
assert '29 289 ₽' in c and '25.11' in c and 'Ноябрь 2026:</b> 3 заказа' in c and 'заработано 3 500 ₽' in c, c
assert '✅ оплачено 1 · ⏳ ждёт оплаты 1 · 🚛 в работе 1' in c, c
o = ct.orders(tracks, 2026, 11)
print(o)
lines = o.split('\n')
assert lines[2].startswith('24.11 🚛 Индустриальный') and lines[3].startswith('23.11 ⏳') and lines[4].endswith('3 500 ₽'), o
assert 'Старый ноябрь' not in o, 'ноябрь 2024 не должен попасть в ноябрь 2026'
assert ct.has_before(tracks, 2026, 11) and not ct.has_before(tracks, 2024, 11)
assert ct.shift(2026, 1, -1) == (2025, 12) and ct.shift(2026, 12, 1) == (2027, 1)
assert ct.orders(tracks, 2026, 9).endswith('заказов нет')
assert ct._count(1) == '1 заказ' and ct._count(11) == '11 заказов' and ct._count(22) == '22 заказа'
long = T(id=7, time='01.11.2026', status='active', track='А' * 200, salary=None)
assert len(ct.order_line(long)) < 90
print('OK')
