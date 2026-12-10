"""Строка заказа в «Основной таблице»: формулы расчётов, одометры, даты (Евгений 19.11: «половина не заполнена»).

Формул в листе не было — числа раньше вписывались готовыми. Восстановлено по старым строкам (сходится до копейки):
M = J+K+L · S = M × расход/100 · U = S × N · T = ставка/M · W = ставка × % подушки · X = ставка − I − U − W − R − V,
где ставка = O+P+Q. Расход машины и % подушки — из «Настройки 2022» (H/I и K/L). Формулы без функций и
десятичных точек — чтобы русская локаль таблицы их точно приняла.
"""
import datetime
import logging
import re
from fractions import Fraction

from gs.gs import _book
from gs.sheets import main as sheet_main, ws as sheet_ws, created as sheet_created  # 30.11: листы по gid

MONTHS = ['январ', 'феврал', 'март', 'апрел', 'май', 'июн', 'июл', 'август', 'сентябр', 'октябр', 'ноябр', 'декабр']


def _num(v):
    try:
        return float(str(v).replace('\xa0', '').replace(' ', '').replace(',', '.'))
    except (TypeError, ValueError):
        return None


def _frac(x):
    f = Fraction(x).limit_denominator(1000)
    return f'{f.numerator}/{f.denominator}'


def _settings():
    return sheet_ws(_book(), 'Настройки 2022').get('A1:M20')


def car_consumption(rows, car):
    digits = re.search(r'\d{3}', car or '')
    for r in rows[1:]:
        if digits and len(r) > 8 and digits.group(0) in r[7].replace(' ', ''):
            return _num(r[8])
    return None


def car_capacity(rows, car):
    """Объём бака из «Настройки 2022», столбец J (рядом с расходом); пусто — None."""
    digits = re.search(r'\d{3}', car or '')
    for r in rows[1:]:
        if digits and len(r) > 9 and digits.group(0) in r[7].replace(' ', ''):
            return _num(r[9])
    return None


def cushion(rows, today=None):
    month = MONTHS[(today or datetime.date.today()).month - 1]
    for r in rows:
        if len(r) > 11 and r[10].strip().lower().startswith(month):
            return _num(r[11])
    return 0.05


def formulas(row, consumption, cushion_share):
    rate = f'(O{row}+P{row}+Q{row})'
    out = [('M', f'=J{row}+K{row}+L{row}'), ('U', f'=S{row}*N{row}'), ('T', f'={rate}/M{row}'),
           ('W', f'={rate}*{_frac(cushion_share)}'), ('X', f'={rate}-I{row}-U{row}-W{row}-R{row}-V{row}')]
    if consumption:
        out.insert(1, ('S', f'=M{row}*{_frac(consumption / 100)}'))
    return out


def write_formulas(ws, row, car):
    rows = _settings()
    data = formulas(row, car_consumption(rows, car), cushion(rows))
    ws.batch_update([{'range': f'{c}{row}', 'values': [[v]]} for c, v in data], value_input_option='USER_ENTERED')
    from gs import row_style  # 24.11: и оформление строки — как у строк 2024 года (цвета, форматы чисел)
    safe(row_style.apply, ws, row)


def write_cells(ws, row, cells):
    """cells: {'AD': 283600, 'AG': '19.11.2026'} — одним запросом."""
    ws.batch_update([{'range': f'{c}{row}', 'values': [[v]]} for c, v in cells.items()], value_input_option='USER_ENTERED')


def safe(fn, *a):
    try:
        return fn(*a)
    except Exception:
        logging.exception('Таблица: %s не записалось', getattr(fn, '__name__', fn))
