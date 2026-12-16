"""Заявки водителя по порядку (Евгений 24.11: «когда будет закрыт первый заказ, должен появиться второй»).

Открытая заявка — отправлена, не заменена, не выполнена и ещё актуальна (дата загрузки сегодня или позже;
без даты — отправлена не раньше 2 дней назад). Заявки, отправленные до 24.11 (без sent_at), не считаются.
Вторая заявка, пока есть открытая, ждёт в очереди и уходит водителю после закрытия заказа.
"""
import datetime
import os

from utils import zayavka_store as store
from utils.zayavka_remind import FMT, load_at


def _all():
    try:
        names = sorted(os.listdir(store.BASE))
    except OSError:
        return []
    return [(z, store.load(z)) for z in names]


def _sent_at(meta):
    try:
        return datetime.datetime.strptime(meta.get('sent_at') or '', FMT)
    except ValueError:
        return None


def _accepted_at(meta):
    try:
        return datetime.datetime.strptime(meta.get('accepted_at') or '', FMT)
    except ValueError:
        return None


def is_open(meta, now):
    """Заявка актуальна. 16.12 (Наволоцкий: принял заявку АртДекора, нажал «Выехал» — бот: «заявки нет»):
    заявка, присланная СЕГОДНЯ или ПРИНЯТАЯ водителем (пока заказ не начат), актуальна, даже если дата
    погрузки в заявке вчерашняя (в PDF была 15.12, а рейс 16.12)."""
    sent = _sent_at(meta)
    if not meta.get('sent') or not sent or meta.get('replaced_by') or meta.get('done') or meta.get('cancelled'):
        return False  # 16.12 (аудит 2.16): отменённая заявка не открыта
    day, _ = load_at(meta.get('fields', {}), now)
    if day and day >= now.date():
        return True
    if sent.date() == now.date():
        return True
    acc = _accepted_at(meta)
    if acc and not meta.get('track_id') and now - acc <= datetime.timedelta(days=2):
        return True
    return (not day) and now - sent <= datetime.timedelta(days=2)


def _order(item, now):
    day, when = load_at(item[1].get('fields', {}), now)
    return (day or datetime.date.max, when or datetime.time(0), item[1].get('sent_at') or item[1].get('queued_at') or '')


def active(rider_id, now, skip=()):
    """Открытые заявки водителя (кроме skip), по дате загрузки."""
    got = [(z, m) for z, m in _all() if m.get('rider_id') == rider_id and z not in skip and is_open(m, now)]
    return sorted(got, key=lambda x: _order(x, now))


def current(rider_id, now):
    """Заявка, по которой водитель сейчас начинает заказ: первая открытая, ещё без заказа."""
    return next(((z, m) for z, m in active(rider_id, now) if not m.get('track_id')), (None, None))


def mine(rider_id, now):
    """1.12 (Евгений: «нажал „На загрузке“, он говорит „маршрут впиши“»): текущая заявка водителя, а если её нет —
    закреплённая за ним на сегодня, но не отправленная (выбрали водителя, «✅ Отправить» не нажали; не очередь)."""
    zid, meta = current(rider_id, now)
    if zid:
        return zid, meta
    got = []
    for z, m in _all():
        if m.get('rider_id') != rider_id or m.get('sent') or m.get('queued') or m.get('track_id') \
                or m.get('done') or m.get('replaced_by') or m.get('cancelled'):
            continue
        day, _ = load_at(m.get('fields', {}), now)
        if day == now.date():
            got.append((z, m))
    return sorted(got, key=lambda x: _order(x, now))[0] if got else (None, None)


def queued(rider_id):
    got = [(z, m) for z, m in _all() if m.get('rider_id') == rider_id and m.get('queued') and not m.get('sent')
           and not m.get('replaced_by')]
    now = datetime.datetime.now()
    return sorted(got, key=lambda x: _order(x, now))  # 25.11: по времени загрузки, не по времени отправки


def full(meta):
    """Настоящая заявка (есть заказчик или ставка), а не набросок адресов для водителя."""
    f = meta.get('fields') or {}
    return bool(f.get('customer') or f.get('inn') or f.get('price'))


def for_track(track_id, driver=False):
    """Заявка заказа. 1.12: если их несколько (набросок + настоящая) — для счёта/таблицы настоящая; для водителя
    (driver=True) — та, что ему уходила (там его контакты и подсказки)."""
    got = [(z, m) for z, m in _all() if str(m.get('track_id') or '') == str(track_id)]
    key = (lambda x: (bool(x[1].get('sent')), x[0])) if driver else (lambda x: (full(x[1]), x[0]))
    return max(got, key=key) if got else (None, None)


def route(fields):
    a, b = fields.get('load') or '', fields.get('unload') or ''
    return f'{a} → {b}' if a and b else a or b


def when(meta):
    f = meta.get('fields', {})
    return ' '.join(x for x in (f.get('date'), f.get('time')) if x) or 'без даты'


def notice(meta):
    f = meta.get('fields', {})
    when = ' '.join(x for x in (f.get('date'), f.get('time')) if x)
    return (f'📥 Следующий заказ: {when + ", " if when else ""}{f.get("load") or "—"}.\n'
            'Подробности придут, когда закроете текущий заказ.')


PAY_TYPE = {'с НДС': 'nds', 'без НДС': 'nnds', 'наличные': 'money'}


def customer_name(fields):
    """Заказчик для таблицы — без «ИНН …», «КПП …» в хвосте."""
    import re
    from utils.org_short import short  # 1.12: «ООО», а не «Общество с ограниченной ответственностью»
    return short(re.split(r'\s*,?\s*(?:ИНН|КПП|ОГРН)\b', fields.get('customer') or '')[0].strip())


def later(meta, others, now):
    """Открытые заявки из others, ещё не начатые и с загрузкой ПОЗЖЕ meta — их надо отодвинуть в очередь
    (25.11: заявка на 09:15 пришла после заявки на 14:00 — первой должна быть 09:15)."""
    mine = _order((None, meta), now)[:2]
    return [(z, m) for z, m in others if not m.get('track_id') and _order((z, m), now)[:2] > mine]


RESET = dict(sent=False, queued=True, message_id=None, sent_at=None, reminded=False, warned=False,
             evening_done=False, before_done=False)
