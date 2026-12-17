"""Единая отметка «счёт и акт по ЭДО» (16.12, аудит: два независимых ЭДО — кнопка в карточке `oed_` и
«📨 Отправил по ЭДО» `bke_` не были связаны; 17.12 — сначала выбор даты отправки).
Ставит всё сразу: order_marks['edo'] (+ канал заказчика), календарь F=G=дата, M='ЭДО (не почта)' (если нет
почтового трека), пометка в O; docs.docs_sent/docs_got. Идемпотентно, работает и по номеру заказа, и по ключу счёта."""
import datetime
import logging
import re

from utils import bank_store


def _doc_key(doc_key=None, tid=None):
    """Ключ счёта/акта в docs: явный или по заказу (через заявку/группу)."""
    from utils import doc_key as dk
    if doc_key:
        return dk.find(str(doc_key))
    if tid:
        try:
            from utils import zayavka_queue as zq
            zid, _ = zq.for_track(tid)
            if zid:
                return dk.find(zid)
        except Exception:
            pass
        return f't{tid}'
    return ''


def _calendar_row(tid, doc_key, rec):
    """Строка «Платёжного календаря»: по счёту (verified_row) или по заказу (столбец L)."""
    from gs import pay_calendar
    from utils import pay_cal
    row = 0
    try:
        if doc_key and (rec.get('bill') or rec.get('act')):
            row = pay_cal.verified_row(doc_key, rec)
    except Exception:
        logging.exception('ЭДО: строка по счёту %s', doc_key)
    if not row and tid:
        try:
            main_row, _ = pay_calendar._main_row(tid)
            rows = pay_calendar._ws().get_all_values()
            row = pay_calendar.row_of_trip(rows, main_row) or 0
        except Exception:
            logging.exception('ЭДО: строка по заказу %s', tid)
    return int(row or 0)


def mark(tid=None, doc_key=None, when=None):
    """Поставить отметку «счёт и акт по ЭДО». → {key, tid, date, row}."""
    when = when or datetime.date.today()
    iso, dmy = when.isoformat(), f'{when:%d.%m.%Y}'
    tid = str(tid) if tid not in (None, '') else ''
    # 1) сначала найти счёт/заказ: tid может прийти только из docs (когда нажали «Отправил по ЭДО» по ключу счёта)
    key = _doc_key(doc_key, tid)
    docs = bank_store.load('docs') or {}
    rec = docs.get(key) or {}
    if not tid and rec.get('track_id'):
        tid = str(rec['track_id'])
    # 2) отметка в карточке заказа + привычный канал заказчика
    if tid:
        from utils import order_marks
        order_marks.set_(tid, 'edo', iso)
        try:
            from handlers.admin.order_card import client_key
            from utils import channels
            channels.set_(client_key(tid), 'edo')
        except Exception:
            logging.exception('ЭДО: канал заказчика (заказ %s)', tid)
    # 3) docs
    if key and (rec.get('bill') or rec.get('act') or rec.get('track_id')):
        bank_store.save_doc(key, docs_sent=iso, docs_got=iso)
    # 4) календарь
    row = _calendar_row(tid, key, rec)
    if row:
        try:
            from gs import pay_calendar
            pay_calendar.put(row, 'sent', dmy)
            pay_calendar.put(row, 'got', dmy)
            try:
                cur = pay_calendar._ws().get(f'M{row}')[0][0]
                if not re.fullmatch(r'\d{14}', re.sub(r'\D', '', str(cur or ''))):
                    pay_calendar.put(row, 'track', 'ЭДО (не почта)')
            except Exception:
                logging.exception('ЭДО: трек-номер строки %s', row)
            pay_calendar.add_scans_row(row, f'{dmy} счёт и акт по ЭДО')
        except Exception:
            logging.exception('ЭДО: пометки в календаре (строка %s)', row)
    return {'key': key, 'tid': tid, 'date': dmy, 'row': row, 'iso': iso}
