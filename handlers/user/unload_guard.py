"""Защита «Закрыть заказ» от раннего нажатия (15.12): пока не пройдены «Загрузился» и все шаги факта разгрузки,
закрывать нельзя — водителю подсказка, какой шаг сейчас, и меню с нужной кнопкой. Используется в tracking.py и
close_order.py (там, где заказ закрывается/начинается закрытие)."""
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from utils import trip_status, unload_facts as uf, unload_text as ut
from utils.service import choose_menu


async def _track(db, uid):
    from handlers.user.loaded import _track as active
    return await active(db, uid)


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
    """Защита «Закрыть заказ» раньше шагов выгрузки: True — закрывать нельзя (подсказка отправлена)."""
    uid = query.from_user.id
    try:
        active = await _track(db, uid)
    except Exception:
        active = None
    if active is not None:
        if track_id is not None and str(active.id) != str(track_id):
            return False  # кнопка от старого заказа — пусть обычная логика отвечает
        step = not_ready_step(uid, active.id)
    elif track_id is not None:
        # 15.12: база не ответила — проверяем по номеру из кнопки: если выгрузка уже начата, не пускаем дальше
        step = uf.next_step(track_id)
        if step == 'close' or not (trip_status.get(uid) == 'loaded' or trip_status.in_unload(uid)
                                   or uf.started(track_id)):
            return False
    else:
        return False
    if step is None:
        return False
    if state is not None:
        try:
            await state.finish()
        except Exception:
            pass
    await query.message.answer(ut.need_step_text(step), reply_markup=await choose_menu(uid, db))
    return True
