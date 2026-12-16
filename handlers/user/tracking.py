import datetime
import decimal
import json
import logging
import os
import random
import io

from aiogram import Dispatcher, Bot
from aiogram.dispatcher import FSMContext
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
import config
from keyboard.key_user import oil_menu, water_menu, gur_menu, number_order, yes_or_no, maslo_menu, count_track_menu, ask_document, close_order, track_add_menu
from sqlalchemy.ext.asyncio import AsyncSession
from utils.db_query import *
from utils.text import text_order
from utils.service import choose_menu, send_message
from gs.gs import *
from gs.drive import upload_file, create_folder
from handlers.user.new_order import create_order, choose_car, mileage_order
from handlers.user.order_save import all_track
from handlers.user.close_order import (answer_track, update_track, edit_track, oil_refil, oil_price,
                                       wait_price_oil, wait_liters, wait_odometr)





async def count_track(query: CallbackQuery, state: FSMContext):
    count = query.data.split('_')[1]
    async with state.proxy() as data:
        data['count'] = count
    await query.message.answer('\u0412\u0432\u0435\u0434\u0438\u0442\u0435 \u043c\u0430\u0440\u0448\u0440\u0443\u0442')
    await state.set_state('mileage_to_track')


async def cancel_order(query: CallbackQuery, db: AsyncSession):
    """«❌ Закрыть заказ»: карточка каждого открытого заказа с полным маршрутом и своей кнопкой
    (Евгений 25.11: кнопка «Заказ по маршруту…» читалась не полностью — «вот на подобии этого сделать»).
    15.12: пока не пройдены шаги выгрузки, кнопки «Закрыть» нет — подсказка, какой шаг сейчас."""
    tracks = [t for t in await get_all_tracks_by_user_id(db, query.from_user.id) if t.status == 'active']
    if not tracks:
        markup = await choose_menu(query.from_user.id, db)
        await query.message.answer('\u0423 \u0432\u0430\u0441 \u043d\u0435\u0442 \u0430\u043a\u0442\u0438\u0432\u043d\u044b\u0445 \u0437\u0430\u043a\u0430\u0437\u043e\u0432', reply_markup=markup)
        return
    from handlers.user import unload_guard as unload  # 15.12: «Закрыть заказ» — только после шагов выгрузки
    ready = []
    for track in sorted(tracks, key=lambda t: t.id):
        if await unload.ready_or_hint(query, db, track):
            ready.append(track)
    if not ready:
        return
    tracks = ready
    if len(tracks) > 1:
        await query.message.answer(f'Открытых заказов: {len(tracks)}. Выберите, какой закрыть:')
    for track in sorted(tracks, key=lambda t: t.id):
        markup = InlineKeyboardMarkup().add(
            InlineKeyboardButton(text=f'❌ Закрыть заказ №{track.id}', callback_data=f"cancel_track_{track.id}"))
        await query.message.answer(f'🚚 <b>Заказ №{track.id}</b>\n'
                                   f'🔵 Дата — {track.time_end or track.time}\n'
                                   f'🔵 Маршрут — {track.track}\n'
                                   f'🔵 Одометр на начало — {track.mileage}', parse_mode='HTML', reply_markup=markup)









def _has_files(track_id):
    """Есть ли уже приложенные фото/файлы заказа (files/<id>/…)."""
    folder = f'files/{track_id}'
    try:
        return bool(os.listdir(folder))
    except OSError:
        return False


async def document(query: CallbackQuery, state: FSMContext, db: AsyncSession):
    """«Прикрепить фото» / «Без фото»: 16.12 (аудит) — заказ из callback (или из состояния шага), только свой и
    активный; если фото уже приложены — считаем документы приложенными (закрываем как с документами)."""
    uid = query.from_user.id
    parts = (query.data or '').split('_')
    choose = parts[1] if len(parts) > 1 else ''
    track_id = parts[2] if len(parts) > 2 and parts[2].isdigit() else None
    legacy = track_id is None
    if legacy:  # старая кнопка без номера заказа: только из состояния шага документов (одометр уже введён)
        st_name = await state.get_state()
        data = await state.get_data()
        track_id = data.get('track_id') if st_name in ('ask_document', 'wait_document') else None
        if not track_id:
            await query.message.answer('Кнопка устарела. Чтобы закрыть заказ, нажмите «❌ Закрыть заказ» в меню.',
                                       reply_markup=await choose_menu(uid, db))
            return
    try:
        track = await get_all_tracks_by_id(db, int(track_id))
    except Exception:
        track = None
    if not track or track.user_id != uid or track.status != 'active':
        await query.message.answer('Этот заказ уже закрыт или недоступен. Открытые заказы — в меню «Закрыть заказ».',
                                   reply_markup=await choose_menu(uid, db))
        return
    if choose == 'yes':
        await query.message.answer('\u0417\u0430\u0433\u0440\u0443\u0437\u0438\u0442\u0435 \u043f\u0440\u0438\u043a\u0440\u0435\u043f\u043b\u0435\u043d\u0438\u0435')
        await state.set_state('wait_document')
        async with state.proxy() as data:
            data['track_id'] = str(track.id)
    elif choose == 'no':
        from handlers.user import unload_guard as unload  # 15.12: «Без фото» — тоже закрытие, а шаги выгрузки могли не пройти
        if await unload.block_close(query, db, state, track_id=str(track.id)):
            return
        if _has_files(track.id):  # фото уже есть — не пишем «Нет»: закрываем как с приложенными документами
            await order_end(query, state, db, query.bot, track_id=str(track.id))
            return
        await update_tracking_status(db, int(track.id), 'unpay')
        try:  # 16.12: связка бот → АРМАДА: «Без фото» без файлов тоже закрывает заказ
            import datetime as _dt
            from utils import armada_sync
            _now = _dt.datetime.now(_dt.timezone(_dt.timedelta(hours=3))).strftime('%Y-%m-%dT%H:%M:00+03:00')
            armada_sync.push_bg(track.id, end_odo=track.mileage, closed_at=_now)
        except Exception:
            logging.exception('АРМАДА: связка «Без фото» %s', track.id)
        rider = await get_rider_by_user_id(db, track.user_id)
        markup = await choose_menu(uid, db)
        write_document(str(track.id), "\u041d\u0435\u0442")
        await query.message.answer('\u041e\u0442\u043f\u0440\u0430\u0432\u043b\u0435\u043d\u043e! \u041d\u0430 \u0437\u0430\u043a\u0430\u0437\u0435 \u043c\u044b \u0437\u0430\u043a\u043e\u043d\u0447\u0438\u043b\u0438', reply_markup=markup)

        markup_inline = InlineKeyboardMarkup(resize_keyboard=True, row_width=2)
        markup_inline.add(
            InlineKeyboardButton(text=f'💰 Рассчитать заказ №{track.id}',
                                 callback_data=f"conorder_{track.id}"))
        keyboard = json.dumps({'inline_keyboard': [[{"text": f"💰 Рассчитать заказ №{track.id}", "callback_data": f"conorder_{track.id}"}]]})
        from utils.service import notify
        notify(config.admin,
               f'\u0417\u0430\u043a\u0430\u0437 \u2116{track.id} \u043d\u0430 \u043f\u0435\u0440\u0435\u0432\u043e\u0437\u043a\u0443 {track.track} \u0432\u043e\u0434\u0438\u0442\u0435\u043b\u044c {rider.username} \u0437\u0430\u043a\u043e\u043d\u0447\u0438\u043b. \u041f\u0440\u0438\u043d\u0438\u043c\u0430\u0439\u0442\u0435 \u0437\u0430\u043a\u0430\u0437 \u0438 \u043f\u0440\u043e\u0441\u0442\u0430\u0432\u044c\u0442\u0435 \u0446\u0435\u043d\u044b',
               keyboard)
        notify(config.employees, f'\u0417\u0430\u043a\u0430\u0437 \u2116{track.id} \u0437\u0430\u0432\u0435\u0440\u0448\u0451\u043d, \u043f\u0440\u0438\u043d\u0438\u043c\u0430\u0439\u0442\u0435 \u043a \u043e\u043f\u043b\u0430\u0442\u0435')
        await state.finish()
        from handlers.user.zayavka_next import order_closed  # 24.11: заявка выполнена → следующая из очереди
        await order_closed(query.bot, track.user_id, track.id)


async def download(query: CallbackQuery, state: FSMContext, db: AsyncSession, bot: Bot):
    uid = query.from_user.id
    raw = query.data or ''
    track_id = raw.split('_', 1)[1] if raw.startswith('download_') else None
    if not track_id:
        data = await state.get_data()
        track_id = data.get('track_id')
    if not track_id:
        await query.message.answer('Заказ не найден — откройте «Закрыть заказ» в меню.',
                                   reply_markup=await choose_menu(uid, db))
        return
    try:
        track = await get_all_tracks_by_id(db, int(track_id))
    except Exception:
        track = None
    if not track or track.user_id != uid or track.status != 'active':
        await query.message.answer('Этот заказ уже закрыт или недоступен. Открытые заказы — в меню «Закрыть заказ».',
                                   reply_markup=await choose_menu(uid, db))
        return
    async with state.proxy() as data:
        data['track_id'] = str(track.id)
    await query.message.answer('\u041f\u0440\u0438\u043a\u0440\u0435\u043f\u043b\u044f\u0439\u0442\u0435 \u0444\u0430\u0439\u043b')
    await state.set_state('wait_document')


async def wait_document(message: Message, state: FSMContext, db: AsyncSession, bot: Bot):
    uid = message.from_user.id
    async with state.proxy() as data:
        track_id = data.get('track_id')
    if not track_id:
        await state.finish()
        await message.answer('Заказ не найден — откройте «Закрыть заказ» в меню.',
                             reply_markup=await choose_menu(uid, db))
        return
    try:
        track = await get_all_tracks_by_id(db, int(track_id))
    except Exception:
        track = None
    if not track or track.user_id != uid or track.status != 'active':
        await state.finish()
        await message.answer('Этот заказ уже закрыт — файл не сохранён.',
                             reply_markup=await choose_menu(uid, db))
        return
    from handlers.user.order_files import save_attachment
    await save_attachment(message, track_id)
    await message.answer('\u0424\u0430\u0439\u043b \u043f\u0440\u0438\u043a\u0440\u0435\u043f\u043b\u0451\u043d. \u041c\u043e\u0436\u0435\u0442\u0435 \u043f\u0440\u0438\u043a\u0440\u0435\u043f\u0438\u0442\u044c \u0435\u0449\u0451 \u0438\u043b\u0438 \u043d\u0430\u0436\u043c\u0438\u0442\u0435 \"\u0417\u0430\u0432\u0435\u0440\u0448\u0438\u0442\u044c \u0437\u0430\u043a\u0430\u0437\"',
                         reply_markup=close_order(track.id))


async def order_end(query: CallbackQuery, state: FSMContext, db: AsyncSession, bot: Bot, track_id=None):
    """Финальное «Завершить заказ» (18.11: заказ закрывается всегда, даже если Диск не работает).
    16.12 (аудит): заказ — из кнопки end_order_<id> или (старая кнопка без номера) из шага «ждём документы»;
    максимальный активный заказ не угадываем, чужой/закрытый не закрываем."""
    uid = query.from_user.id
    raw = query.data or ''
    if track_id is None and raw.startswith('end_order_'):
        track_id = raw.split('_', 2)[2] or None
    if track_id is None:  # старая кнопка «Завершить заказ» без номера заказа
        data = await state.get_data() if state is not None else {}
        st_name = await state.get_state() if state is not None else None
        if st_name == 'wait_document' and data.get('track_id'):
            track_id = data['track_id']
        else:
            await query.message.answer('Кнопка устарела. Чтобы закрыть заказ, нажмите «❌ Закрыть заказ» в меню.',
                                       reply_markup=await choose_menu(uid, db))
            return
    try:
        track = await get_all_tracks_by_id(db, int(track_id))
    except Exception:
        track = None
    if not track or track.user_id != uid or track.status != 'active':
        await query.message.answer('Этот заказ уже закрыт или недоступен. Открытые заказы — в меню «Закрыть заказ».',
                                   reply_markup=await choose_menu(uid, db))
        return
    track_id = track.id
    from handlers.user import unload_guard as unload  # 15.12: финальное закрытие — только после шагов выгрузки
    if await unload.block_close(query, db, state, track_id=str(track_id)):
        return
    await state.finish()
    folder = f'files/{track_id}'
    names = sorted(os.listdir(folder)) if os.path.isdir(folder) else []
    try:  # 11.12: заказ закрыт — ЭТрН оформляет грузоотправитель, нам остаётся дождаться подписи (напоминание через 2 дня)
        from utils import order_marks
        if not order_marks.get(track_id, 'etrn'):
            order_marks.set_(track_id, 'etrn')
    except Exception:
        logging.exception('ЭТрН: отметка ожидания подписи по заказу %s', track_id)
    await update_tracking_status(db, int(track_id), 'unpay')
    try:  # 16.12: связка бот → АРМАДА: заказ закрыт → closedAt/endOdometer + ЭТрН T4/T3
        import datetime
        from utils import armada_sync
        now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=3))).strftime('%Y-%m-%dT%H:%M:00+03:00')
        armada_sync.push_bg(track_id, end_odo=track.mileage, closed_at=now)
    except Exception:
        logging.exception('АРМАДА: связка «Закрыть заказ» %s', track_id)
    rider = await get_rider_by_user_id(db, track.user_id)
    markup = await choose_menu(uid, db)
    link = None
    try:
        from utils.busy import run
        folder_id = await run(create_folder, str(track_id))
        for filename in names:
            await run(upload_file, f'{folder}/{filename}', folder_id)
        link = f'https://drive.google.com/drive/u/0/folders/{folder_id}'
    except Exception as e:
        logging.exception('Диск: не загрузили документы заказа %s', track_id)
        # 8.12 (Евгений: «не могу посмотреть документы водителя»): молча писали «Нет» — теперь админам скажем причину
        from utils.service import notify_async
        await notify_async(bot, config.admin,
                           f'⚠️ Заказ №{track_id}: документы водителя не попали на Диск ({str(e)[:120]}). '
                           'Файлы пришлю ниже; после исправления доступа к папке — команда /drive.')
    try:
        write_document(str(track_id), link or 'Нет')
    except Exception:
        logging.exception('Таблица: не записали ссылку на документы %s', track_id)
    # Документы — админам в Telegram (на случай, если Диск не работает)
    from utils import driver_files  # 11.12: фото — фотографией, файлы — файлом с именем
    for admin in config.admin:
        for filename in names:
            try:
                await driver_files.send_to_chat(bot, admin, f'{folder}/{filename}',
                                                f'Заказ №{track_id}: {track.track}')
            except Exception:
                logging.exception('Не отправили документ %s админу', filename)
    await query.message.answer(f'\u041e\u0442\u043f\u0440\u0430\u0432\u043b\u0435\u043d\u043e! \u041d\u0430 \u0437\u0430\u043a\u0430\u0437\u0435 \u2116{track.id} \u043c\u044b \u0437\u0430\u043a\u043e\u043d\u0447\u0438\u043b\u0438', reply_markup=markup)

    markup_inline = InlineKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup_inline.add(
        InlineKeyboardButton(text=f'💰 Рассчитать заказ №{track.id}',
                             callback_data=f"conorder_{track.id}"))
    # 11.12: одна кнопка — карточка заказа со всеми шагами (расчёт, счёт/акт, отправка, печать, заявка)
    keyboard = json.dumps({'inline_keyboard': [[{'text': f'📦 Заказ №{track.id} — все действия',
                                                 'callback_data': f'oc_{track.id}'}]]})
    from utils.service import notify
    notify(config.admin,
           f'\u0417\u0430\u043a\u0430\u0437 \u2116{track.id} \u043d\u0430 \u043f\u0435\u0440\u0435\u0432\u043e\u0437\u043a\u0443 {track.track} \u0432\u043e\u0434\u0438\u0442\u0435\u043b\u044c {rider.username} \u0437\u0430\u043a\u043e\u043d\u0447\u0438\u043b. \u041f\u0440\u0438\u043d\u0438\u043c\u0430\u0439\u0442\u0435 \u0437\u0430\u043a\u0430\u0437 \u0438 \u043f\u0440\u043e\u0441\u0442\u0430\u0432\u044c\u0442\u0435 \u0446\u0435\u043d\u044b',
           keyboard)
    notify(config.employees, f'\u0417\u0430\u043a\u0430\u0437 \u2116{track.id} \u0437\u0430\u0432\u0435\u0440\u0448\u0451\u043d, \u043f\u0440\u0438\u043d\u0438\u043c\u0430\u0439\u0442\u0435 \u043a \u043e\u043f\u043b\u0430\u0442\u0435')

    from handlers.user.zayavka_next import order_closed  # 24.11: заявка выполнена → следующая из очереди
    await order_closed(query.bot, track.user_id, track.id)


def register_user_tracking(dp: Dispatcher):
    dp.register_callback_query_handler(create_order, lambda call: call.data == "add_order")
    dp.register_callback_query_handler(choose_car, lambda call: call.data.startswith("car_"), state="*")
    dp.register_callback_query_handler(count_track, lambda call: call.data.startswith("count_"), state="*")
    dp.register_message_handler(mileage_order, state="wait_mileage_order")
    dp.register_message_handler(all_track, state="mileage_to_track")
    dp.register_callback_query_handler(cancel_order, lambda call: call.data == "cancel_order")
    dp.register_callback_query_handler(answer_track, lambda call: call.data.startswith("cancel_track_"), state="*")
    dp.register_callback_query_handler(update_track, lambda call: call.data.startswith("yes_track_"), state="*")
    dp.register_message_handler(edit_track, state="edit_track")
    dp.register_callback_query_handler(oil_refil, lambda call: call.data.startswith("no_track_"), state="*")
    dp.register_callback_query_handler(oil_price, lambda call: call.data.startswith("yes_"), state="*")
    dp.register_callback_query_handler(oil_price, lambda call: call.data.startswith("no"), state="*")
    dp.register_message_handler(wait_price_oil, state="wait_price_oil")
    dp.register_message_handler(wait_liters, state="wait_liters")
    from handlers.user.refuel_full import on_full
    dp.register_callback_query_handler(on_full, lambda c: c.data in ("rfull_yes", "rfull_no"), state="*")
    dp.register_message_handler(wait_odometr, state="wait_odometr")
    dp.register_callback_query_handler(document, lambda call: call.data.startswith("document"), state="*")
    dp.register_message_handler(wait_document, state="wait_document", content_types=['document', 'photo'])
    from handlers.user.order_files import register_order_files
    register_order_files(dp)
    dp.register_callback_query_handler(order_end, lambda call: call.data == "end_order" or call.data.startswith("end_order_"),
                                       state='*')
    dp.register_callback_query_handler(download, lambda call: call.data == "download" or call.data.startswith("download_"),
                                       state='*')
