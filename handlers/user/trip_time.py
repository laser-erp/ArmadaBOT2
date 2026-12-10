"""Подтверждение времени (Евгений 7.12): «🕘 Прибыли на загрузку в 09:40 — верно?» [✅ Верно] [−15] [−30] [+15];
так же окончание при закрытии заказа. Шаг водителя не меняем — только кнопки (одометр ждёт своего ответа)."""
from aiogram import Dispatcher
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

from utils import trip_times as tt

WHAT = {'arrive': '🕘 Прибытие на загрузку', 'finish': '🏁 Окончание работы'}


def markup(ref, which):
    b = lambda t, d: InlineKeyboardButton(text=t, callback_data=f'tt_{which[0]}_{ref}_{d}')  # noqa: E731
    return InlineKeyboardMarkup(row_width=4).row(b('✅ Верно', 'ok')).row(b('−30 мин', '-30'), b('−15 мин', '-15'),
                                                                          b('+15 мин', '15'), b('+30 мин', '30'))


def text(ref, which):
    return f'{WHAT[which]}: {tt.hm(tt.get(ref).get(which))} — верно? Если нет — поправьте кнопками.'


async def ask(message, ref, which):
    try:
        await message.answer(text(ref, which), reply_markup=markup(ref, which))
    except Exception:
        pass


async def press(query: CallbackQuery):
    _, w, ref, d = query.data.split('_', 3)
    which = 'arrive' if w == 'a' else 'finish'
    if d == 'ok':
        try:
            await query.message.edit_text(f'{WHAT[which]}: {tt.hm(tt.get(ref).get(which))} ✅')
        except Exception:
            pass
        return
    tt.shift(ref, which, int(d))
    try:
        await query.message.edit_text(text(ref, which), reply_markup=markup(ref, which))
    except Exception:
        await query.message.answer(text(ref, which), reply_markup=markup(ref, which))


def register_trip_time(dp: Dispatcher):
    dp.register_callback_query_handler(press, lambda c: c.data.startswith('tt_'), state='*')
