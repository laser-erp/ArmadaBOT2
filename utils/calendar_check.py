"""Проверки таблиц для агента (12.12: Евгений — «нужно чтобы ТЕБЕ писал и ты исправлял»).
Бот раз в день проходит по календарю и «Основной таблице», собирает расхождения и кладёт их
в files/bank/agent_inbox.json — этот файл читает агент (Claude) по расписанию и исправляет.
Здесь только ЧИСТЫЕ проверки (принимают строки) — их удобно тестировать без Google."""
import datetime
import re

DATE = re.compile(r'^\d{2}\.\d{2}\.\d{4}$')


def num(v):
    try:
        return float(str(v).replace(' ', '').replace('\u00a0', '').replace('₽', '').replace(',', '.'))
    except (TypeError, ValueError):
        return 0.0


def _norm(s):
    return re.sub(r'[^а-яa-z0-9]', '', str(s).lower())


def orders(rows):
    """Заказы из «Основной»: [{line, date, customer, sum, car}] — только строки с датой, машиной и суммой."""
    out = []
    for i, r in enumerate(rows, 1):
        r = list(r) + [''] * 30
        d = str(r[2]).strip()
        if not DATE.match(d) or not str(r[3]).strip():
            continue
        total = num(r[14]) + num(r[15]) + num(r[16])
        out.append({'line': i, 'date': d, 'customer': str(r[5]).strip(), 'sum': total, 'car': str(r[3]).strip()})
    return out


def link_issues(cal_rows, orders_list, first=8):
    """[(строка календаря, что не так)] — ссылка L ведёт не на тот заказ / пустая / вне таблицы."""
    by_line = {o['line']: o for o in orders_list}
    out = []
    for i, r in enumerate(cal_rows, 1):
        if i < first:
            continue
        r = list(r) + [''] * 26
        d, cust, total = str(r[1]).strip(), str(r[2]).strip(), num(r[3])
        if not d or not total:
            continue
        link = str(r[11]).strip()
        if not link.isdigit():
            out.append((i, 'нет ссылки на заказ (колонка L пустая)'))
            continue
        o = by_line.get(int(link))
        if not o:
            out.append((i, f'ссылка L={link} — такой строки в «Основной» нет'))
            continue
        if o['date'] != d:
            out.append((i, f'L={link}: дата календаря {d}, а заказа {o["date"]}'))
        elif abs(o['sum'] - total) > 1:
            out.append((i, f'L={link}: сумма календаря {total:.0f}, а заказа {o["sum"]:.0f}'))
    return out


def unlinked_orders(cal_rows, orders_list, days=7, today=None):
    """Заказы за последние days дней, на которые нет строки в календаре."""
    today = today or datetime.date.today()
    linked = set()
    for r in cal_rows:
        r = list(r) + [''] * 26
        link = str(r[11]).strip()
        if link.isdigit():
            linked.add(int(link))
    out = []
    for o in orders_list:
        if o['line'] in linked or o['sum'] <= 0:
            continue
        try:
            d = datetime.datetime.strptime(o['date'], '%d.%m.%Y').date()
        except ValueError:
            continue
        if 0 <= (today - d).days <= days:
            out.append(o)
    return out


def duplicates(cal_rows, first=8):
    """[(пара строк)] — одинаковый трек, дата и сумма (частый дубль после ручных правок)."""
    seen, out = {}, []
    for i, r in enumerate(cal_rows, 1):
        if i < first:
            continue
        r = list(r) + [''] * 26
        track = str(r[12]).strip()
        key = (track, str(r[1]).strip(), round(num(r[3])))
        if not track or not num(r[3]):
            continue
        if key in seen:
            out.append((seen[key], i, track))
        else:
            seen[key] = i
    return out


def stale_letters(cal_rows, statuses, days=5, today=None, first=8):
    """Письма, которые ещё не дошли, дольше days дней. 16.12: статус — из фактического post_status по треку
    (J — формула оплаты); ловим любой недоставленный статус («Прибыло в месте вручения», «Покинуло сортировочный
    центр»…), а не только «в пути»/«ожидает отправки». statuses — {трек: статус} (files/bank/post_status)."""
    today = today or datetime.date.today()
    st_map = statuses or {}
    out = []
    for i, r in enumerate(cal_rows, 1):
        if i < first:
            continue
        r = list(r) + [''] * 26
        track = re.sub(r'\D', '', str(r[12]).strip())
        status = str(st_map.get(track) or r[9] or '').strip()
        low = status.lower()
        if not low:
            continue
        if any(w in low for w in ('вручен', 'получен', 'оплачен', 'не требуется')):
            continue  # доставлено / не нужно — не зависшее
        try:
            sent = datetime.datetime.strptime(str(r[5]).strip(), '%d.%m.%Y').date()
        except ValueError:
            continue
        age = (today - sent).days
        if age > days:
            out.append((i, track, low, age))
    return out
