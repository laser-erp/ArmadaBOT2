"""Напоминание о выплате З/П (за день до выплаты, 15:00 МСК; суммы — из Google Таблицы) — с суммами и периодом (Евгений 24.11: «сумма не написана»).

Период: 24-го — заказы с 1 по 15 текущего месяца (выплата 25-го);
        9-го  — заказы с 16 по конец прошлого месяца (выплата 10-го).
Раньше: 9-го падало (период считался только для 10-го), 24-го при пустом периоде сумма была пустой без пояснений.
"""
import calendar
import datetime
import logging

from utils import bot_settings as settings
from utils.db_query import get_all_rider, get_all_tracks_by_user_id

MONTHS_GEN = ['января', 'февраля', 'марта', 'апреля', 'мая', 'июня', 'июля', 'августа', 'сентября', 'октября',
              'ноября', 'декабря']


def _payday_in(year, month, day):
    return datetime.date(year, month, min(day, calendar.monthrange(year, month)[1]))


def next_payday(today=None, days=None):
    """Ближайший день выплаты сегодня или позже."""
    today = today or datetime.date.today()
    days = sorted(days or settings.load()['pay_days'])
    y, m = today.year, today.month
    for _ in range(2):
        for d in days:
            p = _payday_in(y, m, d)
            if p >= today:
                return p
        y, m = (y, m + 1) if m < 12 else (y + 1, 1)


def pay_period(today=None, days=None):
    """Период выплаты: ранний день выплаты (напр. 10-е) — за 16–конец прошлого месяца,
    поздний (напр. 25-е) — за 1–15 текущего. Дни выплаты — из настроек бота."""
    days = sorted(days or settings.load()['pay_days'])
    pay = next_payday(today, days)
    if pay.day == _payday_in(pay.year, pay.month, days[-1]).day and len(days) > 1:
        return datetime.date(pay.year, pay.month, 1), datetime.date(pay.year, pay.month, 15)
    first = pay.replace(day=1) - datetime.timedelta(days=1)
    last_day = calendar.monthrange(first.year, first.month)[1]
    return datetime.date(first.year, first.month, 16), datetime.date(first.year, first.month, last_day)


def is_reminder_day(today=None):
    today = today or datetime.date.today()
    s = settings.load()
    return next_payday(today) == today + datetime.timedelta(days=int(s['remind_before']))


def _date(s):
    try:
        return datetime.datetime.strptime((s or '').strip(), '%d.%m.%Y').date()
    except ValueError:
        return None


def _rub(x):
    return f'{int(x):,}'.replace(',', ' ')


def _key(name):
    return (name or '').strip().casefold()


async def _sheet_sums(start, end):
    """Суммы из Google Таблицы (24.11: часть заказов внесена туда вручную). None — таблица не ответила."""
    try:
        from gs.salary_sheet import salary_by_driver
        from utils.busy import run
        return {_key(k): (k, v) for k, v in (await run(salary_by_driver, start, end)).items()}
    except Exception:
        logging.exception('З/П: таблица не ответила, считаю по базе')
        return None


async def _db_sums(session_factory, rider, start, end):
    async with session_factory() as session:
        tracks = await get_all_tracks_by_user_id(session, rider.user_id)
    own = [t for t in tracks if t.status != 'test' and (d := _date(t.time)) and start <= d <= end]
    paid = [t for t in own if t.salary]
    return dict(total=sum(t.salary for t in paid), paid=len(paid), no_pay=len(own) - len(paid))


def _line(name, s, balance=None):
    line = f'👤 {name}: '
    line += f'{_rub(s["total"])} ₽ за {s["paid"]} заказ(ов)' if s['paid'] else 'за этот период заказов с З/П нет'
    if s['no_pay']:
        line += f'\n   ⚠️ ещё {s["no_pay"]} заказ(ов) без ставки — рассчитайте в «🧮 Рассчитать заказ»'
    if balance is not None:
        from utils.balance_text import label
        line += f'\n   Баланс: {label(balance)}'
    return line


async def build_notice(session_factory, today=None):
    start, end = pay_period(today)
    period = f'{start.day}–{end.day} {MONTHS_GEN[start.month - 1]}'
    pay = next_payday(today)
    sheet = await _sheet_sums(start, end)
    lines = [f'💰 Выплата зарплаты {pay.strftime("%d.%m")} — за {period}\n']
    for rider in await get_all_rider(session_factory):
        if sheet is not None:
            s = sheet.pop(_key(rider.username), (None, dict(total=0, paid=0, no_pay=0)))[1]
        else:
            s = await _db_sums(session_factory, rider, start, end)
        lines.append(_line(rider.username, s, rider.balance or 0))
    for name, s in (sheet or {}).values():  # водитель есть в таблице, но не в боте
        lines.append(_line(name, s))
    lines.append('\nИсточник: Google Таблица' if sheet is not None else '\n⚠️ Таблица не ответила — суммы по базе бота')
    return '\n'.join(lines)
