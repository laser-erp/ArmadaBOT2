"""Файлы к закрываемому заказу (Евгений 30.11: водитель сразу прислал фото, не нажав «Да», — бот промолчал).
Состояние 'ask_document' — после вопроса «Прикрепите фото или отправьте без файла?»."""
import os

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import Message

from keyboard.key_user import close_order

HINT = 'Пришлите фото или файл — или нажмите кнопку «Да» / «Нет» выше.'
HINT_WAIT = 'Пришлите фото или файл — или нажмите «Завершить заказ».'
ANSWER = 'Файл прикреплён. Можете прикрепить ещё или нажмите "Завершить заказ"'


def safe_name(message: Message):
    """Имя файла на диске: фото — <file_unique_id>.jpg, документ — <file_unique_id><расширение из file_name, иначе .bin>."""
    if message.content_type == 'photo':
        return message.photo[-1], f'{message.photo[-1].file_unique_id}.jpg'
    doc = message.document
    ext = os.path.splitext(os.path.basename((doc.file_name or '').replace('\\', '/')))[1].lower()
    if not ext[1:].isalnum() or len(ext) > 10:
        ext = '.bin'
    return doc, f'{doc.file_unique_id}{ext}'


async def save_attachment(message: Message, track_id):
    folder = f'files/{track_id}'
    os.makedirs(folder, exist_ok=True)
    obj, name = safe_name(message)
    path = f'{folder}/{name}'
    await obj.download(destination_file=path)
    if message.content_type == 'photo':  # 11.12: MAX присылает WEBP — пересохраняем настоящим JPEG
        from utils import driver_files
        driver_files.to_jpeg(path)
    return name


async def early_file(message: Message, state: FSMContext):
    """Файл пришёл сразу после вопроса — как будто нажали «Да»."""
    async with state.proxy() as data:
        track_id = data['track_id']
    await state.set_state('wait_document')
    await save_attachment(message, track_id)
    await message.answer(ANSWER, reply_markup=close_order(track_id))  # 16.12: кнопки привязаны к заказу


async def hint(message: Message, state: FSMContext):
    if (message.text or '').startswith('/'):
        return  # команды меню (/start, /help…) обрабатывают свои хендлеры
    await message.answer(HINT_WAIT if await state.get_state() == 'wait_document' else HINT)


def register_order_files(dp: Dispatcher):
    dp.register_message_handler(early_file, state='ask_document', content_types=['document', 'photo'])
    dp.register_message_handler(hint, state=['ask_document', 'wait_document'], content_types=['text'])
