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
    """Кнопки по НОМЕРУ СТРОКИ списка (16.12, Евгений: «как сверять с кнопками?»): раньше для счёта без
    номера кнопка была «№1» (внутренний id) — путалось с «без номера» в списке. Теперь 1) 2) 3)… в списке
    и «Платёжка №1» / «Оплачено №1» — по тому же номеру строки."""
    m = InlineKeyboardMarkup(row_width=2)
    for i, (bid, rec) in enumerate(rows[:limit], start=1):
        m.row(InlineKeyboardButton(text=f'🏦 Платёжка №{i}', callback_data=f'sb_pp_{bid}'),
              InlineKeyboardButton(text=f'✅ Оплачено №{i}', callback_data=f'sb_paid_{bid}'))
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
    lines = [f'{i}. {_line(r)[2:]}' for i, (_, r) in enumerate(rows, start=1)]  # 1. … 2. … — как на кнопках
    await message.answer('🧾 Счета поставщиков к оплате:\n' + '\n'.join(lines) + tail +
                         '\n\n🏦 Платёжка №N — пришлю счёт/платёжку на подпись; ✅ Оплачено №N — отметить оплаченным '
                         '(бот уберёт из списка; оплату из выписки Точки тоже подтягивает сам).',
                         reply_markup=keyboard(rows))


def register_bill_list(dp: Dispatcher):
    dp.register_message_handler(scheta, commands=['scheta'], state='*')
