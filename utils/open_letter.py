"""Оформленное письмо, конверт которого ещё у вас (Евгений 7.12: «если есть ещё не отправленные, но уже оформленные
письма, бот должен предлагать объединить отправления в один конверт»). Письмо оформлено через «Почта Бизнес» (есть
запись в LETTERS), но не отмечено «✅ Сдал в отделение» и свежее (до DAYS дней) — новые документы того же заказчика
можно положить в него, а не оформлять второе письмо."""
import datetime

from utils import bank_store
from utils.sent_sync import _letters

DAYS = 5


def mark_handed(tids, today=None):
    """«✅ Сдал в отделение» — конверт ушёл, класть в него больше не предлагаем."""
    from utils import pochta_otpravka as po
    day = (today or datetime.date.today()).isoformat()
    for t in tids:
        po.remember(f'armada-{t}', handed=day)


def open_for(inn, today=None, docs=None, letters=None):
    """→ {'bill_no', 'track', 'sent', 'tids'} последнего оформленного и не сданного письма заказчика или None."""
    today = today or datetime.date.today()
    docs = bank_store.load('docs') if docs is None else docs
    letters = _letters() if letters is None else letters
    statuses = bank_store.load('post_status') or {}  # 12.12: письмо со статусом Почты уже уехало
    best = None
    for d in docs.values():
        if d.get('inn') != inn or not d.get('bill') or not d.get('docs_sent'):
            continue
        if d.get('docs_got') or d.get('status') == 'paid':  # 16.12 (аудит): уже получено/оплачено — конверт не нужен
            continue
        rec = letters.get(f'armada-{d.get("track_id")}') or {}
        if not rec.get('id') or rec.get('handed'):  # письмо не из бота или уже сдано
            continue
        if statuses.get(str(rec.get('track') or '')):  # 12.12: «Принято в отделении» и дальше — конверт уехал
            continue
        try:
            age = (today - datetime.date.fromisoformat(d['docs_sent'])).days
        except ValueError:
            continue
        if age > DAYS:
            continue
        if not best or d['docs_sent'] > best['sent']:
            best = {'bill_no': d.get('bill_no'), 'track': rec.get('track') or d.get('track') or '', 'sent': d['docs_sent'],
                    'tids': rec.get('tids') or [str(d.get('track_id'))]}
    return best
