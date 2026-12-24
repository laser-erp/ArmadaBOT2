"""Один платёж из выписки за несколько рейсов — разбор по календарю АРМАДЫ (24.12.2026).

Порт utils/pay_split.run на адаптер armada_pay_rows: отметки оплат пишутся в АРМАДУ, а вопросы админу
(«какие рейсы оплачены») — в pay_pick, как и раньше. Суммы/названия/счета берутся из строк АРМАДЫ.
"""
from utils import bank_store
from utils.pay_match import _money, similar
from utils.pay_split import bill_of, bills_in, plan
from utils.pay_split import _bills_exact as bills_exact


def _rows(rows_):
    free, paid = [], []
    for r in (rows_ or [])[7:]:
        r = list(r) + [''] * 18
        if not str(r[2]).strip() or not str(r[3]).strip():
            continue
        tup = (str(r[11]).strip(), r[2], r[3], r[4], r[1])
        (paid if str(r[8]).strip() else free).append(tup)
    return free, paid


def _text(t, money, body):
    return (f'📅 Календарь: {body} — платёж {money:,.0f} ₽ от '
            f'{t["date"][8:10]}.{t["date"][5:7]}').replace(',', ' ')


def run(txs, done_ids):
    """Поступления, которые не разобрал pay_match. → тексты админу; вопросы — в 'pay_pick'."""
    from utils import armada_pay_rows as A, armada_pay_write as W
    rows, paid_rows = _rows(A.rows())
    picks, out, used = bank_store.load('pay_pick'), [], set()
    for t in txs:
        if t['id'] in done_ids or t['id'] in picks:
            continue
        free = [r for r in rows if r[0] not in used]
        money = _money(t['amount'])
        bills = bills_in(t.get('purpose'))
        if bills:
            unpaid_bill = [r for r in free if similar(r[1], t) and bill_of(r[3]) in bills]
            paid_bill = [r for r in paid_rows if similar(r[1], t) and bill_of(r[3]) in bills]
            ok, _unknown = bills_exact(unpaid_bill, paid_bill, bills, money)
            if ok:
                for r in unpaid_bill:
                    W.mark_paid(r[0], paid_at=t['date'][:10], comment='Оплата по выписке (Точка)', how='по выписке')
                    used.add(r[0])
                picks[t['id']] = {'done': True}
                paid_txt = ''
                if paid_bill:
                    paid_txt = '; ранее уже были оплачены: ' + ', '.join(
                        f'счёт №{bill_of(r[3])} ({r[4][:5]}, {r[2]})' for r in paid_bill)
                out.append(_text(t, money, f'{unpaid_bill[0][1]}') + ' разобран по счетам из назначения: '
                           + ', '.join(f'счёт №{bill_of(r[3])} ({r[4][:5]} — {r[2]})' for r in unpaid_bill)
                           + paid_txt + ' — сошлось.')
                continue
        if bills and not any(bill_of(r[3]) in bills for r in free if similar(r[1], t)):
            paid_b = [r for r in paid_rows if similar(r[1], t) and bill_of(r[3]) in bills]
            if paid_b and money is not None:
                known_b = {bill_of(r[3]) for r in paid_b}
                total_b = sum(_money(r[2]) or 0 for r in paid_b)
                if not (set(bills) - known_b) and abs(total_b - money) < 1:
                    picks[t['id']] = {'done': True}
                    out.append(_text(t, money, 'все счета из назначения уже оплачены')
                               + f' ({", ".join("№" + b for b in sorted(known_b))}: {total_b:,.0f} ₽) — '
                               'похоже на повторную оплату, проверьте.')
                    continue
        got = plan(free, t)
        if not got:
            continue
        kind, rs = got
        if kind == 'match':
            for r in rs:
                W.mark_paid(r[0], paid_at=t['date'][:10], comment='Оплата по выписке (Точка)', how='по выписке')
                used.add(r[0])
            picks[t['id']] = {'done': True}
            out.append(f'📅 Календарь: {rs[0][1]} — одним платежом {_money(t["amount"]):,.0f} ₽ от '
                       f'{t["date"][8:10]}.{t["date"][5:7]} оплачены рейсы: '.replace(',', ' ')
                       + ', '.join(f'{r[4][:5]} — {r[2]}' for r in rs))
        else:
            sug = {r[0] for r in rs if bill_of(r[3]) in bills} if bills else set()
            note = ''
            if bills:
                known = {bill_of(r[3]) for r in list(rs) + paid_rows if bill_of(r[3])}
                parts = [f'счёт №{bill_of(r[3])} → {r[4][:5]} · {r[2]}' for r in rs if r[0] in sug]
                if parts:
                    note = 'По назначению похоже на: ' + '; '.join(parts) + '.'
                miss = sorted(set(bills) - known)
                if miss:
                    note += (' ' if note else '') + 'Не нашёл счёт(а): ' + ', '.join('№' + b for b in miss) + '.'
            picks[t['id']] = {'sent': False, 'src': 'armada', 'amount': t['amount'], 'date': t['date'][:10],
                              'name': t.get('name', ''), 'purpose': t.get('purpose', '')[:150], 'note': note,
                              'rows': [{'row': r[0], 'name': r[1], 'amount': r[2], 'trip': r[4][:10],
                                        'suggest': r[0] in sug} for r in rs]}
    bank_store.save('pay_pick', picks)
    return out
