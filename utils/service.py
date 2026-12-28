import asyncio
import json
import logging
import requests
import config
from aiogram.types import *
from utils.db_query import *
from keyboard.key_user import *
import calendar
from dateutil.relativedelta import relativedelta


def send_message(user_id, text, keyboard=None):
    # 7.12: человек сейчас в MAX — туда (раньше всегда напрямую в Telegram: «Пройдено ЕТО…» в MAX не приходило)
    try:
        from maxbot import api, store
        from maxbot.keyboards import attachment
        t = store.target(user_id) if api.token() else None
        if t:
            kb = attachment(keyboard) if keyboard else None
            asyncio.get_event_loop().create_task(api.send(t['max_user'], None, text, [kb] if kb else []))
            return
    except Exception:
        pass

    if keyboard is None:
        response = requests.post(
            url='https://api.telegram.org/bot{0}/{1}'.format(config.bot_api, 'sendMessage'),
            data={'chat_id': user_id, 'text': text}
        ).json()

    else:
        response = requests.post(
            url='https://api.telegram.org/bot{0}/{1}'.format(config.bot_api, 'sendMessage'),
            data={'chat_id': user_id, 'text': text, 'reply_markup': keyboard}
        ).json()
    print(response)


def _ids(users):
    """Список получателей: admins/employees бывают списком или одним id."""
    if users is None:
        return []
    if isinstance(users, (list, tuple, set)):
        return [u for u in users if u]
    return [users]


def notify(users, text, keyboard=None, skip=()):
    """Уведомление админам/сотрудникам через send_message (16.12): ошибка одному не рвёт шаг и не мешает остальным."""
    for user_id in _ids(users):
        if user_id in skip:
            continue
        try:
            send_message(user_id, text, keyboard)
        except Exception:
            logging.exception('Не отправили уведомление %s', user_id)


async def notify_async(bot, users, text, skip=()):
    """То же, но через aiogram-бота: await bot.send_message по одному, без падения на недоступном админе."""
    for user_id in _ids(users):
        if user_id in skip:
            continue
        try:
            await bot.send_message(user_id, text)
        except Exception:
            logging.exception('Не отправили уведомление %s', user_id)


async def choose_menu(user_id, session: AsyncSession):
    """Выбор меню — всегда полное меню. Блокировка в обработчиках."""
    try:  # Армада — источник: если смену/ЕТО открыли в /v, меню бота видит то же
        from utils import armada_shift_pull
        await armada_shift_pull.sync_rider(session, user_id)
    except Exception:
        logging.exception('АРМАДА: обратная синхронизация смены')
    rider = await get_rider_by_user_id(session, user_id)
    
    if rider and rider.status:
        # Смена открыта — проверяем есть ли активный заказ
        tracking = await get_all_tracks_by_user_id(session, user_id)
        for track in tracking:
            if track.status == 'active':
                from utils import trip_status as _ts
                from utils import unload_facts as _uf, armada_order_pull as _ap
                # 15.12: после «Загрузился» — шаги факта разгрузки строго по порядку; меню показывает только следующий
                local_step = _uf.next_step(track.id)
                arm = _ap.order(track.id)  # 28.12: меню видит отметки в /v (кэш 5 с)
                loaded = _ap.loaded_done(track.id, _ts.get(user_id) == 'loaded' or _ts.in_unload(user_id)
                                        or _uf.started(track.id), local_step, arm)
                menu = main_menu_close_order(loaded=loaded,
                                             step=_ap.next_step(track.id, local_step, arm) if loaded else None)
                break
        else:
            from utils import trip_status
            from utils import eto_today  # 16.12 (аудит): «ЕТО пройдено» — по водителю, а не по любой машине парка
            eto_done = eto_today.driver(user_id)
            if eto_done is None:  # записей eto_today ещё нет (миграция) — по отметке машин, она обнуляется ночью
                eto_done = any(c.eto for c in await get_all_car(session))
            menu = main_menu_yes_shift(status=trip_status.get(user_id), eto_done=eto_done)
    else:
        # Смена закрыта — показываем полное меню (с кнопкой открыть смену)
        menu = main_menu_not_shift()
    
    # 24.11: кнопки «Админ-панель» в меню водителя больше нет — она в меню Telegram (/admin)
    try:  # 25.11: есть заявка — кнопка «📋 Следующий заказ …» (Евгений: «почему не показывает, что есть следующий заказ?»)
        import datetime
        from aiogram.types import InlineKeyboardButton
        from utils import zayavka_queue as zq
        zid, meta = zq.current(user_id, datetime.datetime.now())
        if zid:
            when = ' '.join(x for x in (meta.get('fields', {}).get('date', '')[:5], meta.get('fields', {}).get('time')) if x)
            from utils import trip_status  # 25.11: выехал на него — это уже текущий заказ, не следующий
            title = 'Текущий' if trip_status.get(user_id) in ('departed', 'loading') else 'Следующий'
            menu.add(InlineKeyboardButton(text=f'📋 {title} заказ {when}'.strip(), callback_data='zv_next'))
    except Exception:
        pass
    return menu


async def calculate_solary(session_factory, user):
    time_now = datetime.datetime.now()

    if time_now.day == 10:
        start_date = time_now - relativedelta(months=1)
        start_date = datetime.datetime(start_date.year, start_date.month, 16)
        day = calendar.monthrange(start_date.year, start_date.month)[1]
        end_date = datetime.datetime(start_date.year, start_date.month, day)

    if time_now.day == 24:
        start_date = datetime.datetime(time_now.year, time_now.month, 1)
        end_date = datetime.datetime(time_now.year, time_now.month, 15)

    async with session_factory() as session:
        balance = 0
        tracking = await get_all_tracks_by_user_id(session, user.user_id)
        for track in tracking:
            info = track.time.split('.')
            day = int(info[0])
            month = int(info[1])
            year = int(info[2])

            track_time = datetime.datetime(year, month, day)

            if start_date <= track_time <= end_date:
                try:
                    balance += track.salary
                except TypeError:
                    continue

    return balance


def generate_track_id(number):
    result = ''
    for i in number:
        # 1️⃣2️⃣3️⃣4️⃣5️⃣6️⃣7️⃣8️⃣9️⃣
        if i == '1':
            result += '1️⃣'
        elif i == '2':
            result += '2️⃣'
        elif i == '4':
            result += '4️⃣'
        elif i == '3':
            result += '3️⃣'
        elif i == '5':
            result += '5️⃣'
        elif i == '6':
            result += '6️⃣'
        elif i == '7':
            result += '7️⃣'
        elif i == '8':
            result += '8️⃣'
        elif i == '9':
            result += '9️⃣'


    return result