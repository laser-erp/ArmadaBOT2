"""Факт разгрузки водителем (Евгений 15.12: «как с загрузкой»). После «📦 Загрузился» — строго по шагам:
🚚 Прибыл на выгрузку → ⏳ Выгружают → 🏁 Убытие → 📦 Состояние груза → ✏️ Замечания и оговорки → ❌ Закрыть заказ.
Время — с подтверждением/поправкой (handlers/user/trip_time.py), данные — utils/unload_facts (по заказу).
Старые/повторные кнопки не застревают: бот подсказывает следующий шаг. Админам — уведомления о шагах."""
import logging

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

import config
from utils import trip_status, unload_facts as uf, unload_text as ut
from utils.service import choose_menu

REMARKS_STATE = 'wait_unload_remarks'
_STEP_WORD = {'arrive': 'u_arrive', 'unload_start': 'u_start', 'depart': 'u_depart'}
_STEP_NOTICE = {'arrive': ut.notice_arrive, 'unload_start': ut.notice_start, 'depart': ut.notice_depart}


def cargo_kb():
    m = InlineKeyboardMarkup(row_width=2)
    m.add(*[InlineKeyboardButton(text=label, callback_data=f'uc_{code}') for code, label in uf.CARGO])
    return m


def remarks_kb():
    return InlineKeyboardMarkup(row_width=1).add(
        InlineKeyboardButton(text='Нет замечаний', callback_data='unload_remarks_none'))


def _sync(track_id):
    """16.12: связка бот → АРМАДА — факты выгрузки (времена/состояние/замечания) в заказ АРМАДА."""
    try:
        from utils import armada_sync
        armada_sync.push_bg(track_id)
    except Exception:
        logging.exception('АРМАДА: связка фактов выгрузки %s', track_id)


async def notify(bot, text):
    """Сообщение админам; ошибка одному не мешает остальным и шагу водителя."""
    for admin in config.admin:
        try:
            await bot.send_message(admin, text)
        except Exception:
            logging.exception('Факт разгрузки: не отправили админу')


async def rider_name(db, uid):
    try:
        from utils.db_query import get_rider_by_user_id
        r = await get_rider_by_user_id(db, uid) if uid else None
        return (r.username if r else '') or 'Водитель'
    except Exception:
        return 'Водитель'


async def _track(db, uid):
    from handlers.user.loaded import _track as active
    return await active(db, uid)


def _meta(track):
    """Что сохранить рядом с фактом для показа админу: маршрут, дата заказа, заказчик."""
    try:
        from utils import order_info
        f = order_info.fields_for(track.id) or {}
        return {'route': order_info.route(f) or getattr(track, 'track', '') or '',
                'order_date': f.get('date') or getattr(track, 'time', '') or '',
                'customer': f.get('customer') or getattr(track, 'customer', '') or ''}
    except Exception:
        return {'route': getattr(track, 'track', '') or '', 'order_date': getattr(track, 'time', '') or '',
                'customer': getattr(track, 'customer', '') or ''}


async def _guard(query, db, want):
    """Сейчас ли шаг want. → заказ или None (если не тот шаг — подсказка и меню уже отправлены)."""
    uid = query.from_user.id
    track = await _track(db, uid)
    if not track:
        await query.message.answer('Открытого заказа нет.', reply_markup=await choose_menu(uid, db))
        return None
    step = uf.next_step(track.id)
    if want == 'arrive' and step == 'arrive' and not (
            trip_status.get(uid) == 'loaded' or trip_status.in_unload(uid) or uf.started(track.id)):
        await query.message.answer(ut.next_hint('loaded'), reply_markup=await choose_menu(uid, db))
        return None
    if step == want:
        return track
    text = ut.repeat_text(want, step) if uf.is_done(track.id, want) else ut.early_text(want, step)
    await query.message.answer(text, reply_markup=await choose_menu(uid, db))
    return None


async def _begin(query, db, state, want):
    """Шаг проверяем по порядку; состояние сбрасываем только после успешной проверки (16.12: старая кнопка
    не должна стирать вводимые замечания/одометр, если шаг не тот)."""
    track = await _guard(query, db, want)
    if not track:
        return None
    if state is not None:
        try:
            await state.finish()
        except Exception:
            pass
    return track


async def _time_step(query, db, state, want):
    track = await _begin(query, db, state, want)
    if not track:
        return
    uf.mark(track.id, want, driver_id=query.from_user.id, **_meta(track))
    {'arrive': trip_status.set_unload, 'unload_start': trip_status.set_unloading,
     'depart': trip_status.set_unload_departed}[want](query.from_user.id)
    _sync(track.id)
    from handlers.user.trip_time import ask as ask_time
    await ask_time(query.message, str(track.id), _STEP_WORD[want])  # «верно? −30 −15 +15 +30, ✏️ Поправить»
    await notify(query.bot, _STEP_NOTICE[want](await rider_name(db, query.from_user.id), track))
    await query.message.answer(ut.next_hint(uf.next_step(track.id)),
                               reply_markup=await choose_menu(query.from_user.id, db))


async def arrive(query: CallbackQuery, db: AsyncSession, state: FSMContext):
    await _time_step(query, db, state, 'arrive')


async def unload_start(query: CallbackQuery, db: AsyncSession, state: FSMContext):
    await _time_step(query, db, state, 'unload_start')


async def depart(query: CallbackQuery, db: AsyncSession, state: FSMContext):
    await _time_step(query, db, state, 'depart')


async def cargo_ask(query: CallbackQuery, db: AsyncSession, state: FSMContext):
    track = await _begin(query, db, state, 'condition')
    if not track:
        return
    await query.message.answer('📦 Состояние груза после выгрузки:', reply_markup=cargo_kb())


async def cargo_set(query: CallbackQuery, db: AsyncSession, state: FSMContext):
    code = query.data[len('uc_'):] if query.data.startswith('uc_') else ''
    if code not in uf.CARGO_LABELS:
        return
    track = await _begin(query, db, state, 'condition')
    if not track:
        return
    uf.set_condition(track.id, code)
    trip_status.set_cargo(query.from_user.id)
    _sync(track.id)
    name = await rider_name(db, query.from_user.id)
    await notify(query.bot, ut.notice_condition(name, track))
    await query.message.answer(f'✅ Состояние груза: {uf.CARGO_LABELS[code]}.\n{ut.next_hint(uf.next_step(track.id))}',
                               reply_markup=await choose_menu(query.from_user.id, db))


async def remarks_ask(query: CallbackQuery, db: AsyncSession, state: FSMContext):
    track = await _begin(query, db, state, 'remarks')
    if not track:
        return
    await state.update_data(unload_track=track.id)
    await state.set_state(REMARKS_STATE)
    await query.message.answer('✏️ Замечания и оговорки?\nНапишите текстом (что повреждено, что не приняли, '
                               'оговорки в ТН) — или нажмите «Нет замечаний».', reply_markup=remarks_kb())


async def _save_remarks(target, bot, db, uid, track, raw, state=None):
    uf.set_remarks(track.id, raw)
    trip_status.set_unload_done(uid)
    moved = False
    try:  # 23.12 кругорейс: точка пройдена → следующая (загрузка или выгрузка)
        if uf.advance_point(track.id):
            moved = True
            trip_status.reset(uid)
    except Exception:
        logging.exception('кругорейс: переход к следующей точке %s', track.id)
    _sync(track.id)
    if state is not None:
        try:
            await state.finish()
        except Exception:
            pass
    await notify(bot, ut.notice_final(await rider_name(db, uid), track))
    hint = ut.next_hint('close')
    if moved:
        cur, idx, pts = uf.current_point(track.id)
        if cur:
            hint = f'Следующая точка {idx + 1} из {len(pts)}: {"выгрузка" if cur.get("kind") == "unload" else "загрузка"} — {cur.get("address") or ""}'
        else:
            hint = 'Все точки пройдены — можно «Закрыть заказ»'
    await target.answer(f'✅ Замечания: {uf.get(track.id).get("remarks")}.\n{hint}',
                        reply_markup=await choose_menu(uid, db))


async def remarks_none(query: CallbackQuery, db: AsyncSession, state: FSMContext):
    track = await _begin(query, db, state, 'remarks')
    if not track:
        return
    await _save_remarks(query.message, query.bot, db, query.from_user.id, track, uf.NO_REMARKS)


async def remarks_text(message: Message, state: FSMContext, db: AsyncSession):
    data = await state.get_data()
    tid, uid = data.get('unload_track'), message.from_user.id
    active = await _track(db, uid)
    if not active or (tid is not None and str(active.id) != str(tid)):
        await state.finish()
        await message.answer('Заказ уже закрыт — замечания не сохранены.',
                             reply_markup=await choose_menu(uid, db))
        return
    step = uf.next_step(active.id)
    if step != 'remarks':
        await state.finish()
        msg = ut.repeat_text('remarks', step) if uf.is_done(active.id, 'remarks') else ut.early_text('remarks', step)
        await message.answer(msg, reply_markup=await choose_menu(uid, db))
        return
    text = (message.text or '').strip()
    if len(text) > 1000:
        await message.answer('Слишком длинно (до 1000 знаков) — сократите, пожалуйста. Или нажмите «Нет замечаний».',
                             reply_markup=remarks_kb())
        return
    await _save_remarks(message, message.bot, db, uid, active, text, state)


def register_unload(dp: Dispatcher):
    dp.register_callback_query_handler(arrive, lambda c: c.data == 'unload_arrive', state='*')
    dp.register_callback_query_handler(unload_start, lambda c: c.data == 'unload_start', state='*')
    dp.register_callback_query_handler(depart, lambda c: c.data == 'unload_depart', state='*')
    dp.register_callback_query_handler(cargo_ask, lambda c: c.data == 'unload_cargo', state='*')
    dp.register_callback_query_handler(cargo_set, lambda c: c.data.startswith('uc_'), state='*')
    dp.register_callback_query_handler(remarks_ask, lambda c: c.data == 'unload_remarks', state='*')
    dp.register_callback_query_handler(remarks_none, lambda c: c.data == 'unload_remarks_none', state='*')
    dp.register_message_handler(remarks_text, state=REMARKS_STATE, content_types=['text'])
