"""Реквизиты заказчика для счёта: не хватает — вставить текстом или прислать карточку предприятия файлом (25.11)."""
from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, Message

from utils import bank_store
from utils.busy import run


async def req_paste(query: CallbackQuery, state: FSMContext):
    await state.set_state('bk_req')
    await query.message.answer('Вставьте реквизиты заказчика одним сообщением: р/с, БИК, к/с, банк, юр. адрес, КПП.')


async def _file_text(message):
    import os, tempfile
    from utils.zayavka_text import extract
    if not (message.document or message.photo):
        return ''
    ext = os.path.splitext(message.document.file_name or '')[1].lower() if message.document else '.jpg'
    path = os.path.join(tempfile.mkdtemp(), 'card' + (ext or '.bin'))
    await (message.document or message.photo[-1]).download(destination_file=path)
    try:
        return (await run(extract, path))[0]
    except Exception:
        return ''


async def req_skip(query: CallbackQuery, state: FSMContext):
    await state.update_data(bk_req_ok=True)
    from handlers.admin.bank_docs import _next
    await _next(query.message, state)


async def got_req(message: Message, state: FSMContext):
    from utils import bank_docs, requisites
    info = await run(bank_docs.gather, (await state.get_data())['bk_key'])
    text = message.text or await _file_text(message)  # 25.11: карточку можно прислать файлом
    found = requisites.parse(text or '', info['inn'])
    if not found:
        await message.answer('Не нашёл реквизитов в тексте. Пришлите ещё раз (р/с 20 цифр, БИК, адрес).')
        return
    old = bank_store.client(info['inn']).get('req', {})
    bank_store.save_client(info['inn'], req={**old, **found})
    await state.reset_state(with_data=False)
    await message.answer('Записал: ' + ', '.join(f'{k}: {v}' for k, v in found.items())[:900])
    from handlers.admin.bank_docs import _next
    await _next(message, state)


def register_bank_req(dp: Dispatcher):
    dp.register_callback_query_handler(req_paste, lambda c: c.data == 'bkr_paste', state='*')
    dp.register_callback_query_handler(req_skip, lambda c: c.data == 'bkr_skip', state='*')
    dp.register_message_handler(got_req, state='bk_req', content_types=['text', 'document', 'photo'])
