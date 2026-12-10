"""Запись ставки (O/P/Q) и цены литра (N) в строку заказа (вынесено из gs/gs.py 24.11).

24.11: раньше писалось ТЕКСТОМ («6000») — прибыль считалась, но SUBTOTAL (итог дня, итог месяца скрипта)
текст пропускает. Теперь — числом; не похоже на число — как есть.
"""
import re

from gs.gs import _book, find_id
from gs.sheets import main as sheet_main, ws as sheet_ws, created as sheet_created  # 30.11: листы по gid


def number(value):
    """«6 000», «6000,50», «62.5», «7 000 руб.», «₽ 1500» → число; иначе исходная строка."""
    text = str(value).replace("'", '').strip()
    core = re.sub(r'(?i)руб\.?|р\.|₽|[\s\u00a0]', '', text).replace(',', '.')
    if not re.fullmatch(r'-?\d+(\.\d+)?', core):
        return text
    f = float(core)
    return int(f) if f.is_integer() else f


def write_number(track_id, column, value):
    """«📝 Изменить заказ» → НДС / без НДС / наличные: тоже числом."""
    ws = sheet_main(_book())
    ws.update(f'{column}{find_id(str(track_id))}', [[number(value)]])


def write_oil_price(oil_price, id):
    sh = _book()
    worksheet = sheet_main(sh)
    row = find_id(id)
    worksheet.update(f'N{row}', [[number(oil_price)]])


def write_admin(id, args):
    row = find_id(id)

    sh = _book()
    worksheet = sheet_main(sh)

    from utils.org_short import short  # 1.12: «ООО», не полностью
    worksheet.update(f'F{row}', short(args['customer']))
    money = [[number(args['money'])]]
    if args['type'] == 'nds':
        worksheet.update(f'O{row}', money)
    elif args['type'] == 'nnds':
        worksheet.update(f'P{row}', money)
    elif args['type'] == 'money':
        worksheet.update(f'Q{row}', money)


ZV_COLUMN = {'с НДС': 'O', 'без НДС': 'P', 'наличные': 'Q'}


def write_from_zayavka(track_id, customer, price, nds):
    """24.11: заказ по заявке — заказчик (F) и ставка (O/P/Q) сразу из заявки. НДС не понятен — ставку не пишем."""
    ws = sheet_main(_book())
    row = find_id(str(track_id))
    if customer:
        from utils.org_short import short
        ws.update(f'F{row}', [[short(customer)]])
    if price and ZV_COLUMN.get(nds):
        ws.update(f'{ZV_COLUMN[nds]}{row}', [[number(price)]])
