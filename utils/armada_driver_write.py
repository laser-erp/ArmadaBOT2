"""Армада ← бот: запись документов водителя и декодирование фото (28.12.2026, правило 35).

`PATCH /drivers/:id` (супер-токен бота) — только переданные поля, пустым не затираем.
Фото из state.drivers (data-URL) сохраняются в files/driver_cache для отправки в «Пакете».
"""
import base64
import logging
import os
import re
import threading

from utils import armada_sync
from utils.armada_driver_pull import PHOTO_FIELDS, find, invalidate

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE_DIR = os.path.join(ROOT, 'files', 'driver_cache')
_MIME = {'image/jpeg': '.jpg', 'image/png': '.png', 'image/webp': '.webp',
         'image/heic': '.heic', 'image/heif': '.heif'}


def save(name='', phone='', driver_id='', force=True, **fields):
    """Записать поля в карточку водителя Армады. Пустые значения не отправляем."""
    allowed = {'licenseNo', 'licenseIssuedAt', 'snils'} | set(PHOTO_FIELDS)
    patch = {k: str(v) for k, v in fields.items() if k in allowed and v not in (None, '')}
    if not patch:
        return {'ok': False, 'why': 'no_fields'}
    d = find(name=name, phone=phone, driver_id=driver_id, force=force)
    if not d:
        return {'ok': False, 'why': 'driver_not_found'}
    item = {'id': d.get('id'), 'spaceId': d.get('spaceId')}
    if d.get('companyId'):
        item['companyId'] = d.get('companyId')
    item.update(patch)
    try:
        res = armada_sync._call('PATCH', f"/drivers/{d.get('id')}", {'driver': item}) or {}
    except Exception as e:
        logging.warning('АРМАДА: не записал документы водителя %s: %s', d.get('name'), str(e)[:200])
        return {'ok': False, 'why': 'armada_error'}
    invalidate()
    return {'ok': True, 'driverId': d.get('id'), 'rev': res.get('rev')}


def file_data_url(path):
    """Локальный файл-картинка → data-URL для фото-поля карточки Армады (PDF и прочее — '')."""
    low = str(path or '').lower()
    mime = next((v for k, v in (('.jpg', 'image/jpeg'), ('.jpeg', 'image/jpeg'),
                                ('.png', 'image/png'), ('.webp', 'image/webp')) if low.endswith(k)), '')
    if not mime:
        return ''
    try:
        with open(path, 'rb') as f:
            raw = f.read()
    except OSError:
        return ''
    return 'data:' + mime + ';base64,' + base64.b64encode(raw).decode()


def photo_file(value, key=''):
    """data-URL (или http-ссылка) фото Армады → файл в files/driver_cache; '' — не вышло."""
    if not isinstance(value, str) or not value:
        return ''
    try:
        if value.startswith('data:image/'):
            m = re.match(r'^data:(image/[\w.+-]+);base64,(.+)$', value, re.S | re.I)
            if not m:
                return ''
            raw, mime = base64.b64decode(m.group(2)), m.group(1).lower()
        elif value.startswith(('http://', 'https://')):
            import requests
            r = requests.get(value, timeout=10)
            mime = str(r.headers.get('Content-Type', '')).split(';')[0].lower()
            if r.status_code != 200 or not mime.startswith('image/'):
                return ''
            raw = r.content
        else:
            return ''
    except Exception:
        logging.warning('АРМАДА: не декодировал фото водителя')
        return ''
    safe = re.sub(r'[^\w.-]', '_', str(key or 'photo'))[:80]
    ext = _MIME.get(mime, '.jpg')
    os.makedirs(CACHE_DIR, exist_ok=True)
    path = os.path.join(CACHE_DIR, safe + ext)
    tmp = path + f'.{os.getpid()}.{threading.get_ident()}.tmp'
    try:
        with open(tmp, 'wb') as f:
            f.write(raw)
        os.replace(tmp, path)
    except OSError:
        logging.warning('АРМАДА: не сохранил фото водителя на диск')
        return ''
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
    return path
