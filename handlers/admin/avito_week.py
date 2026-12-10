"""📊 Авито за неделю (9.12): по понедельникам в 10:53 и по команде /avito — списания с кошелька, показы,
просмотры, контакты (API Авито, только чтение), новые заказчики («Заказчики»), пополнения с р/с, кошелёк."""
import datetime
import logging

from aiogram import Dispatcher
from aiogram.types import Message

import config
from utils import avito_week as aw
from utils.busy import run


def _collect(today=None):
    from gs.gs import _book
    from gs.sheets import ws as sheet_ws
    from utils.avito_api import fetch, AvitoError
    today = today or datetime.date.today()
    mon, sun = aw.last_week(today)
    pmon = mon - datetime.timedelta(days=7)
    m4 = [mon - datetime.timedelta(days=7 * i) for i in range(4)]
    book = _book()
    bank = sheet_ws(book, 'Расчётный счёт').get_all_values()
    cust = sheet_ws(book, 'Заказчики').get_all_values()
    cur = {'new': aw.new_customers(cust, mon), 'topup': aw.topups(bank, mon)}
    prev, month = {}, {'new': len(aw.new_customers(cust, m4[-1], 28))}
    try:
        items, weeks, wallet = fetch(m4[-1].isoformat(), sun.isoformat())
        cur.update(aw.total(weeks, [mon]), items=items, wallet=wallet)
        prev.update(aw.total(weeks, [pmon]))
        month.update(aw.total(weeks, m4))
        cur.setdefault('spend', 0)
    except (AvitoError, OSError) as e:
        logging.warning('Авито API: %s', e)
        cur.update(spend=None, error=str(e)[:150])
    return aw.text(mon, cur, prev, month)


async def send(bot, chats):
    msg = await run(_collect)
    for c in chats:
        await bot.send_message(c, msg)


async def job(bot):
    try:
        await send(bot, list(config.admin))
    except Exception:
        logging.exception('Авито за неделю')


async def cmd(message: Message):
    if message.from_user.id not in config.admin:
        return
    await message.answer('⏳ Собираю Авито за неделю…')
    try:
        await send(message.bot, [message.chat.id])
    except Exception as e:
        logging.exception('Авито /avito')
        await message.answer(f'Не получилось: {str(e)[:200]}')


def register_avito_week(dp: Dispatcher):
    dp.register_message_handler(cmd, commands=['avito'], state='*')
