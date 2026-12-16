"""16.12: связка бот → АРМАДА (staging) — факты рейса из бота в заказ АРМАДА.
Без сети: HTTP подменён. Запуск: python tests/test_armada_sync.py"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = __import__('types').ModuleType('config')
cfg.__dict__.update(admin=[1], GS_macros='', GS_table='')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: __import__('types').SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_store, trip_times, unload_facts, armada_sync as A  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()

OID = 'e1819c34-677c-4396-855b-7fcd20041ab4'
bank_store.save('armada_sync', {'enabled': True, 'url': 'http://x', 'login': 'l', 'pin': 'p', 'orders': {'27': OID}})

# фейковый заказ АРМАДА (в состоянии «назначен», ЭТрН-заготовка: T1 подписан)
ORDER = {'id': OID, 'status': 'assigned', 'driverName': 'Наволоцкий Е.Н.', 'startOdometer': None,
         'departAt': None, 'arrivedAt': None, 'loadedAt': None, 'loadedDepartAt': None, 'endAt': None,
         'etrn': {'externalId': 'stub-1', 'status': 'draft',
                  'tituls': {'t1': 'signed', 't2': 'pending', 't3': 'pending', 't4': 'pending'},
                  'titulsSignedAt': {'t1': '2026-12-16T12:45:00+03:00'}}}
CALLS = []
PATCHES = []


def fake_http(method, path, body=None, token=''):
    CALLS.append((method, path))
    if path == '/auth/verify-admin':
        return {'token': 't1'}
    if path == '/auth/super-elevate':
        return {'token': 'ts'}
    if method == 'GET' and path.startswith('/admin/super/orders/'):
        return {'order': dict(ORDER)}
    if method == 'PATCH' and path.startswith('/admin/orders/'):
        PATCHES.append(body['order'])
        ORDER.update(body['order'])
        return {'order': dict(ORDER)}
    raise AssertionError((method, path))


A._http = fake_http
A._tok = {'value': '', 'exp': 0}

# 1) нет привязки — ничего не делаем
assert A.push(99) == {'ok': False, 'why': 'no_mapping'}

# 2) «На загрузке»/«Загрузился»: выезд 12:40, прибытие 13:02, одометр 285481, загрузился 14:00
trip_times.depart(5803525583, when=__import__('datetime').datetime(2026, 12, 16, 12, 40))
trip_times.arrive(5803525583, when=__import__('datetime').datetime(2026, 12, 16, 13, 2))
r = A.push(27, start_odo=285481, depart_at='2026-12-16T12:40', arrive_at='2026-12-16T13:02',
           loaded_at='2026-12-16T14:00:00+03:00')
assert r['ok'], r
o = ORDER
assert o['status'] == 'in_progress' and o['startOdometer'] == 285481, o
assert o['departAt'] == '2026-12-16T12:40:00+00:00' or o['departAt'].startswith('2026-12-16T12:40'), o['departAt']
assert o['arrivedAt'] == '2026-12-16T13:02:00+03:00', o['arrivedAt']
assert o['loadedAt'] == '2026-12-16T14:00:00+03:00' and o['loadedDepartAt'] == o['loadedAt'], (o['loadedAt'], o['loadedDepartAt'])
assert o['etrnDriverNep']['loadAt'] == '2026-12-16T14:00:00+03:00', o.get('etrnDriverNep')
assert o['etrn']['tituls']['t2'] == 'signed' and o['etrn']['tituls']['t1'] == 'signed', o['etrn']['tituls']
assert o['etrn']['tituls']['t3'] == 'pending' and o['etrn']['tituls']['t4'] == 'pending'

# 3) факты выгрузки: прибыл 16:10, выгружают 16:15, убыл 16:40, груз без повреждений, замечаний нет
unload_facts.mark(27, 'arrive', driver_id=1, order_no=27, route='A → B', order_date='16.12.2026', customer='X')
for step, d, t in (('unload_start', '2026-12-16', '16:15'), ('depart', '2026-12-16', '16:40')):
    unload_facts.mark(27, step, driver_id=1, **{f'{step}_date': d, f'{step}_time': t})
unload_facts.set_condition(27, 'ok')
unload_facts.set_remarks(27, 'Нет замечаний')
A.push(27)
o = ORDER
assert o['endAt'].startswith('2026-12-16T16:10'), o['endAt']
assert o['unloadCargoCondition'] == 'Без повреждений' and o['unloadRemarks'] == 'Нет замечаний', (o.get('unloadCargoCondition'), o.get('unloadRemarks'))
assert o['etrnDriverNep']['unloadAt'].startswith('2026-12-16T16:40'), o.get('etrnDriverNep')
assert o['etrn']['tituls']['t4'] == 'signed' and o['etrn']['tituls']['t3'] == 'signed' and o['etrn']['status'] == 'signed', o['etrn']

# 4) закрытие: одометр выгрузки 285612 → endOdometer/loadedKm/closedAt/status closed; повтор не ломает
A.push(27, end_odo=285612, closed_at='2026-12-16T16:45:00+03:00')
o = ORDER
assert o['status'] == 'closed' and o['endOdometer'] == 285612 and o['loadedKm'] == 131, (o['status'], o['endOdometer'], o.get('loadedKm'))
assert o['closedAt'] == '2026-12-16T16:45:00+03:00', o['closedAt']
n = len(PATCHES)
A.push(27, end_odo=285612, closed_at='2026-12-16T16:45:00+03:00')
assert len(PATCHES) == n, 'повторный push не должен ничего писать'

# 5) выключено — тишина
bank_store.save('armada_sync', {'enabled': False, 'orders': {'27': OID}})
assert A.push(27) == {'ok': False, 'why': 'disabled'}
print('ok: связка бот → АРМАДА: времена/одометры/выгрузка/закрытие и статусы ЭТрН T1–T4')
