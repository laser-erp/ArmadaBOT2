"""Отметки по заказу, которых нет в таблице (11.12): счёт и акт ушли по ЭДО, ЭТрН оформлена/подписана,
«ещё ждём» — чтобы не напоминать каждый день. Хранятся в files/bank/order_marks.json:
{«24»: {«edo»: «11.12.2026», «etrn»: «11.12.2026», «etrn_ok»: «15.12.2026», «etrn_wait»: «14.12.2026»}}."""
import datetime

from utils import bank_store

KEY = 'order_marks'


def _all():
    return bank_store.load(KEY) or {}


def get(tid, what):
    return ((_all().get(str(tid)) or {}).get(what)) or ''


def set_(tid, what, value=None):
    """Поставить отметку (по умолчанию — сегодняшняя дата)."""
    data = _all()
    data.setdefault(str(tid), {})[what] = value or datetime.date.today().isoformat()
    bank_store.save(KEY, data)
    return data[str(tid)][what]


def clear(tid, what):
    data = _all()
    if str(tid) in data:
        data[str(tid)].pop(what, None)
        bank_store.save(KEY, data)


def days_since(tid, what, today=None):
    """Сколько дней с отметки (None — отметки нет или дата не читается)."""
    d = get(tid, what)
    try:
        was = datetime.date.fromisoformat(d)
    except ValueError:
        return None
    return ((today or datetime.date.today()) - was).days


def waiting(today=None, days=2):
    """→ [(номер заказа, дней)] — ЭТрН оформлена, не подписана, прошло days, сегодня ещё не «ждём»."""
    today = today or datetime.date.today()
    iso = today.isoformat()
    out = []
    for tid, m in _all().items():
        m = m or {}
        if not m.get('etrn') or m.get('etrn_ok') or m.get('etrn_wait') == iso:
            continue
        age = days_since(tid, 'etrn', today)
        if age is not None and age >= days:
            out.append((int(tid), age))
    return sorted(out)
