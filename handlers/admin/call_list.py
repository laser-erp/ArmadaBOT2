"""📞 Кому позвонить: раз в неделю (пн 10:40) и по /zvonki. У каждой карточки — «✅ Позвонил» (не напоминаем 14 дней) и «🚫 Не звонить»."""
import datetime
import logging

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import config
from utils import bank_store, call_list as cl
from utils.busy import run


def _load():
    """→ (кандидаты, {ключ: (телефон, почта, источник)}) — читаем «Основную таблицу», «Контакты», «Заказчики»."""
    from gs.customers import same
    from gs.gs import _book
    from gs.sheets import ws as sheet_ws, main as sheet_main
    book = _book()
    rows = sheet_main(book).get_all_values()
    try:
        contacts = sheet_ws(book, 'Контакты').get_all_values()[1:]
    except Exception:
        contacts = []
    try:
        customers = sheet_ws(book, 'Заказчики').get_all_values()
    except Exception:
        customers = [[]]
    groups = cl.group(cl.orders(rows), same)
    out = cl.candidates(groups)
    return out, {cl.key(c['name']): cl.contact(c['name'], contacts, customers, same) for c in out}


def card(c, info):
    k = cl.key(c['name'])
    m = InlineKeyboardMarkup(row_width=2).add(InlineKeyboardButton('✅ Позвонил', callback_data=f'cl_ok_{k}'),
                                              InlineKeyboardButton('🚫 Не звонить', callback_data=f'cl_no_{k}'))
    return cl.line(c, *info), m


async def send(bot, chat_ids, head='📞 Кому позвонить на этой неделе — давно не заказывали:'):
    items, info = await run(_load)
    if not items:
        for a in chat_ids:
            await bot.send_message(a, '📞 Все, кому можно позвонить, уже в работе или заказывали недавно.')
        return 0
    for a in chat_ids:
        await bot.send_message(a, head)
        for c in items:
            text, m = card(c, info[cl.key(c['name'])])
            await bot.send_message(a, text, reply_markup=m)
    return len(items)


async def job(bot):
    try:
        await send(bot, list(config.admin))
    except Exception:
        logging.exception('Кому позвонить')


async def cmd(message: Message):
    if message.from_user.id not in config.admin:
        return
    await send(message.bot, [message.chat.id], '📞 Кому позвонить:')


async def press(query: CallbackQuery, state: FSMContext):
    if query.from_user.id not in config.admin:
        return
    _, act, k = query.data.split('_', 2)
    st = bank_store.load('call_list') or {}
    if act == 'no':
        st[k] = {'no': True}
        text = '🚫 Больше не напоминаю.'
    else:
        st[k] = {'until': (datetime.date.today() + datetime.timedelta(days=cl.SNOOZE)).isoformat(),
                 'called': datetime.date.today().isoformat()}
        text = f'✅ Отмечено. Следующее напоминание не раньше, чем через {cl.SNOOZE} дн.'
    bank_store.save('call_list', st)
    try:
        await query.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    await query.message.answer(text)
    try:
        await query.answer()
    except Exception:
        pass


def register_call_list(dp: Dispatcher):
    dp.register_message_handler(cmd, commands=['zvonki'], state='*')
    dp.register_callback_query_handler(press, lambda c: c.data.startswith(('cl_ok_', 'cl_no_')), state='*')
