from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from sqlalchemy.ext.asyncio import AsyncSession
from keyboard.key_admin import update_eto_menu, back_menu_upload_eto
from utils.db_query import get_all_car, get_car_by_id
from gs.gs import find_eto_update, get_info_eto, update_value_eto


async def update_eto(query: CallbackQuery, db: AsyncSession):
    cars = await get_all_car(db)
    markup = InlineKeyboardMarkup(resize_keyboard=True, row_width=2)
    for car in cars:
        markup.add(InlineKeyboardButton(text=f'\u0410\u0432\u0442\u043e\u043c\u043e\u0431\u0438\u043b\u044c c \u0433\u043e\u0441\u043d\u043e\u043c\u0435\u0440\u043e\u043c {car.number}',
                                         callback_data=f"update_car_{car.id}"))
    await query.message.answer('\u0412\u044b\u0431\u0435\u0440\u0438\u0442\u0435 \u0430\u0432\u0442\u043e\u043c\u043e\u0431\u0438\u043b\u044c \u0434\u043b\u044f \u043a\u043e\u0442\u043e\u0440\u043e\u0433\u043e \u043d\u0435\u043e\u0431\u0445\u043e\u0434\u0438\u043c\u043e \u0438\u0437\u043c\u0435\u043d\u0438\u0442\u044c \u0415\u0422\u041e', parse_mode='HTML', reply_markup=markup)


async def update_car(query: CallbackQuery, db: AsyncSession, state: FSMContext):
    car_id = query.data.split('_')[2]
    car = await get_car_by_id(db, int(car_id))
    async with state.proxy() as data:
        data['car'] = car
    markup = InlineKeyboardMarkup(resize_keyboard=True, row_width=2)
    rows = find_eto_update(car.number)
    for row in rows:
        info = get_info_eto(row)
        markup.add(InlineKeyboardButton(text=info[1], callback_data=f"date_choose_{row}"))
    await query.message.answer(f'\u0412\u044b \u0432\u044b\u0431\u0440\u0430\u043b\u0438 \u0430\u0432\u0442\u043e\u043c\u043e\u0431\u0438\u043b\u044c \u0441 \u0433\u043e\u0441\u043d\u043e\u043c\u0435\u0440\u043e\u043c {car.number}. \u0412\u044b\u0431\u0435\u0440\u0438\u0442\u0435 \u0434\u0430\u0442\u0443, \u0432 \u043a\u043e\u0442\u043e\u0440\u0443\u044e \u0432\u044b \u0445\u043e\u0442\u0438\u0442\u0435 \u0438\u0437\u043c\u0435\u043d\u0438\u0442\u044c \u0415\u0422\u041e', reply_markup=markup)


async def date_choose(query: CallbackQuery, db: AsyncSession, state: FSMContext):
    row = query.data.split('_')[2]
    async with state.proxy() as data:
        data['row'] = row
    await query.message.answer('\u0412\u044b\u0431\u0435\u0440\u0438\u0442\u0435 \u0434\u0430\u043d\u043d\u044b\u0435, \u043a\u043e\u0442\u043e\u0440\u044b\u0435 \u0445\u043e\u0442\u0438\u0442\u0435 \u0438\u0437\u043c\u0435\u043d\u0438\u0442\u044c', reply_markup=update_eto_menu())


async def eto_menu(query: CallbackQuery, db: AsyncSession, state: FSMContext):
    inform = query.data.split('_')[1]
    async with state.proxy() as data:
        row = data['row']
        data['inform'] = inform
    info = get_info_eto(row)
    labels = {'odometr': '\u043e\u0434\u043e\u043c\u0435\u0442\u0440\u0430', 'dvs': '\u043c\u0430\u0441\u043b\u0430 \u0432 \u0414\u0412\u0421', 'oil': '\u043c\u0430\u0441\u043b\u0430 \u043d\u0430 \u0434\u043e\u043b\u0438\u0432\u043a\u0443', 'og': '\u041e\u0416', 'gur': '\u0413\u0423\u0420', 'fuel': '\u0442\u043e\u043f\u043b\u0438\u0432\u0430'}
    idx = {'odometr': 4, 'dvs': 5, 'oil': 6, 'og': 7, 'gur': 8, 'fuel': 9}
    await query.message.answer(f'<b>\u0422\u0435\u043a\u0443\u0449\u0438\u0439 \u0443\u0440\u043e\u0432\u0435\u043d\u044c {labels.get(inform, inform)}: {info[idx.get(inform, 4)]}</b>\n\n\u0412\u0432\u0435\u0434\u0438\u0442\u0435 \u0437\u043d\u0430\u0447\u0435\u043d\u0438\u0435', parse_mode='HTML')
    await state.set_state('update_inform_eto')


async def update_inform_eto(message: Message, db: AsyncSession, state: FSMContext):
    value = message.text
    async with state.proxy() as data:
        row = data['row']
        inform = data['inform']
    col_map = {'odometr': 'E', 'dvs': 'F', 'oil': 'G', 'og': 'H', 'gur': 'I', 'fuel': 'J'}
    col = col_map.get(inform, 'E')
    update_value_eto('\u0415\u0422\u041e', row, col, value)
    await message.answer(f'\u041d\u043e\u0432\u043e\u0435 \u0437\u043d\u0430\u0447\u0435\u043d\u0438\u0435 {value} \u0443\u0441\u043f\u0435\u0448\u043d\u043e \u0432\u043d\u0435\u0441\u0435\u043d\u043e', parse_mode='HTML', reply_markup=back_menu_upload_eto(row))
    await state.finish()


def register_admin_eto(dp: Dispatcher):
    dp.register_callback_query_handler(update_eto, lambda call: call.data == "update_eto")
    dp.register_callback_query_handler(update_car, lambda call: call.data.startswith("update_car_"), state="*")
    dp.register_callback_query_handler(date_choose, lambda call: call.data.startswith("date_choose"), state="*")
    dp.register_callback_query_handler(eto_menu, lambda call: call.data.startswith("information_"), state="*")
    dp.register_message_handler(update_inform_eto, state='update_inform_eto')
