"""Новая строка заказа: запас строк в листе и формулы из строки выше (18.11).

Раньше это делал макрос Apps Script (config.GS_macros) — он сломан (отвечает страницей входа Google),
поэтому строки бота шли без формул, а лист кончился (918 строк, все заняты).
"""
import logging
import re

# Столбцы, которые пишет бот сам — формулы в них не копируем
BOT_COLS = {3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 14, 15, 16, 17, 26, 27}  # C–H, I (З/П), J–L, N–Q, Z, AA
DATE = re.compile(r'^\d{2}\.\d{2}\.\d{4}$')


def ensure_rows(ws, row, spare=20):
    """Если строки row нет в листе — добавить запас пустых строк внизу."""
    if row > ws.row_count:
        ws.add_rows(row - ws.row_count + spare)


def _cell(sheet_id, row, col):
    return {'sheetId': sheet_id, 'startRowIndex': row - 1, 'endRowIndex': row,
            'startColumnIndex': col - 1, 'endColumnIndex': col}


def copy_formulas(ws, row, look_back=60):
    """Скопировать формулы (кроме столбцов бота) из ближайшей строки заказа выше, где они есть."""
    start = max(3, row - look_back)
    data = ws.get(f'A{start}:AG{row - 1}', value_render_option='FORMULA')
    for i in range(len(data) - 1, -1, -1):
        cells = data[i]
        date = str(cells[2]).strip() if len(cells) > 2 else ''
        formulas = [c for c, v in enumerate(cells, start=1)
                    if c not in BOT_COLS and isinstance(v, str) and v.startswith('=')]
        if DATE.match(date) and formulas:
            src = start + i
            reqs = [{'copyPaste': {'source': _cell(ws.id, src, c), 'destination': _cell(ws.id, row, c),
                                   'pasteType': 'PASTE_FORMULA'}} for c in formulas]
            ws.spreadsheet.batch_update({'requests': reqs})
            return len(reqs)
    logging.warning('Формулы: не нашёл строку-образец выше строки %s', row)
    return 0
