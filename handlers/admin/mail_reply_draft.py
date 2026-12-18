"""Черновик ответа заказчику: текст/файлы не уходят сразу, а показываются с кнопками
«Отправить», «Исправить», «Убрать». Так недописанное слово можно поправить до отправки."""
import os
import re

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, Message

import config
from utils import bank_store, mailer, mail_sign, company
from utils.busy import run

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DIR = os.path.join(ROOT, 'files', 'mail_reply')


def _btn(text, data):
    return InlineKeyboardButton(text=text, callback_data=data)


def _reply(rid):
    return (bank_store.load('mail_replies') or {}).get(str(rid))


def _cleanup(files):
    for _, path in files or []:
        try:
            if path and os.path.exists(path):
                os.remove(path)
        except OSError:
            pass


def _preview(r, rid, text, files):
    names = ', '.join(name for name, _ in (files or [])) or '—'
    body = f'📧 Черновик ответа: {r["to"]}\n\nТекст:\n{text or "(без текста)"}\n\nФайлы: {names}\n\nПроверь и отправь кнопкой ниже.'
    m = InlineKeyboardMarkup(row_width=2)
    m.row(_btn('📤 Отправить', f'mre_go_{rid}'), _btn('✏️ Исправить', f'mre_ed_{rid}'))
    m.row(_btn('🗑 Убрать черновик', f'mre_cl_{rid}'))
    return body, m


async def _download(message, rid):
    src = message.document or (message.photo[-1] if message.photo else None)
    if not src:
        return None
    folder = os.path.join(DIR, str(rid))
    os.makedirs(folder, exist_ok=True)
    if message.document:
        ext = os.path.splitext(os.path.basename((message.document.file_name or '').replace('\\', '/')))[1].lower()
        name = message.document.file_name or 'document.pdf'
        if not ext or len(ext) > 10 or not ext[1:].isalnum():
            ext = '.pdf'
        path = os.path.join(folder, f'{message.document.file_unique_id}{ext}')
    else:
        ext = '.jpg'
        name = f'photo-{src.file_unique_id}.jpg'
        path = os.path.join(folder, name)
    await src.download(destination_file=path)
    return name, path


async def compose(message: Message, state: FSMContext):
    data = await state.get_data()
    rid = data.get('mre')
    r = _reply(rid)
    if not r:
        await state.reset_state(with_data=False)
        await message.answer('Черновик не найден — нажми «✍️ Ответить» на письме заново.')
        return
    incoming_text = (message.text or message.caption or '').strip()
    text = incoming_text if incoming_text else (data.get('mre_text') or '')
    files = list(data.get('mre_files') or [])
    if message.document or message.photo:
        try:
            item = await _download(message, rid)
        except Exception as e:
            await message.answer(f'❌ Не смог прикрепить файл: {str(e)[:200]}')
            return
        if item:
            files.append(item)
    if not text and not files:
        await message.answer('Напишите текст или пришлите файл/фото.')
        return
    await state.update_data(mre_text=text, mre_files=files)
    body, markup = _preview(r, rid, text, files)
    await message.answer(body, reply_markup=markup)


async def edit(query: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    rid = query.data.rsplit('_', 1)[-1]
    if str(data.get('mre')) != str(rid):
        await query.message.answer('Черновик устарел — нажми «✍️ Ответить» на письме заново.')
        return
    await state.update_data(mre_text='')
    await query.message.answer('Пришлите исправленный текст. Файлы черновика сохранятся.')


async def clear(query: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    _cleanup(data.get('mre_files') or [])
    await state.update_data(mre_text='', mre_files=[])
    await query.message.answer('🗑 Черновик очищен. Напишите текст или пришлите файл/фото.')


async def send_draft(query: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    rid = query.data.rsplit('_', 1)[-1]
    if str(data.get('mre')) != str(rid):
        await query.message.answer('Черновик устарел — нажми «✍️ Ответить» на письме заново.')
        return
    r = _reply(rid)
    if not r or not mailer.enabled():
        await query.message.answer('Не получилось: нет письма или не настроена почта.')
        return
    text = (data.get('mre_text') or '').strip()
    files = list(data.get('mre_files') or [])
    if not text and files:
        text = 'Документы во вложении.'
    if not text and not files:
        await query.message.answer('Черновик пуст — напишите текст или пришлите файл.')
        return
    payload = []
    try:
        payload = [(name, open(path, 'rb').read()) for name, path in files]
    except OSError as e:
        await query.message.answer(f'❌ Не смог прочитать файл: {str(e)[:200]}')
        return
    subject = r['subject'] if re.match(r'(?i)\s*re\s*:', r['subject']) else 'Re: ' + r['subject']
    box = 'info' if str(r.get('box', '')).startswith('info') else 'buh'
    sign = mail_sign.info_text() if box == 'info' else None
    try:
        await run(mailer.send, r['to'], subject, mail_sign.add(text) if box == 'buh' else text + '\n\n--\n' + sign,
                  payload, r['message_id'], None, sign, box)
    except Exception as e:
        await query.message.answer(f'❌ Не отправилось: {str(e)[:200]}')
        return
    _cleanup(files)
    await state.reset_state(with_data=False)
    await query.message.answer(f'📧 Ответ{" с вложением" if files else ""} отправлен: {r["to"]}')


def register_mail_reply_draft(dp: Dispatcher):
    dp.register_message_handler(compose, state='mail_reply', content_types=['text', 'document', 'photo'])
    dp.register_callback_query_handler(send_draft, lambda c: c.data.startswith('mre_go_'), state='*')
    dp.register_callback_query_handler(edit, lambda c: c.data.startswith('mre_ed_'), state='*')
    dp.register_callback_query_handler(clear, lambda c: c.data.startswith('mre_cl_'), state='*')
