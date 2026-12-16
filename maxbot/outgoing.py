"""Вызовы Telegram API от обработчиков → запросы MAX. Ответ — в виде Telegram, чтобы обработчики не заметили разницы."""
import asyncio
import logging
import time

from maxbot import api, store
from maxbot.keyboards import attachment

FMT = {'html': 'html', 'markdown': 'markdown', 'markdownv2': 'markdown'}
log = logging.getLogger('max')


def _fmt(data):
    return FMT.get(str(data.get('parse_mode') or '').lower())


def _tg_message(vid, mid, text=''):
    return {'message_id': store.mid_num(mid) if mid else 0, 'date': int(time.time()),
            'chat': {'id': int(vid), 'type': 'private'}, 'from': {'id': 0, 'is_bot': True, 'first_name': 'bot'},
            'text': text}


def _mid(resp):
    return ((resp or {}).get('message') or {}).get('body', {}).get('mid', '')


MENU_ROW = [{'type': 'callback', 'text': '☰ Меню', 'payload': 'max_menu'}]
DEL_ROW = [{'type': 'callback', 'text': '🗑 Убрать', 'payload': 'delmsg'}]  # 16.12: убрать сообщение бота
MENU = {'type': 'inline_keyboard', 'payload': {'buttons': [DEL_ROW, MENU_ROW]}}


def with_menu(kb):
    """Кнопки сообщения + ряд «🗑 Убрать» и «☰ Меню» внизу (Евгений 1.12: на iPhone старый MAX не показывает
    команды по «/»; 16.12: «к каждому сообщению кнопку чтобы оно исчезало»)."""
    if not kb:
        return MENU
    rows = kb['payload']['buttons']
    has_del = any(str(b.get('payload', '')) == 'delmsg' for r in rows for b in r)
    if not has_del and len(rows) < 30:
        rows.append(DEL_ROW)
    # 3.12 (Евгений: «зачем снова меню, если в него можно вернуться»): есть «Назад» — «☰ Меню» не добавляем
    back = any('Назад' in str(b.get('text', '')) or b.get('payload') == 'menu_close' for r in rows for b in r)
    if len(rows) < 30 and not back and not any(str(b.get('payload', '')).startswith(('max_menu', 'maxcmd_'))
                                               for r in rows for b in r):
        rows.append(MENU_ROW)
    return kb


def _atts(data, extra=()):
    out = list(extra)
    kb = attachment(data.get('reply_markup'))
    if extra and not kb:  # 7.12: под файлом без своих кнопок «☰ Меню» не нужна — только удлиняет чат
        return out
    out.append(with_menu(kb))
    return out


async def _file(files, data, key, tg_file):
    """Файл для отправки: InputFile из files, или file_id (наш из MAX — по ссылке, Telegram — скачать)."""
    f = (files or {}).get(key)
    if f is not None:
        name = getattr(f, 'filename', None) or key
        fo = f.file if hasattr(f, 'file') else f
        raw = fo.read()
        return raw, name
    fid = data.get(key)
    url = store.file_url(fid) if isinstance(fid, str) else None
    if url:
        return await api.download(url), 'file'
    return await tg_file(fid)


ANSWERED = {}  # человек MAX → сколько ответов бот ему отправил (понять, ответил ли бот на сообщение)


def _count(t):
    ANSWERED[t['max_user']] = ANSWERED.get(t['max_user'], 0) + 1


async def send_text(t, vid, data):
    _count(t)
    resp = await api.send(t['max_user'], None, data.get('text', ''), _atts(data), _fmt(data))
    return _tg_message(vid, _mid(resp), data.get('text', ''))


async def send_file(t, vid, data, files, key, tg_file):
    _count(t)
    raw, name = await _file(files, data, key, tg_file)
    kind = 'image' if key == 'photo' else 'file'
    tok = await api.upload(raw, name, kind)
    att = {'type': kind, 'payload': {'token': tok}}
    for attempt in range(5):  # файл MAX обрабатывает не сразу (attachment.not.ready)
        try:
            resp = await api.send(t['max_user'], None, data.get('caption') or '', _atts(data, [att]), _fmt(data))
            return _tg_message(vid, _mid(resp), data.get('caption') or '')
        except api.MaxError as e:
            if 'not.ready' not in str(e) or attempt == 4:
                raise
            await asyncio.sleep(1 + attempt)


async def handle(method, data, files, t, tg_file):
    """method — имя метода Telegram; t — {'max_user', 'chat_id'} получателя в MAX; tg_file(file_id) → (bytes, имя)."""
    vid = data.get('chat_id')
    m = method.lower()
    if m == 'sendmessage':
        return await send_text(t, vid, data)
    if m in ('senddocument', 'sendphoto', 'sendvideo', 'sendaudio', 'sendvoice'):
        key = {'senddocument': 'document', 'sendphoto': 'photo', 'sendvideo': 'video',
               'sendaudio': 'audio', 'sendvoice': 'voice'}[m]
        return await send_file(t, vid, data, files, key, tg_file)
    mid = store.mid_of(data.get('message_id'))
    if m == 'editmessagetext':
        kb = attachment(data.get('reply_markup'))
        await api.edit(mid, data.get('text', ''), [kb] if kb else [], _fmt(data))
        return _tg_message(vid, mid, data.get('text', ''))
    if m == 'editmessagecaption':
        await api.edit(mid, data.get('caption', ''), None, _fmt(data))
        return _tg_message(vid, mid, data.get('caption', ''))
    if m == 'editmessagereplymarkup':
        kb = attachment(data.get('reply_markup'))
        text, keep = await _current(mid)  # 2.12: MAX правит сообщение целиком — без текста оно исчезало («Не нужно»)
        await api.edit(mid, text, keep + ([kb] if kb else []))
        return _tg_message(vid, mid, text or '')
    if m == 'deletemessage':
        if not mid:
            log.warning('MAX: удалить сообщение %s — нет соответствия mid', data.get('message_id'))
        else:
            try:
                await api.delete(mid)
            except Exception as e:
                log.warning('MAX: удаление %s не вышло: %s %s', mid, type(e).__name__, str(e)[:200])
                raise
        return True
    if m in ('pinchatmessage', 'unpinchatmessage'):  # 2.12: MAX: «Method is not available for dialogs» — не пробуем
        return True
    if m == 'sendchataction':
        if t.get('chat_id'):
            await api.action(t['chat_id'])
        return True
    log.info('MAX: метод %s не переводится — пропущен', method)
    return True


async def _current(mid):
    """Текст и файлы сообщения как сейчас в MAX → (текст или None, [вложения без кнопок])."""
    try:
        body = (await api.get_message(mid)).get('body') or {}
    except Exception:
        return None, []
    keep = [{'type': a['type'], 'payload': {'token': a['payload']['token']}} for a in body.get('attachments') or ()
            if a.get('type') in ('image', 'file', 'video', 'audio') and (a.get('payload') or {}).get('token')]
    return body.get('text'), keep


async def answer_callback(data):
    cid = str(data.get('callback_query_id', ''))[len('max:'):]
    await api.answer(cid, data.get('text'))
    return True
