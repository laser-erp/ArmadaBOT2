"""27.12.2026: переписка письма читается из INBOX (28d949a оставил там неопределённый imap_folder — бот падал
с NameError, и выкладка откатывалась по Traceback). Без сети: подменяем подключение к IMAP.
Запуск: python tests/test_mail_thread.py"""
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='', IMAP_USER='info@armada.sx',
                    IMAP_PASSWORD='x', SMTP_USER='', SMTP_PASSWORD='')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import mailbox  # noqa: E402

RAW = (b'From: Logist <log@x.ru>\r\nSubject: Re: Zayavka\r\n'
       b'Message-ID: <t2@x>\r\nDate: Mon, 21 Dec 2026 10:00:00 +0300\r\n'
       b'Content-Type: text/plain; charset=utf-8\r\n\r\n\xd0\xa2\xd0\xb5\xd0\xba\xd1\x81\xd1\x82 '
       b'\xd0\xbf\xd0\xb8\xd1\x81\xd1\x8c\xd0\xbc\xd0\xb0')


class Box:
    def __init__(self):
        self.selected = None

    def select(self, folder, readonly=False):
        self.selected = folder

    def uid(self, cmd, *args):
        if cmd == 'search':
            return 'OK', [b'1']
        if cmd == 'fetch':
            return 'OK', [(b'1 (BODY[])', RAW)]
        return 'OK', [b'']

    def logout(self):
        pass


box = Box()
mailbox._connect = lambda *a, **k: box
mailbox.boxes = lambda: [('mail.armada.sx', 'info@armada.sx', 'x')]
res = mailbox.thread_messages({'box': 'info@armada.sx', 'subject': 'Re: Zayavka', 'from': 'log@x.ru',
                               'body': '', 'message_id': '<m1@x>'}, days=14)
assert box.selected == 'INBOX', box.selected
assert any(x['id'] == '<t2@x>' and 'Текст письма' in x['body'] for x in res), res
print('OK')
