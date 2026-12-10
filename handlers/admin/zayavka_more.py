"""✏️ Дописать водителю в уже отправленную заявку (Евгений 25.11: водитель уже выехал на АТП-15 — нужно дописать
«получение на загрузке по номеру счёта ВАТВ-38072»). Текст добавляется в «📝 Примечание», сообщение с заявкой у
водителя меняется на месте, и водителю приходит короткое «📝 В заявку добавлено: …» (правка сама не звенит).
Заявка в очереди — примечание сохранится и придёт вместе с ней."""
import datetime
import os

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, Message

import config
from utils import zayavka_queue as zq, zayavka_store as store


def button(zid):
    return InlineKeyboardMarkup().add(InlineKeyboardButton(text='✏️ Дописать водителю', callback_data=f'zvm_{zid}'))


async def open_list(query: CallbackQuery):
    """«✏️ Дописать в заявку»: заявки у водителей — открытые и в очереди."""
    if query.from_user.id not in config.admin:
        return
    now = datetime.datetime.now()
    try:
        names = sorted(os.listdir(store.BASE), reverse=True)
    except OSError:
        names = []
    m = InlineKeyboardMarkup(row_width=1)
    for zid in names:
        meta = store.load(zid)
        if meta.get('replaced_by') or meta.get('done') or not (meta.get('sent') or meta.get('queued')):
            continue
        day = zq.load_at(meta.get('fields', {}), now)[0]  # и отправленные до 24.11 (без sent_at), если рейс не прошёл
        if day and day < now.date():
            continue
        f = meta.get('fields', {})
        m.add(InlineKeyboardButton(text=f'{(meta.get("rider_name") or "")[:14]} · {zq.when(meta)} · '
                                        f'{(f.get("load") or "—")[:16]}', callback_data=f'zvm_{zid}'))
    if not m.inline_keyboard:
        await query.message.answer('У водителей нет открытых заявок.')
        return
    await query.message.answer('В какую заявку дописать?', reply_markup=m)


async def ask(query: CallbackQuery, state: FSMContext):
    zid = query.data[len('zvm_'):]
    meta = store.load(zid)
    if not meta or meta.get('replaced_by'):
        await query.message.answer('Эта заявка уже заменена новой.')
        return
    await state.update_data(zvm=zid)
    await state.set_state('zv_more')
    now = '\n'.join(f'• {x}' for x in meta.get('extra', [])) or '— пока нет'
    await query.message.answer(f'Заявка {meta.get("rider_name", "")}, {zq.when(meta)}.\nПримечание сейчас:\n{now}\n\n'
                               'Напишите, что дописать водителю.')


async def add(message: Message, state: FSMContext):
    from handlers.user.zayavka_accept import accept_button
    from utils.zayavka_driver import message as driver_message
    zid = (await state.get_data()).get('zvm')
    await state.reset_state(with_data=False)
    meta = store.load(zid)
    text = ' '.join((message.text or '').split())
    if not meta or not text:
        await message.answer('Не получилось — выберите заявку ещё раз.')
        return
    from utils.note_fields import merge  # 1.12: «Выгрузка: …, Контакт: …» — сразу в пункты заявки
    fields, _ = merge(meta.get('fields', {}), text)
    meta = store.save(zid, extra=meta.get('extra', []) + [text], fields=fields)
    if not meta.get('sent'):
        await message.answer(f'✅ Записал в заявку {meta.get("rider_name", "")} (она в очереди) — придёт водителю вместе с ней.')
        return
    bot, chat = message.bot, meta.get('chat_id') or meta.get('rider_id')
    markup = None if meta.get('accepted_at') or chat in config.admin else accept_button(zid)
    edited = True
    try:
        await bot.edit_message_text(driver_message(meta.get('fields', {}), meta.get('extra', [])), chat,
                                    meta['message_id'], reply_markup=markup)
    except Exception:
        edited = False
    try:
        await bot.send_message(chat, f'📝 В заявку {zq.when(meta)} добавлено: {text}' if edited else
                               '📝 Дополнение к заявке:\n\n' + driver_message(meta.get('fields', {}), meta.get('extra', [])))
    except Exception:
        await message.answer('❌ Не получилось написать водителю — он запускал бота?')
        return
    await message.answer(f'✅ Дописано водителю {meta.get("rider_name", "")}: «{text}»', reply_markup=button(zid))


def register_zayavka_more(dp: Dispatcher):
    dp.register_callback_query_handler(open_list, lambda c: c.data == 'zv_open', state='*')
    dp.register_callback_query_handler(ask, lambda c: c.data.startswith('zvm_'), state='*')
    dp.register_message_handler(add, state='zv_more')
