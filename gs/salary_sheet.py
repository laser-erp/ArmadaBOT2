"""З/П водителей за период — по «Основной таблице 2023» (sheet1), только чтение.

Евгений 24.11: напоминание показало 0 — заказы 06.11 и 11.11 внесены в таблицу вручную, в базе их нет.
Столбцы: C — дата (дд.мм.гггг), E — водитель, F — заказчик, I — З/П. «Тестовый заказ» пропускаем.
"""
import datetime

from gs.cost_report import num, _cell
from gs.gs import _book
from gs.sheets import main as sheet_main, ws as sheet_ws, created as sheet_created  # 30.11: листы по gid


def _date(s):
    try:
        return datetime.datetime.strptime((s or '').strip(), '%d.%m.%Y').date()
    except ValueError:
        return None


def sums(rows, start, end):
    """{водитель: {'total': ₽, 'paid': заказов с З/П, 'no_pay': заказов без ставки}} за start..end."""
    out = {}
    for r in rows:
        d = _date(_cell(r, 2))
        name = _cell(r, 4).strip()
        if not d or not name or not (start <= d <= end):
            continue
        if any('тестовый заказ' in str(c).lower() for c in r):
            continue
        s = out.setdefault(name, dict(total=0, paid=0, no_pay=0))
        pay = num(_cell(r, 8))
        if pay:
            s['total'] += pay
            s['paid'] += 1
        else:
            s['no_pay'] += 1
    return out


def salary_by_driver(start, end):
    return sums(sheet_main(_book()).get_all_values(), start, end)
