"""Оплаты из выписки Точки → «Платёжный календарь» (Евгений 26.11: «ты оплаты из выписки тоже подтяни»).
Строка календаря без «Даты оплаты» + поступление с той же суммой (±1 ₽) и похожим плательщиком → дата в I.
Похожий: совпало слово названия (без ООО/ИП/кавычек) или ИНН плательщика записан у этого заказчика в боте."""
import re

from gs.customers import norm
from utils import bank_store


def _money(text):
    digits = re.sub(r'[^\d,.-]', '', str(text or '')).replace(',', '.')
    try:
        return float(digits)
    except ValueError:
        return None


def _words(name):
    return {w for w in norm(name).split() if len(w) > 2 and not w.isdigit()}


def _inn_of(name):
    names = bank_store.load('names')
    return names.get(str(name or '').lower(), '')


def similar(cal_name, tx):
    if tx.get('inn') and _inn_of(cal_name) == tx['inn']:
        return True
    return bool(_words(cal_name) & _words(tx.get('name')))


def match(rows, txs):
    """rows: [(строка, заказчик, сумма-текст)] без оплаты; txs: поступления. → [(строка, заказчик, tx)].
    Берём только однозначные пары: одна строка ↔ одно поступление."""
    out, used = [], set()
    for row, name, amount in rows:
        money = _money(amount)
        if money is None:
            continue
        cands = [t for t in txs if t['id'] not in used and abs(float(t['amount']) - money) < 1 and similar(name, t)]
        if len(cands) == 1:
            used.add(cands[0]['id'])
            out.append((row, name, cands[0]))
    return out


def row_bills(rows):
    """{строка календаря: номер счёта} — по «Счёт №N» в условии или по записи счёта этого заказа (строки без номера счёта,
    например №81, помечены только номером заказа в столбце L)."""
    from gs import pay_calendar
    from gs.gs import _book
    from gs.sheets import main as sheet_main
    z = sheet_main(_book()).col_values(26)
    last = {str(v).strip(): i + 1 for i, v in enumerate(z) if str(v).strip().isdigit()}
    by_main = {last[str(d.get('track_id'))]: str(d.get('bill_no')) for d in bank_store.load('docs').values()
               if d.get('bill_no') and str(d.get('track_id')) in last}
    out = {}
    for i, r in enumerate(rows, 1):
        if i < pay_calendar.FIRST:
            continue
        r = list(r) + [''] * 12
        m = re.match(r'\s*Сч[её]т\s*№\s*(\d+)', str(r[4]))
        if m:
            out[i] = m.group(1)
        elif str(r[11]).strip().isdigit() and int(r[11]) in by_main:
            out[i] = by_main[int(r[11])]
    return out


def by_bill_first(rows, txs, bills_of_row):
    """7.12: у заказчика два одинаковых по сумме счёта — платёж «по счёту № 81» достаётся строке №81, а не первой."""
    from utils.pay_split import bills_in
    wanted = set().union(*[bills_in(t.get('purpose')) for t in txs]) if txs else set()
    return sorted(rows, key=lambda r: bills_of_row.get(r[0]) not in wanted)


def _ddmm(date):
    d = str(date or '')[:10]
    return f'{d[8:10]}.{d[5:7]}.{d[:4]}' if len(d) == 10 and d[4] == '-' else d


def unsettled(all_rows, txs):
    """7.12: поступление, которое уже закрыло строку календаря (та же сумма и плательщик, «Дата оплаты» = дата поступления),
    не отдаём другой строке — иначе платёж «по счёту №81» отмечал бы ещё и №82 того же заказчика (Геотехнология)."""
    from gs import pay_calendar
    left = list(txs)
    for i, r in enumerate(all_rows, 1):
        if i < pay_calendar.FIRST:
            continue
        r = list(r) + [''] * 12
        money = _money(r[3])
        if money is None or not str(r[8]).strip():
            continue
        for t in left:
            if abs(float(t['amount']) - money) < 1 and _ddmm(t['date']) == str(r[8]).strip() and similar(r[2], t):
                left.remove(t)
                break
    return left


def run(txs, matched=None):
    """Синхронно (в потоке): отметить оплаты в календаре → тексты для админов. matched — сюда id разобранных поступлений."""
    from gs import pay_calendar
    done, ids = [], set()
    rows_ = pay_calendar.unpaid_rows()
    try:
        all_rows = pay_calendar._ws().get_all_values()
        txs = unsettled(all_rows, txs)
        rows_ = by_bill_first(rows_, txs, row_bills(all_rows))
    except Exception:
        import logging
        logging.exception('Оплаты: номера счетов строк календаря')
    for row, name, t in match(rows_, txs):
        pay_calendar.put(row, 'paid', t['date'][:10])
        ids.add(t['id'])
        done.append(f'📅 Календарь: {name} — оплата {float(t["amount"]):,.0f} ₽ от {t["date"][8:10]}.{t["date"][5:7]} '
                    f'(строка {row})'.replace(',', ' '))
    try:  # 2.12: один платёж за несколько рейсов
        from utils import pay_split
        done += pay_split.run(txs, ids)
        ids |= {k for k, p in bank_store.load('pay_pick').items() if p.get('done') or p.get('sent') is not None}
    except Exception:
        import logging
        logging.exception('Платёжный календарь: один платёж за несколько рейсов')
    if matched is not None:
        matched |= ids
    return done
