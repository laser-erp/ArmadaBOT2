"""«🚫 Открыл смену по ошибке» (водитель, сразу после открытия) и «🚫 Закрыть смену водителя» (админ, «👥 Водители и
машины») — Евгений 7.12. Без одометра и топлива, путевой лист аннулируется (utils/shift_cancel)."""
from aiogram import Dispatcher
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy.ext.asyncio import AsyncSession

import config
from utils import shift_cancel as sc

BTN = InlineKeyboardButton(text='🚫 Открыл смену по ошибке', callback_data='shc_me')


def _done(no):
    return 'Смена закрыта без пробега и топлива' + (f', путевой лист № {no} аннулирован (не печатайте его).' if no else '.')


async def me(query: CallbackQuery, db: AsyncSession):
    from utils.db_query import get_rider_by_user_id
    from utils.service import choose_menu
    uid = query.from_user.id
    rider = await get_rider_by_user_id(db, uid)
    if not rider or not rider.status:
        await query.message.answer('Смена уже закрыта.')
        return
    if not sc.can_self_cancel(uid):
        await query.message.answer('Вы уже выехали — так отменить нельзя. Закройте смену как обычно или попросите '
                                   'администратора закрыть её.')
        return
    no = await sc.cancel(db, Dispatcher.get_current(), uid, 'открыта по ошибке (водитель)')
    try:
        await query.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    await query.message.answer('✅ ' + _done(no), reply_markup=await choose_menu(uid, db))
    for a in config.admin:
        if a != uid:
            await query.bot.send_message(a, f'🚫 {rider.username}: смена открыта по ошибке — закрыта без пробега'
                                            + (f', путевой лист № {no} аннулирован.' if no else '.'))


async def pick(query: CallbackQuery, db: AsyncSession):
    """Админ: водители с открытой сменой."""
    if query.from_user.id not in config.admin:
        return
    from utils.db_query import get_users
    open_ = [r for r in await get_users(db) if r.status]
    if not open_:
        await query.message.answer('Открытых смен нет.')
        return
    m = InlineKeyboardMarkup(row_width=1).add(*[InlineKeyboardButton(text=f'🚫 {r.username}', callback_data=f'shc_a_{r.user_id}')
                                                for r in open_])
    m.add(InlineKeyboardButton(text='🔙 Назад', callback_data='menu_close'))
    await query.message.answer('Чью смену закрыть без пробега (открыта по ошибке)?', reply_markup=m)


async def by_admin(query: CallbackQuery, db: AsyncSession):
    if query.from_user.id not in config.admin:
        return
    from utils.db_query import get_rider_by_user_id
    uid = int(query.data.split('_')[-1])
    rider = await get_rider_by_user_id(db, uid)
    no = await sc.cancel(db, Dispatcher.get_current(), uid, 'открыта по ошибке (закрыл админ)')
    await query.message.answer(f'✅ {rider.username if rider else uid}: ' + _done(no))
    if uid != query.from_user.id:
        from utils.service import choose_menu
        await query.bot.send_message(uid, 'Администратор закрыл вашу смену (открыта по ошибке). ' + _done(no),
                                     reply_markup=await choose_menu(uid, db))


def register_shift_cancel(dp: Dispatcher):
    dp.register_callback_query_handler(me, lambda c: c.data == 'shc_me', state='*')
    dp.register_callback_query_handler(pick, lambda c: c.data == 'shc_pick', state='*')
    dp.register_callback_query_handler(by_admin, lambda c: c.data.startswith('shc_a_'), state='*')
