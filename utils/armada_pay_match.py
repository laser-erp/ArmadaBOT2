"""Поступления из выписки Точки → оплаты в календаре АРМАДЫ (24.12.2026).

Раньше utils/pay_match/pay_split читали Google-лист и писали «Дату оплаты» в него. Теперь строки и оплаты —
в АРМАДЕ (armada_pay_rows/armada_pay_write). Логика подбора (ИНН/название, сумма ±1 ₽, номера счетов
в назначении, один платёж за несколько рейсов) сохранена; вопросы админу — через pay_pick.
"""
from utils import bank_store
from utils.pay_match import by_bill_first, match, unsettled
from utils.pay_split import bill_of


def _rows(rows_):
    """Строки календаря → [(ключ, заказчик, сумма, условие, дата рейса)] (неоплаченные/оплаченные)."""
    out = []
    for r in (rows_ or [])[7:]:
        r = list(r) + [''] * 18
        if str(r[2]).strip() and str(r[3]).strip():
            out.append((str(r[11]).strip(), r[2], r[3], r[4], r[1], bool(str(r[8]).strip())))
    return out


def run(txs, matched=None):
    """Оплаты по выписке → тексты админам. matched — сюда id поступлений, которые уже разобраны."""
    from utils import armada_pay_rows as A, armada_pay_write as W
    from utils import armada_pay_split
    all_rows = A.rows()
    txs = unsettled(all_rows, txs)
    rows_ = [(k, n, a) for k, n, a, c, d, paid in _rows(all_rows) if not paid]
    bills_of = {k: bill_of(c) for k, n, a, c, d, paid in _rows(all_rows) if bill_of(c)}
    rows_ = by_bill_first(rows_, txs, bills_of)
    ids, done = set(), []
    for key, name, t in match(rows_, txs):
        res = W.mark_paid(key, paid_at=t['date'][:10], comment='Оплата по выписке (Точка)', how='по выписке')
        if not res.get('ok'):
            continue
        ids.add(t['id'])
        row = next((x for x in _rows(all_rows) if x[0] == key), (key, name, '', '', '', False))
        bill = bill_of(row[3])
        tail = f', счёт №{bill} оплачен' if bill else ' оплачен'
        done.append(f'💰 Пришло {float(t["amount"]):,.0f} ₽ от {t["name"]} — {name}{tail}'.replace(',', ' '))
    try:  # один платёж за несколько рейсов
        done += armada_pay_split.run(txs, ids)
        ids |= {k for k, p in (bank_store.load('pay_pick') or {}).items() if p.get('done') or p.get('sent') is not None}
    except Exception:
        import logging
        logging.exception('Календарь АРМАДЫ: один платёж за несколько рейсов')
    if matched is not None:
        matched |= ids
    return done
