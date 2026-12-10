"""«📞 Кому позвонить»: выбор заказчиков, которых пора обзвонить."""
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import call_list as cl  # noqa: E402

D = datetime.date
same = lambda a, b: str(a).lower().split()[:2] == str(b).lower().split()[:2]  # noqa: E731


def row(date, cust, price, car='М277НО198', route=''):
    r = [''] * 17
    r[2], r[3], r[5], r[6], r[15] = date, car, cust, route, price
    return r


rows = [
    row('01.10.2026', 'ООО Альфа', '10 000,00'), row('15.10.2026', 'ООО Альфа', '12 000,00'),
    row('29.10.2026', 'ООО Альфа', '8 000,00'),
    row('05.11.2026', 'ИП Мирончук', '9 000,00'), row('08.12.2026', 'ИП Мирончук К.О.', '9 000,00'),
    row('01.06.2026', 'ООО Старая', '7 000,00'),
    row('10.01.2025', 'ООО Давняя', '5 000,00'),
    row('16.11.2026', 'Тестовый заказ', '1 000,00'),
    row('04.12.2026', '12000', ''), ['09.12.2026'],
    row('20.11.2026', 'ООО Бета', ' ₽8 400,00'),
]
TODAY = D(2026, 12, 9)

its = cl.orders(rows)
assert len(its) == 8, its           # без теста, числа-«заказчика» и строки без машины
assert cl._num(' ₽8 400,00') == 8400 and cl._date('09.12.2026') == D(2026, 12, 9)

gs = cl.group(its, same)
by = {g['name']: g for g in gs}
assert len(by['ИП Мирончук К.О.']['dates']) == 2   # два написания — один заказчик
assert cl.gap([D(2026, 10, 1), D(2026, 10, 15), D(2026, 10, 29)]) == 14

c = cl.candidates(gs, TODAY, {})
names = [x['name'] for x in c]
assert 'ИП Мирончук К.О.' not in names             # заказывал вчера
assert 'ООО Давняя' not in names                   # старше 8 месяцев
assert names[0] == 'ООО Альфа', names              # повторный, давно (41 дн. > 1,3×14)
assert 'ООО Старая' in names and 'ООО Бета' in names

# «Позвонил» молчит 14 дней, «Не звонить» — навсегда
k = cl.key('ООО Альфа')
assert 'ООО Альфа' not in [x['name'] for x in cl.candidates(gs, TODAY, {k: {'until': '2026-12-20'}})]
assert 'ООО Альфа' in [x['name'] for x in cl.candidates(gs, TODAY, {k: {'until': '2026-12-01'}})]
assert 'ООО Альфа' not in [x['name'] for x in cl.candidates(gs, TODAY, {k: {'no': True}})]

# контакт и строка
contacts = [['', '', 'ООО Альфа', '', '', '', '+7 911 111-22-33']]
customers = [['h'] + [''] * 12, ['ООО Альфа', 'Авито'] + [''] * 10 + ['a@b.ru']]
ph, ml, src = cl.contact('ООО Альфа', contacts, customers, same)
assert (ph, ml, src) == ('+7 911 111-22-33', 'a@b.ru', 'Авито')
t = cl.line(c[0], ph, ml, src)
assert 'ООО Альфа' in t and '30 000' in t and 'раз в 14 дн.' in t and '☎ +7 911' in t and 'Авито' in t
print('ok')
