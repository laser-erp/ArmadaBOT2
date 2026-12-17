"""17.12: контрагенты бота → компании АРМАДЫ. Без сети: HTTP подменён. Запуск: python tests/test_armada_sync_clients.py"""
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
from utils import bank_store, armada_sync as A  # noqa: E402

bank_store.BASE = tempfile.mkdtemp()
bank_store.save('armada_sync', {'enabled': True, 'url': 'http://x', 'login': '7802655283', 'pin': 'p'})

CLIENT = {'name': 'ООО «АС-НОВА»', 'inn': '7805694717', 'phone': '+79650730002', 'email': 'svet_dzhalaya@mail.ru',
          'req': {'kpp': '780501001', 'ogrn': '1177847033825', 'accountId': '40702810890570000151/044030790',
                  'bankName': 'Банк «Санкт-Петербург»', 'bankCorrAccount': '30101810900000000790',
                  'legalAddress': '198217, Санкт-Петербург, Дачный пр., 21'},
          'post_address': 'Совпадает с юридическим адресом'}
bank_store.save('clients', {'7805694717': CLIENT})

SPACES = [{'id': 'sp1', 'name': 'ООО «Армада»', 'inn': '7802655283'}, {'id': 'sp2', 'name': 'Другая', 'inn': '111'}]
COMPANIES = []
CALLS = []


def fake_http(method, path, body=None, token=''):
    CALLS.append((method, path, body))
    if path == '/auth/verify-admin':
        return {'token': 't1'}
    if path == '/auth/super-elevate':
        return {'token': 'ts'}
    if method == 'GET' and path == '/admin/super/hub':
        return {'payload': {'spaces': SPACES}}
    if method == 'GET' and path == '/spaces/sp1/companies':
        return {'spaceId': 'sp1', 'companies': COMPANIES}
    if method == 'POST' and path == '/spaces/sp1/companies':
        COMPANIES.append(body['company'])
        return {'company': body['company']}
    if method == 'PATCH' and path.startswith('/companies/'):
        cid = path.rsplit('/', 1)[-1]
        old = next((c for c in COMPANIES if c.get('id') == cid), None)
        if old:
            old.update(body['company'])
        return {'company': body['company']}
    raise AssertionError((method, path))


A._http = fake_http
A._tok = {'value': '', 'exp': 0}
A._space = {'value': '', 'exp': 0}

# 1) новая компания
r = A.push_client('7805694717')
assert r['ok'] and r['created'] and r['id'] == 'bot-client-7805694717', r
c = COMPANIES[0]
assert c['spaceId'] == 'sp1' and c['roles'] == ['customer'], c
assert c['name'] == 'ООО «АС-НОВА»' and c['inn'] == '7805694717', c
assert c['bank']['bankAccount'] == '40702810890570000151' and c['bank']['bankBik'] == '044030790', c['bank']
assert c['postalAddress'] == c['address'], c
assert not any(x[0] == 'POST' and x[1] == '/payments/calendar/bot/payments' for x in CALLS)

# 2) повтор: находим по ИНН, не дублируем; ручное название/банк не затираем
c['name'] = 'ООО «АС-НОВА» (вручную)'
c['roles'] = ['customer', 'carrier']
CALLS.clear()
r = A.push_client('7805694717')
assert r['ok'] and not r['created'], r
assert len(COMPANIES) == 1
patched = COMPANIES[0]
assert patched['name'] == 'ООО «АС-НОВА» (вручную)', patched
assert 'customer' in patched['roles'] and 'carrier' in patched['roles'], patched['roles']

# 3) невалидный ИНН и пустое имя не уходят
assert A.push_client('123')['why'] == 'bad_inn'
assert A.push_client('9999999999')['why'] == 'no_client'

print('test_armada_sync_clients OK')
