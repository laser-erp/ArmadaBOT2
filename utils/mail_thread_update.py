"""Обновление существующей заявки по переписке: заказчик дописывает/исправляет заявку
в соседнем письме (без вложения) — время подачи, маршрут, контакт на выгрузке."""
import datetime
import logging
import os
import re
import threading

from utils import bank_store


def _letter(meta):
    return {
        'box': meta.get('mail_box') or '',
        'from': meta.get('mail_from') or '',
        'reply_to': meta.get('mail_reply_to') or meta.get('mail_from') or '',
        'subject': meta.get('mail_subject') or '',
        'message_id': meta.get('mail_message_id') or '',
        'body': meta.get('mail_body') or '',
    }


def _zdate(zid):
    m = re.match(r'^(\d{4})(\d{2})(\d{2})-', zid)
    return datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


def _store_fields(fields):
    out = dict(fields or {})
    if isinstance(out.get('date'), datetime.date):
        out['date'] = out['date'].strftime('%d.%m.%Y')
    return out


def _apply(zid, meta, messages, full_override=True):
    from utils import mail_body_fields, zayavka_store
    text = '\n\n'.join(x.get('body') or '' for x in messages if x.get('body'))
    if not text:
        return None
    f = meta.get('fields') or {}
    client = bank_store.client(str(f.get('inn') or ''))
    new_fields = mail_body_fields.enrich(f, text, (client or {}).get('name') or '')
    new_fields = _store_fields(new_fields)
    if not full_override:
        # заявка уже отправлена/назначена — не меняем то, что уже есть; дополняем только пустое
        merged = dict(f)
        for k, v in new_fields.items():
            if v not in ('', None, [], {}) and merged.get(k) in ('', None, [], {}):
                merged[k] = v
    else:
        merged = new_fields
    try:
        from email.utils import parseaddr
        who = parseaddr(meta.get('mail_from') or '')[0].strip()
        if who and not merged.get('contact_name'):
            merged['contact_name'] = who
    except Exception:
        pass
    changes = {k: v for k, v in merged.items() if f.get(k) != v}
    if not changes:
        return {'zid': zid, 'changed': False}
    zayavka_store.save(zid, fields=merged, mail_body=text,
                       mail_thread_ids=[x.get('id') for x in messages if x.get('id')])
    try:
        from utils import armada_sync
        armada_sync.push_request_draft_bg(zid)
    except Exception:
        logging.exception('АРМАДА: черновик после дополнения заявки %s', zid)
    return {'zid': zid, 'changed': True, 'fields': list(changes)}


def apply(letter, messages=None):
    """Письмо из переписки → найти заявку по Message-ID и дополнить. → {'zid', 'changed', ...} или None."""
    from utils import mailbox, zayavka_store
    try:
        messages = messages or mailbox.thread_messages(letter)
    except Exception:
        logging.exception('Почта: переписка для дополнения заявки')
        return None
    ids = {str(x.get('id') or '') for x in messages if x.get('id')}
    if not ids:
        return None
    today = datetime.date.today()
    target = None
    for zid in sorted(os.listdir(zayavka_store.BASE), reverse=True):
        d = _zdate(zid)
        if d and (today - d).days > 14:
            continue
        try:
            meta = zayavka_store.load(zid)
        except Exception:
            continue
        if not meta or meta.get('cancelled'):
            continue
        mids = {str(meta.get('mail_message_id') or '')} | {str(x) for x in (meta.get('mail_thread_ids') or [])}
        if mids & ids:
            target = (zid, meta)
            break
    if not target:
        return None
    zid, meta = target
    full = not (meta.get('rider_name') or meta.get('sent_at') or meta.get('track_id'))
    return _apply(zid, meta, messages, full)


def recheck_recent(days=1):
    """При старте: перечитать переписку свежих заявок (могли прийти дополнения после первого разбора)."""
    from utils import mailbox, zayavka_store
    today = datetime.date.today()
    for zid in sorted(os.listdir(zayavka_store.BASE), reverse=True):
        d = _zdate(zid)
        if d and (today - d).days > days:
            continue
        meta = zayavka_store.load(zid)
        if not meta or meta.get('cancelled'):
            continue
        try:
            msgs = mailbox.thread_messages(_letter(meta))
            if len(msgs) > 1:
                full = not (meta.get('rider_name') or meta.get('sent_at') or meta.get('track_id'))
                _apply(zid, meta, msgs, full)
        except Exception:
            logging.exception('АРМАДА: перечитка переписки заявки %s', zid)


def recheck_recent_bg(days=1):
    def run():
        try:
            recheck_recent(days)
        except Exception:
            logging.exception('АРМАДА: перечитка переписки')
    threading.Thread(target=run, daemon=True).start()


def backfill_recent_bg(days=1):
    recheck_recent_bg(days)
