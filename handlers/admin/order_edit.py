"""📝 Изменить заказ: выбор заказа → столбец → новое значение (перенесено из orders.py 24.11 без изменений)."""
from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from sqlalchemy.ext.asyncio import AsyncSession

from keyboard.key_admin import update_track_menu
from utils.db_query import *
from gs.gs import get_track_by_sheet, update_value
from gs.order_write import write_number


async def update_inform(query: CallbackQuery, db: AsyncSession):
    from utils.db_query import get_all_tracks
    tracks = await get_all_tracks(db)
    tracks_id = [i.id for i in tracks]
    tracks_id.sort()
    markup = InlineKeyboardMarkup(resize_keyboard=True, row_width=2)
    for i in tracks_id[-5:]:
        track = await get_all_tracks_by_id(db, int(i))
        from utils.route_short import short  # 25.11: маршрут на кнопке коротко, чтобы читался
        markup.add(InlineKeyboardButton(text=f'№{track.id} · {short(track.track)}',
                                         callback_data=f"update_track_{track.id}"))
    await query.message.answer('<b>\u0412\u044b\u0431\u0435\u0440\u0438\u0442\u0435 \u0437\u0430\u043a\u0430\u0437</b>', reply_markup=markup, parse_mode='HTML')


async def update_track(query: CallbackQuery, db: AsyncSession, state: FSMContext):
    track_id = query.data.split('_')[2]
    track = await get_all_tracks_by_id(db, int(track_id))
    async with state.proxy() as data:
        data['track'] = track
    await query.message.answer('\u0412\u044b\u0431\u0435\u0440\u0438\u0442\u0435 \u0441\u0442\u043e\u043b\u0431\u0435\u0446, \u043a\u043e\u0442\u043e\u0440\u044b\u0439 \u043d\u0435\u043e\u0431\u0445\u043e\u0434\u0438\u043c\u043e \u0438\u0437\u043c\u0435\u043d\u0438\u0442\u044c', parse_mode='HTML', reply_markup=update_track_menu())


async def inform_track(query: CallbackQuery, db: AsyncSession, state: FSMContext):
    inform = query.data.split('_')[1]
    async with state.proxy() as data:
        track = data['track']
        data['inform'] = inform
    info = get_track_by_sheet(track.id)
    if inform == 'date':
        await query.message.answer(f'<b>\u0422\u0435\u043a\u0443\u0449\u0430\u044f \u0434\u0430\u0442\u0430: {info[2]}</b>\n\n\u0412\u0432\u0435\u0434\u0438\u0442\u0435 \u0434\u0430\u0442\u0443', parse_mode='HTML')
    elif inform == 'customer':
        await query.message.answer(f'<b>\u0422\u0435\u043a\u0443\u0449\u0438\u0439 \u0437\u0430\u043a\u0430\u0437\u0447\u0438\u043a: {info[5]}</b>\n\n\u0412\u0432\u0435\u0434\u0438\u0442\u0435 \u0437\u0430\u043a\u0430\u0437\u0447\u0438\u043a\u0430', parse_mode='HTML')
    elif inform == 'track':
        await query.message.answer(f'<b>\u0422\u0435\u043a\u0443\u0449\u0438\u0439 \u043c\u0430\u0440\u0448\u0440\u0443\u0442: {info[6]}</b>\n\n\u0412\u0432\u0435\u0434\u0438\u0442\u0435 \u043c\u0430\u0440\u0448\u0440\u0443\u0442', parse_mode='HTML')
    elif inform == 'nds':
        await query.message.answer(f'<b>\u0422\u0435\u043a\u0443\u0449\u0438\u0439 \u041d\u0414\u0421: {info[14]}</b>\n\n\u0412\u0432\u0435\u0434\u0438\u0442\u0435 \u041d\u0414\u0421', parse_mode='HTML')
    elif inform == 'nnds':
        await query.message.answer(f'<b>\u0422\u0435\u043a\u0443\u0449\u0438\u0439 \u0431\u0435\u0437 \u041d\u0414\u0421: {info[15]}</b>\n\n\u0412\u0432\u0435\u0434\u0438\u0442\u0435 \u0431\u0435\u0437 \u041d\u0414\u0421', parse_mode='HTML')
    elif inform == 'money':
        await query.message.answer(f'<b>\u0422\u0435\u043a\u0443\u0449\u0438\u0435 \u043d\u0430\u043b\u0438\u0447\u043d\u044b\u0435: {info[16]}</b>\n\n\u0412\u0432\u0435\u0434\u0438\u0442\u0435 \u043d\u0430\u043b\u0438\u0447\u043d\u044b\u0435', parse_mode='HTML')
    elif inform == 'document':
        await query.message.answer('<b>\u041e\u0442\u043f\u0440\u0430\u0432\u044c\u0442\u0435 \u0434\u043e\u043a\u0443\u043c\u0435\u043d\u0442\u044b</b>', parse_mode='HTML')
        await state.set_state('update_inform_document')
        return
    await state.set_state('update_inform')


async def update_inform_state(message: Message, db: AsyncSession, state: FSMContext):
    value = message.text
    async with state.proxy() as data:
        track = data['track']
        inform = data['inform']
    from keyboard.key_admin import back_menu_upload
    if inform == 'date':
        update_value('\u041e\u0441\u043d\u043e\u0432\u043d\u0430\u044f \u0442\u0430\u0431\u043b\u0438\u0446\u0430 2023', track.id, 'C', value)
        await message.answer(f'\u041d\u043e\u0432\u0430\u044f \u0434\u0430\u0442\u0430 {value} \u0443\u0441\u043f\u0435\u0448\u043d\u043e \u0438\u0437\u043c\u0435\u043d\u0435\u043d\u0430', parse_mode='HTML', reply_markup=back_menu_upload(track.id))
    elif inform == 'customer':
        update_value('\u041e\u0441\u043d\u043e\u0432\u043d\u0430\u044f \u0442\u0430\u0431\u043b\u0438\u0446\u0430 2023', track.id, 'F', value)
        await message.answer(f'\u041d\u043e\u0432\u044b\u0439 \u0437\u0430\u043a\u0430\u0437\u0447\u0438\u043a {value} \u0443\u0441\u043f\u0435\u0448\u043d\u043e \u0438\u0437\u043c\u0435\u043d\u0435\u043d', parse_mode='HTML', reply_markup=back_menu_upload(track.id))
    elif inform == 'track':
        update_value('\u041e\u0441\u043d\u043e\u0432\u043d\u0430\u044f \u0442\u0430\u0431\u043b\u0438\u0446\u0430 2023', track.id, 'G', value)
        await message.answer(f'\u041d\u043e\u0432\u044b\u0439 \u043c\u0430\u0440\u0448\u0440\u0443\u0442 {value} \u0443\u0441\u043f\u0435\u0448\u043d\u043e \u0438\u0437\u043c\u0435\u043d\u0435\u043d', parse_mode='HTML', reply_markup=back_menu_upload(track.id))
    elif inform == 'nds':
        write_number(track.id, 'O', value)  # 24.11: числом
        from utils.salary import apply_salary
        await message.answer(await apply_salary(db, message.bot, track.id, value))
        await message.answer(f'\u041d\u043e\u0432\u043e\u0435 \u0437\u043d\u0430\u0447\u0435\u043d\u0438\u0435 \u041d\u0414\u0421 {value} \u0443\u0441\u043f\u0435\u0448\u043d\u043e \u0438\u0437\u043c\u0435\u043d\u0435\u043d\u043e', parse_mode='HTML', reply_markup=back_menu_upload(track.id))
    elif inform == 'nnds':
        write_number(track.id, 'P', value)  # 24.11: числом
        from utils.salary import apply_salary
        await message.answer(await apply_salary(db, message.bot, track.id, value))
        await message.answer(f'\u041d\u043e\u0432\u043e\u0435 \u0437\u043d\u0430\u0447\u0435\u043d\u0438\u0435 \u0431\u0435\u0437 \u041d\u0414\u0421 {value} \u0443\u0441\u043f\u0435\u0448\u043d\u043e \u0438\u0437\u043c\u0435\u043d\u0435\u043d\u043e', parse_mode='HTML', reply_markup=back_menu_upload(track.id))
    elif inform == 'money':
        write_number(track.id, 'Q', value)  # 24.11: числом
        from utils.salary import apply_salary
        await message.answer(await apply_salary(db, message.bot, track.id, value))
        await message.answer(f'\u041d\u043e\u0432\u043e\u0435 \u0437\u043d\u0430\u0447\u0435\u043d\u0438\u0435 \u043d\u0430\u043b\u0438\u0447\u043d\u044b\u0435 {value} \u0443\u0441\u043f\u0435\u0448\u043d\u043e \u0438\u0437\u043c\u0435\u043d\u0435\u043d\u043e', parse_mode='HTML', reply_markup=back_menu_upload(track.id))
    await state.finish()


def register_order_edit(dp: Dispatcher):
    dp.register_callback_query_handler(update_inform, lambda call: call.data == "update_inform")
    dp.register_callback_query_handler(update_track, lambda call: call.data.startswith("update_track_"), state="*")
    dp.register_callback_query_handler(inform_track, lambda call: call.data.startswith("inform_"), state="*")
    dp.register_message_handler(update_inform_state, state='update_inform')
