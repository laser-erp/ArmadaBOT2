"""Что пришло, пока бот обновлялся (Евгений 7.12: «если бот обновляется, а ему что-то отправляют — пускай так и пишет:
обновляюсь, повторите попытку позже»). Раньше такие сообщения и нажатия молча пропускались (одометр 284727 на погрузке
пропал). Теперь после перезапуска каждому — что именно не принято и просьба повторить. Выполнять старые нажатия
по-прежнему не будем: шаг мог уже смениться."""

import time

FRESH = 600  # с — только то, что пришло за время перезапуска (старое MAX может отдать повторно)
NOTE = '⏳ Бот обновлялся и не принял {what}. Повторите, пожалуйста.'


def group(items):
    """items: [(кто, текст сообщения или '' для нажатия)] → {кто: текст ответа}."""
    by = {}
    for who, text in items:
        if who:
            by.setdefault(who, []).append(text)
    out = {}
    for who, texts in by.items():
        said = [t for t in texts if t]
        what = ', '.join(f'«{t[:40]}»' for t in said[:3]) if said else 'нажатие кнопки'
        if said and len(said) < len(texts):
            what += ' и нажатие кнопки'
        out[who] = NOTE.format(what=what)
    return out


def _fresh(ts, now=None):
    return bool(ts) and (now or time.time()) - ts <= FRESH


def from_tg(updates, now=None):
    out = []
    for u in updates:
        if u.message and not _fresh(u.message.date.timestamp(), now):
            continue
        if u.message and u.message.from_user:
            out.append((u.message.from_user.id, u.message.text or u.message.caption or '(файл)'))
        elif u.callback_query:
            out.append((u.callback_query.from_user.id, ''))
    return out


def from_max(updates, now=None):
    out = []
    for u in updates:
        if not _fresh((u.get('timestamp') or 0) / 1000, now):
            continue
        t = u.get('update_type')
        if t == 'message_created':
            m = u.get('message') or {}
            body = m.get('body') or {}
            out.append(((m.get('sender') or {}).get('user_id'), body.get('text') or ('(файл)' if body.get('attachments') else '')))
        elif t == 'message_callback':
            out.append((((u.get('callback') or {}).get('user') or {}).get('user_id'), ''))
    return out
