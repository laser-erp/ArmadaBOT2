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
    m = re.match(r'\s*Сч[её]т\s*№\s*(\d+)', str(cond or ''))  # 16.12: «Счет» и «Счёт»
    return m.group(1) if m else ''


def bills_in(purpose):
    """Номера счетов из назначения платежа: «по сч. №79, 80», «счета 79 и 80», «счёт №80 от 30.11.26, №84 от 05.12.26».
    16.12 (аудит): НЕ считаем номерами счетов «договор № 12» / «заявка № 45» / «акт № 3»."""
    t = str(purpose or '')
    out = set()
    for m in re.finditer(r'№\s*(\d{1,10})(?!\d|[./]\d)', t):
        pre = t[max(0, m.start() - 40):m.start()].lower()
        # ближайшее ключевое слово перед номером: «счёт/сч.» — это счёт; «договор/заявка/акт/…» — не счёт
        best, pos = '', -1
        for kw, kind in ((r'сч[её]т\w*|сч\.', 'bill'), (r'договор\w*', 'other'), (r'заявк\w*', 'other'),
                         (r'акт\w*', 'other'), (r'контракт\w*', 'other'), (r'накладн\w*', 'other'),
                         (r'ттн', 'other'), (r'транспортн\w*', 'other')):
            ms = list(re.finditer(kw, pre))
            if ms and ms[-1].start() > pos:
                pos, best = ms[-1].start(), kind
        if best == 'other':
            continue
        out.add(m.group(1))
    for m in re.finditer(r'(?i)(?:сч[её]т\w*|сч\.)\s*№?\s*(\d{1,10}(?:\s*(?:,|;|и)\s*№?\s*\d{1,10})*)', t):
        out |= set(re.findall(r'\d{1,10}', m.group(1)))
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
    # 16.12 (аудит): в назначении названы счета — по сумме не подбираем (можно закрыть не те рейсы), только спросить
    if bills:
        return 'ask', cands
    combos = [c for n in range(2, min(len(cands), 8) + 1) for c in itertools.combinations(cands, n)
              if abs(sum(_money(r[2]) for r in c) - money) < 1]
    if len(combos) == 1:
        return 'match', list(combos[0])
    return 'ask', cands


def _bills_exact(unpaid_match, paid_match, bills, money):
    """16.12 (Мирончук 31 000: счета №80, №84 и уже оплаченный №83): сходится ли платёж по номерам счетов,
    если учесть уже оплаченные ранее рейсы из назначения. → (ok, unknown_bills)."""
    if not bills or not unpaid_match or money is None:
        return False, set()
    known = {bill_of(r[3]) for r in list(unpaid_match) + list(paid_match) if bill_of(r[3])}
    unknown = set(bills) - known
    total = sum(_money(r[2]) or 0 for r in unpaid_match) + sum(_money(r[2]) or 0 for r in paid_match)
    return (not unknown and abs(total - money) < 1), unknown


def run(txs, done_ids):
    """Поступления, которые не разобрал pay_match (их id нет в done_ids). → тексты админу; вопросы — в 'pay_pick'.
    16.12: если в назначении есть номера счетов, а часть из них уже оплачена ранее (Мирончук: №80 + №84 + №83,
    где №83 оплачен 10.12) — сверяем сумму с учётом уже оплаченных и раскладываем сами."""
    from gs import pay_calendar as pc
    ws_rows = pc._ws().get_all_values()
    rows = [(i + 1, r[2], r[3], r[4], r[1]) for i, r in enumerate(ws_rows) if i >= pc.FIRST - 1
            for r in [r + [''] * 10] if str(r[2]).strip() and str(r[3]).strip() and not str(r[8]).strip()]
    paid_rows = [(i + 1, r[2], r[3], r[4], r[1]) for i, r in enumerate(ws_rows) if i >= pc.FIRST - 1
                 for r in [r + [''] * 10] if str(r[2]).strip() and str(r[3]).strip() and str(r[8]).strip()]
    picks, out, used = bank_store.load('pay_pick'), [], set()
    for t in txs:
        if t['id'] in done_ids or t['id'] in picks:
            continue
        free = [r for r in rows if r[0] not in used]
        money = _money(t['amount'])
        bills = bills_in(t.get('purpose'))
        # 22.12 (Евгений): «предоплата/аванс» без номеров счетов — НЕ спрашиваем рейсы; это аванс клиента.
        if not bills and re.search(r'(?i)(предоплат\w*|аванс\w*)', str(t.get('purpose') or '')):
            picks[t['id']] = {'sent': False, 'amount': t['amount'], 'date': t['date'][:10],
                              'name': t.get('name', ''), 'purpose': t.get('purpose', '')[:150],
                              'prepay': True, 'note': 'Предоплата/аванс — оставить авансом клиента, не разносить по рейсам.',
                              'rows': []}
            continue
        handled = False
        if bills:
            unpaid_bill = [r for r in free if similar(r[1], t) and bill_of(r[3]) in bills]
            paid_bill = [r for r in paid_rows if similar(r[1], t) and bill_of(r[3]) in bills]
            ok, unknown = _bills_exact(unpaid_bill, paid_bill, bills, money)
            if ok:
                for r in unpaid_bill:
                    pc.put(r[0], 'paid', t['date'][:10])
                    used.add(r[0])
                picks[t['id']] = {'done': True}
                paid_txt = ''
                if paid_bill:
                    paid_txt = '; ранее уже были оплачены: ' + ', '.join(
                        f'счёт №{bill_of(r[3])} ({r[4][:5]}, {r[2]})' for r in paid_bill)
                out.append(f'📅 Календарь: {unpaid_bill[0][1]} — платёж {money:,.0f} ₽ от '
                           f'{t["date"][8:10]}.{t["date"][5:7]} разобран по счетам из назначения: '.replace(',', ' ')
                           + ', '.join(f'счёт №{bill_of(r[3])} ({r[4][:5]} — {r[2]})' for r in unpaid_bill)
                           + paid_txt + ' — сошлось.')
                handled = True
        if handled:
            continue
        if bills and not any(bill_of(r[3]) in bills for r in free if similar(r[1], t)):
            # 16.12: в назначении счета, которых среди неоплаченных нет — если все они уже оплачены и сумма сходится,
            # это похоже на повторную оплату: не спрашиваем и помечаем разобранным.
            paid_b = [r for r in paid_rows if similar(r[1], t) and bill_of(r[3]) in bills]
            if paid_b and paid_b and money is not None:
                known_b = {bill_of(r[3]) for r in paid_b}
                total_b = sum(_money(r[2]) or 0 for r in paid_b)
                if not (set(bills) - known_b) and abs(total_b - money) < 1:
                    picks[t['id']] = {'done': True}
                    out.append(f'💰 Платёж {money:,.0f} ₽ от {t["date"][8:10]}.{t["date"][5:7]} — все счета из назначения '
                               f'уже оплачены ({", ".join("№" + b for b in sorted(known_b))}: '
                               f'{total_b:,.0f} ₽) — похоже на повторную оплату, проверьте.'.replace(',', ' '))
                    continue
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
            # подсказка админу: какие строки похожи на счета из назначения (не отмечаем сами — только помечаем)
            sug = {r[0] for r in rs if bill_of(r[3]) in bills} if bills else set()
            note = ''
            if bills:
                known = {bill_of(r[3]) for r in list(rs) + paid_rows if bill_of(r[3])}
                parts = []
                for r in rs:
                    if r[0] in sug:
                        parts.append(f'счёт №{bill_of(r[3])} → {r[4][:5]} · {r[2]}')
                if parts:
                    note = 'По назначению похоже на: ' + '; '.join(parts) + '.'
                miss = sorted(set(bills) - known)
                if miss:
                    note += (' ' if note else '') + 'Не нашёл счёт(а): ' + ', '.join('№' + b for b in miss) + '.'
            picks[t['id']] = {'sent': False, 'amount': t['amount'], 'date': t['date'][:10], 'name': t.get('name', ''),
                              'purpose': t.get('purpose', '')[:150], 'note': note,
                              'rows': [{'row': r[0], 'name': r[1], 'amount': r[2], 'trip': r[4][:10],
                                        'suggest': r[0] in sug} for r in rs]}
    bank_store.save('pay_pick', picks)
    return out
