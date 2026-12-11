"""11.12: ЭТрН оформлена, но не подписана — бот напоминает (статус «не подписана»), «ещё ждём» откладывает.
Запуск: python tests/test_etrn_remind.py"""
import asyncio
import datetime
import os
import sys
import tempfile
import types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='', TOCHKA_JWT='x')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_store  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()

from utils import order_marks  # noqa: E402
from handlers.admin import etrn_remind  # noqa: E402


def days_ago(n):
    return (datetime.date.today() - datetime.timedelta(days=n)).isoformat()


order_marks.set_(23, 'etrn', days_ago(3))   # оформлена 3 дня назад, не подписана
order_marks.set_(24, 'etrn', days_ago(1))   # вчера — рано
order_marks.set_(25, 'etrn', days_ago(5))
order_marks.set_(25, 'etrn_ok')             # подписана — не напоминать
order_marks.set_(26, 'etrn', days_ago(4))
order_marks.set_(26, 'etrn_wait')           # «ещё ждём» сегодня — молчим

w = order_marks.waiting(days=2)
assert [t for t, _ in w] == [23], w
assert w[0][1] == 3, w


class Bot:
    def __init__(self):
        self.sent = []

    async def send_message(self, chat_id, text, reply_markup=None):
        self.sent.append((chat_id, text, reply_markup))


bot = Bot()
asyncio.run(etrn_remind.job(bot))
assert len(bot.sent) == 1, bot.sent
text = bot.sent[0][1]
assert 'Заказ №23' in text and 'не подписана' in text and '3 дн' in text, text


class Msg:
    def __init__(self):
        self.sent = []

    async def answer(self, text, **kw):
        self.sent.append(text)

    async def edit_reply_markup(self, **kw):
        pass


class Q:
    def __init__(self, data):
        self.data = data
        self.message = Msg()


q = Q('oes_23')
asyncio.run(etrn_remind.wait(q))
assert order_marks.get(23, 'etrn_wait') == datetime.date.today().isoformat()
assert order_marks.waiting(days=2) == [], order_marks.waiting(days=2)
print('ok: неподписанная ЭТрН напоминается, «ещё ждём» откладывает на день')
