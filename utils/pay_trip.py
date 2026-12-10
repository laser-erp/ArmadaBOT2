"""Рейс → «Платёжный календарь» при закрытии заказа (Евгений 1.12: «исправь оба» — строки появлялись только
при счёте из бота, условие оплаты — «без срока» вместо заявки). Счёт потом допишет ту же строку (по столбцу L)."""
import logging
import threading


def rec_for(track_id):
    """Запись для календаря из основной таблицы и заявки (условие и дни на оплату — из заявки)."""
    from gs.gs import find_id, _book
    from gs.sheets import main as sheet_main
    from utils import act_text, zayavka_queue as zq
    row = find_id(str(track_id))
    r = sheet_main(_book()).row_values(row) + [''] * 26
    # 1.12: сумма — из того столбца, где она есть: O с НДС, P без НДС, Q наличные/карта («Ракета» — в Q, было 0)
    amount = (next((x for x in (r[14], r[15], r[16]) if str(x).strip()), '') or '0')
    amount = amount.replace('\xa0', '').replace(' ', '').replace('₽', '').replace(',', '.')
    rec = {'track_id': str(track_id), 'load_date': r[2], 'name': r[5], 'amount': float(amount or 0)}
    _, meta = zq.for_track(track_id)
    text = (meta or {}).get('text', '')
    hint = act_text.term_hint(text)
    rec['cond'] = hint or 'Условие оплаты — уточнить'
    rec['days'] = act_text.term_days(hint) if hint else None
    return rec


def refresh(track_id):
    """В фоне: строка календаря рейса — заново из таблицы и заявки (заявку привязали после закрытия заказа)."""
    def job():
        try:
            from utils import bank_store
            if any(str(d.get('track_id')) == str(track_id) and d.get('cal_row')
                   for d in bank_store.load('docs').values()):
                return  # счёт выставлен — строку ведёт он (там «Счёт №…»)
            from gs import pay_calendar
            pay_calendar.add(rec_for(track_id))  # add найдёт строку рейса по столбцу L или займёт пустую
        except Exception:
            logging.exception('Платёжный календарь: обновить рейс %s', track_id)
    threading.Thread(target=job, daemon=True).start()


def on_close(track_id):
    """В фоне: заказ закрыт — строка в календаре (если по этому рейсу ещё нет счёта из бота)."""
    def job():
        try:  # 1.12: контакты загрузки/выгрузки — в лист «Контакты», маршрут без выгрузки — дописать
            import datetime
            from gs.contacts import save
            from utils.order_info import sync_route
            sync_route(track_id)
            save(track_id, f'{datetime.date.today():%d.%m.%Y}')
        except Exception:
            logging.exception('Контакты/маршрут: заказ %s', track_id)
        try:
            from utils import bank_store
            if any(str(d.get('track_id')) == str(track_id) and d.get('cal_row')
                   for d in bank_store.load('docs').values()):
                return  # счёт уже выставлен — строку ведёт он
            from gs import pay_calendar
            pay_calendar.add(rec_for(track_id))
        except Exception:
            logging.exception('Платёжный календарь: рейс %s при закрытии', track_id)
    threading.Thread(target=job, daemon=True).start()
