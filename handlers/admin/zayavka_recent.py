"""🗂 Последние заявки (Евгений 3.12: «заявка пришла мне в MAX, а в Telegram её нет — как её там подписать?»).
Карточка заявки приходит в тот мессенджер, где вы сейчас. Здесь — список последних заявок: нажали — та же карточка
(водитель, ✍️ Подписать, 🧾 Счёт / акт) приходит туда, где нажали. Команда /zayavki или кнопка под «📄 Заявка»."""
import os

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, Message
from sqlalchemy.ext.asyncio import AsyncSession

import config
from utils import zayavka_store as store

N = 8


def _btn(text, data):
    return InlineKeyboardButton(text=text, callback_data=data)


def _key(f):
    """Одна и та же заявка пришла/прочитана несколько раз: ИНН + дата + цена + начало адреса погрузки."""
    if not f.get('inn'):
        return None
    return (f.get('inn'), str(f.get('date') or '')[:10], f.get('price'), str(f.get('load') or '')[:20].lower())


def recent(n=N):
    """→ [(zid, meta)] — последние распознанные заявки, без заменённых новыми. 8.12 (Евгений, дубли №17): у заказа или
    у одной и той же заявки несколько записей — показываем последнюю (старые версии не удаляем, только не показываем)."""
    try:
        names = sorted(os.listdir(store.BASE), reverse=True)
    except OSError:
        return []
    out, seen = [], set()
    for zid in names:
        meta = store.load(zid)
        f = meta.get('fields') or {}
        if meta.get('replaced_by') or not (f.get('load') or f.get('unload') or f.get('customer')):
            continue
        keys = {k for k in (('order', str(meta['track_id'])) if meta.get('track_id') else None, _key(f)) if k}
        if keys & seen:
            continue
        seen |= keys
        out.append((zid, meta))
        if len(out) >= n:
            break
    return out


def label(meta):
    """«✍️ №21 · 07.12 · ИП Мирончук · Большевиков» — номер заказа первым (Евгений 8.12: «чтобы путаницы не было»)."""
    f = meta.get('fields') or {}
    sign = '✍️ ' if meta.get('signed') or meta.get('sign_sent') else ''
    num = f'№{meta["track_id"]} · ' if meta.get('track_id') else ''
    try:
        from utils.org_short import short
        import re
        who = re.sub(r'^(ИП\s+[А-ЯЁ][а-яё-]+)(?:\s+[А-ЯЁ][а-яё]+){1,2}$', r'\1', short(f.get('customer') or ''))
    except Exception:
        who = f.get('customer') or ''
    return f'{sign}{num}{str(f.get("date") or "—")[:5]} · {(who or "—")[:16]} · {(f.get("load") or "—")[:14]}'


def _who(f):
    try:
        import re
        from utils.org_short import short
        return re.sub(r'^(ИП\s+[А-ЯЁ][а-яё-]+)(?:\s+[А-ЯЁ][а-яё]+){1,2}$', r'\1', short(f.get('customer') or ''))
    except Exception:
        return f.get('customer') or ''


def line(meta):
    """Строка списка в тексте: «✍️ №20 · 04.12 · ИП Мирончук» и ниже маршрут."""
    f = meta.get('fields') or {}
    sign = '✍️ ' if meta.get('signed') or meta.get('sign_sent') else ''
    num = f'№{meta["track_id"]} · ' if meta.get('track_id') else ''
    route = ' → '.join(x[:32] for x in (f.get('load'), f.get('unload')) if x)
    return f'{sign}{num}{str(f.get("date") or "—")[:5]} · {_who(f) or "—"}' + (f'\n{route}' if route else '')


def short_btn(meta):
    f = meta.get('fields') or {}
    sign = '✍️ ' if meta.get('signed') or meta.get('sign_sent') else ''
    return sign + (f'№{meta["track_id"]}' if meta.get('track_id') else str(f.get('date') or '—')[:5])


async def show_list(message: Message):
    items = recent()
    if not items:
        await message.answer('Заявок пока нет.')
        return
    m = InlineKeyboardMarkup(row_width=3)  # 8.12: список — в тексте (переносится), на кнопках — короткие номера (по 3: «✍️ №20» влезает)
    btns = [_btn(short_btn(meta), f'zvl_{zid}') for zid, meta in items]
    for i in range(0, len(btns), 3):
        m.row(*btns[i:i + 3])
    m.add(_btn('🔙 Назад', 'menu_close'))
    text = '🗂 Последние заявки — нажмите номер:\n\n' + '\n\n'.join(line(meta) for _, meta in items) \
        + '\n\n✍️ — подписана с нашей стороны'
    await message.answer(text, reply_markup=m)


async def list_cmd(message: Message, state: FSMContext):
    await state.reset_state(with_data=False)
    await show_list(message)


async def list_btn(query: CallbackQuery):
    await query.answer()
    await show_list(query.message)


async def open_card(query: CallbackQuery, state: FSMContext, db: AsyncSession):
    from handlers.admin.zayavka import summary
    from middlewares.zv_tag import tag
    from utils.db_query import get_users
    zid = query.data[len('zvl_'):]
    meta = store.load(zid)
    await query.answer()
    if not meta:
        await query.message.answer('Эта заявка не нашлась.')
        return
    await state.update_data(zv=zid)
    m = InlineKeyboardMarkup(row_width=2)
    if not meta.get('track_id'):  # заказа ещё нет — можно выбрать водителя
        m.add(*[_btn(f'👤 {r.username}', f'zv_r_{r.user_id}') for r in await get_users(db)])
    m.row(_btn('✍️ Подписать заявку', 'zv_sign'), _btn('🧾 Счёт / акт', 'bk_z'))
    m.row(_btn('📎 К заказу', 'zv_link'))  # 11.12: привязать заявку к заказу (печать пакетом)
    m.add(_btn('🔙 Назад', 'menu_close'))
    await query.message.answer(summary(meta), reply_markup=tag(m, zid))


def register_zayavka_recent(dp: Dispatcher):
    admin = lambda x: x.from_user.id in config.admin  # noqa: E731
    dp.register_message_handler(list_cmd, admin, commands=['zayavki'], state='*')
    dp.register_callback_query_handler(list_btn, lambda c: c.data == 'zvl_list' and c.from_user.id in config.admin, state='*')
    dp.register_callback_query_handler(open_card, lambda c: c.data.startswith('zvl_') and c.data != 'zvl_list'
                                       and c.from_user.id in config.admin, state='*')
