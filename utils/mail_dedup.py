"""Дедупликация писем по Message-ID (Евгений 27.12.2026).

После восстановления почты из бэкапа UID писем меняются, и уже обработанное письмо снова выглядит новым.
Храним Message-ID обработанных писем в bank_store (files/bank/mail_done.json) и пропускаем повтор.
"""
import logging
import time

from utils import bank_store

KEY = 'mail_done'
LIMIT = 5000  # сколько последних Message-ID помним
_SEEDED = False


def _legacy_mids():
    """Message-ID старых заявок и ответов, обработанных до появления mail_done."""
    import glob
    import json
    import os

    from utils import zayavka_store
    out = [str((rec or {}).get('message_id') or '').strip().lower()
           for rec in bank_store.load('mail_replies').values()]
    for path in glob.glob(os.path.join(zayavka_store.BASE, '*', 'meta.json')):
        try:
            with open(path, encoding='utf-8') as f:
                mid = str(json.load(f).get('mail_message_id') or '').strip().lower()
        except (OSError, ValueError):
            continue
        out.append(mid)
    return [m for m in out if m]


def seed():
    """Один раз за процесс: старые письма тоже считаем обработанными, чтобы бэкап не повторил заявки."""
    global _SEEDED
    if _SEEDED:
        return
    _SEEDED = True
    data = bank_store.load(KEY)
    if not isinstance(data, dict):
        data = {}
    changed = False
    for mid in _legacy_mids():
        if mid not in data:
            data[mid] = 0  # 0 — обработано до учёта; такие записи первыми уходят при обрезке
            changed = True
    if changed:
        bank_store.save(KEY, data)


def _mid(letter):
    return str(letter.get('message_id') or '').strip().lower()


def seen(letter):
    seed()
    mid = _mid(letter)
    return bool(mid) and mid in (bank_store.load(KEY) or {})


def mark(letter):
    mid = _mid(letter)
    if not mid:
        return
    data = bank_store.load(KEY)
    if not isinstance(data, dict):
        data = {}
    data[mid] = int(time.time())
    if len(data) > LIMIT:  # не растить файл бесконечно — оставляем последние
        data = dict(sorted(data.items(), key=lambda kv: kv[1])[-LIMIT:])
    bank_store.save(KEY, data)


def wrap(one, drop):
    """Обёртка [_one]: обработанное письмо с тем же Message-ID — пропустить и удалить его файлы."""
    async def wrapped(bot, letter, user):
        if seen(letter):
            logging.info('Почта: письмо %s уже обработано (Message-ID %s) — пропускаю',
                         letter.get('uid'), letter.get('message_id'))
            drop(letter)
            return
        await wrapped.inner(bot, letter, user)
        mark(letter)
    wrapped.inner = one  # тесты могут подменить сам разбор, оставив дедупликацию
    return wrapped
