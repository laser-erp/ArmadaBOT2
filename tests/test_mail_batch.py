"""1.13 (аудит): при >20 новых письмах остаток не теряется; last_uid сохраняется ПОСЛЕ разбора пачки;
исключение в одном письме не отменяет остальные. Мок imaplib (mailbox._connect), без сети.
Запуск: python tests/test_mail_batch.py"""
import asyncio
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(DATABASE_URL='postgresql+asyncpg://u:p@localhost/x', GS_macros='', GS_table='', admin=[1],
                    bot_api='123:ABC', employees=[], host='', name='', password='', port='', token='', user='',
                    IMAP_USER='info@armada.sx', IMAP_PASSWORD='x', SMTP_USER='', SMTP_PASSWORD='')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_store, zayavka_store as store, mailbox  # noqa: E402
store.BASE = tempfile.mkdtemp()
bank_store.BASE = tempfile.mkdtemp()
bank_store._to_sheet = lambda *a: None
from utils import pay_cal  # noqa: E402
pay_cal.push = lambda *a, **k: None
import handlers.admin.mail_watch as mw  # noqa: E402

mw.DIR = tempfile.mkdtemp()
USER = 'info@armada.sx'
BOX = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25]


def raw(uid):
    return (f'From: "Отправитель {uid}" <from{uid}@mail.ru>\r\nSubject: Письмо {uid}\r\n'
            f'Message-ID: <m{uid}@mail.ru>\r\nContent-Type: text/plain; charset=utf-8\r\n\r\nТекст {uid}').encode('utf-8')


class Box:
    def __init__(self, uids):
        self.uids = sorted(uids)

    def select(self, *a, **k):
        pass

    def uid(self, cmd, *args):
        if cmd == 'search':
            return 'OK', [' '.join(str(u) for u in self.uids).encode()]
        if cmd == 'fetch':
            uid = int(args[0])
            return 'OK', [(b'1 (BODY[])', raw(uid))]
        raise AssertionError(cmd)

    def logout(self):
        pass


mailbox._connect = lambda box_settings=None: Box(BOX)

# 1) сам fetch_new: пачка 20, last = последний ОБРАБОТАННЫЙ, остаток — следующим вызовом
last, letters = mailbox.fetch_new(0, mw.DIR)
assert last == 20 and [x['uid'] for x in letters] == list(range(1, 21)), (last, len(letters))
last, letters = mailbox.fetch_new(20, mw.DIR)
assert last == 25 and [x['uid'] for x in letters] == list(range(21, 26)), (last, [x['uid'] for x in letters])
assert mailbox.fetch_new(25, mw.DIR) == (25, [])
# первый запуск — только запомнить, что уже было (как раньше)
assert mailbox.fetch_new(None, mw.DIR) == (25, [])

# 2) mail_watch: 25 новых писем разбираются все, last_uid пишется после разбора (не до)
from utils import mail_proc  # noqa: E402


async def fake_proc(box, last_uid, folder, timeout=120):
    last, letters = mailbox.fetch_new(last_uid, folder, box)
    return {'last': last, 'letters': letters}


mail_proc.fetch_new = fake_proc

seen, before = [], []


async def collect(bot, letter, user):
    seen.append((user, letter['uid']))
    before.append((bank_store.load('mail').get(user) or {}).get('last_uid'))


mw._one = collect


class Bot:
    def __init__(self):
        self.sent = []

    async def send_message(self, chat, text, **kw):
        self.sent.append((chat, text))


async def main():
    bot = Bot()
    bank_store.save('mail', {})
    # первый заход — запомнить 25 старых, не разбирая
    await mw._check_box(bot, ('mail.armada.sx', USER, 'x'))
    assert seen == [] and (bank_store.load('mail')[USER] or {}).get('last_uid') == 25, (seen, bank_store.load('mail'))
    # пришло ещё 25 (26..50) → все разобраны пачками 20 + 5; во время разбора last_uid ещё старый
    BOX.extend(range(26, 51))
    await mw._check_box(bot, ('mail.armada.sx', USER, 'x'))
    assert [u for _, u in seen] == list(range(26, 51)), seen
    assert before == [25] * 20 + [45] * 5, before
    assert (bank_store.load('mail')[USER] or {}).get('last_uid') == 50, bank_store.load('mail')
    # 3) сбой в письме 53 не теряет остальные 51,52,54,55
    seen.clear(); before.clear(); bot.sent.clear()
    BOX.extend(range(51, 56))

    async def flaky(b, letter, user):
        seen.append((user, letter['uid']))
        if letter['uid'] == 53:
            raise RuntimeError('плохое письмо')

    mw._one = flaky
    await mw._check_box(bot, ('mail.armada.sx', USER, 'x'))
    assert [u for _, u in seen] == [51, 52, 53, 54, 55], seen
    assert (bank_store.load('mail')[USER] or {}).get('last_uid') == 55, bank_store.load('mail')
    assert any('uid 53' in t and 'не разобралось' in t for _, t in bot.sent), bot.sent
    # 4) last_uid не сдвигается, если чтение почты упало (остаток не теряется)
    seen.clear()

    async def boom(*a, **k):
        raise OSError('нет связи')

    mail_proc.fetch_new = boom
    BOX.extend([56, 57])
    await mw._check_box(bot, ('mail.armada.sx', USER, 'x'))
    assert seen == [] and (bank_store.load('mail')[USER] or {}).get('last_uid') == 55, bank_store.load('mail')
    print('OK')


asyncio.run(main())
