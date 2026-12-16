"""«Входящие для агента»: раз в день бот проверяет таблицы и кладёт расхождения в
files/bank/agent_inbox.json. Агент (Claude) читает файл по расписанию, исправляет и чистит.
12.12: Евгений — «нужно чтобы ТЕБЕ писал и ты исправлял»."""
import datetime
import json
import logging
import os

from aiogram import Dispatcher
from aiogram.types import Message

import config
from utils.busy import run

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PATH = os.path.join(ROOT, 'files', 'bank', 'agent_inbox.json')


def load():
    try:
        with open(PATH, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {'ts': '', 'checked': '', 'issues': []}


def save(data):
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    with open(PATH, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


def _threshold():
    from utils import post_cost
    return post_cost.LOW


def collect():
    """Все проверки → список строк. Пусто — значит всё сходится."""
    from gs.gs import _book
    from utils import calendar_check as cc
    book = _book()
    cal = book.worksheet('Платёжный календарь').get_all_values()
    main = book.worksheet('Основная таблица 2023').get_all_values()
    orders = cc.orders(main)
    issues = []
    for row, what in cc.link_issues(cal, orders):
        issues.append(f'календарь стр. {row}: {what}')
    for o in cc.unlinked_orders(cal, orders):
        issues.append(f'заказ {o["date"]} {o["customer"][:24]} {o["sum"]:.0f} ₽ — нет строки в календаре')
    for a, b, track in cc.duplicates(cal):
        issues.append(f'календарь: строки {a} и {b} — один трек {track} (похоже на дубль)')
    from utils import bank_store
    for row, track, status, age in cc.stale_letters(cal, bank_store.load('post_status') or {}):
        issues.append(f'календарь стр. {row}: письмо {track} «{status}» уже {age} дн.')
    try:
        from utils import post_cost
        balance = post_cost.balance()
        if balance is not None and balance < _threshold():
            issues.append(f'баланс Почты {balance:,.0f} ₽ — ниже {_threshold():,.0f} ₽'.replace(',', ' '))
    except Exception:
        logging.exception('Проверка: баланс Почты')
    return issues


def refresh():
    """Прогнать проверки и сохранить (даже если пусто — чтобы агент видел, что проверка была)."""
    now = datetime.datetime.now().strftime('%d.%m.%Y %H:%M')
    try:
        issues = collect()
    except Exception as e:
        issues = [f'проверка упала: {type(e).__name__}: {str(e)[:160]}']
    save({'ts': now, 'checked': now, 'issues': issues})
    return issues


async def daily_job(bot=None):
    issues = await run(refresh)
    if not issues:
        return
    for admin in config.admin:
        try:
            await bot.send_message(admin, '⚠️ Таблицы: ' + '\n'.join('• ' + i for i in issues[:6]))
        except Exception:
            logging.exception('Входящие для агента: не смог сообщить админу')


async def check_cmd(message: Message):
    """ /checks — прогнать проверки сейчас. """
    if message.from_user.id not in config.admin:
        return
    issues = await run(refresh)
    if not issues:
        await message.answer('✅ Расхождений нет — календарь и «Основная» сходятся.')
        return
    await message.answer('⚠️ Нашёл:\n' + '\n'.join('• ' + i for i in issues[:12]) +
                         '\n\nЗаписал во входящие для агента.')


def register_agent_inbox(dp: Dispatcher):
    dp.register_message_handler(check_cmd, commands=['checks'], state='*')
