"""3.12: без ЕТО сегодня «Выехал» не пускает. Без сети. Запуск: python tests/test_eto_today.py"""
import asyncio
import datetime
import os
import sys
import tempfile
import types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_store  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
from utils import eto_today as et  # noqa: E402
import utils.db_query as dq  # noqa: E402
from handlers.user import start  # noqa: E402

assert et.state(5) is None
et.mark(5, True, datetime.date(2026, 12, 2))
assert et.state(5) is None  # вчерашнее не считается
assert et.driver(5) is None  # записей за сегодня ещё нет — миграция, можно смотреть car.eto
et.mark(5, False)
assert et.state(5) is False and et.driver(5) is False
CARS = [types.SimpleNamespace(eto=True)]


async def cars(db):
    return CARS
dq.get_all_car = cars
SENT = []


async def answer(text, reply_markup=None):
    SENT.append(text)
q = types.SimpleNamespace(from_user=types.SimpleNamespace(id=5), message=types.SimpleNamespace(answer=answer))
assert asyncio.run(start.eto_ok(q, None)) is False and 'неисправность' in SENT[-1]
et.mark(5, True)
assert asyncio.run(start.eto_ok(q, None)) is True
# 16.12: у водителя 6 записи нет, а записи eto_today за сегодня уже есть — по чужой машине не выезжаем
q.from_user.id = 6
assert asyncio.run(start.eto_ok(q, None)) is False and 'ЕТО не пройдено' in SENT[-1]
# записей eto_today за сегодня ещё нет вовсе (миграция) — по отметке машины
bank_store.save('eto_day', {})
assert asyncio.run(start.eto_ok(q, None)) is True
CARS[0].eto = False
assert asyncio.run(start.eto_ok(q, None)) is False and 'ЕТО не пройдено' in SENT[-1]
print('OK')
