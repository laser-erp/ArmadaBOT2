"""Лист «План»: бюджет месяца — план по статьям, план↔факт, фонды (этап B, 10.12).
План берётся из листа (админ может править блок «ПЛАН»); если пусто — из факта прошлого месяца (utils/plan).
"""
import datetime

from gs import sheets
from utils import ledger, plan

TITLE = 'План'
HEAD = ['Раздел', 'Статья / фонд', 'План, ₽', 'Факт, ₽', 'Остаток плана, ₽', '%', 'Комментарий']


def _ws(book):
    try:
        return sheets.ws(book, TITLE)
    except Exception:
        w = book.add_worksheet(title=TITLE, rows=120, cols=len(HEAD))
        sheets.created(TITLE, w)
        return w


def read_plan(w):
    """План из блока «ПЛАН НА МЕСЯЦ» (статья в B, сумма в C). Пусто — {}."""
    out = {}
    for r in w.get_all_values():
        r = list(r) + [''] * 7
        if r[0].strip() != 'ПЛАН':
            continue
        try:
            v = float(str(r[2]).replace(' ', '').replace(',', '.').replace('₽', ''))
        except ValueError:
            continue
        if r[1].strip():
            out[r[1].strip()] = v
    return out


def matrix(plan_map=None, start=None, end=None):
    start, end = (start, end) if start and end else plan.month_bounds()
    plan_map = dict(plan_map if plan_map is not None else plan.history_plan())
    for k in list(plan_map):  # 10.12: наличные/подотчёт — не расходы, из плана убираем
        if k in plan.spend_rules.NOT_SPEND:
            plan_map.pop(k)
    for k, v in plan.FIXED.items():  # постоянные из договоров — в план всегда
        if v and not plan_map.get(k):
            plan_map[k] = v
    fact = plan.actual(start, end)
    rows = plan.compare(plan_map, fact)
    out = [HEAD,
           ['ПЛАН НА МЕСЯЦ', f'{start} — {end}', '', '', '', '', 'правьте суммы в колонке «План»'],
           ['Обновлено', datetime.datetime.now().strftime('%d.%m.%Y %H:%M'), '', '', '', '', '']]
    for r in rows:
        src = 'из истории' if r['cat'] in plan_map else 'появилась в факте'
        out.append(['ПЛАН', r['cat'], round(r['plan'], 0), '', '', '', src])
    out += [['', '', '', '', '', '', ''],
            ['ПЛАН ↔ ФАКТ', f'{start} — {end}', '', '', '', '', '']]
    for r in rows:
        pct = '' if r['pct'] is None else f'{r["pct"]:.0f}%'
        out.append(['ФАКТ', r['cat'], round(r['plan'], 0), round(r['fact'], 2),
                    round(r['left'], 2), pct, 'перерасход' if r['left'] < -100 else ''])
    out += [['', '', '', '', '', '', ''],
            ['ФОНДЫ', 'остаток / пополнено / израсходовано за период', '', '', '', '', '']]
    summ = plan.ledger.summary(plan.ledger.flows(start, end))
    balances = dict(plan.ledger.balances())
    for fund, bal in balances.items():
        s = summ.get(fund, {})
        out.append(['ФОНД', fund, round(bal or 0, 2), round(s.get('topup', 0) + s.get('in', 0), 2),
                    round(s.get('spent', 0) + s.get('out', 0), 2), '',
                    'тает' if (s.get('spent', 0) > s.get('topup', 0) and fund != 'Основной') else ''])
    warn = plan.alerts(rows)
    if warn:
        out += [['', '', '', '', '', '', ''], ['ВНИМАНИЕ', ' | '.join(warn), '', '', '', '', '']]
    return out


def refresh(book=None):
    """Переписать лист «План». → число строк."""
    if book is None:
        from gs.gs import _book
        book = _book()
    w = _ws(book)
    saved = read_plan(w)  # правки админа сохраняем
    data = matrix(saved or None)
    w.clear()
    w.update('A1', data, value_input_option='USER_ENTERED')
    return len(data)
