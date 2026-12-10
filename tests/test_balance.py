"""2.12: 💰 Зарплата — суммы в списке, подтверждение перед выплатой. Без базы. Запуск: python tests/test_balance.py"""
import asyncio
import os
import sys
import types
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from handlers.admin import balance as b  # noqa: E402
R = types.SimpleNamespace(user_id=5, username='Наволоцкий Е.Н.', balance=12300)
BAL = []


async def users(db):
    return [R]


async def rider(db, uid):
    return R


async def upd(db, uid, val):
    BAL.append(val)
    R.balance = val
b.get_users, b.get_rider_by_user_id, b.update_balance = users, rider, upd
OUT = []


class Msg:
    text = ''

    async def answer(self, text, reply_markup=None):
        OUT.append((text, reply_markup))

    async def delete(self):
        pass


class St:
    def __init__(self):
        self.d = {}

    async def finish(self):
        self.d = {}

    def proxy(self):
        st = self

        class P:
            async def __aenter__(s):
                return st.d

            async def __aexit__(s, *a):
                pass
        return P()

    async def get_data(self):
        return self.d

    async def set_state(self, s):
        pass


Q = lambda data: types.SimpleNamespace(data=data, message=Msg(), from_user=types.SimpleNamespace(id=1))  # noqa: E731
asyncio.run(b.del_balance(Q('del_balance'), St(), None))
assert OUT[-1][1].inline_keyboard[0][0].text == 'Наволоцкий Е.Н. — 12 300 ₽', OUT[-1]
asyncio.run(b.payout_all(Q('payout_all_5'), None))
assert 'Выплатить всю зарплату' in OUT[-1][0] and BAL == [], OUT[-1]  # сначала вопрос, ничего не списано
ok = OUT[-1][1].inline_keyboard[0][0].callback_data
assert ok == 'payok_5_12300', ok
asyncio.run(b.payout_ok(Q(ok), None))
assert BAL == [0] and '✅ Выплачено' in OUT[-1][0]
R.balance = 20000
st = St()
asyncio.run(b.payout_step_1(Q('payout_5'), st))
m = Msg()
m.text = '15 000'
asyncio.run(b.payout_step_2(m, st, None))
assert BAL == [0] and 'Останется 5 000 ₽' in OUT[-1][0], OUT[-1]
asyncio.run(b.payout_ok(Q(OUT[-1][1].inline_keyboard[0][0].callback_data), None))
assert BAL == [0, 5000]
print('OK')
