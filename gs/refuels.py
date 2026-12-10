"""Журнал заправок и фактический расход «методом полного бака» (Евгений 19.11: «как измерять точно»).

Лист «Заправки» (создаётся сам, в конце таблицы): Дата · Машина · Водитель · Одометр · Литров · Цена · До полного ·
Проехано с прошлой полной, км · Расход по факту, л/100.
При заправке «до полного»: расход = все литры с прошлой полной (включая эту) / км между полными × 100.
Пишем по номеру строки, не append (append на этой таблице вставлял строки в начало листа).
"""
import re

from gs.gs import _book, find_id
from gs.sheets import main as sheet_main, ws as sheet_ws, created as sheet_created  # 30.11: листы по gid

SHEET = 'Заправки'
HEAD = ['Дата', 'Машина', 'Водитель', 'Одометр', 'Литров', 'Цена за литр', 'До полного',
        'Проехано с прошлой полной, км', 'Расход по факту, л/100']


def _digits(car):
    m = re.search(r'\d{3}', car or '')
    return m.group(0) if m else None


def _num(v):
    try:
        return float(str(v).replace('\xa0', '').replace(' ', '').replace(',', '.'))
    except (TypeError, ValueError):
        return 0.0


def _ws():
    book = _book()
    if SHEET not in [w.title for w in book.worksheets()]:
        ws = book.add_worksheet(SHEET, rows=500, cols=9)
        sheet_created(SHEET, ws)
        ws.update('A1:I1', [HEAD])
        return ws
    return sheet_ws(book, SHEET)


def car_of_track(track_id):
    return sheet_main(_book()).cell(find_id(str(track_id)), 4).value


def add_refuel(date, car, driver, odometer, liters, price, full):
    """Записать заправку. → (расход л/100 или None, км с прошлой полной или None)."""
    ws = _ws()
    rows = ws.get_all_values()
    from utils.refuel_dup import duplicate  # 8.12: повтор после обновления бота — не пишем второй раз
    if duplicate(rows, date, car, odometer, liters):
        return None, None
    last = max((i + 1 for i, r in enumerate(rows) if any(c.strip() for c in r)), default=1)
    fact = dist = None
    if full:
        total, prev_odo = liters, None
        for r in reversed(rows[1:]):
            if len(r) < 7 or _digits(r[1]) != _digits(car):
                continue
            if r[6].strip().lower() == 'да':
                prev_odo = _num(r[3])
                break
            total += _num(r[4])
        if prev_odo and odometer > prev_odo:
            dist = int(odometer - prev_odo)
            fact = round(total / dist * 100, 1)
    row = last + 1
    if row > ws.row_count:
        ws.add_rows(100)
    ws.update(f'A{row}:I{row}', [[date, car, driver, odometer, liters, price or '', 'да' if full else 'нет',
                                  dist or '', str(fact).replace('.', ',') if fact else '']], value_input_option='USER_ENTERED')
    return fact, dist


def month_fact(year, month):
    """{цифры номера: расход л/100} по полным заправкам месяца (взвешенно: литры / км)."""
    book = _book()
    if SHEET not in [w.title for w in book.worksheets()]:
        return {}
    acc = {}
    for r in sheet_ws(book, SHEET).get_all_values()[1:]:
        if len(r) < 9 or not r[8].strip():
            continue
        m = re.match(r'^(\d{2})\.(\d{2})\.(\d{4})$', r[0].strip())
        if not m or int(m.group(3)) != year or int(m.group(2)) != month:
            continue
        km, per = _num(r[7]), _num(r[8])
        a = acc.setdefault(_digits(r[1]), [0.0, 0.0])
        a[0] += per * km / 100
        a[1] += km
    return {k: round(v[0] / v[1] * 100, 1) for k, v in acc.items() if v[1]}
