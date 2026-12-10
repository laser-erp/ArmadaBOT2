"""Несколько заказов одного заказчика — одним письмом (Евгений 1.12: «если два заказа от одного заказчика и оба не
отправлены — нужен один бланк»). Не отправлены = в «Платёжном календаре» пусто в «Отправка документов» (F), не наличные.
Номер заказа рейса — по столбцу L календаря (строка основной таблицы) → столбец Z основной таблицы."""
from utils.cash_word import is_cash  # 3.12: «безналичный» — не наличные


def siblings(tid, customer):
    """Другие заказы этого заказчика с неотправленными оригиналами → ['18', …] (без tid)."""
    from gs import pay_calendar
    from gs.customers import same
    from gs.gs import _book
    from gs.sheets import main as sheet_main
    rows = pay_calendar._ws().get_all_values()
    mains = []
    for r in rows[pay_calendar.FIRST - 1:]:
        r = r + [''] * 13
        if r[2].strip() and r[3].strip() and not r[5].strip() and not is_cash(r[4]) and same(r[2], customer) \
                and str(r[11]).strip().isdigit():
            mains.append(int(r[11]))
    if not mains:
        return []
    z = sheet_main(_book()).col_values(26)  # Z — номер заказа
    out = [str(z[m - 1]).strip() for m in mains if m - 1 < len(z) and str(z[m - 1]).strip().isdigit()]
    return [t for t in dict.fromkeys(out) if t != str(tid)]


def mark(tids, track):
    """Отправка (сегодня) и трек — в строку календаря каждого заказа письма. → [строки]."""
    import datetime
    from gs import pay_calendar
    rows = pay_calendar._ws().get_all_values()
    done = []
    from utils import bank_docs, bank_store
    for t in tids:
        main_row, _ = pay_calendar._main_row(t)
        row = pay_calendar.row_of_trip(rows, main_row)
        doc = bank_store.load('docs').get(bank_docs.key_for(track_id=t), {})
        if not row and doc.get('bill_no'):  # 7.12: строка общего счёта («Счёт №82») без номера основной строки
            import re
            row = next((i + 1 for i, r in enumerate(rows) if i >= pay_calendar.FIRST - 1 and re.match(
                r'\s*Сч[её]т\s*№\s*' + str(doc['bill_no']) + r'\b', str((list(r) + [''] * 5)[4]))), None)
        if row:
            pay_calendar.put(row, 'sent', datetime.date.today().isoformat())
            if track:
                pay_calendar.put(row, 'track', track)
            done.append(row)
        if doc:  # 7.12: и в записях бота — иначе сводка считает документы неотправленными
            bank_store.save_doc(bank_docs.key_for(track_id=t), docs_sent=datetime.date.today().isoformat(),
                                **({'track': track} if track else {}))
    return done
