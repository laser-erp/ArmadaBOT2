"""Связка счетов бота с листом «Платёжный календарь» (gs/pay_calendar.py). Пишем в фоне — бот таблицу не ждёт.
В записи документа (files/bank/docs.json): cal_row — строка в календаре, docs_sent / docs_got — даты (ISO), track."""
import logging
import threading

from utils import bank_store


def verified_row(key, rec):
    """Строка календаря счёта: по номеру счёта/заказа; cal_row в записи — поправить, если съехал."""
    from gs import pay_calendar
    from gs.gs import _book
    from gs.sheets import main as sheet_main
    from utils import sent_sync
    rows = pay_calendar._ws().get_all_values()
    row = sent_sync.row_of(rec, *sent_sync.index(rows, sheet_main(_book()).col_values(26)))
    if row and row != rec.get('cal_row'):
        logging.warning('Платёжный календарь: строка счёта №%s была %s, стала %s', rec.get('bill_no'), rec.get('cal_row'), row)
        bank_store.save_doc(key, cal_row=row)
    return row


def _sync(key, what=None, value=None):
    from gs import pay_calendar
    rec = bank_store.load('docs').get(key, {})
    if not rec.get('bill'):
        return
    if what and rec.get('cal_row'):  # одна ячейка — в проверенную строку (cal_row мог устареть при сдвиге строк)
        row = verified_row(key, rec)
        if not row:
            logging.warning('Платёжный календарь: строку счёта №%s не нашёл — %s не записал (чтобы не попасть в чужую)',
                            rec.get('bill_no'), what)
            return
        pay_calendar.put(row, what, value)
        return
    if not rec.get('load_date'):
        try:
            from utils.bank_docs import gather
            rec = bank_store.save_doc(key, load_date=gather(key).get('load_date', ''))
        except Exception:
            pass
    bank_store.save_doc(key, cal_row=pay_calendar.add(rec))  # строки ещё нет — вся строка (с этой датой)


def _armada(key, what=None, value=None):
    """Оплата/документы → платёжный календарь АРМАДЫ; отдельно от Google-листа и в фоне."""
    try:
        from utils import armada_paycal
        armada_paycal.push(key, what, value)
    except Exception:
        logging.exception('АРМАДА: платёжный календарь, счёт %s (%s)', key, what)


def push(key, what=None, value=None, wait=False):
    """Строка по счёту (создать/обновить) или одна ячейка: what = 'sent' | 'got' | 'paid' | 'track'."""
    _armada(key, what, value)
    def job():
        try:
            _sync(key, what, value)
        except Exception:
            logging.exception('Платёжный календарь: не записали %s %s', key, what)
    if wait:
        return job()
    threading.Thread(target=job, daemon=True).start()


def mark(key, what, value):
    """Запомнить у себя и отправить в календарь."""
    field = {'sent': 'docs_sent', 'got': 'docs_got', 'track': 'track', 'post': 'post_cost'}[what]
    bank_store.save_doc(key, **{field: value})
    push(key, what, value)


def merge_trips(track_ids):
    """В фоне: строки календаря рейсов, вошедших в общий счёт, очистить (их сумма — в строке счёта)."""
    def job():
        try:
            from gs import pay_calendar
            for t in track_ids:
                pay_calendar.clear_trip(t)
        except Exception:
            logging.exception('Платёжный календарь: общий счёт, рейсы %s', track_ids)
    threading.Thread(target=job, daemon=True).start()
