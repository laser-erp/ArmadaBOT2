"""Новый заказ: маршрут введён → запись в базу и таблицу, сообщения админам (перенесено из tracking.py 24.11 без изменений)."""
import datetime

from aiogram.dispatcher import FSMContext
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

import config
from utils.db_query import *
from utils.text import text_order
from utils.service import choose_menu, send_message
from gs.gs import *


async def all_track(message: Message, state: FSMContext, db: AsyncSession):
    await save_order(message, state, db, message.text)


async def save_order(message: Message, state: FSMContext, db: AsyncSession, route):
    """24.11: маршрут — от водителя или из заявки (тогда заказ связан с заявкой: order_zv)."""
    args = {}
    dt = datetime.datetime.now()
    dt_time = dt.strftime('%d.%m.%Y %H:%M')
    dt = dt.strftime('%d.%m.%Y')

    async with state.proxy() as data:
        args['user_id'] = message.from_user.id
        args['time'] = dt
        args['mileage'] = data['mileage']
        args['track'] = route
        zv = data.get('order_zv')
        args['car_number'] = data['car_number']
        count = data['count']
        args['count'] = count

    if count == '1':
        from utils.busy import run
        start_mileage = int(await run(find_eto, args['car_number']))
        args['zero_mileage'] = int(args['mileage']) - start_mileage
    else:
        tracks = await get_all_tracks_by_user_id(db, message.chat.id)
        tracks_id = [i.id for i in tracks]
        tracks_id, tracks = zip(*[(b, a) for b, a in sorted(zip(tracks_id, tracks))])
        for track in reversed(tracks):
            if track.user_id == message.from_user.id:
                mileage_last = track.mileage
            break
        args['zero_mileage'] = int(args['mileage']) - int(mileage_last)

    rider = await get_rider_by_user_id(db, message.from_user.id)
    args['rider'] = rider.username
    args['dt_time'] = dt_time
    choose_result, id = await add_track(db, args)
    from utils import trip_status
    trip_status.reset(message.from_user.id)
    args['id'] = id
    from utils.busy import busy, run
    async with busy(message, 'Записываю заказ в таблицу…'):
        await run(write_google, args)  # 18.11: строки и формулы добавляет write_google
        if zv:
            from handlers.user.zayavka_link import link_order
            await link_order(zv, id)
    markup = await choose_menu(message.from_user.id, db)
    await message.answer(text_order.format(id, dt_time, rider.username, args['car_number'], args['track'], args['mileage']),
                         parse_mode='HTML', reply_markup=markup)

    for admin in config.admin:
        send_message(admin, f'\u041d\u043e\u0432\u044b\u0439 \u0437\u0430\u043a\u0430\u0437 \u043f\u0440\u0438\u043d\u044f\u043b {rider.username} \u043f\u043e \u043c\u0430\u0440\u0448\u0440\u0443\u0442\u0443 {args["track"]}')

    await state.finish()
