"""Админ прислал фото/файл без кнопки — бот сам понимает, что это (Евгений 30.11: «он должен понимать, какие
документы я ему присылаю»; utils/doc_kind.py). Чек магазина → «💸 Внести в расходы». СТС/ВУ/договор аренды/наша карточка → «положить в пакет
перевозчика?»; карточка/договор заказчика → реквизиты (как раньше); заявка → как раньше; остальное — называет,
что это, и спрашивает: «📄 Это заявка» / «🚫 Ничего»."""
import logging
import os
import shutil

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, Message

from utils import pack_store, zayavka_store as store
from utils.busy import run
from utils.doc_kind import kind, PACK


def _btn(text, data):
    return InlineKeyboardButton(text=text, callback_data=data)


async def route(message: Message, state: FSMContext, zid, src, text, how, fields):
    """True — разобрались здесь (заявку не создаём сразу)."""
    k, title = kind(text, fields)
    if k == 'zayavka':
        return False
    await state.update_data(dk={'zid': zid, 'src': src, 'text': text, 'how': how, 'kind': k,
                                'fields': {**fields, 'date': fields['date'].strftime('%d.%m.%Y') if hasattr(
                                    fields.get('date'), 'strftime') else fields.get('date', '')}})
    m = InlineKeyboardMarkup(row_width=2)
    if k in PACK:
        label = PACK[k]
        if k in ('sts', 'vu'):
            m.row(_btn('📁 В пакет — лицевая', 'dk_p_1'), _btn('📁 — оборот', 'dk_p_2'))
        else:
            m.add(_btn(f'📁 В пакет «Данные перевозчика»', 'dk_p_0'))
        m.row(_btn('📄 Нет, это заявка', 'dk_z'), _btn('🚫 Ничего', 'dk_x'))
        await message.answer(f'🔎 Это {title}. Положить в пакет «Данные перевозчика» ({label})?', reply_markup=m)
        return True
    if k == 'receipt_shop':  # 2.12: чек магазина → расход на машину (кнопка «💸 Расход»)
        # 16.12 (Евгений: «а бот сам из чека не может читать? нужно вписывать что купил?»): разбираем чек —
        # что куплено, сумма, где/АЗК, дата (нейросеть + правила) и запоминаем; кнопка сразу подставит всё в расход.
        from utils import shop_receipt
        info = {}
        try:
            info = await run(shop_receipt.parse, text)
        except Exception:
            logging.exception('Чек: не разобрали')
        name, s = info.get('name') or 'покупка', info.get('sum') or 0
        sup, dt = info.get('supplier') or '', info.get('date') or ''
        rec = {'name': name, 'sum': s, 'supplier': sup, 'date': dt, 'src': src, 'zid': zid}
        try:
            shop_receipt.save_ctx(zid, rec, message.from_user.id)
            d = (await state.get_data()).get('dk') or {}
            d['receipt'] = rec
            await state.update_data(dk=d)
        except Exception:
            logging.exception('Чек: не сохранили контекст')
        if s:
            m.row(_btn('💸 Внести в расходы', f'expense_start_{zid}'), _btn('🚫 Ничего', 'dk_x'))
            await message.answer(f'🧾 Кассовый чек: {name} — {s} ₽' + (f', {sup}' if sup else '')
                                 + (f' ({dt})' if dt else '') + '. Внести в расходы на машину?', reply_markup=m)
        else:
            m.row(_btn('💸 Внести в расходы', 'expense_start'), _btn('🚫 Ничего', 'dk_x'))
            await message.answer('🧾 Это кассовый чек магазина. Внести в расходы на машину?', reply_markup=m)
        return True
    if k in ('card', 'contract', 'unknown'):
        from handlers.admin.bank_card import try_card  # карточка / договор заказчика — реквизиты в «Заказчики»
        if await try_card(message, text, fields):
            shutil.rmtree(store.path(zid), ignore_errors=True)
            return True
    if k == 'unknown':  # 30.11: журнал для Claude — по тексту дописывается правило
        from utils.learn_log import note as log
        log('Не понял документ (прислал админ)', (text or '')[:1200], [src])
    m.row(_btn('📄 Это заявка', 'dk_z'), _btn('🚫 Ничего', 'dk_x'))
    note = '' if k == 'unknown' else '\nДелать с ним пока нечего — скажите, если нужно что-то конкретное.'
    await message.answer(f'🔎 {"Не понял, что это" if k == "unknown" else "Это " + title}.{note}', reply_markup=m)
    return True


async def to_pack(query: CallbackQuery, state: FSMContext):
    dk = (await state.get_data()).get('dk') or {}
    if not dk.get('src') or not os.path.exists(dk['src']):
        await query.message.answer('Файл устарел — пришлите ещё раз.')
        return
    label, side = PACK[dk['kind']], query.data[len('dk_p_'):]
    if side in ('0', '1'):
        pack_store.drop(label)  # новый документ / лицевая сторона — заменяем старые
    path = pack_store.add(label, os.path.splitext(dk['src'])[1] or '.jpg')
    shutil.copy(dk['src'], path)
    await run(pack_store.shrink, path)
    shutil.rmtree(store.path(dk['zid']), ignore_errors=True)
    await query.message.edit_reply_markup(reply_markup=None)
    from handlers.admin.pack_upload import status, missing
    more = '' if not missing() else '\n\nЕщё не хватает — пришлите следующий документ так же, без кнопок.'
    await query.message.answer(f'📁 Положил в пакет: {label}' + {'1': ' (лицевая)', '2': ' (оборот)'}.get(side, '') +
                               '\n\n' + status() + more)


async def as_zayavka(query: CallbackQuery, state: FSMContext):
    dk = (await state.get_data()).get('dk') or {}
    if not dk.get('src'):
        await query.message.answer('Файл устарел — пришлите ещё раз.')
        return
    await query.message.edit_reply_markup(reply_markup=None)
    import datetime
    from handlers.admin.zayavka import finish
    fields = dict(dk['fields'])
    try:
        fields['date'] = datetime.datetime.strptime(fields.get('date') or '', '%d.%m.%Y').date()
    except ValueError:
        fields['date'] = None
    async with query.bot['session_factory']() as db:
        await finish(query.message, state, db, dk['zid'], dk['src'], dk['text'], dk['how'], fields)


async def nothing(query: CallbackQuery, state: FSMContext):
    dk = (await state.get_data()).get('dk') or {}
    if dk.get('zid'):
        shutil.rmtree(store.path(dk['zid']), ignore_errors=True)
    await query.message.edit_reply_markup(reply_markup=None)
    await query.message.answer('Хорошо, ничего не делаю.')


def register_doc_intake(dp: Dispatcher):
    dp.register_callback_query_handler(to_pack, lambda c: c.data.startswith('dk_p_'), state='*')
    dp.register_callback_query_handler(as_zayavka, lambda c: c.data == 'dk_z', state='*')
    dp.register_callback_query_handler(nothing, lambda c: c.data == 'dk_x', state='*')
