"""Сейф от дубля счёта (utils/doc_dup): перед выставлением — тот же заказчик, сумма, дата и маршрут уже выставлены? → предупреждение:
«Всё равно выставить» / «Не нужно»."""
from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

import config
from utils.busy import run


async def guard(message, state, key, kind):
    """True — предупредили (дальше не идём, ждём решения)."""
    from utils import bank_docs, doc_dup
    if (await state.get_data()).get('bk_dup_ok') == key:
        return False  # админ уже подтвердил для этого ключа
    info = await run(bank_docs.gather, key)
    dups = await run(doc_dup.similar, key, info, kind)
    if not dups:
        return False
    m = InlineKeyboardMarkup(row_width=1).add(InlineKeyboardButton(text='✅ Всё равно выставить', callback_data='bkdup_ok'),
                                              InlineKeyboardButton(text='🚫 Не нужно', callback_data='bk_no'))
    await message.answer(doc_dup.text(dups, info), reply_markup=m)
    return True


async def ok(query: CallbackQuery, state: FSMContext):
    if query.from_user.id not in config.admin:
        return
    key = (await state.get_data()).get('bk_key')
    if not key:
        await query.message.answer('Устарело — нажмите «🧾 Счёт / акт» ещё раз.')
        return
    await state.update_data(bk_dup_ok=key)
    await query.message.edit_reply_markup(reply_markup=None)
    from handlers.admin.bank_docs import _next
    from handlers.admin.bank_group import ask
    if await ask(query.message, state):
        return
    await _next(query.message, state)


def register_bank_dup(dp: Dispatcher):
    dp.register_callback_query_handler(ok, lambda c: c.data == 'bkdup_ok', state='*')
