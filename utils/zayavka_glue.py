"""Склейка заявки с заказом в любом порядке (Евгений 1.12: «научить бота склеивать данные, которые приходят заранее
или после: должен был понять, что адрес тот же, что пришло с того же адреса почты»).
Заявка пришла, а заказ уже открыт/закрыт — ищем его: та же дата (±1 день) и (адреса заявки совпадают с маршрутом заказа
или водитель тот же: выбран у заявки или ему уходили «Данные перевозчика — водитель …» на почту, с которой пришла заявка).
Нашли один — привязываем: заказчик и ставка в строку заказа, строка «Платёжного календаря» — по заявке."""
import datetime
import logging
import re


def _words(text):
    return {w for w in re.findall(r'[а-яёa-z]{4,}', (text or '').lower().replace('ё', 'е'))}


def _day(s):
    m = re.search(r'(\d{1,2})\.(\d{1,2})\.(\d{4})', s or '')
    try:
        return datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else None
    except ValueError:
        return None


def driver_by_mail(sender):
    """Фамилия водителя, чьи «Данные перевозчика» уходили на этот адрес (bank_store 'mail_sent')."""
    from utils import bank_store
    sender = (sender or '').lower()
    for rec in reversed(list(bank_store.load('mail_sent').values())):
        if sender and sender in str(rec.get('to', '')).lower():
            m = re.search(r'водител\w*\s+([А-ЯЁ][а-яё]+)', rec.get('subject') or '')
            if m:
                return m.group(1).lower()
    return ''


def pick(meta, tracks, riders, linked):
    """→ (track, почему) или (None, ''). tracks — заказы (id, user_id, time, track), riders — {user_id: фамилия}."""
    f = meta.get('fields', {})
    day = _day(f.get('date') if isinstance(f.get('date'), str) else (f.get('date').strftime('%d.%m.%Y')
                                                                      if f.get('date') else ''))
    want = _words(f'{f.get("load")} {f.get("unload")}')
    by_mail = driver_by_mail(meta.get('mail_reply_to') or meta.get('mail_from'))
    best = []
    for t in tracks:
        if t.id in linked:
            continue
        td = _day(t.time)
        if day and td and abs((td - day).days) > 1:
            continue
        score, why = 0, []
        same = len(want & _words(t.track))
        if same >= 2:
            score, why = score + 2, why + ['адреса совпадают']
        if meta.get('rider_id') == t.user_id:
            score, why = score + 2, why + ['тот же водитель']
        elif by_mail and riders.get(t.user_id, '').startswith(by_mail):
            score, why = score + 2, why + ['водителю уходили «Данные перевозчика» на эту почту']
        if score >= 2 and (day is None or td == day or same >= 2):
            best.append((score, t, why))
    best.sort(key=lambda x: -x[0])
    if not best or (len(best) > 1 and best[0][0] == best[1][0]):
        return None, ''  # не нашли или несколько одинаковых — не гадаем
    return best[0][1], ', '.join(best[0][2])


async def glue(bot, zid, meta):
    """Привязать заявку к уже начатому/закрытому заказу. → текст для админа или ''."""
    from utils import zayavka_queue as zq
    from utils.db_query import get_all_tracks, get_users
    if meta.get('track_id'):
        return ''
    try:
        async with bot['session_factory']() as db:
            tracks, users = await get_all_tracks(db), await get_users(db)
        riders = {u.user_id: (u.username or '').split()[0].lower() for u in users if u.username}
        # 1.12: к заказу №17 был привязан только набросок Евгения «🚛 Заказ «Ракета»» (без заказчика и ставки) — это не
        # заявка заказа, настоящую (PDF «Ракеты») надо приклеить к нему же
        linked = {str(m.get('track_id')) for _, m in zq._all() if m.get('track_id') and zq.full(m)}
        linked = {t.id for t in tracks if str(t.id) in linked}
        recent = [t for t in tracks if _day(t.time) and (datetime.date.today() - _day(t.time)).days <= 3]
        track, why = pick(meta, recent, riders, linked)
        if not track:
            return ''
        from handlers.user.zayavka_link import link_order
        from utils import zayavka_store as store
        store.save(zid, rider_id=meta.get('rider_id') or track.user_id)
        await link_order(zid, track.id)  # заказчик и ставка — в строку заказа
        from utils.busy import run
        from utils.order_info import sync_route  # 1.12: в таблице была только загрузка — дописать выгрузку
        await run(sync_route, track.id)
        if track.status != 'active':  # заказ уже закрыт — строка календаря по заявке
            from utils import pay_trip
            pay_trip.refresh(track.id)
            from gs.contacts import save_later  # и контакты загрузки/выгрузки — в «Контакты»
            save_later(track.id, track.time)
        return f'🔗 Привязал к заказу №{track.id} ({track.time}, {track.track}) — {why}. Заказчик и ставка — в таблицу.'
    except Exception:
        logging.exception('Склейка заявки %s с заказом', zid)
        return ''
