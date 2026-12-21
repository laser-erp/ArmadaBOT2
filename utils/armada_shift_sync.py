"""Смена и ЕТО из бота → Армада. Единый источник — Армада, бот (Telegram/MAX) только оболочка.

bank_store 'armada_shift': {uid: {id, open, startedAt, endedAt, driverName, car, odo}} — привязка
смены бота к смене Армады. Открытие/закрытие смены и ЕТО идут в Армаду теми же полями, что и из /v.
"""
import datetime
import logging
import threading
import uuid

from utils import armada_sync, bank_store

KEY = 'armada_shift'
MSK = datetime.timezone(datetime.timedelta(hours=3))
_lock = threading.RLock()


def _map():
    return bank_store.load(KEY) or {}


def _save(m):
    bank_store.save(KEY, m)


def _now():
    return datetime.datetime.now(MSK).replace(microsecond=0).isoformat()


def _num(v):
    try:
        f = float(str(v).replace(',', '.').strip())
        return int(f) if f.is_integer() else f
    except Exception:
        return v


def _invalidate():
    """Сбросить кэш обратной синхронизации: только что сами записали смену в Армаду."""
    try:
        from utils import armada_shift_pull
        armada_shift_pull.invalidate()
    except Exception:
        pass


def open_shift(uid, name='', car='', started_at=None):
    """Открыть смену в Армаде (бот — оболочка). → id смены или ''. Повторно не открывает."""
    if not armada_sync.cfg().get('enabled'):
        return ''
    uid = str(uid)
    with _lock:
        m = _map()
        x = m.get(uid) or {}
        if x.get('id') and x.get('open'):
            return x['id']
        shift_id = str(uuid.uuid4())
        started = started_at or _now()
        shift = {
            'id': shift_id, 'spaceId': armada_sync.space_id(), 'driverName': name or '',
            'vehiclePlate': car or '', 'startedAt': started, 'status': 'open',
        }
        res = armada_sync._call('POST', '/shifts', {'shift': shift}) or {}
        got = res.get('shift') or {}
        m[uid] = {'id': shift_id, 'open': True, 'startedAt': started, 'driverName': name or '',
                  'car': car or '', 'driverId': got.get('driverId'),
                  'vehicleId': got.get('vehicleId')}
        _save(m)
    _invalidate()
    logging.info('АРМАДА: смена бота %s открыта (%s, %s)', shift_id, name, car)
    return shift_id


def _vehicle_id(car):
    """ID машины в Армаде по госномеру (нужен, если в ЕТО выбрана другая машина)."""
    car = str(car or '').replace(' ', '').replace('-', '').upper()
    if not car:
        return None
    sid = armada_sync.space_id()
    r = armada_sync._call('GET', f'/spaces/{sid}/vehicles') or {}
    for v in r.get('vehicles') or r.get('items') or []:
        if str(v.get('plate') or '').replace(' ', '').replace('-', '').upper() == car:
            return v.get('id')
    return None


def push_eto(uid, args, when=None):
    """ЕТО бота → смена Армады. Если смены ещё нет (после выкладки/сбоя) — открыть по ЕТО и записать."""
    uid = str(uid)
    when = when or datetime.datetime.now()
    with _lock:
        m = _map()
        x = m.get(uid) or {}
        if not x.get('id') or not x.get('open'):
            car = args.get('car_number') or x.get('car') or ''
            sid = open_shift(uid, args.get('rider') or x.get('driverName') or '', car)
            m = _map()
            x = m.get(uid) or {}
            if not sid or not x.get('open'):
                logging.info('АРМАДА: ЕТО %s — смену не открыть', uid)
                return {'ok': False, 'why': 'no_shift'}
        sid = x['id']
        car = args.get('car_number') or x.get('car') or ''
        gur = args.get('gur')
        coolant = args.get('water')
        oil = args.get('maslo')
        shift = {
            'id': sid, 'spaceId': armada_sync.space_id(), 'driverName': args.get('rider') or x.get('driverName'),
            'startedAt': x.get('startedAt'), 'vehiclePlate': car,
            'odometer': _num(args.get('mileage')), 'fuelLiters': _num(args.get('gas')),
            'gur': gur, 'powerSteeringLevel': gur,
            'coolant': coolant, 'coolantLevel': coolant,
            'oil': oil, 'engineOilLevel': oil,
            'light': {'lowBeam': True, 'brake': True, 'turn': True},
            'completedAt': when.isoformat() if hasattr(when, 'isoformat') else str(when),
        }
        if x.get('driverId'):
            shift['driverId'] = x['driverId']
        if car and (car != x.get('car') or not x.get('vehicleId')):
            vid = _vehicle_id(car)
            if vid:
                shift['vehicleId'] = vid
                x['vehicleId'] = vid
            else:
                logging.warning('АРМАДА: машина %s не найдена в пространстве', car)
        shift = {k: v for k, v in shift.items() if v not in (None, '')}
        armada_sync._call('PATCH', '/shifts/' + sid, {'shift': shift})
        x['car'] = car
        m[uid] = x
        _save(m)
    _invalidate()
    logging.info('АРМАДА: ЕТО водителя %s передано в смену %s', uid, sid)
    return {'ok': True, 'shiftId': sid}


def close_shift(uid, odo=None):
    """Закрыть смену в Армаде (бот — оболочка)."""
    uid = str(uid)
    with _lock:
        m = _map()
        x = m.get(uid) or {}
        if not x.get('id') or not x.get('open'):
            return
        ended = _now()
        shift = {
            'id': x['id'], 'spaceId': armada_sync.space_id(), 'driverName': x.get('driverName') or '',
            'startedAt': x.get('startedAt'), 'endedAt': ended,
            'parkingOdometer': _num(odo) if odo is not None else None,
        }
        shift = {k: v for k, v in shift.items() if v not in (None, '')}
        armada_sync._call('PATCH', '/shifts/' + x['id'], {'shift': shift})
        x.update({'open': False, 'endedAt': ended, 'odo': shift.get('parkingOdometer')})
        m[uid] = x
        _save(m)
    _invalidate()
    logging.info('АРМАДА: смена бота %s закрыта', x['id'])


def note_odo(uid, odo):
    with _lock:
        m = _map()
        uid = str(uid)
        if uid in m:
            m[uid]['odo'] = _num(odo)
            _save(m)


def shift_odo(uid):
    return (_map().get(str(uid)) or {}).get('odo')


def _bg(fn, *args):
    def run():
        try:
            fn(*args)
        except Exception:
            logging.exception('АРМАДА: смена бота')
    threading.Thread(target=run, daemon=True).start()


def open_shift_bg(uid, name='', car='', started_at=None):
    _bg(open_shift, uid, name, car, started_at)


def push_eto_bg(uid, args, when=None):
    _bg(push_eto, uid, args, when)


def close_shift_bg(uid, odo=None):
    _bg(close_shift, uid, odo)
