"""Армада → бот: смена и ЕТО из Армады. Бот — оболочка, состояние смены берётся из Армады.

Вызывается при построении меню и открытии смены: если водитель открыл смену/прошёл ЕТО в /v,
бот видит то же. При ошибке API локальное состояние не ломаем.
"""
import asyncio
import datetime
import logging
import time

from utils import armada_sync, bank_store, eto_today

MSK = datetime.timezone(datetime.timedelta(hours=3))
TTL = 5.0  # полный state Армады ~1.4 МБ и ~0.7 с: не дёргаем на каждый экран
_state = {'at': 0.0, 'payload': None}


def invalidate():
    _state.update({'at': 0.0, 'payload': None})


def state(force=False):
    """Payload пространства Армады (с кэшем). Ошибки пробрасываем — вызывающий решает, что делать."""
    now = time.monotonic()
    if not force and _state['payload'] is not None and now - _state['at'] < TTL:
        return _state['payload']
    st = armada_sync._call('GET', f'/admin/super/spaces/{armada_sync.space_id()}/state') or {}
    p = st.get('payload') or st
    if not isinstance(p, dict) or 'shifts' not in p or 'drivers' not in p:
        raise RuntimeError('armada state: нет shifts/drivers')
    _state.update({'at': now, 'payload': p})
    return p


def _norm(s):
    return ' '.join(str(s or '').replace('ё', 'е').lower().split())


def _dt(v):
    if not v:
        return None
    s = str(v).strip()
    try:
        if s.endswith('Z'):
            s = s[:-1] + '+00:00'
        d = datetime.datetime.fromisoformat(s)
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=MSK)
    return d.astimezone(MSK)


def _today(v):
    d = _dt(v)
    return bool(d and d.date() == datetime.datetime.now(MSK).date())


def eto_done(shift):
    """Тот же критерий «ЕТО на сегодня», что в /v."""
    if not shift:
        return False
    if _today(shift.get('completedAt')):
        return True
    if not _today(shift.get('startedAt')):
        return False
    light = shift.get('light') or {}
    return bool(
        shift.get('vehiclePlate') and shift.get('odometer') is not None
        and shift.get('fuelLiters') is not None
        and (shift.get('gur') or shift.get('powerSteeringLevel'))
        and (shift.get('coolant') or shift.get('coolantLevel'))
        and light.get('lowBeam') and light.get('brake') and light.get('turn')
        and (shift.get('oil') or shift.get('engineOilLevel'))
    )


def find_open(payload, name, mapped_id=None):
    """Открытая смена этого водителя: сначала по сохранённой привязке, затем по ФИО."""
    open_shifts = [s for s in (payload.get('shifts') or [])
                   if s and not s.get('endedAt') and not s.get('abandoned')]
    if mapped_id:
        for s in open_shifts:
            if str(s.get('id')) == str(mapped_id):
                return s
    n = _norm(name)
    driver = next((d for d in (payload.get('drivers') or []) if _norm((d or {}).get('name')) == n), None)
    did = str((driver or {}).get('id') or '')
    matched = [s for s in open_shifts
               if (did and str(s.get('driverId')) == did) or (n and _norm(s.get('driverName')) == n)]
    if not matched:
        return None
    return max(matched, key=lambda s: str(s.get('startedAt') or ''))


def _set_last_car(uid, car):
    if not car:
        return
    last = bank_store.load('last_car') or {}
    if last.get(str(uid)) != car:
        last[str(uid)] = car
        bank_store.save('last_car', last)


def _remember(uid, cur, shift):
    """Привязать локальную смену к смене Армады (или снять признак open)."""
    m = bank_store.load('armada_shift') or {}
    uid = str(uid)
    if shift:
        val = {'id': shift.get('id'), 'open': True, 'startedAt': shift.get('startedAt'),
               'driverName': shift.get('driverName') or '', 'car': shift.get('vehiclePlate') or '',
               'driverId': shift.get('driverId'), 'vehicleId': shift.get('vehicleId')}
        if m.get(uid) != val:
            m[uid] = val
            bank_store.save('armada_shift', m)
    elif cur and cur.get('open'):
        cur['open'] = False
        m[uid] = cur
        bank_store.save('armada_shift', m)


async def sync_rider(session, uid, force=False):
    """Подтянуть смену/ЕТО из Армады в локальные status/eto_day. → смена или None."""
    if not armada_sync.cfg().get('enabled'):
        return None
    from utils.db_query import get_rider_by_user_id, update_status
    rider = await get_rider_by_user_id(session, uid)
    if not rider:
        return None
    try:
        payload = await asyncio.to_thread(state, force)
    except Exception:
        logging.exception('АРМАДА: не получил состояние для обратной синхронизации')
        return None
    m = (bank_store.load('armada_shift') or {}).get(str(uid)) or {}
    shift = find_open(payload, rider.username, m.get('id') if m.get('open') else None)
    want = bool(shift)
    if bool(rider.status) != want:
        await update_status(session, uid, want)
    _remember(uid, m, shift)
    if not shift:
        if eto_today.state(uid) is not False:
            eto_today.mark(uid, False)
        return None
    done = eto_done(shift)
    if eto_today.state(uid) is not done:
        eto_today.mark(uid, done)
    _set_last_car(uid, shift.get('vehiclePlate'))
    return shift
