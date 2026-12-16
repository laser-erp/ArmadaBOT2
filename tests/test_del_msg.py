"""16.12 (Евгений: «сделать к каждому сообщению кнопку чтобы оно исчезало»): «🗑 Убрать» (callback delmsg).
Проверяем: кнопка добавляется к сообщениям/файлам/правкам (Telegram и MAX), не дублируется, не ломает
нижнюю клавиатуру и «⏳ …»; в MAX у меню/кнопок внизу есть «🗑 Убрать»; обработчик удаляет сообщение.
Запуск: python tests/test_del_msg.py"""
import asyncio
import json
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='', TOCHKA_JWT='x')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)

from utils import msg_delete as md  # noqa: E402
from maxbot import outgoing  # noqa: E402
from handlers.user import msg_delete as h  # noqa: E402


def keys(rm):
    if isinstance(rm, str):
        rm = json.loads(rm)
    return [b.get('callback_data') for r in rm['inline_keyboard'] for b in r]


# 1) без кнопок: появляется «🗑 Убрать»
d = md.add('sendMessage', {'chat_id': 1, 'text': 'Привет'})
assert keys(d['reply_markup']) == ['delmsg'], d
# 2) со своими inline-кнопками: ряд добавляется в конец, старые на месте; JSON-строка остаётся строкой
src = json.dumps({'inline_keyboard': [[{'text': '🏦 Платёжка', 'callback_data': 'sb_pp_2'}]]}, ensure_ascii=False)
d = md.add('sendMessage', {'chat_id': 1, 'text': 'Счёт', 'reply_markup': src})
assert isinstance(d['reply_markup'], str)
assert keys(d['reply_markup']) == ['sb_pp_2', 'delmsg'], d
# 3) уже есть delmsg — не дублируем
d = md.add('sendMessage', {'chat_id': 1, 'text': 'x', 'reply_markup': d['reply_markup']})
assert keys(d['reply_markup']) == ['sb_pp_2', 'delmsg'], d
# 4) файл (документ) и правка текста — тоже с кнопкой
assert keys(md.add('sendDocument', {'chat_id': 1, 'caption': 'Счёт'})['reply_markup']) == ['delmsg']
assert keys(md.add('editMessageText', {'chat_id': 1, 'text': 'Готово'})['reply_markup']) == ['delmsg']
# 5) нижнюю клавиатуру (reply) не трогаем; «⏳ Думаю…» пропускаем
rk = json.dumps({'keyboard': [[{'text': 'Заказы'}]], 'resize_keyboard': True}, ensure_ascii=False)
assert md.add('sendMessage', {'chat_id': 1, 'text': 'Меню', 'reply_markup': rk})['reply_markup'] == rk
assert 'reply_markup' not in md.add('sendMessage', {'chat_id': 1, 'text': '⏳ Думаю…'})

# 6) MAX: внизу «🗑 Убрать» (и «☰ Меню», если нет «Назад»)
kb = outgoing.with_menu({'type': 'inline_keyboard', 'payload': {'buttons': [[{'type': 'callback', 'text': 'Да', 'payload': 'x'}]]}})
assert [r[0]['payload'] for r in kb['payload']['buttons']] == ['x', 'delmsg', 'max_menu']
kb = outgoing.with_menu({'type': 'inline_keyboard', 'payload': {'buttons': [[{'type': 'callback', 'text': '🔙 Назад', 'payload': 'menu_close'}]]}})
assert [r[0]['payload'] for r in kb['payload']['buttons']] == ['menu_close', 'delmsg']
assert [r[0]['payload'] for r in outgoing.MENU['payload']['buttons']] == ['delmsg', 'max_menu']


# 7) обработчик delmsg удаляет сообщение (и в Telegram, и в MAX — через query.message.delete)
class Msg:
    def __init__(self, fail=False):
        self.chat = types.SimpleNamespace(id=1)
        self.message_id = 5
        self.fail = fail
        self.answered = 0

    async def delete(self):
        if self.fail:
            raise RuntimeError('no')
        self.answered += 1


class Q:
    def __init__(self, fail=False):
        self.message = Msg(fail)
        self.answered = 0

    async def answer(self):
        self.answered += 1


q = Q()
asyncio.run(h.delmsg(q, None))
assert q.message.answered == 1 and q.answered == 1
# если message.delete() не сработал — пробуем bot.delete_message (запасной путь)
calls = []


class Bot:
    async def delete_message(self, chat, mid):
        calls.append((chat, mid))


q2 = Q(fail=True)
q2.bot = Bot()
asyncio.run(h.delmsg(q2, None))
assert calls == [(1, 5)], calls
print('ok: «🗑 Убрать» — у сообщений/файлов/правок (TG/MAX), без дублей; delmsg удаляет сообщение')
