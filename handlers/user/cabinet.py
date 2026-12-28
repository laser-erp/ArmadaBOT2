"""👤 Личный кабинет (Евгений 24.11: «не информативно») — тексты в utils/cabinet_text.py.

Кнопки кабинета и листание месяцев меняют то же сообщение (одно живое сообщение, без мусора в чате).
"""
import datetime

from aiogram import Dispatcher
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from sqlalchemy.ext.asyncio import AsyncSession

from utils import cabinet_text as ct
from utils.db_query import get_rider_by_user_id, get_all_tracks_by_user_id, get_all_tracks_by_id
from utils.text import order_menu


def _btn(text, data):
    return InlineKeyboardButton(text=text, callback_data=data)


async def _show(query, text, markup):
    """Нажатие кнопки — правим это же сообщение; команда /cabinet — новое сообщение."""
    if getattr(query, 'id', None):
        try:
            await query.message.edit_text(text, reply_markup=markup, parse_mode='HTML')
            return
        except Exception:  # сообщение старое или текст тот же — пришлём новое
            pass
    await query.message.answer(text, reply_markup=markup, parse_mode='HTML')


async def cabinet(query: CallbackQuery, db: AsyncSession):
    from utils.salary_notice import next_payday
    rider = await get_rider_by_user_id(db, query.from_user.id)
    tracks = await get_all_tracks_by_user_id(db, query.from_user.id)
    today = datetime.date.today()
    try:
        payday = next_payday(today)
    except Exception:
        payday = None
    markup = InlineKeyboardMarkup(row_width=1)
    markup.add(_btn(f'📋 Заказы за {ct.MONTHS[today.month - 1].lower()}', f'cab_m_{today.year}_{today.month}'))
    markup.add(_btn('🔙 Назад', 'menu_close'))  # 3.12 (Евгений): выйти из кабинета, а не заново главное меню
    text = ct.cabinet(rider.username if rider else '', rider.balance if rider else 0, tracks, today, payday)
    try:  # 28.12: ЗП за период — из Армады (водителю — только свою)
        from utils.busy import run
        from utils import payroll_text
        extra = await run(payroll_text.summary_lines, rider.username if rider else '')
        if extra:
            text += '\n\n' + extra
    except Exception:
        pass
    await _show(query, text, markup)


async def orders(query: CallbackQuery, db: AsyncSession):
    """Заказы месяца: «orders» — текущий, «cab_m_<год>_<месяц>» — любой."""
    today = datetime.date.today()
    y, m = today.year, today.month
    if query.data.startswith('cab_m_'):
        y, m = map(int, query.data.split('_')[2:4])
    tracks = await get_all_tracks_by_user_id(db, query.from_user.id)
    nav = []
    if ct.has_before(tracks, y, m):
        py, pm = ct.shift(y, m, -1)
        nav.append(_btn(f'◀️ {ct.MONTHS[pm - 1]}', f'cab_m_{py}_{pm}'))
    if (y, m) < (today.year, today.month):
        ny, nm = ct.shift(y, m, 1)
        nav.append(_btn(f'{ct.MONTHS[nm - 1]} ▶️', f'cab_m_{ny}_{nm}'))
    markup = InlineKeyboardMarkup(row_width=2)
    if nav:
        markup.row(*nav)
    markup.row(_btn('🔙 Назад', 'cabinet'))
    await _show(query, ct.orders(tracks, y, m), markup)


async def order_id(query: CallbackQuery, db: AsyncSession):
    """Старые кнопки «Заказ по маршруту…» в уже присланных сообщениях — работают как раньше."""
    track = await get_all_tracks_by_id(db, int(query.data.split('_')[1]))
    args = {'status': track.status, 'track': track.track, 'customer': track.customer, 'time': track.time,
            'salary': track.salary}
    from utils.service import choose_menu
    markup = await choose_menu(query.from_user.id, db)
    await query.message.answer(order_menu(args), reply_markup=markup, parse_mode='HTML')


async def close(query: CallbackQuery):
    """«🔙 Назад» в кабинете — сообщение кабинета убираем из чата (меню выше остаётся)."""
    try:
        await query.message.delete()
    except Exception:
        try:
            await query.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass
    await query.answer()


def register_user_cabinet(dp: Dispatcher):
    dp.register_callback_query_handler(close, lambda call: call.data == 'cab_close', state='*')
    dp.register_callback_query_handler(cabinet, lambda call: call.data == "cabinet")
    dp.register_callback_query_handler(orders, lambda call: call.data == "orders" or call.data.startswith('cab_m_'))
    dp.register_callback_query_handler(order_id, lambda call: call.data.startswith("order_"), state="*")
