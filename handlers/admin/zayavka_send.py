"""✅ Отправить заявку водителю / 🚫 Отмена (перенесено из zayavka.py 24.11 без изменений)."""
import datetime
import logging

from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup

from handlers.admin.zayavka import _btn, _meta
from handlers.admin.zayavka_chat import drop, forget
from utils import zayavka_store as store


async def send(query: CallbackQuery, state: FSMContext):
    """✅ Отправить. Похожая заявка уже была (та же дата и загрузка, другой файл) — спросить: заменить или второй рейс."""
    from utils import zayavka_resend as resend
    zid, meta = await _meta(state)
    if not meta:
        await query.message.answer('Заявка устарела (бот обновлялся) — перешлите файл ещё раз.')
        return
    if not meta.get('rider_id'):
        await query.message.answer('Сначала выберите водителя.')
        return
    try:  # 16.12: дата погрузки в заявке уже прошла — предупредить (было: АртДекор №3 с датой 15.12 отправили 16.12)
        from utils import zayavka_remind as zr
        day, _ = zr.load_at(meta.get('fields') or {}, datetime.datetime.now())
        if day and day < datetime.datetime.now().date():
            await query.message.answer(f'⚠️ В заявке дата погрузки {day:%d.%m.%Y} — уже прошла. Если рейс сегодня/завтра, '
                                       'поправьте дату в заявке; водителю она всё равно останется видна, пока он её не начнёт.')
    except Exception:
        logging.exception('Заявка: проверка даты')
    same, similar = resend.previous(zid, meta)
    if similar and query.data == 'zv_send':
        m = similar[-1][1]
        when = (m.get('sent_at') or m.get('queued_at') or '')[11:]
        await query.message.answer(
            f'Похоже, эту заявку уже отправляли {m.get("rider_name", "")}{" в " + when if when else ""} '
            f'(та же дата и загрузка). Что сделать?',
            reply_markup=InlineKeyboardMarkup(row_width=1).add(_btn('🔄 Заменить прежнюю', 'zv_send_rep'),
                                                               _btn('➕ Это второй заказ', 'zv_send_two')))
        return
    if query.data != 'zv_send':
        await drop(query.message)  # вопрос «заменить / второй заказ» больше не нужен (карточку — в deliver)
    await deliver(query, state, zid, meta, same + (similar if query.data == 'zv_send_rep' else []))


async def deliver(query, state, zid, meta, prev):
    from utils import zayavka_resend as resend, zayavka_queue as zq
    from handlers.user.zayavka_next import send_full
    bot, rider = query.message.bot, meta['rider_id']
    now = datetime.datetime.now()
    busy_with = zq.active(rider, now, skip={z for z, _ in prev})
    later = zq.later(meta, busy_with, now)  # 25.11: эта загрузка раньше — она первая, более поздние — в очередь
    busy_with = [x for x in busy_with if x not in later]
    if busy_with:  # 24.11: у водителя есть открытая заявка — эта ждёт закрытия заказа
        try:
            note = await bot.send_message(rider, zq.notice(meta))
        except Exception:
            logging.exception('Заявка: не отправили водителю %s', rider)
            await query.message.answer('Не получилось написать водителю — он запускал бота? Попробуйте ещё раз.')
            return
        store.save(zid, queued=True, queued_at=now.strftime('%Y-%m-%d %H:%M'), chat_id=rider,
                   notice_id=note.message_id)
        result = f'📥 Заявка в очереди у {meta.get("rider_name", "")} — придёт после закрытия текущего заказа'
    else:
        if not await send_full(bot, zid, meta, resend.header(prev)):
            await query.message.answer('Не получилось отправить водителю — он запускал бота? Попробуйте ещё раз.')
            return
        result = f'✅ Отправлено водителю {meta.get("rider_name", "")}'
    if not busy_with:
        for z, m in later:
            await demote(bot, z, m)
        if later:
            result += f'; отодвинута в очередь: {", ".join(zq.when(m) for _, m in later)}'
    gone = await resend.remove(bot, prev, zid)
    await forget(state, 'zv_card', bot, query.message.chat.id)  # карточка больше не нужна
    await state.reset_data()
    note = ('' if not prev else ', прежняя удалена' if gone else
            ', прежнюю удалить не смог (старше 48 ч или отправлена до обновления) — новая помечена «🔄 Обновлённая»')
    from handlers.admin.zayavka_more import button  # 25.11: дописать водителю потом, без пересылки файла
    await query.message.answer(result + note, reply_markup=button(zid))


async def cancel(query: CallbackQuery, state: FSMContext):
    zid = (await state.get_data()).get('zv')
    if zid:  # 1.12: отменённую не подхватывать водителю (zayavka_queue.mine)
        from utils import zayavka_store
        zayavka_store.save(zid, cancelled=True)
    await forget(state, 'zv_q', query.message.bot, query.message.chat.id)
    await state.finish()
    await drop(query.message)
    back = InlineKeyboardMarkup().add(_btn('↩️ Вернуть заявку', f'zv_back_{zid}')) if zid else None
    await query.message.answer('Заявка отменена, водителю ничего не ушло.', reply_markup=back)


async def demote(bot, zid, meta):
    """Отправленную заявку с более поздней загрузкой — назад в очередь: у водителя полная заявка заменяется строкой
    «📥 Следующий заказ», придёт целиком после закрытия текущего заказа."""
    from utils import zayavka_queue as zq
    try:
        if meta.get('message_id'):
            await bot.delete_message(meta['chat_id'], meta['message_id'])
    except Exception:
        pass
    try:
        note = await bot.send_message(meta['rider_id'], zq.notice(meta))
        store.save(zid, notice_id=note.message_id, queued_at=datetime.datetime.now().strftime('%Y-%m-%d %H:%M'),
                   **zq.RESET)
    except Exception:
        logging.exception('Заявка %s: не отодвинули в очередь', zid)
