"""Расход на машину → лист «Расходы <цифры номера>» (Евгений 19.11: кнопка «Расход на машину»).

Формат строки как в листе: Дата · Гос номер · Поставщик · Наименование · Артикул · Кол-во · Ед. · Цена · Стоимость.
Перед первой записью месяца — заголовок «НОЯБРЬ 2026» (через пустую строку), как в листе.
Пишем по номеру строки (update), а не append: append на этом листе вставлял строки в начало (19.11).
"""
import datetime
import re

from gs.gs import _book
from gs.sheets import main as sheet_main, ws as sheet_ws, created as sheet_created  # 30.11: листы по gid

MONTHS = ['ЯНВАРЬ', 'ФЕВРАЛЬ', 'МАРТ', 'АПРЕЛЬ', 'МАЙ', 'ИЮНЬ', 'ИЮЛЬ', 'АВГУСТ', 'СЕНТЯБРЬ', 'ОКТЯБРЬ', 'НОЯБРЬ', 'ДЕКАБРЬ']
HEADER = re.compile(r'^(%s) \d{4}$' % '|'.join(MONTHS))


def pretty_number(car):
    """М277НО198 → М 277 НО 198 (как в листах расходов)."""
    m = re.match(r'^\s*([^\d\s])\s*(\d{3})\s*([^\d\s]{2})\s*(\d{2,3})\s*$', car or '')
    return ' '.join(m.groups()) if m else (car or '')


def sheet_for(car):
    digits = re.search(r'\d{3}', car or '')
    titles = [w.title for w in _book().worksheets()]
    name = f'Расходы {digits.group(0)}' if digits else None
    return name if name in titles else 'Расходы'


def add_expense(car, name, amount, supplier, today=None):
    """→ (лист, строка)."""
    today = today or datetime.date.today()
    title = sheet_for(car)
    ws = sheet_ws(_book(), title)
    rows = ws.get_all_values()
    last = max((i + 1 for i, r in enumerate(rows) if any(c.strip() for c in r)), default=0)
    # 2.12: в «Расходы 535» таблица начинается со столбца B (в «Расходы 277» — с A) — берём столбец «Дата» из шапки
    off = next((r.index(c) for r in rows for c in r if c.strip().lower().startswith('дата') and r.index(c) < 5), 0)
    col = lambda n: chr(ord('A') + off + n)  # noqa: E731
    header = f'{MONTHS[today.month - 1]} {today.year}'
    last_header = next((r[off].strip() for r in reversed(rows) if len(r) > off and HEADER.match(r[off].strip())), None)
    data = []
    row = last + 1
    if last_header != header:
        row = last + 2
        data.append({'range': f'{col(0)}{row}', 'values': [[header]]})
        row += 1
    if off:  # шапка Валдая: Дата · № Сч · Поставщик · Наименование · Артикул · Кол-во · Ед. · Цена · Стоимость
        vals = [today.strftime('%d.%m.%Y'), '', supplier, name, '', '1', 'шт', amount, amount]
    else:
        vals = [today.strftime('%d.%m.%Y'), pretty_number(car), supplier, name, '', '1', 'шт', amount, amount]
    data.append({'range': f'{col(0)}{row}:{col(8)}{row}', 'values': [vals]})
    if row > ws.row_count:
        ws.add_rows(row - ws.row_count + 20)
    ws.batch_update(data, value_input_option='USER_ENTERED')
    return title, row
