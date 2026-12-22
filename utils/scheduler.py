import asyncio
import logging
from utils.service import *
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from utils.db_query import *
import config
from gs.gs import get_price
from keyboard.key_admin import *

scheduler = AsyncIOScheduler(timezone="Europe/Moscow")

async def task_sending_notification(bot, session_factory):
    """Задача по отправке уведомления от пользователя"""
    messages = await get_message(session_factory)

    for msg in messages:
        for adm in config.admin:
            await update_message_status(session_factory, msg.id)
            rider = await get_rider_by_user_id_sh(session_factory, msg.user_id)
            markup = InlineKeyboardMarkup(resize_keyboard=True, row_width=2)
            markup.add(InlineKeyboardButton(text='Подтвердить прочтение', callback_data=f"message_{msg.id}"))
            text = f'Сообщение от водителя {rider.username}\n\n' + msg.text
            await bot.send_message(adm, text, reply_markup=markup)

async def check_payment(bot, session_factory):
    tracks = await get_all_tracks_by_status_id_sh(session_factory, 'unpay')
    # 18.11: только заказы за последние 14 дней (старые не перечитываем — лимит Google)
    since = datetime.datetime.now() - datetime.timedelta(days=14)
    def _fresh(t):
        try:
            return datetime.datetime.strptime(t.time, '%d.%m.%Y') >= since
        except (TypeError, ValueError):
            return False
    tracks = [t for t in tracks if _fresh(t)]
    if not tracks:
        return
    from gs.payments import prices_by_order
    prices = await asyncio.to_thread(prices_by_order)  # одно чтение таблицы на все заказы (18.11, лимит Google)
    for track in tracks:
        price = prices.get(str(track.id))
        if price is None:
            continue
        else:
            await bot.send_message(track.user_id, f'Начислена оплата за заказ №{track.id} по маршруту {track.track} на сумму {price}')
            rider = await get_rider_by_user_id_sh(session_factory, track.user_id)
            balance = rider.balance + int(price)
            await update_balance_sh(session_factory, track.user_id, balance)
            await update_tracking_status_sh(session_factory, track.id, 'payment')
            await update_salary(session_factory, track.id, int(price))

            end = track.time_end
            end = datetime.datetime.strptime(end, "%d.%m.%Y %H:%M")
            dt = datetime.datetime.now()
            delta = dt - end


            for adm in config.admin:
                await bot.send_message(adm, f'Начислена оплата за заказ №{track.id} водителю {rider.username} на сумму {price}')

async def close_eto(bot, session_factory):
    cars = await get_all_car_session(session_factory)
    for car in cars:
        await update_cars_status_sh(session_factory, car.id, False)
    for admin in config.admin:
        await bot.send_message(admin, 'ЕТО обнулено')

async def salary_reminder_job(bot, session_factory):
    from utils.salary_notice import is_reminder_day
    if is_reminder_day():
        await send_notification_solary(bot, session_factory)


async def send_notification_solary(bot, session_factory):
    from utils.salary_notice import build_notice  # 24.11: суммы, период, баланс; 9-го больше не падает
    result = await build_notice(session_factory)

    for admin in config.admin:
        await bot.send_message(admin, result, reply_markup = menu_notification())

async def notification_rider(bot, session_factory):
    riders = await get_all_rider(session_factory)

    for rider in riders:
        if rider.status:
            await bot.send_message(rider.user_id, '<b>Вы забыли закрыть смену!</b>', parse_mode='HTML')



async def holidays_job(bot):
    """2.12: в декабре — напомнить, если в листе «Праздники» нет дат на следующий год (сроки оплаты без них неверны)."""
    try:
        import datetime
        import config
        from utils.holidays import known_year
        nxt = datetime.date.today().year + 1
        if not known_year(nxt):
            for a in config.admin:
                await bot.send_message(a, f'🗓 В листе «Праздники» нет праздников на {nxt} год — сроки оплаты после '
                                          f'Нового года посчитаются без них. Напишите Claude: «праздники на {nxt}».')
    except Exception:
        logging.exception('Праздники: проверка года')


async def pay_ask_job(bot):
    """2.12: после вручения — заказчику срок оплаты по заявке; после срока — напоминание; просрочка 5 раб. дней —
    админу «📧 Жёсткое напоминание»."""
    try:
        from utils.busy import run
        from utils.pay_ask import run as notice
        from utils.pay_remind import run as remind
        from handlers.admin.pay_ask_reply import alert_markup
        import config
        msgs = [(t, None) for t in await run(notice)] + await run(remind)
        for text, keys in msgs:
            for a in config.admin:
                await bot.send_message(a, text, reply_markup=alert_markup(keys) if keys else None)
    except Exception:
        logging.exception('Дата оплаты: вопрос заказчикам')


async def post_track_job(bot):
    """1.12: письма Почты России вручены → «Получение контрагентом» в календаре и сообщение админам."""
    try:
        from utils.busy import run
        from utils.post_track import check
        from utils.pay_terms import fill  # 2.12: условие и срок оплаты — из заявки, если в календаре пусто/«без срока»
        import config
        for line in await run(fill) + await run(check):
            for a in config.admin:
                await bot.send_message(a, line)
        from handlers.admin.track_send import offer  # 7.12: письмо в пути → «Отправить трек заказчику?»
        from utils.post_track import take_offers
        for row, who, track, status in take_offers():
            await offer(bot, config.admin, row, who, track, status)
        from handlers.admin.track_fail import notify  # 8.12: «неудачная попытка вручения» → заказчику письмо само
        from utils.post_track import take_fails
        for row, who, track, status in take_fails():
            await notify(bot, config.admin, row, who, track, status)
        from handlers.admin.track_arrive import notify as notify_arrive  # 16.12: «прибыло в отделение» → заказчику письмо само
        from utils.post_track import take_arrives
        for row, who, track, status in take_arrives():
            await notify_arrive(bot, config.admin, row, who, track, status)
    except Exception:
        logging.exception('Почта России: проверка треков')


async def month_due_job(bot):
    """2.12: 1-го и 4-го — аренда Стукаловой и наличные за прошлый месяц в личный кабинет АУСН (до 5-го)."""
    try:
        from utils.busy import run
        from utils.month_due import build
        import config
        text = await run(build)
        for a in config.admin:
            await bot.send_message(a, text)
    except Exception:
        logging.exception('До 5-го: аренда и наличные')


def add_jobs(bot, session_factory):
    scheduler.add_job(task_sending_notification, "interval", minutes=1, args=[bot, session_factory])
    scheduler.add_job(check_payment, "interval", minutes=2, args=[bot, session_factory])
    scheduler.add_job(close_eto, 'cron', hour=23, minute=59, args=[bot, session_factory])
    scheduler.add_job(notification_rider, 'cron', hour=22, minute=1, args=[bot, session_factory])
    scheduler.add_job(salary_reminder_job, 'cron', hour=15, args=[bot, session_factory])  # 24.11: дни — из настроек бота
    from handlers.user.zayavka_accept import remind_job
    scheduler.add_job(remind_job, 'interval', minutes=5, args=[bot])  # 24.11: «✅ Принял» и напоминания по заявке
    from handlers.admin.bank_jobs import check_job, summary_job  # 25.11: банк Точка — оплаты раз в час, сводка в 10:00
    scheduler.add_job(check_job, 'cron', hour='9-21', minute=7, args=[bot])
    scheduler.add_job(summary_job, 'cron', hour=10, minute=3, args=[bot])
    from handlers.admin.mail_watch import check_job as mail_job  # 25.11: ящик заявок (info@armada.sx) — раз в 5 мин
    scheduler.add_job(mail_job, 'interval', minutes=5, args=[bot])
    from handlers.admin.mail_hello_watch import check_job as mail_hello_job
    scheduler.add_job(mail_hello_job, 'interval', minutes=5, args=[bot])
    scheduler.add_job(holidays_job, 'cron', month=12, day='1,15', hour=12, minute=41, args=[bot])  # 2.12: праздники на след. год
    scheduler.add_job(pay_ask_job, 'cron', day_of_week='mon-fri', hour=11, minute=17, args=[bot])  # 2.12: спросить дату оплаты
    scheduler.add_job(month_due_job, 'cron', day='1,4', hour=10, minute=31, args=[bot])  # 2.12: аренда, наличные АУСН
    scheduler.add_job(post_track_job, 'cron', hour='9-19/2', minute=23, args=[bot])  # 1.12: треки Почты → календарь; 8.12: каждые 2 ч днём (9…19), плюс перед сводкой 10:03
    from handlers.admin.supplier_bill import supplier_due_job  # 7.12: срок оплаты счетов поставщиков
    scheduler.add_job(supplier_due_job, 'cron', hour=10, minute=13, args=[bot])
    from handlers.admin.self_update import sync_pin  # 1.12: закреп «есть обновление» — появляется/снимается сам
    from handlers.admin.fuel_bank import job as fuel_bank_job  # 9.12: заправки из банка без пары в «Заправках»
    scheduler.add_job(fuel_bank_job, 'cron', hour=10, minute=27, args=[bot])
    from handlers.admin.agent_inbox import daily_job as inbox_job  # 12.12: 8:30 сверка таблиц → файл для агента
    scheduler.add_job(inbox_job, 'cron', hour=8, minute=30, args=[bot])
    from handlers.admin.day_view import evening_job  # 12.12: итог дня в 20:30 — выручка, км, ₽/км
    scheduler.add_job(evening_job, 'cron', hour=20, minute=30, args=[bot])
    from handlers.admin.etrn_remind import job as etrn_job  # 11.12: неподписанная ЭТрН — напомнить
    scheduler.add_job(etrn_job, 'cron', hour=10, minute=15, args=[bot])
    from handlers.admin.call_list import job as call_list_job  # 9.12: «Кому позвонить» — по понедельникам
    scheduler.add_job(call_list_job, 'cron', day_of_week='mon', hour=10, minute=40, args=[bot])
    from handlers.admin.avito_week import job as avito_week_job  # 9.12: Авито за неделю — по понедельникам
    scheduler.add_job(avito_week_job, 'cron', day_of_week='mon', hour=10, minute=53, args=[bot])
    scheduler.add_job(sync_pin, 'interval', minutes=10, args=[bot])
    return scheduler
