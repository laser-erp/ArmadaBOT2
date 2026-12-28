"""Армада → бот: документы водителя из карточки (правило 35, 28.12.2026).

Читаем `GET /admin/super/spaces/<sid>/state` → `payload.drivers` (там base64-фото, номер/дата ВУ, СНИЛС).
Кэш 45 с; ошибка/нет данных — {}; вызывающий код берёт старые файлы бота (`driver_docs`/`pack_store`).
Запись и декодирование фото — `utils/armada_driver_write.py`. Старые файлы бота не удаляем.
"""
import logging
import re
import threading
import time

from utils import armada_sync

TTL = 45.0
FAIL_TTL = 60.0
PHOTO_FIELDS = ('licensePhotoFront', 'licensePhotoBack', 'passportPhoto', 'passportRegPhoto')
_cache = {'t': 0.0, 'drivers': []}
_fail_until = 0.0
_lock = threading.Lock()


def _norm_name(s):
    return ' '.join(str(s or '').replace('ё', 'е').replace('Ё', 'Е').lower().split())


def _digits(s):
    return re.sub(r'\D', '', str(s or ''))


def _phone_key(s):
    d = _digits(s)
    return d[-10:] if len(d) >= 10 else d


def split_vu(text):
    """«51 27 115630 от 27.08.2016» → ('51 27 115630', '27.08.2016')."""
    s = str(text or '').strip()
    parts = re.split(r'\s+от\s+', s, maxsplit=1, flags=re.I)
    if len(parts) == 2:
        return parts[0].strip(), parts[1].strip()
    m = re.search(r'\s+(\d{2}[./]\d{2}[./]\d{4})\s*$', s)
    if m:
        return s[:m.start()].strip(), m.group(1)
    return s, ''


def _drivers(force=False):
    global _fail_until
    now = time.monotonic()
    with _lock:
        if not force and _cache['t'] and now - _cache['t'] < TTL:
            return list(_cache['drivers'])
        if not force and _fail_until > now:
            return []
    try:
        if not armada_sync.cfg().get('enabled'):
            return []
        sid = armada_sync.space_id()
        raw = armada_sync._call('GET', f'/admin/super/spaces/{sid}/state') or {}
        payload = raw.get('payload') if isinstance(raw.get('payload'), dict) else raw
        drivers = payload.get('drivers') if isinstance(payload, dict) else []
        drivers = drivers if isinstance(drivers, list) else []
    except Exception:
        logging.warning('АРМАДА: не прочитал водителей')
        with _lock:
            _fail_until = now + FAIL_TTL
        return []
    with _lock:
        _cache.update({'t': now, 'drivers': drivers})
        _fail_until = 0.0
    return list(drivers)


def invalidate():
    global _fail_until
    with _lock:
        _cache.update({'t': 0.0, 'drivers': []})
        _fail_until = 0.0


def find(name='', phone='', driver_id='', force=False):
    """Сырая карточка водителя Армады по id / телефону / ФИО (точное совпадение после нормализации)."""
    ds = _drivers(force)
    if driver_id:
        for d in ds:
            if str(d.get('id') or '') == str(driver_id):
                return d
        return {}
    p = _phone_key(phone)
    if p:
        hits = [d for d in ds if _phone_key(d.get('phone')) == p]
        if len(hits) == 1:
            return hits[0]
    nn = _norm_name(name)
    if nn:
        for d in ds:
            if _norm_name(d.get('name') or d.get('fio')) == nn:
                return d
    return {}


def normalize(d):
    if not isinstance(d, dict) or not d:
        return {}
    no = str(d.get('licenseNo') or '').strip()
    at = str(d.get('licenseIssuedAt') or '').strip()
    photos = {k: d[k] for k in PHOTO_FIELDS if isinstance(d.get(k), str) and d.get(k)}
    return {
        'driverId': str(d.get('id') or ''),
        'name': str(d.get('name') or d.get('fio') or '').strip(),
        'phone': str(d.get('phone') or '').strip(),
        'licenseNo': no,
        'issuedAt': at,
        'vu': (no + ((' от ' + at) if at else '')).strip() if no else '',
        'snils': str(d.get('snils') or '').strip(),
        'photos': photos,
        'companyId': d.get('companyId'),
        'source': 'armada',
    }


def all_drivers(force=False):
    return [normalize(d) for d in _drivers(force)]


def local_docs(name=''):
    if not name:
        return {}
    from utils import bank_store
    data = bank_store.load('driver_docs') or {}
    rec = data.get(name)
    if rec is None:
        for k, v in data.items():
            if _norm_name(k) == _norm_name(name):
                rec = v
                break
    return rec if isinstance(rec, dict) else {}


def driver_docs(name='', phone='', driver_id='', force=False):
    """Документы водителя: Армада — источник, пустые поля — из старого файла бота (fallback).
    `from` показывает, откуда взято поле: armada/bot; `photos` — только Армада (data-URL)."""
    arm = normalize(find(name=name, phone=phone, driver_id=driver_id, force=force))
    loc = local_docs(name or (arm.get('name') if arm else ''))
    out = {k: arm.get(k, '') for k in ('driverId', 'name', 'phone', 'licenseNo', 'issuedAt', 'vu', 'snils')}
    out['photos'] = dict(arm.get('photos') or {})
    out['from'] = {k: ('armada' if out.get(k) else '') for k in ('licenseNo', 'issuedAt', 'vu', 'snils')}
    if loc:
        if not out['vu'] and loc.get('vu'):
            out['vu'] = str(loc['vu'])
            out['from']['vu'] = 'bot'
            no, at = split_vu(loc['vu'])
            if not out['licenseNo'] and no:
                out['licenseNo'], out['from']['licenseNo'] = no, 'bot'
            if not out['issuedAt'] and at:
                out['issuedAt'], out['from']['issuedAt'] = at, 'bot'
        if not out['snils'] and loc.get('snils'):
            out['snils'], out['from']['snils'] = str(loc['snils']), 'bot'
    out['source'] = ('armada' if any(v == 'armada' for v in out['from'].values()) or out['photos']
                     else ('bot' if loc else 'none'))
    out['armadaPresent'] = bool(arm)
    return out
