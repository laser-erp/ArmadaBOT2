"""✅ Проверка перед выездом по п. 7 Порядка (приказ Минтранса от 15.01.2021 № 9) — после ЕТО (Евгений 2.12: «Расширить»).
Чек-лист одним сообщением → «✅ Всё проверено, исправно» / «⚠️ Есть неисправность» (+ что именно). Дальше — как было:
ЕТО в таблицу, статус машины, путевой лист смены; плюс строка для бумажного журнала контроля (п. 9 Порядка) и отметка
о контроле в путевом листе (utils/waybill.note). Не пройден — «выпуск на линию не разрешён», админам сообщение."""
import datetime
import logging

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import config

CHECK = ('🔧 Проверка перед выездом (приказ Минтранса № 9, п. 7). Проверьте:\n'
         '1. Тормоза (и манометр), рулевое управление\n'
         '2. Колёса и шины\n'
         '3. Фары, фонари, поворотники, световозвращатели; стеклоочистители и омыватель; звуковой сигнал\n'
         '4. Зеркала, стёкла и обзор; обогрев и обдув стёкол\n'
         '5. Тахограф, ГЛОНАСС\n'
         '6. Замки дверей, запоры бортов, пробка бака, сиденье водителя, запаска, брызговики, ремни безопасности\n'
         '7. Нет подтёков: топливо, масло, тормозная жидкость, выхлоп\n'
         '8. На щитке нет ламп неисправностей (при работающем двигателе)\n'
         '9. Аптечка, огнетушитель, противооткатные упоры')


def _kb(*rows):
    m = InlineKeyboardMarkup(row_width=1)
    for t, d in rows:
        m.add(InlineKeyboardButton(text=t, callback_data=d))
    return m


def journal_line(args, when, ok, remark=''):
    """Строка для бумажного журнала (п. 9: марка/модель, госномер, ФИО контролёра, дата и время, одометр, отметка)."""
    from utils.waybill import CARS
    car = args['car_number']
    model = CARS.get(car.replace(' ', '').upper(), {}).get('model', '').split(',')[0]
    res = 'пройден' if ok else f'НЕ пройден ({remark})'
    return (f'{when:%d.%m.%Y %H:%M} · {model} {car}'.replace('  ', ' ') + f' · одометр {args["mileage"]} км · '
            f'контролёр {args["rider"]} · {res}')


async def ask(query: CallbackQuery, state: FSMContext, args):
    async with state.proxy() as data:
        data['eto_args'] = args
    await query.message.answer(CHECK, reply_markup=_kb(('✅ Всё проверено, исправно', 'etochk_ok'),
                                                       ('⚠️ Есть неисправность', 'etochk_bad')))


async def ok(query: CallbackQuery, state: FSMContext):
    await finish(query.message, query.from_user.id, state, True, query.bot)


async def bad(query: CallbackQuery, state: FSMContext):
    await state.set_state('etochk_what')
    await query.message.answer('Что неисправно? Напишите коротко, например: «не горит левый стоп-сигнал».')


async def what(message: Message, state: FSMContext):
    await finish(message, message.from_user.id, state, False, message.bot, message.text.strip()[:200])


async def finish(message, uid, state, passed, bot, remark=''):
    from gs.gs import write_eto
    from utils.busy import busy, run
    from utils.db_query import get_rider_by_user_id, update_cars_status
    from utils.service import choose_menu, notify
    from handlers.user.eto import _where_to
    args = (await state.get_data()).get('eto_args')
    if not args:
        await message.answer('ЕТО устарело — пройдите его ещё раз («🛠️ ЕТО»).')
        return
    async with bot['session_factory']() as db:
        rider = await get_rider_by_user_id(db, uid)
        args['rider'] = rider.username
        async with busy(message, 'Записываю ЕТО в таблицу…'):
            await run(write_eto, args)
        # 16.12 (аудит): ставим фактический результат, а не True: после «есть неисправность» машина не
        # «ЕТО пройдено» — можно пройти заново, «Выехал» не пускает до успешного контроля
        await update_cars_status(db, args['car_id'], passed)
        when = datetime.datetime.now()
        from utils.eto_today import mark  # 3.12: без ЕТО сегодня «Выехал» не пускает
        mark(uid, passed)  # 16.12: до choose_menu — меню/кнопки сразу с новым результатом ЕТО
        if passed:
            try:  # Армада — источник: ЕТО идёт в смену Армады, бот только оболочка
                from utils import armada_shift_sync
                await run(armada_shift_sync.push_eto, uid, args, when)
            except Exception:
                logging.exception('АРМАДА: ЕТО %s', uid)
        markup = await choose_menu(uid, db)
    if passed:
        from utils import bank_store  # машина последнего ЕТО — для путевого листа при открытии смены
        last = bank_store.load('last_car') or {}
        last[str(uid)] = args['car_number']
        bank_store.save('last_car', last)
        # одометр выпуска, топливо, результат контроля — в путевой лист смены; 16.12: с перезаписью —
        # водитель мог пройти ЕТО на другой машине или после провала (раньше note писал только пустое)
        from utils.waybill import note
        note(uid, car=args['car_number'], out_odo=str(args['mileage']), fuel=str(args['gas']),
             control=f'{when:%d.%m.%Y %H:%M}, выпуск на линию разрешён', replace=True)
    else:  # провал: в листе — «выпуск не разрешён» (не как успешный); успешное перепрохождение перезапишет
        from utils.waybill import note
        note(uid, control=f'{when:%d.%m.%Y %H:%M}, выпуск на линию не разрешён', replace=True)
    line = journal_line(args, when, passed, remark)
    await message.answer(f'📓 Запишите в журнал контроля и распишитесь:\n{line}')
    if not passed:
        await message.answer('⛔ Выпуск на линию не разрешён — сначала устраните неисправность.', reply_markup=markup)
        notify(config.admin, f'⛔ {args["rider"]}, {args["car_number"]}: контроль не пройден — {remark}')
        await state.finish()
        return
    if not await _where_to(message, uid, markup):
        await message.answer('Спасибо за прохождение ЕТО! Когда выезжаете на погрузку — нажмите «Выехал».',
                             reply_markup=markup)
        await message.answer('📋 Заявки на сегодня пока нет. Как только диспетчер её отправит — она придёт сюда.')
    notify(config.admin, f'Пройдено ЕТО водителем {args["rider"]} на автомобиле {args["car_number"]}')
    await state.finish()


def register_eto_check(dp: Dispatcher):
    dp.register_callback_query_handler(ok, lambda c: c.data == 'etochk_ok', state='*')
    dp.register_callback_query_handler(bad, lambda c: c.data == 'etochk_bad', state='*')
    dp.register_message_handler(what, state='etochk_what')
