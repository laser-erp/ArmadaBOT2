"""9.12: сверка заправок с банком — покупка «Топливо» без пары в «Заправках». Суммы и даты — как в настоящей выписке и «Заправках».
Запуск: python tests/test_fuel_bank.py"""
import asyncio
import datetime
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(DATABASE_URL='postgresql+asyncpg://u:p@localhost/x', GS_macros='', GS_table='', admin=[1],
                    bot_api='123:ABC', employees=[], host='', name='', password='', port='', token='', user='')
sys.modules['config'] = cfg
import gspread
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_store, fuel_bank as fb
bank_store.BASE = tempfile.mkdtemp()

D = datetime.date
HEAD = ['Дата', 'Машина', 'Водитель', 'Одометр', 'Литров', 'Цена за литр', 'До полного']
ROWS = [HEAD,
        ['16.11.2026', 'М277НО198', 'Наволоцкий Е.Н. (по банку, 2499 ₽ без масла)', '282747', '29,8', '84', 'нет'],
        ['17.11.2026', 'М277НО198', 'Наволоцкий Е.Н. (по банку, 4200 ₽)', '283032', '50', '84', 'нет'],
        ['24.11.2026', 'М277НО198', 'Наволоцкий Е.Н.', '283938', '50', '83,68', 'нет'],
        ['30.11.2026', 'М277НО198', 'Наволоцкий Е.Н.', '284166', '50', '83,9', 'нет'],
        ['04.12.2026', 'М277НО198', 'Наволоцкий Е.Н.', '284663', '23,72', '84,3', 'нет']]


def b(i, amount, op, purpose_extra=''):
    return {'id': f'id{i}', 'n': i, 'cat': 'Топливо', 'amount': amount, 'date': '2026-12-09',
            'purpose': f'Покупка товара(Терминал:RNAZK 402 PRIDOROZHNAI,PRIDOROZHNAIA ALLEIA, 24,SANKT-PETERBU,RU,дата операции:{op},'
                       f'на сумму:{amount} RUB){purpose_extra}'}


assert fb.op_date(b(1, 4183, '24/11/2026 16:23(МСК)')) == (D(2026, 11, 24), '16:23')
assert fb.liters(4200, 84) == 50.0 and fb.last_price(ROWS) == 84.3
TODAY = D(2026, 12, 10)

# есть пара: сумма = литры × цена (24.11: 4184 ≈ 4183), пометка «по банку, 4200 ₽» (17.11), сдвиг даты на день, 04.12: 23,72 × 84,3 = 1999,6
bank = [b(1, 4183, '24/11/2026 16:23(МСК)'), b(2, 4200, '17/11/2026 16:04(МСК)'), b(3, 4195, '29/11/2026 18:10(МСК)'),
        b(4, 1999.6, '04/12/2026 14:35(МСК)')]
assert fb.unmatched(bank, ROWS, today=TODAY) == []
# пропуск: 3 384 ₽ 17.11 и 3 341,67 ₽ 19.11 — в «Заправках» их нет
miss = [b(5, 3384, '17/11/2026 21:53(МСК)'), b(6, 3341.67, '19/11/2026 16:34(МСК)')]
got = fb.unmatched(bank + miss, ROWS, today=TODAY)
assert [r['n'] for r in got] == [5, 6], got
# одна заправка — одна пара: две покупки на 4 200 ₽ — вторая без пары
two = fb.unmatched([b(2, 4200, '17/11/2026 16:04(МСК)'), b(7, 4200, '17/11/2026 22:00(МСК)')], ROWS, today=TODAY)
assert [r['n'] for r in two] == [7], two
# свежая покупка (меньше суток) — водитель ещё внесёт при закрытии смены; старше since — не поднимаем
assert fb.unmatched([b(8, 3000, '10/12/2026 09:00(МСК)')], ROWS, today=TODAY) == []
assert fb.unmatched(miss, ROWS, since=D(2026, 12, 1), today=TODAY) == []
# масло в покупке: 5 389,38 ₽ против 29,8 л × 84 — пары нет (спросим)
assert [r['n'] for r in fb.unmatched([b(9, 5389.38, '16/11/2026 15:23(МСК)')], ROWS, today=TODAY)] == [9]

# вопрос админам и запись
from handlers.admin import fuel_bank as hb
from gs import refuels
text, m = hb.card(miss[0], 40.3)
assert '17.11 21:53' in text and '3 384 ₽' in text and [x.callback_data for r in m.inline_keyboard for x in r] == ['fbk_y_5', 'fbk_l_5', 'fbk_n_5'], (text, m)
WRITTEN = []


class WS:
    def get_all_values(self): return ROWS


refuels._ws = lambda: WS()
refuels.add_refuel = lambda *a: WRITTEN.append(a)
hb._eto_odometer = lambda d: 283032
bank_store.save('spend', {r['id']: r for r in miss})
hb.write(miss[0], 40.3)
assert WRITTEN == [('17.11.2026', 'М277НО198', 'Наволоцкий Е.Н. (по банку, 3384 ₽)', 283032, 40.3, 84.3, False)], WRITTEN
t, _ = hb._save(miss[1], None)
assert '19.11.2026' in t and '39.6 л' in t, t   # 3 341,67 / 84,3
assert bank_store.load('fuel_bank')['done'] == {'id6': 'added'}, bank_store.load('fuel_bank')
print('OK')
