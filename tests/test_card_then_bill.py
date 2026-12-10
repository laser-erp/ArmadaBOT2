"""9.12: карточка заказчика записана → бот сразу предлагает выставить счёт/акт по его заказу (раньше — только «Они пойдут в счёт и акт»,
без кнопок). Запуск: python tests/test_card_then_bill.py"""
import asyncio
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
from handlers.admin import bank_card, bank_docs, bank_pick

INN = '6673218065'
a = store.new(); store.save(a, fields={'inn': INN, 'load': 'СПб, Рабочая 7'}, sent=True)
b = store.new(); store.save(b, fields={'inn': '7801234567', 'load': 'Х'}, sent=True)     # чужой заказчик
c = store.new(); store.save(c, fields={'inn': INN, 'load': 'Старая'}, sent=True, replaced_by='x')  # заменена
assert bank_pick.pending_zid(INN) == a, bank_pick.pending_zid(INN)
docs = bank_store.load('docs'); docs[a] = {'bill': True}; bank_store.save('docs', docs)
assert bank_pick.pending_zid(INN) == ''  # счёт уже есть
docs[a] = {}; bank_store.save('docs', docs)

SHOWN = []


async def menu(message, key, head=''):
    SHOWN.append((key, head))


bank_docs.menu = menu


class Msg:
    SENT = []

    async def answer(self, text, **kw): self.SENT.append(text)


CARD = '''КАРТА ПАРТНЕРА
Сокращенное наименование | ООО ПКФ «Метпром-Урал»
Юридический и почтовый адрес | 623700, Свердловская область, г. Березовский, тер. Южная промзона, зд.14
ИНН | 6673218065
КПП | 667801001
Расчетный счет | 40702810410001608259
БИК | 044525974
Реквизиты банка | АО "ТБанк"'''
assert asyncio.run(bank_card.try_card(Msg(), CARD, {}))
assert SHOWN == [(a, '✅ Реквизиты записаны — можно выставлять.\n\n')], SHOWN
assert bank_store.client(INN)['req']['kpp'] == '667801001' and Msg.SENT and 'ООО ПКФ' in Msg.SENT[0], Msg.SENT
print('OK')
