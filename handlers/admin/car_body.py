"""🚚 Тип кузова машины (Евгений 25.11: «у меня тип один, но возможно у других будет другой. Тип машины можно
настроить»). Хранится в bot_settings.json → 'bodies' {госномер: тип}; по умолчанию «Борт». Идёт в строку счёта/акта."""
from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, Message
from sqlalchemy.ext.asyncio import AsyncSession

import config
from utils import bot_settings
from utils.db_query import get_all_car

BODIES = ['Борт', 'Тент', 'Рефрижератор', 'Изотерм', 'Фургон', 'Каблук', 'Легковая']  # легковая — в счёт не пишется (30.11)


def body_of(number):
    return bot_settings.load().get('bodies', {}).get(number, 'Борт')


async def cars(query: CallbackQuery, db: AsyncSession):
    if query.from_user.id not in config.admin:
        return
    m = InlineKeyboardMarkup(row_width=1)
    for car in await get_all_car(db):
        m.add(InlineKeyboardButton(text=f'{car.number} — {body_of(car.number)}', callback_data=f'body_c_{car.number}'))
    await query.message.answer('Тип кузова — для строки в счёте и акте. Выберите машину:', reply_markup=m)


async def car(query: CallbackQuery, state: FSMContext):
    number = query.data[len('body_c_'):]
    await state.update_data(body_car=number)
    m = InlineKeyboardMarkup(row_width=3).add(
        *[InlineKeyboardButton(text=b, callback_data=f'body_s_{i}') for i, b in enumerate(BODIES)])
    m.add(InlineKeyboardButton(text='✏️ Свой вариант', callback_data='body_own'))
    await query.message.answer(f'{number}: сейчас «{body_of(number)}». Какой тип?', reply_markup=m)


async def _save(message, state, body):
    number = (await state.get_data()).get('body_car')
    bodies = {**bot_settings.load().get('bodies', {}), number: body}
    bot_settings.save(bodies=bodies)
    await state.reset_state(with_data=False)
    await message.answer(f'✅ {number}: тип кузова «{body}»')


async def chosen(query: CallbackQuery, state: FSMContext):
    await _save(query.message, state, BODIES[int(query.data[len('body_s_'):])])


async def own(query: CallbackQuery, state: FSMContext):
    await state.set_state('body_own')
    await query.message.answer('Напишите тип кузова, например «Тент 20 т».')


async def own_text(message: Message, state: FSMContext):
    await _save(message, state, ' '.join(message.text.split())[:40])


def register_car_body(dp: Dispatcher):
    dp.register_callback_query_handler(cars, lambda c: c.data == 'body_menu', state='*')
    dp.register_callback_query_handler(car, lambda c: c.data.startswith('body_c_'), state='*')
    dp.register_callback_query_handler(chosen, lambda c: c.data.startswith('body_s_'), state='*')
    dp.register_callback_query_handler(own, lambda c: c.data == 'body_own', state='*')
    dp.register_message_handler(own_text, state='body_own')
