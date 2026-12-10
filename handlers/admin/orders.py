from aiogram import Dispatcher, Bot
from aiogram.dispatcher import FSMContext
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from sqlalchemy.ext.asyncio import AsyncSession
import config
from keyboard.key_admin import admin_menu, nds_menu, update_track_menu
from utils.db_query import *
from utils.service import choose_menu
from gs.gs import delete_row, write_admin, get_track_by_sheet, update_value
from gs.order_write import write_number


async def del_order(query: CallbackQuery, db: AsyncSession):
    tracks = await get_all_tracks_by_status_id(db, 'active')
    markup = InlineKeyboardMarkup(resize_keyboard=True, row_width=2)
    if len(tracks) == 0:
        await query.message.answer('\u0410\u043a\u0442\u0438\u0432\u043d\u044b\u0445 \u0437\u0430\u043a\u0430\u0437\u043e\u0432 \u043d\u0435\u0442', reply_markup=admin_menu())
        return
    for track in tracks:
        rider = await get_rider_by_user_id(db, track.user_id)
        from utils.route_short import short  # 25.11: маршрут на кнопке коротко, чтобы читался
        markup.add(InlineKeyboardButton(text=f'№{track.id} · {rider.username} · {short(track.track)}',
                                         callback_data=f"delorder_{track.id}"))
    await query.message.answer('\u0412\u044b\u0431\u0435\u0440\u0438\u0442\u0435, \u043a\u043e\u0442\u043e\u0440\u044b\u0435 \u043d\u0435\u043e\u0431\u0445\u043e\u0434\u0438\u043c\u043e \u0443\u0434\u0430\u043b\u0438\u0442\u044c', reply_markup=markup)


async def del_order_step_1(query: CallbackQuery, db: AsyncSession):
    track = query.data.split('_')[1]
    delete_row(track)
    await del_track(db, int(track))
    await query.message.answer(f'\u0417\u0430\u043a\u0430\u0437 \u2116{track} \u0443\u0441\u043f\u0435\u0448\u043d\u043e \u0443\u0434\u0430\u043b\u0435\u043d', reply_markup=admin_menu())


async def unpaid_markup(db):
    """Нерассчитанные заказы (статус unpay) кнопками, новые сверху; None — если всё рассчитано."""
    tracks = sorted(await get_all_tracks_by_status_id(db, 'unpay'), key=lambda t: t.id, reverse=True)
    if not tracks:
        return None, 0
    markup = InlineKeyboardMarkup(row_width=1)
    for track in tracks:
        from utils.route_short import short  # 25.11: маршрут на кнопке коротко, чтобы читался
        markup.add(InlineKeyboardButton(text=f'№{track.id} · {(track.time or "")[:5]} · {short(track.track)}',
                                        callback_data=f"conorder_{track.id}"))
    markup.add(InlineKeyboardButton(text='🔙 Назад', callback_data='menu_close'))
    return markup, len(tracks)


async def confirm_order(query: CallbackQuery, db: AsyncSession):
    markup, n = await unpaid_markup(db)
    if not markup:
        await query.message.answer('✅ Все заказы рассчитаны', reply_markup=admin_menu())
        return
    await query.message.answer(f'Не рассчитано заказов: {n}. Выберите заказ:', reply_markup=markup)

async def customer(query: CallbackQuery, state: FSMContext, db: AsyncSession, bot: Bot):
    track_id = query.data.split('_')[1]
    track = await get_all_tracks_by_id(db, int(track_id))
    rider = await get_rider_by_user_id(db, track.user_id)
    async with state.proxy() as data:
        data['id'] = track_id
    await query.message.answer(
        f'\u0417\u0430\u043a\u0430\u0437 \u2116{track.id} \u043f\u043e \u043c\u0430\u0440\u0448\u0440\u0443\u0442\u0443 {track.track} \u0412\u043e\u0434\u0438\u0442\u0435\u043b\u044c {rider.username} \u0437\u0430\u0432\u0435\u0440\u0448\u0451\u043d. \u041d\u0435\u043e\u0431\u0445\u043e\u0434\u0438\u043c\u043e \u0443\u043a\u0430\u0437\u0430\u0442\u044c \u0417\u0430\u043a\u0430\u0437\u0447\u0438\u043a\u0430 \u0438 \u0441\u0442\u043e\u0438\u043c\u043e\u0441\u0442\u044c')
    from utils import zayavka_queue as zq  # 1.12: заявки к заказу ещё нет — сначала сам склеиваю (как /glue)
    if not zq.full(zq.for_track(track_id)[1] or {}):
        from handlers.admin.glue_cmd import glue_all
        for text in await glue_all(bot):
            await query.message.answer(text)
    from handlers.admin.order_zayavka import hint_customer  # 24.11: заказ по заявке — заказчик из неё кнопкой
    # 7.12 (Евгений вписал сюда сумму 12000 — бот записал её заказчиком): сначала заказчик, сумма — следующим шагом
    await query.message.answer('Укажите заказчика: нажмите кнопку или впишите название (например, ООО «Ракета»).\n'
                               'Стоимость спрошу следующим шагом.', reply_markup=hint_customer(track_id))
    await state.set_state('wait_customer')


async def nds(message: Message, state: FSMContext):
    if (message.text or '').replace(' ', '').isdigit():  # 7.12: это сумма, а ждём заказчика
        await message.answer('Похоже на сумму — стоимость спрошу следующим шагом. Сейчас впишите заказчика '
                             '(название, например ООО «Ракета») или нажмите кнопку выше.')
        return
    from handlers.admin.customer_source import ask_source_or_pay  # 23.11: новый заказчик — «откуда пришёл?»
    await ask_source_or_pay(message, state)


async def money(query: CallbackQuery, state: FSMContext):
    money_type = query.data.split('_')[1]
    async with state.proxy() as data:
        data['type_money'] = money_type
        order_id = data.get('id')
    from handlers.admin.order_zayavka import hint_price  # 24.11: ставка из заявки кнопкой
    kb = hint_price(order_id)  # 7.12 (Евгений): «другую сумму — бот не говорит, что её нужно вписать»
    await query.message.answer('Укажите стоимость: ' + ('нажмите кнопку, если сумма как в заявке, или ' if kb else '')
                               + 'впишите сумму цифрами (например, 12000).', reply_markup=kb)
    await state.set_state('summ')


async def summ(message: Message, state: FSMContext, db: AsyncSession):
    await pay(message, state, db, message.text)


async def pay(message: Message, state: FSMContext, db: AsyncSession, summ_val):
    args = {'money': summ_val}
    async with state.proxy() as data:
        args['type'] = data['type_money']
        args['customer'] = data['customer']
        track_id = data['id']
    try:
        from utils.busy import busy, run
        async with busy(message, 'Записываю ставку и считаю З/П…'):
            await run(write_admin, track_id, args)
    except Exception:
        import logging
        logging.exception('Таблица: не записали стоимость заказа %s', track_id)
        await message.answer('Google Таблица сейчас не ответила. Отправьте стоимость ещё раз через минуту.')
        return
    await state.finish()
    from utils import pay_trip  # 1.12: заказ рассчитан — строка «Платёжного календаря» по таблице и заявке
    pay_trip.refresh(track_id)
    from utils.learn_examples import check_later  # 1.12: самообучение — прочитанное из заявки vs как рассчитали
    check_later(track_id)
    from utils.salary import apply_salary
    try:
        salary_text = await apply_salary(db, message.bot, track_id, summ_val)
    except Exception:
        import logging
        logging.exception('З/П: не посчитали по заказу %s', track_id)
        salary_text = 'З/П не посчитана — Google Таблица не ответила, проставьте стоимость ещё раз.'
    # 19.11: сразу показать оставшиеся нерассчитанные заказы (Евгений: «давал оставшиеся не рассчитанные»)
    markup, n = await unpaid_markup(db)
    tail = f'\n\nОсталось рассчитать: {n}' if markup else '\n\n✅ Все заказы рассчитаны'
    await message.answer(f'Стоимость по заказу №{track_id} проставлена. Заказчик: {args["customer"]}.\n{salary_text}{tail}',
                         reply_markup=markup or admin_menu())  # 24.11: видно, кого записали заказчиком
    try:  # 25.11: банк Точка — счёт/акт по заказу (если счёт уже выставлен из заявки — предложит только акт)
        from handlers.admin.bank_docs import menu
        from utils.bank_docs import key_for
        await menu(message, key_for(track_id=track_id))
    except Exception:
        import logging
        logging.exception('Банк: меню документов по заказу %s', track_id)


def register_admin_orders(dp: Dispatcher):
    dp.register_callback_query_handler(del_order, lambda call: call.data == "del_order")
    dp.register_callback_query_handler(del_order_step_1, lambda call: call.data.startswith("delorder_"), state="*")
    dp.register_callback_query_handler(confirm_order, lambda call: call.data == "confirm_order")
    dp.register_callback_query_handler(customer, lambda call: call.data.startswith("conorder_"), state="*")
    dp.register_message_handler(nds, state='wait_customer')
    dp.register_callback_query_handler(money, lambda call: call.data.startswith("payment_"), state="*")
    dp.register_message_handler(summ, state='summ')
    from handlers.admin.order_zayavka import register_order_zayavka
    register_order_zayavka(dp)
    from handlers.admin.order_edit import register_order_edit
    register_order_edit(dp)
