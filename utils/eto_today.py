"""ЕТО водителя за сегодня (Евгений 3.12: «если ЕТО не пройдено сегодня, то выехать нельзя»).
bank_store 'eto_day': {uid: {'date': 'ГГГГ-ММ-ДД', 'passed': bool}} — пишет eto_check.finish."""
import datetime

from utils import bank_store


def mark(uid, passed, day=None):
    data = bank_store.load('eto_day') or {}
    data[str(uid)] = {'date': (day or datetime.date.today()).isoformat(), 'passed': bool(passed)}
    bank_store.save('eto_day', data)


def state(uid, day=None):
    """→ True — пройдено сегодня, False — сегодня не пройдено (неисправность), None — сегодня ЕТО не было."""
    rec = (bank_store.load('eto_day') or {}).get(str(uid)) or {}
    if rec.get('date') != (day or datetime.date.today()).isoformat():
        return None
    return bool(rec.get('passed'))


def records(day=None):
    """Есть ли за день хоть одна запись eto_day: если записей ещё нет — миграция, можно смотреть car.eto."""
    d = (day or datetime.date.today()).isoformat()
    return any((r or {}).get('date') == d for r in (bank_store.load('eto_day') or {}).values())


def driver(uid, day=None):
    """ЕТО водителя за сегодня (16.12, аудит 1.1): True — пройдено; False — не пройдено (провал или записи за
    сегодня уже есть, а у этого водителя нет — по чужой машине не выезжаем); None — записей eto_today ещё нет
    (миграция: тогда можно смотреть отметку машины car.eto)."""
    st = state(uid, day)
    if st is not None:
        return st
    if records(day):
        return False
    return None
