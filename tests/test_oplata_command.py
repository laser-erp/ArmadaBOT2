"""16.12 (Евгений: «как сверять с кнопками?», «/oplata» → пустое «Выберите, что сделать»):
1) /scheta — строки пронумерованы 1..N, кнопки «Платёжка №N»/«Оплачено №N» — по номеру строки;
2) /oplata — команда «💳 Оплаты» (кто, сколько, когда должен заплатить) зарегистрирована.
Запуск: python tests/test_oplata_command.py"""
import asyncio
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='', TOCHKA_JWT='x')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)

from handlers.admin import bill_list as bl  # noqa: E402
from handlers.admin import bank_jobs as bj  # noqa: E402

ROWS = [
    ('1', {'who': 'Аренда офиса (ГСИ)', 'no': None, 'sum': '16 239,42', 'status': 'open'}),
    ('2', {'who': 'ЗСД', 'no': '0836804-KT001', 'sum': '3000.00', 'status': 'open'}),
    ('3', {'who': 'Аренда офиса (ГСИ)', 'no': '4363', 'sum': '285,52', 'status': 'to_sign'}),
]
bl.open_bills = lambda: ROWS


class Msg:
    def __init__(self):
        self.from_user = types.SimpleNamespace(id=1)
        self.sent = []

    async def answer(self, text, **kw):
        self.sent.append((text, kw))


m = Msg()
asyncio.run(bl.scheta(m))
text, kw = m.sent[0]
# 1) нумерация строк списка
assert '1. без номера · Аренда офиса (ГСИ): 16 239,42' in text, text
assert '2. № 0836804-KT001 · ЗСД: 3000.00' in text, text
assert '3. № 4363 · Аренда офиса (ГСИ): 285,52' in text, text
# 2) кнопки — по номеру строки, а не по внутреннему id («№1» раньше был id счёта без номера)
rows = kw['reply_markup'].inline_keyboard
labels = [b.text for r in rows for b in r]
cbs = [b.callback_data for r in rows for b in r]
assert labels == ['🏦 Платёжка №1', '✅ Оплачено №1', '🏦 Платёжка №2', '✅ Оплачено №2', '🏦 Платёжка №3', '✅ Оплачено №3'], labels
assert cbs == ['sb_pp_1', 'sb_paid_1', 'sb_pp_2', 'sb_paid_2', 'sb_pp_3', 'sb_paid_3'], cbs
assert 'Платёжка №N' in text and 'Оплачено №N' in text, text

# 3) /oplata зарегистрирована как команда
class DP:
    def __init__(self):
        self.cbs, self.msgs = [], []

    def register_callback_query_handler(self, *a, **k):
        self.cbs.append(a)

    def register_message_handler(self, fn, **k):
        self.msgs.append((fn, k))


dp = DP()
bj.register_bank_jobs(dp)
cmds = [k.get('commands') for _, k in dp.msgs]
assert ['oplata'] in cmds, cmds

# 4) /oplata вызывает ту же «💳 Оплаты» (payments) с сообщением
seen = {}


async def fake_payments(q):
    seen['uid'] = q.from_user.id
    seen['msg'] = q.message


orig = bj.payments
bj.payments = fake_payments
try:
    mm = Msg()
    asyncio.run(bj.oplata_cmd(mm))
finally:
    bj.payments = orig
assert seen.get('uid') == 1 and seen.get('msg') is mm, seen

print('ok: /scheta — нумерация строк и кнопки по номеру строки; /oplata — команда «Оплаты»')
