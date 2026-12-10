"""Одинаково в обоих мессенджерах (Евгений 7.12: «всё во всех мессенджерах должно быть одинаково»). Человек связан и с
Telegram, и с MAX — сообщение и файл от бота уходят туда, где он сейчас (как раньше), а копия для второго мессенджера
ждёт в очереди (maxbot/backlog.py) и досылается, когда человек туда зайдёт (Евгений 7.12: «не одновременно во все чаты»).
Правки и удаления сообщений — только в основном (номера сообщений в мессенджерах разные)."""
import io
import logging

from maxbot import api, store

MIRROR = {'sendmessage', 'senddocument', 'sendphoto'}


def max_user_of(vid):
    """Человек vid связан с MAX → его номер в MAX или None."""
    try:
        vid = int(vid)
    except (TypeError, ValueError):
        return None
    if vid >= store.OFFSET:
        return vid - store.OFFSET
    for mu, tg in store._db()['links'].items():
        if int(tg) == vid:
            return int(mu)
    return None


def max_target(vid):
    """MAX-адрес человека из Telegram, связанного с MAX, или None (только MAX / не связан)."""
    try:
        vid = int(vid)
    except (TypeError, ValueError):
        return None
    if vid >= store.OFFSET:
        return None
    mu = max_user_of(vid)
    return (store._db()['users'].get(str(vid)) or {'max_user': mu, 'chat_id': None}) if mu else None


def _copy_files(files):
    """Файлы — в байты, чтобы отправить дважды (поток читается один раз) → (для копии, для основного)."""
    if not files:
        return files, files
    from aiogram.types import InputFile
    a, b = {}, {}
    for k, f in files.items():
        if isinstance(f, InputFile):
            raw = f.file.read() if hasattr(f.file, 'read') else open(f.file, 'rb').read()
            a[k], b[k] = InputFile(io.BytesIO(raw), filename=f.filename), InputFile(io.BytesIO(raw), filename=f.filename)
        else:
            a[k] = b[k] = f
    return a, b


async def mirror(bot, tg_request, method, data, files, t, kwargs):
    """Копия во второй мессенджер; → files для основной отправки."""
    if method.lower() not in MIRROR or 'chat_id' not in data or not api.token():
        return files
    second = max_target(data['chat_id'])
    if not second:
        return files
    from maxbot import backlog
    if int(data['chat_id']) in backlog.FLUSHING:  # это и есть досылка — заново в очередь не кладём
        return files
    mine, rest = _copy_files(files)
    try:  # t — основной MAX → копия ждёт Telegram; основной Telegram → копия ждёт MAX
        backlog.add(int(data['chat_id']), 'tg' if t else 'max', method, data, mine)
    except Exception as e:
        logging.getLogger('max').warning('Копия во второй мессенджер (%s): %s', method, e)
    return rest
