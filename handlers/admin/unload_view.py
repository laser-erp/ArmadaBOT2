"""🚚 Факт разгрузки в админ-боте (15.12): полностью — по кнопке в карточке заказа, командой /razgruzka N
или из списка /razgruzka (последние заказы с фактом). В карточке заказа блок уже есть — здесь без обрезки замечаний
и с подсказкой, если шаги выгрузки пройдены не все."""
from aiogram import Dispatcher
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

import config
from utils.busy import run


def _kb(tid):
    return InlineKeyboardMarkup(row_width=1).add(
        InlineKeyboardButton(text=f'📦 Карточка заказа №{tid}', callback_data=f'oc_{tid}'))


async def view_text(track):
    from handlers.admin.order_card import _route
    from handlers.admin.orders_list import _who
    from utils import armada_order_pull as aop, unload_facts as uf, unload_sync, unload_text as ut
    who = await run(_who, track)
    route = await run(_route, track)
    head = f'📦 Заказ №{track.id} · {track.time or ""}' + (f' · {who}' if who else '')
    lines = [head]
    if route and route != '—':
        lines.append(f'Маршрут: {route}')
    lines.append(ut.admin_block(track.id, full=True))
    arm = aop.order(track.id)  # 28.12: факт из Армады (водитель мог отметить в /v)
    step = unload_sync.current_step(track.id, arm)
    has = uf.has_facts(track.id) or bool(arm.get('loaded') or arm.get('unload_arrived')
                                         or arm.get('cargo_handed') or arm.get('closed'))
    if not has:
        lines.append('Водитель ещё не отмечал выгрузку — данных нет.')
    elif step != 'close':
        lines.append(f'⚠️ Шаги выгрузки пройдены не все: следующий — «{uf.STEP_LABELS.get(step, step)}».')
    return '\n'.join(lines)


async def card_btn(query: CallbackQuery, db: AsyncSession):
    from utils.db_query import get_all_tracks_by_id
    tid = query.data[len('urf_'):]
    track = await get_all_tracks_by_id(db, int(tid)) if tid.isdigit() else None
    if not track:
        await query.message.answer(f'Заказ №{tid} не нашёл.')
        return
    await query.message.answer(await view_text(track), reply_markup=_kb(track.id))


async def cmd(message: Message, db: AsyncSession):
    args = (message.get_args() or '').strip().lstrip('№#')
    if args.isdigit():
        from utils.db_query import get_all_tracks_by_id
        track = await get_all_tracks_by_id(db, int(args))
        if not track:
            await message.answer(f'Заказ №{args} не нашёл.')
            return
        await message.answer(await view_text(track), reply_markup=_kb(track.id))
        return
    from utils.db_query import get_all_tracks
    from utils import unload_facts as uf
    tracks = sorted(await get_all_tracks(db), key=lambda t: t.id, reverse=True)
    with_facts = [t for t in tracks if uf.has_facts(t.id)][:10]
    if not with_facts:
        await message.answer('Факт разгрузки ещё ни по одному заказу не заполнен. Напишите номер заказа: /razgruzka 24')
        return
    m = InlineKeyboardMarkup(row_width=2)
    for t in with_facts:
        m.insert(InlineKeyboardButton(text=f'🚚 №{t.id} · {(t.time or "")[:5]}', callback_data=f'urf_{t.id}'))
    await message.answer('🚚 Факт разгрузки — выберите заказ (или /razgruzka N):', reply_markup=m)


def register_unload_view(dp: Dispatcher):
    admin = lambda x: x.from_user.id in config.admin  # noqa: E731
    dp.register_callback_query_handler(card_btn, lambda c: admin(c) and c.data.startswith('urf_'), state='*')
    dp.register_message_handler(cmd, admin, commands=['razgruzka'], state='*')
