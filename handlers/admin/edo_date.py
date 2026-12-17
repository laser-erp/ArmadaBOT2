"""17.12: отметка ЭДО — сначала спросить дату отправки. «Сегодня»/«Вчера»/свой ввод.
Раньше кнопка «Отправил по ЭДО — сегодня» и карточка сразу ставили сегодняшнюю дату, и если
вспомнил позже — дата уже не та. Дата уходит в utils/edo_mark.mark(when=...) — все прежние эффекты
(F=G, docs, канал, карточка, «ЭДО (не почта)»)."""
import datetime
import logging
import re

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, Message

import config
from utils import bank_store


def _btn(text, data):
    return InlineKeyboardButton(text=text, callback_data=data)


def parse_date(text, today=None):
    today = today or datetime.date.today()
    m = re.search(r'(\d{1,2})[./](\d{1,2})(?:[./](\d{2,4}))?', text or '')
    if not m:
        return None
    year = int(m.group(3)) if m.group(3) else today.year
    year = year + 2000 if year < 100 else year
    try:
        return datetime.date(year, int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None


def _head(title):
    return (f'📨 {title}: когда отправили по ЭДО?\n'
            'Нажмите «Сегодня», если отправляете сейчас; если вспомнили позже — укажите дату отправки.')


async def ask(query: CallbackQuery, state: FSMContext, tid='', key='', title=''):
    """Кнопка ЭДО больше не ставит дату сразу — показывает выбор даты."""
    await query.answer()
    await state.set_state('edo_date')
    src = getattr(query, 'message', None)
    await state.update_data(edo_tid=str(tid or ''), edo_key=str(key or ''), edo_title=title,
                            edo_src_chat=getattr(getattr(src, 'chat', None), 'id', None),
                            edo_src_msg=getattr(src, 'message_id', None))
    m = InlineKeyboardMarkup(row_width=3).add(
        _btn('Сегодня', 'edo_d_0'), _btn('Вчера', 'edo_d_1'), _btn('Другая дата', 'edo_d_x'))
    prompt = await query.message.answer(_head(title or 'Счёт и акт'), reply_markup=m)
    try:
        if prompt is not None:
            await state.update_data(edo_prompt_chat=prompt.chat.id, edo_prompt_msg=prompt.message_id)
    except Exception:
        pass


async def day(query: CallbackQuery, state: FSMContext):
    code = query.data[len('edo_d_'):]
    await query.answer()
    if code == 'x':
        await state.set_state('edo_date_text')
        await query.message.answer('Напишите дату отправки, например 16.12 или 16.12.2026')
        return
    try:
        when = datetime.date.today() - datetime.timedelta(days=int(code))
    except ValueError:
        when = datetime.date.today()
    await _save(query.message, state, when)


async def date_text(message: Message, state: FSMContext):
    when = parse_date(message.text)
    if not when:
        await message.answer('Не понял дату. Напишите так: 16.12 или 16.12.2026')
        return
    await _save(message, state, when)


async def _save(message, state, when):
    data = await state.get_data()
    tid, key = data.get('edo_tid') or '', data.get('edo_key') or ''
    title = data.get('edo_title') or ''
    if not tid and not key:
        await state.reset_state(with_data=False)
        await message.answer('Контекст потерян — откройте заказ/счёт заново.')
        return
    try:
        from utils import edo_mark
        res = edo_mark.mark(tid=tid or None, doc_key=key or None, when=when)
    except Exception:
        logging.exception('ЭДО: отметка с датой (tid=%s, key=%s, when=%s)', tid, key, when)
        await message.answer('Не получилось поставить отметку ЭДО — попробуйте ещё раз.')
        return
    # убрать кнопки с исходной карточки/экрана счёта и с вопроса
    try:
        bot = getattr(message, 'bot', None)
        if bot:
            for p in ('edo_src', 'edo_prompt'):
                chat_id, mid = data.get(p + '_chat'), data.get(p + '_msg')
                if chat_id and mid:
                    try:
                        await bot.edit_message_reply_markup(chat_id=chat_id, message_id=mid, reply_markup=None)
                    except Exception:
                        pass
    except Exception:
        pass
    await state.reset_state(with_data=False)
    if not title:
        d = (bank_store.load('docs') or {}).get(key) or {}
        title = (f'№{d.get("bill_no")} · {d.get("name")}' if d else f'Заказ №{tid}')
    dmy = when.strftime('%d.%m.%Y')
    await message.answer(
        f'✅ {title}: счёт и акт отправлены по ЭДО {dmy}. '
        f'В календаре: отправка и получение — {dmy}, «ЭДО (не почта)».')


def register_edo_date(dp: Dispatcher):
    dp.register_callback_query_handler(day, lambda c: (c.data or '').startswith('edo_d_')
                                       and c.from_user.id in config.admin, state='*')
    dp.register_message_handler(date_text, lambda m: m.from_user.id in config.admin, state='edo_date_text')
