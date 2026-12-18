"""Сверка заправок с банком (Евгений 9.12: «сверять заправки с банком — чтобы пропусков не было»). Расход считается по литрам заправок,
и одна забытая заправка на 50 л портит расчёт на 2 л/100 км (так было 16–19.11: в боте 80 л из 190). Банк (лист «Расчётный счёт», статья
«Топливо») знает сумму каждой заправки; в «Заправках» литры и цена. Покупка из банка без пары в «Заправках» → вопрос админу."""
import datetime
import re

from utils import bank_store

OP = re.compile(r'дата операции:\s*(\d{2})/(\d{2})/(\d{4})(?:\s+(\d{2}:\d{2}))?')
PRICE = 84.0  # если цены в «Заправках» ещё нет


def _n(v):
    try:
        return float(str(v).replace('\xa0', '').replace(' ', '').replace(',', '.'))
    except (TypeError, ValueError):
        return 0.0


def op_date(rec):
    """Дата самой покупки: из «дата операции:16/11/2026 15:23» в назначении, иначе дата списания."""
    m = OP.search(rec.get('purpose') or '')
    try:
        if m:
            return datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1))), m.group(4) or ''
        return datetime.date.fromisoformat(str(rec.get('date'))[:10]), ''
    except ValueError:
        return None, ''


def terminal(rec):
    m = re.search(r'Терминал:([^,]+,[^,]+)', rec.get('purpose') or '')
    return (m.group(1) if m else (rec.get('name') or ''))[:50]


def fills(rows):
    """«Заправки» → [(дата, сумма ₽ = литры × цена, текст «Водитель»)]; рядом с суммой — указанная в пометке «по банку, 4200 ₽»."""
    out = []
    for r in rows[1:]:
        r = list(r) + [''] * 9
        m = re.match(r'^(\d{2})\.(\d{2})\.(\d{4})$', r[0].strip())
        if not m:
            continue
        d = datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        noted = [float(x) for x in re.findall(r'(\d[\d ]*)\s*₽', r[2])]
        out.append((d, _n(r[4]) * (_n(r[5]) or PRICE), noted))
    return out


def unmatched(bank, rows, since=None, today=None):
    """bank — записи «Расчётного счёта» со статьёй «Топливо»; rows — лист «Заправки». → покупки без пары.
    Пара: дата ±1 день и сумма (литры × цена, либо сумма из пометки «по банку») отличается не больше чем на 5 % / 120 ₽.
    Покупки младше суток не трогаем — водитель вносит заправку при закрытии смены."""
    today = today or datetime.date.today()
    f = [list(x) + [False] for x in fills(rows)]
    out = []
    for rec in sorted(bank, key=lambda r: (op_date(r)[0] or datetime.date.min, str(r.get('id')))):
        d, _ = op_date(rec)
        a = abs(float(rec.get('amount') or 0))
        if not d or not a or (since and d < since) or (today - d).days < 1:
            continue
        tol = max(120.0, a * 0.05)
        hit = next((x for x in f if not x[3] and abs((x[0] - d).days) <= 1
                    and (abs(x[1] - a) <= tol or any(abs(n - a) <= 2 for n in x[2]))), None)
        if hit:
            hit[3] = True
        else:
            out.append(rec)
    return out


def liters(amount, price=PRICE):
    return round(float(amount) / (price or PRICE), 1)


def last_price(rows):
    for r in reversed(rows[1:]):
        p = _n((list(r) + [''] * 6)[5])
        if p:
            return p
    return PRICE


FUEL_RX = re.compile(r'(?i)(бензин|дизел|топлив|солярк|АИ[- ]?\d{2}|ДТ\b|пропан|метан|\bгаз\b)')


def receipt_info(rec, ctx=None):
    """Загруженный не-топливный чек, совпадающий с покупкой из банка (дата ±1 день, сумма ±1 ₽), или None.
    460 ₽ 16.12 14:50 АЗК 402: в банке «Топливо», а чек — «Жидкость стеклоомывателя». ctx — items receipt_ctx для теста."""
    from utils import shop_receipt
    if ctx is None:
        ctx = (shop_receipt._ctx_all() or {}).get('items') or {}
    d, _ = op_date(rec)
    a = abs(float(rec.get('amount') or 0))
    if not d or not a:
        return None
    for c in (ctx.values() if isinstance(ctx, dict) else []):
        name = str((c or {}).get('name') or '')
        if not name or FUEL_RX.search(name):
            continue
        try:
            if abs(float(c.get('sum') or 0) - a) > 1:
                continue
        except (TypeError, ValueError):
            continue
        m = re.match(r'(\d{2})\.(\d{2})\.(\d{4})', str(c.get('date') or ''))
        if m:
            cd = datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        else:
            try:
                cd = datetime.date.fromisoformat(str(c.get('at') or '')[:10])
            except ValueError:
                continue
        if abs((cd - d).days) <= 1:
            return c
    return None


def receipt_match(rec, ctx=None):
    return receipt_info(rec, ctx) is not None


def state():
    st = bank_store.load('fuel_bank') or {}
    st.setdefault('asked', {})
    st.setdefault('done', {})
    return st
