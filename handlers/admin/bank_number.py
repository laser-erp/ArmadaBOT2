"""Номер счёта/акта (Евгений 25.11: продолжать с 77; вручную в банке тоже выставляют — номер подтверждает админ).
Перенесено из bank_docs.py без изменения логики."""
from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, Message

from utils import bank_store


def _btn(text, data):
    return InlineKeyboardButton(text=text, callback_data=data)


async def ask_number(message, state, term_code):
    """«Номер документа: 77 [✅ 77] [✏️ Другой]» — счета выставляют и вручную в банке, номер подтверждает админ."""
    from utils import bank_docs
    data = await state.get_data()
    known = bank_store.load('docs').get(data['bk_key'], {}).get('bill_no')
    await state.update_data(bk_term=term_code)
    if known:  # акт к уже выставленному счёту — тот же номер
        from handlers.admin.bank_docs import create
        await create(message, state, term_code, known)
        return
    no = bank_docs.suggest_number()
    m = InlineKeyboardMarkup(row_width=2).add(_btn(f'✅ №{no}', f'bkn_{no}'), _btn('✏️ Другой номер', 'bkn_edit'))
    await message.answer(f'Номер документа: {no}', reply_markup=m)


async def number_ok(query: CallbackQuery, state: FSMContext):
    await query.message.edit_reply_markup(reply_markup=None)
    from handlers.admin.bank_docs import create
    await create(query.message, state, (await state.get_data()).get('bk_term'), query.data[len('bkn_'):])


async def number_edit(query: CallbackQuery, state: FSMContext):
    await state.set_state('bk_number')
    await query.message.answer('Напишите номер документа, например 81.')


async def number_text(message: Message, state: FSMContext):
    no = ' '.join(message.text.split())[:20]
    await state.reset_state(with_data=False)
    from handlers.admin.bank_docs import create
    await create(message, state, (await state.get_data()).get('bk_term'), no)


def register_bank_number(dp: Dispatcher):
    dp.register_callback_query_handler(number_edit, lambda c: c.data == 'bkn_edit', state='*')
    dp.register_callback_query_handler(number_ok, lambda c: c.data.startswith('bkn_'), state='*')
    dp.register_message_handler(number_text, state='bk_number')
