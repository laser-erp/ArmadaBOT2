"""1.12: заказное письмо с описью через API «Почта Бизнес» — заголовки, порядок вызовов, тело заказа. Без сети.
Запуск: python tests/test_pochta_otpravka.py"""
import base64
import os
import sys
import tempfile
import types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import pochta_otpravka as po  # noqa: E402

po.PATH = os.path.join(tempfile.mkdtemp(), 'k.json'); import utils.pochta_letters as pl; pl.LETTERS = os.path.join(tempfile.mkdtemp(), 'l.json')
assert not po.ready()
po.save(token='TOK'); po.save(login='a@b.ru'); po.save(password='p:w'); po.save(ops='194355')  # по одному, как в боте
assert po.load() == {'token': 'TOK', 'login': 'a@b.ru', 'password': 'p:w', 'ops': '194355'}, po.load()
assert po.ready() and oct(os.stat(po.PATH).st_mode)[-3:] == '600'
CALLS = []
ADDR = {'id': '1', 'address-type': 'DEFAULT', 'index': '191002', 'region': 'г Санкт-Петербург', 'place': 'г Санкт-Петербург',
        'street': 'наб Реки Фонтанки', 'house': '90', 'corpus': '8', 'quality-code': 'GOOD', 'validation-code': 'VALIDATED'}


def request(method, url, headers=None, timeout=None, **kw):
    CALLS.append((method, url.replace(po.URL, ''), kw, headers))
    path = url.replace(po.URL, '')
    data = {'/1.0/clean/address': [ADDR], '/1.0/user/backlog': {'result-ids': [555]}, '/1.0/batch/42/checkin': {'f103-sent': True},
            '/1.0/shipment/555': {'barcode': '19435556099999', 'ground-rate-with-vat': 13054}}.get(path.split('?')[0], {'batches': [{'batch-name': '42'}]})
    return types.SimpleNamespace(status_code=200, json=lambda: data, content=b'%PDF', text='')


sys.modules['requests'] = types.SimpleNamespace(request=request)
res = po.create_letter('ООО «Ракета»', '191002, Санкт-Петербург, наб. реки Фонтанки, д. 90, к. 8', 'armada-17')
assert res == {'id': 555, 'track': '19435556099999', 'batch': '42', 'pdf': b'%PDF', 'index': '191002', 'f103': True,
               'checkin': True, 'f103pdf': b'%PDF', 'errors': [], 'pay': 'ONLINE_PAYMENT_MARK', 'refused': [], 'cost': 130.54}, res  # 8.12: «Знак онлайн оплаты» первым
assert [c[0] + ' ' + c[1].split('?')[0] for c in CALLS] == ['POST /1.0/clean/address', 'PUT /1.0/user/backlog',
                                                           'POST /1.0/user/shipment', 'GET /1.0/shipment/555',
                                                           'POST /1.0/batch/42/checkin', 'GET /1.0/forms/42/f103pdf',
                                                           'GET /1.0/forms/555/forms'], CALLS
assert 'use-online-balance=true' in CALLS[2][1] and CALLS[4][2]['params'] == {'useOnlineBalance': 'true'}
assert po.letter('armada-17') == {'id': 555, 'track': '19435556099999', 'batch': '42'}
h = CALLS[0][3]
assert h['Authorization'] == 'AccessToken TOK' and h['X-User-Authorization'] == 'Basic ' + base64.b64encode(b'a@b.ru:p:w').decode()
order = CALLS[1][2]['json'][0]
assert order['mail-category'] == 'ORDERED' and order['mail-type'] == 'LETTER' and 'inventory' not in order
assert order['index-to'] == 191002 and order['street-to'] == 'наб Реки Фонтанки' and order['corpus-to'] == '8'
assert order['payment-method'] == 'ONLINE_PAYMENT_MARK' and order['envelope-type'] == 'C4' and order['postoffice-code'] == '194355' and order['recipient-name'] == 'ООО «Ракета»' and order['mail-direct'] == 643
ADDR['quality-code'] = 'UNDEF_01'
try:
    po.normalize('чепуха')
    raise AssertionError('плохой адрес не должен пройти')
except ValueError as e:
    assert 'не признала' in str(e)
a = {'index': '197198', 'region': 'г Санкт-Петербург', 'place': 'г Санкт-Петербург', 'street': 'ул Большая Пушкарская',
     'house': '10', 'letter': 'В'}
full = '197198, г.Санкт-Петербург, вн.тер.г. МО Введенский, ул.Большая Пушкарская, д.10 литера В, помещ.8-Н'
assert po.pretty(a) == '197198, г Санкт-Петербург, ул Большая Пушкарская, д. 10, лит. В', po.pretty(a)
assert po.lost(full, a) == ['помещение/офис'] and po.lost(full, {**a, 'room': '8-Н'}) == []
assert po.extra(full, a) == {'room': '8-Н'}, po.extra(full, a)
body = po.order_body('ООО «Геотехнология»', a, 'armada-16', original=full)
assert body['room-to'] == '8-Н' and body['letter-to'] == 'В' and body['house-to'] == '10', body
inv = po.order_body('X', a, 'n', inventory=po.DOCS)
assert inv['inventory'] is True and [i['description'] for i in inv['goods']['items']] == list(po.DOCS)
assert 'goods' not in body and 'inventory' not in body
geo = {'index': '197198', 'region': 'г Санкт-Петербург', 'place': 'г Санкт-Петербург', 'street': 'ул Большая Пушкарская',
       'house': '10', 'letter': 'литера В', 'office': 'пом. 8-Н'}
assert po.pretty(geo) == '197198, г Санкт-Петербург, ул Большая Пушкарская, д. 10, литера В, пом. 8-Н', po.pretty(geo)
# Ф103 не ушла по e-mail (f103-sent false, без ошибки) — партия оформлена: Ф103 PDF есть, предупреждения нет
po.save(token='TOK')
def req2(method, url, headers=None, timeout=None, **kw):
    data = {'f103-sent': False} if 'checkin' in url else {}
    return types.SimpleNamespace(status_code=200, json=lambda: data, content=b'%PDF', text='')
sys.modules['requests'] = types.SimpleNamespace(request=req2)
r2 = po.finish(1, '1')
assert r2['checkin'] and r2['f103pdf'] == b'%PDF' and r2['errors'] == [], r2
print('OK')

# 3.12: Почта отклонила способ оплаты → следующий из PAYS
BAD = {'errors': [{'error-codes': [{'code': 'ILLEGAL_PAYMENT_METHOD'}], 'position': 0}]}
TRY = []


def request2(method, url, headers=None, timeout=None, **kw):
    path = url.replace(po.URL, '').split('?')[0]
    if path == '/1.0/user/backlog':
        TRY.append(kw['json'][0]['payment-method'])
        data = BAD if len(TRY) == 1 else {'result-ids': [555]}
    else:
        return request(method, url, headers, timeout, **kw)
    return types.SimpleNamespace(status_code=200, json=lambda: data, content=b'', text='')


ADDR['quality-code'] = 'GOOD'
sys.modules['requests'] = types.SimpleNamespace(request=request2)
r3 = po.create_letter('X', '191002, Санкт-Петербург, наб. реки Фонтанки, д. 90, к. 8', 'armada-16')
assert r3['id'] == 555 and TRY == ['ONLINE_PAYMENT_MARK', 'CASHLESS'], TRY
assert r3['pay'] == 'CASHLESS' and 'ONLINE_PAYMENT_MARK' in r3['refused'][0] and 'ILLEGAL_PAYMENT_METHOD' in r3['refused'][0], r3['refused']  # причина — админу
print('ok')
