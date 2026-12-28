"""Армада → бот: ЗП водителя (28.12.2026, правило 35).

Бот — оболочка: расчёт ЗП только в Армаде. Читаем:
  GET /payroll/order/:orderId   — ЗП за заказ (закрытый заказ, % от базы + премия);
  GET /payroll/summary?driverId=&period= — начислено/выплачено/остаток за период (1–15 / 16–конец, МСК).
Токен/повтор 401 — общий путь `armada_sync._call` (супер-токен бота). Ошибка/выключенная связка — {},
вызывающий код показывает прежний экран. Кэш 8 с (заказ) / 30 с (период), при ошибке 30 с не дёргаем.
"""
import logging
import threading
import time
from urllib.parse import quote, urlencode

from utils import armada_sync

ORDER_TTL = 8.0
SUMMARY_TTL = 30.0
FAIL_TTL = 30.0
_order_cache = {}
_summary_cache = {}
_fail = {}
_lock = threading.Lock()


def _enabled():
    try:
        return bool(armada_sync.cfg().get('enabled'))
    except Exception:
        return False


def _order_id(track_id):
    try:
        from utils import armada_track_map
        return str(armada_track_map.mapped(track_id) or '')
    except Exception:
        logging.warning('АРМАДА: не нашёл заказ для трека %s', track_id)
        return ''


def _num(v):
    try:
        n = float(v)
        return n if n == n else 0.0
    except Exception:
        return 0.0


def normalize_order(raw):
    """Ответ /payroll/order → поля для бота (без сети; для тестов)."""
    if not isinstance(raw, dict) or not raw.get('orderId'):
        return {}
    return {
        'orderId': str(raw.get('orderId') or ''),
        'driverId': str(raw.get('driverId') or ''),
        'driverName': str(raw.get('driverName') or ''),
        'status': str(raw.get('status') or ''),
        'counted': bool(raw.get('counted')),
        'driverPay': _num(raw.get('driverPay')),
        'plannedPay': _num(raw.get('plannedPay')),
        'base': _num(raw.get('base')),
        'percent': _num(raw.get('percent')),
        'bonus': _num(raw.get('bonus')),
        'closedAt': str(raw.get('closedAt') or ''),
        'cancelledAt': str(raw.get('cancelledAt') or ''),
    }


def normalize_summary(raw):
    """Ответ /payroll/summary → поля для бота (без сети; для тестов)."""
    if not isinstance(raw, dict) or not isinstance(raw.get('period'), dict):
        return {}
    p = raw.get('period') or {}
    parts = raw.get('parts') if isinstance(raw.get('parts'), dict) else {}
    return {
        'driverId': str(raw.get('driverId') or ''),
        'driverName': str(raw.get('driverName') or ''),
        'periodKey': str(p.get('key') or ''),
        'periodLabel': str(p.get('label') or ''),
        'accrued': _num(raw.get('accrued')),
        'paid': _num(raw.get('paid')),
        'due': _num(raw.get('due')),
        'orders': int(_num(raw.get('orders'))),
        'shifts': int(_num(raw.get('shifts'))),
        'hours': _num(raw.get('hours')),
        'km': _num(raw.get('km')),
        'ordersSum': _num(raw.get('ordersSum')),
        'parts': {k: _num(parts.get(k)) for k in ('salary', 'shift', 'hour', 'km', 'percent', 'bonus')},
    }


def invalidate():
    """Сбросить кэш (например, после изменения ЗП в Армаде)."""
    with _lock:
        _order_cache.clear()
        _summary_cache.clear()
        _fail.clear()


def order(track_id, force=False):
    """ЗП заказа Армады по треку бота; {} — нет связи/привязки/ошибка."""
    if not _enabled():
        return {}
    oid = _order_id(track_id)
    if not oid:
        return {}
    now = time.monotonic()
    with _lock:
        hit = _order_cache.get(oid)
        if not force and hit and now - hit[0] < ORDER_TTL:
            return dict(hit[1])
        if not force and _fail.get('o:' + oid, 0.0) > now:
            return {}
    try:
        raw = armada_sync._call('GET', '/payroll/order/' + quote(oid, safe='')) or {}
        st = normalize_order(raw)
        if not st:
            raise RuntimeError('empty payroll order')
    except Exception:
        logging.warning('АРМАДА: не прочитал ЗП заказа %s', track_id)
        with _lock:
            _fail['o:' + oid] = time.monotonic() + FAIL_TTL
        return {}
    with _lock:
        _order_cache[oid] = (time.monotonic(), st)
        _fail.pop('o:' + oid, None)
    return dict(st)


def summary(driver_id, period='', force=False):
    """ЗП водителя за период (пусто — текущий период Армады); {} — нет данных/ошибка."""
    if not _enabled() or not driver_id:
        return {}
    key = f'{driver_id}|{period}'
    now = time.monotonic()
    with _lock:
        hit = _summary_cache.get(key)
        if not force and hit and now - hit[0] < SUMMARY_TTL:
            return dict(hit[1])
        if not force and _fail.get('s:' + key, 0.0) > now:
            return {}
    try:
        sid = armada_sync.space_id()
        qs = {'driverId': str(driver_id), 'spaceId': str(sid)}
        if period:
            qs['period'] = str(period)
        raw = armada_sync._call('GET', '/payroll/summary?' + urlencode(qs)) or {}
        st = normalize_summary(raw)
        if not st:
            raise RuntimeError('empty payroll summary')
    except Exception:
        logging.warning('АРМАДА: не прочитал ЗП %s за период %s', driver_id, period or 'текущий')
        with _lock:
            _fail['s:' + key] = time.monotonic() + FAIL_TTL
        return {}
    with _lock:
        _summary_cache[key] = (time.monotonic(), st)
        _fail.pop('s:' + key, None)
    return dict(st)


def driver_by_name(name, force=False):
    """Водитель Армады по ФИО из бота (armada_driver_pull из патча ВУ/СНИЛС)."""
    if not name:
        return {}
    try:
        from utils import armada_driver_pull as adp
        d = adp.find(name=name, force=force) or {}
        if not d:
            return {}
        return {'driverId': str(d.get('id') or ''), 'name': str(d.get('name') or d.get('fio') or '')}
    except Exception:
        logging.warning('АРМАДА: не нашёл водителя %s', name)
        return {}
