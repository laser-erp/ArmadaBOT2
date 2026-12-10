"""7.12: документы в мессенджеры — себе («📲 Файлы сюда») и заказчику в Telegram/MAX по ссылке-приглашению.
Без сети. Запуск: python tests/test_doc_share.py"""
import asyncio
import os
import sys
import tempfile
import types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_store, customer_chat as cc  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
from handlers.admin import doc_share as ds  # noqa: E402
from utils import zayavka_queue as zq  # noqa: E402

os.chdir(tempfile.mkdtemp())
os.makedirs('files/17')
open('files/17/a.jpg', 'wb').write(b'jpg')
zq.for_track = lambda tid: ('z1', {'fields': {'inn': '7807039055'}})
title, got, inn = ds.files('od', '17')
assert inn == '7807039055' and got == [('Заказ 17 — документ 1.jpg', b'jpg')], got
assert [b.callback_data for b in ds.buttons('od', '17')] == ['dsh_h_od_17', 'dsh_c_od_17']
assert cc.links('7807039055', 'armada_bot', 'armada') == [('Telegram', 'https://t.me/armada_bot?start=c_7807039055'),
                                                        ('MAX', 'https://max.ru/armada?start=c_7807039055')]
SENT = []


class Bot:
    async def send_message(self, to, text, **kw):
        SENT.append(('msg', to, text))

    async def send_document(self, to, f, **kw):
        SENT.append(('doc', to, f.filename))

    async def get_me(self):
        return types.SimpleNamespace(username='armada_bot')


class Msg:
    def __init__(self, args='', uid=77):
        self.bot, self._a = Bot(), args
        self.from_user = types.SimpleNamespace(id=uid, full_name='Мария, логист')
        self.text, self.caption, self.document, self.photo = 'Когда оплата?', None, None, None

    def get_args(self):
        return self._a

    async def answer(self, text, **kw):
        SENT.append(('ans', text))


async def run(f, *a):
    return f(*a)
ds.run = run
q = types.SimpleNamespace(data='dsh_c_od_17', message=Msg(), bot=Bot())
asyncio.run(ds.to_customer(q))  # заказчик ещё не в чате — ссылки-приглашения
assert any('start=c_7807039055' in x[-1] for x in SENT if x[0] == 'ans'), SENT
SENT.clear()
asyncio.run(ds.start_link(Msg('c_7807039055')))  # заказчик открыл ссылку
assert cc.chats('7807039055') == [77] and cc.inn_of(77) == '7807039055'
assert any(x[0] == 'msg' and x[1] == 1 for x in SENT)
SENT.clear()
asyncio.run(ds.to_customer(q))  # теперь — файлы ему
assert ('doc', 77, 'Заказ 17 — документ 1.jpg') in SENT and any('Отправил заказчику' in x[-1] for x in SENT), SENT
SENT.clear()
asyncio.run(ds.from_customer(Msg()))  # заказчик написал боту → директору
assert any(x[0] == 'msg' and x[1] == 1 and 'Когда оплата?' in x[2] for x in SENT), SENT
print('OK')
