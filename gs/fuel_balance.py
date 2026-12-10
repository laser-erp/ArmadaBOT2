"""Остаток топлива в баке по норме (Евгений 19.11: «заправлено минус потрачено по норме — остаток, чтобы водитель сверял»).

Лист «ЕТО», строка сегодняшнего ЕТО машины:
  L «Остаток на конец смены по расчёту» = J (остаток на начало) + K (заправлено) − (одометр конца − E) × норма / 100
  M «… по факту» — водитель вводит по датчику при закрытии смены.
Норма — «Настройки 2022» (расход на 100 км машины).
"""
import datetime

from gs.gs import _book, find_id
from gs.row_fill import _settings, car_consumption, car_capacity, _num, _frac
from gs.sheets import main as sheet_main, ws as sheet_ws, created as sheet_created  # 30.11: листы по gid


def expected_fuel(track_id, end_odometer):
    """→ dict(row, expected, start, refueled, km, norm) или None, если сегодняшнего ЕТО нет."""
    sh = _book()
    car = sheet_main(sh).cell(find_id(str(track_id)), 4).value
    eto = sheet_ws(sh, 'ЕТО')
    cells = eto.findall(car, in_column=3)
    if not cells:
        return None
    row = cells[-1].row
    vals = eto.row_values(row)
    from gs.eto_fuel import this_shift
    if len(vals) < 5 or not this_shift(vals[1]):  # 2.12: и вчерашнее ЕТО — смена через полночь
        return None
    settings = _settings()
    norm = car_consumption(settings, car)
    capacity = car_capacity(settings, car) or 105
    start, odo = _num(vals[9] if len(vals) > 9 else 0) or 0, _num(vals[4])
    refueled = _num(vals[10] if len(vals) > 10 else 0) or 0
    if norm is None or odo is None:
        return None
    km = int(end_odometer) - int(odo)
    expected = round(start + refueled - km * norm / 100, 1)
    eto.update(f'L{row}', f'=J{row}+K{row}-({int(end_odometer)}-E{row})*{_frac(norm / 100)}',
               value_input_option='USER_ENTERED')
    return {'row': row, 'capacity': capacity, 'expected': expected, 'start': start, 'refueled': refueled, 'km': km, 'norm': norm,
            'car': car, 'odo_end': int(end_odometer)}


def write_fact(row, liters):
    sheet_ws(_book(), 'ЕТО').update(f'M{row}', liters)
