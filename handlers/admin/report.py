"""📊 Стоимость км — отчёт админу за месяц (Евгений 19.11)."""
import datetime

from aiogram import Dispatcher
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

import config
from gs.cost_report import report, MONTHS
from utils.busy import busy, run


def _months_kb():
    today = datetime.date.today()
    markup = InlineKeyboardMarkup(row_width=2)
    btns = []
    y, m = today.year, today.month
    for _ in range(4):
        btns.append(InlineKeyboardButton(text=f'{MONTHS[m - 1].capitalize()} {y}', callback_data=f'rep_{y}_{m}'))
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    markup.add(*btns)
    markup.add(InlineKeyboardButton(text='🔙 Назад', callback_data='menu_close'))
    return markup


async def choose_month(query: CallbackQuery):
    if query.from_user.id in config.admin:
        await query.message.answer('📊 Стоимость км — за какой месяц?', reply_markup=_months_kb())


async def show(query: CallbackQuery):
    if query.from_user.id not in config.admin:
        return
    _, y, m = query.data.split('_')
    async with busy(query.message, 'Считаю по таблице…'):
        try:
            text = await run(report, int(y), int(m))
        except Exception:
            import logging
            logging.exception('Отчёт стоимости км')
            text = 'Google Таблица не ответила — попробуйте через минуту.'
    # 3.12 (Евгений): окно для просмотра — «Назад» шаг назад (к выбору месяца) на месте, из выбора месяца — выход
    back = InlineKeyboardMarkup().add(InlineKeyboardButton(text='🔙 Назад', callback_data='rep_back'))
    try:
        await query.message.edit_text(text, reply_markup=back)
    except Exception:
        await query.message.answer(text, reply_markup=back)


async def back(query: CallbackQuery):
    try:
        await query.message.edit_text('📊 Стоимость км — за какой месяц?', reply_markup=_months_kb())
    except Exception:
        await query.message.answer('📊 Стоимость км — за какой месяц?', reply_markup=_months_kb())


def register_admin_report(dp: Dispatcher):
    dp.register_callback_query_handler(choose_month, lambda c: c.data == 'rep_menu', state='*')
    dp.register_callback_query_handler(back, lambda c: c.data == 'rep_back', state='*')
    dp.register_callback_query_handler(show, lambda c: c.data.startswith('rep_') and c.data not in ('rep_menu', 'rep_back'), state='*')
