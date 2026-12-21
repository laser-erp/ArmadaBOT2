"""Факт топлива по датчику при закрытии смены (вынесено из shift.py, чтобы файл не рос >200)."""
from aiogram.types import Message, CallbackQuery
from aiogram.dispatcher import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession


async def fuel_fact(message: Message, state: FSMContext, db: AsyncSession, bot):
    try:
        liters = float(message.text.replace(',', '.').strip())
        if liters < 0 or liters > 500:
            raise ValueError
    except ValueError:
        await message.answer('Напишите число литров, например 35 или 35,5')
        return
    await _apply_fact(message, state, db, bot, liters)


def _tank_kb(capacity):
    """¼ · ½ · ¾ · полный — по объёму бака (Настройки 2022, столбец J; по умолчанию 105 л)."""
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    m = InlineKeyboardMarkup(row_width=4)
    m.add(*[InlineKeyboardButton(text=f'{t} (~{round(capacity * k / 4):g} л)', callback_data=f'tank_{k}')
            for k, t in ((1, '¼'), (2, '½'), (3, '¾'), (4, 'полный'))])
    return m


async def tank_level(query: CallbackQuery, state: FSMContext, db: AsyncSession, bot):
    async with state.proxy() as data:
        calc = data.get('fuel')
    if not calc:
        return
    liters = round((calc.get('capacity') or 105) * int(query.data.split('_')[1]) / 4)
    await _apply_fact(query.message, state, db, bot, liters)


def _save_end(calc, liters):
    """Итог смены для утреннего ЕТО. calc может не содержать car/odo_end — берём из строки ЕТО."""
    from utils import shift_end
    car, odo = calc.get('car'), calc.get('odo_end')
    if not (car and odo):
        from gs.gs import _book
        from gs.row_fill import _num
        from gs.sheets import ws as sheet_ws
        vals = sheet_ws(_book(), 'ЕТО').row_values(calc['row'])
        car, odo = vals[2], int(_num(vals[4])) + int(calc['km'])
    shift_end.save(car, odo, liters, 'fact')


async def _apply_fact(message, state, db, bot, liters):
    async with state.proxy() as data:
        calc = data.get('fuel')
    from gs.fuel_balance import write_fact
    from gs.row_fill import safe
    from utils.busy import run
    await run(safe, write_fact, calc['row'], liters)
    await run(safe, _save_end, calc, liters)  # факт по датчику — вместо расчёта (8.12)
    diff = round(liters - calc['expected'], 1)
    if abs(diff) < 3:
        text = f'Топливо: по норме {calc["expected"]:g} л, по датчику {liters:g} л — сходится.'
    elif diff < 0:
        text = f'Топливо: по норме {calc["expected"]:g} л, по датчику {liters:g} л — расход больше нормы на {-diff:g} л.'
    else:
        text = f'Топливо: по норме {calc["expected"]:g} л, по датчику {liters:g} л — в баке на {diff:g} л больше нормы.'
    await message.answer(text)
    from handlers.user.shift import finish_close_shift
    await finish_close_shift(message, state, db, bot, text)
