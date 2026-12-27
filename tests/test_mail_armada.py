"""27.12.2026: почта → Армада. POST /doc-intake/email мокается; вид/поля — из ответа, заявку бот сам не разбирает.
Армада недоступна — письмо в очередь повтора и прежний путь (временно). Запуск: python tests/test_mail_armada.py"""
import asyncio
import os
import sys
import tempfile
import types
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(DATABASE_URL='postgresql+asyncpg://u:p@localhost/x', GS_macros='', GS_table='', admin=[1],
                    bot_api='123:ABC', employees=[], host='', name='', password='', port='', token='', user='',
                    IMAP_USER='info@armada.sx', IMAP_PASSWORD='x', SMTP_USER='buh@armada.sx', SMTP_PASSWORD='y')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_store, zayavka_store  # noqa: E402
bank_store.BASE = tempfile.mkdtemp(); zayavka_store.BASE = tempfile.mkdtemp()
bank_store._to_sheet = lambda *a, **k: None
from utils import pay_cal  # noqa: E402
pay_cal.push = lambda *a, **k: None
import handlers.admin.mail_process as mp  # noqa: E402
from handlers.admin import mail_armada, mail_armada_apply  # noqa: E402
from utils import mail_intake_queue, mail_kind, armada_sync  # noqa: E402


class Bot:
    def __init__(self):
        self.sent = []

    async def send_message(self, chat, text, **kw):
        self.sent.append((chat, text))


class Adm:
    def __init__(self):
        self.bot = Bot()
        self.sent = []

    async def answer(self, text, **kw):
        self.sent.append(text)


class DB:
    async def __aenter__(self): return None
    async def __aexit__(self, *a): return False


async def get_users(db): return [types.SimpleNamespace(user_id=555, username='Иванов')]
import utils.db_query  # noqa: E402
utils.db_query.get_users = get_users
mp.zayavka_glue = types.SimpleNamespace(glue=lambda *a, **k: asyncio.sleep(0, result=''))
armada_sync.push_request_draft_bg = lambda zid: None
from utils import mailbox  # noqa: E402
mailbox.thread_bodies = lambda *a, **k: ['Прошу принять заявку.']
mail_intake_queue.BASE = tempfile.mkdtemp()

FILE = os.path.join(tempfile.mkdtemp(), 'zayavka.txt')
open(FILE, 'w', encoding='utf-8').write('ЗАЯВКА НА ПЕРЕВОЗКУ')

POSTED = []


def fake_post(payload):
    POSTED.append(payload)
    return {
        'ok': True, 'id': 'i1', 'kind': 'zayavka', 'kindLabel': 'заявка на перевозку', 'duplicate': False,
        'fields': {'customer': 'ООО «Ромашка»', 'inn': '7801234567', 'load': 'г. СПб, ул. Салова, д. 27',
                   'unload': 'г. СПб, Московский пр., д. 65', 'date': '2026-12-27', 'price': 9000},
        'text': 'ЗАЯВКА НА ПЕРЕВОЗКУ', 'method': 'text', 'provider': 'mail', 'recognitionConfigured': True,
        'fileName': 'zayavka.txt', 'item': {'mailFiles': [{'fileName': 'zayavka.txt', 'kindLabel': 'заявка на перевозку'}]},
    }


CALLS = []


async def fake_zayavka(bot, letter, name, path, text, how, fields, mark=''):
    CALLS.append({'name': name, 'path': path, 'text': text, 'how': how, 'fields': dict(fields), 'mark': mark})


mp._zayavka = fake_zayavka


def new_letter(subject='Заявка на 27.12', box='info@armada.sx', **kw):
    letter = {'uid': 11, 'from': 'Ромашка <log@romashka.ru>', 'subject': subject, 'files': [('zayavka.txt', FILE)],
              'message_id': '<m1@romashka.ru>', 'reply_to': 'log@romashka.ru', 'date': 'Sat, 27 Dec 2026 09:00:00 +0300',
              'body': 'Прошу принять заявку.', 'box': box}
    letter.update(kw)
    return letter


async def main():
    # 1) Армада доступна: POST ушёл, заявка создаётся из полей ответа, свой разбор не вызывается.
    mail_kind.handle = lambda *a, **k: (_ for _ in ()).throw(AssertionError('бот не должен классифицировать сам'))
    bank_store.save('armada_sync', {'enabled': True, 'url': 'https://stub/armada-api', 'spaceId': 'sp1'})
    mail_armada._post = fake_post
    adm = Adm()
    letter = new_letter()
    assert await mail_armada.handle(adm, letter) is True
    assert len(POSTED) == 1
    p = POSTED[0]
    assert p['spaceId'] == 'sp1' and p['messageId'] == '<m1@romashka.ru>' and p['from'].startswith('Ромашка')
    assert p['date'].startswith('Sat, 27 Dec 2026') and p['subject'] == 'Заявка на 27.12'
    assert p['files'][0]['dataUrl'].startswith('data:text/plain;base64,')
    assert CALLS and CALLS[0]['fields']['load'] == 'г. СПб, ул. Салова, д. 27', CALLS
    assert CALLS[0]['fields']['price'] == 9000 and CALLS[0]['how'].startswith('armada:'), CALLS
    assert not adm.sent, adm.sent  # карточку шлёт _zayavka (подменена), предупреждений нет

    # 2) Армада недоступна: POST не прошёл → очередь повтора + прежний путь (mail_kind) + предупреждение.
    import utils.mail_kind as mk
    local_calls = []

    async def local_handle(admins, ltr):
        local_calls.append(ltr.get('message_id'))
        return True
    mk.handle = local_handle
    mail_armada._post = lambda payload: (_ for _ in ()).throw(RuntimeError('АРМАДА POST /doc-intake/email: 502 bad gateway'))
    mail_armada._down_until = 0
    mail_armada._warned.clear()
    adm = Adm()
    letter2 = new_letter(subject='Заявка 2', message_id='<m2@romashka.ru>')
    assert await mail_armada.handle(adm, letter2) is True
    assert local_calls == ['<m2@romashka.ru>'], local_calls
    assert any('Армада временно недоступна' in t for t in adm.sent), adm.sent
    queued = mail_intake_queue.pending(10)
    assert len(queued) == 1 and queued[0][1]['messageId'] == '<m2@romashka.ru>', queued

    # 3) Очередь уходит, когда Армада снова отвечает.
    mail_armada._post = fake_post
    mail_armada._down_until = 0
    adm = Adm()
    sent = await mail_armada.retry_pending(adm, limit=10)
    assert sent == 1 and any('передал из очереди' in t for t in adm.sent), (sent, adm.sent)
    assert mail_intake_queue.pending(10) == []

    # 4) Вид unknown без распознавания (нет OCR-ключей в Армаде) — фолбэк, без очереди.
    mail_kind.handle = local_handle
    local_calls.clear()
    mail_armada._post = lambda payload: {'ok': True, 'id': 'i3', 'kind': 'unknown', 'recognitionConfigured': False,
                                         'item': {}, 'fields': {}}
    adm = Adm()
    letter3 = new_letter(subject='Фото', message_id='<m3@romashka.ru>')
    assert await mail_armada.handle(adm, letter3) is True
    assert local_calls == ['<m3@romashka.ru>'] and mail_intake_queue.pending(10) == [], (local_calls, adm.sent)

    # 5) «Данные перевозчика» — транспортная защита: даже если Армада вернула заявку, заявку бот не создаёт.
    mail_armada._post = lambda payload: {'ok': True, 'id': 'i4', 'kind': 'zayavka', 'kindLabel': 'заявка на перевозку',
                                         'recognitionConfigured': True, 'fields': {'load': 'x'},
                                         'text': 'Загрузка 1', 'method': 'text', 'fileName': 'zayavka.txt',
                                         'item': {'mailFiles': [{'kindLabel': 'заявка на перевозку'}]}}
    captured = []
    real_apply = mail_armada_apply.apply_result
    mail_armada_apply.apply_result = lambda admins, ltr, res: asyncio.sleep(0, result=captured.append(res))
    CALLS.clear()
    adm = Adm()
    letter4 = new_letter(subject='Re: Данные перевозчика ООО «АРМАДА» — водитель', message_id='<m4@mail.ru>')
    assert await mail_armada.handle(adm, letter4) is True
    assert captured and captured[0]['kind'] == 'data_carrier' and captured[0]['fields'] == {}, captured
    assert not CALLS, CALLS

    # 6) manual («похоже на заявку, но полей не хватает») — заявку бот не создаёт, зовёт разобрать в Армаде.
    mail_armada_apply.apply_result = real_apply
    mail_armada._post = lambda payload: {'ok': True, 'id': 'i5', 'kind': 'manual', 'kindLabel': 'разобрать вручную',
                                         'recognitionConfigured': True, 'fields': {'load': 'г. СПб, ул. Салова, д. 27'},
                                         'text': 'Заявка без даты и груза', 'method': 'text', 'fileName': 'zayavka.txt',
                                         'item': {'mailFiles': [{'kindLabel': 'разобрать вручную'}]}}
    CALLS.clear(); adm = Adm()
    letter5 = new_letter(subject='Заявка без даты', message_id='<m5@romashka.ru>')
    assert await mail_armada.handle(adm, letter5) is True
    assert not CALLS, CALLS
    assert any('Похоже на заявку' in t and 'Армаде' in t for t in adm.sent), adm.sent

    print('OK')


asyncio.run(main())
