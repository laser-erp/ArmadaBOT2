"""Дедупликация писем по Message-ID (Евгений 27.12.2026).

После восстановления почты из бэкапа UID писем меняются, и уже обработанное письмо снова выглядит новым.
Храним Message-ID обработанных писем в bank_store (files/bank/mail_done.json) и пропускаем повтор.
"""
import logging
import time

from utils import bank_store

KEY = 'mail_done'
LIMIT = 5000  # сколько последних Message-ID помним


def _mid(letter):
    return str(letter.get('message_id') or '').strip().lower()


def seen(letter):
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
