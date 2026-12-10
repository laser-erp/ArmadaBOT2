"""ЕТО: одометр утром = одометру при закрытии прошлой смены → топливо должно быть тем же — предложить подтвердить
(Евгений 8.12). Расхождение — пометка в таблице (ЕТО, столбец N) и сообщение админам."""
import logging

from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import config
from keyboard.key_user import oil_menu
from utils import shift_end

ASK = 'Введите остаток горючего в баке'
OIL = 'Сколько осталось масла на доливку (в запасе)?'


def _fmt(x):
    return f'{x:g}'.replace('.', ',')


async def prompt(message: Message, state: FSMContext, car, value):
    """После одометра: совпал с вечерним → «Верно?», иначе обычный вопрос про топливо."""
    rec = shift_end.same_odo(car, value)
    if not rec:
        await message.answer(ASK)
        return
    async with state.proxy() as data:
        data['fuel_prev'] = rec
    how = 'по датчику при закрытии' if rec.get('src') == 'fact' else 'расчётное, по норме'
    m = InlineKeyboardMarkup(row_width=1)
    m.add(InlineKeyboardButton(text=f'✅ Верно, {_fmt(rec["fuel"])} л', callback_data='etofu_yes'),
          InlineKeyboardButton(text='✏️ Ввести другое', callback_data='etofu_no'))
    await message.answer(f'Одометр {value} — как вечером при закрытии смены ({rec["date"][8:]}.{rec["date"][5:7]}). '
                         f'Топливо должно остаться тем же: {_fmt(rec["fuel"])} л ({how}).\nВерно?', reply_markup=m)


async def yes(query: CallbackQuery, state: FSMContext):
    async with state.proxy() as data:
        rec = data.get('fuel_prev')
        if not rec:
            await query.message.answer(ASK)
            return
        data['gas'] = _fmt(rec['fuel'])
        data.pop('eto_note', None)
    await query.message.answer(OIL, reply_markup=oil_menu())


async def no(query: CallbackQuery, state: FSMContext):
    await query.message.answer(ASK)
    await state.set_state('wait_gas')


async def check(message: Message, state: FSMContext, text, car):
    """Водитель ввёл литры при совпавшем одометре: расхождение → пометка и сообщение админам."""
    async with state.proxy() as data:
        rec = data.get('fuel_prev')
    if not rec:
        return
    try:
        liters = float(str(text).replace(',', '.').strip())
    except ValueError:
        return
    diff = shift_end.mismatch(rec, liters)
    if diff is None:
        return
    note = (f'одометр как вечером, топливо вечером {_fmt(rec["fuel"])} л ({"факт" if rec.get("src") == "fact" else "расчёт"}), '
            f'утром {_fmt(liters)} л: {"+" if diff > 0 else ""}{_fmt(diff)} л')
    async with state.proxy() as data:
        data['eto_note'] = note
    try:
        for a in config.admin:
            await message.bot.send_message(a, f'⛽ ЕТО {car}: {note}.')
    except Exception:
        logging.exception('ЕТО: расхождение топлива — админам')
