"""🧾 Чек Почты России от админа (фото без кнопки) → «Платёжный календарь»: дата отправки, трек, стоимость почты.
Евгений 26.11: «А если я боту буду присылать чеки?» → «Делать». Вызывается из handlers/admin/zayavka.got
до заявки/карточки. Рейс выбирает админ (кандидаты — неотправленные рейсы этого получателя); одно письмо на
несколько рейсов — «Ещё рейс в этом письме?», стоимость почты пишем один раз."""
import datetime
import re  # noqa: F401

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, Message

from utils import bank_store
from utils.busy import run


def _btn(text, data):
    return InlineKeyboardButton(text=text, callback_data=data)


def _head(r):
    d = r.get('date')
    when = f'{d[8:10]}.{d[5:7]}.{d[:4]}' if d else 'не разобрал — поставлю сегодня'
    cost = f'\nПочта: {r["cost"]:.2f} ₽'.replace('.', ',') if r.get('cost') else '\nПочта: не разобрал'
    return (f'🧾 Чек Почты России\nПолучатель: {r.get("to") or "не разобрал"}\nОтправлено: {when}'
            f'\nТрек: {r.get("track") or "не разобрал"}{cost}')


def _rows_markup(rows, picked, done=False):
    m = InlineKeyboardMarkup(row_width=1)
    for row, name, amount, trip in rows[:10]:
        if row not in picked:
            m.add(_btn(f'📮 {trip} · {name[:20]} · {amount}', f'rc_r_{row}'))
    if not done:
        m.row(_btn('✏️ Трек', 'rc_e_track'), _btn('📅 Дата', 'rc_e_date'), _btn('💰 Почта ₽', 'rc_e_cost'))
    m.add(_btn('✅ Готово' if done else '🚫 Отмена', 'rc_done' if done else 'rc_x'))
    return m


async def try_receipt(message: Message, state: FSMContext, text, src=''):
    from utils.post_receipt import parse
    r = parse(text)
    if not r:
        return False
    from gs.pay_calendar import unsent_rows
    from utils.post_receipt import same_customer
    rows = await run(unsent_rows)
    mine = [x for x in rows if r['to'] and same_customer(r['to'], x[1])]
    if not mine and r.get('index'):  # 1.12: по индексу — почтовый адрес заказчика в «Заказчиках» (191002 — «Ракета»)
        from utils import bank_store
        names = [c.get('name') for c in bank_store.load('clients').values() if r['index'] in str(c.get('post_address', ''))]
        mine = [x for x in rows if any(n and same_customer(n, x[1]) for n in names)]
    lost = [n for k, n in (('track', 'трек'), ('to', 'получателя'), ('date', 'дату'), ('cost', 'сумму')) if not r.get(k)]
    if lost:  # 30.11: журнал для Claude — что не прочиталось с чека
        from utils.learn_log import note
        note('Чек Почты: не разобрал ' + ', '.join(lost), (text or '')[:1200])
    r['date'] = r['date'].isoformat() if r.get('date') else ''
    if src:  # 1.12: фото чека — сохранить (уйдёт заказчику, у кого оплата «по фото ТТН и корешку почты»)
        import os
        import shutil
        os.makedirs('files/receipts', exist_ok=True)
        r['img'] = f'files/receipts/{datetime.datetime.now():%Y%m%d-%H%M%S}{os.path.splitext(src)[1] or ".jpg"}'
        shutil.copy(src, r['img'])
    await state.update_data(rcpt={**r, 'picked': [], 'rows': mine or rows, 'matched': bool(mine)})
    ask = 'К какому рейсу этот чек?' if mine else 'Рейс этого получателя не нашёл — выберите из неотправленных:'
    await message.answer(_head(r) + '\n\n' + ask, reply_markup=_rows_markup(mine or rows, []))
    return True


def _apply(row, r, first):
    """В потоке: календарь + запись счёта бота с этой строкой (чтобы сводка 10:00 не напоминала)."""
    from gs import pay_calendar
    date = r.get('date') or datetime.date.today().isoformat()
    pay_calendar.put(row, 'sent', date)
    if r.get('track'):
        pay_calendar.put(row, 'track', r['track'])
    if first and r.get('cost'):
        pay_calendar.put(row, 'post', r['cost'])
    # 16.12 (аудит): ищем документ не только по старому cal_row, но и по номеру счёта из строки (cal_row мог съехать)
    bill = ''
    try:
        from gs import pay_calendar as _pc
        _rows = _pc._ws().get_all_values()
        _cur = list(_rows[row - 1]) + [''] * 16 if 0 < row <= len(_rows) else [''] * 16
        _m = re.match(r'\s*Сч[её]т\s*№\s*(\d+)', str(_cur[4]))
        bill = _m.group(1) if _m else ''
    except Exception:
        bill = ''
    for key, d in bank_store.load('docs').items():
        if d.get('cal_row') == row or (bill and str(d.get('bill_no') or '') == bill):
            bank_store.save_doc(key, docs_sent=date, **({'track': r['track']} if r.get('track') else {}),
                                **({'post_cost': r['cost']} if first and r.get('cost') else {}))


async def pick(query: CallbackQuery, state: FSMContext):
    r = (await state.get_data()).get('rcpt')
    if not r:
        await query.message.answer('Чек устарел — пришлите фото ещё раз.')
        return
    row = int(query.data[len('rc_r_'):])
    await run(_apply, row, r, not r['picked'])
    r['picked'].append(row)
    await state.update_data(rcpt=r)
    name = next((x[1] for x in r['rows'] if x[0] == row), '')
    left = [x for x in r['rows'] if x[0] not in r['picked']]
    try:  # 1.12 (Евгений: «почему не даёт варианты?») — кнопки убираем, но выбор оставляем видным под вопросом
        trip = next((f'{x[3]} · {x[1]} · {x[2]}' for x in r['rows'] if x[0] == row), name)
        await query.message.edit_text((query.message.text or '') + f'\n\n👉 Выбран рейс: {trip}', reply_markup=None)
    except Exception:
        await query.message.edit_reply_markup(reply_markup=None)
    text = f'✅ {name}: отправка {_d(r)}, трек {r.get("track") or "—"} — записал в «Платёжный календарь» (строка {row}).'
    from handlers.admin.receipt_send import offer  # 1.12: оплата «по фото/корешку» — чек заказчику, с этого — срок
    extra = await offer(row, r)
    if left and r.get('matched'):  # у этого получателя ещё рейсы — могли уйти одним письмом
        await query.message.answer(text + '\n\nЕщё рейс в этом же письме?', reply_markup=_rows_markup(left, r['picked'], True))
        if extra:
            await query.message.answer(*extra)
    elif extra:
        await query.message.answer(text + '\n\n' + extra[0], reply_markup=extra[1])
    else:
        await query.message.answer(text)


def _d(r):
    d = r.get('date') or datetime.date.today().isoformat()
    return f'{d[8:10]}.{d[5:7]}.{d[:4]}'


ASK = {'track': 'Пришлите трек-номер с чека (14 цифр после «РПО №»).', 'date': 'Дата отправки с чека, например 25.11',
       'cost': 'Сколько стоила отправка (ИТОГ в чеке), например 148,60'}


async def ask_edit(query: CallbackQuery, state: FSMContext):
    what = query.data[len('rc_e_'):]
    await state.update_data(rc_what=what)
    await state.set_state('rc_edit')
    await query.message.answer(ASK[what])


async def got_edit(message: Message, state: FSMContext):
    data = await state.get_data()
    what, r, text = data.get('rc_what'), data.get('rcpt') or {}, message.text or ''
    if what == 'track':
        value = re.sub(r'\D', '', text)
        ok = len(value) == 14
    elif what == 'date':
        from handlers.admin.bank_post import parse_date
        d = parse_date(text)
        value, ok = (d.isoformat() if d else ''), bool(d)
    else:
        m = re.search(r'\d+(?:[.,]\d{1,2})?', text.replace(' ', ''))
        value, ok = (float(m.group().replace(',', '.')) if m else None), bool(m)
    if not ok:
        await message.answer('Не понял. ' + ASK[what])
        return
    await state.reset_state(with_data=False)
    r[what] = value
    await state.update_data(rcpt=r)
    await message.answer(_head(r) + '\n\nК какому рейсу этот чек?', reply_markup=_rows_markup(r.get('rows', []), r.get('picked', [])))


async def finish(query: CallbackQuery, state: FSMContext):
    await query.message.edit_reply_markup(reply_markup=None)
    await state.update_data(rcpt=None)
    await query.message.answer('Готово.' if query.data == 'rc_done' else 'Чек не записал.')


def register_post_check(dp: Dispatcher):
    dp.register_callback_query_handler(pick, lambda c: c.data.startswith('rc_r_'), state='*')
    dp.register_callback_query_handler(ask_edit, lambda c: c.data.startswith('rc_e_'), state='*')
    dp.register_callback_query_handler(finish, lambda c: c.data in ('rc_done', 'rc_x'), state='*')
    dp.register_message_handler(got_edit, state='rc_edit')
