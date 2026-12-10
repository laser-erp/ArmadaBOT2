"""Реальный расход топлива по листу «ЕТО» (Евгений 8.12: «бот уже должен считать реальный расход»).
Полный бак не нужен: в строке ЕТО есть J — остаток на начало смены, K — заправлено, L — остаток на конец по норме,
M — факт от водителя. Км смены восстанавливаем из L: (J+K−L) × 100 / норма; сгорело по факту = J+K−M.
Расход = сумма сгоревшего / сумма км × 100. Смены без факта, с км < 30 или явно неверные (расход вне 5–60 л/100) — пропускаем."""
import re

DATE = re.compile(r'^(\d{2})\.(\d{2})\.(\d{4})')


def _n(v):
    try:
        return float(str(v).replace('\xa0', '').replace(' ', '').replace(',', '.'))
    except (TypeError, ValueError):
        return None


def compute(rows, norms, year, month):
    """rows — строки листа «ЕТО»; norms — {цифры номера: норма л/100}. → {цифры: (л/100, км, литров, смен)}."""
    acc = {}
    for r in rows[1:]:
        r = list(r) + [''] * 14
        m = DATE.match(str(r[1]).strip())
        d = re.search(r'\d{3}', str(r[2]))
        if not m or not d or int(m.group(3)) != year or int(m.group(2)) != month:
            continue
        norm = norms.get(d.group(0))
        j, k, l, f = _n(r[9]), _n(r[10]) or 0.0, _n(r[11]), _n(r[12])
        if not norm or j is None or l is None or f is None:
            continue
        km, burned = (j + k - l) * 100 / norm, j + k - f
        if km < 30 or burned <= 0 or not 5 <= burned / km * 100 <= 60:
            continue
        a = acc.setdefault(d.group(0), [0.0, 0.0, 0])
        a[0] += km
        a[1] += burned
        a[2] += 1
    return {c: (round(b / km * 100, 1), round(km), round(b, 1), n) for c, (km, b, n) in acc.items() if km}


def month_real(year, month):
    from gs.gs import _book
    from gs.row_fill import _settings, car_consumption
    from gs.sheets import ws as sheet_ws
    book = _book()
    settings = _settings()
    rows = sheet_ws(book, 'ЕТО').get_all_values()
    cars = {re.search(r'\d{3}', str(r[2])).group(0) for r in rows[1:] if len(r) > 2 and re.search(r'\d{3}', str(r[2]))}
    norms = {c: car_consumption(settings, c) for c in cars}
    return compute(rows, norms, year, month)
