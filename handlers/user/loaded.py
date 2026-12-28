"""📦 «Загрузился» (Евгений 1.12: «когда нажал „загрузился“, водителю приходил адрес выгрузки с контактом»).
Водителю — адрес выгрузки и контакт из заявки этого заказа; нет заявки — маршрут заказа. Админам — «загрузился»."""
import logging

from aiogram import Dispatcher
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

import config
from utils import trip_status


def unload_text(fields, track_route=''):
    hint = 'Когда приедете на выгрузку — нажмите «🚚 Прибыл на выгрузку».'  # 15.12: дальше шаги разгрузки
    if fields.get('unload'):
        lines = ['📦 Загрузились — едем на выгрузку:', f'🏁 Выгрузка: {fields["unload"]}']
        if fields.get('unload_contact'):
            lines.append(f'📞 Контакт на выгрузке: {fields["unload_contact"]}')
        return '\n'.join(lines) + '\n' + hint
    return '📦 Загрузились.' + (f' Маршрут заказа: {track_route}' if track_route else '') + \
        '\nАдреса выгрузки в заявке нет — уточните у диспетчера.\n' + hint


def _words(text):
    import re
    return {w for w in re.findall(r'[а-яёa-z]{4,}', (text or '').lower().replace('ё', 'е'))}


def today_zayavka(uid, route=''):
    """Заявка водителя на сегодня, ещё без заказа: отправленная или закреплённая (zq.mine), иначе последняя сегодняшняя
    этого водителя; 1.12 — а если водитель у заявки не выбран (файл присылали заново) — сегодняшняя заявка, адреса
    которой совпадают с маршрутом заказа («Головнина 11 — Ольгинская дорога 2»)."""
    import datetime
    from utils import zayavka_queue as zq
    from utils.zayavka_remind import load_at
    now = datetime.datetime.now()
    zid, meta = zq.mine(uid, now)
    if zid:
        return zid, meta
    days = (now.date(), now.date() - datetime.timedelta(days=1))  # заказчик мог прислать заявку со вчерашней датой
    free = [(z, m) for z, m in zq._all() if not m.get('track_id') and not m.get('cancelled')
            and load_at(m.get('fields', {}), now)[0] in days]
    mine = [(z, m) for z, m in free if m.get('rider_id') == uid and load_at(m.get('fields', {}), now)[0] == now.date()]
    if mine:
        return mine[-1]
    want = _words(route)
    best = max(((len(want & _words(f"{m['fields'].get('load')} {m['fields'].get('unload')}")), z, m)
                for z, m in free if not m.get('rider_id') or m.get('rider_id') == uid), default=None,
               key=lambda x: (x[0], x[1]))
    return (best[1], best[2]) if best and best[0] >= 2 else (None, None)


async def order_fields(uid, track):
    """Поля заявки заказа; заказ без связи — сегодняшняя заявка водителя (связываем: заказчик и ставка — в таблицу)."""
    from utils import zayavka_queue as zq
    try:
        if not track:
            return {}
        zid, meta = zq.for_track(track.id, driver=True)
        if not zid:  # 1.12: заказ открыт без связи (маршрут вписан руками)
            zid, meta = today_zayavka(uid, getattr(track, 'track', ''))
            if zid:
                from handlers.user.zayavka_link import link_order
                await link_order(zid, track.id)
        fields = dict((meta or {}).get('fields', {}))
        from utils.note_fields import merge  # 1.12: и то, что дописали к заявке («Выгрузка: …, Контакт: …»)
        for note in (meta or {}).get('extra', []):
            fields, _ = merge(fields, note)
        return fields
    except Exception:
        logging.exception('Заказ: заявка заказа')
        return {}


async def _track(db, uid):
    from utils.db_query import get_all_tracks_by_user_id
    active = [t for t in await get_all_tracks_by_user_id(db, uid) if t.status == 'active']
    return max(active, key=lambda t: t.id) if active else None


async def order_info(query: CallbackQuery, db: AsyncSession):
    """«📋 Адреса заказа» — загрузка и выгрузка с контактами, шаги не трогает."""
    from handlers.user.zayavka_link import load_text
    track = await _track(db, query.from_user.id)
    f = await order_fields(query.from_user.id, track)
    pts = []
    try:  # 24.12: кругорейс — в «Адресах заказа» показать все точки маршрута, а не первую пару
        from utils import roundtrip
        pts = roundtrip.track_points(track.id) if track else []
    except Exception:
        pts = []
    if len(pts) > 2 and f:
        from utils import roundtrip_card
        await query.message.answer(roundtrip_card.card_text(f, pts))
        return
    if not f:
        await query.message.answer('📋 Заявки к этому заказу нет.' + (f' Маршрут: {track.track}' if track else '')
                                   + '\nАдреса уточните у диспетчера.')
        return
    tail = '\n'.join(x for x in (f'🏁 Выгрузка: {f.get("unload") or "—"}',
                                   f'📞 Контакт на выгрузке: {f["unload_contact"]}' if f.get('unload_contact') else '') if x)
    await query.message.answer(load_text(f).replace('🚛 Едем на загрузку:', '📋 Заказ:') + '\n' + tail)


async def loaded(query: CallbackQuery, db: AsyncSession):
    from utils.db_query import get_rider_by_user_id
    from utils.service import choose_menu, notify_async
    from utils import unload_facts as uf, unload_text as ut
    uid = query.from_user.id
    track = await _track(db, uid)
    if not track:  # 16.12 (аудит): без активного заказа — не ставим «loaded» и не шлём админам «едет на выгрузку: —»
        await query.message.answer('Открытого заказа нет.', reply_markup=await choose_menu(uid, db))
        return
    from utils import armada_order_pull as aop, armada_order_text as aot
    local_step = uf.next_step(track.id)
    arm = aop.order(track.id, force=True)  # 28.12: что водитель уже отметил в /v
    step = aop.next_step(track.id, local_step, arm)
    if uf.started(track.id) or trip_status.in_unload(uid):  # 15.12: шаги выгрузки уже идут — не начинаем заново
        text = aot.hint(step, arm) if step != local_step else ut.repeat_text('loaded', step)
        await query.message.answer(text, reply_markup=await choose_menu(uid, db))
        return
    local_loaded = trip_status.get(uid) == 'loaded'
    if local_step != 'loaded' and (step != local_step or (not local_loaded and arm.get('loaded'))):
        # 28.12: в /v уже отметили загрузку/выгрузку/закрытие — не просим нажать «Загрузился» и не шлём «Когда приедете»
        await query.message.answer(aot.hint(step, arm), reply_markup=await choose_menu(uid, db))
        return
    fields = await order_fields(uid, track)
    was_loaded = trip_status.get(uid) == 'loaded'  # повтор до прибытия — админов второй раз не дёргаем
    trip_status.set_loaded(uid)
    try:  # 23.12 кругорейс: загрузился на точке-загрузке → следующая точка (выгрузка)
        cur, _, _ = uf.current_point(track.id)
        if cur and cur.get('kind') == 'load':
            uf.advance_point(track.id)
    except Exception:
        logging.exception('кругорейс: точка загрузки %s', track.id)
    nxt = None
    try:  # 24.12: кругорейс — следующая точка для сообщения (адрес по порядку точек, не первая выгрузка заявки)
        cur, _, pts = uf.current_point(track.id)
        if len(pts) > 2 and cur:
            nxt = cur
    except Exception:
        nxt = None
    try:  # 16.12: связка бот → АРМАДА: загрузился → loadedAt/loadedDepartAt + НЭП водителя и T2 ЭТрН
        import datetime
        from utils import armada_sync
        now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=3))).strftime('%Y-%m-%dT%H:%M:00+03:00')
        armada_sync.push_bg(track.id, loaded_at=now)
    except Exception:
        logging.exception('АРМАДА: связка «Загрузился» %s', track.id)
    markup = await choose_menu(uid, db)
    from handlers.user.no_docs import BTN  # 2.12: на погрузке документы не дали — фото и письмо заказчику
    markup.inline_keyboard.insert(0, [BTN])
    text = unload_text(fields, track.track if track else '')
    if nxt:
        from utils import roundtrip_card
        text = roundtrip_card.loaded_text(fields, nxt)
    await query.message.answer(text, reply_markup=markup)
    if was_loaded:  # 16.12: старая кнопка «Загрузился» статус не откатывает и админов не дублирует
        return
    rider = await get_rider_by_user_id(db, uid)
    name = rider.username if rider else 'Водитель'
    await notify_async(query.bot, config.admin,
                       f'📦 {name} загрузился, едет на выгрузку: {(nxt or {}).get("address") or fields.get("unload") or track.track or "—"}')


def register_loaded(dp: Dispatcher):
    dp.register_callback_query_handler(loaded, lambda c: c.data == 'loaded', state='*')
    dp.register_callback_query_handler(order_info, lambda c: c.data == 'order_info', state='*')
