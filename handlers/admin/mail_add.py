"""✉️ Почта заказчика, когда её нет в карточке (Евгений 14.12: «бот не даёт возможности добавить почту.
После добавления он смог бы запросить карточку»). Кнопка «➕ Указать почту заказчика» → e-mail → в карточку
заказчика → сразу запрос реквизитов / почтового адреса / карточки предприятия (или меню «что запросить»)."""
import logging
import re

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, Message

from utils import bank_store
from utils.busy import run

STATE = 'ma_email'
RX = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]{2,}$')
CANCEL = ('отмена', 'назад', 'стоп')


def add(markup, inn):
    """Кнопка в карточке заявки: указать почту заказчика, если её ещё нет."""
    if inn and not bank_store.client(inn).get('email'):
        markup.add(InlineKeyboardButton(text='➕ Почта заказчика', callback_data='ma_card'))
    return markup


def _name(inn):
    return bank_store.client(inn).get('name') or ''


async def _ask(query, state, mode, inn, zid=''):
    if not inn:
        await query.message.answer('У заказчика нет ИНН — сначала впишите заказчика (✏️ Заказчик).')
        return
    await state.update_data(ma={'mode': mode, 'inn': str(inn), 'zid': zid or ''})
    await state.set_state(STATE)
    try:
        await query.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    who = _name(inn)
    m = InlineKeyboardMarkup().add(InlineKeyboardButton(text='↩️ Отмена', callback_data='ma_x'))
    await query.message.answer(
        f'✉️ Напишите почту заказчика{(" " + who) if who else ""} — запомню в карточку и отправлю запрос. '
        'Например: info@company.ru\n(«отмена» — передумал)', reply_markup=m)


async def open_cb(query: CallbackQuery, state: FSMContext):
    d = await state.get_data()
    mode, inn, zid = 'req', '', ''
    if query.data == 'ma_pa':
        mode = 'post'
        inn = (d.get('pa') or {}).get('inn') or ''
    elif query.data == 'ma_kc':
        mode = 'kcard'
        inn = (d.get('kc') or {}).get('inn') or ''
    elif query.data == 'ma_card':
        mode = 'card'
        zid = d.get('zv') or ''
        if zid:
            from utils import zayavka_store as store
            inn = ((store.load(zid) or {}).get('fields') or {}).get('inn') or ''
    else:
        rq = d.get('rq') or {}
        inn = rq.get('inn') or ''
        zid = rq.get('zid') or ''
        if not inn and zid:
            from utils import zayavka_store as store
            inn = ((store.load(zid) or {}).get('fields') or {}).get('inn') or ''
    await _ask(query, state, mode, inn, zid)


async def got_email(message: Message, state: FSMContext):
    text = (message.text or '').strip()
    if text.lower() in CANCEL:
        await state.reset_state(with_data=False)
        await message.answer('Хорошо, почту не записываю.')
        return
    if not RX.match(text):
        await message.answer('Не похоже на почту. Напишите ещё раз, например info@company.ru, или «отмена».')
        return
    d = (await state.get_data()).get('ma') or {}
    inn = str(d.get('inn') or '')
    if not inn:
        await state.reset_state(with_data=False)
        await message.answer('Не понял, чей это заказчик — начните с карточки заявки.')
        return
    bank_store.save_client(inn, email=text)
    await state.reset_state(with_data=False)
    name = _name(inn)
    mode = d.get('mode') or 'req'
    from handlers.admin import req_ask, post_addr, card_request
    try:
        if mode == 'req':
            await run(req_ask.send, inn, name, {'to': text, 'why': 'карточка заказчика', 'box': 'info'})
            await message.answer(f'✅ Почта заказчика сохранена: {text}'
                                 f'\n✉️ Запросил реквизиты у {text}. Ответят карточкой или текстом — запишу в карточку заказчика.')
            return
        if mode == 'post':
            await run(post_addr.send, inn, {'to': text, 'why': 'карточка заказчика', 'box': 'info'})
            await message.answer(f'✅ Почта заказчика сохранена: {text}'
                                 f'\n✉️ Запросил почтовый адрес у {text}. Ответят — запишу адрес в карточку заказчика.')
            return
        if mode == 'kcard':
            await run(card_request.send, inn, {'to': text, 'why': 'карточка заказчика', 'box': 'info'})
            await message.answer(f'✅ Почта заказчика сохранена: {text}'
                                 f'\n✉️ Запросил карточку предприятия у {text}. Ответят — запишу реквизиты в карточку заказчика.')
            return
    except Exception as e:
        logging.exception('Почта заказчика: запрос не отправился')
        await message.answer(f'✅ Почту записал, но письмо не отправилось: {str(e)[:200]}')
        return
    # mode == 'card': почта сохранена — предложить, что запросить у заказчика
    from utils.zayavka_req import lack_list
    from utils import zayavka_store as store
    from handlers.admin.card_request import track_of
    m = InlineKeyboardMarkup(row_width=1)
    zid = d.get('zid') or ''
    if zid and lack_list(inn, name):
        m.add(InlineKeyboardButton(text='✉️ Запросить реквизиты', callback_data=f'rq_{zid}'))
    if post_addr.need(inn):
        tid = track_of(inn)
        m.add(InlineKeyboardButton(text='✉️ Запросить почтовый адрес', callback_data=f'pa_{inn}_{tid}'))
    if m.inline_keyboard:
        await message.answer(f'✅ Почта заказчика сохранена: {text}. Что запросить у заказчика?', reply_markup=m)
    else:
        await message.answer(f'✅ Почта заказчика сохранена: {text}. Остальное о заказчике уже есть.')


async def cancel(query: CallbackQuery, state: FSMContext):
    await state.reset_state(with_data=False)
    await query.message.answer('Хорошо, почту не записываю.')


def register_mail_add(dp: Dispatcher):
    dp.register_callback_query_handler(open_cb, lambda c: c.data in ('ma_rq', 'ma_pa', 'ma_kc', 'ma_card'), state='*')
    dp.register_callback_query_handler(cancel, lambda c: c.data == 'ma_x', state='*')
    dp.register_message_handler(got_email, state=STATE)
