"""📎 Сканы ТрН к письму с документами (Евгений 26.11, образец письма: «📎 Транспортная накладная (ЭТрН) №…»).
«Куда отправить» → «📎 Приложить ТрН / сканы» → фото/файлы → «✅ Готово» → снова «Куда отправить»."""
import os

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, Message

DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'files', 'mail_out')


async def ask(query: CallbackQuery, state: FSMContext):
    key = query.data[len('bkms_'):]
    await state.update_data(bkm_key=key)
    await state.set_state('bkm_scan')
    await query.message.answer('Пришлите сканы или фото ТрН (можно несколько, файлом или фото). '
                               'Когда всё — нажмите «✅ Готово».', reply_markup=_done(key))


def _done(key):
    return InlineKeyboardMarkup().add(InlineKeyboardButton(text='✅ Готово', callback_data=f'bkmsd_{key}'))


async def got(message: Message, state: FSMContext):
    data = await state.get_data()
    key = data.get('bkm_key')
    if message.photo:
        item, ext = message.photo[-1], '.jpg'
    elif message.document:
        item, ext = message.document, (os.path.splitext(message.document.file_name or '')[1].lower() or '.pdf')
    else:
        await message.answer('Пришлите фото или файл. Когда всё — «✅ Готово».')
        return
    scans = data.get('bkm_scans', {})
    folder = os.path.join(DIR, key)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f'{len(scans.get(key, [])) + 1}{ext}')
    await item.download(destination_file=path)
    scans[key] = scans.get(key, []) + [path]
    await state.update_data(bkm_scans=scans)
    await message.answer(f'📎 Принял ({len(scans[key])}). Ещё или «✅ Готово».', reply_markup=_done(key))


async def done(query: CallbackQuery, state: FSMContext):
    from handlers.admin.bank_mail import mail
    await state.reset_state(with_data=False)
    query.data = 'bkm_' + query.data[len('bkmsd_'):]
    await mail(query, state)


def register_bank_scans(dp: Dispatcher):
    dp.register_callback_query_handler(ask, lambda c: c.data.startswith('bkms_'), state='*')
    dp.register_callback_query_handler(done, lambda c: c.data.startswith('bkmsd_'), state='*')
    dp.register_message_handler(got, state='bkm_scan', content_types=['photo', 'document', 'text'])
