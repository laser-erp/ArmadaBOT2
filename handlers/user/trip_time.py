"""Подтверждение времени (Евгений 7.12): «🕘 Прибыли на загрузку в 09:40 — верно?» [✅ Верно] [−15] [−30] [+15];
так же окончание при закрытии заказа. 15.12: те же кнопки для факта разгрузки — прибытие на выгрузку, постановка на
разгрузку, убытие (utils/unload_facts) — плюс «✏️ Поправить» вводом времени. Шаг водителя не меняем."""
import datetime
import logging

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from utils import trip_times as tt, unload_facts as uf, unload_text as ut

WHAT = {'arrive': '🕘 Прибытие на загрузку', 'finish': '🏁 Окончание работы',
        'u_arrive': '🚚 Прибытие на выгрузку', 'u_start': '⏳ Постановка на разгрузку',
        'u_depart': '🏁 Убытие с выгрузки'}
CODES = {'arrive': 'a', 'finish': 'f', 'u_arrive': 'ua', 'u_start': 'us', 'u_depart': 'ud'}
KINDS = {v: k for k, v in CODES.items()}
UNLOAD = {'u_arrive': 'arrive', 'u_start': 'unload_start', 'u_depart': 'depart'}
EDIT_STATE = 'unload_edit_time'


def markup(ref, which):
    b = lambda t, d: InlineKeyboardButton(text=t, callback_data=f'tt_{CODES[which]}_{ref}_{d}')  # noqa: E731
    m = InlineKeyboardMarkup(row_width=4).row(b('✅ Верно', 'ok')).row(
        b('−30 мин', '-30'), b('−15 мин', '-15'), b('+15 мин', '15'), b('+30 мин', '30'))
    if which in UNLOAD:
        m.row(b('✏️ Поправить', 'edit'))
    return m


def _value(ref, which):
    if which in UNLOAD:
        return ut.time_text(ref, UNLOAD[which])
    return tt.hm(tt.get(ref).get(which))


def text(ref, which):
    return f'{WHAT[which]}: {_value(ref, which)} — верно? Если нет — поправьте кнопками.'


async def ask(message, ref, which):
    try:
        await message.answer(text(ref, which), reply_markup=markup(ref, which))
    except Exception:
        pass


async def _notify_correction(bot, db, ref, which):
    """15.12: админ уже получил время в уведомлении — водитель поправил, сообщаем новое."""
    try:
        from handlers.user.unload import notify, rider_name
        rec = uf.get(ref)
        await notify(bot, ut.notice_correction(await rider_name(db, rec.get('driver_id')), ref, UNLOAD[which]))
    except Exception:
        logging.exception('Факт разгрузки: не сообщили админам о поправке времени')


async def press(query: CallbackQuery, state: FSMContext, db: AsyncSession):
    try:
        _, w, ref, d = query.data.split('_', 3)
    except ValueError:
        return
    which = KINDS.get(w)
    if not which:
        return
    if which in UNLOAD:  # 15.12: время шагов выгрузки — в utils/unload_facts
        key = UNLOAD[which]
        if d == 'edit':
            await state.set_state(EDIT_STATE)
            await state.update_data(unload_ref=ref, unload_which=which)
            await query.message.answer(f'{WHAT[which]}: напишите время, например 14:20 или 15.12 14:20.')
            return
        if d == 'ok':
            try:
                await query.message.edit_text(f'{WHAT[which]}: {_value(ref, which)} ✅')
            except Exception:
                pass
            return
        try:
            minutes = int(d)
        except ValueError:
            return
        if uf.shift(ref, key, minutes) is None:
            return
        # 15.12 (Евгений): изменённое время должно быть ВИДНО — новым сообщением (в MAX правка старого
        # сообщения не всегда заметна), а старое сообщение оставляем без кнопок с новым временем.
        try:
            await query.message.edit_text(text(ref, which), reply_markup=None)
        except Exception:
            pass
        await query.message.answer(text(ref, which), reply_markup=markup(ref, which))
        await _notify_correction(query.bot, db, ref, which)
        return
    # загрузка / окончание работы — как раньше (utils/trip_times)
    if d == 'ok':
        try:
            await query.message.edit_text(f'{WHAT[which]}: {tt.hm(tt.get(ref).get(which))} ✅')
        except Exception:
            pass
        return
    tt.shift(ref, which, int(d))
    # 15.12 (Евгений): после −15/+15/−30/+30 показываем изменённое время новым сообщением
    # (в MAX правка старого сообщения не всегда отображается); старое — с новым временем, без кнопок.
    try:
        await query.message.edit_text(text(ref, which), reply_markup=None)
    except Exception:
        pass
    await query.message.answer(text(ref, which), reply_markup=markup(ref, which))


async def edit_time(message: Message, state: FSMContext, db: AsyncSession):
    """«✏️ Поправить» — водитель пишет время вручную: 14:20 / 15.12 14:20 / 15.12.2026 14:20."""
    data = await state.get_data()
    ref, which = data.get('unload_ref'), data.get('unload_which')
    if not (ref and which in UNLOAD):
        await state.finish()
        return
    key = UNLOAD[which]
    day = None
    try:
        day = datetime.datetime.strptime(uf.get(ref).get(f'{key}_date') or '', '%Y-%m-%d').date()
    except ValueError:
        day = None
    parsed = uf.parse_time(message.text, day=day)
    if not parsed:
        await message.answer('Не понял время. Напишите, например, 14:20 или 15.12 14:20 (или нажмите «✅ Верно»).')
        return
    uf.set_time(ref, key, *parsed)
    await state.finish()
    await message.answer(text(ref, which), reply_markup=markup(ref, which))
    await _notify_correction(message.bot, db, ref, which)


def register_trip_time(dp: Dispatcher):
    dp.register_callback_query_handler(press, lambda c: c.data.startswith('tt_'), state='*')
    dp.register_message_handler(edit_time, state=EDIT_STATE)
