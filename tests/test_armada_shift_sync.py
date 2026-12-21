"""21.12: смена и ЕТО бота → Армада. Без сети: HTTP подменён. Запуск: python tests/test_armada_shift_sync.py"""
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
from utils import bank_store, armada_sync as A, armada_shift_sync as S  # noqa: E402

bank_store.BASE = tempfile.mkdtemp()
bank_store.save('armada_sync', {'enabled': True, 'url': 'http://x', 'login': '7802655283', 'pin': 'p',
                                'spaceId': 'sp1'})
CALLS = []


def fake(method, path, body=None, token=''):
    CALLS.append((method, path, body))
    if method == 'POST' and path == '/shifts':
        return {'shift': {**body['shift'], 'driverId': 'drv1', 'vehicleId': 'veh1'}}
    if method == 'PATCH' and path.startswith('/shifts/'):
        return {'shift': body['shift']}
    if method == 'GET' and path == '/spaces/sp1/vehicles':
        return {'vehicles': [{'id': 'veh2', 'plate': 'О535МВ198'}]}
    raise AssertionError((method, path))


A._call = fake
START = '2026-12-21T12:41:34+03:00'

# 1) открытие смены бота → POST /shifts, привязка сохранена; повтор не плодит вторую смену
sid = S.open_shift(42, 'Наволоцкий Е.Н.', 'М277НО198', started_at=START)
assert sid and CALLS[0][0] == 'POST' and CALLS[0][1] == '/shifts', CALLS
sh = CALLS[0][2]['shift']
assert sh['driverName'] == 'Наволоцкий Е.Н.' and sh['vehiclePlate'] == 'М277НО198' and sh['startedAt'] == START, sh
assert S.open_shift(42, 'Наволоцкий Е.Н.', 'М277НО198') == sid
assert len(CALLS) == 1, CALLS
assert (bank_store.load('armada_shift')['42'] or {}).get('open') is True

# 2) ЕТО → поля смены Армады (как в /v), машина берётся из ЕТО и обновляет прежнюю
CALLS.clear()
args = {'rider': 'Наволоцкий Е.Н.', 'car_number': 'О535МВ198', 'mileage': '285780', 'gas': '105',
        'gur': 'Середина', 'water': 'Максимум', 'maslo': 'Выше минимума'}
when = datetime.datetime(2026, 12, 21, 12, 50, tzinfo=datetime.timezone(datetime.timedelta(hours=3)))
r = S.push_eto(42, args, when=when)
assert r['ok'] and CALLS[0][0] == 'GET' and CALLS[1][0] == 'PATCH' and CALLS[1][1] == '/shifts/' + sid, CALLS
sh = CALLS[1][2]['shift']
assert sh['vehiclePlate'] == 'О535МВ198', sh
assert sh['odometer'] == 285780 and sh['fuelLiters'] == 105, sh
assert sh['gur'] == 'Середина' and sh['coolant'] == 'Максимум' and sh['oil'] == 'Выше минимума', sh
assert sh['powerSteeringLevel'] == 'Середина' and sh['coolantLevel'] == 'Максимум' and sh['engineOilLevel'] == 'Выше минимума', sh
assert sh['light'] == {'lowBeam': True, 'brake': True, 'turn': True} and sh['completedAt'] == when.isoformat(), sh
assert sh['vehicleId'] == 'veh2' and sh['driverId'] == 'drv1', sh
assert (bank_store.load('armada_shift')['42'] or {}).get('car') == 'О535МВ198'

# 3) смены в привязке нет — ЕТО само открывает смену по машине ЕТО и сразу пишет поля
bank_store.save('armada_shift', {})
CALLS.clear()
r = S.push_eto(99, {'rider': 'Второй', 'car_number': 'А000АА00', 'mileage': 100, 'gas': 50,
                    'gur': 'Максимум', 'water': 'Середина', 'maslo': 'Середина'}, when=when)
assert r['ok'] and [c[0] for c in CALLS] == ['POST', 'PATCH'], CALLS
assert CALLS[0][2]['shift']['vehiclePlate'] == 'А000АА00'
assert CALLS[1][2]['shift']['odometer'] == 100 and CALLS[1][2]['shift']['completedAt'] == when.isoformat()

# 4) закрытие смены → endedAt + parkingOdometer; повторно не шлём
CALLS.clear()
S.close_shift(99, 1234)
assert CALLS[0][0] == 'PATCH' and CALLS[0][2]['shift']['parkingOdometer'] == 1234, CALLS
assert CALLS[0][2]['shift']['endedAt']
assert (bank_store.load('armada_shift')['99'] or {}).get('open') is False
CALLS.clear()
S.close_shift(99, 1234)
assert not CALLS, CALLS

print('test_armada_shift_sync OK')
