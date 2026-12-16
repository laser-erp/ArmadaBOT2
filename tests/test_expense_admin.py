"""16.12 (Евгений: «А я тогда кто?»): чек прислан с админского MAX-аккаунта («Евгений», 321922402), у него нет
карточки водителя — кнопка «💸 Внести в расходы» отвечала «Расходы вносят водители и админы бота».
Теперь админ (даже без карточки водителя) проходит: расход пишется в таблицу и в подотчёт; не-админ без
карточки — по-прежнему отказ. Запуск: python tests/test_expense_admin.py"""
import asyncio
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[321922402], token='', GS_table='', GS_macros='', TOCHKA_JWT='x')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)

from handlers.user import expense as ex  # noqa: E402

ADMIN, OTHER = 321922402, 5803525583
ex.get_all_car = lambda db: _aw([types.SimpleNamespace(id=1, number='М277НО198')])
ex.get_rider_by_user_id = lambda db, uid: _aw(types.SimpleNamespace(user_id=ADMIN, username='Водитель') if uid == OTHER else None)


async def _aw(v):
    return v


class State:
    def __init__(self):
        self.d = {}
        self.st = None

    async def finish(self):
        self.st = None

    async def set_state(self, s):
        self.st = s

    async def get_data(self):
        return dict(self.d)

    async def update_data(self, **kw):
        self.d.update(kw)

    def proxy(self):
        st = self
        class P:
            async def __aenter__(self_):
                return st.d
            async def __aexit__(self_, *a):
                return False
        return P()


class Msg:
    def __init__(self, uid):
        self.from_user = types.SimpleNamespace(id=uid)
        self.ans = []

    async def answer(self, text, reply_markup=None, **kw):
        self.ans.append((text, reply_markup))


# 1) админ без карточки водителя — проходит (выбор машины), а не «Расходы вносят водители…»
m = Msg(ADMIN); st = State()
asyncio.run(ex.expense_start(m, st, object()))
assert m.ans and 'Выберите машину' in m.ans[-1][0] and 'водители и админы' not in m.ans[-1][0], m.ans
assert st.st is None
# 2) посторонний без карточки — отказ
m2 = Msg(999); st2 = State()
asyncio.run(ex.expense_start(m2, st2, object()))
assert 'водители и админы' in m2.ans[-1][0], m2.ans
# 3) _own: админ без карточки — подотчёт, без падения на balance
SPENT = []
adv = types.SimpleNamespace(add_spent=lambda d, a, what, car: SPENT.append((d, a, what, car)) or 5000)
sys.modules['utils.advance'] = adv
text = asyncio.run(ex._own(object(), ADMIN, 'М277НО198', 'Стеклоомыватель', 460, 'магазин'))
assert 'подотчёт' in text.lower() and 'остаток подотчёта' in text, text
assert SPENT and SPENT[0][1] == 460, SPENT
print('ok: админ без карточки водителя может внести расход (в подотчёт); посторонний — нет')
