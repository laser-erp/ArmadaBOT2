"""16.12 (Евгений: «бот отправлял Мирончуку, что письма прибыли в отделение?» → «1, 2»): авто-письмо заказчику
при статусе «прибыло в место вручения / ожидает адресата»; отдельно — письмо Мирончуку по №85/№86/№88.
Проверяем: текст письма (трек, отделение 197348 с адресом), отправка на уверенный адрес, пометки
(track_arrive, календарь O), уведомление админу. Запуск: python tests/test_track_arrive.py"""
import asyncio
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='', TOCHKA_JWT='x')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)

from utils import bank_store  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()

from handlers.admin import track_arrive as ta  # noqa: E402

MAIL = []
import utils.mailer as mailer  # noqa: E402
mailer.send = lambda *a, **k: MAIL.append((a, k))

# 1) текст письма: трек, отделение 197348 и его адрес
intro, items, outro, text = ta.body('80204028171056', '197348')
assert 'прибыло в отделение' in intro and '197348' in intro and 'Богатырский' in intro, intro
assert items == ['Трек-номер: 80204028171056']
assert 'pochta.ru/tracking#80204028171056' in outro

# 2) одно письмо на несколько отправлений (№85/№86/№88 Мирончуку)
intro, items, outro, text = ta.body_many([('Счёт №85 (9 800 ₽)', '80204028171056'),
                                          ('Счёт №86 (7 200 ₽)', '80204028171063'),
                                          ('Счёт №88 (10 000 ₽)', '80204028171087')], '197348')
assert 'прибыли в отделение' in intro and '197348' in intro and 'Богатырский' in intro, intro
assert len(items) == 3 and 'Счёт №85' in items[0] and '80204028171087' in items[2], items
assert all('pochta.ru/tracking#' in x for x in items) is False and 'pochta.ru/tracking#80204028171087' in outro

# 3) send_many: адрес из заявки, письмо ушло, пометки в track_arrive и календаре
marks = []
ta._index = lambda t: '197348'
ta._mark = lambda tids, track, to, index='': marks.append((tids, track, to, index))
import handlers.admin.order_docs as od  # noqa: E402
od.options = lambda tid: [{'to': 'k79812039101@yandex.ru', 'why': 'откуда пришла заявка', 'box': 'info@armada.sx', 'subject': ''},
                          {'to': 'mail.raketa@yandex.ru', 'why': 'недавно писал', 'box': 'info@armada.sx', 'subject': 'Re: x'}]
import utils.mail_sign as ms  # noqa: E402
ms.info_text = lambda: 'подпись'; ms.text = lambda: 'подпись'
import utils.company as comp  # noqa: E402
comp.get = lambda k: 'ООО «АРМАДА»'
MAIL.clear()
to, index = ta.send_many([(21, '80204028171056', 'Счёт №85 (9 800 ₽)'),
                          (22, '80204028171063', 'Счёт №86 (7 200 ₽)'),
                          (24, '80204028171087', 'Счёт №88 (10 000 ₽)')])
assert to == 'k79812039101@yandex.ru' and index == '197348', (to, index)
assert len(MAIL) == 1, MAIL
args, kw = MAIL[0]
assert args[0] == 'k79812039101@yandex.ru' and 'ждут в отделении' in args[1], args[:2]
assert 'Богатырский' in args[2] and '80204028171087' in args[2], args[2][:200]
assert marks == [([21], '80204028171056', 'k79812039101@yandex.ru', '197348'),
                 ([22], '80204028171063', 'k79812039101@yandex.ru', '197348'),
                 ([24], '80204028171087', 'k79812039101@yandex.ru', '197348')], marks

# 4) notify: письмо ушло → админу сообщение; track_arrive = sent:<адрес>
def fake_send(tid, track):  # как настоящий send: помечает track_arrive и возвращает адрес
    arrived = bank_store.load('track_arrive')
    arrived[track] = 'sent:k79812039101@yandex.ru'
    bank_store.save('track_arrive', arrived)
    return 'k79812039101@yandex.ru'


ta.send = fake_send
import handlers.admin.receipt_send as rs  # noqa: E402
rs._row_info = lambda row: ('Счёт №85', 21)


class Bot:
    def __init__(self): self.sent = []
    async def send_message(self, a, text): self.sent.append((a, text))


bot = Bot()
asyncio.run(ta.notify(bot, [1], 31, 'ИП Мирончук', '80204028171056', 'Прибыло в место вручения'))
assert bot.sent and 'Заказчику ушло письмо на k79812039101@yandex.ru' in bot.sent[0][1], bot.sent
assert (bank_store.load('track_arrive') or {}).get('80204028171056') == 'sent:k79812039101@yandex.ru'
# нет уверенного адреса → админу «сообщите сами», track_arrive = no_address
ta.send = lambda tid, track: None
bot2 = Bot()
asyncio.run(ta.notify(bot2, [1], 31, 'ИП Мирончук', '80204028171094', 'Прибыло в место вручения'))
assert 'Почты заказчика не знаю' in bot2.sent[0][1], bot2.sent
assert (bank_store.load('track_arrive') or {}).get('80204028171094') == 'no_address'
print('ok: авто-письмо «письмо ждёт в отделении» (трек, отделение 197348 + адрес), send_many, пометки')
