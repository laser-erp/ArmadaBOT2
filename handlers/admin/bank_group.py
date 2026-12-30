"""🧾 Одним счётом (Евгений 1.12: «счёт с актом будут тоже один, но с двумя позициями»). Перед счётом по заказу — есть ли
у заказчика другие заказы без счёта; есть — «🧾 Одним счётом (№16 + №18)» или «Только №16»."""
from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

import config
from utils.busy import run


def others(key):
    """Другие заказы этого заказчика (по ИНН) без счёта → [(ключ, номер заказа)].
    Счёт — по Армаде (правило 35): есть ли в Точке счёт заказа (tochkaBillId/Number);
    Армада недоступна — как раньше, по локальному docs.bill."""
    from utils import armada_bills, bank_docs, bank_store, zayavka_queue as zq
    inn = bank_docs.gather(key).get('inn')
    if not inn:
        return []
    docs, cand = bank_store.load('docs'), []
    for _, m in zq._all():
        t = m.get('track_id')
        if t and (m.get('fields') or {}).get('inn') == inn and zq.full(m):
            k = bank_docs.key_for(track_id=t)
            if k != key and not (docs.get(k) or {}).get('bill') and (k, str(t)) not in cand:
                cand.append((k, str(t)))
    arms = armada_bills.states([t for _, t in cand]) if cand else None
    if arms is None:
        return cand
    return [(k, t) for k, t in cand if not armada_bills.bill(arms.get(t))]


async def ask(message, state: FSMContext):
    """True — спросили «одним счётом?» (ответ — кнопкой), False — других заказов нет."""
    data = await state.get_data()
    if data.get('bk_kind') == 'act' or 'bk_extra' in data:
        return False
    more = await run(others, data['bk_key'])
    if not more:
        await state.update_data(bk_extra=[])
        return False
    from utils import bank_docs
    me = (await run(bank_docs.gather, data['bk_key'])).get('track_id') or '?'
    nums = ' + '.join([f'№{me}'] + [f'№{t}' for _, t in more])
    await state.update_data(bk_more=[k for k, _ in more])
    await message.answer(f'У заказчика ещё без счёта: {", ".join("№" + t for _, t in more)}. Выставить одним счётом '
                         '(одна строка на каждый рейс)?', reply_markup=InlineKeyboardMarkup(row_width=1).add(
                             InlineKeyboardButton(text=f'🧾 Одним счётом ({nums})', callback_data='bkg_1'),
                             InlineKeyboardButton(text=f'Только №{me}', callback_data='bkg_0')))
    return True


async def answer(query: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    await state.update_data(bk_extra=data.get('bk_more', []) if query.data == 'bkg_1' else [])
    await query.message.edit_reply_markup(reply_markup=None)
    from handlers.admin.bank_docs import _next
    await _next(query.message, state)


def register_bank_group(dp: Dispatcher):
    dp.register_callback_query_handler(answer, lambda c: c.from_user.id in config.admin and c.data in ('bkg_0', 'bkg_1'),
                                       state='*')
