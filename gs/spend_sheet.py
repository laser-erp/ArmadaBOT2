"""Лист «Расчётный счёт» — списания по выписке Точки (Евгений 30.11: учёт расходов по р/с, с 1.11).
Дата · Получатель · ИНН · Сумма, ₽ · Назначение · Статья · Машина · Код операции. Лист — последним (порядок листов не
трогаем). Расходы на машину (запчасти, ремонт) дописываются ещё и в «Расходы <номер>» (gs/expenses.add_expense)."""
from gs.gs import _book
from gs.sheets import main as sheet_main, ws as sheet_ws, created as sheet_created  # 30.11: листы по gid

SHEET = 'Расчётный счёт'
HEAD = ['Дата', 'Получатель', 'ИНН', 'Сумма, ₽', 'Назначение', 'Статья', 'Машина', 'Код операции']
CAR_HEAD = ['Дата ', 'Гос Номер', 'Поставщик', 'Наименование', 'Артикул', 'Кол-во', 'Ед. изм', 'Цена', 'Стоимость ']


def _sheet():
    book = _book()
    try:
        return sheet_ws(book, SHEET)
    except Exception:
        ws = book.add_worksheet(SHEET, rows=1000, cols=len(HEAD))
        sheet_created(SHEET, ws)
        ws.update('A1', [HEAD])
        return ws


def _ru(iso):
    s = str(iso or '')[:10]
    return f'{s[8:10]}.{s[5:7]}.{s[:4]}' if len(s) == 10 and s[4] == '-' else s


def add_many(rows):
    """rows: [{date, name, inn, amount, purpose, cat, car, id}] → номера строк (по порядку)."""
    if not rows:
        return []
    ws = _sheet()
    start = len(ws.col_values(1)) + 1
    values = [[_ru(r['date']), r['name'], r.get('inn', ''), float(r['amount']), r.get('purpose', '')[:300],
               r.get('cat') or '?', r.get('car', ''), r['id']] for r in rows]
    if start + len(values) > ws.row_count:
        ws.add_rows(len(values) + 50)
    ws.update(f'A{start}', values, value_input_option='USER_ENTERED')
    return list(range(start, start + len(values)))


def set_cat(row, cat, car=''):
    _sheet().update(f'F{row}:G{row}', [[cat, car]])


def car_sheet(car):
    """«Расходы <3 цифры номера>»; нет такого листа (У804РР198) — создать последним, с той же шапкой."""
    import re
    digits = re.search(r'\d{3}', car or '')
    if not digits:
        return
    title = f'Расходы {digits.group(0)}'
    book = _book()
    if title not in [w.title for w in book.worksheets()]:
        ws = book.add_worksheet(title, rows=300, cols=len(CAR_HEAD))
        sheet_created(title, ws)
        ws.update('A4', [[title], CAR_HEAD])
