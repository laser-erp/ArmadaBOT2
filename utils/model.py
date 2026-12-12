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
    litres = trips * float(p['km']) * float(p['fuel']) / 100.0
    fuel = litres * float(p['price'])
    salary = revenue * float(p['salary_pct']) / 100.0
    fixed = sum(float(x) for x in p['fixed'].values())
    tax = revenue * float(p['tax']) / 100.0
    profit = revenue - fuel - salary - fixed - tax
    per_trip = (revenue - fuel - salary - tax) / trips if trips else 0.0
    owner = float(p.get('owner') or 0.0)
    net_owner = owner * (1 - float(p.get('ndfl', 13.0)) / 100.0)
    breakeven = (fixed / per_trip) if per_trip > 0 else None
    return {
        'k': k, 'trips': trips, 'revenue': revenue, 'fuel': fuel, 'litres': litres,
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
    """Отчёт для чата: параметры, три сценария, безубыточность, что делать при убытке."""
    day = day or datetime.date.today()
    rows = ['📊 Финансовая модель на ' + day.strftime('%d.%m.%Y'),
            f'Рейсов в месяц: {money(p["trips"])} · км за рейс: {money(p["km"])} · '
            f'ставка: {money(p["rate"])} ₽ · расход: {money(p["fuel"], 1)} л/100 · ДТ: {money(p["price"], 2)} ₽/л']
    rows.append(f'ЗП водителя: {money(p["salary_pct"], 1)}% от выручки · налог: {money(p["tax"], 1)}% · '
                f'постоянные: {money(sum(p["fixed"].values()))} ₽/мес')
    rows.append('')
    head = f'{"сценарий":10} {"рейсов":>7} {"выручка":>11} {"топливо":>10} {"ЗП":>9} {"налог":>8} {"прибыль":>10}'
    rows.append(head)
    for name, r in scenarios(p):
        rows.append(f'{name:10} {money(r["trips"]):>7} {money(r["revenue"]):>11} {money(r["fuel"]):>10} '
                    f'{money(r["salary"]):>9} {money(r["tax"]):>8} {money(r["profit"]):>10}')
    base = calc(p)
    rows.append('')
    if base['breakeven'] is not None:
        rows.append(f'🔹 Безубыточность: {money(base["breakeven"], 1)} рейсов в месяц '
                    f'({money(base["breakeven"] * p["km"])} км), при ставке {money(p["rate"])} ₽.')
    else:
        rows.append('🔴 Безубыточности нет: рейс не покрывает топливо, ЗП и налог — поднимайте ставку.')
    rows.append(f'🔹 На один рейс остаётся {money(base["per_trip"])} ₽ после топлива, ЗП и налога.')
    if base['profit'] < 0:
        rows.append('🔴 В обычном сценарии убыток — нужна либо ставка выше, либо больше рейсов.')
    if base['owner']:
        rows.append(f'👤 ЗП владельца: {money(base["owner"])} ₽ до НДФЛ → на руки {money(base["net_owner"])} ₽; '
                    f'остаётся в фирме {money(base["left"])} ₽.')
    rows.append('')
    rows.append('ЗП владельца → сколько нужно рейсов:')
    for a, net, need in owner_table(p):
        rows.append(f'  {money(a):>8} ₽ (на руки {money(net):>8}) — ' +
                    (f'{need:.1f} рейсов' if need else 'не покрывается'))
    rows.append('Параметры правятся на листе «Модель» — /model считает по ним заново.')
    return '\n'.join(rows)
