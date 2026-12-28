import logging
from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import Message, CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession
from utils.service import choose_menu
from utils.db_query import add_message, get_rider_by_user_id
import config
from utils import trip_status


async def _user_start_handler(message: Message, state: FSMContext, db: AsyncSession, uid=None):
    uid = uid if uid is not None else message.from_user.id
    try:  # 28.12: /start — свежий статус заказа из Армады
        from utils import armada_order_pull
        armada_order_pull.invalidate()
    except Exception:
        pass
    markup = await choose_menu(uid, db)
    await message.answer_photo(open('photo/logo_welcome.png', 'rb'),
                               caption='<b>\u0414\u043e\u0431\u0440\u043e \u043f\u043e\u0436\u0430\u043b\u043e\u0432\u0430\u0442\u044c \u0432 \u043f\u0440\u043e\u0433\u0440\u0430\u043c\u043c\u0443 "\u0410\u0440\u043c\u0430\u0434\u0430"!</b>', parse_mode='HTML',
                               reply_markup=markup)
    await state.finish()


async def user_start(message: Message, state: FSMContext, db: AsyncSession):
    return await _user_start_handler(message, state, db)


async def back_menu_callback(query: CallbackQuery, state: FSMContext, db: AsyncSession):
    # 16.12 (аудит): у query.message.from_user — бот (в MAX id=0), поэтому меню строим по query.from_user.id
    await state.finish()
    await _user_start_handler(query.message, state, db, query.from_user.id)


async def eto_ok(query, db):
    """3.12 (Евгений: «если ЕТО не пройдено сегодня, то выехать нельзя») — нажал старую кнопку «Выехал» без ЕТО.
    16.12 (аудит): ЕТО — по водителю (eto_today), а не по любой машине парка."""
    from utils.eto_today import driver, state
    from utils.db_query import get_all_car
    raw = state(query.from_user.id)  # был ли сегодня провал (для текста «найдена неисправность»)
    st = driver(query.from_user.id)  # 16.12: по водителю; None — записей eto_today ещё нет (миграция)
    ok = st
    if ok is None:  # записей ещё нет (ЕТО до обновления) — по отметке машины, она обнуляется ночью
        ok = any(c.eto for c in await get_all_car(db))
    if ok:
        return True
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    m = InlineKeyboardMarkup().add(InlineKeyboardButton(text='🛠️ ЕТО', callback_data='eto'))
    await query.message.answer('⛔ Выезжать нельзя: сегодня ЕТО не пройдено' + (' (найдена неисправность)' if raw is False else '')
                               + '. Сначала пройдите ЕТО.', reply_markup=m)
    return False


async def departed(query: CallbackQuery, state: FSMContext, db: AsyncSession):
    from utils.db_query import get_all_tracks_by_user_id
    from utils import unload_facts as uf, unload_text as ut
    uid = query.from_user.id
    rider = await get_rider_by_user_id(db, uid)
    name = rider.username if rider else "Водитель"
    if not rider or not rider.status:  # 16.12: без открытой смены «Выехал» не отмечаем
        markup = await choose_menu(uid, db)
        await query.message.answer('Сначала откройте смену', reply_markup=markup)
        return
    if not await eto_ok(query, db):
        return
    active = [t for t in await get_all_tracks_by_user_id(db, uid) if t.status == 'active']
    st = trip_status.get(uid)
    if active:  # 16.12: заказ уже создан (загрузился / шаги выгрузки) — «Выехал» не откатывает статус
        track = max(active, key=lambda t: t.id)
        from utils import armada_order_pull as aop, armada_order_text as aot
        local_step = uf.next_step(track.id)
        arm = aop.order(track.id, force=True)  # 28.12: отметки в /v видны боту
        loaded = aop.loaded_done(track.id, st == 'loaded' or st in trip_status.UNLOAD or uf.started(track.id),
                                 local_step, arm)
        step = aop.next_step(track.id, local_step, arm)
        await query.message.answer(f'Заказ №{track.id} уже идёт. ' +
                                   (aot.hint(step, arm) if loaded else ut.next_hint('loaded')),
                                   reply_markup=await choose_menu(uid, db))
        return
    was_departed = st == 'departed'
    trip_status.set_departed(uid)
    try:  # 16.12: время выезда — для связки с АРМАДА (departAt)
        from utils import trip_times
        trip_times.depart(uid)
    except Exception:
        logging.exception('Выехал: время выезда')
    import datetime  # 2.12: время выпуска на линию — в путевой лист смены (первый «Выехал» за день)
    from utils.waybill import note
    note(uid, out_time=datetime.datetime.now().strftime('%d.%m.%Y %H:%M'))  # note пишет только пустое
    from handlers.user.zayavka_link import departed_info
    order, tail = departed_info(uid)  # 25.11: водителю — заказ, на который едет
    if not order:  # 1.12 (Евгений: «как водителю посмотреть, куда ему ехать?») — заявки в боте нет: сказать обоим
        order = '📋 Заявки на этот рейс в боте нет — адрес и время уточните у диспетчера.'
        tail = tail or ' — ⚠️ заявка водителю не отправлена (в карточке заявки нажмите на водителя)'
    if not was_departed:  # 16.12: повторный «Выехал» не дублирует уведомление админам
        from utils.service import notify_async
        await notify_async(query.bot, config.admin, f'🚛 {name} едет на загрузку{tail}')
    markup = await choose_menu(uid, db)
    text = 'Хорошей дороги! ' + (order + '\n\n' if order else '') + 'Когда приедете на погрузку — нажмите «На загрузке».'
    await query.message.answer(text, reply_markup=markup)


async def loading(query: CallbackQuery, state: FSMContext, db: AsyncSession):
    """«На загрузке» → сразу новый заказ: одометр на погрузке, маршрут (Евгений 18.11).
    11.12: если заказ уже идёт или бот уже ждёт одометр — заново не начинаем (водитель жал кнопку из старого
    сообщения и застревал: казалось, что кнопка не работает).
    16.12 (аудит): сначала проверяем смену и ЕТО/машину (create_order), и только потом — статус «на загрузке»,
    время прибытия и вопрос о времени; уведомление админам «на загрузке» шлёт order_save после создания заказа."""
    from utils.db_query import get_all_tracks_by_user_id
    uid = query.from_user.id
    active = [t for t in await get_all_tracks_by_user_id(db, uid) if t.status == 'active']
    if active:  # 11.12: второй заказ не создаём — сразу показываем, что делать дальше
        from utils import unload_facts as uf, unload_text as ut  # 15.12: подсказка — какой шаг сейчас
        from utils import armada_order_pull as aop, armada_order_text as aot
        local_step = uf.next_step(active[0].id)
        st = getattr(trip_status, 'get', lambda uid: None)(uid)
        arm = aop.order(active[0].id, force=True)  # 28.12: отметки в /v видны боту
        loaded = aop.loaded_done(active[0].id, st == 'loaded' or st in getattr(trip_status, 'UNLOAD', ())
                                 or uf.started(active[0].id), local_step, arm)
        step = aop.next_step(active[0].id, local_step, arm)
        markup = await choose_menu(uid, db)
        await query.message.answer(f'Заказ №{active[0].id} уже создан. ' +
                                   (aot.hint(step, arm) if loaded else ut.next_hint('loaded')),
                                   reply_markup=markup)
        return
    data = await state.get_data()
    st = await state.get_state()
    if st == 'wait_mileage_order' and data.get('car_number'):
        await query.message.answer(f'Жду цифру одометра на погрузке, например 285096. Машина {data["car_number"]}.')
        return
    # 15.12 (Евгений: «нажал На загрузке и ничего»): кнопка «На загрузке» из старого сообщения должна
    # работать из любого шага. Если одометр уже введён (ждём маршрут) — не спрашиваем его заново:
    # есть заявка → берём маршрут из неё и создаём заказ; нет — просто напоминаем ввести маршрут.
    if st == 'mileage_to_track' and data.get('mileage') and data.get('count'):
        from handlers.user.zayavka_link import current_for
        zv, route = current_for(uid)
        if zv:
            async with state.proxy() as d:
                d['order_zv'] = zv
            await query.message.answer(f'Рейс №{data["count"]} за сегодня. Маршрут из заявки: {route}')
            from handlers.user.order_save import save_order
            await save_order(query.message, state, db, route, user_id=uid)
            return
        await query.message.answer(f'Рейс №{data["count"]} за сегодня. Введите маршрут (например: '
                                   f'Юнтолово, Автобусная 5 — Металлострой, 5к48)')
        return
    from handlers.user.new_order import create_order
    if not await create_order(query, db, state):  # смена не открыта / ЕТО не пройдено — статус и время не трогаем
        return
    trip_status.set_loading(uid)
    from utils import trip_times  # 7.12: время прибытия — для почасовой ставки, водитель подтверждает
    from handlers.user.trip_time import ask as ask_time
    ref = trip_times.arrive(uid)  # фактическая отметка; расчёт — от времени в заявке, если оно есть
    if not trip_times.planned(None, uid):
        await ask_time(query.message, ref, 'arrive')

async def help(query: CallbackQuery, db: AsyncSession):
    markup = await choose_menu(query.from_user.id, db)
    await query.message.answer('\u042d\u0442\u043e \u043f\u043e\u043c\u043e\u0449\u044c, \u0437\u0434\u0435\u0441\u044c \u0431\u0443\u0434\u0443\u0442 \u0438\u043d\u0441\u0442\u0440\u0443\u043a\u0446\u0438\u0438', reply_markup=markup)


async def callback(query: CallbackQuery, state: FSMContext):
    await query.message.answer('\u041d\u0430\u043f\u0438\u0448\u0438\u0442\u0435 \u0438\u043d\u0442\u0435\u0440\u0435\u0441\u0443\u044e\u0449\u0438\u0439 \u0432\u0430\u0441 \u0432\u043e\u043f\u0440\u043e\u0441. \u041a\u0430\u043a \u0442\u043e\u043b\u044c\u043a\u043e \u043c\u044b \u043f\u043e\u043b\u0443\u0447\u0438\u043c \u043e\u0442\u0432\u0435\u0442, \u043c\u044b \u043e\u0442\u043f\u0440\u0430\u0432\u0438\u043c \u0435\u0433\u043e \u0432\u0430\u043c')
    await state.set_state('wait_message')


async def wait_message(message: Message, db: AsyncSession, state: FSMContext):
    await add_message(db, message.from_user.id, message.text)
    await message.answer('\u0421\u043e\u043e\u0431\u0449\u0435\u043d\u0438\u0435 \u043e\u0442\u043f\u0440\u0430\u0432\u043b\u0435\u043d\u043e \u0430\u0434\u043c\u0438\u043d\u0438\u0441\u0442\u0440\u0430\u0442\u043e\u0440\u0443')
    await state.finish()


def register_user_start(dp: Dispatcher):
    dp.register_message_handler(user_start, commands=["start"], state="*")
    # 15.12: «Выехал»/«На загрузке»/«Помощь» — из любого шага (state='*'), иначе в середине ввода
    # (одометр/маршрут/время) нажатие кнопки из старого сообщения молча игнорировалось.
    dp.register_callback_query_handler(departed, lambda call: call.data == "departed", state='*')
    dp.register_callback_query_handler(loading, lambda call: call.data == "loading", state='*')
    from handlers.user.loaded import register_loaded  # 1.12: «📦 Загрузился» → адрес выгрузки
    register_loaded(dp)
    from handlers.user.trip_time import register_trip_time  # 7.12: время прибытия/окончания — подтвердить
    register_trip_time(dp)
    from handlers.user.unload import register_unload  # 15.12: шаги факта разгрузки после «Загрузился»
    register_unload(dp)
    from handlers.user.no_docs import register_no_docs  # 2.12: «🚫 Документы на погрузке не дали»
    register_no_docs(dp)
    dp.register_callback_query_handler(help, lambda call: call.data == "help", state='*')
    dp.register_callback_query_handler(callback, lambda call: call.data == "callback", state='*')
    dp.register_message_handler(wait_message, state="wait_message")
    dp.register_callback_query_handler(back_menu_callback, lambda call: call.data == "back_menu", state='*')
