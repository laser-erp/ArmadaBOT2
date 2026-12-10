"""Бот сразу показывает, что работает (Евгений 19.11: «нужно чтобы бот писал, что он делает»).

На каждое нажатие кнопки — мгновенный ответ (иначе на кнопке крутятся часики) и «печатает…».
7.12 (Евгений: «зачем кнопки срабатывают по 10 раз? Нажимаю, потому что не понимаю — завис бот или что-то делает.
Если ему нужно время подумать — пускай пишет ДУМАЮ!»): повторное нажатие той же кнопки (и тот же текст), пока первое
не выполнено, — не выполняем, а отвечаем «⏳ Уже делаю…»; дольше 2 с — сообщение «⏳ Думаю…», потом оно убирается.
"""
import asyncio

from aiogram.dispatcher.handler import CancelHandler
from aiogram.dispatcher.middlewares import BaseMiddleware

BUSY = {}  # (кто, что) → когда началось; запись живёт не дольше TTL — зависшее нажатие не блокирует повтор навсегда
TTL = 90.0
THINK_AFTER = 2.0


async def _quiet(coro):
    try:
        await coro
    except Exception:
        pass


def _later(coro):
    """«Часики» и «печатает…» — не ждём (в MAX каждый вызов до 30–45 с, нажатие обрабатывалось минуту)."""
    asyncio.get_event_loop().create_task(_quiet(coro))


async def _think(bot, chat, box):
    await asyncio.sleep(THINK_AFTER)
    try:
        box['msg'] = await bot.send_message(chat, '⏳ Думаю…')
        from utils import ephemeral  # 7.12 (Евгений, скрин 20:27): бот перезапустился, пока думал, — «Думаю…» осталось навсегда
        box['eph'] = ephemeral.add_msg(chat, box['msg'], 180)
    except Exception:
        pass


def _busy(key):
    import time
    t = BUSY.get(key)
    if t and time.monotonic() - t > TTL:
        BUSY.pop(key, None)
        return False
    return t is not None


def _start(data, key, bot, chat):
    import time
    BUSY[key] = time.monotonic()
    box = {}
    data['_fb'] = (key, box, asyncio.get_event_loop().create_task(_think(bot, chat, box)), bot, chat)


async def _finish(data):
    fb = data.get('_fb')
    if not fb:
        return
    key, box, task, bot, chat = fb
    BUSY.pop(key, None)
    task.cancel()
    if box.get('msg'):
        _later(bot.delete_message(chat, box['msg'].message_id))
        if box.get('eph'):  # 8.12: запись не убираем — если MAX не ответил на удаление, cleanup удалит ещё раз через ~45 с
            from utils import ephemeral
            ephemeral.soon(chat, box['eph'], 45)


class FeedbackMiddleware(BaseMiddleware):
    async def on_pre_process_callback_query(self, query, data):
        key = ('cb', query.from_user.id, query.data)
        if _busy(key):  # то же нажатие ещё выполняется — второй раз не делаем
            _later(query.answer('⏳ Уже делаю, подождите…'))
            raise CancelHandler()
        _later(query.answer())
        if query.message:
            _later(query.bot.send_chat_action(query.message.chat.id, 'typing'))
            _start(data, key, query.bot, query.message.chat.id)

    async def on_post_process_callback_query(self, query, results, data):
        await _finish(data)

    async def on_pre_process_message(self, message, data):
        # 29.11 (Евгений: «никак не выйти из режима отправки на другой адрес, даже /admin не работает»):
        # любая команда (/admin, /start, /driver…) сбрасывает незаконченный шаг — команда срабатывает всегда
        if (message.text or '').startswith('/'):
            try:
                from aiogram import Dispatcher
                await Dispatcher.get_current().current_state(chat=message.chat.id, user=message.from_user.id) \
                    .reset_state(with_data=False)
            except Exception:
                pass
        key = ('msg', message.from_user.id, message.text or '') if message.text else None
        if key and _busy(key):  # то же самое сообщение, пока первое выполняется
            raise CancelHandler()
        _later(message.bot.send_chat_action(message.chat.id, 'typing'))
        if key:
            _start(data, key, message.bot, message.chat.id)

    async def on_post_process_message(self, message, results, data):
        await _finish(data)
