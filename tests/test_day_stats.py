"""12.12: итог дня — выручка, пробег (J+K+L), ₽ за км, недозаработали ли.
Запуск: python tests/test_day_stats.py"""
import datetime
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import day_stats as ds  # noqa: E402

DAY = datetime.date(2026, 12, 11)


def row(car, customer, route, rate, km):
    r = [''] * 30
    r[2], r[3], r[5], r[6] = '11.12.2026', car, customer, route
    r[14] = str(rate)          # O — с НДС
    r[9], r[10], r[11] = str(km[0]), str(km[1]), str(km[2])
    return r


rows = [row('М277НО198', 'ИП Мирончук', 'Большевиков 52 -> Волхонское', '10 000,00', (33, 60, 54)),
        row('О535МВ198', 'Метпром', 'СПб -> СПб', '7 000', (0, 40, 20)),
        ['', '', '12.12.2026', 'М277НО198', '', '', '', '', '', '', '', '', '', '', '5000'],  # другой день
        ['', '', '11.12.2026', '', '', 'Итог дня: 1 заказ', '', '', '', '33', '60', '54', '', '', '10 000,00']]  # итог

orders = ds.day_orders(rows, DAY)
assert len(orders) == 2, orders
assert orders[0]['km'] == 147 and orders[0]['rate'] == 10000, orders[0]

r = ds.calc(orders)
assert r['revenue'] == 17000 and r['km'] == 207, r
assert abs(r['fuel'] - 3129.84) < 1, r['fuel']      # 207 км × 18/100 × 84
assert abs(r['tax'] - 1360) < 1, r['tax']
assert abs(r['per_km'] - 82.13) < 0.5, r['per_km']

t = ds.text(DAY, orders)
assert '11.12.2026' in t and '10 000' in t and '147 км' in t, t
assert 'не хватает' in t, t                            # 207 км × 100 = 20 700 > 17 000
# 15.12: разбивка км (подача + по заказу + до стоянки) — чтобы не путать «53 км по заказу»
assert orders[0]['km_pickup'] == 33 and orders[0]['km_order'] == 60 and orders[0]['km_park'] == 54, orders[0]
assert orders[0]['incomplete'] is False, orders[0]
assert 'подача 33 + по заказу 60 + до 54' not in t and 'подача 33 + по заказу 60 + до стоянки 54' in t, t
# смена не закрыта: L пустой → 7 + 46 = 53 км, но это неполный итог
nosmena = ds.day_orders([row('М277НО198', 'ООО Артдекор', 'Юнтолово -> Металлострой', '10 000', (7, 46, 0))], DAY)[0]
assert nosmena['km'] == 53 and nosmena['km_order'] == 46 and nosmena['incomplete'] is True, nosmena
t2 = ds.text(DAY, [nosmena])
assert 'подача 7 + по заказу 46 + до стоянки 0' in t2, t2

# норма выполнена: много денег на мало км
rich = ds.calc([{'car': 'М277НО198', 'customer': 'X', 'route': '', 'rate': 8000, 'km': 30}])
assert rich['per_km'] > ds.RATE_PER_KM and 'Норма выполнена' in ds.text(DAY, [{'rate': 8000, 'km': 30,
                                                                              'car': 'М277НО198', 'customer': 'X', 'route': ''}], rich)
# пустой день
assert 'заказов нет' in ds.text(DAY, [])

print('ok: итог дня считает выручку, пробег J+K+L, ₽ за км и недобор')
