"""«📮 Оригиналы не отправлены» (Евгений 7.12): список заказчиков с неотправленными оригиналами и кнопка
«📮 Одним письмом (№16, №18)» — сразу к оформлению письма в «Почта Бизнес» (handlers/admin/pochta_letter.offer)."""
from aiogram import Dispatcher
from aiogram.types import CallbackQuery, Message, InlineKeyboardButton, InlineKeyboardMarkup

import config
from utils.busy import run


def _btn(t, d):
    return InlineKeyboardButton(text=t, callback_data=d)


def markup(items):
    m = InlineKeyboardMarkup(row_width=1)
    for who, tids in items[:8]:
        nums = ', '.join('№' + t for t in tids)
        m.add(_btn(('📮 Одним письмом ' if len(tids) > 1 else '📮 Письмо ') + f'{who[:18]}: {nums}'[:60], f'pl_{tids[0]}'))
    m.add(_btn('🔙 Назад', 'menu_close'))
    return m


def mates(today=None):
    """7.12: [(заказчик, счёт №, с каким оформленным и не сданным конвертом)] — «📎 Положить в конверт с №83»."""
    from utils import bank_store
    from utils.open_letter import open_for
    docs = bank_store.load('docs')
    out = []
    for d in docs.values():
        if d.get('bill') and not d.get('docs_sent') and d.get('status') != 'paid':
            o = open_for(d.get('inn'), today, docs)
            if o and o['bill_no'] != d.get('bill_no'):
                out.append((d.get('name') or '', d.get('bill_no'), o['bill_no']))
    return out


async def attach_btn(query: CallbackQuery):
    if query.from_user.id not in config.admin:
        return
    from utils.sent_sync import attach
    _, bill, with_bill = query.data.split('_')
    text = await run(attach, bill, with_bill)
    await query.message.answer('✅ ' + text if text else 'Не нашёл счёт или отправку того письма.')


def _short(s, n=22):
    return s if len(s) <= n else s[:n - 1] + '…'


async def show(message):
    from utils import to_send
    try:
        from utils.sent_sync import sync as sent_sync
        await run(sent_sync)
    except Exception:
        import logging
        logging.exception('Оригиналы: сверка отправки')
    if getattr(message, 'bot', None):  # 8.12: сначала спросить Почту, потом показывать «сдайте на почте»
        from utils.scheduler import post_track_job
        await post_track_job(message.bot)
    items = await run(to_send.pending)
    m = markup(items) if items else None
    if m:
        for who, bill, with_bill in await run(mates):  # «Мирончук №84 ушёл в конверте с №83»
            m.inline_keyboard.insert(0, [_btn(f'📎 №{bill} — в конверт с №{with_bill} (ещё у вас)', f'tsa_{bill}_{with_bill}')])
    ready = await run(to_send.unhanded)  # 7.12: конверт оформлен, но ещё не сдан на почте
    if ready:
        from aiogram.types import InlineKeyboardMarkup
        m = m or InlineKeyboardMarkup(row_width=1)
        for who, tids, _ in ready:
            m.add(_btn(f'✅ Сдал на почте: {_short(who)} №{"-№".join(tids)}', 'plh_' + '-'.join(tids)))
    await message.answer(to_send.text(items, ready), reply_markup=m)


async def btn(query: CallbackQuery):
    if query.from_user.id in config.admin:
        await show(query.message)


async def cmd(message: Message):
    if message.from_user.id in config.admin:
        await show(message)


def register_to_send(dp: Dispatcher):
    dp.register_callback_query_handler(btn, lambda c: c.data == 'tosend', state='*')
    dp.register_callback_query_handler(attach_btn, lambda c: c.data.startswith('tsa_'), state='*')
    dp.register_message_handler(cmd, lambda m: m.from_user.id in config.admin, commands=['originaly'], state='*')
