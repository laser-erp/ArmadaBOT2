"""Факт разгрузки по заказу (Евгений 15.12: «как с загрузкой»): водитель отмечает прибытие на выгрузку, «Выгружают»,
убытие, состояние груза и замечания — те же данные нужны для Транспортной накладной (ЭТрН) при разгрузке.

Хранение — files/bank/unload_facts.json (bank_store 'unload_facts'), ключ — номер заказа (tracks.id):
{'24': {'order_no': 24, 'route': '...', 'order_date': '15.12.2026', 'customer': '...', 'driver_id': 123,
        'arrive_date': '2026-12-15', 'arrive_time': '14:20', 'unload_start_date': ..., 'unload_start_time': ...,
        'depart_date': ..., 'depart_time': ..., 'cargo_condition': 'Без повреждений', 'remarks': 'Нет замечаний',
        'updated_at': '2026-12-15T15:42:10'}}
Шаги строго по порядку: прибыл → «Выгружают» → убыл → состояние груза → замечания → «Закрыть заказ»."""
import datetime
import logging
import re
import threading
from zoneinfo import ZoneInfo

from utils import bank_store

KEY = 'unload_facts'
MSK = ZoneInfo('Europe/Moscow')  # 15.12: время факта разгрузки — МСК (как и остальные отметки бота)
_LOCK = threading.Lock()
NO_REMARKS = 'Нет замечаний'

# Шаги строго по порядку: код, подпись кнопки, callback.
STEPS = [
    ('arrive', '🚚 Прибыл на выгрузку', 'unload_arrive'),
    ('unload_start', '⏳ Выгружают', 'unload_start'),
    ('depart', '🏁 Убытие', 'unload_depart'),
    ('condition', '📦 Состояние груза', 'unload_cargo'),
    ('remarks', '✏️ Замечания и оговорки', 'unload_remarks'),
]
STEP_CODES = [code for code, _, _ in STEPS]
STEP_LABELS = {code: label for code, label, _ in STEPS}
STEP_BUTTONS = {code: (label, cb) for code, label, cb in STEPS}

# Время шагов (подтверждение в handlers/user/trip_time.py): поле в записи и слово для сообщений.
TIME_CODES = ('arrive', 'unload_start', 'depart')
TIME_WORDS = {'arrive': 'прибытие на выгрузку', 'unload_start': 'постановка на разгрузку',
              'depart': 'убытие с выгрузки'}

# Состояние груза (15.12, как предложил Евгений): код → подпись.
CARGO = [
    ('ok', 'Без повреждений'),
    ('damaged', 'Повреждён'),
    ('partial', 'Частично повреждён'),
    ('rejected', 'Не принят'),
]
CARGO_LABELS = dict(CARGO)
_NO_REMARKS_WORDS = {'', 'нет', 'нет замечаний', 'без замечаний', '-', '—'}

_TIME_RE = re.compile(r'^\s*(?:(\d{1,2})[./](\d{1,2})(?:[./](\d{2,4}))?\s+)?(\d{1,2})[:.](\d{2})\s*$')
_ISO_RE = re.compile(r'^\s*(\d{4})-(\d{2})-(\d{2})[ T](\d{1,2}):(\d{2})\s*$')


def _load():
    return bank_store.load(KEY) or {}


def _save(d):
    bank_store.save(KEY, d)


def _msk_now():
    return datetime.datetime.now(MSK).replace(tzinfo=None)


def _now(when=None):
    return when or _msk_now()


def _stamp(rec):
    rec['updated_at'] = _msk_now().strftime('%Y-%m-%dT%H:%M:%S')
    return rec


def _has(rec, prefix):
    return bool(rec.get(f'{prefix}_date') and rec.get(f'{prefix}_time'))


def _done(rec, code):
    if code in TIME_CODES:
        return _has(rec, code)
    if code == 'condition':
        return bool(rec.get('cargo_condition'))
    if code == 'remarks':
        return bool(rec.get('remarks'))
    return False


def _step_of(rec, skip_depart=False):
    for code in STEP_CODES:
        if skip_depart and code == 'depart':
            continue
        if not _done(rec, code):
            return code
    return 'close'


def _patch(track_id, **fields):
    with _LOCK:
        d = _load()
        rec = d.get(str(track_id)) or {'order_no': int(track_id)}
        rec.setdefault('order_no', int(track_id))
        rec.update(fields)
        d[str(track_id)] = _stamp(rec)
        _save(d)
        return d[str(track_id)]


def get(track_id):
    return _load().get(str(track_id)) or {}


def started(track_id):
    """Водитель уже отметил хотя бы один шаг выгрузки."""
    rec = get(track_id)
    return any(_has(rec, code) for code in TIME_CODES)


def has_facts(track_id):
    return started(track_id) or bool(get(track_id).get('cargo_condition') or get(track_id).get('remarks'))


def is_done(track_id, code):
    return _done(get(track_id), code)


STEP_FIELDS = ('arrive_date', 'arrive_time', 'unload_start_date', 'unload_start_time',
               'depart_date', 'depart_time', 'cargo_condition', 'remarks')


def points_of(track_id):
    """Точки кругорейса из заявки заказа (пусто — обычный рейс)."""
    try:
        from utils import roundtrip
        return roundtrip.track_points(track_id)
    except Exception:
        return []


def point_index(track_id):
    try:
        return int(get(track_id).get('point') or 0)
    except Exception:
        return 0


def current_point(track_id):
    pts = points_of(track_id)
    i = point_index(track_id)
    return (pts[i], i, pts) if 0 <= i < len(pts) else (None, i, pts)


def advance_point(track_id):
    """Точка пройдена: сохранить её шаги в points_done и перейти к следующей (только кругорейс, >2 точек)."""
    pts = points_of(track_id)
    if len(pts) <= 2:
        return False
    rec = get(track_id)
    i = int(rec.get('point') or 0)
    last = i >= len(pts) - 1  # 24.12: последняя точка тоже пройдена — отметить в Армаде, но дальше не переходить
    done = list(rec.get('points_done') or [])
    snap = {k: rec.get(k) for k in STEP_FIELDS if rec.get(k) not in (None, '')}
    snap.update({'index': i, 'kind': pts[i].get('kind'), 'address': pts[i].get('address'),
                 'done_at': _msk_now().isoformat(timespec='seconds')})
    done.append(snap)
    fields = {'point': i if last else i + 1, 'points_done': done}
    for k in STEP_FIELDS:
        fields[k] = None
    _patch(track_id, **fields)
    try:  # 24.12: отметить точку и в заказе Армады («Сейчас: точка N из M» в карточке)
        from utils import armada_route_done
        armada_route_done.mark(track_id, i, snap.get('done_at') or '')
    except Exception:
        logging.exception('кругорейс: отметка точки в Армаде %s', track_id)
    return not last


def _same_place(a, b):
    """Та же точка/место (для кругорейса: выгрузка и следующая загрузка в одном месте)."""
    def n(x):
        return ' '.join(str(x or '').replace('ё', 'е').lower().split())
    return bool(n(a)) and n(a) == n(b)


def next_step(track_id):
    """Следующий шаг водителя: код из STEPS, 'loaded' — загрузка текущей точки кругорейса, 'close' — всё пройдено."""
    rec = get(track_id)
    pts = points_of(track_id)
    if len(pts) > 2:
        i = int(rec.get('point') or 0)
        cur = pts[i] if 0 <= i < len(pts) else None
        if cur and cur.get('kind') == 'load':
            return 'loaded'   # загрузка на текущей точке: ждём «Загрузился»
        nxt = pts[i + 1] if i + 1 < len(pts) else None
        # 24.12 (Евгений): «зачем „Убытие“, если тут же гружусь» — выгрузка и следующая загрузка
        # на том же адресе: «Убытие» не спрашиваем совсем (шаг пропускается), сразу состояние груза → замечания.
        skip_dep = bool(cur and cur.get('kind') == 'unload' and nxt
                        and _same_place(cur.get('address'), nxt.get('address')))
        step = _step_of(rec, skip_dep)
        if step == 'close' and i < len(pts) - 1:
            return 'arrive'
        return step
    return _step_of(rec)


def mark(track_id, which, when=None, driver_id=None, route='', order_date='', customer=''):
    """Отметить время шага (arrive / unload_start / depart); заодно сохранить, к какому заказу относится."""
    if which not in TIME_CODES:
        raise ValueError(f'неизвестный шаг времени: {which}')
    now = _now(when)
    fields = {f'{which}_date': now.strftime('%Y-%m-%d'), f'{which}_time': now.strftime('%H:%M')}
    if driver_id is not None:
        fields['driver_id'] = driver_id
    for key, val in (('route', route), ('order_date', order_date), ('customer', customer)):
        if val:
            fields[key] = val
    return _patch(track_id, **fields)


def set_time(track_id, which, date_iso, time_str):
    """Поправить время шага вручную (после «✏️ Поправить»)."""
    if which not in TIME_CODES:
        raise ValueError(f'неизвестный шаг времени: {which}')
    return _patch(track_id, **{f'{which}_date': date_iso, f'{which}_time': time_str})


def shift(track_id, which, minutes):
    """Сдвинуть время шага на ±минуты (дата тоже переедет, если через полночь). → запись или None."""
    if which not in TIME_CODES:
        return None
    with _LOCK:
        d = _load()
        rec = d.get(str(track_id)) or {}
        if not _has(rec, which):
            return None
        t = datetime.datetime.strptime(f'{rec[which + "_date"]} {rec[which + "_time"]}', '%Y-%m-%d %H:%M')
        t += datetime.timedelta(minutes=int(minutes))
        rec[f'{which}_date'], rec[f'{which}_time'] = t.strftime('%Y-%m-%d'), t.strftime('%H:%M')
        d[str(track_id)] = _stamp(rec)
        _save(d)
        return rec


def parse_time(text, day=None):
    """'14:20' / '15.12 14:20' / '15.12.2026 14:20' → ('2026-12-15', '14:20') или None."""
    day = day or _msk_now().date()
    s = (text or '').strip()
    m = _ISO_RE.match(s)
    if m:
        y, mo, d, h, mi = (int(x) for x in m.groups())
    else:
        m = _TIME_RE.match(s)
        if not m:
            return None
        d, mo, y, h, mi = m.groups()
        h, mi = int(h), int(mi)
        if d is None:
            y, mo, d = day.year, day.month, day.day
        else:
            y = int(y) + (2000 if int(y) < 100 else 0) if y else day.year
            d, mo = int(d), int(mo)
    try:
        dt = datetime.datetime(int(y), int(mo), int(d), int(h), int(mi))
    except (TypeError, ValueError):
        return None
    return dt.strftime('%Y-%m-%d'), dt.strftime('%H:%M')


def set_condition(track_id, value):
    """Состояние груза: код ('ok', 'damaged', 'partial', 'rejected') или готовая подпись."""
    label = CARGO_LABELS.get(value, value)
    if label not in CARGO_LABELS.values():
        raise ValueError(f'неизвестное состояние груза: {value}')
    return _patch(track_id, cargo_condition=label)


def normalize_remarks(text):
    """Замечания одной строкой; пусто / «нет» → «Нет замечаний»."""
    s = ' '.join(str(text or '').split())
    return NO_REMARKS if s.lower() in _NO_REMARKS_WORDS else s


def set_remarks(track_id, text):
    return _patch(track_id, remarks=normalize_remarks(text))
