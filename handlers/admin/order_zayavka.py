"""Расчёт заказа по заявке (Евгений 24.11): заказчик и ставка уже известны из заявки — кнопкой, без ввода.
Не совпадает — админ пишет своё, как раньше."""
from types import SimpleNamespace

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from sqlalchemy.ext.asyncio import AsyncSession

from utils import zayavka_queue as zq


def _fields(track_id):
    _, meta = zq.for_track(track_id) if track_id else (None, None)
    f = dict((meta or {}).get('fields', {}))
    from utils import hourly  # 7.12: «1 200р. без НДС (4+2)» — ставка за час: минимум (4+2) × 1 200
    h = hourly.parse((meta or {}).get('text', ''))
    if h:
        f.update(hourly=h, price=hourly.total(h))
    return f


def _by_bot(track_id, f):
    """7.12: кнопка «⏱ По боту: 09:40–17:40 = 8 ч → 12 000 ₽» (время от водителя, utils/trip_times)."""
    from utils import hourly, trip_times
    h, hrs = f.get('hourly'), trip_times.hours(track_id)
    if not (h and hrs):
        return None
    rec = trip_times.get(track_id)
    s = hourly.total(h, hrs)
    return InlineKeyboardButton(text=f'⏱ {trip_times.hm(trip_times.arrival(track_id))}–{trip_times.hm(rec["finish"])} = '
                                     f'{hrs:g} ч → {s:,} ₽'.replace(',', ' '), callback_data=f'zvt_{track_id}')


def hint_customer(track_id):
    name = zq.customer_name(_fields(track_id))
    if not name:
        return None
    return InlineKeyboardMarkup().add(InlineKeyboardButton(text=f'✅ {name[:40]} (из заявки)', callback_data=f'zvc_{track_id}'))


def hint_price(track_id):
    f = _fields(track_id)
    if not f.get('price'):
        return None
    text = f'✅ {int(f["price"]):,} {f.get("nds") or ""} (из заявки)'.replace(',', ' ')
    if f.get('hourly'):
        from utils import hourly
        text = f'✅ {int(f["price"]):,} — минимум ({hourly.label(f["hourly"])})'.replace(',', ' ')
    m = InlineKeyboardMarkup(row_width=1).add(InlineKeyboardButton(text=text, callback_data=f'zvs_{track_id}'))
    if f.get('hourly'):
        bot_btn = _by_bot(track_id, f)
        if bot_btn:
            m.add(bot_btn)
        m.add(InlineKeyboardButton(text='⏱ Работали дольше — указать часы', callback_data=f'zvh_{track_id}'))
    return m


async def customer_chosen(query: CallbackQuery, state: FSMContext):
    from handlers.admin.customer_source import ask_source_or_pay
    fields = _fields(query.data.split('_')[1])
    name = zq.customer_name(fields)
    if not name:
        await query.message.answer('Заявка не найдена — напишите заказчика.')
        return
    await ask_source_or_pay(SimpleNamespace(text=name, answer=query.message.answer), state, fields.get('inn', ''))


async def price_chosen(query: CallbackQuery, state: FSMContext, db: AsyncSession):
    from handlers.admin.orders import pay
    price = _fields(query.data.split('_')[1]).get('price')
    if not price:
        await query.message.answer('Заявка не найдена — напишите стоимость.')
        return
    await pay(query.message, state, db, str(price))


async def pay_prompt(message, state: FSMContext, head=''):
    """После заказчика (Евгений 25.11: «сумма подставляется из заявки с возможностью изменить админом»):
    в заявке есть ставка и понятен НДС — «Ставка из заявки: 8 000 без НДС [✅ Верно] [✏️ Изменить]»;
    нет — как раньше «Выберите вариант оплаты»."""
    from handlers.admin.customer_source import PAY_TEXT
    from keyboard.key_admin import nds_menu
    track_id = (await state.get_data()).get('id')
    f = _fields(track_id)
    if f.get('price') and zq.PAY_TYPE.get(f.get('nds')):
        price = f'{int(f["price"]):,} ₽ {f["nds"]}'.replace(',', ' ')
        extra = ''
        if f.get('hourly'):  # 7.12: без вложенных скобок; кнопка короткая (в MAX обрезалась)
            from utils import hourly
            extra = f' (минимум {hourly.label(f["hourly"])})'
        markup = InlineKeyboardMarkup(row_width=1).add(  # 25.11: «ставим сумму из заявки или другую?»
            InlineKeyboardButton(text=(f'✅ {price.replace(" без НДС", "").replace(" с НДС", "")} — минимум' if extra
                                       else f'✅ Из заявки: {price}'), callback_data=f'zvp_ok_{track_id}'))
        if f.get('hourly'):
            if _by_bot(track_id, f):
                markup.add(_by_bot(track_id, f))
            markup.add(InlineKeyboardButton(text='⏱ Работали дольше — указать часы', callback_data=f'zvh_{track_id}'))
        markup.add(InlineKeyboardButton(text='✏️ Другая сумма', callback_data=f'zvp_edit_{track_id}'))
        text = (f'{head}Ставим сумму из заявки — {price}{extra} — или другую?' if extra
                else f'{head}Ставим сумму из заявки ({price}) или другую?')
        await message.answer(text, reply_markup=markup)
        return
    await message.answer(head + PAY_TEXT, reply_markup=nds_menu())


async def pay_ok(query: CallbackQuery, state: FSMContext, db: AsyncSession):
    from handlers.admin.orders import pay
    f = _fields(query.data.split('_')[2])
    if not f.get('price') or not zq.PAY_TYPE.get(f.get('nds')):
        await query.message.answer('Заявка не найдена — выберите вариант оплаты заново.')
        return
    await query.message.edit_reply_markup(reply_markup=None)
    async with state.proxy() as data:
        data['type_money'] = zq.PAY_TYPE[f['nds']]
    await pay(query.message, state, db, str(f['price']))


async def pay_edit(query: CallbackQuery, state: FSMContext):
    from handlers.admin.customer_source import PAY_TEXT
    from keyboard.key_admin import nds_menu
    await query.message.edit_reply_markup(reply_markup=None)
    await query.message.answer(PAY_TEXT, reply_markup=nds_menu())


async def hours_ask(query: CallbackQuery, state: FSMContext):
    tid = query.data.split('_')[1]
    f = _fields(tid)
    if not f.get('hourly'):
        await query.message.answer('Почасовой ставки в заявке нет — впишите сумму цифрами.')
        return
    async with state.proxy() as data:
        data.setdefault('type_money', zq.PAY_TYPE.get(f.get('nds')) or data.get('type_money'))
        data['hourly_tid'] = tid
    await state.set_state('summ_hours')
    h = f['hourly']
    from utils import trip_times
    rec = trip_times.get(tid)
    seen = (f'\nПодача по заявке {trip_times.hm(trip_times.arrival(tid))}, окончание по боту {trip_times.hm(rec.get("finish"))}.'
            if rec.get('finish') or trip_times.arrival(tid) else '')
    await query.message.answer(f'Сколько часов работали (без {h["feed"]} ч подачи)? Например 8 или 5,5.{seen}\n'
                               f'Посчитаю: (часы + {h["feed"]}) × {h["rate"]:,} ₽, не меньше минимума {h["work"]} ч.'.replace(',', ' '))


async def hours_got(message, state: FSMContext, db: AsyncSession):
    import re
    from handlers.admin.orders import pay
    from utils import hourly
    m = re.search(r'\d+(?:[.,]\d+)?', message.text or '')
    tid = (await state.get_data()).get('hourly_tid')
    h = _fields(tid).get('hourly')
    if not m or not h:
        await message.answer('Напишите число часов работы, например 8.')
        return
    hours = float(m.group().replace(',', '.'))
    s = hourly.total(h, hours)
    await message.answer(f'⏱ ({max(hours, h["work"]):g} + {h["feed"]}) ч × {h["rate"]:,} ₽ = {s:,} ₽'.replace(',', ' '))
    await pay(message, state, db, str(s))


async def by_bot(query: CallbackQuery, state: FSMContext, db: AsyncSession):
    from handlers.admin.orders import pay
    from utils import hourly, trip_times
    tid = query.data.split('_')[1]
    f = _fields(tid)
    hrs = trip_times.hours(tid)
    if not (f.get('hourly') and hrs):
        await query.message.answer('Нет времени прибытия/окончания — впишите сумму или часы.')
        return
    async with state.proxy() as data:
        data.setdefault('type_money', zq.PAY_TYPE.get(f.get('nds')) or data.get('type_money'))
    await pay(query.message, state, db, str(hourly.total(f['hourly'], hrs)))


def register_order_zayavka(dp: Dispatcher):
    dp.register_callback_query_handler(by_bot, lambda c: c.data.startswith('zvt_'), state='*')
    dp.register_callback_query_handler(hours_ask, lambda c: c.data.startswith('zvh_'), state='*')
    dp.register_message_handler(hours_got, state='summ_hours')
    dp.register_callback_query_handler(pay_ok, lambda c: c.data.startswith('zvp_ok_'), state='*')
    dp.register_callback_query_handler(pay_edit, lambda c: c.data.startswith('zvp_edit_'), state='*')
    dp.register_callback_query_handler(customer_chosen, lambda c: c.data.startswith('zvc_'), state='*')
    dp.register_callback_query_handler(price_chosen, lambda c: c.data.startswith('zvs_'), state='summ')
