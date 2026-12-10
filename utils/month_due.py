"""📅 До 5-го (Евгений 2.12: «ок на всё»): аренда Стукаловой за прошлый месяц и наличные за прошлый месяц — в личный
кабинет АУСН (доход не через банк и не через кассу вносится до 5-го числа). Сообщение админам 1-го и 4-го."""
import datetime
import re

from utils import rent


def _amount(x):
    try:
        return float(str(x).replace('\xa0', '').replace(' ', '').replace('₽', '').replace(',', '.') or 0)
    except ValueError:
        return 0.0


def cash_month(rows, y, m):
    """rows — «Основная таблица 2023» (все значения). Наличные (Q) по рейсам месяца: строки с датой и машиной,
    без «Итог…» и тестовых. → (сумма, [(дата, заказчик, сумма)])."""
    out = []
    for r in rows:
        r = list(r) + [''] * 17
        d = re.match(r'^(\d{2})\.(\d{2})\.(\d{4})$', r[2].strip())
        if not d or (int(d.group(3)), int(d.group(2))) != (y, m) or not r[3].strip() or 'тест' in r[5].lower():
            continue
        v = _amount(r[16])
        if v:
            out.append((r[2].strip(), r[5].strip(), v))
    return sum(v for *_, v in out), out


GEN = ['января', 'февраля', 'марта', 'апреля', 'мая', 'июня', 'июля', 'августа', 'сентября', 'октября', 'ноября',
       'декабря']


def rub(x):
    return f'{int(round(x)):,}'.replace(',', ' ') + ' ₽'


def text(main_rows, bank_rows, today=None):
    today = today or datetime.date.today()
    prev = (today.replace(day=1) - datetime.timedelta(days=1))
    total, items = cash_month(main_rows, prev.year, prev.month)
    st = rent.state(bank_rows, today)
    mon = rent.MONTHS[prev.month - 1]
    lines = [f'📅 До 5 {GEN[today.month - 1]}:']
    if st['debt'] > 0:
        lines.append(f'🏠 Аренда {rent.CAR} ({rent.LANDLORD}) за {mon} — {rub(rent.MONTHLY)}; '
                     f'всего долг по аренде {rub(st["debt"])} (начислено {rub(st["accrued"])}, оплачено {rub(st["paid"])}).')
    else:
        lines.append(f'🏠 Аренда за {mon} оплачена.')
    if total:
        lines.append(f'💵 Наличные за {mon} — {rub(total)}: внесите в личный кабинет АУСН (доход не через банк).')
        lines += [f'   • {d} {c} — {rub(v)}' for d, c, v in items]
    else:
        lines.append(f'💵 Наличных за {mon} нет — в личный кабинет АУСН вносить нечего.')
    return '\n'.join(lines)


def build(today=None):
    from gs.gs import _book
    from gs.sheets import main
    return text(main(_book()).get_all_values(), rent.bank_rows(), today)
