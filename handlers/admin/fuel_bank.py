"""⛽ Сверка заправок с банком (utils/fuel_bank): покупка «Топливо» из выписки без пары в «Заправках» → вопрос админам:
«✅ Внести на 277: ≈N л» / «✏️ Другие литры» / «🚫 Не на 277 / не заправка». Раз в день и по /toplivo."""
import datetime
import logging
import re

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import config
from utils import bank_store, fuel_bank
from utils.busy import run

CAR = 'М277НО198'


def _btn(text, data):
    return InlineKeyboardButton(text=text, callback_data=data)


def _load():
    """→ (покупки «Топливо» из банка, лист «Заправки», его worksheet)."""
    from gs import refuels
    bank = [r for r in (bank_store.load('spend') or {}).values() if r.get('cat') == 'Топливо']
    ws = refuels._ws()
    return bank, ws.get_all_values()


def _eto_odometer(date_ru):
    """Одометр ЕТО этой машины в этот день (утро) — для строки «Заправки»; нет — 0."""
    try:
        from gs.gs import _book
        from gs.sheets import ws as sheet_ws
        for r in reversed(sheet_ws(_book(), 'ЕТО').get_all_values()[1:]):
            if len(r) > 4 and r[1].strip() == date_ru and '277' in r[2]:
                return int(fuel_bank._n(r[4]))
    except Exception:
        logging.exception('Сверка с банком: одометр ЕТО')
    return 0


def write(rec, liters_):
    """Внести заправку из банка в «Заправки». → (литры, цена)."""
    from gs import refuels
    d, _ = fuel_bank.op_date(rec)
    date_ru = f'{d:%d.%m.%Y}'
    rows = refuels._ws().get_all_values()
    price = fuel_bank.last_price(rows)
    driver = next((re.split(r'\s*\(', r[2])[0] for r in reversed(rows[1:]) if len(r) > 2 and '277' in r[1] and r[2].strip()),
                  'Наволоцкий Е.Н.')
    amount = abs(float(rec.get('amount') or 0))
    refuels.add_refuel(date_ru, CAR, f'{driver} (по банку, {amount:.0f} ₽)', _eto_odometer(date_ru), liters_, price, False)
    return liters_, price


def pending(force=False):
    """→ [(запись, литры по цене)] — что спросить. force — и то, что уже спрашивали."""
    bank, rows = _load()
    st = fuel_bank.state()
    if not st.get('since'):  # первый запуск: старые покупки не поднимаем
        st['since'] = (datetime.date.today() - datetime.timedelta(days=2)).isoformat()
        bank_store.save('fuel_bank', st)
    since = datetime.date.fromisoformat(st['since'])
    price = fuel_bank.last_price(rows)
    out = []
    for rec in fuel_bank.unmatched(bank, rows, since=since):
        if fuel_bank.receipt_match(rec):
            continue  # уже есть чек — уведомление отправит receipt_notices, не вопрос про литры
        if str(rec['id']) in st['done'] or (not force and str(rec['id']) in st['asked']):
            continue
        out.append((rec, fuel_bank.liters(abs(float(rec['amount'])), price)))
    return out


def receipt_notices():
    """→ [(банк, чек, машина, вид)] для покупок, уже сопоставленных с загруженным чеком.
    Машина есть — пишем «расход учтён»; машины нет — один раз подсказываем, что расход не записан."""
    bank, rows = _load()
    st = fuel_bank.state()
    if not st.get('since'):
        st['since'] = (datetime.date.today() - datetime.timedelta(days=2)).isoformat()
        bank_store.save('fuel_bank', st)
    since = datetime.date.fromisoformat(st['since'])
    out = []
    for rec in fuel_bank.unmatched(bank, rows, since=since):
        rid = str(rec['id'])
        if rid in st['done']:
            continue
        info = fuel_bank.receipt_info(rec)
        if not info:
            continue
        car = str(info.get('car') or '').strip()
        if car:
            out.append((rec, info, car, 'accounted'))
        elif rid not in (st.get('notified_missing') or {}):
            out.append((rec, info, '', 'missing'))
    return out


def receipt_text(rec, info, car, kind):
    d, hm = fuel_bank.op_date(rec)
    a = abs(float(rec.get('amount') or 0))
    name = str(info.get('name') or 'покупка')
    when = f'{d:%d.%m} {hm}'.strip() if d else '—'
    if kind == 'accounted':
        return f'💸 Расход {a:,.0f} ₽ от {when} ({name}) учтён на машину {car}.'.replace(',', ' ')
    return (f'💸 Списание {a:,.0f} ₽ от {when} ({name}) есть в чеке, но в «Расходы» не записано: '
            'машина не указана. Выберите «💸 Внести в расходы» в карточке чека.').replace(',', ' ')


def card(rec, l):
    d, hm = fuel_bank.op_date(rec)
    a = abs(float(rec['amount']))
    n = rec['n']
    text = (f'⛽ В банке заправка {d:%d.%m} {hm}: {a:,.0f} ₽ ({fuel_bank.terminal(rec)}), а в «Заправках» её нет.\n'
            f'На 277? По цене литра ≈ {l} л — литры лучше взять из чека.').replace(',', ' ')
    m = InlineKeyboardMarkup(row_width=1).add(_btn(f'✅ Внести на 277: {l} л', f'fbk_y_{n}'),
                                              _btn('✏️ Другие литры (по чеку)', f'fbk_l_{n}'),
                                              _btn('🚫 Не на 277 / не заправка', f'fbk_n_{n}'))
    return text, m


async def job(bot):
    """Раз в день: новые заправки из банка без пары → админам."""
    try:
        notices = await run(receipt_notices)
        st = fuel_bank.state()
        for rec, info, car, kind in notices:
            text = receipt_text(rec, info, car, kind)
            for a in config.admin:
                await bot.send_message(a, text)
            if kind == 'accounted':
                st['done'][str(rec['id'])] = 'receipt'
            else:
                st.setdefault('notified_missing', {})[str(rec['id'])] = datetime.date.today().isoformat()
        if notices:
            bank_store.save('fuel_bank', st)
        items = await run(pending)
        st = fuel_bank.state()
        for rec, l in items:
            text, m = card(rec, l)
            for a in config.admin:
                await bot.send_message(a, text, reply_markup=m)
            st['asked'][str(rec['id'])] = datetime.date.today().isoformat()
        if items:
            bank_store.save('fuel_bank', st)
    except Exception:
        logging.exception('Сверка заправок с банком')


async def cmd(message: Message):
    """/toplivo — все заправки из банка без пары (и уже спрошенные)."""
    if message.from_user.id not in config.admin:
        return
    notices = await run(receipt_notices)
    st = fuel_bank.state()
    for rec, info, car, kind in notices:
        await message.answer(receipt_text(rec, info, car, kind))
        if kind == 'accounted':
            st['done'][str(rec['id'])] = 'receipt'
        else:
            st.setdefault('notified_missing', {})[str(rec['id'])] = datetime.date.today().isoformat()
    if notices:
        bank_store.save('fuel_bank', st)
    items = await run(pending, True)
    if not items and not notices:
        await message.answer('⛽ Все заправки из банка есть в «Заправках».')
        return
    for rec, l in items:
        text, m = card(rec, l)
        await message.answer(text, reply_markup=m)


def _rec(n):
    return next((r for r in (bank_store.load('spend') or {}).values() if int(r.get('n', 0)) == int(n)), None)


def _done(rec, status):
    st = fuel_bank.state()
    st['done'][str(rec['id'])] = status
    bank_store.save('fuel_bank', st)


async def press(query: CallbackQuery, state: FSMContext):
    if query.from_user.id not in config.admin:
        return
    _, act, n = query.data.split('_', 2)
    rec = _rec(n)
    if not rec:
        await query.message.answer('Устарело — наберите /toplivo.')
        return
    await query.message.edit_reply_markup(reply_markup=None)
    if act == 'n':
        _done(rec, 'skip')
        await query.message.answer('Хорошо, пропускаю.')
    elif act == 'l':
        await state.update_data(fb_n=n)
        await state.set_state('fb_liters')
        await query.message.answer('Сколько литров по чеку? Напишите числом, например 49,6.')
    else:
        text, _ = (await run(_save, rec, None))
        await query.message.answer(text)


def _save(rec, l):
    d, _ = fuel_bank.op_date(rec)
    price = fuel_bank.last_price(_load()[1])
    l = l or fuel_bank.liters(abs(float(rec['amount'])), price)
    write(rec, l)
    _done(rec, 'added')
    return f'✅ Внёс в «Заправки»: {d:%d.%m.%Y}, 277, {l} л по {price} ₽ (по банку).', None


async def got_liters(message: Message, state: FSMContext):
    n = (await state.get_data()).get('fb_n')
    value = fuel_bank._n(message.text)
    rec = _rec(n) if n else None
    await state.reset_state(with_data=False)
    if not rec or not 5 <= value <= 150:
        await message.answer('Не понял литры или заявка устарела — наберите /toplivo ещё раз.')
        return
    text, _ = await run(_save, rec, round(value, 1))
    await message.answer(text)


def register_fuel_bank(dp: Dispatcher):
    dp.register_message_handler(cmd, commands=['toplivo'], state='*')
    dp.register_callback_query_handler(press, lambda c: c.data.startswith('fbk_'), state='*')
    dp.register_message_handler(got_liters, state='fb_liters')
