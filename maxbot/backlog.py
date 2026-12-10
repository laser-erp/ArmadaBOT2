"""Копия в «второй» мессенджер — не сразу, а когда человек туда зайдёт (Евгений 7.12: «не одновременно во все чаты, а
когда водитель туда перешёл — подгрузил, и бот досылает то, чего не хватало»). Сообщения и файлы бота человеку,
связанному и с Telegram, и с MAX, уходят туда, где он сейчас; копия ждёт в очереди files/backlog.json (файлы — в
files/backlog/). Человек написал/нажал во втором мессенджере → бот досылает пропущенное по порядку (кнопки не
переносим — они устарели). Очередь: не больше 30 сообщений на человека и мессенджер, не старше 3 суток."""
import asyncio
import json
import logging
import os
import time

from maxbot.api import ROOT

PATH = os.path.join(ROOT, 'files', 'backlog.json')
DIR = os.path.join(ROOT, 'files', 'backlog')
MAX_ITEMS, DAYS = 30, 3
FLUSHING = set()  # кому сейчас досылаем — эти сообщения заново в очередь не кладём
log = logging.getLogger('max')


def _load():
    try:
        with open(PATH, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save(d):
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    with open(PATH + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(PATH + '.tmp', PATH)


def _drop_file(it):
    if it.get('file'):
        try:
            os.remove(it['file'])
        except OSError:
            pass


def transient(text):
    """8.12 («Думаю… не убирается»): «⏳ Думаю…», «⏳ Обновляю…», «⏳ Записываю…» — сообщения на минуту; во второй мессенджер
    их не досылаем (там они остались бы навсегда, без отметки «удалить»)."""
    return str(text or '').lstrip().startswith('⏳')


def add(vid, side, method, data, files):
    """Положить копию в очередь: side — где человека сейчас НЕТ ('tg' или 'max')."""
    if transient(data.get('text') or data.get('caption')):
        return
    it = {'ts': time.time(), 'method': method.lower(), 'text': data.get('text') or data.get('caption') or '',
          'mode': data.get('parse_mode')}
    f = (files or {}).get('document') or (files or {}).get('photo')
    if f is not None:
        raw = f.file.read() if hasattr(f.file, 'read') else open(f.file, 'rb').read()
        if hasattr(f.file, 'seek'):
            f.file.seek(0)
        os.makedirs(DIR, exist_ok=True)
        it['file'] = os.path.join(DIR, f'{int(time.time() * 1000)}_{os.path.basename(f.filename or "file")}')
        it['name'] = f.filename or 'file'
        with open(it['file'], 'wb') as out:
            out.write(raw)
    elif it['method'] != 'sendmessage':  # файл не из байтов (file_id) — переносить нечем
        return
    d = _load()
    q = d.setdefault(f'{vid}:{side}', [])
    q.append(it)
    while len(q) > MAX_ITEMS:
        _drop_file(q.pop(0))
    _save(d)


def _take(vid, side):
    d = _load()
    q = d.pop(f'{vid}:{side}', [])
    if q:
        _save(d)
    old = time.time() - DAYS * 86400
    for it in q:
        if it['ts'] < old:
            _drop_file(it)
    return [it for it in q if it['ts'] >= old and not transient(it.get('text'))]


def _put_back(vid, side, items):
    d = _load()
    d[f'{vid}:{side}'] = items + d.get(f'{vid}:{side}', [])
    _save(d)


def pending(vid, side):
    return len(_load().get(f'{vid}:{side}') or ())


async def flush(bot, vid, side):
    """Человек зашёл в мессенджер side — досылаем пропущенное."""
    if not pending(vid, side) or vid in FLUSHING:
        return
    items = _take(vid, side)
    if not items:
        return
    FLUSHING.add(vid)
    sent = 0
    try:
        from aiogram.types import InputFile
        await bot.send_message(vid, f'📥 Пока вас здесь не было — {len(items)} сообщ. от бота (кнопки в них уже неактуальны):')
        for it in items:
            when = time.strftime('%d.%m %H:%M', time.localtime(it['ts']))
            text = f'🕐 {when}\n{it["text"]}'
            if it.get('file'):
                await bot.send_document(vid, InputFile(it['file'], filename=it['name']), caption=text[:1000],
                                        parse_mode=it['mode'])
            else:
                await bot.send_message(vid, text, parse_mode=it['mode'])
            sent += 1
            await asyncio.sleep(0.3)
    except Exception as e:
        log.warning('Дослать пропущенное (%s) не вышло: %s', side, e)
        _put_back(vid, side, items[sent:])
        return
    finally:
        FLUSHING.discard(vid)
    for it in items:
        _drop_file(it)
