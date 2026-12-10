"""Разово 8.12 (Евгений: «аренда, стоянка у нас объединена; есть ещё аренда помещения; стоянку пока не платим, но статья
должна быть»): статья «Аренда, стоянка» → «Аренда машины» (Стукалова), «Аренда помещения» (Город-Стройинвест, офис) и
«Стоянка». Записи списаний (bank_store 'spend'), выученные правила получателей и ячейки статьи на листе «Расчётный счёт»."""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
from utils import bank_store  # noqa: E402

OLD = 'Аренда, стоянка'


def new_cat(text):
    t = str(text or '').lower()
    if re.search(r'стукалов|аренд\w*\s+(?:авто|машин|транспорт)', t):
        return 'Аренда машины'
    if re.search(r'стоянк|парковк', t):
        return 'Стоянка'
    return 'Аренда помещения'  # Город-Стройинвест (ГСИ) и прочая аренда — офис


spend = bank_store.load('spend')
changed = []
for rec in spend.values():
    if rec.get('cat') == OLD:
        rec['cat'] = new_cat(f'{rec.get("name", "")} {rec.get("purpose", "")}')
        changed.append(rec)
if changed:
    bank_store.save('spend', spend)
    try:
        from gs import spend_sheet
        for rec in changed:
            if rec.get('row'):
                spend_sheet.set_cat(rec['row'], rec['cat'], rec.get('car', ''))
    except Exception as e:
        print('Лист «Расчётный счёт» не обновлён:', e)
print('Списаний переразнесено:', [(r.get('date'), r.get('amount'), r['cat']) for r in changed])
rules = bank_store.load('spend_rules')
n = 0
for k, r in rules.items():
    if r.get('cat') == OLD:
        r['cat'] = new_cat(r.get('name'))
        n += 1
if n:
    bank_store.save('spend_rules', rules)
print('Правил получателей обновлено:', n)
