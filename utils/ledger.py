"""Движение денег по всем счетам «Точки» — фонды и основной (этап A, 10.12).
Евгений: «бот должен понимать, к какому фонду отнести платёж» и «контролировать все списания».
Раньше бот смотрел только основной счёт — траты и возвраты из фондов были невидимы.

Счета фондов — config.FUND_ACCOUNTS, основной — tochka.account(). Только чтение банка.
"""
import datetime
import re

from utils import tochka

TOPUP = 'пополнение фонда'
SPEND = 'трата из фонда'
RETURN = 'возврат из фонда'
INCOME = 'поступление'
PAYMENT = 'списание'
TRANSFER_IN = 'перевод в фонд'
TRANSFER_SELF = 'перевод себе'
SELF_IN = 'перевод себе (поступление)'  # 16.12: свой перевод/возврат из фонда на основной — НЕ доход
CASH_IN = 'внесение наличных'            # 16.12: внесение через банкомат — НЕ доход
OUR = 'армада'
_DEPOSIT_RE = r'(?i)внесение через банкомат|внесение наличных|пополнение через банкомат'
_OWN_RE = r'(?i)перевод\s+собственных|собственных\s+средств'


def _funds():
    from utils import funds
    return funds.accounts()


def accounts():
    """[(счёт, 'Фонд X'|'Основной'), ...]: фонды из config + основной счёт из банка."""
    out = [(acc, name) for name, acc in _funds().items() if acc]
    try:
        main, _ = tochka.account()
        if main and main not in [a for a, _ in out]:
            out.append((main, 'Основной'))
    except Exception:
        pass
    return out


def _name(t, side):
    party = t.get('CreditorParty' if side == 'debit' else 'DebtorParty') or {}
    return (party.get('name') or '').strip()


def _party(t, side):
    return t.get('CreditorParty' if side == 'debit' else 'DebtorParty') or {}


def _acc_no(value):
    """'407028.../044525104' / {'identification': …} → '407028...'."""
    if isinstance(value, dict):
        value = value.get('identification') or ''
    return str(value or '').split('/')[0].strip()


def _counter_account(t, side):
    key = 'DebtorAccount' if side == 'credit' else 'CreditorAccount'
    return _acc_no(t.get(key))


def _fund_by_account(t, side):
    """Фонд-контрагент по счёту из выписки (счета фондов — utils/funds.accounts())."""
    acc = _counter_account(t, side)
    if not acc:
        return ''
    try:
        for name, a in _funds().items():
            if a and _acc_no(a) == acc:
                return name
    except Exception:
        pass
    return ''


def _norm_party(x):
    x = str(x or '').lower().replace('ё', 'е')
    x = re.sub(r'[«»"\'()]', ' ', x)
    x = re.sub(r'\b(ооо|оао|зао|пао|ао|ип)\b', ' ', x)
    return ' '.join(x.split())


def _own_party(party):
    """Наш контрагент: ИНН или название нашей компании (а не просто слово «армада» в чужом названии)."""
    from utils import company
    p = party or {}
    inn = str(p.get('inn') or '').strip()
    try:
        our_inn = str(company.get('inn') or '')
        names = {company.get('name', ''), company.get('short', ''), company.get('file_name', '')}
    except Exception:
        our_inn, names = '', {'ООО «АРМАДА»', 'АРМАДА', 'ООО АРМАДА'}
    if inn and our_inn and inn == our_inn:
        return True
    n = _norm_party(p.get('name'))
    return bool(n) and any(n == _norm_party(x) for x in names)


def _own_account(t, side):
    """Счёт контрагента — наш (счёт фонда или основной р/с)."""
    from utils import company
    acc = _counter_account(t, side)
    if not acc:
        return False
    try:
        if acc == _acc_no(company.get('rs')):
            return True
    except Exception:
        pass
    try:
        return any(a and _acc_no(a) == acc for a in _funds().values())
    except Exception:
        return False


def classify(acc, fund, t):
    """→ (вид операции, фонд-источник/получатель, контрагент, сумма). Без сети — чистая логика.

    16.12 (аудит 1.14): свои переводы и внесение через банкомат — не доход; перевод основной→фонд узнаём
    по счёту контрагента (счета фондов) и назначению, даже если в тексте нет «в фонд»."""
    amt = float((t.get('Amount') or {}).get('amount') or 0)
    side = (t.get('creditDebitIndicator') or '').lower()
    desc = t.get('description') or ''
    low = desc.lower()
    party = _name(t, side)
    own = _own_party(_party(t, side)) or bool(re.search(_OWN_RE, low)) or _own_account(t, side)
    if fund != 'Основной':  # счёт фонда
        if side == 'credit':
            return TOPUP, fund, party or 'Точка', amt
        if own:
            return RETURN, fund, party, amt
        return SPEND, fund, party or desc[:40], amt
    # основной счёт
    if side == 'credit':
        if re.search(_DEPOSIT_RE, low):  # внесение наличных через банкомат — не доход
            return CASH_IN, '', party or desc[:40], amt
        target = _fund_by_account(t, side)  # возврат/перевод из фонда или своего счёта — не доход
        if target or own:
            return SELF_IN, target.lower() if target else '', party or desc[:40], amt
        return INCOME, '', party or desc[:40], amt
    target = _fund_by_account(t, side)
    if target:
        target = target.lower()
    else:
        m = re.search(r'в\s+фонд\s+(.+?)(?:\s+с\s+операции|\s*$)', low)
        target = m.group(1).strip(' .,') if m else ''
    if target:
        return TRANSFER_IN, target, 'Точка', amt
    if own:
        return TRANSFER_SELF, '', party or desc[:40], amt
    return PAYMENT, '', party or desc[:40], amt


def flows(start=None, end=None):
    """Все операции по фондам и основному счёту → [{date, fund, kind, amount, party, purpose}]."""
    end = end or datetime.date.today().isoformat()
    start = start or datetime.date.today().replace(day=1).isoformat()
    rows = []
    for acc, fund in accounts():
        try:
            st = tochka.statement(acc, start, end, wait=90)
        except Exception:
            continue
        tx = st if isinstance(st, list) else ((st or {}).get('Transactions') or [])
        for t in tx:
            if (t.get('status') or 'Booked') != 'Booked':
                continue
            kind, src, party, amt = classify(acc, fund, t)
            party_obj = (t.get('CreditorParty' if (t.get('creditDebitIndicator') or '').lower() == 'debit'
                              else 'DebtorParty') or {})
            rows.append({'date': (t.get('documentProcessDate') or '')[:10], 'fund': fund,
                         'kind': kind, 'target': src, 'amount': amt, 'party': party,
                         'inn': (party_obj.get('inn') or ''),
                         'purpose': (t.get('description') or '')[:150]})
    rows.sort(key=lambda r: (r['date'], r['fund']))
    return rows


def balances():
    """[(фонд, остаток)] по фондам + основной счёт."""
    out = []
    for acc, fund in accounts():
        try:
            out.append((fund, float(tochka.balance(acc) or 0)))
        except Exception:
            out.append((fund, None))
    return out


def summary(rows=None):
    """Свод по фондам: {фонд: {'topup', 'spent', 'returned'}} + основной {'in', 'out', 'to_funds'}."""
    rows = rows if rows is not None else flows()
    per = {}
    for r in rows:
        f = r['fund']
        per.setdefault(f, {'topup': 0.0, 'spent': 0.0, 'returned': 0.0, 'in': 0.0, 'out': 0.0, 'to_funds': 0.0,
                           'self_in': 0.0, 'cash_in': 0.0})
        if r['kind'] == TOPUP:
            per[f]['topup'] += r['amount']
        elif r['kind'] == SPEND:
            per[f]['spent'] += r['amount']
        elif r['kind'] == RETURN:
            per[f]['returned'] += r['amount']
        elif r['kind'] == INCOME:
            per[f]['in'] += r['amount']
        elif r['kind'] == SELF_IN:
            per[f]['self_in'] += r['amount']
        elif r['kind'] == CASH_IN:
            per[f]['cash_in'] += r['amount']
        elif r['kind'] in (PAYMENT, TRANSFER_SELF):
            per[f]['out'] += r['amount']
        elif r['kind'] == TRANSFER_IN:
            per[f]['to_funds'] += r['amount']
    return per


def money(v, dec=2):
    """2 250,00 — русский формат (тысячи пробелом, дробь запятой)."""
    s = f'{float(v or 0):,.{dec}f}'
    return s.replace(',', ' ').replace('.', ',')


def text(start=None, end=None):
    """Текст для бота: остатки + свод за период."""
    end = end or datetime.date.today().isoformat()
    start = start or datetime.date.today().replace(day=1).isoformat()
    rows = flows(start, end)
    per = summary(rows)
    out = ['💰 <b>Фонды Точки</b>', '']
    total = 0.0
    for fund, bal in balances():
        if bal is None:
            out.append(f'{fund}: не удалось получить остаток')
            continue
        total += bal
        out.append(f'<b>{fund}</b>: {money(bal)} ₽')
    out.append(f'<i>Всего на счетах: {money(total)} ₽</i>')
    out += ['', f'<b>За период {start[8:10]}.{start[5:7]}–{end[8:10]}.{end[5:7]}</b>']
    for fund in [f for f in per if f != 'Основной']:
        p = per[fund]
        out.append(f'{fund}: +{money(p["topup"], 0)} / −{money(p["spent"], 0)} / возврат {money(p["returned"], 0)}')
    main = per.get('Основной') or {}
    if main:
        out.append(f'Основной: поступило {money(main["in"], 0)}, списано {money(main["out"], 0)}, '
                   f'в фонды {money(main["to_funds"], 0)}')
        other = main.get('self_in', 0) + main.get('cash_in', 0)
        if other:  # 16.12: свои переводы и наличные через банкомат — не доход
            out.append(f'<i>Основной: ещё {money(other, 0)} ₽ — свои переводы/внесение наличных (не доход)</i>')
    return '\n'.join(out)
