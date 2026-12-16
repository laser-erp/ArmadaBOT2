"""Меню Telegram (кнопка «Меню» слева от поля ввода): Инструкция, Личный кабинет, Связаться с администратором (Евгений 18.11).

Команды вызывают те же обработчики, что и прежние кнопки.
Евгений 24.11: админам в меню ещё «Админ-панель» и «Режим водителя» — кнопки из панелей убраны.
"""
import logging

from types import SimpleNamespace

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import Message, BotCommand, BotCommandScopeChat
from sqlalchemy.ext.asyncio import AsyncSession

from handlers.user.start import help as help_handler, callback as callback_handler
from handlers.user.cabinet import cabinet as cabinet_handler

COMMANDS = [
    BotCommand('start', '🏠 Главное меню'),
    BotCommand('help', 'ℹ️ Инструкция'),
    BotCommand('cabinet', '👤 Личный кабинет'),
    BotCommand('support', '📞 Связаться с администратором'),
    BotCommand('expense', '💸 Расход на машину'),
]
ADMIN_COMMANDS = [BotCommand('admin', '🛡 Админ-панель'), BotCommand('driver', '🚛 Режим водителя')] + COMMANDS
# 8.12 (Евгений: «зачем в меню админа кабинет, связь с админом и режим водителя?»): админу — только своё; /driver по-прежнему работает, если набрать
ADMIN_MENU = [BotCommand('admin', '🛡 Админ-панель'), BotCommand('oplata', '💳 Оплаты: кто, сколько, когда'),
              BotCommand('scheta', '🧾 Счета поставщиков'), BotCommand('razgruzka', '🚚 Факт разгрузки')] + \
    [c for c in COMMANDS if c.command in ('start', 'help', 'expense')]  # 16.12: /oplata и /scheta — в меню (в MAX тоже)


async def setup_commands(bot, admins):
    await bot.set_my_commands(COMMANDS)
    for chat_id in admins:
        try:
            await bot.set_my_commands(ADMIN_MENU, scope=BotCommandScopeChat(chat_id))
        except Exception:  # админ ещё не запускал бота — у него обычное меню
            logging.exception('Меню админа %s не поставили', chat_id)


def _as_query(message: Message):
    return SimpleNamespace(message=message, from_user=message.from_user, data='')


async def cmd_help(message: Message, db: AsyncSession):
    await help_handler(_as_query(message), db)


async def cmd_cabinet(message: Message, db: AsyncSession):
    await cabinet_handler(_as_query(message), db)


async def cmd_support(message: Message, state: FSMContext):
    await callback_handler(_as_query(message), state)


def register_menu_commands(dp: Dispatcher):
    dp.register_message_handler(cmd_help, commands=["help"], state="*")
    dp.register_message_handler(cmd_cabinet, commands=["cabinet"], state="*")
    dp.register_message_handler(cmd_support, commands=["support"], state="*")
