"""16.12: сырой не-ASCII заголовок (Reply-To/From) email отдаёт как email.header.Header — JSON-сериализация
падала («пустой ответ процесса чтения почты»), почта info@armada.sx не читалась. Проверяем, что письмо
с таким заголовком читается и сериализуется. Мок imaplib, без сети. Запуск: python tests/test_mail_header.py"""
import json
import os
import sys
import tempfile
import types
from email.header import Header

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(IMAP_USER='info@armada.sx', IMAP_PASSWORD='x', admin=[1], DATABASE_URL='x', GS_macros='', GS_table='')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import mailbox  # noqa: E402

assert mailbox._text(Header('Иван', 'utf-8')) == 'Иван'  # раньше возвращался Header
assert mailbox._text(None) == ''

RAW = ('From: =?utf-8?B?0JjQstCw0L0=?= <ivan@mail.ru>\r\n'
       'Reply-To: Иван <ivan@mail.ru>\r\n'
       'Subject: Заявка на перевозку\r\n'
       'Message-ID: <m1@mail.ru>\r\n'
       'Content-Type: text/plain; charset=utf-8\r\n\r\nТекст заявки').encode('utf-8')


class Box:
    def select(self, *a, **k): pass
    def uid(self, cmd, *args):
        if cmd == 'search':
            return None, [b'1']
        return None, [(b'1 (BODY[] {123})', RAW)]
    def logout(self): pass


mailbox._connect = lambda box_settings=None: Box()
mailbox.boxes = lambda: [('x', 'info@armada.sx', 'pass')]
last, letters = mailbox.fetch_new(0, tempfile.mkdtemp(), ('x', 'info@armada.sx', 'pass'))
assert last == 1 and len(letters) == 1, (last, letters)
l = letters[0]
# сырой 8-битный заголовок без MIME-кодировки Python теряет (replacement chars), но он обязан быть строкой
assert isinstance(l['reply_to'], str) and 'ivan@mail.ru' in l['reply_to'], l['reply_to']
assert isinstance(l['from'], str) and 'ivan@mail.ru' in l['from'], l['from']
assert isinstance(l['message_id'], str) and '<m1@mail.ru>' in l['message_id'], l['message_id']
assert isinstance(l['in_reply_to'], str)
json.dumps({'last': last, 'letters': letters}, ensure_ascii=False)  # не падает
print('ok: письмо с не-ASCII Reply-To читается и сериализуется (Header → строка)')
