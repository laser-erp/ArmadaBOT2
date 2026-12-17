"""17.12: заявка бота → черновик заказа в АРМАДЕ. Без сети. Запуск: python tests/test_armada_request_draft.py"""
import json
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
from utils import bank_store, zayavka_store, armada_sync as A  # noqa: E402

bank_store.BASE = tempfile.mkdtemp()
zayavka_store.BASE = tempfile.mkdtemp()
bank_store.save('armada_sync', {'enabled': True, 'url': 'http://x', 'login': '7802655283', 'pin': 'p', 'spaceId': 'sp1'})
CLIENT = {'name': 'ООО «АС-НОВА»', 'email': 'svet_dzhalaya@mail.ru', 'phone': '+79111920187', 'req': {'kpp': '780501001'}}
bank_store.save('clients', {'7805694717': CLIENT})
OWN = {'id': 'own1', 'spaceId': 'sp1', 'name': 'ООО «Армада»', 'inn': '7802655283', 'roles': ['own', 'customer', 'carrier']}
CUSTOMER = {'id': 'cust1', 'spaceId': 'sp1', 'name': 'ООО «АС-НОВА»', 'inn': '7805694717', 'roles': ['customer']}
COMPANIES = [OWN, CUSTOMER]
ORDERS = {}
POSTS = []


def fake(method, path, body=None, token=''):
    if method == 'GET' and path == '/spaces/sp1/companies':
        return {'companies': COMPANIES}
    if method == 'PATCH' and path.startswith('/companies/'):
        return {'company': body['company']}
    if method == 'GET' and path.startswith('/admin/super/orders/'):
        oid = path.rsplit('/', 1)[-1]
        if oid not in ORDERS:
            raise RuntimeError('АРМАДА GET /admin/super/orders: 404 not found')
        return {'order': ORDERS[oid]}
    if method == 'POST' and path == '/admin/orders':
        POSTS.append(body['order'])
        ORDERS[body['order']['id']] = body['order']
        return {'order': body['order']}
    raise AssertionError((method, path))


A._call = fake
A._http = lambda method, path, body=None, token='': fake(method, path, body, token)
A._tok = {'value': 't', 'exp': 9e18}

ZID = '20261217-131015-481'
FIELDS = {'date': '19.12.2026', 'time': '08:00', 'price': 9000, 'nds': 'без НДС', 'inn': '7805694717',
          'customer': 'ООО «АС-НОВА»', 'load': 'проспект Александровской фермы, д. 29, лит. АЛ',
          'unload': 'ул. Чугунная, д. 20, литер А, корп. 109',
          'load_contact': 'Владимир Васильевич +7 911 225-63-20', 'unload_contact': '',
          'cargo': 'Оборудование на поддоне (станок) — 1 место, вес 2 тн, габариты 2,24*2,34*2,30',
          'requirements': 'Нужна небольшая машина (открытый борт). На территории есть ограничение по высоте до 3,9 м.',
          'contact_name': 'Джалая Светлана', 'contact_phone': '+79111920187'}
os.makedirs(zayavka_store.path(ZID))
zayavka_store.save(ZID, fields=FIELDS, how='скан PDF', text='...')
r = A.push_request_draft(ZID)
assert r['ok'] and r['created'], r
assert len(POSTS) == 1
o = POSTS[0]
assert o['id'] == 'bot-z-' + ZID and o['spaceId'] == 'sp1', o
assert o['ownCompanyId'] == 'own1' and o['customerId'] == 'cust1' and o['customer'] == 'ООО «АС-НОВА»', o
assert o['customerInn'] == '7805694717' and o['priceForClient'] == 9000, o
assert o['loadingAddress'].startswith('проспект') and o['unloadingAddress'].startswith('ул. Чугунная'), o
assert o['vehicleAt'] == '2026-12-19T08:00:00+03:00', o
assert o['executorType'] == 'logist' and o['fulfillment'] == 'logist' and o['source'] == 'bot', o
assert 'Требования:' in o['cargoDescription'] and 'открытый борт' in o['cargoDescription'], o
assert o['reqPayloadTons'] == 2.0 and o['reqLengthM'] == 2.24 and o['reqHeightM'] == 2.30, o
assert 'sequentialNumber' not in o, o
assert o['contactName'] == 'Джалая Светлана' and o['contactPhone'] == '+79111920187', o
assert o['loadingContactName'] == 'Владимир Васильевич' and o['loadingContactPhone'] == '+7 911 225-63-20', o

# повтор того же черновика: не плодим, не перезаписываем назначенный заказ
POSTS.clear()
r = A.push_request_draft(ZID)
assert r['ok'] and not r.get('created'), r
assert not POSTS, POSTS
ORDERS[o['id']]['sequentialNumber'] = 5
r = A.push_request_draft(ZID)
assert r.get('skipped') == 'already_started', r
print('test_armada_request_draft OK')
