"""Новый заказ — начинается с кнопки «На загрузке» (Евгений 18.11).

Порядок: ЕТО → «Выехал» (едет на загрузку) → «На загрузке» → машина (сама, если ЕТО прошла одна) →
одометр на погрузке → номер рейса за день ставится сам → маршрут → заказ создан (tracking.all_track).
16.12 (аудит): ЕТО — по водителю (eto_today), а не по любой машине парка: водитель мог пройти ЕТО на другой
машине; после провала сегодня — машину не пускаем; записей eto_today ещё нет — как раньше, по отметке машины."""
import datetime

from aiogram.dispatcher import FSMContext
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from sqlalchemy.ext.asyncio import AsyncSession

from utils import eto_today
from utils.db_query import get_rider_by_user_id, get_all_car, get_car_by_id, get_all_tracks_by_user_id
from utils.service import choose_menu

ASK_ODOMETER = 'Введите показания одометра на погрузке'


async def _ask_odometer(message, state, car):
    async with state.proxy() as data:
        data['car_number'] = car.number
    await message.answer(f'Машина {car.number}.\n{ASK_ODOMETER}')
    await state.set_state('wait_mileage_order')


async def create_order(query: CallbackQuery, db: AsyncSession, state: FSMContext):
    """→ True, если водитель допущен (смена открыта, ЕТО есть) и машина выбрана / запрошен одометр."""
    uid = query.from_user.id
    rider = await get_rider_by_user_id(db, uid)
    if not rider or not rider.status:
        markup = await choose_menu(uid, db)
        await query.message.answer('Сначала откройте смену', reply_markup=markup)
        return False
    raw = eto_today.state(uid)  # был ли сегодня провал (для текста «найдена неисправность»)
    st = eto_today.driver(uid)
    if st is False:  # сегодня контроль не пройден — машину не пускаем
        markup = await choose_menu(uid, db)
        if raw is False:
            text = ('⛔ Выезжать нельзя: сегодня ЕТО не пройдено (найдена неисправность). '
                    'Устраните неисправность и пройдите ЕТО.')
        else:
            text = '⛔ Выезжать нельзя: сегодня ЕТО не пройдено. Сначала пройдите ЕТО.'
        await query.message.answer(text, reply_markup=markup)
        return False
    cars = await get_all_car(db)
    if st is True:
        # ЕТО водителя пройдено сегодня: подставляем машину, на которой он его проходил (last_car); нет/не нашли —
        # пускаем любую (мог пройти на другой — тогда она и записана последней)
        from utils import bank_store
        last = (bank_store.load('last_car') or {}).get(str(uid))
        ready = [c for c in cars if last and c.number == last] or cars
    else:  # записей eto_today ещё нет (миграция) — как раньше, по отметкам машин
        ready = [c for c in cars if c.eto]
    if not ready:
        markup = await choose_menu(uid, db)
        await query.message.answer('Сначала пройдите ЕТО — без него заказ не создать.', reply_markup=markup)
        return False
    if len(ready) == 1:
        await _ask_odometer(query.message, state, ready[0])
        return True
    markup = InlineKeyboardMarkup(resize_keyboard=True, row_width=2)
    for car in ready:
        markup.add(InlineKeyboardButton(text=car.number, callback_data=f"car_{car.id}"))
    await query.message.answer('Выберите автомобиль', reply_markup=markup)
    return True


async def choose_car(query: CallbackQuery, state: FSMContext, db: AsyncSession):
    uid = query.from_user.id
    car = await get_car_by_id(db, int(query.data.split('_')[1]))
    if not car:
        await query.message.answer('Машина не найдена.', reply_markup=await choose_menu(uid, db))
        return
    raw = eto_today.state(uid)
    st = eto_today.driver(uid)  # ЕТО водителя за сегодня; None — записей eto_today ещё нет (миграция)
    ok = st if st is not None else bool(car.eto)  # записей нет — по отметке машины
    if ok:
        await _ask_odometer(query.message, state, car)
    else:
        markup = await choose_menu(uid, db)
        if raw is False:
            text = ('Пройдите ЕТО заново: сегодня контроль не пройден (найдена неисправность). '
                    'Устраните неисправность и пройдите ЕТО.')
        else:
            text = 'Пройдите ЕТО на этом автомобиле сначала. Авто не прошло проверку.'
        await query.message.answer(text, reply_markup=markup)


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
