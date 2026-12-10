"""Новый заказ — начинается с кнопки «На загрузке» (Евгений 18.11).

Порядок: ЕТО → «Выехал» (едет на загрузку) → «На загрузке» → машина (сама, если ЕТО прошла одна) →
одометр на погрузке → номер рейса за день ставится сам → маршрут → заказ создан (tracking.all_track).
"""
import datetime

from aiogram.dispatcher import FSMContext
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from sqlalchemy.ext.asyncio import AsyncSession

from utils.db_query import get_rider_by_user_id, get_all_car, get_car_by_id, get_all_tracks_by_user_id
from utils.service import choose_menu

ASK_ODOMETER = 'Введите показания одометра на погрузке'


async def _ask_odometer(message, state, car):
    async with state.proxy() as data:
        data['car_number'] = car.number
    await message.answer(f'Машина {car.number}.\n{ASK_ODOMETER}')
    await state.set_state('wait_mileage_order')


async def create_order(query: CallbackQuery, db: AsyncSession, state: FSMContext):
    rider = await get_rider_by_user_id(db, query.from_user.id)
    if not rider or not rider.status:
        markup = await choose_menu(query.from_user.id, db)
        await query.message.answer('Сначала откройте смену', reply_markup=markup)
        return
    cars = await get_all_car(db)
    ready = [c for c in cars if c.eto]
    if len(ready) == 1:
        await _ask_odometer(query.message, state, ready[0])
        return
    markup = InlineKeyboardMarkup(resize_keyboard=True, row_width=2)
    for car in (ready or cars):
        markup.add(InlineKeyboardButton(text=car.number, callback_data=f"car_{car.id}"))
    await query.message.answer('Выберите автомобиль', reply_markup=markup)


async def choose_car(query: CallbackQuery, state: FSMContext, db: AsyncSession):
    car = await get_car_by_id(db, int(query.data.split('_')[1]))
    if car.eto:
        await _ask_odometer(query.message, state, car)
    else:
        markup = await choose_menu(query.from_user.id, db)
        await query.message.answer('Пройдите ЕТО на этом автомобиле сначала. Авто не прошло проверку.', reply_markup=markup)


async def mileage_order(message: Message, state: FSMContext, db: AsyncSession):
    from utils.odometer import checked, today_prev  # 30.11: сегодняшнее ЕТО этой машины, а не вчерашний заказ
    tracks = await get_all_tracks_by_user_id(db, message.from_user.id)
    if await checked(message, state, today_prev(message.from_user.id, tracks)) is None:
        return
    # Номер рейса за сегодня — сам (Евгений 18.11): заказы этого водителя за сегодня + 1
    today = datetime.datetime.now().strftime('%d.%m.%Y')
    count = str(sum(1 for t in tracks if t.time == today) + 1)
    from handlers.user.zayavka_link import current_for
    zv, route = current_for(message.from_user.id)  # 24.11: есть заявка — маршрут из неё, не спрашиваем
    async with state.proxy() as data:
        data['mileage'] = message.text.strip().replace(' ', '')
        data['count'] = count
        data['order_zv'] = zv
    if zv:
        await message.answer(f'Рейс №{count} за сегодня. Маршрут из заявки: {route}')
        from handlers.user.order_save import save_order
        await save_order(message, state, db, route)
        return
    await message.answer(f'Рейс №{count} за сегодня. Введите маршрут')
    await state.set_state('mileage_to_track')
