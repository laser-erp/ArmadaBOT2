"""Кнопки под /model: «✏️ Ставка», «✏️ Рейсов», «🔄 Взять ноябрь/декабрь», «📊 Пересчитать».
Всё пишется в лист «Модель» — чат и таблица показывают одно и то же (12.12: «если так сделать в таблице тоже
будет меняться?» — да, источник один)."""
import datetime
import logging

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, Message

import config
from utils.busy import run


def _book():
    from gs.gs import _book as b
    return b()


async def ask_rate(query: CallbackQuery, state: FSMContext):
    await state.set_state('model_rate')
    await query.message.answer('Напишите ставку за рейс, ₽ (например 9500):')


async def ask_trips(query: CallbackQuery, state: FSMContext):
    await state.set_state('model_trips')
    await query.message.answer('Сколько рейсов в месяц? (например 30):')


async def got(message: Message, state: FSMContext):
    from gs import model_sheet
    st = await state.get_state()
    key = 'rate' if st == 'model_rate' else 'trips'
    try:
        val = float(str(message.text).replace(' ', '').replace(',', '.'))
    except (TypeError, ValueError):
        await message.answer('Не понял число. Напишите цифрами, например 9500.')
        return
    ok = await run(model_sheet.set_param, _book(), key, val)
    await state.finish()
    await message.answer(('Записал: ' if ok else 'Не нашёл строку в листе, но посчитаю: ') +
                         (f'ставка {val:.0f} ₽' if key == 'rate' else f'рейсов {val:.0f}'))
    from handlers.admin.model_view import model_cmd
    await model_cmd(message)


def _fact(month_shift=0):
    """Факт месяца: (рейсы, средняя ставка, средний км) по «Основной таблице»."""
    import datetime as dt
    from utils import day_stats
    today = dt.date.today()
    y, m = today.year, today.month
    for _ in range(month_shift):
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    rows = _book().worksheet('Основная таблица 2023').get_all_values()
    orders = []
    d = dt.date(y, m, 1)
    while d.month == m:
        orders += day_stats.day_orders(rows, d)
        d += dt.timedelta(days=1)
    if not orders:
        return None
    n = len(orders)
    rate = sum(o['rate'] for o in orders) / n
    km = sum(o['km'] for o in orders) / n
    return n, rate, km


async def take_prev(query: CallbackQuery, state: FSMContext):
    """Взять прошлый (полный) месяц."""
    got_ = await run(_fact, 1)
    if not got_:
        await query.message.answer('За прошлый месяц заказов не нашёл.')
        return
    n, rate, km = got_
    await _apply(query, n, rate, km, 'прошлый месяц')


async def take_cur(query: CallbackQuery, state: FSMContext):
    """Взять текущий месяц как есть (он ещё не закрыт)."""
    got_ = await run(_fact, 0)
    if not got_:
        await query.message.answer('В этом месяце заказов пока нет.')
        return
    n, rate, km = got_
    await _apply(query, n, rate, km, 'этот месяц (не закрыт)')


async def _apply(query, n, rate, km, what):
    from gs import model_sheet
    book = _book()
    for key, val in (('trips', round(n)), ('rate', round(rate)), ('km', round(km))):
        await run(model_sheet.set_param, book, key, val)
    await query.message.answer(f'Взял факт ({what}): {n} рейсов, ставка {rate:,.0f} ₽, {km:,.0f} км.'
                               .replace(',', ' '))
    from handlers.admin.model_view import model_cmd
    await model_cmd(query.message)


async def recalc(query: CallbackQuery):
    from handlers.admin.model_view import model_cmd
    await model_cmd(query.message)


def register_model_edit(dp: Dispatcher):
    admin = lambda x: x.from_user.id in config.admin  # noqa: E731
    dp.register_callback_query_handler(ask_rate, lambda c: c.data == 'mdr' and admin(c), state='*')
    dp.register_callback_query_handler(ask_trips, lambda c: c.data == 'mdt' and admin(c), state='*')
    dp.register_callback_query_handler(take_prev, lambda c: c.data == 'mdn' and admin(c), state='*')
    dp.register_callback_query_handler(take_cur, lambda c: c.data == 'mdd' and admin(c), state='*')
    dp.register_callback_query_handler(recalc, lambda c: c.data == 'mdre' and admin(c), state='*')
    dp.register_message_handler(got, state=['model_rate', 'model_trips'])
