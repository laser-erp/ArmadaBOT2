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


async def save_order(message: Message, state: FSMContext, db: AsyncSession, route, user_id=None):
    """24.11: маршрут — от водителя или из заявки (тогда заказ связан с заявкой: order_zv).
    16.12 (аудит): user_id — для вызова из callback (query.message: from_user = бот, в MAX id=0; chat.id = водитель)."""
    uid = user_id if user_id is not None else message.chat.id  # в личке chat.id и есть водитель
    args = {}
    dt = datetime.datetime.now()
    dt_time = dt.strftime('%d.%m.%Y %H:%M')
    dt = dt.strftime('%d.%m.%Y')

    async with state.proxy() as data:
        args['user_id'] = uid
        args['time'] = dt
        args['mileage'] = data['mileage']
        args['track'] = route
        zv = data.get('order_zv')
        args['car_number'] = data['car_number']
        count = data['count']
        args['count'] = count

    from utils.busy import run
    if count == '1':
        start_mileage = int(await run(find_eto, args['car_number']))
        args['zero_mileage'] = int(args['mileage']) - start_mileage
    else:
        tracks = await get_all_tracks_by_user_id(db, uid)
        track = max(tracks, key=lambda t: t.id) if tracks else None
        if track is None:  # заказов почему-то нет — считаем от ЕТО, как первый рейс (не падаем)
            start_mileage = int(await run(find_eto, args['car_number']))
            args['zero_mileage'] = int(args['mileage']) - start_mileage
        else:
            args['zero_mileage'] = int(args['mileage']) - int(track.mileage)

    rider = await get_rider_by_user_id(db, uid)
    args['rider'] = rider.username
    args['dt_time'] = dt_time
    choose_result, id = await add_track(db, args)
    from utils import trip_status
    trip_status.reset(uid)
    args['id'] = id
    from utils.busy import busy
    async with busy(message, 'Записываю заказ в таблицу…'):
        await run(write_google, args)  # 18.11: строки и формулы добавляет write_google
        if zv:
            from handlers.user.zayavka_link import link_order
            await link_order(zv, id)
    markup = await choose_menu(uid, db)
    await message.answer(text_order.format(id, dt_time, rider.username, args['car_number'], args['track'], args['mileage']),
                         parse_mode='HTML', reply_markup=markup)

    # 16.12 (Евгений: «почему сообщение, что водитель принял заказ, приходит на „На загрузке“?»): это не принятие
    # заявки (оно было при «✅ Принял»), а СОЗДАНИЕ заказа — пишем понятно, с временем прибытия на загрузку.
    try:
        from utils import trip_times
        arr = trip_times.hm((trip_times.get(f'u{uid}') or {}).get('arrive', ''))
    except Exception:
        arr = '—'
    from utils.service import notify
    notify(config.admin, f'🚚 {rider.username} на загрузке — создан заказ №{id} (прибытие {arr}): {args["track"]}')
    try:  # 16.12: связка бот → АРМАДА (staging): выезд/прибытие/одометр на погрузке в заказ АРМАДА
        from utils import armada_sync, trip_times
        u = trip_times.get(f'u{uid}') or {}
        armada_sync.push_bg(id, depart_at=u.get('depart', ''), arrive_at=u.get('arrive', ''), start_odo=args.get('mileage'))
    except Exception:
        logging.exception('АРМАДА: связка при создании заказа %s', id)

    await state.finish()
