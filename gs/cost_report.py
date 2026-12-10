"""📊 Стоимость км за месяц по каждой машине (Евгений 19.11: «считать среднюю фактическую стоимость км»).

Источники (только чтение, 3–4 запроса к таблице):
- «Основная таблица 2023» (sheet1): пробег M (или J+K+L), ставка O+P+Q, ГСМ U (или по норме), З/П I, подушка W (или 5 %), R, V;
- «Расходы <цифры номера>»: ремонт и запчасти за месяц (столбец I «Стоимость»);
- «Постоянные расходы»: «В месяц» + «В год»/12; «все» — делится между машинами по пробегу.
"""
import re

from gs.gs import _book
from gs.row_fill import _settings, car_consumption
from gs.sheets import main as sheet_main, ws as sheet_ws, created as sheet_created  # 30.11: листы по gid

MONTHS = ['январь', 'февраль', 'март', 'апрель', 'май', 'июнь', 'июль', 'август', 'сентябрь', 'октябрь', 'ноябрь', 'декабрь']
DATE = re.compile(r'^(\d{2})\.(\d{2})\.(\d{4})$')


def num(v):
    s = re.sub(r'[^\d,.\-]', '', str(v or '')).replace(',', '.')
    if s.count('.') > 1:
        s = s.replace('.', '', s.count('.') - 1)
    try:
        return float(s)
    except ValueError:
        return 0.0


def _cell(r, i):
    return r[i] if len(r) > i else ''


def _car(text):
    m = re.search(r'\d{3}', text or '')
    return m.group(0) if m else None


def collect(year, month):
    book = _book()
    settings = _settings()
    cars = {}
    for r in sheet_main(book).get_all_values():
        d = DATE.match(_cell(r, 2).strip())
        car = _car(_cell(r, 3))
        if not d or not car or int(d.group(3)) != year or int(d.group(2)) != month:
            continue
        c = cars.setdefault(car, dict(number=_cell(r, 3), orders=0, km=0, revenue=0, fuel=0, salary=0, cushion=0, other=0,
                                      repair=0, fixed=0))
        km = num(_cell(r, 12)) or (num(_cell(r, 9)) + num(_cell(r, 10)) + num(_cell(r, 11)))
        km = max(km, 0)  # ошибочная подача (−65 141 у №2 до исправления) не должна портить отчёт
        rate = num(_cell(r, 14)) + num(_cell(r, 15)) + num(_cell(r, 16))
        fuel = num(_cell(r, 20))
        if not fuel:
            norm = car_consumption(settings, _cell(r, 3)) or 0
            fuel = km * norm / 100 * num(_cell(r, 13))
        c['orders'] += 1
        c['km'] += km
        c['revenue'] += rate
        c['fuel'] += max(fuel, 0)
        c['salary'] += num(_cell(r, 8))
        c['cushion'] += num(_cell(r, 22)) or rate * 0.05
        c['other'] += num(_cell(r, 17)) + num(_cell(r, 21))
    titles = {w.title for w in book.worksheets()}
    for car, c in cars.items():
        if f'Расходы {car}' in titles:
            for r in sheet_ws(book, f'Расходы {car}').get_all_values():
                d = DATE.match(_cell(r, 0).strip())
                if d and int(d.group(3)) == year and int(d.group(2)) == month:
                    c['repair'] += num(_cell(r, 8))
    if 'Постоянные расходы' in titles and cars:
        total_km = sum(c['km'] for c in cars.values()) or 1
        for r in sheet_ws(book, 'Постоянные расходы').get_all_values()[3:]:
            monthly = num(_cell(r, 2)) + num(_cell(r, 3)) / 12
            if not monthly:
                continue
            who = _car(_cell(r, 1))
            if who and who in cars:
                cars[who]['fixed'] += monthly
            elif not who:
                for c in cars.values():
                    c['fixed'] += monthly * c['km'] / total_km
    return cars


def _rub(x):
    return f'{x:,.0f}'.replace(',', ' ')


def report(year, month):
    cars = collect(year, month)
    try:
        from gs.refuels import month_fact
        facts = month_fact(year, month)
    except Exception:
        facts = {}
    real = {}
    try:  # 8.12: реальный расход без полного бака — по остатку бака в ЕТО (J, K, M)
        from gs.fuel_real import month_real
        real = month_real(year, month)
    except Exception:
        pass
    norms = {}
    try:
        from gs.row_fill import car_consumption
        settings = _settings()
        norms = {car: car_consumption(settings, c['number']) for car, c in cars.items()}
    except Exception:
        pass
    title = f'📊 Стоимость км — {MONTHS[month - 1]} {year}'
    if not cars:
        return f'{title}\n\nЗаказов за этот месяц нет.'
    out = [title]
    for car, c in sorted(cars.items()):
        km = c['km'] or 1
        cost = c['fuel'] + c['salary'] + c['cushion'] + c['repair'] + c['fixed'] + c['other']
        per = lambda x: f'{x / km:.1f}'.replace('.', ',')
        out.append(
            f"\n🚚 {c['number']}\n"
            f"Заказов {c['orders']}, пробег {_rub(c['km'])} км\n"
            f"Выручка: {_rub(c['revenue'])} ₽ ({per(c['revenue'])} ₽/км)\n"
            f"Расходы, ₽ на км:\n"
            f"  ГСМ {per(c['fuel'])} · З/П {per(c['salary'])} · подушка {per(c['cushion'])}\n"
            f"  ремонт {per(c['repair'])} · постоянные {per(c['fixed'])}" + (f" · прочее {per(c['other'])}" if c['other'] else '') + "\n"
            f"Стоимость км: {per(cost)} ₽ (всего {_rub(cost)} ₽)\n"
            f"Прибыль: {_rub(c['revenue'] - cost)} ₽ ({per(c['revenue'] - cost)} ₽/км)"
            + (f"\n⛽ Расход топлива по факту: {facts[car]:g} л/100 (норма {norms.get(car) or '—'})" if car in facts else
               f"\n⛽ Реальный расход (по остатку бака): {real[car][0]:g} л/100 (норма {norms.get(car) or '—'}), {real[car][1]} км, {real[car][2]:g} л, смен {real[car][3]}" if car in real else ''))
    if not any(c['fixed'] for c in cars.values()):
        out.append('\nℹ️ Постоянные расходы не учтены — впишите суммы в лист «Постоянные расходы».')
    if not facts and not real:
        out.append('ГСМ — по норме расхода. Фактический расход появится после двух заправок «до полного» или когда водитель введёт остаток бака при закрытии смены.')
    return '\n'.join(out)
