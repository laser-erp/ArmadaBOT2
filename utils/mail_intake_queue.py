"""Очередь писем для Армады (27.12.2026): Армада недоступна — письмо не теряем, отправим автоматически позже.

Одно письмо — один JSON (payload для POST /doc-intake/email, вложения в dataUrl). Дедуп по Message-ID:
повторная постановка того же письма не плодит файлы. Очередь чистится по количеству/объёму/возрасту.
"""
import hashlib
import json
import os
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.path.join(ROOT, 'files', 'mail_intake_queue')
LIMIT = 300
MAX_BYTES = 300 * 1024 * 1024
MAX_AGE = 14 * 24 * 3600


def _key(payload):
    mid = str((payload or {}).get('messageId') or '').strip().lower()
    raw = mid or '|'.join(str((payload or {}).get(k) or '') for k in ('from', 'subject', 'date'))
    return hashlib.sha1(raw.encode('utf-8')).hexdigest()[:24]


def _files():
    try:
        names = [n for n in os.listdir(BASE) if n.endswith('.json')]
    except OSError:
        return []
    out = []
    for n in names:
        path = os.path.join(BASE, n)
        try:
            out.append((path, os.path.getmtime(path), os.path.getsize(path)))
        except OSError:
            continue
    return sorted(out, key=lambda x: x[1])


def enqueue(payload, limit=LIMIT):
    """→ путь файла очереди или None. Ошибки — в лог у вызывающего."""
    os.makedirs(BASE, exist_ok=True)
    path = os.path.join(BASE, _key(payload) + '.json')
    if os.path.exists(path):
        return path
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(payload, f, ensure_ascii=False)
    os.replace(tmp, path)
    prune(limit)
    return path


def prune(limit=LIMIT, max_bytes=MAX_BYTES, max_age=MAX_AGE):
    """Убрать старые/лишние письма из очереди: по возрасту, числу и общему размеру."""
    now = time.time()
    rows = _files()
    for path, mtime, _size in rows:
        if now - mtime > max_age:
            _rm(path)
    rows = _files()
    while len(rows) > limit or sum(r[2] for r in rows) > max_bytes:
        _rm(rows.pop(0)[0])


def _rm(path):
    try:
        os.remove(path)
    except OSError:
        pass


def pending(limit=5):
    """Самые старые письма первыми: [(путь, payload)]."""
    out = []
    for path, _mtime, _size in _files()[:limit]:
        try:
            with open(path, encoding='utf-8') as f:
                data = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(data, dict):
            out.append((path, data))
    return out


def remove(path):
    _rm(path)


def stats():
    rows = _files()
    return {'count': len(rows), 'bytes': sum(r[2] for r in rows)}
