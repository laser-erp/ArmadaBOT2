"""Итог дня по деньгам и километрам (12.12: Евгений — «хочу каждый вечер видеть, недозаработали или нет»).
Считаем по «Основной таблице»: ставки O/P/Q, пробег J+K+L (подача + по заказу + до стоянки), топливо по
18 л/100 и 84 ₽/л, налог 8%. Норма — 100 ₽ выручки за километр и 15 000 ₽ за день (12.12, по разговору)."""
import datetime
import re

RATE_PER_KM = 100.0   # рабочая норма: ₽ выручки на километр
DAY_TARGET = 15000.0  # сколько должно быть за день
FUEL = 18.0           # л/100 км
PRICE = 84.0          # ₽/л
TAX = 8.0             # АУСН, % с выручки

DATE = re.compile(r'^(\d{1,2})\.(\d{1,2})\.(\d{4})$')


def num(v):
    try:
        return float(str(v).replace(' ', '').replace('\u00a0', '').replace(',', '.').replace('₽', ''))
    except (TypeError, ValueError):
        return 0.0


def day_orders(rows, day):
    """Заказы за день: [{car, customer, route, rate, km}] (строки «Основной таблицы»)."""
    want = day.strftime('%d.%m.%Y')
    out = []
    for r in rows:
        r = list(r) + [''] * 30
        if str(r[2]).strip() != want:      # C — дата
            continue
        if not str(r[3]).strip() or str(r[6]).strip().lower().startswith('итог'):
            continue  # 12.12: строка «Итог дня: N заказов» в конце блока — не заказ
        rate = num(r[14]) + num(r[15]) + num(r[16])  # O/P/Q
        km_j, km_k, km_l = num(r[9]), num(r[10]), num(r[11])  # J подача + K по заказу + L до стоянки
        km = km_j + km_k + km_l
        out.append({'car': str(r[3]).strip(), 'customer': str(r[5]).strip(),
                    'route': str(r[6]).strip(), 'rate': rate, 'km': km,
                    'km_pickup': km_j, 'km_order': km_k, 'km_park': km_l,
                    # 15.12 (Евгений): «откуда 53 км по заказу?» — возврат на стоянку вводится при закрытии
                    # смены; пока смены нет, L пустой и итог неполный
                    'incomplete': km_k > 0 and km_l <= 0})
    return out


def calc(orders):
    rev = sum(o['rate'] for o in orders)
    km = sum(o['km'] for o in orders)
    fuel = km * FUEL / 100.0 * PRICE
    tax = rev * TAX / 100.0
    return {
        'n': len(orders), 'revenue': rev, 'km': km, 'fuel': fuel, 'tax': tax,
        'net': rev - fuel - tax,
        'per_km': (rev / km) if km else 0.0,
        'net_km': ((rev - fuel - tax) / km) if km else 0.0,
        'need': km * RATE_PER_KM,          # сколько должно быть выручки при норме
        'short': max(0.0, km * RATE_PER_KM - rev),
    }


def money(v, dec=0):
    return f'{v:,.{dec}f}'.replace(',', ' ').replace('.', ',')


def text(day, orders, res=None):
    res = res or calc(orders)
    if not orders:
        return f'📊 {day.strftime("%d.%m.%Y")}: заказов нет — день пустой.'
    rows = [f'📊 День {day.strftime("%d.%m.%Y")}: заказов {res["n"]}, выручка {money(res["revenue"])} ₽, '
            f'пробег {money(res["km"])} км.']
    # 15.12: разбивка км — чтобы не путать «по заказу» с «подача + по заказу»
    parts = []
    for o in orders:
        if o.get('km_pickup') or o.get('km_order') or o.get('km_park'):
            parts.append(f'подача {money(o.get("km_pickup", 0))} + по заказу {money(o.get("km_order", 0))}'
                         f' + до стоянки {money(o.get("km_park", 0))}')
    if parts:
        rows.append('Км: ' + '; '.join(parts) + '.')
    rows.append(f'₽ за км: {money(res["per_km"])} (норма {money(RATE_PER_KM)}) · после топлива и налога '
                f'{money(res["net"])} ₽ ({money(res["net_km"])} ₽/км).')
    for o in orders:
        rows.append(f'• {o["car"] or "—"} · {o["customer"][:24] or "—"}: {money(o["rate"])} ₽, {money(o["km"])} км')
    if res['short'] > 0:
        rows.append(f'⚠️ До нормы не хватает {money(res["short"])} ₽ '
                    f'(нужно {money(res["need"])} ₽ при {money(res["km"])} км).')
    else:
        rows.append(f'✅ Норма выполнена: {money(res["revenue"])} ₽ при {money(res["km"])} км.')
    if res['revenue'] < DAY_TARGET and res['short'] <= 0:
        rows.append(f'ℹ️ До дневной цели {money(DAY_TARGET)} ₽ не хватает {money(DAY_TARGET - res["revenue"])} ₽.')
    return '\n'.join(rows)
