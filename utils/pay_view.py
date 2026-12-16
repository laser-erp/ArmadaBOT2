"""💳 Кто, сколько и когда должен заплатить — по «Платёжному календарю» (Евгений 2.12: «как теперь посмотреть, кто через
сколько и какую сумму оплатить должен?»). Не оплачено (I пусто): просрочено / сегодня / срок идёт (через N дн.) /
ждём получения документов (срока ещё нет)."""
import datetime
import re


def _date(s):
    try:
        return datetime.datetime.strptime(str(s).strip()[:10], '%d.%m.%Y').date()
    except ValueError:
        return None


def _rub(s):
    v = re.sub(r'[^\d,.]', '', str(s)).replace(',', '.')
    try:
        return float(v)
    except ValueError:
        return 0.0


def _fmt(x):
    return f'{x:,.0f}'.replace(',', ' ') + ' ₽'


def _days(n):
    return f'{n} дн.'


def _post_status():
    """Фактические статусы писем по трекам (files/bank/post_status.json); при недоступности — {}."""
    try:
        from utils import bank_store
        return bank_store.load('post_status') or {}
    except Exception:
        return {}


def _track(r):
    return re.sub(r'\D', '', str(r[12] if len(r) > 12 else '').strip())


def _letter_status(r, statuses):
    """Статус письма: сначала фактический post_status по треку (16.12: J — формула оплаты, а не статус почты),
    иначе то, что написано в J."""
    tr = _track(r)
    st = (statuses or {}).get(tr) if tr else ''
    if st:
        return str(st).strip()
    return str(r[9]).strip()


def items(rows, today=None, statuses=None):
    """[(группа, срок|None, заказчик, сумма, пояснение)] неоплаченных строк календаря."""
    today = today or datetime.date.today()
    if statuses is None:
        statuses = _post_status()
    from utils.cash_word import is_cash
    out = []
    for r in rows[7:]:
        r = list(r) + [''] * 16
        name, amount = str(r[2]).strip(), _rub(r[3])
        if not name or not amount or str(r[8]).strip() or name.startswith('Новая строка'):
            continue
        if is_cash(r[4]):  # 16.12: наличные не ждём (оплата на месте; orders_paid считает их оплаченными)
            continue
        promised = _date(r[15])  # 2.12: дата, которую назвал заказчик, — главнее срока по заявке
        due = promised or _date(r[7])
        if due:
            group = 'late' if due < today else 'today' if due == today else 'wait'
            note = ' (обещали)' if promised else ''
        else:
            group = 'docs'
            sent, got = str(r[5]).strip(), str(r[6]).strip()
            low = (sent + ' ' + got).lower()
            if 'не требуется' in low:
                note = 'документы не нужны (ЭДО/наличные) — срок уточнить'
            elif not sent:
                note = 'документы ещё не отправлены'
            else:
                st = _letter_status(r, statuses)
                sl = st.lower()
                if sl.startswith(('прибыло', 'ожидает адресата')) or 'месте вручения' in sl:
                    note = 'письмо в отделении — не получено'  # 16.12: не «не получены», а «лежит в отделении»
                elif 'пути' in sl or 'покинуло' in sl:
                    note = 'письмо в пути — не получено'
                elif 'присвоен' in sl or 'не принято' in sl:
                    note = 'письмо ещё не принято Почтой'
                elif 'получен' in sl or 'оплачен' in sl:
                    note = 'получено — не заполнена дата получения'
                elif not got:
                    note = 'документы ещё не получены'
                else:
                    note = 'нет срока — уточнить условие'
        out.append((group, due, name, amount, note))
    return out


def text(rows, today=None, statuses=None):
    today = today or datetime.date.today()
    got = items(rows, today, statuses)
    if not got:
        return '💳 Все рейсы оплачены.'
    parts = [f'💳 Ждём оплату: {_fmt(sum(x[3] for x in got))}']
    titles = {'late': '⏰ Просрочено', 'today': '📅 Сегодня', 'wait': '⏳ Срок идёт', 'docs': '📮 Срок ещё не начался'}
    for g in ('late', 'today', 'wait', 'docs'):
        rows_g = sorted((x for x in got if x[0] == g), key=lambda x: (x[1] or datetime.date.max, x[2]))
        if not rows_g:
            continue
        parts.append(f'\n{titles[g]} — {_fmt(sum(x[3] for x in rows_g))}:')
        for _, due, name, amount, note in rows_g:
            if g == 'late':
                when = f'срок {due:%d.%m}{note}, просрочено на {_days((today - due).days)}'
            elif g == 'today':
                when = f'срок сегодня{note}'
            elif g == 'wait':
                when = f'до {due:%d.%m}{note}, через {_days((due - today).days)}'
            else:
                when = note
            parts.append(f'• {name} — {_fmt(amount)}, {when}')
    return '\n'.join(parts)


def calendar_text():
    from gs import pay_calendar as pc
    return text(pc._ws().get_all_values())
