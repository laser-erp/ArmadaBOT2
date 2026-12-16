"""Перед закрытием смены — была ли заправка (Евгений 18.11). Литры → «ЕТО», столбец K (как при закрытии заказа)."""
import logging

from aiogram.dispatcher import FSMContext
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from sqlalchemy.ext.asyncio import AsyncSession

from utils.db_query import get_all_tracks_by_user_id
from utils.service import choose_menu
from utils import trip_status
from gs.eto_fuel import add_refuel_liters


def _fuel_menu():
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(InlineKeyboardButton(text='Да', callback_data="sfuel_yes"),
               InlineKeyboardButton(text='Нет', callback_data="sfuel_no"))
    return markup


async def _guard(obj, db):
    """16.12 (аудит): идёт заказ (trip_status или активный заказ в БД) — смену не закрываем; → True — уже подсказали."""
    uid = obj.from_user.id
    if not await trip_status.busy(db, uid):
        return False
    msg = getattr(obj, 'message', None) or obj
    await msg.answer('Идёт заказ — сначала закройте его, потом смену.', reply_markup=await choose_menu(uid, db))
    return True


async def close_shift(query: CallbackQuery, state: FSMContext, db: AsyncSession):
    """«Да, закрыть смену» → сначала про заправку."""
    if await _guard(query, db):  # 16.12: старая кнопка «Да» при активном заказе
        return
    await query.message.answer('Заправляли машину после последнего заказа?', reply_markup=_fuel_menu())


async def shift_fuel_no(query: CallbackQuery, state: FSMContext, db: AsyncSession):
    if await _guard(query, db):
        return
    await query.message.answer('Введите конечный пробег')
    await state.set_state('wait_close_shift')


async def shift_fuel_yes(query: CallbackQuery, state: FSMContext, db: AsyncSession):
    if await _guard(query, db):
        return
    # 24.11 (Евгений): «при закрытии смены не спросил стоимость литра» — как при закрытии заказа: цена, потом литры
    await query.message.answer('Напишите стоимость литра топлива')
    await state.set_state('wait_shift_price')


async def shift_price(message: Message, state: FSMContext, db: AsyncSession):
    """Цена литра → в «Заправки» вместе с литрами (refuel_full.save_refuel берёт data['fuel_price'])."""
    if await _guard(message, db):
        await state.finish()
        return
    text = (message.text or '').replace(',', '.').replace('₽', '').replace('руб', '').strip()
    try:
        price = float(text)
        if not 10 <= price <= 500:
            raise ValueError
    except ValueError:
        await message.answer('Напишите цену за литр числом, например 62,5')
        return
    async with state.proxy() as data:
        data['fuel_price'] = f'{price:g}'.replace('.', ',')
    await message.answer('Сколько литров заправили?')
    await state.set_state('wait_shift_liters')


async def shift_liters(message: Message, state: FSMContext, db: AsyncSession):
    if await _guard(message, db):
        await state.finish()
        return
    try:
        liters = float(message.text.replace(',', '.').strip())
        if liters <= 0 or liters > 500:
            raise ValueError
    except ValueError:
        await message.answer('Напишите число литров, например 40 или 35,5')
        return
    tracks = await get_all_tracks_by_user_id(db, message.from_user.id)
    ok = False
    if tracks:
        last = max(tracks, key=lambda t: t.id)
        try:
            ok, _ = add_refuel_liters(last.id, liters)
        except Exception:
            logging.exception('Заправка при закрытии смены: не записали литры')
    if not ok:
        await message.answer('Не нашёл сегодняшнее ЕТО — литры не записаны, сообщите админу.')
    async with state.proxy() as data:
        data['refuel_liters'] = liters
    from handlers.user.refuel_full import ask_full
    await ask_full(message, state, 'wait_close_shift')  # 19.11
