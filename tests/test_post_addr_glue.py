"""10.12: почтовый адрес из карточки склеивался со вторым адресом («… к. 1 Фактический адрес: …»,
а также обратный порядок «Адрес фактический: …»). Почта такой адрес не признавала
(UNDEF_06/NOT_VALIDATED_HAS_ASSUMPTION) — письмо по заказу №23 не оформлялось, хотя сам адрес верный.
Теперь склейка не сохраняется, а уже сохранённая заменяется чистым адресом.
Запуск: python tests/test_post_addr_glue.py"""
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(DATABASE_URL='postgresql+asyncpg://u:p@localhost/x', GS_macros='', GS_table='', admin=[1],
                    bot_api='123:ABC', employees=[], host='', name='', password='', port='', token='', user='')
sys.modules['config'] = cfg
import gspread
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_store, zayavka_store as store, requisites
store.BASE = tempfile.mkdtemp(); bank_store.BASE = tempfile.mkdtemp()
bank_store._to_sheet = lambda *a: None
bank_store.refresh_client = lambda inn, name='': bank_store.client(inn)
from utils.zayavka_req import from_zayavki, remember

A = ('623700, Свердловская область, МО Березовский, г. Березовский, тер. Южная промзона, зд.14, к. 1')
c = requisites.contacts

# 1. обе подписи обрезаются — второй адрес в значение не попадает
assert c('Почтовый адрес: ' + A + '\nФактический адрес: ' + A)['post_address'] == A
assert c('Почтовый адрес: ' + A + '\nАдрес фактический: ' + A)['post_address'] == A

# 2. признак склейки
assert requisites.glued(A + ' Фактический адрес: ' + A)
assert requisites.glued(A + ' Адрес фактический: ' + A)
assert not requisites.glued(A)

# 3. сохранённая склейка заменяется чистым адресом (у Метпром-Урала в памяти осталась старая)
INN = '6673218065'
bank_store.save_client(INN, name='ООО ПКФ «Метпром-Урал»', post_address=A + ' Фактический адрес: ' + A)
remember('Почтовый адрес: ' + A + '\nФактический адрес: ' + A, {'inn': INN})
assert bank_store.client(INN)['post_address'] == A, bank_store.client(INN)

# 4. нормальный сохранённый адрес не затирается (админ мог поправить)
INN2 = '6673200000'
bank_store.save_client(INN2, post_address='197348, Санкт-Петербург, Богатырский пр., д. 12')
remember('Почтовый адрес: 190000, Санкт-Петербург, Невский пр., д. 1', {'inn': INN2})
assert bank_store.client(INN2)['post_address'].startswith('197348'), bank_store.client(INN2)

# 5. from_zayavki: склейку в памяти адресом не считаем — собираем заново из заявки
INN3 = '6673200001'
z = store.new(); store.save(z, text='Почтовый адрес: ' + A, fields={'inn': INN3})
bank_store.save_client(INN3, post_address=A + ' Фактический адрес: ' + A)
assert from_zayavki(INN3) == A, bank_store.client(INN3)

print('OK test_post_addr_glue')
