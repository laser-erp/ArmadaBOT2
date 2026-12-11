"""📊 /den — итог дня: заказы, выручка, пробег, ₽ за км и недозаработали ли. /den 11.12 — за конкретный день.
Плюс каждый вечер в 20:30 бот сам присылает итог дня (как и просил Евгений 12.12)."""
import datetime
import logging

from aiogram import Dispatcher
from aiogram.types import Message

import config
from utils.busy import run

WEEKDAYS = ('пн', 'вт', 'ср', 'чт', 'пт', 'сб', 'вс')


def _day(arg=''):
    """'12.12' / '12.12.2026' / '' (сегодня) → date."""
    arg = (arg or '').strip()
    today = datetime.date.today()
    if not arg:
        return today
    parts = arg.split('.')
    try:
        if len(parts) == 2:
            return datetime.date(today.year, int(parts[1]), int(parts[0]))
        if len(parts) == 3:
            return datetime.date(int(parts[2]), int(parts[1]), int(parts[0]))
    except ValueError:
        pass
    return None


def report(day):
    """Текст отчёта за день (читает «Основную таблицу»)."""
    from gs.gs import _book
    from utils import day_stats
    rows = _book().worksheet('Основная таблица 2023').get_all_values()
    orders = day_stats.day_orders(rows, day)
    return day_stats.text(day, orders)


async def den_cmd(message: Message):
    if message.from_user.id not in config.admin:
        return
    day = _day(message.get_args())
    if not day:
        await message.answer('Не понял дату. Напишите так: /den 11.12')
        return
    try:
        await message.answer(await run(report, day))
    except Exception as e:
        logging.exception('Итог дня')
        await message.answer(f'Не смог посчитать день: {type(e).__name__} {str(e)[:150]}')


async def evening_job(bot):
    """20:30 — итог дня админам (если были заказы)."""
    try:
        text = await run(report, datetime.date.today())
        if 'заказов нет' in text:
            return
        for admin in config.admin:
            await bot.send_message(admin, text)
    except Exception:
        logging.exception('Итог дня: вечерняя сводка')


def register_day_view(dp: Dispatcher):
    dp.register_message_handler(den_cmd, commands=['den'], state='*')
