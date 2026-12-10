"""🐞 Заметка для Claude (Евгений 26.11): админ пишет текст, шлёт скриншоты/файлы/пересылает сообщения — сколько
угодно сообщений, потом «✅ Отправить». Всё — одной строкой в лист «Заметки для Claude» (gs/notes.py),
скриншоты — на Диск. Claude читает лист и пишет ответ в столбец «Ответ Claude»."""
import logging
import os
import tempfile

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, Message

import config
from utils.busy import run

DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'files', 'notes')


def _kb():
    return InlineKeyboardMarkup().row(InlineKeyboardButton(text='✅ Отправить Claude', callback_data='nt_send'),
                                      InlineKeyboardButton(text='🚫 Отмена', callback_data='nt_x'))


async def start(query_or_msg, state: FSMContext):
    msg = getattr(query_or_msg, 'message', None) or query_or_msg
    if query_or_msg.from_user.id not in config.admin:
        return
    await state.set_state('nt_wait')
    await state.update_data(nt_text=[], nt_files=[])
    await msg.answer('🐞 Опишите, что не так: текстом, скриншотами, файлами, можно переслать сообщения бота. '
                     'Сколько угодно сообщений, потом «✅ Отправить Claude».', reply_markup=_kb())


async def got(message: Message, state: FSMContext):
    data = await state.get_data()
    texts, files = data.get('nt_text', []), data.get('nt_files', [])
    text = message.text or message.caption or ''
    if message.forward_date:
        text = '[переслано] ' + text
    if text:
        texts.append(text)
    item = message.photo[-1] if message.photo else message.document
    if item:
        os.makedirs(DIR, exist_ok=True)
        name = (message.document.file_name if message.document else '') or f'screen_{len(files) + 1}.jpg'
        path = os.path.join(DIR, f'{message.message_id}_{name}')
        await item.download(destination_file=path)
        files.append(path)
    await state.update_data(nt_text=texts, nt_files=files)
    await message.answer(f'Принял ({len(texts)} текст., {len(files)} файл.). Ещё или «✅ Отправить Claude».',
                         reply_markup=_kb())


def _save(texts, files):
    from gs import notes
    links = []
    for path in files:
        try:
            links.append(notes.upload(path))
        except Exception:
            logging.exception('Заметка: не загрузили на Диск %s', path)
            links.append('на сервере: ' + path)
    return notes.add('\n\n'.join(texts) or '(только файлы)', links)


async def send(query: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    texts, files = data.get('nt_text', []), data.get('nt_files', [])
    await state.reset_state(with_data=False)
    await query.message.edit_reply_markup(reply_markup=None)
    if not texts and not files:
        await query.message.answer('Пусто — ничего не отправил.')
        return
    try:
        row = await run(_save, texts, files)
    except Exception as e:
        logging.exception('Заметка для Claude')
        await query.message.answer(f'❌ Не записал в таблицу: {str(e)[:150]}')
        return
    await query.message.answer(f'✅ Передал Claude (лист «Заметки для Claude», строка {row}). '
                               'Ответ будет там же, в столбце «Ответ Claude».')


async def cancel(query: CallbackQuery, state: FSMContext):
    await state.reset_state(with_data=False)
    await query.message.answer('Заметку не отправил.')


def register_notes(dp: Dispatcher):
    dp.register_callback_query_handler(start, lambda c: c.data == 'nt_new', state='*')
    dp.register_message_handler(start, lambda m: m.from_user.id in config.admin, commands=['bug', 'note'], state='*')
    dp.register_message_handler(got, state='nt_wait', content_types=['text', 'photo', 'document'])
    dp.register_callback_query_handler(send, lambda c: c.data == 'nt_send', state='*')
    dp.register_callback_query_handler(cancel, lambda c: c.data == 'nt_x', state='*')
