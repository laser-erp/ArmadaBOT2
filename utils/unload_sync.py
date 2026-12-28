"""Связка шагов выгрузки с фактом Армады (28.12, правило 35).

Один вход для обработчиков: шаг = локальные факты бота + отметки /v (Армада).
Чисто бот-заказы и ошибки Армады ведут себя как раньше.
"""
from utils import armada_order_pull as aop, armada_order_text as aot
from utils import trip_status, unload_facts as uf, unload_text as ut


def _local_loaded(uid, track_id):
    return (trip_status.get(uid) == 'loaded' or trip_status.in_unload(uid)
            or uf.started(track_id))


def current_step(track_id, st=None):
    """Следующий шаг с учётом Армады."""
    local = uf.next_step(track_id)
    if st is None:
        st = aop.order(track_id)
    return aop.next_step(track_id, local, st)


def hint(track_id, st=None):
    """Текст подсказки водителю; Армада уже прошла шаг — не просим нажать."""
    if st is None:
        st = aop.order(track_id)
    return aot.hint(current_step(track_id, st), st)


def guard(track_id, want, uid):
    """Можно ли шаг want: → (шаг, текст). Пустой текст — можно, иначе что сказать водителю."""
    local = uf.next_step(track_id)
    st = aop.order(track_id, force=True)
    step = aop.next_step(track_id, local, st)
    loaded = aop.loaded_done(track_id, _local_loaded(uid, track_id), local, st)
    if want == 'arrive' and step == 'arrive' and not loaded:
        return step, ut.next_hint('loaded')
    if step == want:
        return step, ''
    if step == 'close' and (st.get('closed') or st.get('cancelled') or st.get('cargo_handed')):
        return step, aot.hint(step, st)
    if uf.is_done(track_id, want):
        return step, ut.repeat_text(want, step)
    if local == want and step != want:
        return step, aot.hint(step, st)
    return step, ut.early_text(want, step)


def not_ready_step(uid, track_id, st=None):
    """Почему ещё нельзя «Закрыть заказ»: код шага, 'loaded' или None — можно."""
    local = uf.next_step(track_id)
    if st is None:
        st = aop.order(track_id, force=True)
    loaded = aop.loaded_done(track_id, _local_loaded(uid, track_id), local, st)
    step = aop.next_step(track_id, local, st)
    if step == 'close':
        return None
    if not loaded:
        return 'loaded'
    return step
