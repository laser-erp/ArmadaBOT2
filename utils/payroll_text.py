"""Тексты ЗП для бота (28.12.2026): только данные Армады, своих расчётов нет."""
from utils import armada_payroll_pull as ap


def rub(x):
    try:
        n = int(round(float(x or 0)))
    except Exception:
        n = 0
    return f'{n:,}'.replace(',', ' ') + ' ₽'


def order_line(track_id, force=False):
    """Строка для карточки заказа: «💰 ЗП водителя: 3 000 ₽ (из Армады)». Нет данных — ''."""
    try:
        o = ap.order(track_id, force=force)
    except Exception:
        return ''
    if not o:
        return ''
    if o.get('counted') and o.get('driverPay', 0) > 0:
        return f'💰 ЗП водителя: {rub(o["driverPay"])} (из Армады)'
    if not o.get('counted') and o.get('plannedPay', 0) > 0:
        return f'💰 ЗП водителя: {rub(o["plannedPay"])} (из Армады, после закрытия)'
    return ''


def summary_lines(name, period=''):
    """Блок «ЗП за период» для карточки водителя (админ) и личного кабинета (водитель)."""
    d = ap.driver_by_name(name)
    if not d.get('driverId'):
        return ''
    try:
        s = ap.summary(d['driverId'], period=period)
    except Exception:
        return ''
    if not s:
        return ''
    label = s.get('periodLabel') or 'период'
    return '\n'.join([
        f'💰 ЗП за {label} (из Армады):',
        f'Начислено: {rub(s.get("accrued"))}',
        f'Выплачено: {rub(s.get("paid"))}',
        f'Остаток: {rub(s.get("due"))}',
    ])
