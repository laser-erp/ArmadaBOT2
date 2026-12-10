"""Тексты личного кабинета (Евгений 24.11: «в личном кабинете как-то не информативно отображаются данные»).

Кабинет: к выплате, ближайшая выплата, итоги месяца по статусам. Заказы: список месяца целиком —
дата, статус, маршрут, сумма; листание по месяцам. Заказы берутся из базы (track.time — «дд.мм.гггг»).
"""
import datetime
from html import escape

MONTHS = ['Январь', 'Февраль', 'Март', 'Апрель', 'Май', 'Июнь', 'Июль', 'Август', 'Сентябрь', 'Октябрь',
          'Ноябрь', 'Декабрь']
STATUS = {'payment': ('✅', 'оплачено'), 'unpay': ('⏳', 'ждёт оплаты'), 'active': ('🚛', 'в работе')}
ROUTE_MAX = 70


def rub(x):
    return f'{int(x):,}'.replace(',', ' ') + ' ₽'


def day(track):
    try:
        return datetime.datetime.strptime((track.time or '')[:10], '%d.%m.%Y').date()
    except ValueError:
        return None


def of_month(tracks, y, m):
    """Заказы месяца, свежие сверху (год учитываем — раньше ноябрь 2024 попадал в ноябрь 2026)."""
    got = [(day(t), t) for t in tracks]
    got = [(d, t) for d, t in got if d and (d.year, d.month) == (y, m)]
    return [t for d, t in sorted(got, key=lambda x: (x[0], x[1].id or 0), reverse=True)]


def month_title(y, m):
    return f'{MONTHS[m - 1]} {y}'


def _count(n):
    return f'{n} заказ' + ('' if n % 10 == 1 and n % 100 != 11 else
                           'а' if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else 'ов')


def _bal(x):
    from utils.balance_text import label
    head, _, tail = label(x).partition(': ')
    return f'{head}: <b>{tail}</b>'


def cabinet(name, balance, tracks, today, payday):
    month = of_month(tracks, today.year, today.month)
    earned = sum(t.salary or 0 for t in month)
    rows = [f'👤 <b>{escape(name or "")}</b>', '💰 ' + _bal(balance)]
    if payday:
        rows.append(f'📅 Ближайшая выплата: {payday:%d.%m}')
    rows.append('')
    if month:
        rows.append(f'<b>{month_title(today.year, today.month)}:</b> {_count(len(month))}'
                    + (f', заработано {rub(earned)}' if earned else ''))
        parts = [f'{STATUS[s][0]} {STATUS[s][1]} {n}' for s in STATUS
                 if (n := sum(t.status == s for t in month))]
        if parts:
            rows.append(' · '.join(parts))
    else:
        rows.append(f'{month_title(today.year, today.month)}: заказов пока нет')
    return '\n'.join(rows)


def order_line(track):
    d = day(track)
    mark = STATUS.get(track.status, ('•', ''))[0]
    route = ' '.join((track.track or '—').split())
    route = route if len(route) <= ROUTE_MAX else route[:ROUTE_MAX - 1] + '…'
    pay = f' — {rub(track.salary)}' if track.status == 'payment' and track.salary else ''
    return f'{d:%d.%m} {mark} {escape(route)}{pay}'


def orders(tracks, y, m):
    month = of_month(tracks, y, m)
    if not month:
        return f'📋 <b>{month_title(y, m)}</b> — заказов нет'
    return '\n'.join([f'📋 <b>{month_title(y, m)}</b> — {_count(len(month))}', '']
                     + [order_line(t) for t in month])


def shift(y, m, step):
    m += step
    return (y + (m - 1) // 12, (m - 1) % 12 + 1)


def has_before(tracks, y, m):
    return any(d and (d.year, d.month) < (y, m) for d in map(day, tracks))
