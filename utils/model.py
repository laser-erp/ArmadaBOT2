"""Финансовая модель (этап C, 11.12): рейсы, км, ставка, топливо → выручка, расходы, налог, прибыль,
точка безубыточности и три сценария. Параметры — на листе «Модель» (gs/model_sheet.py), правятся руками.
Считаем просто и честно: без «магии» и без банковских данных."""
import datetime

WEEK = 4.33  # недель в месяце — для пересчёта

DEFAULTS = {
    'trips': 30,       # рейсов в месяц
    'km': 120,         # км за рейс (в одну сторону считаем по факту маршрута)
    'rate': 10000,     # ставка за рейс, ₽
    'fuel': 18.0,      # расход, л на 100 км
    'price': 84.0,     # цена ДТ, ₽/л
    'repair_km': 4.0,  # ремонт и обслуживание, ₽/км (из «Себестоимости 277»)
    'tyres_km': 1.5,   # износ шин, ₽/км (90 000 ₽ / 60 000 км)
    'salary_pct': 30.0,  # ЗП водителя, % от стоимости рейса (Евгений 11.12: «% от стоимости рейса»)
    'tax': 8.0,        # налог (АУСН), % с выручки
    'owner': 0.0,      # ЗП владельца (руководителя), ₽/мес — фикс
    'ndfl': 13.0,      # НДФЛ с выплаты владельцу, %
    'fixed': {'Аренда помещения': 16239, 'Аренда машины': 5000},
}
SCEN = (('плохой', 0.85), ('обычный', 1.0), ('хороший', 1.15))
LABELS = {
    'trips': 'Рейсов в месяц',
    'km': 'Км за рейс',
    'rate': 'Ставка за рейс, ₽',
    'fuel': 'Расход, л/100 км',
    'price': 'Цена ДТ, ₽/л',
    'repair_km': 'Ремонт и обслуживание, ₽/км',
    'tyres_km': 'Износ шин, ₽/км',
    'salary_pct': 'ЗП водителя, % от выручки',
    'tax': 'Налог, % с выручки',
    'owner': 'ЗП владельца, ₽/мес',
    'ndfl': 'НДФЛ, %',
}


def _num(v):
    """«10 500» / «18,5» / «5 000 ₽» → число; мусор → None."""
    try:
        return float(str(v).replace(' ', '').replace('\u00a0', '').replace('₽', '').replace(',', '.'))
    except (TypeError, ValueError):
        return None


def params(src=None):
    """Параметры модели: умолчания + то, что пришло с листа (числа или строки)."""
    p = dict(DEFAULTS)
    p['fixed'] = dict(DEFAULTS['fixed'])
    for k, v in (src or {}).items():
        if k == 'fixed' and isinstance(v, dict):
            p['fixed'] = {}  # 11.12: пришли постоянные с листа — умолчания не подмешиваем
            p['fixed'].update({a: _num(b) for a, b in v.items() if _num(b) is not None})
        elif k in DEFAULTS and k != 'fixed':
            num = _num(v)
            if num is not None:
                p[k] = num
    return p


def money(v, dec=0):
    return f'{v:,.{dec}f}'.replace(',', ' ').replace('.', ',')


def calc(p, k=1.0):
    """Один сценарий: k — множитель по числу рейсов (0,85 / 1 / 1,15)."""
    trips = max(0.0, float(p['trips']) * k)
    revenue = trips * float(p['rate'])
    km_all = trips * float(p['km'])
    litres = km_all * float(p['fuel']) / 100.0
    fuel = litres * float(p['price'])
    repair = km_all * float(p.get('repair_km') or 0.0) + km_all * float(p.get('tyres_km') or 0.0)
    salary = revenue * float(p['salary_pct']) / 100.0
    fixed = sum(float(x) for x in p['fixed'].values())
    tax = revenue * float(p['tax']) / 100.0
    profit = revenue - fuel - repair - salary - fixed - tax
    per_trip = (revenue - fuel - repair - salary - tax) / trips if trips else 0.0
    owner = float(p.get('owner') or 0.0)
    net_owner = owner * (1 - float(p.get('ndfl', 13.0)) / 100.0)
    breakeven = (fixed / per_trip) if per_trip > 0 else None
    return {
        'k': k, 'trips': trips, 'revenue': revenue, 'fuel': fuel, 'litres': litres, 'repair': repair,
        'salary': salary, 'fixed': fixed, 'tax': tax, 'profit': profit,
        'margin': (profit / revenue * 100.0) if revenue else 0.0,
        'breakeven': breakeven,
        'per_trip': per_trip,
        'owner': owner, 'net_owner': net_owner, 'left': profit - owner,
    }


def for_owner(p, amount):
    """Сколько рейсов нужно, чтобы после всех расходов осталось amount (до НДФЛ)."""
    q = dict(p)
    q['owner'] = 0.0
    per = calc(q)['per_trip']
    return (sum(float(x) for x in p['fixed'].values()) + amount) / per if per > 0 else None


def owner_table(p, amounts=(60000, 90000, 120000, 150000)):
    """[(ЗП до НДФЛ, на руки, рейсов)] — чтобы видеть, сколько нужно на вашу зарплату."""
    ndfl = float(p.get('ndfl', 13.0)) / 100.0
    out = []
    for a in amounts:
        need = for_owner(p, a)
        out.append((a, a * (1 - ndfl), need))
    return out


def scenarios(p):
    return [(name, calc(p, k)) for name, k in SCEN]


def text(p, day=None):
    """Отчёт для чата: вертикальные блоки (таблица из шести колонок на телефоне ломается)."""
    day = day or datetime.date.today()
    rows = [f'📊 Модель · {day.strftime("%d.%m.%Y")}',
            f'{money(p["trips"])} рейсов · {money(p["km"])} км · {money(p["rate"])} ₽ · налог {money(p["tax"], 1)}%',
            f'Постоянные {money(sum(p["fixed"].values()))} ₽ (лист «Постоянные расходы»)', '']
    for name, r in scenarios(p):
        icon = {'плохой': '🟡', 'обычный': '🟢', 'хороший': '🔵'}.get(name, '•')
        rows.append(f'{icon} {name.capitalize()} ({money(r["trips"])} рейсов)')
        rows.append(f'  Выручка      {money(r["revenue"]):>9}')
        rows.append(f'  Топливо      {money(r["fuel"]):>9}')
        rows.append(f'  Ремонт/шины  {money(r["repair"]):>9}')
        if r['salary']:
            rows.append(f'  ЗП водителя  {money(r["salary"]):>9}')
        rows.append(f'  Налог        {money(r["tax"]):>9}')
        rows.append(f'  Постоянные   {money(r["fixed"]):>9}')
        rows.append(f'  Прибыль      {money(r["profit"]):>9}')
        rows.append('')
    base = calc(p)
    if base['breakeven'] is not None:
        rows.append(f'🔹 В ноль: {money(base["breakeven"], 1)} рейсов ({money(base["breakeven"] * p["km"])} км)')
    else:
        rows.append('🔴 В ноль не выходит: рейс не покрывает топливо, ЗП и налог')
    rows.append(f'🔹 На рейс остаётся {money(base["per_trip"])} ₽')
    rows.append('')
    if base['owner']:
        rows.append(f'👤 Вам {money(base["owner"])} → на руки {money(base["net_owner"])} ₽ · '
                    f'в фирме {money(base["left"])} ₽')
    rows.append('Чтобы получить:')
    for a, net, need in owner_table(p):
        rows.append(f'  {money(a):>7} ₽ (на руки {money(net):>7}) — ' +
                    (f'{need:.1f} рейсов' if need else 'не покрывается'))
    return '\n'.join(rows)
