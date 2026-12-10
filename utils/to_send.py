"""Что ещё не отправлено заказчикам (Евгений 7.12: «бот должен видеть, какие документы не отправлены, и предлагать
объединить их в один конверт»). По записям бота (docs.json) после сверки с календарём (utils/sent_sync): счёт выставлен,
отправки нет, не оплачен. Группируем по заказчику — одному заказчику одно письмо на все его заказы."""
from utils import bank_store


def pending(docs=None):
    """→ [(заказчик, ['16', '18'])] — заказы с неотправленными оригиналами, по заказчикам (больше заказов — выше)."""
    docs = bank_store.load('docs') if docs is None else docs
    by, names = {}, {}
    for key, d in docs.items():
        if not d.get('bill') or d.get('docs_sent') or d.get('status') == 'paid':
            continue
        tid = str(d.get('track_id') or '').strip()
        if not tid.isdigit():
            continue
        who = str(d.get('inn') or d.get('name') or key)
        names.setdefault(who, str(d.get('name') or '').replace('ООО ', 'ООО ').strip() or who)
        if tid not in by.setdefault(who, []):
            by[who].append(tid)
    out = [(names[w], sorted(t, key=int)) for w, t in by.items()]
    return sorted(out, key=lambda x: (-len(x[1]), x[0]))


def unhanded(docs=None, letters=None, statuses=None):
    """7.12 (Евгений: «сводка должна отличать „конверт оформлен, но не сдан“»): письмо оформлено через «Почта Бизнес»
    (есть запись), не отмечено «сдал в отделение», статуса на почте ещё нет, счёт не оплачен.
    → [(заказчик, ['16', '18'], трек)]."""
    from utils.sent_sync import _letters
    docs = bank_store.load('docs') if docs is None else docs
    letters = _letters() if letters is None else letters
    statuses = bank_store.load('post_status') if statuses is None else statuses
    by = {}
    for key, d in docs.items():
        tid = str(d.get('track_id') or '').strip()
        rec = letters.get(f'armada-{tid}') or {}
        if not d.get('bill') or d.get('status') == 'paid' or not d.get('docs_sent') or not rec.get('id') or rec.get('handed'):
            continue
        track = str(rec.get('track') or d.get('track') or '')
        if not tid.isdigit() or statuses.get(track):
            continue
        who = str(d.get('name') or d.get('inn') or key)
        e = by.setdefault(who, {'tids': [], 'track': track})
        if tid not in e['tids']:
            e['tids'].append(tid)
    return [(w, sorted(e['tids'], key=int), e['track']) for w, e in sorted(by.items())]


def text(items, ready=()):
    if not items and not ready:
        return '✅ Все оригиналы отправлены.'
    rows = []
    if items:
        rows.append('📮 Оригиналы ещё не отправлены (конверт не оформлен):')
        for who, tids in items:
            rows.append(f'• {who}: ' + ', '.join('№' + t for t in tids)
                        + (' — можно одним письмом' if len(tids) > 1 else ''))
    if ready:
        rows.append(('\n' if rows else '') + '📦 Конверт оформлен — сдайте на почте:')
        rows += [f'• {who}: ' + ', '.join('№' + t for t in tids) + f' (трек {track})' for who, tids, track in ready]
    return '\n'.join(rows)


def summary_line():
    """Строка утренней сводки: конверты оформлены, но не сданы на почте ('' — таких нет)."""
    try:
        ready = unhanded()
    except Exception:
        return ''
    if not ready:
        return ''
    return '\n📦 Конверт оформлен — сдайте на почте: ' + '; '.join(
        f'{who} ({", ".join("№" + t for t in tids)})' for who, tids, _ in ready[:6])
