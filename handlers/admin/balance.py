"""💰 Зарплата — выплата водителю (Евгений 2.12 «да, исправить и спрашивать»):
- работает на любом шаге (state='*'), только у админа;
- в списке и в карточке видно, сколько к выплате;
- «Выплатить всю» и «Указать сумму» — перед списанием вопрос «Выплатить …?» с «✅ Да» / «Отмена»."""
from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

import config
from keyboard.key_admin import admin_menu
from utils.balance_text import after, label, short
from utils.db_query import get_rider_by_user_id, get_users, update_balance


def _btn(t, d):
    return InlineKeyboardButton(text=t, callback_data=d)


def _rub(x):
    return f'{int(x or 0):,}'.replace(',', ' ') + ' ₽'


def _admin(x):
    return x.from_user.id in config.admin


async def del_balance(query: CallbackQuery, state: FSMContext, db: AsyncSession):
    await state.finish()
    m = InlineKeyboardMarkup(row_width=1)
    for u in await get_users(db):
        m.add(_btn(f'{u.username} — {short(u.balance)}', f'salary_{u.user_id}'))
    await query.message.answer('💰 Кому выплатить зарплату? (рядом — сколько к выплате)', reply_markup=m)


async def del_user_balance(query: CallbackQuery, db: AsyncSession):
    uid = query.data.split('_')[1]
    rider = await get_rider_by_user_id(db, int(uid))
    m = InlineKeyboardMarkup(row_width=1)
    if (rider.balance or 0) > 0:
        m.add(_btn(f'Выплатить всю — {_rub(rider.balance)}', f'payout_all_{uid}'))
    m.add(_btn('Указать сумму', f'payout_{uid}'))
    head = f'{rider.username}: {label(rider.balance)}.'
    try:  # 28.12: ЗП за период — из Армады (источник), без расчёта в боте
        from utils.busy import run
        from utils import payroll_text
        extra = await run(payroll_text.summary_lines, rider.username)
        if extra:
            head += '\n\n' + extra
    except Exception:
        pass
    await query.message.answer(head, reply_markup=m)


def _confirm(uid, amount):
    return InlineKeyboardMarkup(row_width=2).add(_btn('✅ Да, выплатить', f'payok_{uid}_{int(amount)}'),
                                                 _btn('Отмена', 'payno'))


async def payout_all(query: CallbackQuery, db: AsyncSession):
    uid = query.data.split('_')[2]
    rider = await get_rider_by_user_id(db, int(uid))
    if (rider.balance or 0) <= 0:
        await query.message.answer(f'{rider.username}: {label(rider.balance)} — выплачивать нечего.')
        return
    await query.message.answer(f'Выплатить всю зарплату {rider.username} — {_rub(rider.balance)}? Останется 0 ₽.',
                               reply_markup=_confirm(uid, rider.balance or 0))


async def payout_step_1(query: CallbackQuery, state: FSMContext):
    async with state.proxy() as data:
        data['user_id'] = query.data.split('_')[1]
    await query.message.answer('Сколько выплатить? Напишите сумму числом, например 15000.')
    await state.set_state('payout')


async def payout_step_2(message: Message, state: FSMContext, db: AsyncSession):
    uid = (await state.get_data()).get('user_id')
    try:
        amount = int(str(message.text).replace(' ', '').replace('₽', '').strip())
        if amount <= 0:
            raise ValueError
    except ValueError:
        await message.answer('Напишите сумму числом, например 15000.')
        return
    await state.finish()
    rider = await get_rider_by_user_id(db, int(uid))
    await message.answer(f'Выплатить {rider.username} {_rub(amount)}? {after((rider.balance or 0) - amount)}.',
                         reply_markup=_confirm(uid, amount))


async def payout_ok(query: CallbackQuery, db: AsyncSession):
    _, uid, amount = query.data.split('_')
    rider = await get_rider_by_user_id(db, int(uid))
    left = (rider.balance or 0) - int(amount)
    await update_balance(db, int(uid), left)
    try:
        await query.message.delete()
    except Exception:
        pass
    await query.message.answer(f'✅ Выплачено {rider.username} {_rub(amount)}. ' + (f'Осталось к выплате {_rub(left)}.' if left >= 0 else f'{label(left)}.'),
                               reply_markup=admin_menu())


async def payout_no(query: CallbackQuery):
    try:
        await query.message.delete()
    except Exception:
        pass
    await query.message.answer('Отменил — ничего не списано.')


def register_admin_balance(dp: Dispatcher):
    dp.register_callback_query_handler(del_balance, lambda c: _admin(c) and c.data == 'del_balance', state='*')
    dp.register_callback_query_handler(del_user_balance, lambda c: _admin(c) and c.data.startswith('salary_'), state='*')
    dp.register_callback_query_handler(payout_all, lambda c: _admin(c) and c.data.startswith('payout_all_'), state='*')
    dp.register_callback_query_handler(payout_step_1, lambda c: _admin(c) and c.data.startswith('payout_'), state='*')
    dp.register_message_handler(payout_step_2, _admin, state='payout')
    dp.register_callback_query_handler(payout_ok, lambda c: _admin(c) and c.data.startswith('payok_'), state='*')
    dp.register_callback_query_handler(payout_no, lambda c: _admin(c) and c.data == 'payno', state='*')
