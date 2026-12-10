"""«🔄 Проверить оплаты сейчас» (Евгений 7.12: «пришли деньги от Геотехнологии, а в календаре не отмечено» — проверка
банка идёт раз в час в :07, платёж пришёл после неё). Кнопка в «💳 Оплаты» — та же проверка выписки Точки сразу:
оплаты счетов, календарь, отправка оригиналов; найденное приходит сообщениями."""
import logging

from aiogram import Dispatcher
from aiogram.types import CallbackQuery, InlineKeyboardButton

import config
from utils.busy import busy


def button():
    return InlineKeyboardButton(text='🔄 Проверить оплаты сейчас', callback_data='bk_check')


async def check_now(query: CallbackQuery):
    if query.from_user.id not in config.admin:
        return
    from handlers.admin.bank_jobs import check_job
    try:
        async with busy(query.message, 'Проверяю выписку банка… (до минуты)'):
            await check_job(query.bot)  # найденное — сообщениями админам, как при плановой проверке
    except Exception:
        logging.exception('Проверка оплат по кнопке')
        await query.message.answer('❌ Банк сейчас не ответил — попробуйте через несколько минут.')
        return
    await query.message.answer('✅ Выписку проверил. Всё найденное — в сообщениях выше; если их нет — новых поступлений нет.')


def register_bank_check_now(dp: Dispatcher):
    dp.register_callback_query_handler(check_now, lambda c: c.data == 'bk_check', state='*')
