"""«Залили до полного?» и журнал заправок (Евгений 19.11): фактический расход методом полного бака."""
import datetime
import logging

from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

import config
from utils.busy import run
from utils.db_query import get_rider_by_user_id

NEXT = {'wait_odometr': 'Введите показания одометра на выгрузке', 'wait_close_shift': 'Введите конечный пробег'}


def _kb():
    m = InlineKeyboardMarkup(row_width=2)
    m.add(InlineKeyboardButton(text='Да, до полного', callback_data='rfull_yes'),
          InlineKeyboardButton(text='Нет', callback_data='rfull_no'))
    return m


async def ask_full(message, state: FSMContext, after):
    async with state.proxy() as data:
        data['after_full'] = after
    await message.answer('Залили до полного бака?', reply_markup=_kb())
    await state.set_state('wait_refuel_full')


async def on_full(query: CallbackQuery, state: FSMContext):
    async with state.proxy() as data:
        data['refuel_full'] = query.data == 'rfull_yes'
        after = data.get('after_full', 'wait_odometr')
    await query.message.answer(NEXT[after])
    await state.set_state(after)


async def save_refuel(message, state: FSMContext, db, track_id, odometer):
    """Если в этом шаге была заправка — записать её в «Заправки» и, если до полного, сказать расход по факту."""
    async with state.proxy() as data:
        liters = data.pop('refuel_liters', None)
        price = data.pop('fuel_price', '')
        full = data.pop('refuel_full', False)
        fuel_type = data.pop('fuel_type', None)
    if not liters:
        return
    from gs.refuels import add_refuel, car_of_track
    from gs.row_fill import _settings, car_consumption
    try:
        car = await run(car_of_track, track_id)
        rider = await get_rider_by_user_id(db, message.chat.id)
        fact, dist = await run(add_refuel, datetime.datetime.now().strftime('%d.%m.%Y'), car,
                               rider.username if rider else '', int(odometer), liters, price, full)
    except Exception:
        logging.exception('Заправки: не записали')
        return
    try:  # 24.12: факт топлива → заказ Армады (литры, цена, сумма, «до полного»)
        from utils import armada_sync
        extra = {'fuel_liters': liters, 'fuel_price': price, 'fuel_full': bool(full)}
        if fuel_type:
            extra['fuel_type'] = fuel_type
        armada_sync.push(track_id, **extra)
    except Exception:
        logging.exception('АРМАДА: топливо (заказ %s)', track_id)
    if fact:
        norm = await run(lambda: car_consumption(_settings(), car))
        text = (f'⛽ Расход по факту: {fact:g} л/100 км (за {dist} км с прошлой полной заправки)'
                + (f', норма {norm:g}' if norm else '') + '.')
        await message.answer(text)
        for admin in config.admin:
            if admin != message.chat.id:
                try:
                    await message.bot.send_message(admin, f'{car}: {text}')
                except Exception:
                    pass
    elif full:
        await message.answer('⛽ Записал полную заправку. Расход по факту бот посчитает со следующей полной.')
