"""Лист «Праздники» (Евгений 2.12): нерабочие будни для срока оплаты в «Платёжном календаре» —
формула H: РАБДЕНЬ(получение; дней; Праздники!$A$2:$A$300). Лист создаёт бот (gid запоминается), его можно дополнить."""
import datetime
import re

from gs.gs import _book
from gs.sheets import ws as sheet_ws, created as sheet_created

SHEET = 'Праздники'
HEAD = ['Нерабочие будни (праздники и переносы) — для срока оплаты', 'Год']
RANGE = 'Праздники!$A$2:$A$300'


def _sheet(create=False):
    book = _book()
    try:
        return sheet_ws(book, SHEET)
    except Exception:
        if not create:
            raise
        w = book.add_worksheet(SHEET, rows=300, cols=2)
        sheet_created(SHEET, w)
        w.update('A1', [HEAD])
        return w


def read():
    out = set()
    for v in _sheet().col_values(1)[1:]:
        m = re.match(r'\s*(\d{1,2})\.(\d{1,2})\.(\d{4})', str(v))
        if m:
            out.add(datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1))))
    return out


def ensure():
    """Создать лист и дописать недостающие даты из встроенного списка. → сколько дописал."""
    from utils.holidays import static_days
    w = _sheet(create=True)
    have = read()
    new = sorted(static_days() - have)
    if new:
        start = len(w.col_values(1)) + 1
        w.update(f'A{start}', [[d.strftime('%d.%m.%Y'), d.year] for d in new], value_input_option='USER_ENTERED')
    return len(new)


def fix_calendar_formulas():
    """Срок H в «Платёжном календаре»: РАБДЕНЬ(G;K) → РАБДЕНЬ(G;K;Праздники). → сколько строк поправил."""
    from gs import pay_calendar as pc
    ws = pc._ws()
    col = ws.get('H1:H400', value_render_option='FORMULA')
    n = 0
    for i, row in enumerate(col, start=1):
        f = str(row[0]) if row else ''
        new = re.sub(r'WORKDAY\((G\d+)\s*[;,]\s*(K\d+)\)', r'WORKDAY(\1;\2;' + RANGE + ')', f)
        if new != f:
            ws.update(f'H{i}', [[new]], value_input_option='USER_ENTERED')
            n += 1
    return n
