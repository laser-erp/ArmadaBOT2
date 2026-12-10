"""Повторная отправка заявки (Евгений 24.11: «сделай удаление предыдущей с заменой на актуальную»).

Та же заявка = тот же файл (по содержимому) или та же дата + адрес загрузки. Прежнее сообщение у водителя
удаляем (Telegram даёт удалить только младше 48 часов), новое помечаем «🔄 Обновлённая заявка».
"""
import hashlib
import os

from utils import zayavka_store as store


def digest(src):
    try:
        with open(src, 'rb') as f:
            return hashlib.sha1(f.read()).hexdigest()
    except (OSError, TypeError):
        return ''


def _key(meta):
    f = meta.get('fields', {})
    load = ' '.join((f.get('load') or '').lower().split())
    return (f.get('date') or '', load) if f.get('date') and load else None


def previous(zid, meta):
    """Прежние версии этой заявки (отправленные или в очереди, не заменённые): (тот же файл, похожие).
    Похожие — другой файл, но та же дата и адрес загрузки: это может быть второй рейс — спрашиваем админа."""
    h = meta.get('src_hash') or digest(meta.get('src'))
    key = _key(meta)
    same, similar = [], []
    try:
        names = os.listdir(store.BASE)
    except OSError:
        return same, similar
    for other in names:
        if other == zid:
            continue
        m = store.load(other)
        if not (m.get('sent') or m.get('queued')) or m.get('replaced_by') or m.get('done'):
            continue
        if h and (m.get('src_hash') or digest(m.get('src'))) == h:
            same.append((other, m))
        elif key and _key(m) == key:
            similar.append((other, m))
    return same, similar


async def remove(bot, prev, new_zid):
    """Удалить прежние сообщения у водителей. Возвращает, всё ли удалилось."""
    all_gone = True
    for other, m in prev:
        ok = False
        for key in ('message_id', 'notice_id'):  # полная заявка или строка «📥 Следующий заказ»
            if m.get('chat_id') and m.get(key):
                try:
                    ok = await bot.delete_message(m['chat_id'], m[key]) or ok
                except Exception:  # старше 48 часов или водитель удалил сам
                    pass
        all_gone = all_gone and bool(ok)
        store.save(other, replaced_by=new_zid)
    return all_gone


def header(prev):
    return '🔄 Обновлённая заявка (актуальная)\n\n' if prev else ''
