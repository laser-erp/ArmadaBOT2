"""📅 Дни выплаты ЗП — админ меняет дни выплаты и когда напоминать (Евгений 24.11: «сделать возможность менять эти даты»).

Хранится в bot_settings.json (utils/bot_settings.py); напоминание (utils/scheduler.py) читает его каждый день в 15:00.
"""
import re

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

import config
from utils import bot_settings
from utils.salary_notice import next_payday

BEFORE = {0: 'в день выплаты', 1: 'за 1 день', 2: 'за 2 дня'}


def _menu():
    s = bot_settings.load()
    markup = InlineKeyboardMarkup(row_width=3)
    markup.add(InlineKeyboardButton(text='✏️ Изменить дни выплаты', callback_data='pset_days'))
    markup.add(*[InlineKeyboardButton(text=('✅ ' if s['remind_before'] == k else '') + v, callback_data=f'pset_before_{k}')
                 for k, v in BEFORE.items()])
    markup.add(InlineKeyboardButton(text='🔙 Назад', callback_data='menu_close'))
    return markup


def _text():
    s = bot_settings.load()
    days = ' и '.join(str(d) for d in s['pay_days'])
    return (f'📅 Дни выплаты ЗП: {days} числа\n'
            f'Напоминание: {BEFORE.get(s["remind_before"], s["remind_before"])}, в 15:00\n'
            f'Ближайшая выплата: {next_payday().strftime("%d.%m.%Y")}')


def parse_days(text):
    """«10 25», «10, 25» → [10, 25]; два разных числа 1–31, иначе None."""
    nums = [int(x) for x in re.findall(r'\d+', text or '')]
    if len(nums) != 2 or len(set(nums)) != 2 or not all(1 <= n <= 31 for n in nums):
        return None
    return sorted(nums)


async def show(query: CallbackQuery, state: FSMContext):
    if query.from_user.id not in config.admin:
        return
    await state.finish()
    await query.message.answer(_text(), reply_markup=_menu())


async def ask_days(query: CallbackQuery, state: FSMContext):
    if query.from_user.id not in config.admin:
        return
    await query.message.answer('Введите два дня выплаты через пробел, например: 10 25')
    await state.set_state('pset_days')


async def save_days(message: Message, state: FSMContext):
    days = parse_days(message.text)
    if not days:
        await message.answer('Нужно два разных числа от 1 до 31, например: 10 25')
        return
    bot_settings.save(pay_days=days)
    await state.finish()
    await message.answer('Сохранил.\n\n' + _text(), reply_markup=_menu())


async def set_before(query: CallbackQuery):
    if query.from_user.id not in config.admin:
        return
    k = int(query.data.rsplit('_', 1)[1])
    if k in BEFORE:
        bot_settings.save(remind_before=k)
    await query.message.answer('Сохранил.\n\n' + _text(), reply_markup=_menu())


def register_admin_settings(dp: Dispatcher):
    dp.register_callback_query_handler(show, lambda c: c.data == 'pset_menu', state='*')
    dp.register_callback_query_handler(ask_days, lambda c: c.data == 'pset_days', state='*')
    dp.register_callback_query_handler(set_before, lambda c: c.data.startswith('pset_before_'), state='*')
    dp.register_message_handler(save_days, state='pset_days')
