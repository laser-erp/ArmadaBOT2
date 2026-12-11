"""📊 /model — финансовая модель (этап C, 11.12): рейсы, км, ставка, топливо → прибыль и безубыточность.
Параметры живут на листе «Модель» (правятся руками), /model читает их, считает три сценария и пишет итог обратно."""
import logging

from aiogram import Dispatcher
from aiogram.types import Message

import config
from utils.busy import run


def _book():
    from gs.gs import _book
    return _book()


ARENDA = {'Аренда офиса': 16239, 'Аренда машины': 5000}  # 11.12: из договоров, в листе «Постоянные» их нет


def compute():
    """→ (текст отчёта, параметры). Читаем лист, если его нет — создаём с умолчаниями."""
    from gs import model_sheet
    from utils import model
    book = _book()
    try:
        w = model_sheet._ws(book)
        p = model.params(model_sheet.read_params(w))
        from gs.fixed_costs import monthly  # 11.12: постоянные — из листа «Постоянные расходы»
        items, total = monthly('277', extra=ARENDA)
        if items:
            p['fixed'] = items
    except Exception:
        logging.exception('Модель: лист не прочитали — считаю по умолчаниям')
        p = model.params()
    try:
        model_sheet.write(book, p)
    except Exception:
        logging.exception('Модель: лист не записали')
    return model.text(p), p


async def model_cmd(message: Message):
    if message.from_user.id not in config.admin:
        return
    try:
        text, _ = await run(compute)
    except Exception as e:
        logging.exception('Модель: расчёт')
        await message.answer(f'Не смог посчитать модель: {type(e).__name__} {str(e)[:200]}')
        return
    await message.answer(text)


def register_model_view(dp: Dispatcher):
    dp.register_message_handler(model_cmd, commands=['model'], state='*')
