"""Напоминание про неподписанную ЭТрН (11.12: Евгений — «если ЭТрН не подписана, и статус должен быть такой же»).
Раз в день в 10:15 бот смотрит заказы, где ЭТрН оформлена, но не подписана, и со дня оформления прошло 2 дня:
пишет админу с кнопками «✅ ЭТрН подписана» и «⏳ Ещё ждём» (отложить на день). Сам заказчику не пишет."""
import logging

from aiogram import Dispatcher
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

import config
from utils import order_marks

DAYS = 2


async def job(bot):
    """Утренняя проверка: кому напомнить про ЭТрН."""
    try:
        for tid, age in order_marks.waiting(days=DAYS):
            m = InlineKeyboardMarkup(row_width=1)
            m.add(InlineKeyboardButton(text='✅ ЭТрН подписана', callback_data=f'oeo_{tid}'),
                  InlineKeyboardButton(text='⏳ Ещё ждём', callback_data=f'oes_{tid}'))
            for admin in config.admin:
                await bot.send_message(admin, f'📄 Заказ №{tid}: ЭТрН оформлена {order_marks.get(tid, "etrn")}, '
                                              f'не подписана — {age} дн. Подписали?', reply_markup=m)
    except Exception:
        logging.exception('ЭТрН: напоминание')


async def wait(query: CallbackQuery):
    """«⏳ Ещё ждём» — не напоминать до завтра."""
    tid = (query.data or '').split('_')[-1]
    order_marks.set_(tid, 'etrn_wait')
    try:
        await query.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    await query.message.answer(f'Хорошо, про ЭТрН по заказу №{tid} напомню завтра.')


def register_etrn_remind(dp: Dispatcher):
    admin = lambda x: x.from_user.id in config.admin  # noqa: E731
    dp.register_callback_query_handler(wait, lambda c: (c.data or '').startswith('oes_') and admin(c), state='*')
