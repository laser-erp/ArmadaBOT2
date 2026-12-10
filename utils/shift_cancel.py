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


def can_self_cancel(uid):
    """Водитель сам — только пока не выехал и не начал заказ (дальше — через админа)."""
    return trip_status.get(uid) in (None, '')


async def cancel(db, dp, uid, why):
    """Закрыть смену без пробега. → номер аннулированного листа или None."""
    from utils.db_query import update_status
    await update_status(db, uid, False)
    trip_status.reset(uid)
    try:
        await dp.current_state(chat=uid, user=uid).finish()
    except Exception:
        pass
    return void_waybill(uid, why)
