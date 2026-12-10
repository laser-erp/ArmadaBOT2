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
