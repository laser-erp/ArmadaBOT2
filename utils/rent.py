"""Аренда машины у Стукаловой А.Н. (Евгений 2.12: «аренда с начала года не платилась» → «ок на всё»).
Договор аренды ТС без экипажа от 01.01.2026 (М277НО198): 5 000 ₽ в месяц, до 5-го числа следующего месяца.
Начислено — с января по прошлый месяц; оплачено — платежи Стукаловой в листе «Расчётный счёт» + зачёты (оплата
заказчика ей на карту, bank_store 'rent_offsets'). Долг = начислено − оплачено."""
import datetime
import re

from utils import bank_store

LANDLORD, CAR, MONTHLY, START = 'Стукалова Анна Николаевна', 'М277НО198', 5000, (2026, 1)
WHO = re.compile(r'(?i)стукалов')
MONTHS = ['январь', 'февраль', 'март', 'апрель', 'май', 'июнь', 'июль', 'август', 'сентябрь', 'октябрь', 'ноябрь',
          'декабрь']


def months_due(today=None):
    """Месяцы, за которые аренда уже должна быть начислена (по прошлый месяц включительно)."""
    today = today or datetime.date.today()
    y, m, out = START[0], START[1], []
    while (y, m) < (today.year, today.month):
        out.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def _num(x):
    try:
        return float(str(x).replace('\xa0', '').replace(' ', '').replace('₽', '').replace(',', '.') or 0)
    except ValueError:
        return 0.0


def paid_bank(rows):
    """rows — лист «Расчётный счёт» без шапки: [Дата, Получатель, ИНН, Сумма, Назначение, …]."""
    return sum(_num(r[3]) for r in rows if len(r) > 4 and (WHO.search(r[1]) or WHO.search(r[4])))


def offsets():
    return bank_store.load('rent_offsets') or []


def add_offset(date, amount, what):
    """Зачёт: заказчик заплатил Стукаловой за рейс ООО — это оплата аренды."""
    got = offsets()
    got.append({'date': date, 'sum': amount, 'what': what})
    bank_store.save('rent_offsets', got)


def state(bank_rows, today=None):
    due = months_due(today)
    accrued = MONTHLY * len(due)
    paid = paid_bank(bank_rows) + sum(o['sum'] for o in offsets())
    return {'months': len(due), 'accrued': accrued, 'paid': paid, 'debt': accrued - paid,
            'last': due[-1] if due else None}


def bank_rows():
    from gs.gs import _book
    from gs.sheets import ws
    return ws(_book(), 'Расчётный счёт').get_all_values()[1:]
