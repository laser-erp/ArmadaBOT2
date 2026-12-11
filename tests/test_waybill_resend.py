"""11.12: путевой лист не дошёл (MAX не ответил) — теперь повтор и кнопка «Прислать путевой лист».
Запуск: python tests/test_waybill_resend.py"""
import asyncio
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

from utils import doc_send  # noqa: E402
doc_send.PAUSE = 0  # в тесте без пауз

from handlers.user import waybill_send as ws  # noqa: E402


class Bot:
    def __init__(self, fails=0):
        self.fails = fails
        self.calls = 0

    async def send_document(self, chat_id, document, caption='', reply_markup=None):
        self.calls += 1
        if self.calls <= self.fails:
            raise TimeoutError('MAX не ответил')
        return True


# 1. две неудачи — третья проходит
bot = Bot(fails=2)
assert asyncio.run(doc_send.send_document(bot, 1, b'%PDF-1.4', 'x.pdf')) is True
assert bot.calls == 3, bot.calls

# 2. все попытки упали — честное False (бот скажет кнопкой)
bot = Bot(fails=5)
assert asyncio.run(doc_send.send_document(bot, 1, b'%PDF-1.4', 'x.pdf')) is False
assert bot.calls == 3, bot.calls


class Msg:
    def __init__(self):
        self.sent = []
        self.chat = types.SimpleNamespace(id=1)

    async def answer(self, text, **kw):
        self.sent.append((text, kw))


class Query:
    def __init__(self, data):
        self.data = data
        self.message = Msg()
        self.bot = Bot(fails=0)


tmp = tempfile.mkdtemp()
os.makedirs(os.path.join(tmp, 'files', 'waybills'))
open(os.path.join(tmp, 'files', 'waybills', '9.pdf'), 'wb').write(b'%PDF-1.4 test')
old_cwd = os.getcwd()
os.chdir(tmp)
try:
    # 3. кнопка «Прислать путевой лист» — файл из архива уходит
    q = Query('wb_9')
    asyncio.run(ws.again(q))
    assert q.bot.calls == 1 and 'Путевой лист выше' in q.message.sent[0][0], q.message.sent

    # 4. файла нет — понятный ответ, без отправки
    q2 = Query('wb_77')
    asyncio.run(ws.again(q2))
    assert q2.bot.calls == 0 and 'не нашёл' in q2.message.sent[0][0], q2.message.sent
finally:
    os.chdir(old_cwd)
print('ok: файл отправляется с повтором, кнопка присылает лист из архива')
