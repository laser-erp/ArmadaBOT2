"""✉️ Запросить реквизиты (9.12): текст письма по тому, чего не хватает; ответ текстом → карточка заказчика.
Запуск: python tests/test_req_ask.py"""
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
from utils import bank_store, zayavka_store as store
store.BASE = tempfile.mkdtemp(); bank_store.BASE = tempfile.mkdtemp()
bank_store._to_sheet = lambda *a: None
bank_store.refresh_client = lambda inn, name='': bank_store.client(inn)
from utils.zayavka_req import lack_list
from handlers.admin import req_ask
from aiogram.types import InlineKeyboardMarkup

INN = '6673218065'
lack = lack_list(INN, 'ООО ПКФ «Метпром-Урал»')
assert 'р/с и БИК' in lack and 'юр. адрес' in lack, lack
intro, items, outro, text = req_ask.body(lack)
assert 'расчётный счёт и БИК банка' in items and '— юридический адрес' in text and 'карточку организации' in intro, text
assert req_ask.body([])[1][0].startswith('карточка организации')

m = req_ask.add(InlineKeyboardMarkup(), 'ZID', INN, 'ООО ПКФ')
assert [b.callback_data for r in m.inline_keyboard for b in r] == ['rq_ZID'], m
bank_store.save_client(INN, req={'kpp': '667801001', 'legalAddress': 'x', 'accountId': '40702810100000000001/044525104'},
                       post_address='623700, Свердловская обл.', email='a@b.ru')
assert not lack_list(INN) and not req_ask.add(InlineKeyboardMarkup(), 'ZID', INN).inline_keyboard  # всё есть — кнопки нет

# ответ текстом: р/с, БИК, адрес
INN2 = '7801234567'
bank_store.save_client(INN2, name='ООО Ромашка')
sent = bank_store.load('mail_sent'); sent['<q1@x>'] = {'req_inn': INN2, 'to': 'a@r.ru'}; bank_store.save('mail_sent', sent)
letter = {'in_reply_to': '<q1@x>', 'body': 'Заказчик: ООО Ромашка ИНН 7801234567 КПП 780101001 Расчётный счёт 40702810900000001234 '
                                          'БИК 044030653 Юридический адрес: 190000, г. Санкт-Петербург, ул. Мира, 1 e-mail: buh@romashka.ru'}
assert req_ask.asked(letter)
res = req_ask.on_reply(letter)
c = bank_store.client(INN2)
assert c['req'].get('accountId') == '40702810900000001234/044030653' and c['req'].get('kpp') == '780101001', c
assert c.get('email') == 'buh@romashka.ru' and 'Записал' in res, (c, res)
assert not req_ask.on_reply({'in_reply_to': '<другое>', 'body': 'x'})
# из экрана «Счёт / акт» (по ИНН): берём последнюю заявку этого заказчика из почты
z = store.new()
store.save(z, fields={'inn': INN2, 'customer': 'ООО Ромашка'}, mail_reply_to='log@romashka.ru', mail_subject='Re: заявка',
           mail_message_id='<m1@x>', mail_box='info@armada.sx')
zid, meta, opts = req_ask._opts_inn(INN2)
assert zid == z and [o['to'] for o in opts] == ['buh@romashka.ru', 'log@romashka.ru'], (zid, opts)
assert req_ask._opts_inn('0000000000') == ('', {}, [])
print('OK')
