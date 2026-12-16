"""💸 Расход на машину (Евгений 19.11): машина → что купили → сумма → где → фото чека → лист «Расходы <номер>».

Вход: команда /expense (меню Telegram) и кнопка в админ-панели. Фото чека — админам в Telegram
(Диск пока не работает) и в files/expenses/ на сервере.
"""
import logging
import os

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from sqlalchemy.ext.asyncio import AsyncSession

import config
from utils.db_query import get_all_car, get_car_by_id, get_rider_by_user_id
from utils.service import choose_menu

SUPPLIERS = ['АвтоЛига', 'Юна', 'Балткам']


def _kb(rows):
    markup = InlineKeyboardMarkup(row_width=2)
    for row in rows:
        markup.row(*[InlineKeyboardButton(text=t, callback_data=d) for t, d in row])
    return markup


async def expense_start(message: Message, state: FSMContext, db: AsyncSession, user_id=None):
    # 16.12 (Евгений: «А я тогда кто?»): у владельца в MAX две привязки — «Евгений» (админ, Telegram 321922402) и
    # «Армада» (водитель 5803525583). Чек пришёл с админского аккаунта — карточки водителя у него нет, и кнопка
    # «💸 Внести в расходы» отвечала «Расходы вносят водители и админы бота». Админу разрешаем и без водителя.
    uid = user_id or (message.from_user.id if message.from_user else 0)
    rider = await get_rider_by_user_id(db, uid)
    if not rider and uid not in config.admin:
        await message.answer('Расходы вносят водители и админы бота.')
        return
    cars = await get_all_car(db)
    await state.finish()
    await message.answer('💸 Расход на машину. Выберите машину:',
                         reply_markup=_kb([[(c.number, f'exp_car_{c.id}')] for c in cars]))


async def cmd_expense(message: Message, state: FSMContext, db: AsyncSession):
    await expense_start(message, state, db)


async def btn_expense(query: CallbackQuery, state: FSMContext, db: AsyncSession):
    await expense_start(query.message, state, db, user_id=query.from_user.id)


async def car_chosen(query: CallbackQuery, state: FSMContext, db: AsyncSession):
    car = await get_car_by_id(db, int(query.data.split('_')[2]))
    async with state.proxy() as data:
        data['exp_car'] = car.number
    await query.message.answer(f'Машина {car.number}. Что купили или что сделали?\nНапример: «Патрубок интеркулера (впуск)»')
    await state.set_state('exp_name')


async def got_name(message: Message, state: FSMContext):
    async with state.proxy() as data:
        data['exp_name'] = (message.text or '').strip() or 'расход'
    await message.answer('Сумма, ₽?')
    await state.set_state('exp_sum')


async def got_sum(message: Message, state: FSMContext):
    try:
        amount = float((message.text or '').replace(' ', '').replace(',', '.').replace('₽', ''))
        if amount <= 0:
            raise ValueError
    except ValueError:
        await message.answer('Напишите сумму цифрами, например 1850')
        return
    async with state.proxy() as data:
        data['exp_sum'] = int(amount) if amount == int(amount) else amount
    rows = [[(s, f'exp_sup_{i}') for i, s in enumerate(SUPPLIERS)], [('Другое — напишу', 'exp_sup_other')]]
    await message.answer('Где покупали или ремонтировали?', reply_markup=_kb(rows))
    await state.set_state('exp_where')


async def sup_chosen(query: CallbackQuery, state: FSMContext):
    key = query.data.split('_')[2]
    if key == 'other':
        await query.message.answer('Напишите, где покупали (магазин или СТО)')
        return
    await _ask_photo(query.message, state, SUPPLIERS[int(key)])


async def sup_typed(message: Message, state: FSMContext):
    await _ask_photo(message, state, (message.text or '').strip() or 'магазин')


async def _ask_photo(message, state, supplier):
    async with state.proxy() as data:
        data['exp_sup'] = supplier
    # 2.12 (Евгений: «ок на всё»): свои деньги — в подотчёт и к возмещению (utils/advance), картой фирмы — как раньше
    await message.answer('Чем платили?', reply_markup=_kb([[('🏦 Картой/счётом фирмы', 'exp_pay_firm')],
                                                           [('💵 Своими деньгами (к возмещению)', 'exp_pay_own')]]))
    await state.set_state('exp_pay')


async def pay_chosen(query: CallbackQuery, state: FSMContext):
    async with state.proxy() as data:
        data['exp_own'] = query.data == 'exp_pay_own'
    await query.message.answer('Пришлите фото чека или нажмите «Без чека».', reply_markup=_kb([[('Без чека', 'exp_nophoto')]]))
    await state.set_state('exp_photo')


async def got_photo(message: Message, state: FSMContext, db: AsyncSession):
    os.makedirs('files/expenses', exist_ok=True)
    path = f'files/expenses/{message.photo[-1].file_unique_id}.jpg'
    try:
        await message.photo[-1].download(destination_file=path)
    except Exception:
        logging.exception('Расход: не сохранили фото чека')
        path = None
    await _save(message, state, db, message.from_user.id, message.photo[-1].file_id)


async def no_photo(query: CallbackQuery, state: FSMContext, db: AsyncSession):
    await _save(query.message, state, db, query.from_user.id, None)


async def _save(message, state, db, user_id, photo_id):
    async with state.proxy() as data:
        car, name, amount, sup = data.get('exp_car'), data.get('exp_name'), data.get('exp_sum'), data.get('exp_sup')
        own = data.get('exp_own')
    await state.finish()
    if own:
        sup = f'{sup}, свои деньги — к возмещению'
    from gs.expenses import add_expense
    try:
        from utils.busy import busy, run
        async with busy(message, 'Записываю расход в таблицу…'):
            sheet, row = await run(add_expense, car, name, amount, sup)
        text = f'💸 Записано в «{sheet}», строка {row}:\n{car} — {name}, {amount} ₽, {sup}'
    except Exception:
        logging.exception('Расход: не записали в таблицу')
        text = f'Google Таблица не ответила — расход НЕ записан: {car} — {name}, {amount} ₽, {sup}. Попробуйте позже.'
    if own:
        text += await _own(db, user_id, car, name, amount, sup)
    await message.answer(text, reply_markup=await choose_menu(user_id, db))
    rider = await get_rider_by_user_id(db, user_id)
    who = rider.username if rider else ('админ' if user_id in config.admin else '')
    for admin in config.admin:
        if admin == user_id:
            continue
        try:
            if photo_id:
                await message.bot.send_photo(admin, photo_id, caption=f'{text}\n({who})')
            else:
                await message.bot.send_message(admin, f'{text}\n({who})')
        except Exception:
            logging.exception('Расход: не отправили админу')


async def _own(db, user_id, car, name, amount, sup):
    """Свои деньги: чек — в авансовый отчёт (закрывает подотчёт), баланс водителя +сумма (фирма должна ему)."""
    import datetime
    from utils import advance
    from utils.balance_text import label
    from utils.db_query import update_balance
    try:
        rest = None  # подотчёт — только у директора (админа); водителю — просто к возмещению в баланс
        if user_id in config.admin:
            rest = advance.add_spent(datetime.date.today().strftime('%d.%m.%Y'), amount, f'{name} ({sup})', car)
        rider = await get_rider_by_user_id(db, user_id)
        if not rider:  # 16.12: админ без карточки водителя — только подотчёт, без баланса водителя
            if rest is None:
                return '\n💵 Записано в подотчёт (админ).'
            tail = f'остаток подотчёта {rest:,} ₽'.replace(',', ' ') if rest > 0 else 'подотчёт закрыт'
            return f'\n💵 В счёт подотчёта: {tail}.'
        new = int((rider.balance or 0) + amount)
        await update_balance(db, user_id, new)
        if rest is None:
            return f'\n💵 К возмещению водителю. Баланс: {label(new)}.'
        tail = f'остаток подотчёта {rest:,} ₽'.replace(',', ' ') if rest > 0 else 'подотчёт закрыт'
        return f'\n💵 В счёт подотчёта: {tail}. Баланс: {label(new)}.'
    except Exception:
        logging.exception('Расход своими: подотчёт/баланс')
        return '\n⚠️ В подотчёт не записал — напишите Claude.'


def register_user_expense(dp: Dispatcher):
    dp.register_message_handler(cmd_expense, commands=['expense'], state='*')
    dp.register_callback_query_handler(btn_expense, lambda c: c.data == 'expense_start', state='*')
    dp.register_callback_query_handler(car_chosen, lambda c: c.data.startswith('exp_car_'), state='*')
    dp.register_message_handler(got_name, state='exp_name')
    dp.register_message_handler(got_sum, state='exp_sum')
    dp.register_callback_query_handler(sup_chosen, lambda c: c.data.startswith('exp_sup_'), state='*')
    dp.register_message_handler(sup_typed, state='exp_where')
    dp.register_callback_query_handler(pay_chosen, lambda c: c.data in ('exp_pay_firm', 'exp_pay_own'), state='*')
    dp.register_message_handler(got_photo, state='exp_photo', content_types=['photo'])
    dp.register_callback_query_handler(no_photo, lambda c: c.data == 'exp_nophoto', state='*')
