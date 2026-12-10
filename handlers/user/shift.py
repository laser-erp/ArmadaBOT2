from aiogram import Dispatcher, Bot
from aiogram.dispatcher import FSMContext
from aiogram.types import Message, CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession
import config
from keyboard.key_user import close_shift_yes_or_no
from utils.db_query import get_rider_by_user_id, get_all_tracks_by_user_id, update_status
from utils.service import choose_menu, send_message
from gs.gs import write_zero_mileage
from handlers.user.shift_fuel import close_shift, shift_fuel_no, shift_fuel_yes, shift_price, shift_liters
from utils import trip_status


async def waybill_for(message, uid, name):
    """Путевой лист PDF при открытии смены: машина — последнего ЕТО (одна машина в работе — М277НО198)."""
    try:
        import io
        import logging
        from aiogram.types import InputFile
        from utils import bank_store
        from utils.waybill import make
        car = (bank_store.load('last_car') or {}).get(str(uid)) or 'М277НО198'
        no, pdf = make(car, name, uid=uid)
        from aiogram.types import InlineKeyboardMarkup
        from handlers.admin.shift_cancel import BTN  # 7.12: нажал «Открыть смену» случайно — отменить без пробега
        await message.answer_document(InputFile(io.BytesIO(pdf), filename=f'Путевой лист {no}.pdf'),
                                      caption=f'🧾 Путевой лист № {no} ({car}) — распечатать, с ним к медику и на выпуск.',
                                      reply_markup=InlineKeyboardMarkup().add(BTN))
    except Exception:
        logging.exception('Путевой лист')


async def waybill_close(message, mileage):
    try:
        import io
        from aiogram.types import InputFile
        from utils.waybill import close
        got = close(message.from_user.id, mileage)
        if got:
            no, pdf, text = got
            await message.answer(text)
            await message.answer_document(InputFile(io.BytesIO(pdf), filename=f'Путевой лист {no} — закрыт.pdf'))
    except Exception:
        import logging
        logging.exception('Путевой лист: закрытие')


async def open_shift(query: CallbackQuery, state: FSMContext, db: AsyncSession, bot: Bot):
    await update_status(db, query.from_user.id, True)
    rider = await get_rider_by_user_id(db, query.from_user.id)
    name = rider.username if rider else ''
    markup = await choose_menu(query.from_user.id, db)
    for admin in config.admin:  # 8.12: сначала уведомления (самому себе — не нужно), чтобы меню осталось последним
        if admin != query.from_user.id:
            await bot.send_message(admin, f'Открыл смену {name}')
    await waybill_for(query.message, query.from_user.id, name)  # 2.12: путевой лист — до медика и выпуска на линию
    # Евгений 18.11: при открытии смены — приветствие и предложение пройти ЕТО; 8.12 («что, снова меню нажимать?»):
    # приветствие с меню — последним сообщением, под путевым листом
    await query.message.answer(f'Смена открыта. Здравствуйте, {name}!\n\n'
                               'Перед выездом пройдите ЕТО — нажмите «🛠️ ЕТО».', reply_markup=markup)

async def ask_close_shift(query: CallbackQuery, state: FSMContext, db: AsyncSession):
    await query.message.answer('\u0412\u044b \u0443\u0432\u0435\u0440\u0435\u043d\u044b \u0447\u0442\u043e \u0445\u043e\u0442\u0438\u0442\u0435 \u0437\u0430\u043a\u0440\u044b\u0442\u044c \u0441\u043c\u0435\u043d\u0443?', reply_markup=close_shift_yes_or_no())


async def res_close_shift(message: Message, state: FSMContext, db: AsyncSession, bot: Bot):
    # 19.11: проверка одометра — меньше прошлого или +1500 км → переспросить
    from utils.odometer import checked, today_prev  # 30.11: по машине сегодняшнего ЕТО
    mileage = await checked(message, state, today_prev(message.chat.id, await get_all_tracks_by_user_id(db, message.chat.id)))
    if mileage is None:
        return

    await update_status(db, message.chat.id, False)
    trip_status.reset(message.from_user.id)
    tracks = await get_all_tracks_by_user_id(db, message.chat.id)
    tracks_id = [i.id for i in tracks]
    tracks_id, tracks = zip(*[(b, a) for b, a in sorted(zip(tracks_id, tracks))])
    for track in reversed(tracks):
        if track.user_id == message.from_user.id:
            track_id = track.id
            mileage_last = track.mileage
        break

    zero_mileage = mileage - int(mileage_last)
    from utils.busy import busy, run
    async with busy(message, 'Закрываю смену и считаю топливо…'):
        await run(write_zero_mileage, str(track_id), zero_mileage)
    from gs.gs import write_order_cells
    from gs.row_fill import safe
    await run(safe, write_order_cells, track_id, {'AE': mileage})  # 19.11: одометр возврата на стоянку
    await waybill_close(message, mileage)  # 2.12: путевой лист — выпуск и возвращение, что вписать
    from handlers.user.refuel_full import save_refuel
    await save_refuel(message, state, db, track_id, mileage)  # 19.11: заправка при закрытии смены → «Заправки»
    # 19.11: остаток топлива по норме — показать водителю и спросить факт по датчику
    from gs.fuel_balance import expected_fuel
    calc = await run(safe, expected_fuel, track_id, mileage)
    if calc:
        async with state.proxy() as data:
            data['fuel'] = calc
        from utils import shift_end  # 8.12: утром в ЕТО сравним одометр и топливо с этим закрытием
        await run(safe, shift_end.save, calc.get('car'), calc.get('odo_end') or 0, calc['expected'], 'norm')
        await message.answer(f'По норме в баке должно остаться ≈ {calc["expected"]:g} л '
                             f'(было {calc["start"]:g} + заправлено {calc["refueled"]:g} − '
                             f'{calc["km"]} км × {calc["norm"]:g} л/100).\n\n'
                             'Сколько топлива в баке сейчас? Нажмите кнопку или напишите литры по щупу.',
                             reply_markup=_tank_kb(calc.get('capacity') or 105))
        await state.set_state('wait_fuel_fact')
        return
    await finish_close_shift(message, state, db, bot, None)


async def finish_close_shift(message, state, db, bot, fact_text):
    markup = await choose_menu(message.chat.id, db)
    await message.answer('Смена закрыта. Спасибо за работу, хорошего отдыха!', reply_markup=markup)
    rider = await get_rider_by_user_id(db, message.chat.id)  # chat.id — и для нажатия кнопки
    for admin in config.admin:
        await bot.send_message(admin, f'Закрыл смену {rider.username}' + (f'\n{fact_text}' if fact_text else ''))
    await state.finish()
    from gs.day_total import add_today  # 24.11 (Евгений): итог дня строкой под последним заказом
    from gs.row_fill import safe
    from utils.busy import run
    await run(safe, add_today)


async def fuel_fact(message: Message, state: FSMContext, db: AsyncSession, bot: Bot):
    try:
        liters = float(message.text.replace(',', '.').strip())
        if liters < 0 or liters > 500:
            raise ValueError
    except ValueError:
        await message.answer('Напишите число литров, например 35 или 35,5')
        return
    await _apply_fact(message, state, db, bot, liters)


def _tank_kb(capacity):
    """¼ · ½ · ¾ · полный — по объёму бака (Настройки 2022, столбец J; по умолчанию 105 л)."""
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    m = InlineKeyboardMarkup(row_width=4)
    m.add(*[InlineKeyboardButton(text=f'{t} (~{round(capacity * k / 4):g} л)', callback_data=f'tank_{k}')
            for k, t in ((1, '¼'), (2, '½'), (3, '¾'), (4, 'полный'))])
    return m


async def tank_level(query, state: FSMContext, db: AsyncSession, bot: Bot):
    async with state.proxy() as data:
        calc = data.get('fuel')
    if not calc:
        return
    liters = round((calc.get('capacity') or 105) * int(query.data.split('_')[1]) / 4)
    await _apply_fact(query.message, state, db, bot, liters)


def _save_end(calc, liters):
    """Итог смены для утреннего ЕТО. calc, посчитанный до обновления бота, не содержит car/odo_end — берём из строки ЕТО."""
    from utils import shift_end
    car, odo = calc.get('car'), calc.get('odo_end')
    if not (car and odo):
        from gs.gs import _book
        from gs.row_fill import _num
        from gs.sheets import ws as sheet_ws
        vals = sheet_ws(_book(), 'ЕТО').row_values(calc['row'])
        car, odo = vals[2], int(_num(vals[4])) + int(calc['km'])
    shift_end.save(car, odo, liters, 'fact')


async def _apply_fact(message, state, db, bot, liters):
    async with state.proxy() as data:
        calc = data.get('fuel')
    from gs.fuel_balance import write_fact
    from gs.row_fill import safe
    from utils.busy import run
    await run(safe, write_fact, calc['row'], liters)
    await run(safe, _save_end, calc, liters)  # факт по датчику — вместо расчёта (8.12)
    diff = round(liters - calc['expected'], 1)
    if abs(diff) < 3:
        text = f'Топливо: по норме {calc["expected"]:g} л, по датчику {liters:g} л — сходится.'
    elif diff < 0:
        text = f'Топливо: по норме {calc["expected"]:g} л, по датчику {liters:g} л — расход больше нормы на {-diff:g} л.'
    else:
        text = f'Топливо: по норме {calc["expected"]:g} л, по датчику {liters:g} л — в баке на {diff:g} л больше нормы.'
    await message.answer(text)
    await finish_close_shift(message, state, db, bot, text)


async def smena_cmd(message: Message, state: FSMContext):
    """3.12 (Евгений: вчерашняя смена не закрыта, нечаянно нажал «Выехал» — кнопки «Закрыть смену» нет) — /smena."""
    await state.reset_state(with_data=False)
    if trip_status.get(message.from_user.id) in ('loading', 'loaded'):
        await message.answer('Идёт заказ — сначала закройте его, потом смену.')
        return
    await message.answer('Закрыть смену? Пробег до стоянки запишется в последний заказ.', reply_markup=close_shift_yes_or_no())


def register_user_shift(dp: Dispatcher):
    dp.register_message_handler(smena_cmd, commands=['smena'], state='*')
    dp.register_callback_query_handler(open_shift, lambda call: call.data == "open_shift")
    dp.register_callback_query_handler(ask_close_shift, lambda call: call.data == "ask_close_shift")
    dp.register_callback_query_handler(close_shift, lambda call: call.data == "close_shift")
    dp.register_message_handler(res_close_shift, state="wait_close_shift")
    dp.register_message_handler(fuel_fact, state="wait_fuel_fact")
    dp.register_callback_query_handler(tank_level, lambda c: c.data.startswith("tank_"), state="wait_fuel_fact")
    dp.register_callback_query_handler(shift_fuel_no, lambda call: call.data == "sfuel_no", state="*")
    dp.register_callback_query_handler(shift_fuel_yes, lambda call: call.data == "sfuel_yes", state="*")
    dp.register_message_handler(shift_price, state="wait_shift_price")  # 24.11: цена литра при закрытии смены
    dp.register_message_handler(shift_liters, state="wait_shift_liters")
