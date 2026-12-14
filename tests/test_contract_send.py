"""📄 Договор на согласование из бота (14.12): кнопка в карточке заявки, /dogovor, письмо с PDF в фирменном стиле.
Почта и отправка — заглушки (реальных писем не шлём). Запуск: python tests/test_contract_send.py"""
import asyncio
import json
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(DATABASE_URL='postgresql+asyncpg://u:p@localhost/x', GS_macros='', GS_table='', admin=[1],
                    bot_api='123:ABC', employees=[], host='', name='', password='', port='', token='', user='',
                    IMAP_USER='info@armada.sx', IMAP_PASSWORD='x', SMTP_USER='buh@armada.sx', SMTP_PASSWORD='x')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_store  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
bank_store._to_sheet = lambda *a: None
bank_store.refresh_client = lambda inn, name='': bank_store.client(inn)
from utils import mail_sign  # noqa: E402
mail_sign.info_text = lambda: 'С уважением,\nООО «АРМАДА»'
from handlers.admin import contract_send  # noqa: E402
from aiogram.types import InlineKeyboardMarkup  # noqa: E402

contract_send.DIR = tempfile.mkdtemp()
INN = '7814717600'
bank_store.save_client(INN, email='dir@artdecor-spb.ru', name='ООО "АртДекор"')
with open(os.path.join(contract_send.DIR, INN + '.json'), 'w', encoding='utf-8') as f:
    json.dump({'subject': 'Договор перевозки грузов', 'number': 'б/н', 'date': '2026-12-14',
               'valid_until': '2027-12-14', 'payment': '4 банковских дня с даты окончания перевозки',
               'pdf': INN + '.pdf', 'file': 'Dogovor_ArtDekor_bn_14.12.2026.pdf'}, f, ensure_ascii=False)
with open(os.path.join(contract_send.DIR, INN + '.pdf'), 'wb') as f:
    f.write(b'%PDF-1.4 test')

sent = []
contract_send.mailer.send = lambda to, subject, body, files, reply_to_id='', parts=None, sign=None, box='buh': (
    sent.append({'to': to, 'subject': subject, 'body': body, 'files': files, 'parts': parts, 'sign': sign, 'box': box})
    or '<mid@test>')


class Msg:
    def __init__(self, text='', args=''):
        self.text = text
        self._args = args
        self.from_user = types.SimpleNamespace(id=1)
        self.out = []

    async def answer(self, text, reply_markup=None):
        self.out.append((text, reply_markup))

    async def edit_reply_markup(self, reply_markup=None):
        pass

    def get_args(self):
        return self._args


def Q(data):
    return types.SimpleNamespace(data=data, message=Msg(), from_user=types.SimpleNamespace(id=1))


# 1) кнопка появляется в карточке заявки, когда есть договор и почта
m = contract_send.add(InlineKeyboardMarkup(), INN)
btns = [b.callback_data for row in m.inline_keyboard for b in row]
assert 'cs_' + INN in btns, btns
no_contract = contract_send.add(InlineKeyboardMarkup(), '9999999999')
assert not no_contract.inline_keyboard, 'без договора кнопки нет'

# 2) письмо: тема, PDF во вложении, фирменный HTML (parts), от info@
to, subj, mid = contract_send.send(INN)
assert to == 'dir@artdecor-spb.ru', to
assert subj == 'Договор перевозки грузов № б/н от 14.12.2026 — на согласование', subj
assert len(sent) == 1, sent
s = sent[0]
assert s['to'] == 'dir@artdecor-spb.ru' and s['box'] == 'info'
assert s['files'] and s['files'][0][0].endswith('.pdf') and s['files'][0][1].startswith(b'%PDF'), s['files']
assert s['parts'] and 'на согласование' in s['parts'][0] and s['parts'][1], s['parts']
items_all = ' '.join(s['parts'][1])
assert '4 банковских дня' in items_all and '14.12.2027' in items_all, s['parts'][1]
assert 'Согласовано' in s['parts'][0]
assert contract_send.bank_store.load('contracts_sent')[INN]['to'] == 'dir@artdecor-spb.ru'

# 3) кнопка «📄 Отправить договор» → отправляет и отвечает админу
msg = Msg()
q = types.SimpleNamespace(data='cs_' + INN, message=msg, from_user=types.SimpleNamespace(id=1))
asyncio.get_event_loop().run_until_complete(contract_send.open_cb(q))
assert len(sent) == 2, len(sent)
joined = '\n'.join(t for t, _ in msg.out)
assert 'Договор отправлен на согласование' in joined and 'dir@artdecor-spb.ru' in joined, joined

# 4) /dogovor — список с кнопкой; /dogovor 7814717600 — только АртДекор
msg2 = Msg(args='')
asyncio.get_event_loop().run_until_complete(contract_send.cmd(msg2))
kb = msg2.out[0][1]
assert kb and kb.inline_keyboard and kb.inline_keyboard[0][0].callback_data == 'cs_' + INN
msg3 = Msg(args='7814717600')
asyncio.get_event_loop().run_until_complete(contract_send.cmd(msg3))
assert msg3.out and 'Кому отправить договор' in msg3.out[0][0]

# 5) нет почты — не отправляем, говорим что делать
bank_store.save_client('7814717601', email='', name='Без почты')
with open(os.path.join(contract_send.DIR, '7814717601.json'), 'w', encoding='utf-8') as f:
    json.dump({'date': '2026-12-14', 'pdf': INN + '.pdf'}, f, ensure_ascii=False)
msg4 = Msg()
asyncio.get_event_loop().run_until_complete(contract_send.open_cb(
    types.SimpleNamespace(data='cs_7814717601', message=msg4, from_user=types.SimpleNamespace(id=1))))
assert 'не указана почта' in msg4.out[0][0], msg4.out

print('test_contract_send: OK')
