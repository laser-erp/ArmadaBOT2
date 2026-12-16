"""📮 Документы заказчику: когда отправили и когда получил (Евгений 26.11: «Как мне отмечать дни отправки
документов?» → в «Платёжный календарь», столбцы F/G/M). «💳 Оплаты» → «📮 Документы» → счёт → дата (+ трек)."""
import datetime
import re

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, Message

import config
from utils import bank_store, pay_cal
from utils import back_btn

WHAT = {'sent': 'отправки документов', 'got': 'получения документов заказчиком'}


def _btn(text, data):
    return InlineKeyboardButton(text=text, callback_data=data)


def _d(iso):
    return f'{iso[8:10]}.{iso[5:7]}' if iso else ''


def waiting():
    """Счета, по которым заказчик ещё не получил документы: [(ключ, запись)], свежие сверху."""
    docs = bank_store.load('docs')
    out = [(k, d) for k, d in docs.items() if d.get('bill') and not d.get('docs_got') and d.get('status') != 'paid']  # 7.12: оплачен — документы у заказчика
    return sorted(out, key=lambda x: str(x[1].get('bill_no', '')), reverse=True)


def not_sent():
    return [d for k, d in waiting() if not d.get('docs_sent')]


def parse_date(text, today=None):
    today = today or datetime.date.today()
    m = re.search(r'(\d{1,2})[./](\d{1,2})(?:[./](\d{2,4}))?', text or '')
    if not m:
        return None
    year = int(m.group(3)) if m.group(3) else today.year
    year = year + 2000 if year < 100 else year
    try:
        return datetime.date(year, int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None


async def menu(query: CallbackQuery):
    if query.from_user.id not in config.admin:
        return
    try:  # 7.12: сначала сверить отправку с календарём и письмами Почты
        from utils.busy import run
        from utils.sent_sync import sync
        await run(sync)
    except Exception:
        import logging
        logging.exception('Документы: сверка отправки')
    items = waiting()[:10]
    if not items:
        await query.message.answer('📮 Все заказчики документы получили.')
        return
    m = InlineKeyboardMarkup(row_width=1)
    for k, d in items:
        state = f'в пути с {_d(d["docs_sent"])}' if d.get('docs_sent') else 'не отправлены'
        m.add(_btn(f'№{d.get("bill_no", "")} · {(d.get("name") or "")[:20]} — {state}', f'bkp_k_{k}'))
    await query.message.answer('📮 Документы (счёт, акт, ТТН): отметить дату отправки / получения — выберите счёт:', reply_markup=back_btn.add(m))


async def pick(query: CallbackQuery, state: FSMContext):
    raw = query.data[len('bkp_k_'):]
    key, forced = (raw.split('~', 1) + [''])[:2] if '~' in raw else (raw, '')
    d = bank_store.load('docs').get(key, {})
    # 16.12 (аудит): из карточки приходит явное действие (bkp_k_<key>~sent|got) — не угадываем по docs
    what = forced if forced in ('sent', 'got') else ('got' if d.get('docs_sent') else 'sent')
    await state.update_data(bkp=key, bkp_what=what)
    m = InlineKeyboardMarkup(row_width=3).add(_btn('Сегодня', 'bkp_d_0'), _btn('Вчера', 'bkp_d_1'),
                                              _btn('Другая дата', 'bkp_d_x'))
    if what == 'got':
        m.add(_btn(f'↩️ Изменить дату отправки ({_d(d["docs_sent"])})', 'bkp_resend'))
        m.add(_btn('✏️ Трек-номер' + (f' ({d["track"]})' if d.get('track') else ''), 'bkp_tr'))
        head = (f'📬 №{d.get("bill_no")} · {d.get("name")}: отправлены {_d(d["docs_sent"])}.\n'
                'Когда заказчик получил? От этой даты пойдёт срок оплаты.')
    else:
        head = f'📮 №{d.get("bill_no")} · {d.get("name")}: когда отправили документы?'
    m.add(_btn('📨 Отправил по ЭДО — сегодня', f'bke_{key}'))  # 16.12: счёт и акт по ЭДО — одной кнопкой (F=G=сегодня)
    m.add(_btn('🚫 Отправлять документы не нужно', f'bkp_none_{key}'))  # 16.12: ключ в callback (раньше брался из FSM — можно было пометить чужой счёт)
    await query.message.answer(head, reply_markup=back_btn.add(m))


async def edo(query: CallbackQuery):
    """16.12 (Евгений: «а что в итоге с кнопкой отправил по ЭДО?»): «📨 Отправил по ЭДО — сегодня» — одной кнопкой:
    единая отметка utils/edo_mark.py (order_marks['edo'] + канал, календарь F=G=сегодня, «ЭДО (не почта)», O,
    docs_sent/got). То же делает кнопка «✅ Счёт и акт по ЭДО» в карточке заказа — теперь они согласованы."""
    key = query.data[len('bke_'):]
    d = (bank_store.load('docs') or {}).get(key)
    if not d:
        await query.message.answer('Счёт не нашёл.')
        return
    from utils import edo_mark
    try:
        res = edo_mark.mark(tid=d.get('track_id'), doc_key=key)
    except Exception:
        logging.exception('ЭДО: отметка (ключ %s)', key)
        res = {}
    try:
        await query.answer()
    except Exception:
        pass
    try:
        await query.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    dmy = res.get('date') or f'{datetime.date.today():%d.%m.%Y}'
    await query.message.answer(
        f'✅ №{d.get("bill_no")} · {d.get("name")}: отмечено — счёт и акт отправлены по ЭДО {dmy}. '
        'В календаре: отправка и получение — сегодня, «ЭДО (не почта)».')


async def none(query: CallbackQuery, state: FSMContext):
    """8.12: «бот должен уметь ставить, что отправка документов не требуется» — больше не напоминает.
    16.12 (аудит): ключ — из callback (bkp_none_<key>), а не из общего FSM (иначе можно пометить чужой счёт/None);
    F пишем через verified_row (строка могла съехать), а не по старому cal_row; docs — оба «не требуется»."""
    key = query.data[len('bkp_none_'):] if query.data.startswith('bkp_none_') else ''
    data = await state.get_data()
    if not key:
        key = data.get('bkp') or ''
    if not key:
        await query.message.answer('Устарело — откройте счёт заново («💳 Оплаты» → «📮 Документы»).')
        return
    docs = bank_store.load('docs') or {}
    if key not in docs:
        await query.message.answer('Счёт не нашёл — откройте заново.')
        return
    d = bank_store.save_doc(key, docs_sent='не требуется', docs_got='не требуется')
    try:
        from gs import pay_calendar
        from utils import pay_cal
        row = pay_cal.verified_row(key, d)
        if row:
            pay_calendar.put(row, 'sent', 'не требуется')
    except Exception:
        import logging
        logging.exception('Документы не нужны: пометка в календаре №%s', d.get('bill_no'))
    await query.message.answer(f'✅ №{d.get("bill_no")} · {d.get("name")}: документы отправлять не нужно — больше не напоминаю.')


async def resend(query: CallbackQuery, state: FSMContext):
    await state.update_data(bkp_what='sent')
    m = InlineKeyboardMarkup(row_width=3).add(_btn('Сегодня', 'bkp_d_0'), _btn('Вчера', 'bkp_d_1'),
                                              _btn('Другая дата', 'bkp_d_x'))
    await query.message.answer('Когда отправили документы?', reply_markup=back_btn.add(m))


async def day(query: CallbackQuery, state: FSMContext):
    code = query.data[len('bkp_d_'):]
    if code == 'x':
        await state.set_state('bkp_date')
        await query.message.answer('Напишите дату, например 25.11')
        return
    await _save(query.message, state, datetime.date.today() - datetime.timedelta(days=int(code)))


async def got_date(message: Message, state: FSMContext):
    date = parse_date(message.text)
    if not date:
        await message.answer('Не понял дату. Напишите так: 25.11 или 25.11.2026')
        return
    await state.reset_state(with_data=False)
    await _save(message, state, date)


async def _save(message, state, date):
    data = await state.get_data()
    key, what = data.get('bkp'), data.get('bkp_what', 'sent')
    d = bank_store.load('docs').get(key, {})
    pay_cal.mark(key, what, date.isoformat())
    text = f'✅ №{d.get("bill_no")} · {d.get("name")}: дата {WHAT[what]} — {date.strftime("%d.%m.%Y")}. Записал в «Платёжный календарь».'
    if what == 'sent':
        await state.set_state('bkp_track')
        m = InlineKeyboardMarkup().add(_btn('Без трек-номера', 'bkp_notr'))
        await message.answer(text + '\n\nТрек-номер Почты России? Пришлите цифры или нажмите «Без трек-номера».', reply_markup=m)
    else:
        await message.answer(text + '\nСрок оплаты посчитается в календаре от этой даты.')


async def ask_track(query: CallbackQuery, state: FSMContext):
    await state.set_state('bkp_track')
    await query.message.answer('Пришлите трек-номер Почты России (14 цифр).')


async def got_track(message: Message, state: FSMContext):
    track = re.sub(r'\s', '', message.text or '')
    if not re.fullmatch(r'[A-Za-z0-9]{10,20}', track):
        await message.answer('Не похоже на трек-номер. Пришлите цифры (обычно 14) или нажмите «Без трек-номера».')
        return
    key = (await state.get_data()).get('bkp')
    pay_cal.mark(key, 'track', track)
    await _ask_cost(message, state, f'✅ Трек-номер {track} записал.')


async def no_track(query: CallbackQuery, state: FSMContext):
    await _ask_cost(query.message, state, 'Хорошо, без трек-номера.')


async def _ask_cost(message, state, head):
    """26.11 (Евгений: «также веди расходы на отправку почты») — сумма из чека → столбец N «Почта, ₽»."""
    await state.set_state('bkp_cost')
    m = InlineKeyboardMarkup().add(_btn('Пропустить', 'bkp_nocost'))
    await message.answer(head + '\nСколько стоила отправка (ИТОГ в чеке), ₽? Например 143,60', reply_markup=m)


async def got_cost(message: Message, state: FSMContext):
    m = re.search(r'\d+(?:[.,]\d{1,2})?', (message.text or '').replace(' ', ''))
    if not m:
        await message.answer('Пришлите сумму цифрами, например 143,60, или нажмите «Пропустить».')
        return
    cost = float(m.group().replace(',', '.'))
    await state.reset_state(with_data=False)
    pay_cal.mark((await state.get_data()).get('bkp'), 'post', cost)
    await message.answer(f'✅ Почта: {cost:.2f} ₽ — записал в календарь. Когда заказчик получит — «💳 Оплаты» → «📮 Документы».'
                         .replace('.', ',', 1))


async def no_cost(query: CallbackQuery, state: FSMContext):
    await state.reset_state(with_data=False)
    await query.message.answer('Хорошо. Когда заказчик получит — «💳 Оплаты» → «📮 Документы».')


def register_bank_post(dp: Dispatcher):
    dp.register_callback_query_handler(menu, lambda c: c.data == 'bkp_list', state='*')
    dp.register_callback_query_handler(pick, lambda c: c.data.startswith('bkp_k_'), state='*')
    dp.register_callback_query_handler(resend, lambda c: c.data == 'bkp_resend', state='*')
    dp.register_callback_query_handler(none, lambda c: c.data == 'bkp_none' or c.data.startswith('bkp_none_'), state='*')
    dp.register_callback_query_handler(edo, lambda c: c.data.startswith('bke_'), state='*')  # 16.12: отправил по ЭДО — сегодня
    dp.register_callback_query_handler(day, lambda c: c.data.startswith('bkp_d_'), state='*')
    dp.register_callback_query_handler(ask_track, lambda c: c.data == 'bkp_tr', state='*')
    dp.register_callback_query_handler(no_track, lambda c: c.data == 'bkp_notr', state='*')
    dp.register_message_handler(got_date, state='bkp_date')
    dp.register_message_handler(got_track, state='bkp_track')
    dp.register_callback_query_handler(no_cost, lambda c: c.data == 'bkp_nocost', state='*')
    dp.register_message_handler(got_cost, state='bkp_cost')
