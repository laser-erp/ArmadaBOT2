"""✉️ Почтовый адрес для оригиналов (1.12): сначала ищем в старых заявках, спрашиваем только если нигде нет;
ответ заказчика → адрес в карточку. Формы адреса — как в настоящих заявках на сервере (ДИАГ diag-post-addr 1.12).
Запуск: python tests/test_post_addr.py"""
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
from utils.zayavka_req import from_zayavki, lack_line
from handlers.admin import post_addr

c = requisites.contacts
# «Почтовый и фактический адрес» — раньше не понимал
assert c('ИНН 7800000001 Юридический адрес: 198260, СПб, ул. Корзуна, 1 Почтовый и фактический адрес: 198260, '
         'ГОРОД САНКТ-ПЕТЕРБУРГ, УЛИЦА БУРЦЕВА, ДОМ 23, ОФИС 2 ИНН/КПП 7800000001/780501001')['post_address'] == \
    '198260, ГОРОД САНКТ-ПЕТЕРБУРГ, УЛИЦА БУРЦЕВА, ДОМ 23, ОФИС 2'
assert c('Юр. И почтовый адрес: 198096, Г.САНКТ-ПЕТЕРБУРГ, ДОР НА ТУРУХТАННЫЕ ОСТРОВА, Д. 5 ИНН/КПП 1')['post_address'] \
    .startswith('198096, Г.САНКТ-ПЕТЕРБУРГ')
assert c('Почтовый адрес: 197348, Санкт-Петербург, Богатырский проспект, дом 12 (для ИП) Курьерами не принимаем')[
    'post_address'] == '197348, Санкт-Петербург, Богатырский проспект, дом 12 (для ИП)'
# свой адрес (Цветочная) — не адрес заказчика; адрес до «Заказчик:» не тянет хвост
assert 'post_address' not in c('Перевозчик ООО АРМАДА Юридический адрес/Почтовый адрес: 196006, СПб, ул. Цветочная, д.6 ИНН 1')
assert c('Почтовый адресРеспублика Калмыкия г. Лагань ул. Садовая 58 В Заказчик: ООО Х')['post_address'] == \
    'Республика Калмыкия г. Лагань ул. Садовая 58 В'
assert 'post_address' not in c('по фото ТТН и корешку об отправке оригиналов по почте РФ (трек номер обязателен)')

# старая заявка с адресом — в карточку, кнопку не показываем
z = store.new(); store.save(z, text='Почтовый адрес: 197348, СПб, Богатырский пр., д. 12 Тел. 1', fields={'inn': '781100000001'})
assert post_addr.need('781100000001') is False
assert bank_store.client('781100000001')['post_address'] == '197348, СПб, Богатырский пр., д. 12'
assert 'почтовый адрес' not in lack_line('781100000001', 'ИП Х')
# как у «Ракеты»: адреса нигде нет — кнопка есть
z = store.new(); store.save(z, text='корешку об отправке оригиналов по почте РФ', fields={'inn': '9700000002'})
assert post_addr.need('9700000002') is True
assert post_addr.button('9700000002', '17').callback_data == 'pa_9700000002_17'

# ответ заказчика на наш запрос → адрес в карточку
bank_store.save_client('9700000002', req={'legalAddress': '119530, г. Москва, Очаковское ш., 1'})
bank_store.save('mail_sent', {'<a1@armada.sx>': {'to': 'x@raketa.ru', 'post_addr_inn': '9700000002'}})
assert post_addr.on_reply({'in_reply_to': '<zz@other>', 'body': '123456, Москва'}) == ''  # не наш запрос
out = post_addr.on_reply({'in_reply_to': '<a1@armada.sx>', 'body': 'Добрый день!\nПрисылайте: 119361, г. Москва, '
                          'ул. Озёрная, д. 5, офис 3, получатель Иванова\n\nС уважением, Зоя'})
assert bank_store.client('9700000002')['post_address'] == '119361, г. Москва, ул. Озёрная, д. 5, офис 3, получатель Иванова', out
assert post_addr.asked({'in_reply_to': '<a1@armada.sx>'}) and not post_addr.asked({'in_reply_to': '<zz@x>'})
assert '📮' in out and post_addr.need('9700000002') is False
bank_store.save_client('9700000003', req={'legalAddress': '101000, Москва, Мясницкая, 1'})
assert post_addr.parse('Да, на юридический', '9700000003') == '101000, Москва, Мясницкая, 1'
assert post_addr.parse('Не на юридический, позже пришлём', '9700000003') == ''
# карточка заказа: заявка привязана к заказу №17, адреса нет — кнопка с номером заказа
z = store.new(); store.save(z, text='без адреса', fields={'inn': '9700000004'}, track_id=17)
assert post_addr.for_order(17) == '9700000004' and post_addr.for_order(99) == ''
from aiogram.types import InlineKeyboardMarkup
assert post_addr.add(InlineKeyboardMarkup(), '9700000004', 17).inline_keyboard[0][0].callback_data == 'pa_9700000004_17'
print('OK')
