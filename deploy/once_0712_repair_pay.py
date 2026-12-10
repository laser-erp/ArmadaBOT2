"""Разово 7.12 (Евгений: «почему бот говорит, что Мирончук что-то сегодня оплатил»): сегодня платёж «Геотехнологии»
8 400 ₽ «по счёту № 81» бот учёл неверно — закрыл ещё и счёт №82 (та же сумма) и записал дату оплаты по СТАРЫМ номерам строк
календаря: в строку Мирончука №83 (вместо №82) и в строку «Ракеты» (вместо №81). Откат того, что бот записал сам:
1) календарь: у Мирончука «Счёт №83» убрать дату оплаты 07.12.2026; у «Ракеты» вернуть 02.12.2026 (зачёт аренды);
2) записи счетов: №83 и №82 — снова «ждём оплату»; 3) cal_row всех счетов — по номеру счёта/заказа."""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
from gs import pay_calendar as pc  # noqa: E402
from gs.gs import _book  # noqa: E402
from gs.sheets import main as sheet_main  # noqa: E402
from utils import bank_store, sent_sync  # noqa: E402

TODAY = '07.12.2026'
ws = pc._ws()
rows = ws.get_all_values()
for i, r in enumerate(rows, 1):
    if i < pc.FIRST:
        continue
    r = list(r) + [''] * 12
    if re.match(r'\s*Сч[её]т\s*№\s*83\b', str(r[4])) and 'мирончук' in str(r[2]).lower() and str(r[8]).strip() == TODAY:
        ws.update(f'I{i}', [['']], value_input_option='USER_ENTERED')
        print(f'Календарь строка {i}: Мирончук №83 — дата оплаты {TODAY} убрана')
    elif 'ракета' in str(r[2]).lower() and str(r[8]).strip() == TODAY:
        ws.update(f'I{i}', [['02.12.2026']], value_input_option='USER_ENTERED')
        print(f'Календарь строка {i}: «Ракета» — дата оплаты возвращена на 02.12.2026')
docs = bank_store.load('docs')
for key, d in docs.items():
    if str(d.get('bill_no')) == '83' and d.get('paid_by') == 'календарь' and d.get('paid') == '2026-12-07':
        bank_store.save_doc(key, status='waiting', paid=None, paid_by=None)
        print('Запись счёта №83: снова «ждём оплату»')
    if str(d.get('bill_no')) == '82' and d.get('paid_how') == 'по выписке' and d.get('paid_at') == '2026-12-07':
        bank_store.save_doc(key, status='waiting', paid_at=None, paid_how=None)
        print('Запись счёта №82: снова «ждём оплату» (платёж был по счёту №81)')
rows = ws.get_all_values()
idx = sent_sync.index(rows, sheet_main(_book()).col_values(26))
for key, d in bank_store.load('docs').items():
    row = sent_sync.row_of(d, *idx)
    if row and row != d.get('cal_row'):
        bank_store.save_doc(key, cal_row=row)
        print(f'Счёт №{d.get("bill_no")}: строка календаря {d.get("cal_row")} → {row}')
import subprocess  # noqa: E402
subprocess.run([sys.executable, 'deploy/say.py',
                '🔧 Исправил ошибочные отметки оплаты 07.12: Мирончук №83 снова «ждём оплату», у «Ракеты» дата оплаты 02.12 на месте. '
                'Оплата сегодня была одна — «Геотехнология» №81 (8 400 ₽), она отмечена верно.'], timeout=60)
