"""«💸 Расход» своими деньгами → подотчёт (директор) и баланс +сумма. Запуск: python tests/test_expense_own.py"""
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
STORE = {}
from utils import bank_store  # noqa: E402
bank_store.load, bank_store.save = (lambda k: STORE.get(k)), STORE.__setitem__
from handlers.user import expense  # noqa: E402
import utils.db_query as dq  # noqa: E402
BAL = {1: -6147, 2: 0}


async def rider(db, uid):
    return types.SimpleNamespace(balance=BAL[uid], username='x')


async def upd(db, uid, b):
    BAL[uid] = b
expense.get_rider_by_user_id, dq.update_balance = rider, upd
t = asyncio.run(expense._own(None, 1, 'М277НО198', 'Масло', 2000, 'Юна'))
assert BAL[1] == -4147 and 'остаток подотчёта 16 006 ₽' in t and 'Долг фирме: 4 147 ₽' in t, (BAL, t)
t2 = asyncio.run(expense._own(None, 2, 'М277НО198', 'Лампа', 300, 'Юна'))
assert BAL[2] == 300 and 'К возмещению водителю' in t2 and len(STORE['advance']['spent']) == 6, t2
print('OK')
