"""12.12: сверка календаря и «Основной» — ссылки, заказы без календаря, дубли, зависшие письма.
Запуск: python tests/test_calendar_check.py"""
import datetime
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import calendar_check as cc  # noqa: E402

# «Основная»: три заказа
main = [[''] * 30 for _ in range(6)]
def order(line, day, cust, total):
    r = [''] * 30
    r[2], r[3], r[5], r[14] = day, 'М277НО198', cust, str(total)
    main[line - 1] = r
order(2, '01.12.2026', 'ООО «Ракета»', '7 500,00')
order(3, '02.12.2026', 'ООО «ГЕОТЕХ»', '8 400,00')
order(4, '11.12.2026', 'ИП Мирончук', '10 000,00')
orders = cc.orders(main)
assert [o['line'] for o in orders] == [2, 3, 4], orders
assert orders[0]['sum'] == 7500 and orders[2]['sum'] == 10000

def cal(line, day, cust, total, link='', track='', sent='', status=''):
    r = [''] * 26
    r[1], r[2], r[3], r[5], r[9], r[11], r[12] = day, cust, str(total), sent, status, str(link), track
    return r

# 1. ссылки: одна верная, одна на чужую дату, одна пустая
rows = [cal(8, '01.12.2026', 'ООО «Ракета»', '7 500 ₽', 2),
        cal(9, '02.12.2026', 'ООО «ГЕОТЕХ»', '8 400 ₽', 4),   # ссылка на Мирончука — ошибка
        cal(10, '11.12.2026', 'ИП Мирончук', '10 000 ₽')]        # ссылки нет
issues = cc.link_issues(rows, orders, first=1)
assert len(issues) == 2, issues
assert 'дата календаря 02.12.2026' in issues[0][1]
assert 'нет ссылки' in issues[1][1]

# 2. заказ без календаря за последние дни
today = datetime.date(2026, 12, 12)
missed = cc.unlinked_orders(rows, orders, days=14, today=today)
assert [o['line'] for o in missed] == [3], missed   # заказ 02.12 (10 дней) ни к чему не привязан

# 3. дубли: тот же трек, дата и сумма
dup_rows = [cal(8, '02.12.2026', 'X', '8 400 ₽', 3, '80204028171025'),
            cal(9, '02.12.2026', 'X', '8 400 ₽', 3, '80204028171025')]
assert cc.duplicates(dup_rows, first=1) == [(1, 2, '80204028171025')], cc.duplicates(dup_rows, first=1)

# 4. зависшие письма: в пути 9 дней — предупредить, 2 дня — нет
stale_rows = [cal(8, '03.12.2026', 'X', '1 000 ₽', 2, '111', sent='03.12.2026', status='В пути'),
              cal(9, '10.12.2026', 'X', '2 000 ₽', 3, '222', sent='10.12.2026', status='В пути')]
got = cc.stale_letters(stale_rows, {}, days=5, today=today, first=1)
assert len(got) == 1 and got[0][0] == 1 and got[0][3] == 9, got

print('ok: сверка календаря ловит ссылки, пропуски, дубли и зависшие письма')
