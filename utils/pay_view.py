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


def items(rows, today=None):
    """[(группа, срок|None, заказчик, сумма, пояснение)] неоплаченных строк календаря."""
    today = today or datetime.date.today()
    out = []
    for r in rows[7:]:
        r = list(r) + [''] * 16
        name, amount = str(r[2]).strip(), _rub(r[3])
        if not name or not amount or str(r[8]).strip() or name.startswith('Новая строка'):
            continue
        promised = _date(r[15])  # 2.12: дата, которую назвал заказчик, — главнее срока по заявке
        due = promised or _date(r[7])
        if due:
            group = 'late' if due < today else 'today' if due == today else 'wait'
            note = ' (обещали)' if promised else ''
        else:
            group = 'docs'
            note = 'документы ещё не получены' if not str(r[6]).strip() else 'нет срока — уточнить условие'
            if not str(r[5]).strip():
                note = 'документы ещё не отправлены'
        out.append((group, due, name, amount, note))
    return out


def text(rows, today=None):
    today = today or datetime.date.today()
    got = items(rows, today)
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
