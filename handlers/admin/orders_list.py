"""📦 Заказы (Евгений 1.12: «где мне искать заказы в боте? Ты так и не сказал»). Кнопка в админ-панели и /zakazy:
последние заказы → карточка заказа с кнопками: документы заказчику, счёт/акт, письмо с оригиналами, печать.
Номера помнить не нужно (раньше были только команды с номером: /pismo 16, /pechat 16, /docs 16)."""
from aiogram import Dispatcher
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, Message

import config
from utils.busy import run

STATUS = {'active': 'в пути', 'unpay': 'закрыт, не рассчитан', 'payment': 'рассчитан'}


def _btn(t, d):
    return InlineKeyboardButton(text=t, callback_data=d)


def _short(s, n=28):
    s = ' '.join(str(s or '').split())
    return s if len(s) <= n else s[:n - 1] + '…'


def _who_at(track):
    """(заказчик, время загрузки) заказа — по его заявке."""
    from utils import zayavka_queue as zq
    from handlers.admin.orders_ahead import track_at
    meta = zq.for_track(track.id)[1] or {}
    from handlers.admin.orders_ahead import sheet_names
    from utils.org_short import short
    who = zq.customer_name(meta.get('fields') or {}) or short(sheet_names().get(str(track.id), '')) or track.customer
    return who or '', track_at(track, meta)


def _who(track):
    return _who_at(track)[0]


PAGE = 8
LEGEND = '🚚 в пути · 🧮 рассчитать · 🧾 нужен счёт · 💳 ждём оплату · ✅ оплачен'


def icon(track, docs, paid=()):
    """7.12 (Евгений: «список совсем не удобен») — что с заказом, одним значком."""
    from utils import bank_docs
    if track.status == 'active':
        return '🚚'
    if track.status == 'unpay':
        return '🧮'
    d = docs.get(bank_docs.key_for(None, track.id)) or {}
    if not d.get('bill'):
        return '✅' if str(track.id) in paid else '🧾'  # 7.12: оплачен без счёта (на карту, наличные) — счёт не нужен
    return '✅' if d.get('status') == 'paid' else '💳'


def who_short(who):
    """«ИП Мирончук Константин Олегович» → «ИП Мирончук»; «Общество с ограниченной… «Ракета»» → «ООО «Ракета»»."""
    import re
    from utils.org_short import short
    s = short(who or '')
    return re.sub(r'^(ИП\s+[А-ЯЁ][а-яё-]+)(?:\s+[А-ЯЁ][а-яё]+){1,2}$', r'\1', s)


async def show_list(message, db, edit=False, flt=None, page=0, todo=False):
    from utils.db_query import get_all_tracks
    from handlers.admin.orders_ahead import ahead, label, zv_at, sheet_cars
    from handlers.admin import orders_filter as of
    tracks = sorted(await get_all_tracks(db), key=lambda t: t.id, reverse=True)
    if flt:  # 2.12: 🔎 фильтр — все заказы месяца / машины / водителя
        cars = await run(sheet_cars) if flt.get('c') else {}
        tracks = [t for t in tracks if of.match(t, flt, cars)][:40]
        items = []
    else:
        tracks = tracks[:60]  # 7.12: по страницам — можно больше
        items = [(zv_at(meta), 0, _btn(label(meta), f'oz_{zid}')) for zid, meta in await run(ahead)]
    from utils import bank_store
    docs = bank_store.load('docs')
    try:
        from utils.orders_paid import paid_ids
        paid = await run(paid_ids)
    except Exception:
        import logging
        logging.exception('Заказы: оплаченные без счёта')
        paid = set()
    if todo:  # 7.12: «❗ Требуют действий» — рассчитать, выставить счёт, ждём оплату
        from utils.orders_paid import is_test
        tracks, items = [t for t in tracks if icon(t, docs, paid) in ('🧮', '🧾', '💳') and not is_test(t)], []
    for t in tracks:
        who, at = await run(_who_at, t)
        when = at.strftime('%d.%m') if at.year > 1 else (t.time or '')[:5]  # Евгений 2.12: без времени (порядок — по нему)
        items.append((at, t.id, _btn(f'{icon(t, docs, paid)} №{t.id} · {when} · {_short(who_short(who) or t.track, 30)}', f'oc_{t.id}')))
    from handlers.admin.orders_ahead import TITLE, edit_or_answer
    m = InlineKeyboardMarkup(row_width=2)
    m.row(_btn('🔎 Фильтр' + (f': {of.describe(flt)}' if flt else ''), 'zf'), _btn('🔙 Назад', 'menu_close'))  # 7.12: «Назад» сверху
    m.row(_btn('📋 Все' if todo else '❗ Требуют действий', 'zl_0_0' if todo else 'zl_0_1'))
    # Евгений 1.12: «ранние — это в течение дня»: дни — от последнего (завтра, сегодня, вчера…), внутри дня — по возрастанию
    ordered = [b for _, _, b in sorted(sorted(items, key=lambda x: (x[0], x[1]), reverse=True),
                                       key=lambda x: (-x[0].toordinal(), x[0].time(), x[1]))]
    pages = max(1, (len(ordered) + PAGE - 1) // PAGE)
    page = min(max(page, 0), pages - 1)
    for b in ordered[page * PAGE:(page + 1) * PAGE]:
        m.row(b)
    nav = ([_btn('◀️ Новее', f'zl_{page - 1}_{int(todo)}')] if page else []) + \
        ([_btn('Раньше ▶️', f'zl_{page + 1}_{int(todo)}')] if page < pages - 1 else [])
    if nav:
        m.row(*nav)
    title = (TITLE + (' · требуют действий' if todo else '') + (f' · {of.describe(flt)}' if flt else '')
             + f' — {len(ordered)}' + (f', стр. {page + 1} из {pages}' if pages > 1 else '') + '\n' + LEGEND)
    if not items:
        title += '\nЗаказов нет.'
    await edit_or_answer(message, title, m, edit)


def _route(track):
    """2.12: полный маршрут из заявки (загрузка → выгрузка), иначе как записан в заказе."""
    try:
        from utils import order_info
        return order_info.route(order_info.fields_for(track.id)) or track.track or '—'
    except Exception:
        return track.track or '—'


def card_text(track, who):
    from utils import bank_docs, bank_store
    from utils import pochta_otpravka as po, trip_state
    doc = bank_store.load('docs').get(bank_docs.key_for(track_id=track.id), {})
    let = po.letter(f'armada-{track.id}') if po.ready() else {}
    rows = [f'📦 Заказ №{track.id} · {track.time or ""} · {STATUS.get(track.status, track.status or "")}',
            f'Заказчик: {who or "—"}', f'Маршрут: {_route(track)}']
    try:  # 7.12: логист из подписи письма с заявкой
        from utils import zayavka_queue as zq
        c = (zq.for_track(track.id)[1] or {}).get('mail_contact')
        if c:
            rows.append(f'Логист: {c}')
    except Exception:
        pass
    return '\n'.join(rows + trip_state.lines(trip_state.state(track.id), doc, let))  # 2.12: наличные, трек с чека


async def show_card(message, db, tid, edit=False):
    from utils import bank_docs
    from utils.db_query import get_all_tracks_by_id
    track = await get_all_tracks_by_id(db, int(tid))
    if not track:
        await message.answer(f'Заказ №{tid} не нашёл.')
        return
    who = await run(_who, track)
    key = await run(bank_docs.key_for, None, track.id)
    m = InlineKeyboardMarkup(row_width=2)
    m.row(_btn('📤 Документы заказчику', f'odoc_{tid}'), _btn('🧾 Счёт / акт', f'bkz_{key}'))
    m.row(_btn('📮 Письмо с оригиналами', f'pl_{tid}'), _btn('🖨 Печать', f'prn_{tid}'))
    from handlers.admin.orders_ahead import BACK, edit_or_answer
    m.add(_btn(BACK, 'orders_back'))
    await edit_or_answer(message, await run(card_text, track, who), m, edit)


async def list_btn(query: CallbackQuery, db, state):
    await state.update_data(zkf={})  # из админ-панели — без фильтра
    await show_list(query.message, db)


async def page_btn(query: CallbackQuery, db, state):
    from handlers.admin.orders_filter import get
    _, page, todo = query.data.split('_')
    await show_list(query.message, db, edit=True, flt=await get(state), page=int(page), todo=todo == '1')


async def list_cmd(message: Message, db):
    await show_list(message, db)


async def card_btn(query: CallbackQuery, db):
    await show_card(query.message, db, query.data[len('oc_'):], edit=True)


async def back_btn(query: CallbackQuery, db, state):
    """Назад из заказа — то же сообщение снова становится списком, с тем же фильтром (Евгений 2.12)."""
    from handlers.admin.orders_filter import get
    await show_list(query.message, db, edit=True, flt=await get(state))


async def card_cmd(message: Message, db):
    tid = (message.get_args() or '').strip().lstrip('№')
    if tid.isdigit():
        await show_card(message, db, tid)
    else:
        await show_list(message, db)


def register_orders_list(dp: Dispatcher):
    admin = lambda x: x.from_user.id in config.admin  # noqa: E731
    dp.register_callback_query_handler(list_btn, lambda c: admin(c) and c.data == 'orders_list', state='*')
    dp.register_callback_query_handler(card_btn, lambda c: admin(c) and c.data.startswith('oc_'), state='*')
    dp.register_callback_query_handler(back_btn, lambda c: admin(c) and c.data == 'orders_back', state='*')
    dp.register_callback_query_handler(page_btn, lambda c: admin(c) and c.data.startswith('zl_'), state='*')
    from handlers.admin.orders_filter import register_orders_filter
    register_orders_filter(dp, admin)
    from handlers.admin.orders_ahead import card as ahead_card
    dp.register_callback_query_handler(ahead_card, lambda c: admin(c) and c.data.startswith('oz_'), state='*')
    dp.register_message_handler(list_cmd, admin, commands=['zakazy'], state='*')
    dp.register_message_handler(card_cmd, admin, commands=['zakaz'], state='*')
