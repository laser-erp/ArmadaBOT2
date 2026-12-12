"""📊 /model — финансовая модель (этап C, 11.12): рейсы, км, ставка, топливо → прибыль и безубыточность.
Параметры живут на листе «Модель» (правятся руками), /model читает их, считает три сценария и пишет итог обратно."""
import logging

from aiogram import Dispatcher
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

import config
from utils.busy import run


def kb():
    """Кнопки под моделью: поменять цифру или взять факт месяца — и пересчитать."""
    m = InlineKeyboardMarkup(row_width=2)
    m.row(InlineKeyboardButton(text='✏️ Ставка', callback_data='mdr'),
          InlineKeyboardButton(text='✏️ Рейсов', callback_data='mdt'))
    m.row(InlineKeyboardButton(text='🔄 Взять ноябрь', callback_data='mdn'),
          InlineKeyboardButton(text='🔄 Взять декабрь', callback_data='mdd'))
    m.add(InlineKeyboardButton(text='📊 Пересчитать', callback_data='mdre'))
    return m


def _book():
    from gs.gs import _book
    return _book()


ARENDA = {'Аренда офиса': 16239, 'Аренда машины': 5000}  # 11.12: из договоров, в листе «Постоянные» их нет


def compute():
    """→ (текст отчёта, параметры). Читаем лист, если его нет — создаём с умолчаниями."""
    from gs import model_sheet
    from utils import model
    book = _book()
    try:
        w = model_sheet._ws(book)
        p = model.params(model_sheet.read_params(w))
        from gs.fixed_costs import monthly  # 11.12: постоянные — из листа «Постоянные расходы»
        items, total = monthly('277', extra=ARENDA)
        if items:
            p['fixed'] = items
    except Exception:
        logging.exception('Модель: лист не прочитали — считаю по умолчаниям')
        p = model.params()
    try:
        model_sheet.write(book, p)
    except Exception:
        logging.exception('Модель: лист не записали')
    return model.text(p), p


def month_plan(owner=120000, day=None):
    """Сколько рейсов осталось до конца месяца, чтобы вам вышло owner (по факту этого месяца)."""
    import datetime as dt

    from gs import fixed_costs
    from utils import day_stats, model
    day = day or dt.date.today()
    items, total = fixed_costs.monthly('277', extra=ARENDA)
    p = model.params({'fixed': items})
    rows = _book().worksheet('Основная таблица 2023').get_all_values()
    orders = []
    for d in range(1, day.day + 1):
        orders += day_stats.day_orders(rows, dt.date(day.year, day.month, d))
    res = day_stats.calc(orders)
    repair = res['km'] * (p['repair_km'] + p['tyres_km'])
    net = res['revenue'] - res['fuel'] - repair - res['tax']
    need = total + owner
    left = max(0.0, need - net)
    per = (net / res['n']) if res['n'] else 0.0
    trips = (left / per) if per > 0 else 0.0
    days_left = sum(1 for i in range(day.day + 1, 32)
                    if (lambda x: x.month == day.month and x.weekday() < 5)(
                        (lambda: None)() or _safe_date(day.year, day.month, i)))
    return {'owner': owner, 'net_owner': owner * 0.87, 'fixed': total, 'done_n': res['n'],
            'done_rev': res['revenue'], 'done_km': res['km'], 'net': net, 'left': left,
            'per': per, 'trips': trips, 'days_left': days_left,
            'per_day': (trips / days_left) if days_left else 0.0}


def _safe_date(y, m, d):
    import datetime as dt
    try:
        return dt.date(y, m, d)
    except ValueError:
        return dt.date(y, m, 28)


def plan_text(owner=120000):
    r = month_plan(owner)
    if not r['done_n']:
        return ''
    rows = ['', '━━━ МЕСЯЦ ━━━',
            f'Цель: {r["owner"]:,.0f} вам (на руки {r["net_owner"]:,.0f})'.replace(',', ' '),
            f'Сделано: {r["done_n"]} рейсов · {r["done_rev"]:,.0f} ₽ · {r["done_km"]:,.0f} км'.replace(',', ' '),
            f'Осталось: {r["trips"]:.1f} рейсов (~{r["left"]:,.0f} ₽ чистыми)'.replace(',', ' ')]
    if r['days_left']:
        rows.append(f'Рабочих дней: {r["days_left"]} → по {r["per_day"]:.1f} рейса в день'.replace(',', ' '))
    return '\n'.join(rows)


async def model_cmd(message: Message):
    if message.from_user.id not in config.admin:
        return
    try:
        text, _ = await run(compute)
    except Exception as e:
        logging.exception('Модель: расчёт')
        await message.answer(f'Не смог посчитать модель: {type(e).__name__} {str(e)[:200]}')
        return
    plan = await run(plan_text)
    await message.answer(text + ('\n' + plan if plan else ''), reply_markup=kb())


def register_model_view(dp: Dispatcher):
    dp.register_message_handler(model_cmd, commands=['model'], state='*')
