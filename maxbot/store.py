"""Кто есть кто в MAX: номер человека в боте (как в Telegram), номера сообщений, где человек писал последним.
Файл files/max_ids.json (на сервере, не в git).
- Привязанный (код из Telegram /max) — работает под своим номером Telegram: смены, заказы, права админа — те же.
- Новый — получает номер OFFSET + номер MAX (с номерами Telegram не пересекается)."""
import hashlib
import json
import os
import random
import time

from maxbot.api import ROOT

PATH = os.path.join(ROOT, 'files', 'max_ids.json')
OFFSET = 10 ** 15
_data = None


def _db():
    global _data
    if _data is None:
        try:
            with open(PATH, encoding='utf-8') as f:
                _data = json.load(f)
        except (OSError, ValueError):
            _data = {}
        for k in ('users', 'links', 'mids', 'codes', 'files', 'last'):
            _data.setdefault(k, {})
        _data.setdefault('next_mid', 1)
    return _data


def _save():
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    tmp = PATH + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(_db(), f, ensure_ascii=False)
    os.replace(tmp, PATH)


def uid(max_user):
    """Номер в боте для человека MAX."""
    return int(_db()['links'].get(str(max_user)) or OFFSET + int(max_user))


def seen(max_user, chat_id, name=''):
    """Человек написал в MAX → ответы ему идут в MAX."""
    vid = uid(max_user)
    d = _db()
    d['users'][str(vid)] = {'max_user': int(max_user), 'chat_id': chat_id, 'name': name}
    d['last'][str(vid)] = 'max'
    _save()
    return vid


def seen_tg(vid):
    """Человек написал в Telegram → ответы ему идут в Telegram (если был в MAX)."""
    d = _db()
    if d['last'].get(str(vid)) == 'max':
        d['last'][str(vid)] = 'tg'
        _save()


def target(vid):
    """Куда слать человеку с номером vid: {'max_user', 'chat_id'} или None (→ Telegram)."""
    d = _db()
    try:
        vid = int(vid)
    except (TypeError, ValueError):
        return None
    if vid >= OFFSET or d['last'].get(str(vid)) == 'max':
        return d['users'].get(str(vid)) or ({'max_user': vid - OFFSET, 'chat_id': None} if vid >= OFFSET else None)
    return None


def mid_num(mid):
    """Номер сообщения MAX (строка) → число, как в Telegram."""
    d = _db()
    for k, v in d['mids'].items():
        if v == mid:
            return int(k)
    n = d['next_mid']
    d['next_mid'] = n + 1
    d['mids'][str(n)] = mid
    if len(d['mids']) > 5000:  # старые не нужны
        for k in sorted(d['mids'], key=int)[:1000]:
            d['mids'].pop(k)
    _save()
    return n


def mid_of(num):
    return _db()['mids'].get(str(num))


def file_id(url, name=''):
    """Файл из MAX → file_id для обработчиков (скачивание — по ссылке)."""
    d = _db()
    key = 'max' + hashlib.md5(url.encode()).hexdigest()[:16]
    d['files'][key] = {'url': url, 'name': name}
    if len(d['files']) > 2000:
        for k in list(d['files'])[:500]:
            d['files'].pop(k)
    _save()
    return key


def file_url(fid):
    return (_db()['files'].get(fid) or {}).get('url')


def new_code(tg_id):
    """Код привязки: человек набирает /max в Telegram и присылает код боту в MAX (действует час)."""
    d = _db()
    code = f'{random.randint(100000, 999999)}'
    d['codes'][code] = {'tg': int(tg_id), 'until': time.time() + 3600}
    _save()
    return code


def link(max_user, code):
    """Код верный → человек MAX работает под своим номером Telegram. Возвращает номер Telegram или None."""
    d = _db()
    c = d['codes'].pop(str(code).strip(), None)
    if not c or c['until'] < time.time():
        return None
    old = d['links'].get(str(max_user)) or OFFSET + int(max_user)
    d['links'][str(max_user)] = c['tg']
    d['users'].pop(str(old), None)
    d['last'].pop(str(old), None)
    _save()
    return c['tg']
