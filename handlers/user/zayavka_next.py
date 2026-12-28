"""Заказ закрыт → заявка выполнена → водителю следующая заявка из очереди (Евгений 24.11)."""
import datetime
import logging

from utils import zayavka_queue as zq
from utils import zayavka_store as store
from utils.zayavka_driver import message as driver_message
from utils.zayavka_remind import FMT, when_text


async def send_full(bot, zid, meta, head=''):
    """Полная заявка водителю с «✅ Принял»; возвращает meta или None."""
    import config
    from handlers.user.zayavka_accept import accept_button
    admin = meta['rider_id'] in config.admin  # 25.11 (Евгений): админу-водителю «Принял» не нужен — сразу принята
    markup = None if admin else accept_button(zid)
    try:  # 1.12 (Евгений: «отправил водителю заявку — почему не подтянулась кнопка, где ему её искать?»):
        from utils.service import choose_menu  # к заявке — кнопки его текущего шага («На загрузке», «Загрузился»…)
        async with bot['session_factory']() as db:
            step = await choose_menu(meta['rider_id'], db)
        if markup is None:
            markup = step
        else:
            for row in step.inline_keyboard:
                markup.row(*row)
    except Exception:
        logging.exception('Заявка %s: кнопки шага водителя', zid)
    try:
        sent = await bot.send_message(meta['rider_id'], head + driver_message(meta.get('fields', {}), meta.get('extra', [])),
                                      reply_markup=markup)
    except Exception:
        logging.exception('Заявка %s: не отправили водителю', zid)
        return None
    if meta.get('notice_id'):
        try:
            await bot.delete_message(meta['rider_id'], meta['notice_id'])
        except Exception:
            pass
    now = datetime.datetime.now().strftime(FMT)
    meta = store.save(zid, sent=True, queued=False, chat_id=meta['rider_id'], message_id=sent.message_id,
                      sent_at=now, **({'accepted_at': meta.get('accepted_at') or now} if admin else {}))
    try:  # 21.12: отправка водителю сразу назначает его и машину в заказе Армады
        from utils import armada_sync_assign
        armada_sync_assign.assign_bg(zid)
    except Exception:
        logging.exception('АРМАДА: автоназначение %s', zid)
    return meta


async def order_closed(bot, user_id, track_id):
    """Вызывается после «Закрыть заказ». Ошибки не мешают закрытию заказа."""
    try:  # 28.12: заказ закрыт → ЗП из Армады; уведомление админам один раз (в фоне)
        from utils import payroll_notice
        payroll_notice.start(track_id)
    except Exception:
        import logging
        logging.exception('ЗП: не поставили уведомление по заказу %s', track_id)
    try:
        now = datetime.datetime.now()
        from utils import bank_store  # 25.11: дата закрытия = дата выгрузки в акте
        bank_store.mark_closed(track_id, now.strftime('%d.%m.%Y'))
        from utils import pay_trip  # 1.12: рейс — сразу в «Платёжный календарь» (условие из заявки)
        pay_trip.on_close(track_id)
        from utils import trip_status  # 1.12: заказ закрыт — шаги заказа сначала
        trip_status.reset(user_id)
        try:  # 7.12: окончание работы — водителю подтвердить (часы для почасовой ставки)
            from utils import trip_times
            from handlers.user.trip_time import text as tt_text, markup as tt_markup
            ref = trip_times.finish(user_id, track_id, now)
            if trip_times.get(ref).get('arrive') and not trip_times.planned(track_id):  # время из заявки — подтверждать нечего
                await bot.send_message(user_id, tt_text(ref, 'arrive'), reply_markup=tt_markup(ref, 'arrive'))
            await bot.send_message(user_id, tt_text(ref, 'finish'), reply_markup=tt_markup(ref, 'finish'))
        except Exception:
            import logging
            logging.exception('Время окончания заказа %s', track_id)
        zid, meta = zq.for_track(track_id, driver=True)
        if not zid:  # заказ начат без связи с заявкой (до обновления) — выполнена сегодняшняя открытая заявка
            zid, meta = zq.current(user_id, now)
            day = zq.load_at(meta.get('fields', {}), now)[0] if zid else None
            zid = zid if zid and (day is None or day <= now.date()) else None
        if zid:
            store.save(zid, done=True, done_at=now.strftime(FMT))
        left = zq.current(user_id, now)
        if left[0]:  # 25.11: следующая заявка уже у водителя — напомнить о ней сразу после закрытия
            await bot.send_message(user_id, next_line(left[1]))
            return
        if zq.active(user_id, now):
            return
        nxt = zq.queued(user_id)
        if not nxt:
            return
        zid, meta = nxt[0]
        meta = await send_full(bot, zid, meta, '📋 Следующий заказ\n\n')
        if meta:
            import config
            for adm in config.admin:
                try:
                    await bot.send_message(adm, f'📋 {meta.get("rider_name", "")}: заказ закрыт, отправлена следующая '
                                                f'заявка — {when_text(meta.get("fields", {}))}, {meta["fields"].get("load") or "—"}')
                except Exception:
                    pass
    except Exception:
        logging.exception('Заявка: очередь после закрытия заказа %s', track_id)


def next_line(meta):
    f = meta.get('fields', {})
    return (f'📋 Следующий заказ: {zq.when(meta)}\n{zq.route(f) or f.get("load") or "—"}\n\n'
            'Когда поедете — нажмите «🚛 Выехал», заявка придёт целиком.')
