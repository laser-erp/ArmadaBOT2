"""📎 Привязать заявку к заказу (11.12: Евгений — «мне каждый раз просить тебя заменить заявку в памяти бота?»).
Бывает, что заказ закрыт по одной заявке, а работа и цена — по другой (прислали новую, дешевле).
Кнопка в карточке заявки: выбрать заказ → эта заявка становится главной для него, прежняя отвязывается
и остаётся в истории. Печать пакетом, счёт/акт и карточка заказа берут главную заявку (zayavka_queue.for_track).
Суммы в таблице не трогаем — их админ вписывает при расчёте."""
from aiogram import Dispatcher
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy.ext.asyncio import AsyncSession

import config
from utils import zayavka_queue as zq
from utils import zayavka_store as store


def _btn(text, data):
    return InlineKeyboardButton(text=text, callback_data=data)


def _meta(state_data):
    zid = state_data.get('zv')
    return zid, (store.load(zid) if zid else {})


async def ask(query: CallbackQuery, state, db: AsyncSession):
    """«К какому заказу?» — последние пять заказов; текущий главный помечаем."""
    from utils.db_query import get_all_tracks
    from utils.route_short import short
    zid, meta = _meta(await state.get_data())
    if not meta:
        await query.message.answer('Заявка устарела — откройте её заново (/zayavki).')
        return
    tracks = sorted(await get_all_tracks(db), key=lambda t: t.id, reverse=True)[:5]
    m = InlineKeyboardMarkup(row_width=1)
    for t in tracks:
        main = (zq.for_track(t.id)[0] or '') == zid
        mark = '✅ ' if main else ''
        m.add(_btn(f'{mark}№{t.id} · {(t.time or "")[:5]} · {short(t.track)}', f'zvp_go_{t.id}'))
    m.add(_btn('🔙 Назад', 'menu_close'))
    await query.message.answer(f'К какому заказу привязать заявку {zid}?', reply_markup=m)


async def go(query: CallbackQuery, state):
    """Привязать заявку к заказу: прежнюю — отвязать (не удаляем)."""
    try:
        tid = int((query.data or '').split('_')[-1])
    except ValueError:
        await query.message.answer('Не понял заказ — откройте заявку заново (/zayavki).')
        return
    zid, meta = _meta(await state.get_data())
    if not meta:
        await query.message.answer('Заявка устарела — откройте её заново (/zayavki).')
        return
    old = [z for z, m in zq._all() if str(m.get('track_id') or '') == str(tid) and z != zid]
    for z in old:
        store.save(z, track_id=None)  # прежняя заявка остаётся в истории, просто не главная
    store.save(zid, track_id=str(tid), replaced_by=None)
    f = meta.get('fields') or {}
    price = f.get('price') or ''
    await query.message.answer(
        f'✅ Заявка {zid} привязана к заказу №{tid}.\n'
        f'Заказчик: {zq.customer_name(f) or "—"}' + (f', ставка: {price} ₽' if price else '') + '.\n'
        'Печать пакетом, счёт и акт возьмут эту заявку. Стоимость при расчёте впишите свою.')


def register_zayavka_link(dp: Dispatcher):
    admin = lambda x: x.from_user.id in config.admin  # noqa: E731
    dp.register_callback_query_handler(ask, lambda c: c.data == 'zv_link' and c.from_user.id in config.admin, state='*')
    dp.register_callback_query_handler(go, lambda c: c.data.startswith('zvp_go_') and c.from_user.id in config.admin,
                                       state='*')
