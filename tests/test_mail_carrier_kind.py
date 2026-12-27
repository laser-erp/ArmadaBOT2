"""27.12.2026: «Данные перевозчика» (Re: ответ Светланы) — не заявка, даже если нейросеть вернула work.
Проверяем правило по теме/вложению и что разбор письма не создаёт заявку. Запуск: python tests/test_mail_carrier_kind.py"""
import asyncio
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(DATABASE_URL='postgresql+asyncpg://u:p@localhost/x', GS_macros='', GS_table='', admin=[1],
                    bot_api='123:ABC', employees=[], host='', name='', password='', port='', token='', user='',
                    IMAP_USER='info@armada.sx', IMAP_PASSWORD='x', SMTP_USER='buh@armada.sx', SMTP_PASSWORD='y')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_store, zayavka_store as store  # noqa: E402
store.BASE = tempfile.mkdtemp(); bank_store.BASE = tempfile.mkdtemp()
bank_store._to_sheet = lambda *a: None
from utils import pay_cal  # noqa: E402
pay_cal.push = lambda *a, **k: None
import handlers.admin.mail_watch as mw  # noqa: E402
mw.DIR = tempfile.mkdtemp()
import utils.learn_log as ll  # noqa: E402
ll.note = lambda *a, **k: None  # журнал бота в тесте не пишем
from utils import mail_kind as mk  # noqa: E402

LLM_CALLS = []
mk._llm = lambda letter: LLM_CALLS.append(letter.get('subject')) or {'kind': 'work'}  # модель якобы говорит work
bank_store.save('clients', {'7801234567': {'email': 'svet_dzhalaya@mail.ru'}})  # адрес заказчика известен

FILE_SEQ = [0]


def attach(name='Данные перевозчика.pdf'):
    FILE_SEQ[0] += 1
    path = os.path.join(mw.DIR, f'f{FILE_SEQ[0]}.pdf')
    with open(path, 'wb') as f:
        f.write(b'%PDF-1.4 test')
    return (name, path)


SV = {'from': 'Светлана <svet_dzhalaya@mail.ru>', 'subject': 'Re: Данные перевозчика ООО «АРМАДА» — водитель Наволоцкий Е.Н.',
      'files': [attach()], 'message_id': '<svet@mail.ru>', 'body': 'Загрузка 1: 000,0 (Девять тысяч) руб. без НДС',
      'reply_to': 'svet_dzhalaya@mail.ru', 'in_reply_to': '<info@armada.sx>'}

info = mk.classify(SV)
assert info['kind'] == 'docs' and info['who'] == 'Данные перевозчика', info
assert LLM_CALLS == [], 'правило по теме должно сработать раньше нейросети'
assert mk.text_for(SV, info).startswith('📄 Данные перевозчика: «Re: Данные перевозчика'), mk.text_for(SV, info)
SENT = []


class Adm:
    async def answer(self, text, **kw):
        SENT.append(text)


assert asyncio.run(mk.handle(Adm(), SV)) is True
assert SENT and SENT[0].startswith('📄 Данные перевозчика'), SENT

# Вложение «Данные перевозчика» без темы — тоже документ; обычная заявка того же заказчика — work.
att = {'from': 'x@y.ru', 'subject': 'Re: заявка на перевозку', 'files': [attach()], 'body': ''}
assert mk.classify(att)['kind'] == 'docs'
req = {'from': 'Светлана <svet_dzhalaya@mail.ru>', 'subject': 'Заявка на 28.12', 'files': [attach('Заявка.pdf')], 'body': ''}
assert mk.classify(req)['kind'] == 'work'


class Bot:
    def __init__(self):
        self.sent, self.docs = [], []

    async def send_message(self, chat, text, **kw):
        self.sent.append((chat, text))

    async def send_document(self, chat, doc, caption=''):
        self.docs.append((chat, getattr(doc, 'filename', ''), caption))


async def main():
    bot = Bot()
    await mw._one(bot, SV, 'info@armada.sx')  # письмо из почты: вид docs, парсер заявки не запускается
    assert any('📄 Данные перевозчика' in t for _, t in bot.sent), bot.sent
    assert not any('Новая заявка из почты' in t for _, t in bot.sent), bot.sent
    assert not os.listdir(store.BASE), 'заявка из «Данных перевозчика» не создаётся'
    assert bot.docs, 'файл документа отправлен в чат'
    print('OK')


asyncio.run(main())
