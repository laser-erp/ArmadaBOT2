from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import Message, CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession
from keyboard.key_admin import admin_menu
from utils.db_query import add_rider, delete_rider, add_car, get_message_by_id
from gs.gs import add_rider_gs, add_cars_gs


async def add_rider_bot(query: CallbackQuery, state: FSMContext):
    await query.message.answer('\u041e\u0442\u043f\u0440\u0430\u0432\u044c\u0442\u0435 user_id')
    await state.set_state('wait_user_add')


async def wait_user_add(message: Message, state: FSMContext):
    await state.update_data(user_id=message.text)
    await message.answer('\u0412\u0432\u0435\u0434\u0438\u0442\u0435 \u0444\u0430\u043c\u0438\u043b\u0438\u044e \u0438 \u0438\u043d\u0438\u0446\u0438\u0430\u043b\u044b \u0432\u043e\u0434\u0438\u0442\u0435\u043b\u044f')
    await state.set_state('username')


async def write_rider(message: Message, state: FSMContext, db: AsyncSession):
    info = await state.get_data()
    user_id = info['user_id']
    username = message.text
    if await add_rider(db, user_id, username):
        add_rider_gs(username)
        await message.answer(f'\u0412\u043e\u0434\u0438\u0442\u0435\u043b\u044c {username} \u0443\u0441\u043f\u0435\u0448\u043d\u043e \u0434\u043e\u0431\u0430\u0432\u043b\u0435\u043d', reply_markup=admin_menu())
    else:
        await message.answer(f'\u041f\u0440\u0438 \u0434\u043e\u0431\u0430\u0432\u043b\u0435\u043d\u0438\u0438 \u0432\u043e\u0434\u0438\u0442\u0435\u043b\u044f {username} \u043f\u0440\u043e\u0438\u0437\u043e\u0448\u043b\u0430 \u043e\u0448\u0438\u0431\u043a\u0430, \u043f\u043e\u043f\u0440\u043e\u0431\u0443\u0439\u0442\u0435 \u0441\u043d\u043e\u0432\u0430',
                             reply_markup=admin_menu())
    await state.finish()


async def del_rider(query: CallbackQuery, state: FSMContext):
    await query.message.answer('\u0412\u0432\u0435\u0434\u0438\u0442\u0435 id \u043f\u043e\u043b\u044c\u0437\u043e\u0432\u0430\u0442\u0435\u043b\u044f, \u043a\u043e\u0442\u043e\u0440\u043e\u0433\u043e \u0445\u043e\u0442\u0438\u0442\u0435 \u0443\u0434\u0430\u043b\u0438\u0442\u044c')
    await state.set_state('wait_del_rider')


async def del_rider_db(message: Message, state: FSMContext, db: AsyncSession):
    user_id = message.text
    if await delete_rider(db, user_id):
        await message.answer(f'\u0412\u043e\u0434\u0438\u0442\u0435\u043b\u044c {user_id} \u0443\u0441\u043f\u0435\u0448\u043d\u043e \u0443\u0434\u0430\u043b\u0435\u043d', reply_markup=admin_menu())
    else:
        await message.answer(f'\u041f\u0440\u0438 \u0443\u0434\u0430\u043b\u0435\u043d\u0438\u0438 \u0432\u043e\u0434\u0438\u0442\u0435\u043b\u044f {user_id} \u043f\u0440\u043e\u0438\u0437\u043e\u0448\u043b\u0430 \u043e\u0448\u0438\u0431\u043a\u0430, \u043f\u043e\u043f\u0440\u043e\u0431\u0443\u0439\u0442\u0435 \u0441\u043d\u043e\u0432\u0430',
                             reply_markup=admin_menu())
    await state.finish()


async def add_cars_bot(query: CallbackQuery, state: FSMContext):
    await query.message.answer('\u041e\u0442\u043f\u0440\u0430\u0432\u044c\u0442\u0435 \u043d\u043e\u043c\u0435\u0440 \u043c\u0430\u0448\u0438\u043d\u044b \u0432 \u0444\u043e\u0440\u043c\u0430\u0442\u0435 "\u0412657\u0422\u041c 38"')
    await state.set_state('wait_number_car')


async def write_car(message: Message, state: FSMContext, db: AsyncSession):
    """29.11: номер без пробелов, заглавными (как М277НО198); причина ошибки — в ответе; таблица — не мешает."""
    import logging
    import re
    number = re.sub(r'[\s"\'«»“”„]+', '', message.text or '').upper()  # без пробелов и кавычек
    await state.finish()
    ok, why = await add_car(db, number)
    if not ok:
        await message.answer(f'❌ Машину {number} не добавил: {why}', reply_markup=admin_menu())
        return
    try:
        add_cars_gs(number)
    except Exception:
        logging.exception('Машина %s: не записали в «Настройки 2022»', number)
    await message.answer(f'✅ Машина {number} добавлена', reply_markup=admin_menu())


async def send_notification(query: CallbackQuery, db: AsyncSession, bot, state: FSMContext):
    number = query.data.split('_')[1]
    message = await get_message_by_id(db, int(number))
    from utils.service import choose_menu
    markup_user = await choose_menu(message.user_id, db)
    await bot.send_message(message.user_id, '\u0412\u0430\u0448\u0435 \u0441\u043e\u043e\u0431\u0449\u0435\u043d\u0438\u0435 \u043f\u0440\u043e\u0447\u0438\u0442\u0430\u043d\u043e \u0440\u0443\u043a\u043e\u0432\u043e\u0434\u0441\u0442\u0432\u043e\u043c', reply_markup=markup_user)
    await state.finish()
    await query.message.answer('\u0412\u0430\u0448\u0435 \u043f\u043e\u0434\u0442\u0432\u0435\u0440\u0436\u0434\u0435\u043d\u0438\u0435 \u043e\u0442\u043f\u0440\u0430\u0432\u043b\u0435\u043d\u043e', reply_markup=admin_menu())


def register_admin_riders(dp: Dispatcher):
    dp.register_callback_query_handler(add_rider_bot, lambda call: call.data == "add_rider", state='*')
    dp.register_message_handler(wait_user_add, state='wait_user_add')
    dp.register_message_handler(write_rider, state='username')
    dp.register_callback_query_handler(del_rider, lambda call: call.data == "del_rider", state='*')
    dp.register_message_handler(del_rider_db, state='wait_del_rider')
    dp.register_callback_query_handler(add_cars_bot, lambda call: call.data == "add_cars", state='*')
    dp.register_message_handler(write_car, state='wait_number_car')
    dp.register_callback_query_handler(send_notification, lambda call: call.data.startswith("message_"), state="*")
