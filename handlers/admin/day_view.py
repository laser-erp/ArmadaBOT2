"""📊 /den — итог дня: заказы, выручка, пробег, ₽ за км и недозаработали ли. /den 11.12 — за конкретный день.
Плюс каждый вечер в 20:30 бот сам присылает итог дня (как и просил Евгений 12.12).

15.12 (Евгений: «если смена не закрыта, то зачем такой отчёт?»): пробег «до стоянки» (L) вводится при
закрытии смены. Пока смена открыта — итог неполный (в вечерней сводке 15.12 вышло 53 км = подача 7 + по
заказу 46, а возврат 61 км добавился только в 22:17). Теперь:
- 20:30 — отчёт только если все смены закрыты; иначе водителю напоминание «закройте смену», админу — «итог
  пришлю после закрытия»;
- сразу после закрытия смены (finish_close_shift) — присылаем итог (один раз за день, метка в bank_store);
- /den вручную, пока смена открыта, — с предупреждением, что пробег без возврата и итог неполный;
- в отчёте — разбивка км: подача + по заказу + до стоянки.
"""
import datetime
import logging

from aiogram import Dispatcher
from aiogram.types import Message

import config
from utils.busy import run

WEEKDAYS = ('пн', 'вт', 'ср', 'чт', 'пт', 'сб', 'вс')


def _day(arg=''):
    """'12.12' / '12.12.2026' / '' (сегодня) → date."""
    arg = (arg or '').strip()
    today = datetime.date.today()
    if not arg:
        return today
    parts = arg.split('.')
    try:
        if len(parts) == 2:
            return datetime.date(today.year, int(parts[1]), int(parts[0]))
        if len(parts) == 3:
            return datetime.date(int(parts[2]), int(parts[1]), int(parts[0]))
    except ValueError:
        pass
    return None


async def active_riders(db=None, bot=None, day=None):
    """user_id водителей с НЕзакрытыми заказами за день (status='active') — если такие есть, водитель ещё
    работает, про смену не напоминаем (15.12: «сообщение водителю „Смена не закрыта — закройте смену“ присылаем,
    если все заказы закрыты»)."""
    from sqlalchemy import select
    from models.tables import Tracking
    day = day or datetime.date.today()
    q = select(Tracking.user_id).where(Tracking.status == 'active',
                                        Tracking.time == day.strftime('%d.%m.%Y'))
    if db is not None:
        return {r[0] for r in (await db.execute(q)).all()}
    sf = None
    try:
        sf = bot.get('session_factory') if hasattr(bot, 'get') else getattr(bot, 'session_factory', None)
    except Exception:
        sf = None
    if not sf:
        return set()
    async with sf() as s:
        return {r[0] for r in (await s.execute(q)).all()}


async def open_riders(db=None, bot=None):
    """Водители с открытой сменой: [(user_id, имя)] — пока смена не закрыта, возврат на стоянку не введён."""
    from sqlalchemy import select
    from models.tables import Rider
    q = select(Rider.user_id, Rider.username).where(Rider.status == True)  # noqa: E712
    if db is not None:
        rows = (await db.execute(q)).all()
        return [(r[0], r[1] or 'водитель') for r in rows]
    sf = None
    try:
        sf = bot.get('session_factory') if hasattr(bot, 'get') else getattr(bot, 'session_factory', None)
    except Exception:
        sf = None
    if not sf:
        return []
    async with sf() as s:
        rows = (await s.execute(q)).all()
        return [(r[0], r[1] or 'водитель') for r in rows]


def report(day):
    """Текст отчёта за день (читает «Основную таблицу»)."""
    from gs.gs import _book
    from utils import day_stats
    rows = _book().worksheet('Основная таблица 2023').get_all_values()
    orders = day_stats.day_orders(rows, day)
    return day_stats.text(day, orders)


def _sent_mark():
    from utils import bank_store
    try:
        return (bank_store.load('day_report') or {}).get('date') or ''
    except Exception:
        return ''


def _mark_sent(day):
    from utils import bank_store
    try:
        bank_store.save('day_report', {'date': day.isoformat()})
    except Exception:
        logging.exception('Итог дня: метка отправки')


async def send_report(bot, day=None):
    """Прислать итог дня админам (один раз за день). → True, если отправили."""
    day = day or datetime.date.today()
    if _sent_mark() == day.isoformat():
        return False
    try:
        text = await run(report, day)
    except Exception as e:
        logging.exception('Итог дня')
        for a in config.admin:
            try:
                await bot.send_message(a, f'Не смог посчитать итог дня: {type(e).__name__} {str(e)[:150]}')
            except Exception:
                pass
        return False
    if 'заказов нет' in text:
        return False
    for a in config.admin:
        try:
            await bot.send_message(a, text)
        except Exception:
            logging.exception('Итог дня: отправка')
    _mark_sent(day)
    return True


async def finish_shift_report(bot, db=None, day=None):
    """После закрытия смены: если открытых смен не осталось — прислать итог дня (один раз)."""
    day = day or datetime.date.today()
    try:
        open_list = await open_riders(db=db, bot=bot)
    except Exception:
        logging.exception('Итог дня: проверка смен')
        open_list = []
    if open_list:
        return False
    return await send_report(bot, day)


async def den_cmd(message: Message):
    if message.from_user.id not in config.admin:
        return
    day = _day(message.get_args())
    if not day:
        await message.answer('Не понял дату. Напишите так: /den 11.12')
        return
    try:
        text = await run(report, day)
        if day == datetime.date.today():
            try:
                if await open_riders(bot=getattr(message, 'bot', None)):
                    text += ('\n⚠️ Смена не закрыта — возврат на стоянку ещё не введён, пробег и итог неполные. '
                             'Закройте смену — пришлю полный итог.')
            except Exception:
                logging.exception('Итог дня: проверка смен')
        await message.answer(text)
    except Exception as e:
        logging.exception('Итог дня')
        await message.answer(f'Не смог посчитать день: {type(e).__name__} {str(e)[:150]}')


async def evening_job(bot):
    """20:30 — итог дня админам, только если все смены закрыты (15.12: незакрытая смена — итог неполный)."""
    try:
        open_list = await open_riders(bot=bot)
    except Exception:
        logging.exception('Итог дня: проверка смен')
        open_list = []
    if open_list:
        # 15.12 (Евгений): «Смена не закрыта — закройте смену» — только если все заказы закрыты.
        # Пока у водителя идёт заказ — не дёргаем; отчёт придёт после закрытия смены.
        try:
            busy_ids = await active_riders(bot=bot)
        except Exception:
            logging.exception('Итог дня: проверка незакрытых заказов')
            busy_ids = set()
        waiting = [(uid, n) for uid, n in open_list if uid not in busy_ids]
        if not waiting:
            return
        names = ', '.join((n or 'водитель') for _, n in waiting)
        for uid, _ in waiting:
            try:
                await bot.send_message(uid, '⏰ Смена не закрыта — закройте смену, и я пришлю итог дня '
                                            'с полным пробегом (сейчас возврат на стоянку ещё не введён).')
            except Exception:
                logging.exception('Итог дня: напоминание водителю')
        for a in config.admin:
            try:
                await bot.send_message(a, f'⏳ Итог дня пока не пришлю: смена не закрыта ({names}). '
                                          'Пришлю сразу после закрытия — тогда в пробеге будет и возврат на стоянку.')
            except Exception:
                pass
        return
    await send_report(bot)


def register_day_view(dp: Dispatcher):
    dp.register_message_handler(den_cmd, commands=['den'], state='*')
