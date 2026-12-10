"""1.12: чек Почты заказчику — только при условии «по фото/корешку», письмо с треком, «Получение» = сегодня."""
import asyncio
import datetime
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.modules.setdefault('config', types.SimpleNamespace(admin=[1]))
import importlib.util  # noqa: E402
spec = importlib.util.spec_from_file_location('receipt_send', os.path.join(ROOT, 'handlers', 'admin', 'receipt_send.py'))
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)

img = os.path.join(tempfile.mkdtemp(), 'chek.jpg')
open(img, 'wb').write(b'jpg')
rs._row_info = lambda row: ('1-2 дня на карту по факту фото ТТН и корешку об отправке оригиналов по почте РФ', '17')


async def run_now(fn, *a):
    return fn(*a)
rs.run = run_now
text, markup = asyncio.run(rs.offer(28, {'img': img}))
assert 'срок оплаты' in text and markup.inline_keyboard[0][0].callback_data == 'rcs_28_17'
rs._row_info = lambda row: ('Заявка: 5 б/д по оригиналам', '16')
assert asyncio.run(rs.offer(27, {'img': img})) is None  # по оригиналам — срок от получения письма, не от чека
sent, puts = [], []
sys.modules['utils.mailer'] = types.SimpleNamespace(send=lambda *a: sent.append(a))
sys.modules['gs.pay_calendar'] = types.SimpleNamespace(put=lambda row, what, v: puts.append((row, what, v)))
import utils, gs  # noqa: E401,E402
utils.mailer = sys.modules['utils.mailer']
gs.pay_calendar = sys.modules['gs.pay_calendar']
day = rs.send({'row': 28, 'img': img, 'track': '19435556029999'},
              {'to': 'mail.raketa@yandex.ru', 'subject': 'Данные перевозчика', 'message_id': '<m1>', 'box': 'info'})
to, subject, body, att = sent[0][:4]
assert to == 'mail.raketa@yandex.ru' and subject == 'Re: Данные перевозчика' and '19435556029999' in body
assert att[0][0] == 'Chek_Pochta_19435556029999.jpg' and puts == [(28, 'got', datetime.date.today())] and day
print('OK')
