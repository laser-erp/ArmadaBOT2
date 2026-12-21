"""21.12: Армада → бот — смена и ЕТО из /v видны в боте. Без сети. Запуск: python tests/test_armada_shift_pull.py"""
import asyncio
import datetime
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], GS_macros='', GS_table='')
sys.modules['config'] = cfg
from utils import bank_store, armada_sync as A, armada_shift_pull as P, eto_today  # noqa: E402
import utils.db_query as DQ  # noqa: E402

bank_store.BASE = tempfile.mkdtemp()
A.cfg = lambda: {'enabled': True, 'spaceId': 'sp1'}
A.space_id = lambda force=False: 'sp1'
MSK = datetime.timezone(datetime.timedelta(hours=3))
NOW = datetime.datetime.now(MSK).replace(microsecond=0)
TODAY = NOW.date().isoformat()

STATE = {'payload': {'shifts': [], 'drivers': [{'id': 'drv1', 'name': 'Наволоцкий Е.Н.'}]}}
A._call = lambda method, path, body=None: STATE

RIDER = types.SimpleNamespace(username='Наволоцкий Е.Н.', status=False)
UPD = []


async def fake_rider(session, uid):
    return RIDER


async def fake_update(session, uid, status):
    UPD.append((uid, bool(status)))


DQ.get_rider_by_user_id = fake_rider
DQ.update_status = fake_update


def shift(eto=True, open_=True, car='М277НО198', started=None):
    s = {'id': 'sh1', 'driverId': 'drv1', 'driverName': 'Наволоцкий Е.Н.', 'vehiclePlate': car,
         'startedAt': (started or NOW).isoformat(), 'endedAt': None, 'completedAt': None}
    if eto:
        s.update({'completedAt': NOW.isoformat(), 'odometer': 285780, 'fuelLiters': 105,
                  'gur': 'Середина', 'coolant': 'Минимум', 'oil': 'Выше середины',
                  'light': {'lowBeam': True, 'brake': True, 'turn': True}})
    if not open_:
        s['endedAt'] = NOW.isoformat()
    return s


def reset(eto=None, status=False):
    RIDER.status = bool(status)
    bank_store.save('eto_day', {} if eto is None else {'7': {'date': TODAY, 'passed': eto}})
    bank_store.save('armada_shift', {})
    UPD.clear()
    P.invalidate()


# 1) смена открыта в /v и ЕТО пройдено → в боте status=True, eto_day=True, машина/привязка
reset()
STATE['payload']['shifts'] = [shift(True)]
r = asyncio.run(P.sync_rider(None, 7))
assert r and r['id'] == 'sh1'
assert UPD == [(7, True)] and eto_today.state(7) is True
assert (bank_store.load('armada_shift')['7'] or {}).get('open') is True
assert bank_store.load('last_car')['7'] == 'М277НО198'

# 2) смена открыта, ЕТО не пройдено → status=True, eto_day=False; локальный «пройден» сброшен
reset(True)
STATE['payload']['shifts'] = [shift(False)]
r = asyncio.run(P.sync_rider(None, 7))
assert r and UPD == [(7, True)] and eto_today.state(7) is False

# 3) смены в Армаде нет → status=False, eto_day=False, привязка закрыта
reset(True, True)
bank_store.save('armada_shift', {'7': {'id': 'sh1', 'open': True}})
STATE['payload']['shifts'] = []
r = asyncio.run(P.sync_rider(None, 7))
assert r is None and UPD == [(7, False)] and eto_today.state(7) is False
assert (bank_store.load('armada_shift')['7'] or {}).get('open') is False

# 4) Армада недоступна → локальные status/ЕТО не ломаем
reset(True, True)
STATE['payload']['shifts'] = [shift(True)]
A._call = lambda *a, **k: (_ for _ in ()).throw(RuntimeError('no api'))
r = asyncio.run(P.sync_rider(None, 7))
assert r is None and UPD == [] and eto_today.state(7) is True
A._call = lambda method, path, body=None: STATE

# 5) критерий «на сегодня»: вчерашнее ЕТО не считается
y = NOW - datetime.timedelta(days=1)
s = shift(False, started=y)
s.update({'odometer': 100, 'fuelLiters': 50, 'gur': 'x', 'coolant': 'x', 'oil': 'x',
          'light': {'lowBeam': True, 'brake': True, 'turn': True}})
assert P.eto_done(s) is False
s2 = shift(False)
s2.update({'odometer': 100, 'fuelLiters': 50, 'gur': 'x', 'coolant': 'x', 'oil': 'x',
           'light': {'lowBeam': True, 'brake': True, 'turn': True}})
assert P.eto_done(s2) is True  # поля полные и смена сегодня

print('test_armada_shift_pull OK')
