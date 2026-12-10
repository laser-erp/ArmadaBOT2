"""📊 /plan — бюджет месяца: план/факт по статьям, предупреждения, обновление листа «План» (этап B, 10.12)."""
import logging

from aiogram import Dispatcher
from aiogram.types import Message

import config
from utils.busy import run


async def plan_cmd(message: Message):
    if message.from_user.id not in config.admin:
        return
    from utils import plan
    try:
        text = await run(plan.text)
    except Exception as e:
        logging.exception('План: свод')
        await message.answer(f'Не смог посчитать бюджет: {type(e).__name__} {str(e)[:200]}')
        return
    await message.answer(text, parse_mode='HTML')
    try:
        from gs import plan_sheet
        rows = await run(plan_sheet.refresh)
        await message.answer(f'📄 Лист «План» обновлён (строк: {rows}). План можно править в блоке «ПЛАН» — '
                             f'следующий /plan посчитает план↔факт по вашим цифрам.')
    except Exception as e:
        logging.exception('План: лист')
        await message.answer(f'Свод показал, но лист «План» не обновил: {type(e).__name__} {str(e)[:200]}')


def register_plan_view(dp: Dispatcher):
    dp.register_message_handler(plan_cmd, commands=['plan'], state='*')
