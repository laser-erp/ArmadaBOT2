"""Отложенный документ из почты распознаётся заново после доучивания. Запуск: python tests/test_relearn.py"""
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
from utils import zayavka_store as store, bank_store, relearn, learn_log  # noqa: E402
store.BASE = tempfile.mkdtemp(); bank_store.BASE = tempfile.mkdtemp(); relearn.DIR = tempfile.mkdtemp()
bank_store._to_sheet = lambda *a: None
learn_log.note = lambda *a, **k: None
import handlers.admin.mail_watch as mw  # noqa: E402
SENT = []


class Bot(dict):
    async def send_message(self, chat, text, **kw): SENT.append(text)


class DB:
    async def __aenter__(self): return None
    async def __aexit__(self, *a): return False


async def get_users(db): return [types.SimpleNamespace(user_id=555, username='Иванов')]
import utils.db_query  # noqa: E402
utils.db_query.get_users = get_users
src = os.path.join(tempfile.mkdtemp(), 'z.txt')
open(src, 'w', encoding='utf-8').write('Какой-то бланк: Пункт А Салова 27, пункт Б Московский 65, 01.12.2026')
letter = {'from': 'Логист <log@x.ru>', 'subject': 'Заявка', 'box': 'info@armada.sx'}
relearn.add(src, 'z.txt', letter, 'unknown', [])
assert relearn.due() == []  # правила те же — заново не читаем


async def main():
    bot = Bot(session_factory=lambda: DB())
    await mw._relearn(bot)
    assert SENT == []
    relearn.version = lambda: 'новые-правила'  # Claude доучил, бот обновлён
    import utils.zayavka_fields as zf
    orig = zf.parse
    zf.parse = lambda t: {**orig(t), 'load': 'Салова 27', 'unload': 'Московский 65'}  # теперь бланк понятен
    import utils.zayavka_read as zr
    zr.parse = zf.parse
    await mw._relearn(bot)
    assert SENT and 'распознал заново после доучивания' in SENT[0] and 'Салова 27' in SENT[0], SENT
    assert bank_store.load('relearn') == {}  # больше не отложен


asyncio.run(main())
print('OK')
