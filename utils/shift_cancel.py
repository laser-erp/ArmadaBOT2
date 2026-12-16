"""Смена, открытая по ошибке (Евгений 7.12: «нечаянно нажал „Открыть смену“ — сразу выписался путевой лист; пришлось
вводить конечный одометр и топливо и закрывать лишний путевой лист»). Отмена: смена закрыта БЕЗ пробега и топлива,
путевой лист аннулирован (последний номер — освобождается, иначе пометка в 'waybill_void'), шаг водителя сброшен."""
import datetime

from utils import bank_store, trip_status


def void_waybill(uid, why):
    """Убрать открытый лист смены → номер или None."""
    day = bank_store.load('waybill_day') or {}
    w = day.pop(str(uid), None)
    if not w:
        return None
    bank_store.save('waybill_day', day)
    cnt = bank_store.load('waybill_no') or {}
    if int(cnt.get('n', 0)) == int(w['no']):  # выписан последним — номер снова свободен, дыры в нумерации нет
        bank_store.save('waybill_no', {'n': int(w['no']) - 1})
    else:
        void = bank_store.load('waybill_void') or {}
        void[str(w['no'])] = {'driver': w.get('driver'), 'why': why, 'at': datetime.datetime.now().isoformat()}
        bank_store.save('waybill_void', void)
    return w['no']


def can_self_cancel(uid, active=False):
    """Водитель сам — только пока не выехал и не начал заказ (дальше — через админа).
    active — есть активный заказ в БД (16.12: проверять, а не только trip_status)."""
    return trip_status.get(uid) in (None, '') and not active


async def active_order(db, uid):
    """Есть ли у водителя активный заказ в БД."""
    from utils.db_query import get_all_tracks_by_user_id
    return any(t.status == 'active' for t in await get_all_tracks_by_user_id(db, uid))


async def can_self_cancel_db(db, uid):
    """can_self_cancel с проверкой активных заказов в БД."""
    return can_self_cancel(uid, await active_order(db, uid))


async def cancel(db, dp, uid, why):
    """Закрыть смену без пробега. → номер аннулированного листа, None (листа не было) или False (идёт заказ)."""
    if trip_status.get(uid) in ('loading', 'loaded') + trip_status.UNLOAD:  # 16.12: заказ уже начат
        return False
    if db is not None and await active_order(db, uid):  # 16.12: активный заказ в БД — смену не аннулируем
        return False
    from utils.db_query import update_status
    await update_status(db, uid, False)
    trip_status.reset(uid)
    try:
        await dp.current_state(chat=uid, user=uid).finish()
    except Exception:
        pass
    return void_waybill(uid, why)
