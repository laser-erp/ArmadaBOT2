"""15.12 (Евгений: «если смена не закрыта, то зачем такой отчёт?»): итог дня — только после закрытия смены.
Проверяем: при открытой смене 20:30 не шлёт отчёт (напоминает водителю и админу), после закрытия — шлёт;
/den при открытой смене — с предупреждением. Запуск: python tests/test_day_report.py"""
import asyncio
import datetime
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[777], token='', GS_table='', GS_macros='', TOCHKA_JWT='x')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)

from handlers.admin import day_view as dv  # noqa: E402

dv.config.admin = [777]
SENT, CALLS = [], []


class Bot:
    async def send_message(self, uid, text, **kw):
        SENT.append((uid, text))


async def fake_open(*a, **kw):
    return [('1', 'Наволоцкий Е.Н.')]


async def fake_send(bot, day=None):
    CALLS.append(day)
    return True


async def some_busy(*a, **kw):
    return {'1'}   # у водителя ещё идёт заказ


async def none_busy(*a, **kw):
    return set()   # все заказы закрыты


# 1а. 20:30, смена открыта, но у водителя ещё идёт заказ → тишина (не дёргаем, он работает)
dv.open_riders, dv.send_report, dv.active_riders = fake_open, fake_send, some_busy
asyncio.run(dv.evening_job(Bot()))
assert CALLS == [] and SENT == [], (CALLS, SENT)

# 1б. 20:30, смена открыта и ВСЕ заказы закрыты → напоминание водителю + админу; отчёт не шлём
dv.active_riders = none_busy
asyncio.run(dv.evening_job(Bot()))
assert CALLS == [], CALLS
_drv = [t for u, t in SENT if u == '1']
assert _drv and _drv[0].strip() == '⏰ Смена не закрыта — закройте смену.', _drv  # 15.12: без «пришлю итог»
assert any(u == 777 and 'смена не закрыта' in t for u, t in SENT), SENT

# 2. 20:30, смены закрыты → отчёт шлём
SENT.clear()
CALLS.clear()


async def none_open(*a, **kw):
    return []


dv.open_riders = none_open
asyncio.run(dv.evening_job(Bot()))
assert len(CALLS) == 1, CALLS

# 3. закрытие смены: пока у кого-то смена открыта — не шлём; закрыты все → шлём
CALLS.clear()
dv.open_riders = fake_open
assert asyncio.run(dv.finish_shift_report(Bot(), day=datetime.date(2026, 12, 15))) is False
assert CALLS == []
dv.open_riders = none_open
assert asyncio.run(dv.finish_shift_report(Bot(), day=datetime.date(2026, 12, 15))) is True
assert len(CALLS) == 1, CALLS

# 4. /den вручную при открытой смене — предупреждение про неполный пробег
import utils.day_stats as ds  # noqa: E402


def fake_report(day):  # run() выполняет функцию в пуле — она должна быть обычной, не async
    return '📊 День: заказов 1, пробег 53 км.'


dv.report = fake_report
dv.open_riders = fake_open


class Msg:
    def __init__(self):
        self.from_user = types.SimpleNamespace(id=777)
        self.bot = None
        self.sent = []

    def get_args(self):
        return ''

    async def answer(self, text, **kw):
        self.sent.append(text)


m = Msg()
asyncio.run(dv.den_cmd(m))
assert m.sent and 'Смена не закрыта' in m.sent[0] and 'неполные' in m.sent[0], m.sent
print('ok: итог дня — только после закрытия смены; «закройте смену» — только когда все заказы закрыты; '
      'после закрытия — сразу; /den предупреждает')
