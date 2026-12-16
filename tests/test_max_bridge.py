"""1.12: бот в MAX — перевод событий MAX ↔ Telegram, маршрут ответов, привязка кодом. Без сети.
Запуск: python tests/test_max_bridge.py"""
import asyncio
import io
import os
import sys
import tempfile
import types as pytypes
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = pytypes.ModuleType('config')
cfg.__dict__.update(admin=[555], token='', GS_table='', GS_macros='')
sys.modules['config'] = cfg
from aiogram import Bot, Dispatcher, types  # noqa: E402
from aiogram.contrib.fsm_storage.memory import MemoryStorage  # noqa: E402
from maxbot import api, store, keyboards, routing  # noqa: E402
from maxbot.commands import register_max  # noqa: E402

TMP = tempfile.mkdtemp()
api.PATH = os.path.join(TMP, 'max.json')
store.PATH = os.path.join(TMP, 'max_ids.json')
api.save(token='T')
SENT, EDITS, ANS, TG = [], [], [], []


async def send(user_id=None, chat_id=None, text='', attachments=(), fmt=None):
    SENT.append((user_id, text, list(attachments), fmt))
    return {'message': {'body': {'mid': f'mid.{len(SENT)}'}}}


async def edit(mid, text=None, attachments=None, fmt=None):
    EDITS.append((mid, text, attachments))


async def answer(cid, notification=None):
    ANS.append((cid, notification))


async def download(url):
    return b'PDF:' + url.encode()


_real_send = api.send  # 7.12: настоящий send — для проверки доставки после таймаута
api.send, api.edit, api.answer, api.download = send, edit, answer, download


async def tg_request(self, method, data=None, files=None, **kw):
    TG.append((method, data))
    return {'message_id': 1, 'date': 0, 'chat': {'id': data.get('chat_id'), 'type': 'private'}, 'text': ''}
Bot.request = tg_request

# 1. кнопки
inl = keyboards.buttons('{"inline_keyboard": [[{"text": "A", "callback_data": "a"}, {"text": "S", "url": "https://x"}]]}')
assert inl == [[{'type': 'callback', 'text': 'A', 'payload': 'a'}, {'type': 'link', 'text': 'S', 'url': 'https://x'}]], inl
rep = keyboards.buttons({'keyboard': [[{'text': '🚚 Начать смену'}, {'text': '📱', 'request_contact': True}]]})
assert rep == [[{'type': 'message', 'text': '🚚 Начать смену'}, {'type': 'request_contact', 'text': '📱'}]], rep
assert len(keyboards.buttons({'inline_keyboard': [[{'text': str(i), 'callback_data': str(i)} for i in range(10)]]})) == 2

# 2. диспетчер с обработчиками, как в боте
bot = routing.RoutingBot(token='123:ABC')
dp = Dispatcher(bot, storage=MemoryStorage())
Bot.set_current(bot)
Dispatcher.set_current(dp)
register_max(dp)
GOT = {}


async def start(m: types.Message):
    kb = types.InlineKeyboardMarkup().add(types.InlineKeyboardButton('Смена', callback_data='shift'))
    GOT['start'] = m.from_user.id
    await m.answer('Привет', reply_markup=kb)


async def shift(q: types.CallbackQuery):
    await q.answer('ок')
    await q.message.edit_reply_markup()
    GOT['shift'] = q.from_user.id


async def doc(m: types.Message):
    buf = await m.document.download(destination_file=io.BytesIO())
    GOT['doc'] = (buf.getvalue(), m.caption, m.document.file_name)
dp.register_message_handler(start, commands=['start'], state='*')
dp.register_callback_query_handler(shift, lambda c: c.data == 'shift', state='*')
dp.register_message_handler(doc, content_types=['document'], state='*')
U = {'user_id': 42, 'first_name': 'Иван', 'is_bot': False}


async def main():
    await routing.one(dp, {'update_type': 'bot_started', 'chat_id': 900, 'user': U})
    vid = store.OFFSET + 42
    assert GOT['start'] == vid, GOT
    assert SENT[0][1] == routing.LINK_HINT and SENT[1][1] == 'Привет' and len(SENT) == 2, SENT  # без лишней подсказки
    assert SENT[1][2][0]['payload']['buttons'][0][0]['payload'] == 'shift'
    assert SENT[1][2][0]['payload']['buttons'][-1][0]['payload'] == 'max_menu'  # «☰ Меню» и под своими кнопками
    n1 = len(SENT)
    await routing.one(dp, {'update_type': 'message_created', 'message': {
        'sender': U, 'recipient': {'chat_id': 900, 'chat_type': 'dialog'}, 'body': {'mid': 'mid.7', 'text': 'Эй'}}})
    assert SENT[n1][1] == 'Выберите, что сделать:', SENT[n1:]
    n0 = len(SENT)
    await routing.one(dp, {'update_type': 'message_callback', 'message': {'recipient': {'chat_id': 900, 'chat_type': 'dialog'}},
                           'callback': {'callback_id': 'cbm', 'payload': 'max_menu', 'user': U}})
    assert SENT[n0][1] == 'Меню:' and SENT[n0][2][0]['payload']['buttons'][0][0]['payload'] == 'maxcmd_admin', SENT[n0]
    GOT.pop('start')
    await routing.one(dp, {'update_type': 'message_callback', 'message': {'recipient': {'chat_id': 900, 'chat_type': 'dialog'}},
                           'callback': {'callback_id': 'cbs', 'payload': 'maxcmd_start', 'user': U}})
    assert GOT['start'] == store.OFFSET + 42, GOT
    msg = {'sender': U, 'recipient': {'chat_id': 900, 'chat_type': 'dialog'}, 'body': {'mid': 'mid.2', 'text': 'Привет'}}
    await routing.one(dp, {'update_type': 'message_callback', 'message': msg,
                           'callback': {'callback_id': 'cb1', 'payload': 'shift', 'user': U}})
    assert GOT['shift'] == vid and ANS == [('cb1', 'ок')] and EDITS[-1] == ('mid.2', None, []), (ANS, EDITS)
    fmsg = {'sender': U, 'recipient': {'chat_id': 900, 'chat_type': 'dialog'},
            'body': {'mid': 'mid.9', 'text': 'заявка', 'attachments': [
                {'type': 'file', 'filename': 'z.pdf', 'payload': {'url': 'https://f/z'}}]}}
    await routing.one(dp, {'update_type': 'message_created', 'message': fmsg})
    assert GOT['doc'] == (b'PDF:https://f/z', 'заявка', 'z.pdf'), GOT
    # 3. Telegram-люди — как раньше
    await bot.send_message(555, 'админу')
    assert TG[-1][0] == 'sendMessage' and TG[-1][1]['chat_id'] == 555
    # 4. привязка: /max в Telegram → код в MAX → тот же номер; ответы админу идут в MAX, пока он пишет там
    code = store.new_code(555)
    n = len(SENT)
    await routing.one(dp, {'update_type': 'message_created', 'message': {**msg, 'body': {'mid': 'mid.3', 'text': code}}})
    assert '✅' in SENT[n][1], SENT[n:]
    await routing.one(dp, {'update_type': 'message_created', 'message': {**msg, 'body': {'mid': 'mid.4', 'text': '/start'}}})
    assert GOT['start'] == 555, GOT
    await bot.send_message(555, 'админу в MAX')
    assert SENT[-1][1] == 'админу в MAX' and SENT[-1][0] == 42, SENT[-1]
    # 16.12: без своих кнопок — «🗑 Убрать» и «☰ Меню» (раньше один «☰ Меню»)
    assert [r[0]['payload'] for r in SENT[-1][2][0]['payload']['buttons']] == ['delmsg', 'max_menu'], SENT[-1]
    code2 = store.new_code(777)  # перепривязка к другому аккаунту Telegram
    await routing.one(dp, {'update_type': 'message_created', 'message': {**msg, 'body': {'mid': 'mid.5', 'text': code2}}})
    assert store.uid(42) == 777 and '✅' in SENT[-1][1], SENT[-1]
    await routing.one(dp, {'update_type': 'message_created', 'message': {**msg, 'body': {'mid': 'mid.6', 'text': code}}})
    assert store.uid(42) == 777  # старый код — уже использован, просто текст
    store.link(42, store.new_code(555))
    store.seen(42, 900)
    store.seen_tg(555)
    await bot.send_message(555, 'снова в Telegram')
    assert TG[-1][1]['text'] == 'снова в Telegram'

CMDS = []


async def set_commands(c):
    CMDS.extend(c)
api.set_commands = set_commands
mc = pytypes.ModuleType('handlers.user.menu_commands')
mc.ADMIN_COMMANDS = [types.BotCommand('admin', '🛡 Админ-панель'), types.BotCommand('driver', '🚛 Режим водителя')]
sys.modules['handlers.user.menu_commands'] = mc
asyncio.run(routing._commands())
assert ('admin', '🛡 Админ-панель') in CMDS, CMDS
asyncio.run(main())
print('OK')

# 7.12: отправка без ответа вовремя — не «считаем отправленным» молча: MaybeSent; send() проверяет историю чата
import asyncio as _a  # noqa: E402
CALLS = []


async def _flaky(kind, method, path, params, body, tok):
    CALLS.append((kind, method, path))
    if len(CALLS) == 1 and method == 'POST':
        raise _a.TimeoutError()
    return {'ok': True}
api._call = _flaky
try:
    _a.run(api.call('POST', '/messages', {}, {}))
    raise AssertionError('ждали MaybeSent')
except api.MaybeSent:
    assert CALLS == [('send', 'POST', '/messages')], CALLS
# send(): сообщение дошло (есть в истории чата) — повторно НЕ шлём
SENT_LOG = []
api._chat_of = lambda uid: 77


async def _call_hist(kind, method, path, params, body, tok):
    SENT_LOG.append((method, path))
    if method == 'POST' and len([x for x in SENT_LOG if x[0] == 'POST']) == 1:
        raise _a.TimeoutError()
    if method == 'GET':
        return {'messages': [{'sender': {'is_bot': True}, 'timestamp': 1_800_000_000_000 - 5000, 'body': {'text': 'Введите одометр'}}]}
    return {'ok': True}
api._call = _call_hist
import time as _t  # noqa: E402
_t_real = _t.time
_t.time = lambda: 1_800_000_000
assert _a.run(_real_send(5, None, 'Введите одометр')) == {} and [x[0] for x in SENT_LOG] == ['POST', 'GET'], SENT_LOG
# не дошло (в истории другого текста) — отправляем ещё раз
SENT_LOG.clear()
api._call = lambda *a: _call_hist2(*a)


async def _call_hist2(kind, method, path, params, body, tok):
    SENT_LOG.append((method, path))
    if method == 'POST' and len([x for x in SENT_LOG if x[0] == 'POST']) == 1:
        raise _a.TimeoutError()
    if method == 'GET':
        return {'messages': [{'sender': {'is_bot': True}, 'timestamp': 1_800_000_000_000 - 5000, 'body': {'text': 'другое'}}]}
    return {'ok': True}
assert _a.run(_real_send(5, None, 'Введите одометр')) == {'ok': True} and [x[0] for x in SENT_LOG] == ['POST', 'GET', 'POST'], SENT_LOG
_t.time = _t_real
CALLS.clear()


async def _flaky_get(kind, method, path, params, body, tok):  # чтение при зависании — повторяем (дубля не будет)
    CALLS.append(kind)
    if len(CALLS) == 1:
        raise _a.TimeoutError()
    return {'ok': True}
api._call = _flaky_get
assert _a.run(api.call('GET', '/messages/x', {}, None)) == {'ok': True} and CALLS == ['send', 'send'], CALLS
CALLS.clear()
try:
    _a.run(api.call('GET', '/updates'))
    raise AssertionError('poll retried')
except _a.TimeoutError:
    assert CALLS == ['poll']
print('OK retry')

# 2.12: закреп в личном чате MAX не разрешён — бот не пробует
from maxbot import outgoing as _og  # noqa: E402
assert _a.run(_og.handle('pinChatMessage', {'chat_id': 1, 'message_id': 1}, None, {'max_user': 42, 'chat_id': 900}, None)) is True
print('OK pin')

# 2.12: «Не нужно» — снимаем кнопки, текст остаётся (MAX правит сообщение целиком)
async def _get(mid):
    return {'body': {'mid': mid, 'text': '🧾 Документы: ООО «Ракета»', 'attachments': [
        {'type': 'inline_keyboard', 'payload': {'buttons': []}}, {'type': 'file', 'payload': {'token': 'F1', 'url': 'u'}}]}}
api.get_message = _get
EDITS.clear()
n2 = store.mid_num('mid.docs')
_a.run(_og.handle('editMessageReplyMarkup', {'chat_id': 1, 'message_id': n2}, None, {'max_user': 42, 'chat_id': 900}, None))
assert EDITS[-1] == ('mid.docs', '🧾 Документы: ООО «Ракета»', [{'type': 'file', 'payload': {'token': 'F1'}}]), EDITS
print('OK keep text')

# 2.12: есть обновление — в «☰ Меню» MAX пункт «🔄 Обновить бота»
import utils.bot_settings as bs  # noqa: E402
bs.load = lambda: {'upd_pin': {str(store.uid(42)): {'id': 5, 'text': '📌 Есть обновление'}}}
n0 = len(SENT)
_a.run(routing.one(dp, {'update_type': 'message_callback', 'message': {'recipient': {'chat_id': 900, 'chat_type': 'dialog'}},
                        'callback': {'callback_id': 'cbu', 'payload': 'max_menu', 'user': U}}))
assert SENT[n0][2][0]['payload']['buttons'][0][0]['payload'] == 'upd_go', SENT[n0]
print('OK upd menu')
# 3.12: есть «Назад» — «☰ Меню» не добавляем
from maxbot.outgoing import with_menu as _wm  # noqa: E402
_kb = {'type': 'inline_keyboard', 'payload': {'buttons': [[{'type': 'callback', 'text': '🔙 Назад', 'payload': 'menu_close'}]]}}
# 16.12: к «Назад» добавляется только «🗑 Убрать», без «☰ Меню» (итого 2 ряда)
assert [r[0]['payload'] for r in _wm(_kb)['payload']['buttons']] == ['menu_close', 'delmsg']
_kb2 = {'type': 'inline_keyboard', 'payload': {'buttons': [[{'type': 'callback', 'text': 'Да', 'payload': 'x'}]]}}
# 16.12: свои кнопки + «🗑 Убрать» + «☰ Меню» (3 ряда)
assert [r[0]['payload'] for r in _wm(_kb2)['payload']['buttons']] == ['x', 'delmsg', 'max_menu']
print('OK back')
