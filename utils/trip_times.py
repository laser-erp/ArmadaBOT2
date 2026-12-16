"""Время работы на заказе (Евгений 7.12: «нужно автоматически: нажал „На загрузке“ — время зафиксировалось с
предложением подтвердить»). Прибытие — по «На загрузке», окончание — по «❌ Закрыть заказ». Водитель подтверждает
или правит ±15/30 мин. Часы = окончание − прибытие → почасовая ставка (utils/hourly): (часы + подача) × ставка.
bank_store 'trip_times': {'u<водитель>': {'arrive'} — ещё без заказа, '<заказ>': {'arrive', 'finish'}}."""
import datetime

from utils import bank_store

KEY = 'trip_times'
FMT = '%Y-%m-%dT%H:%M'


def _load():
    return bank_store.load(KEY) or {}


def _save(d):
    bank_store.save(KEY, d)


def depart(uid, when=None):
    """«Выехал» → время выезда (16.12: для связки с АРМАДА; в расчёте часов не участвует)."""
    d = _load()
    rec = d.get(f'u{uid}') or {}
    rec.setdefault('depart', (when or datetime.datetime.now()).strftime(FMT))
    d[f'u{uid}'] = rec
    _save(d)
    return f'u{uid}'


def arrive(uid, when=None):
    """«На загрузке» → время прибытия (пока без номера заказа)."""
    d = _load()
    rec = d.get(f'u{uid}') or {}  # 16.12: сохраняем и время выезда (depart)
    rec['arrive'] = (when or datetime.datetime.now()).strftime(FMT)
    d[f'u{uid}'] = rec
    _save(d)
    return f'u{uid}'


def finish(uid, track_id, when=None):
    """«Закрыть заказ» → окончание; прибытие — из ожидающего у водителя (если заказ ещё без него)."""
    d = _load()
    rec = d.get(str(track_id)) or {}
    pend = d.pop(f'u{uid}', None)
    if pend:
        for k in ('arrive', 'depart'):
            if pend.get(k) and not rec.get(k):
                rec[k] = pend[k]
    rec['finish'] = (when or datetime.datetime.now()).strftime(FMT)
    d[str(track_id)] = rec
    _save(d)
    return str(track_id)


def shift(ref, which, minutes):
    d = _load()
    rec = d.get(ref) or {}
    if rec.get(which):
        t = datetime.datetime.strptime(rec[which], FMT) + datetime.timedelta(minutes=minutes)
        rec[which] = t.strftime(FMT)
        d[ref] = rec
        _save(d)
    return rec.get(which)


def get(ref):
    return _load().get(str(ref)) or {}


def hm(iso):
    return iso[11:16] if iso else '—'


def planned(track_id=None, uid=None, now=None):
    """Время подачи из заявки (Евгений 7.12: «время прибытия на загрузку считаем от времени, указанного в заявке») →
    datetime или None (в заявке нет времени). Заказа ещё нет — заявка водителя на сегодня."""
    from utils import zayavka_queue as zq
    from utils.zayavka_remind import load_at
    now = now or datetime.datetime.now()
    meta = (zq.for_track(track_id)[1] if track_id else None) or {}
    if not meta and uid:
        meta = zq.current(uid, now)[1] or {}
    day, t = load_at(meta.get('fields') or {}, now)
    return datetime.datetime.combine(day, t) if day and t else None


def arrival(track_id):
    """Начало отсчёта: время подачи из заявки, если его дата совпадает с датой окончания (или сегодня);
    иначе — фактическая отметка «На загрузке» → ISO 'ГГГГ-ММ-ДДTЧЧ:ММ' или ''.
    16.12 (аудит 1.15): в заявке бывает вчерашняя дата (у АртДекор в PDF 15.12 вместо 16.12) — не считаем
    часы от неё (+24 ч): при расхождении дат плана и финиша берём фактическое прибытие."""
    rec = get(track_id)
    p = planned(track_id)
    if p:
        finish = rec.get('finish') or ''
        day = finish[:10] if finish else datetime.date.today().isoformat()
        if p.date().isoformat() == day:
            return p.strftime(FMT)
    return rec.get('arrive') or ''


def hours(track_id):
    """Часы работы (окончание − подача по заявке / приезд по боту) или None."""
    rec = get(track_id)
    arr = arrival(track_id)
    if not (arr and rec.get('finish')):
        return None
    a, f = (datetime.datetime.strptime(x, FMT) for x in (arr, rec['finish']))
    h = (f - a).total_seconds() / 3600
    return round(h, 2) if h > 0 else None
