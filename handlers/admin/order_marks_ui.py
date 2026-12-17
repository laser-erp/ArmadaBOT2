"""Отметки карточки заказа: «✅ счёт и акт по ЭДО», «✅ ЭТрН оформлена/подписана» (11.12).
Вынесено из order_card.py (файл был 205 строк). Хранение — utils/order_marks."""
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery

import config
from utils import order_marks

WORDS = {'edo': 'Счёт и акт — по ЭДО', 'etrn': 'ЭТрН — оформлена', 'etrn_ok': 'ЭТрН — подписана'}


def mark_of(tid, what):
    """Отметка по заказу: 'edo' — счёт и акт по ЭДО, 'etrn' — ЭТрН оформлена, 'etrn_ok' — подписана."""
    return order_marks.get(tid, what)


def mark(tid, what):
    return order_marks.set_(tid, what)


async def mark_btn(query: CallbackQuery, state: FSMContext):
    """Нажали «✅ …» — поставить дату, убрать кнопки, ответить."""
    code, tid = (query.data or '').split('_', 1)
    what = {'oed': 'edo', 'oet': 'etrn', 'oeo': 'etrn_ok'}.get(code, '')  # oet — старые сообщения
    if not what:
        return
    if what == 'edo':  # 17.12: сначала спросить дату отправки — «сегодня» по умолчанию
        from handlers.admin import edo_date
        await edo_date.ask(query, state, tid=tid, title=f'Заказ №{tid}')
        return
    else:
        day = order_marks.set_(tid, what)
        if what == 'etrn_ok':
            order_marks.clear(tid, 'etrn_wait')
    await query.message.answer(f'✅ Заказ №{tid}: {WORDS[what]} ({day}).')
    try:
        await query.message.edit_reply_markup(reply_markup=None)  # карточка/напоминание — кнопки убрать
    except Exception:
        pass


def register_order_card_marks(dp):
    dp.register_callback_query_handler(mark_btn, lambda c: (c.data or '').startswith(('oed_', 'oet_', 'oeo_'))
                                       and c.from_user.id in config.admin, state='*')
