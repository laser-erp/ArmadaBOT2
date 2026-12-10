"""🧾 Счёт / 📄 Акт в банке Точка (Евгений 25.11). Можно в любой момент: из заявки до рейса (предоплата),
после расчёта заказа, из «💳 Оплаты». Срок оплаты выбирает админ (бот подсказывает из заявки и помнит по заказчику).
"""
import io
import logging

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, InputFile, Message

import config
from utils import act_text, bank_store
from utils.busy import busy, run

KIND = {'b': 'bill', 'a': 'act', '2': 'both'}
TITLE = {'bill': 'счёт', 'act': 'акт', 'both': 'счёт и акт'}


def _btn(text, data):
    return InlineKeyboardButton(text=text, callback_data=data)


def _rub(x):
    return f'{float(x or 0):,.0f}'.replace(',', ' ')


async def menu(message, key, head=''):
    """Что выставить по заявке/заказу."""
    from utils import bank_docs, tochka
    if not tochka.enabled():
        return
    from utils.doc_key import find  # 9.12: счёт мог быть выставлен «с другой стороны» (по заказу / по заявке) — показать его
    key = await run(find, key)
    info = await run(bank_docs.gather, key)
    doc = bank_store.load('docs').get(key, {})
    m = InlineKeyboardMarkup(row_width=2)
    if not doc.get('bill'):
        m.insert(_btn('🧾 Счёт', f'bk_b_{key}'))
    if not doc.get('act'):
        m.insert(_btn('📄 Акт', f'bk_a_{key}'))
    if not doc.get('bill') and not doc.get('act'):
        m.add(_btn('🧾 + 📄 Счёт и акт', f'bk_2_{key}'))
    if doc.get('bill') or doc.get('act'):  # 8.12 (Евгений: «отправить счёт и акт на почту ещё раз» — кнопки не было)
        m.add(_btn('📧 Отправить заказчику на почту', f'bkm_{key}'))
    m.add(_btn('✏️ Изменить назначение платежа', f'bkpu_{key}'))  # 7.12 (Евгений)
    m.row(_btn('Не нужно', 'bk_no'), _btn('🔙 Назад', 'menu_close'))  # 7.12 (Евгений): «тоже нет кнопки НАЗАД»
    done = ''.join([f'\n✅ Счёт №{doc["bill_no"]} выставлен' if doc.get('bill') else '',
                    '\n✅ Акт создан' if doc.get('act') else ''])
    if info.get('track_id') and not doc.get('bill'):  # 2.12: заказ за наличные — счёт и акт не нужны (Ракета)
        from utils import trip_state
        if (await run(trip_state.state, info['track_id']))['cash']:
            done += '\n💵 Оплата наличными — счёт и акт не нужны. Выставляйте, только если заказчик просит.'
    await message.answer(f'{head}🧾 Документы: {info["customer"] or "—"}, {_rub(info["amount"])} ₽ без НДС{done}\n\n'
                         f'{bank_docs.text_line(info)}', reply_markup=m)


async def choose(query: CallbackQuery, state: FSMContext):
    if query.from_user.id not in config.admin:
        return
    _, k, key = query.data.split('_', 2)
    from utils.doc_key import find  # 9.12: старая кнопка из чата — тоже не даёт выставить второй счёт
    key = await run(find, key)
    doc = bank_store.load('docs').get(key, {})
    if (KIND[k] == 'bill' and doc.get('bill')) or (KIND[k] == 'act' and doc.get('act')) \
            or (KIND[k] == 'both' and (doc.get('bill') or doc.get('act'))):
        await query.message.answer(f'ℹ️ По этому заказу уже выставлено: {"счёт №" + str(doc.get("bill_no", "")) if doc.get("bill") else ""}'
                                   f'{" и " if doc.get("bill") and doc.get("act") else ""}{"акт" if doc.get("act") else ""}. Второй не создаю.')
        await menu(query.message, key)
        return
    await state.update_data(bk_key=key, bk_kind=KIND[k], bk_req_ok=False, bk_extra=None)
    data = await state.get_data()
    data.pop('bk_extra', None)
    data.pop('bk_dup_ok', None)
    await state.set_data(data)
    from handlers.admin.bank_dup import guard  # 9.12: сейф от дубля (тот же заказчик, сумма, дата, маршрут)
    if await guard(query.message, state, key, KIND[k]):
        return
    from handlers.admin.bank_group import ask  # 1.12: у заказчика ещё заказы без счёта — одним счётом?
    if await ask(query.message, state):
        return
    await _next(query.message, state)


async def _next(message, state):
    """Чего не хватает — спросить; всё есть — срок (для счёта) или сразу создать."""
    from utils import bank_docs
    data = await state.get_data()
    info = await run(bank_docs.gather, data['bk_key'])
    if not info['inn']:
        await state.set_state('bk_inn')
        await message.answer(f'Напишите ИНН заказчика «{info["customer"] or "—"}» (10 или 12 цифр).')
        return
    if not info['amount']:
        await state.set_state('bk_amount')
        await message.answer('Напишите сумму без НДС (числом).')
        return
    from utils import requisites  # 25.11: реквизиты заказчика — не хватает, предложить вставить
    lack = requisites.missing(info['req'], bank_docs.side(info)['type'])
    if lack and not data.get('bk_req_ok'):
        m = InlineKeyboardMarkup(row_width=1).add(_btn('✏️ Вставить реквизиты заказчика', 'bkr_paste'),
                                                  _btn('✉️ Запросить у заказчика', f'rqi_{info["inn"]}'),  # 9.12
                                                  _btn('Выставить без них', 'bkr_skip'))
        await message.answer(f'Реквизиты {info["customer"]}: не хватает — {", ".join(lack)}.\n'
                             'Вставьте карточку предприятия или реквизиты текстом (из письма, сайта) — запомню.',
                             reply_markup=m)
        return
    if data['bk_kind'] == 'act':
        from handlers.admin.bank_number import ask_number
        await ask_number(message, state, None)
        return
    # 1.12 (Евгений): срок в счёт не ставим — счёт уходит вместе с документами, срок считается от их ПОЛУЧЕНИЯ
    # («Платёжный календарь»: условие и дни — из заявки). Вопрос «срок оплаты?» больше не задаём.
    from handlers.admin.bank_number import ask_number
    await ask_number(message, state, '0')


async def got_inn(message: Message, state: FSMContext):
    from utils import bank_docs
    inn = ''.join(ch for ch in message.text if ch.isdigit())
    if len(inn) not in (10, 12):
        await message.answer('ИНН — 10 цифр (ООО) или 12 (ИП). Напишите ещё раз.')
        return
    info = await run(bank_docs.gather, (await state.get_data())['bk_key'])
    names = bank_store.load('names')
    names[(info['customer'] or '').lower()] = inn
    bank_store.save('names', names)
    await state.reset_state(with_data=False)
    await _next(message, state)


async def got_amount(message: Message, state: FSMContext):
    from gs.order_write import number
    value = number(message.text)
    if not isinstance(value, (int, float)) or value <= 0:
        await message.answer('Напишите сумму числом, например 8000.')
        return
    key = (await state.get_data())['bk_key']
    if not key.startswith('t'):
        from utils import zayavka_store as store
        meta = store.load(key)
        store.save(key, fields={**meta.get('fields', {}), 'price': value})
    await state.reset_state(with_data=False)
    await _next(message, state)


async def term(query: CallbackQuery, state: FSMContext):
    await query.message.edit_reply_markup(reply_markup=None)
    from handlers.admin.bank_number import ask_number
    await ask_number(query.message, state, query.data[len('bkt_'):])


async def create(message, state, term_code, number=None):
    from utils import bank_docs, tochka
    data = await state.get_data()
    key, kind = data['bk_key'], data['bk_kind']
    try:
        async with busy(message, f'Формирую {TITLE[kind]}, ожидайте… (банк Точка — до минуты)'):  # 7.12 (Евгений)
            doc = await run(bank_docs.create, key, kind, term_code, number, tuple(data.get('bk_extra') or ()))
            files = []
            for k in ('bill', 'act'):
                if doc.get(k) and (kind == 'both' or KIND.get(kind[0]) == k or kind == k):
                    from utils import pdf_brand  # подпись/печать (и логотип на акте) — как уйдёт заказчику
                    raw = await run(tochka.pdf, k, bank_store.load('state')['code'], doc[k])
                    files.append((k, await run(pdf_brand.apply, raw, k)))
    except Exception as e:
        logging.exception('Точка: не создали %s по %s', kind, key)
        await message.answer(f'❌ Банк не принял документ: {str(e)[:200]}\nДанные не потеряны — попробуйте ещё раз.')
        return
    for k, content in files:
        name = f'{"Счёт" if k == "bill" else "Акт"} {doc.get("bill_no", "")} {doc["name"]}.pdf'
        await message.answer_document(InputFile(io.BytesIO(content), filename=name))
    due = f', оплатить до {doc["due"][8:10]}.{doc["due"][5:7]}' if doc.get('due') and kind != 'act' else ''
    m = InlineKeyboardMarkup().add(_btn('📧 Отправить заказчику', f'bkm_{key}'))  # 9.12: дальше — что отправить (bank_choose)
    await message.answer(f'✅ Готово: {TITLE[kind]}{due}. Документ — в «Документообороте» Точки '
                         f'(там можно подписать и поставить печать).', reply_markup=m)
    await state.reset_state(with_data=False)
    from handlers.admin.bill_then_pack import after_bill  # 8.12: заказ уже выполнен → сразу пакет к отправке
    await after_bill(message, key)
    # 25.11 (Евгений): «да — подтягиваются не выставленные, нет — выходим в главное меню»
    await message.answer('Ещё будете выставлять счета?', reply_markup=InlineKeyboardMarkup(row_width=2).add(
        _btn('Да', 'bk_new'), _btn('Нет', 'bk_home')))


async def home(query: CallbackQuery, state: FSMContext):
    from keyboard.key_admin import admin_menu
    await query.message.edit_reply_markup(reply_markup=None)
    await query.message.answer('Админ-панель', reply_markup=admin_menu())


async def skip(query: CallbackQuery):
    """«Не нужно» — сообщение убираем целиком (Евгений 2.12: «нужно чтобы полностью пропадало»)."""
    try:
        await query.message.delete()
    except Exception:
        await query.message.edit_reply_markup(reply_markup=None)


def register_bank_docs(dp: Dispatcher):
    dp.register_callback_query_handler(choose, lambda c: c.data[:5] in ('bk_b_', 'bk_a_', 'bk_2_'), state='*')
    dp.register_callback_query_handler(term, lambda c: c.data.startswith('bkt_'), state='*')
    dp.register_callback_query_handler(skip, lambda c: c.data == 'bk_no', state='*')
    dp.register_callback_query_handler(home, lambda c: c.data == 'bk_home', state='*')
    dp.register_message_handler(got_inn, state='bk_inn')
    dp.register_message_handler(got_amount, state='bk_amount')
    from handlers.admin.bank_purpose import register_bank_purpose
    register_bank_purpose(dp)
    from handlers.admin.bank_sel import register_bank_sel
    register_bank_sel(dp)
    from handlers.admin.bank_dup import register_bank_dup
    register_bank_dup(dp)
    from handlers.admin.bank_mail import register_bank_mail
    register_bank_mail(dp)
    from handlers.admin.bank_req import register_bank_req
    register_bank_req(dp)
    from handlers.admin.bank_number import register_bank_number
    register_bank_number(dp)
