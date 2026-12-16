"""Закрытие заказа водителем: продолжить рейс или закончить → заправка (цена, литры) → одометр.

Вынесено из tracking.py 18.11. Изменения (Евгений 18.11):
- после «Закрыть заказ» снова спрашиваем: продолжаю рейс (дописать маршрут) или заканчиваю заказ;
- на заправке после цены литра спрашиваем, сколько литров заправил → лист «ЕТО», столбец K.
Регистрация обработчиков осталась в tracking.py (порядок важен).
"""
import logging

from aiogram.dispatcher import FSMContext
from aiogram.types import Message, CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from keyboard.key_user import yes_or_no, ask_document
from keyboard.key_close import continue_or_close
from utils.db_query import get_all_tracks_by_id, update_mileage, update_track_by_marshrut
from utils.service import choose_menu
from gs.gs import track_edit, write_old_price_oil, write_oil_price, write_mileage
from gs.eto_fuel import add_refuel_liters


async def answer_track(query: CallbackQuery, state: FSMContext, db: AsyncSession):
    """Выбран заказ в «Закрыть заказ» → продолжаю рейс или заканчиваю."""
    track_id = query.data.split("_")[2]
    from handlers.user import unload_guard as unload  # 15.12: «Закрыть заказ» — только после шагов выгрузки
    if await unload.block_close(query, db, state, track_id=track_id):
        return
    await state.finish()
    await query.message.answer('Продолжаете рейс или заканчиваете заказ?', reply_markup=continue_or_close(track_id))


async def _own_active_track(db, uid, track_id):
    """Заказ водителя и ещё активен; иначе None (16.12: старые кнопки не меняют закрытый/чужой заказ)."""
    try:
        track = await get_all_tracks_by_id(db, int(track_id))
    except Exception:
        return None
    return track if track and track.user_id == uid and track.status == 'active' else None


async def update_track(query: CallbackQuery, state: FSMContext, db: AsyncSession):
    uid = query.from_user.id
    try:
        track_id = int(query.data.split("_")[2])
    except (ValueError, IndexError):
        return
    if await _own_active_track(db, uid, track_id) is None:
        await query.message.answer('Этот заказ уже закрыт или недоступен — маршрут не меняю.',
                                   reply_markup=await choose_menu(uid, db))
        return
    async with state.proxy() as data:
        data['id'] = str(track_id)
    await query.message.answer('Допишите маршрут (куда едете дальше)')
    await state.set_state('edit_track')


async def edit_track(message: Message, state: FSMContext, db: AsyncSession):
    text = message.text
    uid = message.from_user.id
    async with state.proxy() as data:
        track_id = data.get('id')
    if not track_id or await _own_active_track(db, uid, track_id) is None:
        await state.finish()
        await message.answer('Заказ уже закрыт или недоступен — маршрут не меняю.',
                             reply_markup=await choose_menu(uid, db))
        return
    track_edit(track_id, text)
    await update_track_by_marshrut(db, int(track_id), text)
    await state.finish()
    markup = await choose_menu(uid, db)
    await message.answer('Маршрут дописан, заказ продолжается. Когда закончите — «Закрыть заказ».', reply_markup=markup)


async def oil_refil(query: CallbackQuery, state: FSMContext, db: AsyncSession):
    """«Заканчиваю заказ» → были ли на заправке."""
    track_id = query.data.split('_')[2]
    from handlers.user import unload_guard as unload  # 15.12: раньше шагов выгрузки не закрываем
    if await unload.block_close(query, db, state, track_id=track_id):
        return
    await query.message.answer('Заправляли машину?', reply_markup=yes_or_no(track_id))


async def oil_price(query: CallbackQuery, state: FSMContext, db: AsyncSession):
    info = query.data.split('_')
    choose = info[0]
    track_id = info[1]
    from handlers.user import unload_guard as unload  # 15.12: «Заправляли?» из старого сообщения — без шагов выгрузки не идём дальше
    if await unload.block_close(query, db, state, track_id=track_id):
        return
    async with state.proxy() as data:
        data['track_id'] = track_id
    try:  # 25.11 (Евгений): после «Нет» казалось, что бот завис — показываем ответ на кнопке сразу
        await query.message.edit_text(f'Заправляли машину? — {"Да" if choose == "yes" else "Нет"}')
    except Exception:
        pass
    if choose == 'yes':
        await query.message.answer('Напишите стоимость литра топлива')
        await state.set_state('wait_price_oil')
    else:
        from utils.busy import busy, run
        try:
            async with busy(query.message, 'Без заправки — ставлю цену топлива из прошлого заказа…'):
                await run(write_old_price_oil, track_id)
        except Exception:  # таблица не ответила — закрытие заказа не останавливаем
            import logging
            logging.exception('Таблица: не записали прошлую цену топлива в заказ %s', track_id)
        await query.message.answer('Введите показания одометра на выгрузке')
        await state.set_state('wait_odometr')


async def wait_price_oil(message: Message, state: FSMContext, db: AsyncSession):
    async with state.proxy() as data:
        track_id = data['track_id']
        data['fuel_price'] = message.text.strip()
    from utils.busy import run
    await run(write_oil_price, message.text, str(track_id))
    await message.answer('Сколько литров заправили?')
    await state.set_state('wait_liters')


async def wait_liters(message: Message, state: FSMContext, db: AsyncSession):
    try:
        liters = float(message.text.replace(',', '.').strip())
        if liters <= 0 or liters > 500:
            raise ValueError
    except ValueError:
        await message.answer('Напишите число литров, например 40 или 35,5')
        return
    async with state.proxy() as data:
        track_id = data['track_id']
        data['refuel_liters'] = liters
    try:
        from utils.busy import run
        ok, car = await run(add_refuel_liters, track_id, liters)
    except Exception:
        logging.exception('Заправка: не записали литры, заказ %s', track_id)
        ok, car = False, None
    if not ok:
        await message.answer('Не нашёл сегодняшнее ЕТО этой машины — литры не записаны, сообщите админу.')
    from handlers.user.refuel_full import ask_full
    await ask_full(message, state, 'wait_odometr')  # 19.11: до полного → расход по факту


async def wait_odometr(message: Message, state: FSMContext, db: AsyncSession):
    async with state.proxy() as data:
        track_id = data['track_id']
    track = await get_all_tracks_by_id(db, int(track_id))
    from utils.odometer import checked
    end = await checked(message, state, int(track.mileage))
    if end is None:
        return
    mileage = end - int(track.mileage)
    await update_mileage(db, int(track_id), str(end))
    from utils.busy import busy, run
    async with busy(message, 'Сохраняю пробег в таблицу…'):
        await run(write_mileage, mileage, track_id)
    # 19.11: одометр выгрузки и дата выгрузки — в AD / AG
    import datetime
    from gs.gs import write_order_cells
    from gs.row_fill import safe
    await run(safe, write_order_cells, track_id, {'AD': end, 'AG': datetime.datetime.now().strftime('%d.%m.%Y')})
    from handlers.user.refuel_full import save_refuel
    await save_refuel(message, state, db, track_id, end)
    await message.answer('Есть фото документов (ТН/ТТН)? Можно сразу прислать фото сюда.',
                         reply_markup=ask_document(track_id))  # 16.12: кнопки привязаны к заказу
    await state.set_state('ask_document')  # 30.11: фото сразу, без «Да», принимает order_files.early_file
