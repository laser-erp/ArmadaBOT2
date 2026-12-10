"""🔎 Фильтр в «📦 Заказы» (Евгений 2.12: «в ноябре посмотреть заказы по машине или водителю»).
Месяц, машина, водитель — в том же сообщении. Выбор хранится в данных шага админа (zkf), «🔙 Назад» из заказа
возвращает к отфильтрованному списку."""
import datetime

from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

from utils.busy import run

MONTHS = ['январь', 'февраль', 'март', 'апрель', 'май', 'июнь', 'июль', 'август', 'сентябрь', 'октябрь', 'ноябрь', 'декабрь']


def _btn(t, d):
    return InlineKeyboardButton(text=t, callback_data=d)


def month_of(track):
    try:
        d = datetime.datetime.strptime((track.time or '')[:10], '%d.%m.%Y')
        return f'{d.year}{d.month:02d}'
    except ValueError:
        return ''


def month_name(ym):
    return f'{MONTHS[int(ym[4:]) - 1]} {ym[:4]}' if ym else 'все'


def match(track, f, cars):
    """Заказ подходит под фильтр {'m': '202611', 'c': госномер, 'd': user_id, 'dn': имя}."""
    if f.get('m') and month_of(track) != f['m']:
        return False
    if f.get('c') and cars.get(str(track.id), '').replace(' ', '').upper() != f['c'].replace(' ', '').upper():
        return False
    if f.get('d') and str(track.user_id) != str(f['d']):
        return False
    return True


def describe(f):
    parts = [month_name(f['m'])] if f.get('m') else []
    parts += [f['c']] if f.get('c') else []
    parts += [f.get('dn') or 'водитель'] if f.get('d') else []
    return ' · '.join(parts)


async def get(state: FSMContext):
    return (await state.get_data()).get('zkf') or {}


async def screen(query: CallbackQuery, state: FSMContext):
    from handlers.admin.orders_ahead import edit_or_answer
    f = await get(state)
    m = InlineKeyboardMarkup(row_width=1)
    m.add(_btn(f'🗓 Месяц: {month_name(f.get("m"))}', 'zf_m'), _btn(f'🚚 Машина: {f.get("c") or "все"}', 'zf_c'),
          _btn(f'👤 Водитель: {f.get("dn") or "все"}', 'zf_d'))
    m.row(_btn('✅ Показать', 'zf_go'), _btn('✖️ Сбросить', 'zf_x'))
    await edit_or_answer(query.message, '🔎 Фильтр заказов', m, True)


async def pick(query: CallbackQuery, state: FSMContext, db):
    """Список вариантов: месяцы, машины или водители — только те, где есть заказы."""
    from handlers.admin.orders_ahead import edit_or_answer, sheet_cars
    from utils.db_query import get_all_tracks, get_rider_by_user_id
    kind = query.data[len('zf_'):]
    tracks = await get_all_tracks(db)
    m = InlineKeyboardMarkup(row_width=2)
    if kind == 'm':
        for ym in sorted({month_of(t) for t in tracks if month_of(t)}, reverse=True)[:12]:
            m.insert(_btn(month_name(ym), f'zfm_{ym}'))
        title = '🗓 Месяц:'
    elif kind == 'c':
        cars = await run(sheet_cars)
        for c in sorted({cars.get(str(t.id), '') for t in tracks} - {''})[:20]:
            m.insert(_btn(c, f'zfc_{c[:20]}'))
        title = '🚚 Машина:'
    else:
        for uid in sorted({t.user_id for t in tracks if t.user_id}):
            rider = await get_rider_by_user_id(db, uid)
            m.insert(_btn((rider.username if rider else str(uid))[:24], f'zfd_{uid}'))
        title = '👤 Водитель:'
    m.row(_btn('Все', f'zf{kind}_'), _btn('🔙 Назад', 'zf'))
    await edit_or_answer(query.message, title, m, True)


async def chosen(query: CallbackQuery, state: FSMContext):
    kind, value = query.data[2], query.data[4:]
    f = await get(state)
    f[kind] = value
    if kind == 'd':
        f['dn'] = next((b.text for row in query.message.reply_markup.inline_keyboard for b in row
                        if b.callback_data == query.data), '') if value else ''
    await state.update_data(zkf={k: v for k, v in f.items() if v})
    await screen(query, state)


async def go(query: CallbackQuery, state: FSMContext, db):
    from handlers.admin.orders_list import show_list
    if query.data == 'zf_x':
        await state.update_data(zkf={})
    await show_list(query.message, db, edit=True, flt=await get(state))


def register_orders_filter(dp, admin):
    dp.register_callback_query_handler(screen, lambda c: admin(c) and c.data == 'zf', state='*')
    dp.register_callback_query_handler(pick, lambda c: admin(c) and c.data in ('zf_m', 'zf_c', 'zf_d'), state='*')
    dp.register_callback_query_handler(chosen, lambda c: admin(c) and c.data[:4] in ('zfm_', 'zfc_', 'zfd_'), state='*')
    dp.register_callback_query_handler(go, lambda c: admin(c) and c.data in ('zf_go', 'zf_x'), state='*')
