"""Лист «Бот: журнал» (Евгений 30.11: «сделай себе сразу логи и обучай всему, что он не смог сделать»).
Бот пишет сюда то, что не получилось: непонятый документ (с началом текста — по нему Claude дописывает правила),
не разобранный чек, заявку с ненайденными полями, ошибки. Claude читает лист и доучивает бота; столбец
«Разобрано» — отметка Claude. Лист — последним (порядок листов не трогаем). Паролей и токенов здесь нет."""
import datetime

from gs.gs import _book
from gs.sheets import main as sheet_main, ws as sheet_ws, created as sheet_created  # 30.11: листы по gid

SHEET = 'Бот: журнал'
HEAD = ['Время (МСК)', 'Что не получилось', 'Подробности', 'Разобрано (Claude)']


def _sheet():
    book = _book()
    try:
        return sheet_ws(book, SHEET)
    except Exception:
        ws = book.add_worksheet(SHEET, rows=2000, cols=len(HEAD))
        sheet_created(SHEET, ws)
        ws.update('A1', [HEAD])
        return ws


def add(what, details=''):
    ws = _sheet()
    row = len(ws.col_values(1)) + 1
    now = (datetime.datetime.utcnow() + datetime.timedelta(hours=3)).strftime('%d.%m.%Y %H:%M')
    ws.update(f'A{row}', [[now, what[:200], (details or '')[:1500], '']])
    return row
