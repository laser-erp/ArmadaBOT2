import gspread
import config
import requests
import datetime
from gspread_formatting import *
from gs.sheets import main as sheet_main, ws as sheet_ws, created as sheet_created  # 30.11: листы по gid

# gc = gspread.service_account(filename=config.token)

_sh = None


def _book():
    """Таблица открывается один раз (18.11: каждое открытие — лишнее чтение, бот упирался в лимит Google 429)."""
    global _sh
    if _sh is None:
        _sh = gc.open_by_url(config.GS_table)
    return _sh
gc = gspread.service_account(filename=config.token)


def next_available_row(sheet, cols_to_sample=3):
    # looks for empty row based on values appearing in 1st N columns
    cols = sheet.range(1, 1, sheet.row_count, cols_to_sample)
    return max([cell.row for cell in cols if cell.value]) + 1


# # Учёт поездок
# sh = gc.open_by_url('https://docs.google.com/spreadsheets/d/1VtXETKRAiltSzin6nRKZLVw-hboe5VYL9chxV7B-p6Y/edit#gid=0')
# # Выводим значение ячейки A1
# worksheet = sheet_main(sh)

def write_google(args):
    sh = _book()
    worksheet = sheet_main(sh)
    print(worksheet.title)
    last_row = next_available_row(worksheet)
    from gs.formulas import ensure_rows
    ensure_rows(worksheet, last_row)  # 18.11: лист кончался — макрос, добавлявший строки, сломан
    args['time'] = args['time'].replace("'", '')
    worksheet.update(f'C{last_row}', args['time'], value_input_option='USER_ENTERED')
    worksheet.update(f'D{last_row}', args['car_number'])
    worksheet.update(f'E{last_row}', args['rider'])
    # worksheet.update(f'F{last_row}', args['customer'])
    worksheet.update(f'G{last_row}', args['track'])
    # worksheet.update(f'I{last_row}', args['mileage'])
    worksheet.update(f'Z{last_row}', args['id'])
    worksheet.update(f'J{last_row}', args['zero_mileage'])
    worksheet.update(f'H{last_row}', args['count'])
    # 19.11: формулы расчётов + одометр на погрузке, одометр начала (ЕТО или прошлый заказ), дата погрузки
    from gs.row_fill import write_formulas, write_cells, safe
    safe(write_formulas, worksheet, last_row, args['car_number'])
    start = int(args['mileage']) - int(args['zero_mileage'])
    safe(write_cells, worksheet, last_row, {'AB': start, 'AC': args['mileage'], 'AF': args['time']})


def find_id(id):
    sh = _book()
    worksheet = sheet_main(sh)
    # 18.11: в столбце Z есть и итоги месяцев («9», «10», «12»…) — берём НИЖНЕЕ совпадение (строки бота внизу)
    cells = worksheet.findall(str(id), in_column=26)
    return cells[-1].row


def find_eto_update(number_car):
    sh = _book()
    worksheet = sheet_ws(sh, "ЕТО")

    cells = worksheet.findall(number_car, in_column=3)
    rows = [cell.row for cell in cells]
    rows = rows[-3:]
    return rows

def get_info_eto(row):
    sh = _book()
    worksheet = sheet_ws(sh, "ЕТО")
    info = worksheet.row_values(row)
    return info

def add_cars_gs(cars):
    sh = _book()
    worksheet = sheet_ws(sh, "Настройки 2022")
    values_list = worksheet.col_values(8)
    row = len(values_list) + 1
    worksheet.update(f'H{row}', [[cars]])  # 29.11: gspread ждёт список строк, строка падала


def add_rider_gs(rider):
    sh = _book()
    worksheet = sheet_ws(sh, "Настройки 2022")
    row = next_available_row(worksheet, 1)
    worksheet.update(f'A{row}', [[rider]])  # 29.11: список строк, как у машин


def get_track_by_sheet(id):

    sh = _book()
    worksheet = sheet_ws(sh, "Основная таблица 2023")
    row = find_id(str(id))
    return worksheet.row_values(row)

def update_value(worksheet_name, track_id, column, value):
    sh = _book()
    worksheet = sheet_ws(sh, worksheet_name)
    row = find_id(str(track_id))

    worksheet.update(column+str(row), value)

def update_value_eto(worksheet_name, row, column, value):
    sh = _book()
    worksheet = sheet_ws(sh, worksheet_name)

    worksheet.update(column + str(row), value)


def get_price(id):
    row = find_id(id)
    sh = _book()
    worksheet = sheet_main(sh)
    cell = worksheet.cell(row=row, col=9)
    if cell.value is not None:

        # price = re.findall(r'\d+', cell.value)
        price = cell.value
        price = price.split(',')
        price = price[0]
        price = int(''.join(filter(str.isdigit, price)))
        return price
    else:
        price = cell.value
    return price


def write_old_price_oil(id):
    sh = _book()
    worksheet = sheet_main(sh)
    row = find_id(id)
    car_number = worksheet.cell(row, col=4).value
    range = worksheet.range('D1:D')
    for car in reversed(range):
        if car.value == car_number:
            if worksheet.cell(row=car.row, col=14).value != None:
                price = worksheet.cell(row=car.row, col=14).value
                break
    price = price.replace(',', '.')
    worksheet.update(f'N{row}', float(price))


def write_mileage(mileage, id):
    sh = _book()
    worksheet = sheet_main(sh)
    row = find_id(id)
    worksheet.update(f'K{row}', mileage)


def write_eto(args):
    sh = _book()
    worksheet = sheet_ws(sh, "ЕТО")
    dt = datetime.datetime.now()
    dt_1 = dt.strftime('%d.%m.%Y %H:%S')
    last_row = next_available_row(worksheet)
    worksheet.update(f'A{last_row}', dt_1)
    dt_2 = dt.strftime('%d.%m.%Y')
    worksheet.update(f'B{last_row}', dt_2)
    worksheet.update(f'C{last_row}', args['car_number'])
    worksheet.update(f'D{last_row}', args['rider'])
    worksheet.update(f'E{last_row}', args['mileage'])
    worksheet.update(f'F{last_row}', args['maslo'])
    worksheet.update(f'G{last_row}', args['oil'])
    worksheet.update(f'H{last_row}', args['water'])
    worksheet.update(f'I{last_row}', args['gur'])
    worksheet.update(f'J{last_row}', args['gas'])
    if args.get('note'):  # 8.12: расхождение топлива с вечерним закрытием смены
        worksheet.update(f'N{last_row}', args['note'])


def delete_row(id):
    row = find_id(id)
    sh = _book()
    worksheet = sheet_main(sh)
    worksheet.delete_row(row)


def write_delta(id, delta):
    row = find_id(id)

    sh = _book()
    worksheet = sheet_main(sh)
    worksheet.update(f'K{row}', delta)


def add_rows():
    hello = requests.get(config.GS_macros)
    print(hello)
    print(hello.text)

def track_edit(id, text):
    sh = _book()
    worksheet = sheet_main(sh)
    row = find_id(id)
    track = worksheet.cell(row=row, col=7).value
    track = track + " " + text
    worksheet.update(f'G{row}', track)


def find_eto(car):
    sh = _book()
    worksheet = sheet_ws(sh, 'ЕТО')
    result = worksheet.findall(car, in_column=3)
    row = result[-1].row
    mileage = worksheet.cell(row=row, col=5).value
    return mileage


def write_zero_mileage(id, mileage):
    sh = _book()
    worksheet = sheet_main(sh)
    row = find_id(id)
    worksheet.update(f'L{row}', mileage)


def write_document(id, document):
    sh = _book()
    worksheet = sheet_main(sh)
    row = find_id(id)
    worksheet.update(f'AA{row}', '=ГИПЕРССЫЛКА("{}"; """{}""")'.format(document, "Документы"),
                     value_input_option='USER_ENTERED')



def write_order_cells(id, cells):
    """19.11: записать ячейки строки заказа (одометр выгрузки/возврата, даты) одним запросом."""
    from gs.row_fill import write_cells
    write_cells(sheet_main(_book()), find_id(str(id)), cells)


# 24.11: запись ставки и цены литра вынесена в gs/order_write.py (gs.py был больше 200 строк)
from gs.order_write import write_admin, write_oil_price  # noqa: E402,F401
