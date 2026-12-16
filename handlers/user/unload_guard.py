"""Защита «Закрыть заказ» от раннего нажатия (15.12): пока не пройдены «Загрузился» и все шаги факта разгрузки,
закрывать нельзя — водителю подсказка, какой шаг сейчас, и меню с нужной кнопкой. Используется в tracking.py и
close_order.py (там, где заказ закрывается/начинается закрытие).
16.12 (аудит): кнопка от старого/чужого/закрытого заказа — отказ (подсказка + меню), а не пропуск в старый поток;
в отказе состояние шага не сбрасываем (введённые замечания/одометр не теряются)."""
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from utils import trip_status, unload_facts as uf, unload_text as ut
from utils.service import choose_menu


async def _track(db, uid):
    from handlers.user.loaded import _track as active
    return await active(db, uid)


DB_ERR = object()  # база недоступна/не ответила (16.12: тогда ведём себя как раньше — по шагам разгрузки)


async def _own_active(db, uid, track_id):
    """Заказ этого водителя и ещё активен; None — старый/чужой/закрытый; DB_ERR — не смогли проверить."""
    from utils.db_query import get_all_tracks_by_id
    try:
        track = await get_all_tracks_by_id(db, int(track_id))
    except Exception:
        return DB_ERR
    return track if track and track.user_id == uid and track.status == 'active' else None


def not_ready_step(uid, track_id):
    """Почему ещё нельзя «Закрыть заказ»: код шага, 'loaded' (заказ ещё не «Загрузился») или None — можно."""
    step = uf.next_step(track_id)
    if step == 'close':
        return None
    if not (trip_status.get(uid) == 'loaded' or trip_status.in_unload(uid) or uf.started(track_id)):
        return 'loaded'
    return step


async def ready_or_hint(query, db, track):
    """True — заказ можно закрывать; иначе водителю подсказка «что сначала» и меню текущего шага."""
    step = not_ready_step(query.from_user.id, track.id)
    if step is None:
        return True
    await query.message.answer(ut.need_step_text(step), reply_markup=await choose_menu(query.from_user.id, db))
    return False


async def block_close(query: CallbackQuery, db: AsyncSession, state=None, track_id=None):
    """Защита «Закрыть заказ»: True — действие нельзя выполнять (отказ/подсказка уже отправлены).
    track_id — заказ из кнопки: чужой/закрытый заказ блокируем, а не пропускаем в старый поток."""
    uid = query.from_user.id
    try:
        active = await _track(db, uid)
    except Exception:
        active = None
    db_err = False
    if track_id is not None:
        if active is not None and str(active.id) == str(track_id):
            target = active
        else:
            target = await _own_active(db, uid, track_id)
        if target is DB_ERR:  # база недоступна — не блокируем по недоказанному, проверяем шаги факта разгрузки
            db_err = True
            step = None
        elif target is None:
            await query.message.answer('Этот заказ уже закрыт или недоступен. Открытые заказы — в меню «Закрыть заказ».',
                                       reply_markup=await choose_menu(uid, db))
            return True
        else:
            step = not_ready_step(uid, target.id)
    else:
        if active is None:
            await query.message.answer('Нет открытого заказа.', reply_markup=await choose_menu(uid, db))
            return True
        step = not_ready_step(uid, active.id)
    if db_err:
        step = uf.next_step(track_id)
        if step == 'close' or not (trip_status.get(uid) == 'loaded' or trip_status.in_unload(uid)
                                   or uf.started(track_id)):
            return False
    if step is None:
        return False
    await query.message.answer(ut.need_step_text(step), reply_markup=await choose_menu(uid, db))
    return True
