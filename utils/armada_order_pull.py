"""Армада → бот: фактический ход рейса заказа (28.12, правило 35).

Бот — оболочка: если водитель отметил шаг в /v, бот не просит нажать его снова.
Читаем заказ из Армады тем же путём, что и кругорейс (armada_sync._get_order):
супер-токен бота, GET /admin/super/orders/:oid. Ошибки/нет привязки/выключенная
связка — пусто: остаётся прежний локальный флоу бота.

Поля Армады → шаги бота:
  departAt/departOdometer       → Выехал
  startOdometer/arrivedAt       → на погрузке
  loadedAt/loadedDepartAt/endAt/endOdometer/staysLoadedOvernight → Загрузился
  endAt/endOdometer             → прибыл на выгрузку
  etrnDriverNep.unloadAt        → «Груз сдал»
  closedAt/status=closed        → закрыт
  cancelledAt/status=cancelled  → отменён
"""
import logging
import threading
import time

from utils import armada_sync, armada_track_map

TTL = 5.0          # как у armada_shift_pull: свежесть важнее лишнего запроса
FAIL_TTL = 30.0    # Армада недоступна — не тормозим каждый экран
_cache = {}        # orderId -> (monotonic, state)
_fail = {}         # orderId -> monotonic, до какого времени не дёргать
_lock = threading.Lock()


def _num(v):
    return v is not None and v != ''


def _neps(order):
    """Водительские НЭП: верхний/вложенный etrn и плечи etrns (для «Груз сдал»)."""
    out = []
    top = order.get('etrnDriverNep')
    if isinstance(top, dict):
        out.append(top)
    et = order.get('etrn')
    if isinstance(et, dict) and isinstance(et.get('etrnDriverNep'), dict):
        out.append(et['etrnDriverNep'])
    for leg in order.get('etrns') or []:
        if not isinstance(leg, dict):
            continue
        n = leg.get('etrnDriverNep')
        if not isinstance(n, dict):
            le = leg.get('etrn')
            n = le.get('etrnDriverNep') if isinstance(le, dict) else None
        if isinstance(n, dict):
            out.append(n)
    return out


def normalize(order):
    """Заказ Армады → флаги шагов (без сети; для тестов)."""
    if not isinstance(order, dict) or not order:
        return {}
    status = str(order.get('status') or '').strip().lower()
    neps = _neps(order)
    unload_at = next((n.get('unloadAt') for n in neps if n.get('unloadAt')), '')
    end_odo = order.get('endOdometer')
    start_odo = order.get('startOdometer')
    left_load = bool(_num(start_odo) and (
        order.get('loadedDepartAt') or order.get('endAt') or end_odo is not None
        or order.get('staysLoadedOvernight')))
    return {
        'orderId': str(order.get('id') or ''),
        'status': status,
        'departAt': str(order.get('departAt') or ''),
        'arrivedAt': str(order.get('arrivedAt') or ''),
        'loadedAt': str(order.get('loadedAt') or ''),
        'loadedDepartAt': str(order.get('loadedDepartAt') or ''),
        'endAt': str(order.get('endAt') or ''),
        'endOdometer': end_odo,
        'closedAt': str(order.get('closedAt') or ''),
        'cancelledAt': str(order.get('cancelledAt') or ''),
        'cargoHandedAt': str(unload_at or ''),
        'departed': bool(order.get('departAt')) or _num(order.get('departOdometer')),
        'at_loading': bool(order.get('arrivedAt')) or _num(start_odo),
        'left_loading': left_load,
        'loaded': bool(order.get('loadedAt')) or left_load,
        'unload_arrived': bool(order.get('endAt')) or _num(end_odo),
        'cargo_handed': bool(neps) and all(bool(n.get('unloadAt')) for n in neps),
        'closed': bool(order.get('closedAt')) or status == 'closed',
        'cancelled': bool(order.get('cancelledAt')) or status in ('cancelled', 'canceled'),
    }


def invalidate():
    """Сбросить кэш (например, /start — нужен свежий статус из Армады)."""
    with _lock:
        _cache.clear()


def order(track_id, force=False):
    """Флаги заказа Армады по треку бота; {} — нет связи/привязки/ошибка."""
    try:
        if not armada_sync.cfg().get('enabled'):
            return {}
        oid = armada_track_map.mapped(track_id)
    except Exception:
        logging.exception('АРМАДА: не нашёл заказ для трека %s', track_id)
        return {}
    if not oid:
        return {}
    now = time.monotonic()
    with _lock:
        hit = _cache.get(oid)
        if not force and hit and now - hit[0] < TTL:
            return hit[1]
        if _fail.get(oid, 0.0) > now:
            return {}
    try:
        raw = armada_sync._get_order(oid) or {}
    except Exception:
        logging.warning('АРМАДА: не прочитал заказ %s', oid)
        with _lock:
            _fail[oid] = time.monotonic() + FAIL_TTL
        return {}
    st = normalize(raw)
    with _lock:
        _cache[oid] = (time.monotonic(), st)
        _fail.pop(oid, None)
    return st


def loaded_done(track_id, local_loaded, local_step=None, st=None):
    """«Загрузился» уже пройден: локально или по факту Армады."""
    if local_loaded:
        return True
    if st is None:
        st = order(track_id)
    if not st:
        return False
    if local_step is None:
        from utils import unload_facts as uf
        local_step = uf.next_step(track_id)
    if local_step == 'loaded':  # кругосвет: текущая точка — погрузка, её шаг ведёт бот
        return False
    return bool(st.get('loaded') or st.get('unload_arrived') or st.get('cargo_handed')
                or st.get('closed') or st.get('cancelled'))


def _merged(track_id, st):
    """Локальные факты + «прибыл на выгрузку» из Армады (без записи в БД бота)."""
    from utils import unload_facts as uf
    rec = dict(uf.get(track_id))
    if st.get('unload_arrived') and not (rec.get('arrive_date') and rec.get('arrive_time')):
        rec['arrive_date'], rec['arrive_time'] = '2000-01-01', '00:00'  # только для расчёта шага
    return rec


def next_step(track_id, local_step=None, st=None):
    """Следующий шаг с учётом Армады. Закрыт/отменён/«Груз сдал» → close (бот дозакрывает заказ)."""
    from utils import unload_facts as uf
    if local_step is None:
        local_step = uf.next_step(track_id)
    if st is None:
        st = order(track_id)
    if not st:
        return local_step
    if st.get('closed') or st.get('cancelled') or st.get('cargo_handed'):
        return 'close'
    if not st.get('unload_arrived'):
        return local_step
    rec = _merged(track_id, st)
    pts = uf.points_of(track_id)
    if len(pts) > 2:  # кругосвет: сохраняем логику точек (погрузка/выгрузка, пропуск убытия)
        i = uf.point_index(track_id)
        cur = pts[i] if 0 <= i < len(pts) else None
        if cur and cur.get('kind') == 'load':
            return 'loaded'
        nxt = pts[i + 1] if i + 1 < len(pts) else None
        skip = bool(cur and cur.get('kind') == 'unload' and nxt
                    and uf._same_place(cur.get('address'), nxt.get('address')))
        step = uf._step_of(rec, skip)
        if step == 'close' and i < len(pts) - 1:
            return 'arrive'
        return step
    return uf._step_of(rec)
