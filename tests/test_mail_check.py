"""«📧 Проверить почту»: ✅/❌ по ящикам, причина понятными словами, без паролей. Запуск: python tests/test_mail_check.py"""
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(DATABASE_URL='postgresql+asyncpg://u:p@localhost/x', GS_macros='', GS_table='', bot_api='123:ABC',
                    employees=[], host='', name='', password='', port='', token='', user='',
                    admin=[1], IMAP_USER='info@armada.sx', IMAP_PASSWORD='пароль', SMTP_USER='buh@armada.sx',
                    SMTP_PASSWORD='secret1')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from handlers.admin import mail_check as mc  # noqa: E402
from utils import mailbox  # noqa: E402


class Box:
    def select(self, *a, **k): pass
    def uid(self, *a): return 'OK', [b'1 2 3']
    def logout(self): pass


def connect(box):
    if box[1] == 'info@armada.sx':
        box[2].encode('ascii')  # как imaplib: русский пароль → UnicodeEncodeError
    return Box()


mailbox._connect = connect


def smtp(host, user, password):
    if user == 'info@armada.sx':
        password.encode('ascii')


mc._smtp = smtp
text = mc.check()
assert '✅ buh@armada.sx — читаю, во «Входящих» 3 писем' in text, text
assert '❌ info@armada.sx — не читаю: в пароле русские буквы' in text, text
assert '✅ buh@armada.sx — отправка работает' in text and '❌ info@armada.sx — отправка не работает' in text, text
assert 'secret1' not in text and 'пароль ' not in text.split(':')[0]
assert mc._why(Exception('b"[AUTHENTICATIONFAILED] Authentication failed."')) == 'неверный пароль'
print('OK')
