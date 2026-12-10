"""Событие MAX → обновление в виде Telegram (dict для aiogram types.Update). Только личные диалоги с ботом."""
import re
import time

from maxbot import store

UPD = 10 ** 12  # номера обновлений MAX — выше любых номеров Telegram (по ним видно, откуда пришло)
_n = [0]


def _next():
    _n[0] += 1
    return UPD + _n[0]


def _user(u, vid):
    return {'id': vid, 'is_bot': bool(u.get('is_bot')), 'first_name': u.get('first_name') or u.get('name') or '',
            'last_name': u.get('last_name') or '', 'username': u.get('username') or ''}


def _chat(vid, u):
    return {'id': vid, 'type': 'private', 'first_name': u.get('first_name') or '', 'username': u.get('username') or ''}


def _phone(vcf):
    m = re.search(r'TEL[^:\n]*:([+\d][\d\s()-]{5,})', vcf or '')
    return re.sub(r'[^\d+]', '', m.group(1)) if m else ''


def _attachments(msg, atts, vid):
    """Вложения MAX → поля Telegram: photo, document, contact, location."""
    for a in atts or ():
        t, p = a.get('type'), a.get('payload') or {}
        if t == 'image' and p.get('url'):
            fid = store.file_id(p['url'], 'photo.jpg')
            msg['photo'] = [{'file_id': fid, 'file_unique_id': fid, 'width': 1280, 'height': 1280}]
        elif t in ('file', 'video', 'audio') and p.get('url'):
            name = a.get('filename') or {'video': 'video.mp4', 'audio': 'audio.mp3'}.get(t, 'file')
            fid = store.file_id(p['url'], name)
            msg['document'] = {'file_id': fid, 'file_unique_id': fid, 'file_name': name, 'file_size': a.get('size') or 0}
        elif t == 'contact':
            info = p.get('max_info') or {}
            msg['contact'] = {'phone_number': _phone(p.get('vcf_info')), 'first_name': info.get('first_name') or '',
                              'user_id': vid if info.get('user_id') else None}
        elif t == 'location':
            msg['location'] = {'latitude': a.get('latitude') or p.get('latitude'),
                               'longitude': a.get('longitude') or p.get('longitude')}


def message(m, vid, text=None):
    """Сообщение MAX → message Telegram."""
    u = m.get('sender') or {}
    body = m.get('body') or {}
    msg = {'message_id': store.mid_num(body.get('mid', '')), 'from': _user(u, vid), 'chat': _chat(vid, u),
           'date': int((m.get('timestamp') or time.time() * 1000) / 1000)}
    _attachments(msg, body.get('attachments'), vid)
    txt = body.get('text') if text is None else text
    if txt:
        msg['caption' if ('photo' in msg or 'document' in msg) else 'text'] = txt
    return msg


def convert(upd):
    """→ (dict обновления Telegram или None, номер человека в боте или None, chat_id MAX)."""
    kind = upd.get('update_type')
    if kind == 'message_created':
        m = upd.get('message') or {}
        rec = m.get('recipient') or {}
        if rec.get('chat_type') not in (None, 'dialog'):
            return None, None, None
        u = m.get('sender') or {}
        vid = store.seen(u.get('user_id'), rec.get('chat_id'), u.get('first_name', ''))
        return {'update_id': _next(), 'message': message(m, vid)}, vid, rec.get('chat_id')
    if kind == 'message_callback':
        cb = upd.get('callback') or {}
        u = cb.get('user') or {}
        m = upd.get('message') or {}
        chat_id = (m.get('recipient') or {}).get('chat_id')
        vid = store.seen(u.get('user_id'), chat_id, u.get('first_name', ''))
        orig = message(m, vid) if m else None
        if orig:
            orig['from'] = {'id': 0, 'is_bot': True, 'first_name': 'bot'}
        q = {'id': 'max:' + cb.get('callback_id', ''), 'from': _user(u, vid), 'chat_instance': str(vid),
             'data': cb.get('payload') or ''}
        if orig:
            q['message'] = orig
        return {'update_id': _next(), 'callback_query': q}, vid, chat_id
    if kind == 'bot_started':
        u = upd.get('user') or {}
        vid = store.seen(u.get('user_id'), upd.get('chat_id'), u.get('first_name', ''))
        start = '/start' + (' ' + upd['payload'] if upd.get('payload') else '')
        msg = {'message_id': 0, 'from': _user(u, vid), 'chat': _chat(vid, u), 'date': int(time.time()), 'text': start}
        return {'update_id': _next(), 'message': msg}, vid, upd.get('chat_id')
    return None, None, None
