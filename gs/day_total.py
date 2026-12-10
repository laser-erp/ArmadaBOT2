"""Итог дня в «Основной таблице 2023» (Евгений 24.11: «я думаю итоговую за день»).

Ставится при закрытии смены — строкой сразу под последним заказом дня, если итога за этот день ещё нет.
Совместимость со скриптом таблицы «ОТ 2023» (итог месяца 1-го числа):
- в C — дата дня: скрипт требует, чтобы строки месяца с датой шли подряд (иначе «Non-contiguous month»);
- суммы через SUBTOTAL — итог месяца (тоже SUBTOTAL) такие строки сам пропускает, двойного счёта нет;
- D, E, F, Z пустые — строка не считается заказом ни ботом (З/П, «Стоимость км», поиск по Z), ни скриптом (COUNT Z).
"""
import datetime
from gs.sheets import main as sheet_main, ws as sheet_ws, created as sheet_created  # 30.11: листы по gid

LABEL = 'Итог дня'
SUM_COLS = ['I', 'J', 'K', 'L', 'M', 'O', 'P', 'Q', 'R', 'S', 'U', 'V', 'W', 'X', 'Y']
FILL = {'red': 0.9098039, 'green': 0.9411765, 'blue': 0.9803922}   # #e8f0fa — светлее итога месяца (#cfe2f3)


def _col(letter):
    return ord(letter) - ord('A') + 1


def _orders_word(n):
    return 'заказ' if n % 10 == 1 and n % 100 != 11 else ('заказа' if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else 'заказов')


def find_block(rows, day):
    """(первая, последняя строка заказов дня, есть ли уже итог). rows — значения листа (A..), номера с 1."""
    first = last = None
    has_total = False
    for i, r in enumerate(rows, start=1):
        c = r[2].strip() if len(r) > 2 else ''
        if c != day:
            continue
        g = r[6] if len(r) > 6 else ''
        if g.startswith(LABEL):
            has_total = True
        elif len(r) > 3 and r[3].strip() and 'тестовый заказ' not in (r[5] if len(r) > 5 else '').lower():
            # заказ — есть машина в D; «Тестовый заказ» (16.11, ставка 7000) в итог не берём
            first = first or i
            last = i
    return first, last, has_total


def row_values(day, first, last):
    vals = [''] * 26
    vals[2] = day
    n = last - first + 1
    vals[6] = f'{LABEL}: {n} {_orders_word(n)}'
    for c in SUM_COLS:
        vals[_col(c) - 1] = f'=SUBTOTAL(9;{c}{first}:{c}{last})'
    return vals


def add(ws, day=None):
    """Поставить итог дня. → номер строки итога или None (заказов нет / итог уже есть)."""
    day = day or datetime.date.today().strftime('%d.%m.%Y')
    rows = ws.get_all_values()
    first, last, has_total = find_block(rows, day)
    if not first or has_total:
        return None
    row = last + 1
    ws.insert_row(row_values(day, first, last), index=row, value_input_option='USER_ENTERED')
    from gs import row_style  # форматы чисел и высота — как у строки заказа, затем светло-голубой фон
    sid = ws.id
    reqs = row_style.requests(sid, row)
    def cell(c0, c1, fmt, fields):
        return {'repeatCell': {'range': {'sheetId': sid, 'startRowIndex': row - 1, 'endRowIndex': row,
                                         'startColumnIndex': c0, 'endColumnIndex': c1},
                               'cell': {'userEnteredFormat': fmt}, 'fields': fields}}
    reqs.append(cell(2, 26, {'backgroundColor': FILL}, 'userEnteredFormat.backgroundColor'))
    reqs.append(cell(6, 7, {'textFormat': {'bold': True}}, 'userEnteredFormat.textFormat.bold'))  # подпись в G
    ws.spreadsheet.batch_update({'requests': reqs})
    from gs import row_groups  # 24.11: заказы дня — группа «−/+», прошлые дни и месяцы свёрнуты
    from gs.row_fill import safe
    d, m, y = map(int, day.split('.'))
    safe(row_groups.apply, ws, rows, first, last, (y, m))
    return row


def add_today():
    from gs.gs import _book
    return add(sheet_main(_book()))
