"""Заправка: литры — в лист «ЕТО», столбец K «Заправлено литров», строка сегодняшнего ЕТО этой машины."""
import datetime
import config
from gs.gs import _book, find_id
from gs.sheets import main as sheet_main, ws as sheet_ws, created as sheet_created  # 30.11: листы по gid


def _num(value):
    try:
        return float(str(value).replace(',', '.').replace(' ', '').replace('\xa0', ''))
    except (TypeError, ValueError):
        return 0.0


def this_shift(date_text, now=None):
    """ЕТО этой смены: сегодня или вчера — смена может перейти через полночь (Евгений 2.12: открыл 01.12, закрыл 02.12
    — бот не спросил остаток топлива: искал ЕТО только за сегодня)."""
    now = now or datetime.datetime.now()
    try:
        d = datetime.datetime.strptime((date_text or '').strip(), '%d.%m.%Y').date()
    except ValueError:
        return False
    return 0 <= (now.date() - d).days <= 1


def add_refuel_liters(track_id, liters):
    """Прибавляет литры к «Заправлено литров» в сегодняшнем ЕТО машины заказа. Возвращает (ok, госномер)."""
    sh = _book()
    orders = sheet_main(sh)
    try:  # 24.11: было orders.find — ВЕРХНЕЕ совпадение в Z, а там итоги месяцев («11») → «не нашёл ЕТО»
        row_order = find_id(track_id)
    except IndexError:
        return False, None
    car = orders.cell(row_order, 4).value
    eto = sheet_ws(sh, "ЕТО")
    cells = eto.findall(car, in_column=3)
    if not cells:
        return False, car
    row = cells[-1].row
    if not this_shift(eto.cell(row, 2).value):
        return False, car
    from utils.refuel_dup import repeat  # 8.12
    if repeat(row, liters):  # 8.12: те же литры в ту же строку ЕТО в течение получаса — повтор (после обновления бота)
        return True, car
    total = _num(eto.cell(row, 11).value) + liters
    eto.update(f'K{row}', round(total, 2))
    return True, car
