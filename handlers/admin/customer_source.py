"""После ввода заказчика: новый заказчик — «Откуда пришёл?» кнопками (лист «Заказчики»), знакомый — сразу к оплате.

Евгений 23.11: источник — по первому обращению; повторные прямые звонки считаются туда же.
Таблица не ответила — не мешаем расчёту заказа: идём к оплате, источник спросим в следующий раз.
24.11: пока висит «Откуда пришёл?», текст — ответ на этот вопрос (раньше: «АТИ» текстом становился НОВЫМ
заказчиком, и в таблицу вместо «ИП Мирончук» записывалось «АТИ»).
"""
import re
import logging

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

from gs.customers import SOURCES, find_source, save_source
from keyboard.key_admin import nds_menu
from utils.busy import run

PAY_TEXT = 'Выберите вариант оплаты'


def source_menu():
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(*[InlineKeyboardButton(text=s, callback_data=f'custsrc_{i}') for i, s in enumerate(SOURCES)])
    return markup


async def ask_source_or_pay(message: Message, state: FSMContext, inn=''):
    """Вызывается вместо сразу «вариант оплаты» после ввода заказчика. 30.11: inn — из заявки (сравнение по ИНН)."""
    from utils.org_short import short  # 1.12: форма собственности — сокращённо
    async with state.proxy() as data:
        data['customer'] = short(message.text)
        data['customer_inn'] = inn
    try:
        known = await run(find_source, short(message.text), inn)
    except Exception:
        logging.exception('Заказчики: таблица не ответила')
        known = 'skip'
    if known:
        from handlers.admin.order_zayavka import pay_prompt  # 25.11: ставка из заявки — сразу, с правкой
        await pay_prompt(message, state)
        return
    await state.set_state('wait_source')
    await message.answer(f'Новый заказчик «{short(message.text)}». Откуда он пришёл в первый раз?', reply_markup=source_menu())


WORDS = [(r'ати|ati|бирж|\bтк\b|транспортн|логист|диспетчер', 'Биржа / ТК'), (r'авито|avito', 'Авито'),
         (r'знаком|сарафан|рекоменд|друз', 'Знакомые'), (r'сайт|интернет|яндекс|гугл', 'Сайт'),
         (r'сам\b|сами|нашёл|нашел|звонил', 'Сам нашёл'), (r'не\s*помн|не\s*знаю', 'Не помню')]


def source_from_text(text):
    """«АТИ» → «Биржа / ТК», «авито» → «Авито»…; не поняли — None."""
    low = (text or '').lower()
    for s in SOURCES:
        if low.strip() == s.lower():
            return s
    return next((src for pat, src in WORDS if re.search(pat, low)), None)


async def source_text(message: Message, state: FSMContext):
    """Ответ на «Откуда пришёл?» текстом, а не кнопкой."""
    source = source_from_text(message.text)
    if not source:
        async with state.proxy() as data:
            name = data.get('customer', '')
        await message.answer(f'Не понял. Откуда пришёл заказчик «{name}»? Выберите кнопкой:', reply_markup=source_menu())
        return
    await _save_and_pay(message, state, source, (message.from_user.full_name or '') if message.from_user else '')


async def source_chosen(query: CallbackQuery, state: FSMContext):
    idx = int(query.data.split('_')[1])
    source = SOURCES[idx] if 0 <= idx < len(SOURCES) else SOURCES[-1]
    who = (query.from_user.full_name or '') if query.from_user else ''
    await _save_and_pay(query.message, state, source, who)


async def _save_and_pay(msg: Message, state: FSMContext, source, who):
    await state.reset_state(with_data=False)  # заказчик остаётся в данных — дальше оплата
    async with state.proxy() as data:
        name, inn = data.get('customer', ''), data.get('customer_inn', '')
    try:
        await run(save_source, name, source, who, None, inn)
        await msg.answer(f'Записал: «{name}» — {source}.')
    except Exception:
        logging.exception('Заказчики: не записали источник %s', name)
        await msg.answer('Google Таблица не ответила — источник спрошу при следующем заказе.')
    from handlers.admin.order_zayavka import pay_prompt  # 25.11: ставка из заявки — сразу, с правкой
    await pay_prompt(msg, state, f'Заказчик: {name}\n')


def register_customer_source(dp: Dispatcher):
    dp.register_callback_query_handler(source_chosen, lambda call: call.data.startswith('custsrc_'), state='*')
    dp.register_message_handler(source_text, state='wait_source')
