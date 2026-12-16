import datetime
import logging
from aiogram import Dispatcher, Bot
from aiogram.dispatcher import FSMContext
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from sqlalchemy.ext.asyncio import AsyncSession
import config
from keyboard.key_user import oil_menu, water_menu, gur_menu, maslo_menu
from utils.db_query import get_all_car, get_car_by_id, get_rider_by_user_id, update_cars_status
from gs.gs import write_eto
from utils.service import choose_menu, send_message


async def eto(query: CallbackQuery, db: AsyncSession):
    # Проверка — открыта ли смена
    from utils.db_query import get_rider_by_user_id
    from utils.service import choose_menu
    rider = await get_rider_by_user_id(db, query.from_user.id)
    if not rider or not rider.status:
        markup = await choose_menu(query.from_user.id, db)
        await getattr(query, 'message', query).answer('Сначала откройте смену', reply_markup=markup)
        return
    cars = await get_all_car(db)
    markup = InlineKeyboardMarkup(resize_keyboard=True, row_width=2)
    for car in cars:
        markup.add(InlineKeyboardButton(text=car.number, callback_data=f"careto_{car.id}"))
    await getattr(query, 'message', query).answer('\u0412\u044b\u0431\u0435\u0440\u0438\u0442\u0435 \u0430\u0432\u0442\u043e\u043c\u043e\u0431\u0438\u043b\u044c \u0434\u043b\u044f \u043f\u0440\u043e\u0445\u043e\u0436\u0434\u0435\u043d\u0438\u044f \u0415\u0422\u041e', reply_markup=markup)


async def eto_step_1(query: CallbackQuery, db: AsyncSession, state: FSMContext):
    car_id = query.data.split('_')
    car_id = int(car_id[1])
    car = await get_car_by_id(db, car_id)
    uid = query.from_user.id
    # 16.12 (аудит): «уже пройдено» — по водителю (eto_today) и машине, на которой он проходил (last_car), а не по
    # car.eto: после провала можно пройти заново, а ЕТО другого водителя на этой машине не блокирует своё
    from utils import eto_today, bank_store
    last = (bank_store.load('last_car') or {}).get(str(uid))
    if eto_today.state(uid) is True and (not last or last == car.number):
        markup = await choose_menu(uid, db)
        await query.message.answer('\u041d\u0430 \u044d\u0442\u043e\u043c \u0430\u0432\u0442\u043e\u043c\u043e\u0431\u0438\u043b\u0435 \u0443\u0436\u0435 \u043f\u0440\u043e\u0439\u0434\u0435\u043d\u043e \u0415\u0422\u041e \u0441\u0435\u0433\u043e\u0434\u043d\u044f', reply_markup=markup)
        return
    async with state.proxy() as data:
        data['car_number'] = car.number
        data['car_id'] = car_id
    await query.message.answer(
        f'\u0412\u044b \u0432\u044b\u0431\u0440\u0430\u043b\u0438 \u0430\u0432\u0442\u043e\u043c\u043e\u0431\u0438\u043b\u044c \u0441 \u0433\u043e\u0441.\u043d\u043e\u043c\u0435\u0440\u043e\u043c {car.number}.\n\u0412\u0432\u0435\u0434\u0438\u0442\u0435 \u043f\u043e\u043a\u0430\u0437\u0430\u043d\u0438\u044f \u0441\u043f\u0438\u0434\u043e\u043c\u0435\u0442\u0440\u0430 \u043d\u0430 \u043d\u0430\u0447\u0430\u043b\u043e \u0434\u043d\u044f')
    await state.set_state('wait_mileage')


async def mileage(message: Message, state: FSMContext, db: AsyncSession):
    # 19.11: проверка одометра ЕТО — меньше прошлого или +1500 км → переспросить
    # 30.11: прошлый одометр — этой машины (последнее ЕТО по госномеру), а не последний заказ водителя
    from utils.busy import run
    from utils.odometer import checked, car_last, remember
    car = (await state.get_data()).get('car_number', '')
    value = await checked(message, state, await run(car_last, car))
    if value is None:
        return
    remember(message.from_user.id, car, value)
    async with state.proxy() as data:
        data['mileage'] = str(value)
    from handlers.user.eto_fuel import prompt  # 8.12: одометр как вечером → топливо предложить подтвердить
    await prompt(message, state, car, value)
    await state.set_state('wait_gas')


async def gas(message: Message, state: FSMContext):
    async with state.proxy() as data:
        data['gas'] = message.text
        car = data.get('car_number', '')
    from handlers.user.eto_fuel import check  # 8.12: расхождение с вечерним топливом — пометка и админам
    await check(message, state, message.text, car)
    # 24.11: было «Выберите уровень масла на щупе», а кнопки — литры на доливку (столбец G)
    await message.answer('Сколько осталось масла на доливку (в запасе)?', reply_markup=oil_menu())


async def water(query: CallbackQuery, state: FSMContext):
    oil_level = query.data.split('_')
    oil_level = oil_level[1]
    if oil_level == 'no':
        oil_level = 'Масла на доливку нет'
    async with state.proxy() as data:
        data['oil'] = oil_level
    await query.message.answer('\u041f\u0440\u043e\u0432\u0435\u0440\u044c\u0442\u0435 \u0443\u0440\u043e\u0432\u0435\u043d\u044c \u043e\u0445\u043b\u0430\u0436\u0434\u0430\u044e\u0449\u0435\u0439 \u0436\u0438\u0434\u043a\u043e\u0441\u0442\u0438', reply_markup=water_menu())


async def gur(query: CallbackQuery, state: FSMContext):
    water_level = query.data.split('_')
    water_level = water_level[1]
    if water_level == 'ser':
        water_level = '\u0421\u0435\u0440\u0435\u0434\u0438\u043d\u0430'
    elif water_level == 'max':
        water_level = '\u041c\u0430\u043a\u0441\u0438\u043c\u0443\u043c'
    else:
        water_level = '\u041c\u0438\u043d\u0438\u043c\u0443\u043c'
    async with state.proxy() as data:
        data['water'] = water_level
    await query.message.answer('\u041f\u0440\u043e\u0432\u0435\u0440\u044c\u0442\u0435 \u0443\u0440\u043e\u0432\u0435\u043d\u044c \u0436\u0438\u0434\u043a\u043e\u0441\u0442\u0438 \u0413\u0423\u0420', reply_markup=gur_menu())


async def maslo(query: CallbackQuery, state: FSMContext):
    gur_level = query.data.split('_')
    gur_level = gur_level[1]
    if gur_level == 'ser':
        gur_level = '\u0421\u0435\u0440\u0435\u0434\u0438\u043d\u0430'
    elif gur_level == 'max':
        gur_level = '\u041c\u0430\u043a\u0441\u0438\u043c\u0443\u043c'
    else:
        gur_level = '\u041c\u0438\u043d\u0438\u043c\u0443\u043c'
    async with state.proxy() as data:
        data['gur'] = gur_level
    await query.message.answer('\u0412\u044b\u0431\u0435\u0440\u0438\u0442\u0435 \u0443\u0440\u043e\u0432\u0435\u043d\u044c \u043c\u0430\u0441\u043b\u0430 \u0414\u0412\u0421', reply_markup=maslo_menu())


async def final_eto(query: CallbackQuery, db: AsyncSession, state: FSMContext):
    args = {}
    dt = datetime.datetime.now()
    dt = dt.strftime('%d.%m.%Y')
    maslo_val = query.data
    maslo_val = maslo_val.split('_')
    maslo_val = maslo_val[1]

    if maslo_val == 'ser':
        maslo_val = '\u0421\u0435\u0440\u0435\u0434\u0438\u043d\u0430'
    elif maslo_val == 'max':
        maslo_val = '\u041c\u0430\u043a\u0441\u0438\u043c\u0443\u043c'
    elif maslo_val == 'low':
        maslo_val = '\u0412\u044b\u0448\u0435 \u043c\u0438\u043d\u0438\u043c\u0443\u043c\u0430'
    elif maslo_val == 'higher':
        maslo_val = '\u0412\u044b\u0448\u0435 \u0441\u0435\u0440\u0435\u0434\u0438\u043d\u044b'
    else:
        maslo_val = '\u041c\u0438\u043d\u0438\u043c\u0443\u043c'

    have = await state.get_data()
    if not all(k in have for k in ('car_number', 'car_id', 'water', 'gur', 'gas', 'mileage', 'oil')):
        # 8.12 (Евгений: «бот завис»): данные ЕТО потерялись (перезапуск, второй телефон) — не молчим, начинаем заново
        await state.finish()
        markup = await choose_menu(query.from_user.id, db)
        await query.message.answer('⚠️ Данные ЕТО потерялись (бот перезапускался). Пройдите ЕТО заново — нажмите «🛠️ ЕТО».',
                                   reply_markup=markup)
        return
    async with state.proxy() as data:
        args['maslo'] = maslo_val
        args['user_id'] = query.from_user.id
        args['time'] = dt
        args['water'] = data['water']
        args['gur'] = data['gur']
        args['gas'] = data['gas']
        args['mileage'] = data['mileage']
        args['oil'] = data['oil']
        args['car_number'] = data['car_number']
        args['note'] = data.get('eto_note', '')
        car_id = data['car_id']

    args['car_id'] = car_id
    from handlers.user.eto_check import ask  # 2.12: проверка по п. 7 приказа № 9 → журнал и путевой лист
    await ask(query, state, args)


async def _where_to(message, user_id, markup):
    """1.12 (Евгений: «как водителю посмотреть, куда ему ехать?») — сразу после ЕТО: заказ на сегодня или «заявки нет».
    2.12 (Евгений: «если есть заказ, кнопка „Выехал“ должна быть привязана к нему, а не к ЕТО»): заказ есть —
    одно сообщение: ЕТО пройдено + заказ + кнопки «Выехал», «Закрыть смену» под ним. → True, если заказ показан."""
    try:
        import datetime
        from utils import zayavka_queue as zq
        from utils.zayavka_driver import message as order_text
        zid, meta = zq.mine(user_id, datetime.datetime.now())
        if zid:
            markup.inline_keyboard = [row for row in markup.inline_keyboard
                                      if not any(b.callback_data == 'zv_next' for b in row)]  # заказ уже здесь
            await message.answer('✅ ЕТО пройдено.\n\n' + order_text(meta.get('fields', {}), meta.get('extra', []))
                                 + '\n\nКогда выезжаете на погрузку — нажмите «Выехал».', reply_markup=markup)
            return True
    except Exception:
        logging.exception('ЕТО: не показали заказ водителю')
    return False


async def eto_cmd(message, db: AsyncSession, state: FSMContext):
    """3.12 (Евгений: смена со вчера не закрыта, водитель уже на загрузке, ЕТО не пройдено) — /eto в любой момент."""
    await state.reset_state(with_data=False)
    await eto(message, db)


def register_user_eto(dp: Dispatcher):
    dp.register_callback_query_handler(eto, lambda call: call.data == "eto")
    dp.register_message_handler(eto_cmd, commands=['eto'], state='*')
    dp.register_callback_query_handler(eto_step_1, lambda call: call.data.startswith("careto_"), state="*")
    dp.register_callback_query_handler(final_eto, lambda call: call.data.startswith("maslo_"), state="*")
    dp.register_message_handler(mileage, state="wait_mileage")
    dp.register_message_handler(gas, state="wait_gas")
    from handlers.user.eto_fuel import yes as fuel_yes, no as fuel_no
    dp.register_callback_query_handler(fuel_yes, lambda call: call.data == "etofu_yes", state="*")
    dp.register_callback_query_handler(fuel_no, lambda call: call.data == "etofu_no", state="*")
    dp.register_callback_query_handler(water, lambda call: call.data.startswith("oil_"), state="*")
    dp.register_callback_query_handler(gur, lambda call: call.data.startswith("water_"), state="*")
    dp.register_callback_query_handler(maslo, lambda call: call.data.startswith("gur_"), state="*")
    from handlers.user.eto_check import register_eto_check  # 2.12: проверка по приказу № 9
    register_eto_check(dp)
