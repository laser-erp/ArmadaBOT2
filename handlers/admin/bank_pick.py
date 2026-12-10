"""Откуда выставить счёт/акт (Евгений 25.11: «счёт можно сформировать до выгрузки и закрытия заказа, а также
перед началом — с некоторыми работаем по предоплате»): из карточки заявки, из «💳 Оплаты» → «➕», после расчёта."""
import os

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

import config
from utils import bank_store, zayavka_store as store


async def from_card(query: CallbackQuery, state: FSMContext):
    """«🧾 Счёт / акт» в карточке заявки — до отправки водителю, хоть до рейса."""
    from handlers.admin.bank_docs import menu
    zid = (await state.get_data()).get('zv')
    if not zid or not store.load(zid):
        await query.message.answer('Заявка устарела — перешлите файл ещё раз.')
        return
    await menu(query.message, zid)


def _has_bill(docs, zid, track_id):
    """7.12 (Евгений: «бот должен отслеживать, выставлены ли счета»): счёт по заявке есть, если он записан под её
    ключом, под «t<номер заказа>» (выставляли до привязки заявки) или заказ вошёл в общий счёт (group)."""
    keys = {zid} | ({f't{track_id}'} if track_id else set())
    for k, d in docs.items():
        if d.get('bill') and (k in keys or keys & set(d.get('group') or ())):
            return True
    return False


def pending_zid(inn):
    """9.12 (Евгений: «после карточки бот не предложил выставить счёт»): последняя заявка этого заказчика, ушедшая водителю
    или ставшая заказом, по которой счёта ещё нет. → zid или ''."""
    docs = bank_store.load('docs')
    try:
        names = sorted(os.listdir(store.BASE), reverse=True)
    except OSError:
        return ''
    for zid in names:
        meta = store.load(zid)
        f = meta.get('fields', {})
        if f.get('inn') != inn or meta.get('replaced_by') or not f.get('load'):
            continue
        if (meta.get('sent') or meta.get('queued') or meta.get('track_id')) and not _has_bill(docs, zid, meta.get('track_id')):
            return zid
    return ''


async def pick(query: CallbackQuery):
    """«➕ Выставить счёт / акт»: последние заявки, по которым документов ещё нет."""
    if query.from_user.id not in config.admin:
        return
    from utils.route_short import short
    docs = bank_store.load('docs')
    try:
        names = sorted(os.listdir(store.BASE), reverse=True)
    except OSError:
        names = []
    m = InlineKeyboardMarkup(row_width=1)
    n, seen = 0, set()
    # 25.11 (Евгений, скрин: повторы и «—»): только заявки, ушедшие водителю или ставшие заказом, без повторов
    # (одна строка на заказчика + дату + загрузку; приоритет — связанная с заказом), без нераспознанных
    items = [(zid, store.load(zid)) for zid in names]
    items.sort(key=lambda x: (not x[1].get('track_id'), not x[1].get('sent')))
    for zid, meta in items:
        f = meta.get('fields', {})
        if meta.get('replaced_by') or not (meta.get('sent') or meta.get('queued') or meta.get('track_id')):
            continue
        if not f.get('load') or _has_bill(docs, zid, meta.get('track_id')):  # 7.12: счёт мог быть под «t<заказ>»/общий
            continue
        dup = ((f.get('customer') or '').lower()[:30], f.get('date'), (f.get('load') or '').lower()[:30])
        if dup in seen:
            continue
        seen.add(dup)
        name = (f.get('customer') or '—').split(' ИНН')[0][:18]
        order = f' · №{meta["track_id"]}' if meta.get('track_id') else ''
        m.add(InlineKeyboardButton(text=f'{(f.get("date") or "")[:5]} · {name}{order} · {short(f.get("load") or "", 12)}',
                                   callback_data=f'bkz_{zid}'))
        n += 1
        if n == 8:
            break
    if not n:
        from keyboard.key_admin import admin_menu
        await query.message.answer('✅ По всем заявкам счета выставлены.', reply_markup=admin_menu())
        return
    m.add(InlineKeyboardButton(text='🔙 Назад', callback_data='menu_close'))  # 7.12 (Евгений): выход из списка
    await query.message.answer('По какой заявке выставить счёт? Здесь только те, где счёта ещё нет.', reply_markup=m)


async def picked(query: CallbackQuery):
    from handlers.admin.bank_docs import menu
    await menu(query.message, query.data[len('bkz_'):])


def register_bank_pick(dp: Dispatcher):
    dp.register_callback_query_handler(from_card, lambda c: c.data == 'bk_z', state='*')
    dp.register_callback_query_handler(pick, lambda c: c.data == 'bk_new', state='*')
    dp.register_callback_query_handler(picked, lambda c: c.data.startswith('bkz_'), state='*')
