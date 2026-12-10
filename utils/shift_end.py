"""Итог прошлой смены по машине: одометр и топливо при закрытии (Евгений 8.12: утром в ЕТО сравнить одометр с вечерним —
не изменился, значит и топливо то же → предложить подтвердить). bank_store 'shift_end': {цифры номера: {odo, fuel, src, date}};
src: 'fact' — по датчику, ввёл водитель; 'norm' — расчёт по норме."""
import datetime
import re

from utils import bank_store

KEY = 'shift_end'
TOL = 3  # л: расхождение меньше — «сходится»


def _k(car):
    m = re.search(r'\d{3}', str(car or ''))
    return m.group(0) if m else None


def save(car, odo, fuel, src, day=None):
    k = _k(car)
    if not k:
        return
    d = bank_store.load(KEY) or {}
    d[k] = {'odo': int(odo), 'fuel': round(float(fuel), 1), 'src': src, 'date': (day or datetime.date.today()).isoformat()}
    bank_store.save(KEY, d)


def get(car):
    return (bank_store.load(KEY) or {}).get(_k(car))


def same_odo(car, odo):
    """→ запись прошлой смены, если одометр утром равен вечернему, иначе None."""
    rec = get(car)
    return rec if rec and int(rec['odo']) == int(odo) else None


def mismatch(rec, liters):
    """Расхождение литров (утро − вечер), если не меньше TOL, иначе None."""
    d = round(float(liters) - float(rec['fuel']), 1)
    return d if abs(d) >= TOL else None
