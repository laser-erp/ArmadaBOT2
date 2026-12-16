"""«🗑 Убрать» — кнопка у сообщений бота (Евгений 16.12: «к каждому сообщению кнопку чтобы оно исчезало»).
Callback `delmsg` есть у каждого сообщения (utils/msg_delete.py — Telegram/MAX через RoutingBot; maxbot/outgoing.py — MAX).
Удаляем своё сообщение бота: в Telegram — message.delete(), в MAX — deleteMessage (через RoutingBot → outgoing)."""
import logging

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery


async def delmsg(query: CallbackQuery, state: FSMContext):
    try:
        await query.answer()
    except Exception:
        pass
    try:
        await query.message.delete()
        return
    except Exception:
        pass
    try:
        await query.bot.delete_message(query.message.chat.id, query.message.message_id)
    except Exception as e:
        logging.warning('Убрать сообщение: не вышло (%s)', str(e)[:160])
        try:
            await query.message.answer('Не получилось убрать сообщение — удалите его вручную.')
        except Exception:
            pass


def register_user_msg_delete(dp: Dispatcher):
    # до wait_hint (он последний fallback): иначе «delmsg» попадёт в подсказку «чего ждёт бот»
    dp.register_callback_query_handler(delmsg, lambda c: c.data == 'delmsg', state='*')
