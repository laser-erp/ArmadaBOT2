"""Дата оплаты из ответа заказчика (Евгений 2.12: спрашиваем «на какой день назначили оплату»).
→ (дата, 'exact' | 'approx') или (None, None). exact — число или понятное слово («завтра», «в пятницу», «через 3 дня»);
approx — размытый срок («на следующей неделе», «в начале месяца»): берём последний день этого срока."""
import calendar
import datetime
import re

DAYS = {'понедельник': 0, 'вторник': 1, 'сред': 2, 'четверг': 3, 'пятниц': 4, 'суббот': 5, 'воскресен': 6}
MONTHS = ['январ', 'феврал', 'март', 'апрел', 'ма', 'июн', 'июл', 'август', 'сентябр', 'октябр', 'ноябр', 'декабр']


def _workdays(start, n):
    from utils.holidays import add_workdays  # 2.12: с праздниками
    return add_workdays(start, n)


def parse(text, today=None):
    today = today or datetime.date.today()
    t = ' '.join((text or '').lower().replace('ё', 'е').split())
    t = re.split(r'\n?\s*(?:с уважением|--|отправлено с)', t)[0]
    m = re.search(r'\b(\d{1,2})\.(\d{1,2})(?:\.(\d{2,4}))?\b', t)
    if m:
        y = int(m.group(3)) if m.group(3) else today.year
        y = y + 2000 if y < 100 else y
        try:
            d = datetime.date(y, int(m.group(2)), int(m.group(1)))
            if not m.group(3) and d < today - datetime.timedelta(days=60):
                d = d.replace(year=y + 1)
            return d, 'exact'
        except ValueError:
            pass
    m = re.search(r'\b(\d{1,2})\s+(' + '|'.join(MONTHS) + r')\w*', t)
    if m:
        mon = next(i + 1 for i, s in enumerate(MONTHS) if m.group(2).startswith(s))
        try:
            d = datetime.date(today.year, mon, int(m.group(1)))
            return (d if d >= today - datetime.timedelta(days=60) else d.replace(year=today.year + 1)), 'exact'
        except ValueError:
            pass
    if re.search(r'послезавтра', t):
        return today + datetime.timedelta(days=2), 'exact'
    if re.search(r'\bзавтра', t):
        return today + datetime.timedelta(days=1), 'exact'
    if re.search(r'\bсегодня', t):
        return today, 'exact'
    m = re.search(r'(?:через|в течени[ея])\s+(\d{1,2})\s*(раб\w*|банк\w*|б/д|р/д)?\s*(дн|день|дня|дней|б/д|р/д)?', t)
    if m and (m.group(2) or m.group(3)):
        n = int(m.group(1))
        work = bool(m.group(2)) or (m.group(3) or '') in ('б/д', 'р/д')
        return (_workdays(today, n) if work else today + datetime.timedelta(days=n)), 'exact'
    for word, wd in DAYS.items():
        if re.search(r'\b(?:в|во|на)\s+' + word, t):
            ahead = (wd - today.weekday()) % 7 or 7
            if re.search(r'следующ\w*\s+' + word, t):
                ahead += 7 if ahead < 7 else 0
            return today + datetime.timedelta(days=ahead), 'exact'
    if re.search(r'(?:на|в)\s+следующ\w*\s+недел|на\s+той\s+недел', t):
        return today + datetime.timedelta(days=(4 - today.weekday()) % 7 + 7), 'approx'
    if re.search(r'(?:до\s+конца|на\s+этой)\s+недел', t):
        return today + datetime.timedelta(days=max(0, 4 - today.weekday())), 'approx'
    if re.search(r'(?:до\s+)?конц\w*\s+месяц', t):
        return today.replace(day=calendar.monthrange(today.year, today.month)[1]), 'approx'
    if re.search(r'начал\w*\s+(?:следующего\s+)?(?:месяц|' + '|'.join(MONTHS) + ')', t):
        nxt = (today.replace(day=1) + datetime.timedelta(days=32)).replace(day=5)
        return nxt, 'approx'
    return None, None


QUOTE = r'(?im)^\s*>|^.*(?:пишет|wrote)\s*:\s*$|^-{2,}\s*(?:original|исходное)|^\s*(?:от|from)\s*:.*@'


def fresh(text):
    """Только новый текст ответа — без процитированного нашего письма (там наши же «до 02.12»)."""
    m = re.search(QUOTE, text or '')
    return (text or '')[:m.start()] if m else (text or '')


def parse_many(text, items, today=None):
    """Даты по рейсам письма (Евгений 2.12: «если у разных рейсов разные сроки и ответят по разным рейсам по-разному»).
    items — [{'key', 'bill', 'amount'}]. → ({ключ: (дата, вид)}, [ключи без даты]).
    «№78 — 05.12, №79 — 10.12» / «7000 — 05.12» → по рейсам; одна дата без уточнений → всем."""
    body = fresh(text)
    body = re.sub(r'(?<![\d.№])(?<!№\s)(\d{1,2}\s*[-–—)]\s*\d{1,2}[./])', r'\n\1', body)  # «1 - 10.12 2 - 15.12» в одну строку
    got, loose = {}, []
    for seg in re.split(r'[\n;,]+', body):
        d, kind = parse(seg, today)
        if not d:
            continue
        flat = re.sub(r'(?<=\d)[\s ]+(?=\d{3}\b)', '', seg)
        num = re.match(r'\s*(?:п\.?\s*|№\s*)?(\d{1,2})\s*(?:[-–—):]|\.(?!\d))', seg)  # «1 — 10.12», «2) 15.12»
        by_n = [it for it in items if num and len(items) > 1 and it.get('n') == int(num.group(1))]
        hit = by_n or [it for it in items if (it.get('bill') and re.search(r'№\s*' + it['bill'] + r'\b', seg))
                       or (it.get('amount') and re.search(r'(?<!\d)' + it['amount'] + r'(?!\d)', flat))]
        if hit:
            for it in hit:
                got[it['key']] = (d, kind)
        else:
            loose.append((d, kind))
    if not got and loose:
        if len({d for d, _ in loose}) == 1:
            return {it['key']: loose[0] for it in items}, []
        return {}, [it['key'] for it in items]
    if loose and len(items) - len(got) == 1 and len({d for d, _ in loose}) == 1:  # «№78 — 05.12, второй — 10.12»
        rest = next(it['key'] for it in items if it['key'] not in got)
        got[rest] = loose[0]
    return got, [it['key'] for it in items if it['key'] not in got]
