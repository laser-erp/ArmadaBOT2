"""Лист «Фонды»: остатки и движение по счетам «Точки» (этап A, 10.12).
Бот создаёт лист сам и запоминает gid (gs/sheets.py). Данные — utils/ledger (только чтение банка).
"""
import datetime

from gs import sheets
from utils import ledger

TITLE = 'Фонды'
HEAD = ['Раздел', 'Дата', 'Фонд', 'Вид', 'Приход, ₽', 'Расход, ₽', 'Контрагент', 'Назначение']
MOVE_DAYS = 14   # подробные движения — за последние дни, чтобы лист не пух


def _ws(book):
    try:
        return sheets.ws(book, TITLE)
    except Exception:  # листа нет — создать и запомнить gid
        w = book.add_worksheet(title=TITLE, rows=200, cols=len(HEAD))
        sheets.created(TITLE, w)
        return w


def _money(v, dec=0):
    s = f'{float(v or 0):,.{dec}f}'
    return s.replace(',', ' ').replace('.', ',')


def matrix(start=None, end=None):
    """Строки листа: остатки → свод за период → движения за MOVE_DAYS."""
    end = end or datetime.date.today().isoformat()
    start = start or datetime.date.today().replace(day=1).isoformat()
    rows = ledger.flows(start, end)
    per = ledger.summary(rows)
    out = [HEAD,
           ['ОСТАТКИ', end, '', '', '', '', '', ''],
           ['Обновлено', datetime.datetime.now().strftime('%d.%m.%Y %H:%M'), '', '', '', '', '', '']]
    for fund, bal in ledger.balances():
        out.append(['Остаток', '', fund, '', '' if bal is None else round(bal, 2), '', '', ''])
    out.append(['', '', '', '', '', '', '', ''])
    out.append(['СВОД ЗА ПЕРИОД', start, end, '', '', '', '', ''])
    for fund, p in per.items():
        # 10.12: без ведущего «+» — Google принимал такую строку за формулу (#ERROR!)
        other = p.get('self_in', 0) + p.get('cash_in', 0)  # 16.12: свои переводы/наличные — не доход
        note = (f'пополнено {_money(p["topup"])}, израсходовано {_money(p["spent"])}, '
                f'возврат {_money(p["returned"])}') if fund != 'Основной' else (
            f'поступления {_money(p["in"])}'
            + (f', свои/наличные {_money(other)}' if other else '')
            + f', списания {_money(p["out"])}, в фонды {_money(p["to_funds"])}')
        out.append(['Свод', start, fund, '', round(p['topup'] + p['in'] + other, 2),
                    round(p['spent'] + p['out'] + p['to_funds'], 2), '', note])
    out.append(['', '', '', '', '', '', '', ''])
    out.append(['ДВИЖЕНИЕ (последние %d дней)' % MOVE_DAYS, '', '', '', '', '', '', ''])
    since = (datetime.date.fromisoformat(end) - datetime.timedelta(days=MOVE_DAYS)).isoformat()
    for r in rows:
        if r['date'] < since:
            continue
        income = r['amount'] if r['kind'] in (ledger.TOPUP, ledger.INCOME, ledger.SELF_IN, ledger.CASH_IN) else ''
        spend = r['amount'] if r['kind'] in (ledger.SPEND, ledger.RETURN, ledger.PAYMENT,
                                             ledger.TRANSFER_SELF, ledger.TRANSFER_IN) else ''
        out.append(['Движение', r['date'], r['fund'], r['kind'],
                    '' if income == '' else round(income, 2), '' if spend == '' else round(spend, 2),
                    r['party'], r['purpose']])
    return out


def refresh(book=None):
    """Переписать лист «Фонды». → число строк."""
    if book is None:
        from gs.gs import _book
        book = _book()
    w = _ws(book)
    data = matrix()
    w.clear()
    w.update('A1', data, value_input_option='USER_ENTERED')
    return len(data)
