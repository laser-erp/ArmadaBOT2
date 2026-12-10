"""Ответ заказчика на письмо о сроке оплаты (utils/pay_ask, utils/pay_remind) и кнопки по оплатам.
Евгений 2.12: даты по рейсам — каждому своя («№78 — 05.12, 6 000 — 10.12»), одна дата — всем; размытый срок — последний
день и кнопки; даты нет — «✏️ Поставить дату» по каждому рейсу. «📧 Жёсткое напоминание» — только по кнопке, с текстом."""
from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import config
from utils import bank_store
from utils.busy import run


def _rec(letter):
    sent = bank_store.load('mail_sent')
    hit = next((r for mid, r in sent.items() if mid and mid in (letter.get('in_reply_to') or '') and r.get('pay_ask_row')),
               None)
    if hit:
        return hit
    # 3.12 (Лунев ответил новым письмом, своей темой): последний наш вопрос об оплате на этот же адрес
    from email.utils import parseaddr
    addrs = {parseaddr(letter.get(k) or '')[1].lower() for k in ('from', 'reply_to')} - {''}
    mine = [r for r in sent.values() if r.get('pay_ask_row') and str(r.get('to', '')).lower() in addrs]
    return mine[-1] if mine else None


def _label(it):
    return f'№{it["bill"]}' if it.get('bill') else f'{it.get("trip", "")[:5]} · {it.get("amount", "")} ₽'


def on_reply(letter):
    """Из mail_reply.notify → (текст для админа, [кнопки])."""
    rec = _rec(letter)
    if not rec:
        return '', []
    from utils import pay_date, pay_remind
    items = rec.get('pay_items') or [{'key': k, 'bill': '', 'amount': ''} for k in rec['pay_ask_row'].split(',')]
    got, left = pay_date.parse_many(letter.get('body') or '', items)
    lines, btns = [], []
    for it in items:
        if it['key'] in got:
            d, kind = got[it['key']]
            pay_remind.set_promised(it['key'], d)
            lines.append(f'{_label(it)} — {d:%d.%m.%Y}' + (' (≈ срок размытый)' if kind == 'approx' else ''))
    for it in items:
        if it['key'] in left or (it['key'] in got and got[it['key']][1] == 'approx'):
            btns.append(InlineKeyboardButton(text=f'✏️ Дата для {_label(it)}', callback_data=f'pdd_{it["key"]}'))
    if lines:
        text = '\n\n💬 Записал в календарь («Обещанная дата оплаты»):\n' + '\n'.join(lines)
    else:
        text = '\n\n💬 Даты оплаты в ответе не нашёл — контрольной остаётся срок по заявке.'
    if left and lines:
        text += '\nПо остальным даты не понял.'
    return text, btns


async def own(query: CallbackQuery, state: FSMContext):
    await state.update_data(pdd=query.data[len('pdd_'):])
    await state.set_state('pay_date')
    await query.message.answer('Напишите дату оплаты, например 05.12 или «в пятницу».')


async def got_date(message: Message, state: FSMContext):
    from utils import pay_date, pay_remind
    d, _ = pay_date.parse(message.text or '')
    if not d:
        await message.answer('Не понял дату — напишите, например, 05.12.')
        return
    row = (await state.get_data()).get('pdd')
    await state.finish()
    await run(pay_remind.set_promised, row, d)
    await message.answer(f'🗓 Обещанная дата оплаты — {d:%d.%m.%Y}, записал в календарь.')


def alert_markup(keys):
    k = ','.join(keys)
    return InlineKeyboardMarkup(row_width=1).add(
        InlineKeyboardButton(text='📧 Жёсткое напоминание', callback_data=f'phd_{k}'))


async def hard_preview(query: CallbackQuery):
    from utils import pay_remind
    keys = query.data[len('phd_'):]
    _, body = await run(pay_remind.hard_text, keys.split(','))
    m = InlineKeyboardMarkup(row_width=2).add(InlineKeyboardButton(text='✅ Отправить', callback_data=f'phs_{keys}'),
                                              InlineKeyboardButton(text='Не отправлять', callback_data='pdk'))
    await query.message.answer('Письмо заказчику:\n\n' + body, reply_markup=m)


async def hard_send(query: CallbackQuery):
    from utils import pay_remind
    try:
        await query.message.delete()
    except Exception:
        pass
    to = await run(pay_remind.send_hard, query.data[len('phs_'):].split(','))
    await query.message.answer(f'📧 Отправил напоминание ({to}).' if to else 'Не знаю почту заказчика — отправьте сами.')


async def drop(query: CallbackQuery):
    try:
        await query.message.delete()
    except Exception:
        pass


def register_pay_ask_reply(dp: Dispatcher):
    admin = lambda x: x.from_user.id in config.admin  # noqa: E731
    dp.register_callback_query_handler(own, lambda c: admin(c) and c.data.startswith('pdd_'), state='*')
    dp.register_message_handler(got_date, admin, state='pay_date')
    dp.register_callback_query_handler(hard_preview, lambda c: admin(c) and c.data.startswith('phd_'), state='*')
    dp.register_callback_query_handler(hard_send, lambda c: admin(c) and c.data.startswith('phs_'), state='*')
    dp.register_callback_query_handler(drop, lambda c: admin(c) and c.data == 'pdk', state='*')
