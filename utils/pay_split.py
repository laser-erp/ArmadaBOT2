"""Один платёж за несколько рейсов (Евгений 2.12: «а если рейсов несколько, а заказчик оплатил одной суммой и не
написал?»). Поступления, которые не сошлись один к одному (utils/pay_match):
1) в назначении номера счетов («по сч. №78, 79») и сумма этих рейсов = платежу → закрыть их;
2) иначе среди неоплаченных рейсов этого заказчика ровно один набор с суммой платежа → закрыть его;
3) несколько вариантов / частичная оплата → админу кнопки «какие рейсы оплачены» (handlers/admin/pay_pick)."""
import itertools
import re

from utils import bank_store
from utils.pay_match import _money, similar


def bill_of(cond):
    m = re.match(r'\s*Счёт\s*№\s*(\d+)', str(cond or ''))
    return m.group(1) if m else ''


def bills_in(purpose):
    """«по сч. №79, 80», «счета 79 и 80», «№79, №80 от 25.11» → {'79', '80'}."""
    out = set()
    for m in re.finditer(r'(?:№|сч[её]т\w*|сч\.)\s*№?\s*((?:\d{1,5}(?!\d|[./]\d)\s*(?:,|;|и)?\s*№?\s*)+)', str(purpose or ''), re.I):
        out |= set(re.findall(r'\d{1,5}', m.group(1)))
    return out


def plan(rows, t):
    """rows — [(строка, заказчик, сумма, условие, дата рейса)] без оплаты. → ('match', [строки]) / ('ask', [строки]) / None."""
    money = _money(t['amount'])
    cands = [r for r in rows if similar(r[1], t) and _money(r[2])]
    if not cands or money is None:
        return None
    bills = bills_in(t.get('purpose'))
    by_bill = [r for r in cands if bill_of(r[3]) and bill_of(r[3]) in bills]
    if by_bill and abs(sum(_money(r[2]) for r in by_bill) - money) < 1:
        return 'match', by_bill
    combos = [c for n in range(2, min(len(cands), 8) + 1) for c in itertools.combinations(cands, n)
              if abs(sum(_money(r[2]) for r in c) - money) < 1]
    if len(combos) == 1:
        return 'match', list(combos[0])
    return 'ask', cands


def run(txs, done_ids):
    """Поступления, которые не разобрал pay_match (их id нет в done_ids). → тексты админу; вопросы — в 'pay_pick'."""
    from gs import pay_calendar as pc
    ws_rows = pc._ws().get_all_values()
    rows = [(i + 1, r[2], r[3], r[4], r[1]) for i, r in enumerate(ws_rows) if i >= pc.FIRST - 1
            for r in [r + [''] * 10] if str(r[2]).strip() and str(r[3]).strip() and not str(r[8]).strip()]
    picks, out, used = bank_store.load('pay_pick'), [], set()
    for t in txs:
        if t['id'] in done_ids or t['id'] in picks:
            continue
        free = [r for r in rows if r[0] not in used]
        got = plan(free, t)
        if not got:
            continue
        kind, rs = got
        if kind == 'match':
            for r in rs:
                pc.put(r[0], 'paid', t['date'][:10])
                used.add(r[0])
            picks[t['id']] = {'done': True}
            out.append(f'📅 Календарь: {rs[0][1]} — одним платежом {_money(t["amount"]):,.0f} ₽ от '
                       f'{t["date"][8:10]}.{t["date"][5:7]} оплачены рейсы: '.replace(',', ' ')
                       + ', '.join(f'{r[4][:5]} — {r[2]}' for r in rs))
        else:
            picks[t['id']] = {'sent': False, 'amount': t['amount'], 'date': t['date'][:10], 'name': t.get('name', ''),
                              'purpose': t.get('purpose', '')[:150],
                              'rows': [{'row': r[0], 'name': r[1], 'amount': r[2], 'trip': r[4][:10]} for r in rs]}
    bank_store.save('pay_pick', picks)
    return out
