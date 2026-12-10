"""✉️ Подпись в письме (Евгений 26.11): посмотреть и поменять текст под письмами со счётом и ответами заказчику."""
from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, Message

import config
from utils import mail_sign


async def show(query: CallbackQuery):
    if query.from_user.id not in config.admin:
        return
    m = InlineKeyboardMarkup(row_width=1).add(
        InlineKeyboardButton(text='✏️ Изменить', callback_data='msign_edit'),
        InlineKeyboardButton(text='↩️ Как было по умолчанию', callback_data='msign_reset'))
    await query.message.answer('✉️ Подпись под письмами заказчикам сейчас такая:\n\n' + mail_sign.text(), reply_markup=m)


async def edit(query: CallbackQuery, state: FSMContext):
    await state.set_state('msign_wait')
    await query.message.answer('Пришлите подпись целиком, каждая строка — с новой строки. Например:\n\n'
                               'С уважением,\nИванов Евгений, директор\nООО «Армада»\n+7 900 000-00-00\nbuh@armada.sx')


async def got(message: Message, state: FSMContext):
    mail_sign.save(message.text)
    await state.reset_state(with_data=False)
    await message.answer('✅ Подпись сохранена:\n\n' + mail_sign.text())


async def reset(query: CallbackQuery):
    mail_sign.save('')
    await query.message.answer('✅ Подпись по умолчанию:\n\n' + mail_sign.text())


def register_mail_sign(dp: Dispatcher):
    dp.register_callback_query_handler(show, lambda c: c.data == 'msign_menu', state='*')
    dp.register_callback_query_handler(edit, lambda c: c.data == 'msign_edit', state='*')
    dp.register_callback_query_handler(reset, lambda c: c.data == 'msign_reset', state='*')
    dp.register_message_handler(got, state='msign_wait')
