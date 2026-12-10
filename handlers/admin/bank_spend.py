"""💸 Вопрос админу по непонятному списанию (Евгений 30.11: учёт расходов по р/с). Раз в час после проверки банка
бот спрашивает до 5 непонятных: «Статья?» кнопками, для запчастей/ремонта — «Какая машина?». Ответ — в лист
«Расчётный счёт», в «Расходы <номер>» и в правило для этого получателя (следующий раз — сам)."""
import logging

from aiogram import Dispatcher
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

import config
from utils import bank_store
from utils.busy import run
from utils.spend_rules import CATS


def _btn(text, data):
    return InlineKeyboardButton(text=text, callback_data=data)


def _rub(x):
    return f'{float(x):,.2f}'.replace(',', ' ').replace('.', ',').replace(',00', '')


def _cats(n):
    m = InlineKeyboardMarkup(row_width=3)
    m.add(*[_btn(c, f'sp_c_{n}_{i}') for i, c in enumerate(CATS)])
    return m


async def _cars_markup(bot, n):
    from utils.db_query import get_all_car
    async with bot['session_factory']() as db:
        cars = await get_all_car(db)
    m = InlineKeyboardMarkup(row_width=3)
    m.add(*[_btn(c.number, f'sp_m_{n}_{c.number}') for c in cars])
    m.add(_btn('Без машины', f'sp_m_{n}_-'))
    return m


def text_of(r):
    d = str(r.get('date', ''))[:10]
    from utils.spend_rules import terminal
    if terminal(r.get('purpose')):  # 30.11: покупка картой — где платили, а не «Банк Точка»
        return f'💳 Покупка картой {_rub(r["amount"])} ₽ · {d[8:10]}.{d[5:7]}\nГде: {terminal(r.get("purpose"))}'
    return (f'💸 Списание {_rub(r["amount"])} ₽ · {d[8:10]}.{d[5:7]}\nКому: {r.get("name") or "—"}'
            f'{" (ИНН " + r["inn"] + ")" if r.get("inn") else ""}\nЗа что: {(r.get("purpose") or "—")[:200]}')


async def ask(bot, limit=5):
    spend = bank_store.load('spend')
    todo = [r for r in spend.values() if r.get('ask') and not r.get('asked')][:limit]
    for r in todo:
        for a in config.admin:
            try:
                if r.get('cat'):
                    await bot.send_message(a, text_of(r) + f'\nСтатья: {r["cat"]}. Какая машина?',
                                           reply_markup=await _cars_markup(bot, r['n']))
                else:
                    await bot.send_message(a, text_of(r) + '\nКакая статья?', reply_markup=_cats(r['n']))
            except Exception:
                logging.exception('Расход по р/с: не спросили админа')
        r['asked'] = True
    if todo:
        bank_store.save('spend', spend)


async def got_cat(query: CallbackQuery):
    _, _, n, i = query.data.split('_')
    from utils import spend
    from utils.spend_rules import CAR_CATS
    cat = CATS[int(i)]
    await query.message.edit_reply_markup(reply_markup=None)
    if cat in CAR_CATS:
        await run(spend.answer, n, cat)
        await query.message.answer(f'Статья: {cat}. Какая машина?', reply_markup=await _cars_markup(query.bot, n))
        return
    rec = await run(spend.answer, n, cat)
    await query.message.answer(f'✅ {cat} — записал. Следующие платежи «{(rec or {}).get("name", "")}» разнесу сам.')


async def got_car(query: CallbackQuery):
    _, _, n, car = query.data.split('_', 3)
    from utils import spend
    await query.message.edit_reply_markup(reply_markup=None)
    rec = await run(spend.answer, n, None, '' if car == '-' else car)
    where = f' и в «Расходы {car[1:4]}»' if car != '-' else ''
    await query.message.answer(f'✅ {(rec or {}).get("cat", "")}, {car if car != "-" else "без машины"} — записал в '
                               f'«Расчётный счёт»{where}.')


def register_bank_spend(dp: Dispatcher):
    dp.register_callback_query_handler(got_cat, lambda c: c.data.startswith('sp_c_'), state='*')
    dp.register_callback_query_handler(got_car, lambda c: c.data.startswith('sp_m_'), state='*')
