"""7.12: «всё во всех мессенджерах одинаково» — сообщения и файлы бота человеку, связанному с Telegram и MAX, — в оба.
Запуск: python tests/test_both.py"""
import asyncio
import io
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from aiogram.types import InputFile  # noqa: E402
from maxbot import api, store, both, outgoing  # noqa: E402

store._db = lambda: {'links': {'777': 5803525583}, 'last': {}, 'users': {}}
api.token = lambda: 'T'
SENT = []


async def handle(method, data, files, t, tg_file):
    SENT.append(('max', t['max_user'], data.get('text') or files['document'].file.read()))
outgoing.handle = handle


async def tg(method, data, files=None, **kw):
    SENT.append(('tg', data['chat_id'], data.get('text') or files['document'].file.read()))


class Bot:
    _tg_file = None
assert both.max_user_of(5803525583) == 777 and both.max_target(5803525583)['max_user'] == 777
assert both.max_target(42) is None and both.max_target(store.OFFSET + 9) is None
# основной — Telegram: копия в очередь MAX (сразу не шлём), основному остаётся свой файл
from maxbot import backlog  # noqa: E402
import tempfile  # noqa: E402
backlog.PATH = os.path.join(tempfile.mkdtemp(), 'b.json'); backlog.DIR = os.path.join(tempfile.mkdtemp(), 'f')
rest = asyncio.run(both.mirror(Bot(), tg, 'sendDocument', {'chat_id': 5803525583, 'caption': 'счёт'}, {'document': InputFile(io.BytesIO(b'PDF'), filename='a.pdf')}, None, {}))
assert SENT == [] and rest['document'].file.read() == b'PDF', SENT
assert backlog.pending(5803525583, 'max') == 1 and backlog.pending(5803525583, 'tg') == 0
# основной — MAX: копия ждёт Telegram
asyncio.run(both.mirror(Bot(), tg, 'sendMessage', {'chat_id': 5803525583, 'text': 'Начислена оплата 2 400 ₽'}, None, {'max_user': 777}, {}))
assert SENT == [] and backlog.pending(5803525583, 'tg') == 1
# человек зашёл в MAX → досылка по порядку, без повторной постановки в очередь
class FB:
    async def send_message(self, vid, text, parse_mode=None):
        SENT.append(('send', vid, text)); await asyncio.sleep(0)
    async def send_document(self, vid, f, caption=None, parse_mode=None):
        SENT.append(('doc', vid, caption, f.file.read() if hasattr(f.file, 'read') else open(f.file, 'rb').read()))
_sl = asyncio.sleep
backlog.asyncio = type('A', (), {'sleep': staticmethod(lambda *_: _sl(0))})
asyncio.run(backlog.flush(FB(), 5803525583, 'max'))
assert [x[0] for x in SENT] == ['send', 'doc'] and SENT[1][3] == b'PDF' and 'счёт' in SENT[1][2], SENT
assert backlog.pending(5803525583, 'max') == 0 and backlog.pending(5803525583, 'tg') == 1 and not backlog.FLUSHING
# сбой при досылке — остаток возвращается в очередь
class Bad(FB):
    async def send_message(self, vid, text, parse_mode=None):
        raise RuntimeError('нет связи')
asyncio.run(backlog.flush(Bad(), 5803525583, 'tg'))
assert backlog.pending(5803525583, 'tg') == 1
SENT.clear()
asyncio.run(both.mirror(Bot(), tg, 'editMessageText', {'chat_id': 5803525583, 'text': 'x'}, None, None, {}))
asyncio.run(both.mirror(Bot(), tg, 'sendMessage', {'chat_id': 42, 'text': 'x'}, None, None, {}))
assert SENT == [] and backlog.pending(42, 'max') == 0  # правки — только в основном; не связан — как раньше
print('OK')
