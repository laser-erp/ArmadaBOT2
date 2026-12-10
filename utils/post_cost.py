"""Расходы на Почту (Евгений 8.12: «отдельная ячейка с балансом в Платёжном календаре; пополняется расходами на почту из
выписки и вычитается письмами»; «оплаченное марками баланс Почты Бизнес не уменьшает»). Письма оплачиваются с онлайн-баланса
«Почта Бизнес» или марками (покупка марок картой в отделении — в выписке «Почта»). Стоимость письма — из ответа Почты →
столбец N «Почта, ₽» (любое письмо) и, если оплата с онлайн-баланса, столбец Q «С баланса Почты, ₽».
Ячейка O5 календаря (формула, считает таблица): пополнения баланса из выписки (статья «Баланс Почты (пополнение)») − сумма Q.
Бот ячейку только читает: остаток при оформлении письма и в утренней сводке (API Почты остаток не отдаёт)."""
import re

LOW = 300      # ₽: меньше — предупреждаем в сводке
CELL = 'O5'


ONLINE = ('ONLINE_PAYMENT_MARK', 'CASHLESS')  # способы оплаты с онлайн-баланса; STAMP — марки, баланс не трогают


def put_costs(rows, res):
    """Стоимость письма → столбец «Почта, ₽» строк календаря его заказов (одно письмо на несколько заказов — поровну);
    оплата с онлайн-баланса — ещё и «С баланса Почты, ₽». → сколько строк заполнили."""
    cost = float(res.get('cost') or 0)
    rows = [r for r in (rows or []) if r]
    if cost <= 0 or not rows:
        return 0
    from gs import pay_calendar
    each = round(cost / len(rows), 2)
    for r in rows:
        pay_calendar.put(r, 'post', each)
        if res.get('pay') in ONLINE:
            pay_calendar.put(r, 'post_online', each)
    return len(rows)


def parse(text):
    """'1 051,3' / '599,7 ₽' / '-12,5' → float; пусто или не число → None."""
    t = re.sub(r'[^\d,.\-]', '', str(text or '')).replace(',', '.')
    try:
        return float(t) if t not in ('', '-', '.') else None
    except ValueError:
        return None


def balance():
    """Остаток из ячейки O5 «Платёжного календаря» или None (не прочитали)."""
    try:
        from gs import pay_calendar
        return parse(pay_calendar._ws().acell(CELL).value)
    except Exception:
        return None


def line(value=None):
    """Строка сводки: расчётный остаток баланса Почты ('' — ячейку не прочитали)."""
    v = balance() if value is None else value
    if v is None:
        return ''
    warn = ' ⚠️ мало — пополните «Почта Бизнес»' if v < LOW else ''
    return f'📮 Баланс Почты (ячейка в «Платёжном календаре»): {v:,.0f} ₽'.replace(',', ' ') + warn
