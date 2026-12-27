"""27.12.2026: дедупликация писем по Message-ID и защита от повторной рассылки после восстановления почты.
Без сети: подменяем чтение почты и сам разбор письма. Запуск: python tests/test_mail_dedup.py"""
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
                    IMAP_USER='info@armada.sx', IMAP_PASSWORD='x', SMTP_USER='buh@armada.sx', SMTP_PASSWORD='y')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_store  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
from utils import pay_cal  # noqa: E402
pay_cal.push = lambda *a, **k: None
import handlers.admin.mail_watch as mw  # noqa: E402
mw.DIR = tempfile.mkdtemp()
from utils import mail_proc  # noqa: E402

USER = 'info@armada.sx'
FETCH = []


async def fake_fetch(box, last_uid, folder, timeout=120):
    return FETCH.pop(0)


mail_proc.fetch_new = fake_fetch
CALLS = []


async def fake_one(bot, letter, user):
    CALLS.append(letter['uid'])


mw._one.inner = fake_one  # сама обёртка дедупликации остаётся


class Bot:
    def __init__(self):
        self.sent = []

    async def send_message(self, chat, text, **kw):
        self.sent.append((chat, text))


def letter(uid, mid):
    return {'uid': uid, 'files': [], 'message_id': mid, 'from': '', 'subject': ''}


async def main():
    bot = Bot()
    # 1) одно и то же письмо после смены UID (бэкап) — разбираем один раз
    bank_store.save('mail', {USER: {'last_uid': 10}})
    FETCH.append({'last': 11, 'letters': [letter(11, '<same@mail.ru>')]})
    await mw._check_box(bot, ('h', USER, 'p'))
    assert CALLS == [11] and bank_store.load('mail')[USER]['last_uid'] == 11, (CALLS, bank_store.load('mail'))
    FETCH.append({'last': 12, 'letters': [letter(12, '<SAME@MAIL.RU>')]})  # тот же Message-ID, новый UID
    await mw._check_box(bot, ('h', USER, 'p'))
    assert CALLS == [11], 'повтор по Message-ID не должен создавать вторую заявку'
    assert bank_store.load('mail')[USER]['last_uid'] == 12

    # 2) восстановление из бэкапа: max UID меньше учётчика — сбросить учётчик и предупредить один раз
    bot.sent.clear()
    bank_store.save('mail', {USER: {'last_uid': 733}})
    FETCH.append({'last': 733, 'letters': [], 'stats': {'max_uid': 640, 'total_new': 0}})
    await mw._check_box(bot, ('h', USER, 'p'))
    assert bank_store.load('mail')[USER]['last_uid'] == 640
    assert sum('восстановлен' in t for _, t in bot.sent) == 1, bot.sent

    # 3) сотни «новых» (бэкап перенумеровал письма) — пачка не рассылается без явного флага
    bot.sent.clear(); CALLS.clear()
    bank_store.save('mail', {USER: {'last_uid': 50}})
    FETCH.append({'last': 50, 'letters': [], 'stats': {'max_uid': 200, 'total_new': 150}})
    await mw._check_box(bot, ('h', USER, 'p'))
    assert CALLS == [] and bank_store.load('mail')[USER]['last_uid'] == 50
    assert any('новых писем 150' in t for _, t in bot.sent), bot.sent

    # 4) явный флаг ALLOW_BULK разрешает разобрать пачку
    open(os.path.join(mw.DIR, 'ALLOW_BULK'), 'w').close()
    bank_store.save('mail', {USER: {'last_uid': 50}})
    FETCH.append({'last': 51, 'letters': [letter(51, '<new@mail.ru>')], 'stats': {'max_uid': 200, 'total_new': 150}})
    await mw._check_box(bot, ('h', USER, 'p'))
    assert CALLS == [51] and bank_store.load('mail')[USER]['last_uid'] == 51, (CALLS, bank_store.load('mail'))

    # 5) старые заявки/ответы (до появления mail_done) тоже помечаются обработанными
    from utils import mail_dedup, zayavka_store
    zayavka_store.BASE = tempfile.mkdtemp()
    old = os.path.join(zayavka_store.BASE, '20260101-000000-000')
    os.makedirs(old)
    with open(os.path.join(old, 'meta.json'), 'w', encoding='utf-8') as f:
        json.dump({'mail_message_id': '<old-request@x>'}, f)
    bank_store.save('mail_replies', {'1': {'message_id': '<old-reply@x>'}})
    mail_dedup._SEEDED = False
    CALLS.clear()
    bank_store.save('mail', {USER: {'last_uid': 60}})
    FETCH.append({'last': 62, 'letters': [letter(61, '<old-request@x>'), letter(62, '<old-reply@x>')]})
    await mw._check_box(bot, ('h', USER, 'p'))
    assert CALLS == [], 'старые письма из заявок/ответов повторно не разбираются'
    assert bank_store.load('mail')[USER]['last_uid'] == 62
    print('OK')


asyncio.run(main())
