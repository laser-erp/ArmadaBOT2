"""Разово 8.12: баланс Почты — ячейка O5 «Платёжного календаря» = пополнения из выписки (статья «Баланс Почты (пополнение)»)
− столбец Q «С баланса Почты, ₽» (только письма, оплаченные с онлайн-баланса; марки баланс не уменьшают, Евгений 8.12).
1) платёж «Оплата по счету LK-… (Аванс…)» — статья пополнения (записи и ячейка на листе «Расчётный счёт»);
2) стоимость уже оформленных ботом писем — в N «Почта, ₽» (где пусто), по ответу «Почта Бизнес»; оплаченных онлайн — и в Q."""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
from utils import bank_store  # noqa: E402

NEW = 'Баланс Почты (пополнение)'
spend = bank_store.load('spend')
top = [r for r in spend.values() if r.get('cat') in ('Почта', NEW) and re.search(r'(?i)оплата по счету lk-\d+|аванс за оказание услуг', r.get('purpose') or '')]
for r in top:
    r['cat'] = NEW
if top:
    bank_store.save('spend', spend)
    try:
        from gs import spend_sheet
        for r in top:
            if r.get('row'):
                spend_sheet.set_cat(r['row'], NEW, r.get('car', ''))
    except Exception as e:
        print('Лист «Расчётный счёт» не обновлён:', e)
print('Пополнений баланса Почты:', [(r.get('date'), r.get('amount')) for r in top])

from gs import pay_calendar  # noqa: E402
from utils import pochta_otpravka as po  # noqa: E402
rows = pay_calendar._ws().get_all_values()
by = {}
for i in range(pay_calendar.FIRST - 1, len(rows)):
    r = list(rows[i]) + [''] * 17
    track = re.sub(r'\D', '', r[12])
    if len(track) == 14 and (not str(r[13]).strip() or not str(r[16]).strip()):
        by.setdefault(track, []).append((i + 1, bool(str(r[13]).strip()), bool(str(r[16]).strip())))
done = []
for track, rs in by.items():
    try:
        ship = next((x for x in po._call('GET', '/1.0/shipment/search', params={'query': track}).json() or []
                     if str(x.get('barcode')) == track), None)
    except Exception as e:
        print('Трек', track, 'не прочитан:', str(e)[:100])
        continue
    cost = round(((ship or {}).get('ground-rate-with-vat') or 0) / 100, 2)
    online = (ship or {}).get('payment-method') in ('ONLINE_PAYMENT_MARK', 'CASHLESS')
    if cost <= 0:
        continue
    each = round(cost / len(rs), 2)
    for row, has_n, has_q in rs:
        if not has_n:
            pay_calendar.put(row, 'post', each)
        if online and not has_q:
            pay_calendar.put(row, 'post_online', each)
    done.append((track, cost, 'онлайн' if online else 'марки', [x[0] for x in rs]))
print('Стоимость писем записана в календарь:', done)
