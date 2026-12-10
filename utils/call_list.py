"""«📞 Кому позвонить» (Евгений 9.12: «выбирать не из чего — нужно, чтобы бот говорил, кому звонить»). Раз в неделю бот собирает из
«Основной таблицы» заказчиков, которые заказывали, но давно не появлялись, и называет, кому позвонить: сколько заказов и денег принёс,
когда последний раз, как часто заказывал, контакт. Кто «позвонил» — не беспокоим 14 дней, «не звонить» — навсегда."""
import datetime
import re
import statistics

from utils import bank_store

MIN_GAP = 14      # раньше двух недель не напоминаем
HORIZON = 240     # заказывал не раньше, чем 8 месяцев назад
SNOOZE = 14


def _num(v):
    s = re.sub(r'[^\d,.\-]', '', str(v or '').replace('\xa0', '').replace(' ', '')).replace(',', '.')
    try:
        return float(s)
    except ValueError:
        return 0.0


def _date(v):
    m = re.match(r'^(\d{2})\.(\d{2})\.(\d{4})', str(v or '').strip())
    try:
        return datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else None
    except ValueError:
        return None


def orders(rows):
    """Строки «Основной таблицы» → [(дата, заказчик, сумма)]: только строки заказов (есть машина и заказчик), без итогов и тестов."""
    out = []
    for r in rows:
        r = list(r) + [''] * 17
        d = _date(r[2])
        cust = str(r[5]).strip()
        if not d or not str(r[3]).strip() or not cust or 'итог' in str(r[6]).lower() or 'тестов' in cust.lower() or not re.search(r'[^\W\d_]', cust):
            continue
        out.append((d, cust, _num(r[15]) or _num(r[16]) or _num(r[14])))
    return out


def group(items, same):
    """[(дата, заказчик, сумма)] → [{name, dates, sum}] — один контрагент под разными написаниями (ИП Мирончук / ИП Мирончук К.О.)."""
    groups = []
    for d, name, amount in sorted(items):
        g = next((x for x in groups if same(x['name'], name)), None)
        if g is None:
            g = {'name': name, 'dates': [], 'sum': 0.0}
            groups.append(g)
        if len(name) > len(g['name']):
            g['name'] = name  # полное название
        g['dates'].append(d)
        g['sum'] += amount
    return groups


def key(name):
    import hashlib
    return hashlib.md5(name.lower().encode('utf-8')).hexdigest()[:8]


def gap(dates):
    """Типичный интервал между заказами, дней (медиана), None — заказ один."""
    ds = sorted(set(dates))
    if len(ds) < 2:
        return None
    return statistics.median((b - a).days for a, b in zip(ds, ds[1:]))


def candidates(groups, today=None, state=None, limit=7):
    """Кому звонить: прошло больше max(14 дней, 1,3 типичных интервала), заказывал не раньше 8 мес назад, не «не звонить» и не «позвонил недавно».
    Сначала повторные заказчики с большей выручкой."""
    today = today or datetime.date.today()
    state = state if state is not None else bank_store.load('call_list') or {}
    out = []
    for g in groups:
        last = max(g['dates'])
        since = (today - last).days
        g_ = gap(g['dates'])
        st = state.get(key(g['name'])) or {}
        if st.get('no') or (st.get('until') and datetime.date.fromisoformat(st['until']) > today):
            continue
        if since > HORIZON or since < max(MIN_GAP, 1.3 * (g_ or 0)):
            continue
        out.append({**g, 'last': last, 'since': since, 'gap': g_, 'n': len(set(g['dates']))})
    out.sort(key=lambda x: (-(x['n'] > 1), -x['sum'], x['since']))
    return out[:limit]


def contact(name, contacts, customers, same):
    """Телефон из листа «Контакты» (последняя строка заказчика) и почта из «Заказчики» → строка контакта."""
    phone = next((str(r[6]).strip() for r in reversed(contacts) if len(r) > 6 and same(r[2], name)
                  and len(re.sub(r'\D', '', str(r[6]))) >= 10), '')
    mail = next((str(r[12]).strip() for r in customers[1:] if len(r) > 12 and same(r[0], name) and '@' in str(r[12])), '')
    src = next((str(r[1]).strip() for r in customers[1:] if len(r) > 1 and same(r[0], name) and r[1].strip()), '')
    return phone, mail, src


def line(c, phone='', mail='', src=''):
    rub = f'{c["sum"]:,.0f}'.replace(',', ' ')
    every = f', обычно раз в {c["gap"]:.0f} дн.' if c.get('gap') else ''
    reach = ' · '.join(x for x in (f'☎ {phone}' if phone else '', mail, f'источник: {src}' if src else '') if x)
    return (f'📞 {c["name"]}\nзаказов: {c["n"]}, на {rub} ₽; последний {c["last"]:%d.%m.%Y} ({c["since"]} дн. назад){every}'
            + (f'\n{reach}' if reach else ''))
