"""Водитель: «✅ Принял» под заявкой; напоминания о заявке (scheduler, раз в 5 минут) — utils/zayavka_remind.py."""
import datetime
import logging
import os
import re

from aiogram import Dispatcher
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

import config
from utils import zayavka_remind as zr
from utils import zayavka_store as store


def accept_button(zid):
    return InlineKeyboardMarkup().add(InlineKeyboardButton(text='✅ Принял', callback_data=f'zv_ok_{zid}'))


async def _to_admins(bot, text):
    for adm in config.admin:
        try:
            await bot.send_message(adm, text)
        except Exception:
            logging.exception('Заявка: не написали админу %s', adm)


async def accept(query: CallbackQuery):
    zid = query.data[len('zv_ok_'):]
    meta = store.load(zid) if re.fullmatch(r'\d{8}-\d{6}-\d{3}', zid) else {}
    if not meta or meta.get('rider_id') != query.from_user.id:
        await query.answer('Заявка не найдена')
        return
    if meta.get('replaced_by'):
        await query.answer('Эта заявка заменена новой — смотрите последнюю')
        return
    if not meta.get('accepted_at'):
        meta = store.save(zid, accepted_at=datetime.datetime.now().strftime(zr.FMT))
        f = meta.get('fields', {})
        await _to_admins(query.bot, f'✅ {meta.get("rider_name", "")} принял заявку на {zr.when_text(f)}: '
                                    f'{f.get("load") or "—"}. Заказ создастся, когда нажмёт «На загрузке».')
    try:  # 24.12: факт «Принял заказ» → acceptedAt в заказ Армады (строка в «Времени по статусам»)
        from utils import armada_accept_fact
        armada_accept_fact.push(zid)
    except Exception:
        logging.exception('АРМАДА: «Принял заказ» %s', zid)
    await query.answer('Принято 👍')
    for chat, mid in ((meta.get('chat_id'), meta.get('message_id')), (meta.get('chat_id'), meta.get('remind_id'))):
        if mid:
            try:  # убрать кнопку у заявки, удалить напоминание
                if mid == meta.get('message_id'):
                    await query.bot.edit_message_reply_markup(chat, mid, reply_markup=None)
                else:
                    await query.bot.delete_message(chat, mid)
            except Exception:
                pass


async def remind_job(bot):
    now = datetime.datetime.now()
    try:
        names = os.listdir(store.BASE)
    except OSError:
        return
    for zid in names:
        meta = store.load(zid)
        for action in zr.due(meta, now):
            store.save(zid, **{{'remind': 'reminded', 'warn': 'warned', 'evening': 'evening_done',
                                'before': 'before_done'}[action]: True})
            try:
                if action == 'warn':
                    await _to_admins(bot, zr.text(action, meta))
                    continue
                markup = None if meta.get('accepted_at') else accept_button(zid)
                msg = await bot.send_message(meta['chat_id'], zr.text(action, meta), reply_markup=markup)
                if action == 'remind':
                    store.save(zid, remind_id=msg.message_id)
            except Exception:
                logging.exception('Заявка %s: напоминание %s не ушло', zid, action)


async def show_next(query: CallbackQuery):
    """«📋 Следующий заказ» в меню водителя — заявка целиком (без цены)."""
    from utils import zayavka_queue as zq
    from utils.zayavka_driver import message as driver_message
    zid, meta = zq.current(query.from_user.id, datetime.datetime.now())
    if not zid:
        await query.message.answer('Назначенных заказов нет.')
        return
    markup = None if meta.get('accepted_at') or query.from_user.id in config.admin else accept_button(zid)
    from utils import trip_status
    title = 'Текущий' if trip_status.get(query.from_user.id) in ('departed', 'loading') else 'Следующий'
    await query.message.answer(f'📋 {title} заказ\n\n' + driver_message(meta.get('fields', {}), meta.get('extra', [])),
                               reply_markup=markup)


def register_user_zayavka_accept(dp: Dispatcher):
    dp.register_callback_query_handler(accept, lambda c: c.data.startswith('zv_ok_'), state='*')
    dp.register_callback_query_handler(show_next, lambda c: c.data == 'zv_next', state='*')
