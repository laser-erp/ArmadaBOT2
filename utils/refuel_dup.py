"""Защита от двойной записи заправки (8.12: закрытие смены повторили после обновления бота — литры записались дважды)."""
import re
import time

from utils import bank_store


def _d(car):
    m = re.search(r'\d{3}', car or '')
    return m.group(0) if m else None


def _n(v):
    try:
        return float(str(v).replace('\xa0', '').replace(' ', '').replace(',', '.'))
    except (TypeError, ValueError):
        return 0.0


def duplicate(rows, date, car, odometer, liters):
    """В листе «Заправки» уже есть такая строка (дата, машина, одометр, литры)."""
    for r in rows[1:]:
        if len(r) > 4 and r[0].strip() == date and _d(r[1]) == _d(car) \
                and int(_n(r[3])) == int(odometer) and abs(_n(r[4]) - float(liters)) < 0.01:
            return True
    return False


def repeat(row, liters, now=None):
    """True — те же литры в ту же строку ЕТО уже записывали менее 30 минут назад; иначе запоминаем."""
    now = now or time.time()
    d = {k: t for k, t in (bank_store.load('refuel_marks') or {}).items() if now - t < 1800}
    key = f'{row}:{round(float(liters), 2)}'
    if key in d:
        return True
    d[key] = now
    bank_store.save('refuel_marks', d)
    return False
