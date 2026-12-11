"""Команда /scheta — неоплаченные счета поставщиков с кнопками (11.12: карточка счёта приходила в чат
только один раз, вместе с письмом, и терялась; взять платёжку было неоткуда).
Только показывает уже заведённые счета; ничего не отправляет и не оплачивает."""
from aiogram import Dispatcher
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

import config
from utils import bank_store

OPEN = ('open', 'to_sign')


def open_bills():
    """[(id, запись)] — счета, которые ещё не оплачены: сначала со сроком, потом по порядку заведения."""
    data = bank_store.load('supplier_bills') or {}
    rows = [(str(bid), rec) for bid, rec in data.items() if rec.get('status') in OPEN]
    rows.sort(key=lambda x: (x[1].get('due') or '9999', int(x[0]) if x[0].isdigit() else 0))
    return rows


def _line(rec):
    money = f'{rec["sum"]} ₽' if rec.get('sum') else 'сумма не известна'
    no = f'№ {rec["no"]}' if rec.get('no') else 'без номера'
    who = rec.get('who') or rec.get('name') or 'счёт'
    item = f' — {rec["what"][:60]}' if rec.get('what') else ''
    return f'• {no} · {who}: {money}{item}' + (f', до {rec["due"]}' if rec.get('due') else '')


def keyboard(rows, limit=8):
    """По два дела на счёт: платёжка на подпись и «оплачено» (те же кнопки, что в письме)."""
    m = InlineKeyboardMarkup(row_width=2)
    for bid, rec in rows[:limit]:
        tag = f'№ {rec["no"]}' if rec.get('no') else f'№{bid}'
        m.row(InlineKeyboardButton(text=f'🏦 Платёжка {tag}', callback_data=f'sb_pp_{bid}'),
              InlineKeyboardButton(text=f'✅ Оплачено {tag}', callback_data=f'sb_paid_{bid}'))
    return m


async def scheta(message: Message):
    if message.from_user.id not in config.admin:
        return
    rows = open_bills()
    if not rows:
        await message.answer('🧾 Неоплаченных счетов поставщиков нет.')
        return
    left = len(rows) - 8
    tail = f'\n…и ещё {left} — они в письмах.' if left > 0 else ''
    await message.answer('🧾 Счета поставщиков к оплате:\n' + '\n'.join(_line(r) for _, r in rows) + tail,
                         reply_markup=keyboard(rows))


def register_bill_list(dp: Dispatcher):
    dp.register_message_handler(scheta, commands=['scheta'], state='*')
