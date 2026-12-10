"""Проверка оплат одним чтением таблицы (18.11): столбец I (З/П водителя) по номеру заказа из столбца Z."""
from gs.gs import _book
from gs.sheets import main as sheet_main, ws as sheet_ws, created as sheet_created  # 30.11: листы по gid


def _price(value):
    if not value:
        return None
    digits = ''.join(ch for ch in str(value).split(',')[0] if ch.isdigit())
    return int(digits) if digits else None


def prices_by_order():
    """{номер заказа: сумма из столбца I} — одним запросом к первому листу."""
    col_i, col_z = sheet_main(_book()).batch_get(['I:I', 'Z:Z'])
    out = {}
    for row, z in enumerate(col_z):
        if not z or not str(z[0]).strip():
            continue
        i = col_i[row][0] if row < len(col_i) and col_i[row] else None
        out[str(z[0]).strip()] = _price(i)
    return out
