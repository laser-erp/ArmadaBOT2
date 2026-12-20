"""✏️ Правка любой строки заявки перед отправкой водителю (Евгений 24.11: «каждую строку нужно иметь
возможность редактировать»). Нажали «✏️ Загрузка» → написали новое → строка заменена; «-» — убрать строку."""
import re

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup
from sqlalchemy.ext.asyncio import AsyncSession

from handlers.admin.zayavka import _btn, _meta, ask_rider, show_driver
from handlers.admin.zayavka_chat import drop, forget, remember
from utils import zayavka_store as store

FIELDS = {'customer': 'Заказчик (название и ИНН)', 'when': 'Дата и время', 'load': 'Загрузка', 'load_contact': 'Контакт на загрузке',
          'unload': 'Выгрузка', 'unload_contact': 'Контакт на выгрузке', 'notes': 'Примечание'}
SHORT = {'customer': 'Заказчик', 'when': 'Дата и время', 'load': 'Загрузка', 'load_contact': 'Контакт загр.',
         'unload': 'Выгрузка', 'unload_contact': 'Контакт выгр.', 'notes': 'Примечание'}


def current(fields, key):
    if key == 'when':
        return ' '.join(x for x in (fields.get('date'), fields.get('time')) if x)
    return fields.get(key) or ''


def _set_route(fields, key, value):
    """Правка первой точки не теряет остальные; «-» очищает все точки этого типа."""
    fields[key] = value
    points_key = 'loadPoints' if key == 'load' else 'unloadPoints'
    if not fields.get(points_key):
        return
    if not value:
        fields[points_key] = []
    else:
        points = list(fields[points_key])
        points[0] = {**points[0], 'address': value}
        fields[points_key] = points


def apply(fields, key, text):
    """Новое значение строки; «-» — пусто (водителю строка не уйдёт)."""
    value = '' if text.strip() in ('-', '—') else ' '.join(text.split())
    fields = dict(fields)
    if key == 'when':
        fields['date'], fields['time'] = value, ''
    elif key == 'customer':  # 9.12: «ООО Ромашка, ИНН 7801234567» — название и ИНН одной строкой
        m = re.search(r'(?<!\d)(\d{10}|\d{12})(?!\d)', value)
        fields['inn'] = m.group(1) if m else fields.get('inn', '')
        fields['customer'] = re.sub(r'(?i)[\s,;]*\bинн\b[\s:№]*', ' ', value.replace(m.group(1), '') if m else value).strip(' ,;:') if value else ''
    elif key in ('load', 'unload'):
        _set_route(fields, key, value)
    else:
        fields[key] = value
    return fields


async def ask(query: CallbackQuery, state: FSMContext):
    key = query.data[len('zv_e_'):]
    if key not in FIELDS:
        return
    zid, meta = await _meta(state)
    if not meta:
        await query.message.answer('Заявка устарела — пришлите её ещё раз (📄 Заявка).')
        return
    await state.update_data(zv_field=key)
    await state.set_state('zv_edit')
    now = ('; '.join(meta.get('extra', [])) if key == 'notes' else current(meta.get('fields', {}), key)) or '— пусто'
    await forget(state, 'zv_q', query.message.bot, query.message.chat.id)  # нажали другую ✏️ — прежний вопрос долой
    q = await query.message.answer(f'✏️ {FIELDS[key]}\nСейчас: {now}\n\nНапишите, как должно быть (или «-», чтобы убрать).',
                                   reply_markup=InlineKeyboardMarkup().add(_btn('↩️ Назад, не менять', 'zv_back')))
    await remember(state, 'zv_q', q)


async def back(query: CallbackQuery, state: FSMContext, db: AsyncSession):
    """Евгений 24.11: выйти из правки (и вернуть отменённую заявку) без повторной загрузки файла.
    zv_back — назад к карточке; zv_back_<номер> — вернуть заявку после «🚫 Отмена»."""
    zid = query.data[len('zv_back_'):] if query.data.startswith('zv_back_') else (await state.get_data()).get('zv')
    meta = store.load(zid) if zid and re.fullmatch(r'\d{8}-\d{6}-\d{3}', zid) else {}
    if not meta:
        await query.message.answer('Заявка устарела — пришлите её ещё раз (📄 Заявка).')
        return
    if meta.get('cancelled'):  # 1.12: «↩️ Вернуть заявку» после «🚫 Отмена»
        meta = store.save(zid, cancelled=False)
    await state.reset_state(with_data=False)
    await state.update_data(zv=zid)
    await drop(query.message)  # вопрос «✏️ …» или «Заявка отменена» — больше не нужен
    await state.update_data(zv_q=None)
    if query.data == 'zv_back':
        return  # из правки: карточка с кнопками осталась выше — новую не шлём
    if meta.get('sent') or meta.get('queued'):
        await query.message.answer('Эта заявка уже отправлена водителю' + (' (в очереди).' if meta.get('queued') else '.'))
    elif meta.get('rider_id'):
        await show_driver(query.message, meta, state)
    else:
        await ask_rider(query.message, meta, db, zid)


async def save(message: Message, state: FSMContext, db: AsyncSession):
    data = await state.get_data()
    zid, meta = await _meta(state)
    await state.reset_state(with_data=False)
    if not meta or data.get('zv_field') not in FIELDS:
        await message.answer('Заявка устарела — пришлите её ещё раз (📄 Заявка).')
        return
    text = message.text or ''
    if data['zv_field'] == 'notes':  # примечание целиком: заменить или «-» — убрать
        meta = store.save(zid, extra=[] if text.strip() in ('-', '—') else [text.strip()])
    else:
        meta = store.save(zid, fields=apply(meta.get('fields', {}), data['zv_field'], text))
    await drop(message)
    await forget(state, 'zv_q', message.bot, message.chat.id)
    if meta.get('rider_id'):
        await show_driver(message, meta, state)
    else:  # 9.12: заказчика правят до выбора водителя — вернуть «Кому отправить?»
        await ask_rider(message, meta, db, zid)


def register_admin_zayavka_edit(dp: Dispatcher):
    dp.register_callback_query_handler(ask, lambda c: c.data.startswith('zv_e_'), state='*')
    dp.register_message_handler(save, state='zv_edit')
    dp.register_callback_query_handler(back, lambda c: c.data == 'zv_back' or c.data.startswith('zv_back_'),
                                       state='*')
