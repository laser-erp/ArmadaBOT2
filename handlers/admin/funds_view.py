"""💰 Фонды: команда /fonds (админ) — остатки, свод за месяц и обновление листа «Фонды» (этап A, 10.12).
Евгений: «все списания бот будет контролировать и потом планировать». Банк — только чтение,
лист «Фонды» — сводка для глаз (данные из utils/ledger, gs/funds_sheet).
"""
import logging

from aiogram import Dispatcher
from aiogram.types import Message

import config
from utils.busy import run


async def fonds_cmd(message: Message):
    if message.from_user.id not in config.admin:
        return
    from utils import ledger
    try:
        text = await run(ledger.text)
    except Exception as e:
        logging.exception('Фонды: свод')
        await message.answer(f'Не смог прочитать счета Точки: {type(e).__name__} {str(e)[:200]}')
        return
    await message.answer(text, parse_mode='HTML')
    try:
        from gs import funds_sheet
        rows = await run(funds_sheet.refresh)
        await message.answer(f'📄 Лист «Фонды» обновлён (строк: {rows}) — остатки, свод и движения за 14 дней.')
    except Exception as e:
        logging.exception('Фонды: лист')
        await message.answer(f'Свод показал, но лист «Фонды» не обновил: {type(e).__name__} {str(e)[:200]}')


def register_funds_view(dp: Dispatcher):
    dp.register_message_handler(fonds_cmd, commands=['fonds'], state='*')
