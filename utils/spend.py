"""Списания по р/с → учёт (Евгений 30.11). Синхронно, в потоке: новые списания → статья (utils/spend_rules) →
лист «Расчётный счёт»; запчасти/ремонт с известной машиной → и в «Расходы <номер>». Что не понял — помечаем
«нужно спросить» (handlers/admin/bank_spend.py спросит кнопками). Записи — bank_store 'spend' {код: запись}."""
import datetime
import logging
import re

from utils import bank_store, spend_rules
from utils.tochka import DEPOSIT


def process(txs):
    """→ сколько новых списаний записали."""
    from gs import spend_sheet
    seen = bank_store.load('spend')
    new = [t for t in txs if t['id'] not in seen]
    if not new:
        return 0
    n = max([int(r.get('n', 0)) for r in seen.values()] + [0])
    rows = []
    for t in sorted(new, key=lambda x: x['date'] or ''):
        n += 1
        cat, car = spend_rules.guess(t)
        if cat == 'Подотчёт' and re.search(DEPOSIT, t.get('purpose') or ''):  # 8.12 (Евгений): внесено в банкомате — возврат подотчёта
            t = {**t, 'amount': -abs(float(t['amount']))}                       # → минус в статье «Подотчёт»: «выдано» уменьшается
        rec = {**t, 'n': n, 'cat': cat or '', 'car': car,
               'ask': not cat or (cat in spend_rules.CAR_CATS and not car), 'asked': False}
        rows.append(rec)
    nums = spend_sheet.add_many(rows)
    for rec, row in zip(rows, nums):
        rec['row'] = row
        if rec['cat'] in spend_rules.CAR_CATS and rec['car']:
            to_car(rec)
        seen[rec['id']] = rec
    bank_store.save('spend', seen)
    return len(rows)


def to_car(rec):
    """Запчасти/ремонт → «Расходы <номер>» тем же видом, что ведётся в листе."""
    try:
        from gs import expenses, spend_sheet
        spend_sheet.car_sheet(rec['car'])
        day = datetime.date.fromisoformat(str(rec['date'])[:10]) if rec.get('date') else None
        expenses.add_expense(rec['car'], (rec.get('purpose') or rec['cat'])[:120], float(rec['amount']),
                             rec.get('name', ''), today=day)
    except Exception:
        logging.exception('Расход по р/с: не записали в лист машины %s', rec.get('car'))


def answer(n, cat=None, car=None):
    """Ответ админа по списанию №n → запись, лист, правило на будущее. → запись."""
    from gs import spend_sheet
    seen = bank_store.load('spend')
    key, rec = next(((k, r) for k, r in seen.items() if int(r.get('n', 0)) == int(n)), (None, None))
    if not rec:
        return None
    if cat:
        rec['cat'] = cat
    if car is not None:
        rec['car'] = car
    rec['ask'] = rec['cat'] in spend_rules.CAR_CATS and not rec['car']
    rec['by_admin'] = True
    spend_sheet.set_cat(rec['row'], rec['cat'], rec['car'])
    if not rec['ask']:
        spend_rules.remember(rec, rec['cat'])  # машину не запоминаем: у одного поставщика — запчасти на разные машины
        if rec['cat'] in spend_rules.CAR_CATS:
            to_car(rec)
    seen[key] = rec
    bank_store.save('spend', seen)
    return rec


def reclassify():
    """После правки правил: пересчитать статьи у записей, на которые админ не отвечал (ответы — не трогаем)."""
    from gs import spend_sheet
    seen = bank_store.load('spend')
    fixed = 0
    for key, r in seen.items():
        if r.get('by_admin'):
            continue
        cat, car = spend_rules.guess(r)
        if (cat or '') != (r.get('cat') or ''):
            r.update(cat=cat or '', ask=not cat or (cat in spend_rules.CAR_CATS and not r.get('car')), asked=False)
            spend_sheet.set_cat(r['row'], r['cat'] or '?', r.get('car', ''))
            fixed += 1
    bank_store.save('spend', seen)
    return fixed


def yesterday_text(today=None):
    """Строка для сводки 10:00: «Вчера списано: 12 300 ₽ (топливо 5 000, запчасти 7 300)»."""
    day = ((today or datetime.date.today()) - datetime.timedelta(days=1)).isoformat()
    sums = {}
    for r in bank_store.load('spend').values():
        if str(r.get('date', ''))[:10] == day and r.get('cat') not in spend_rules.NOT_SPEND:
            sums[r.get('cat') or 'не разобрано'] = sums.get(r.get('cat') or 'не разобрано', 0) + float(r['amount'])
    if not sums:
        return ''
    rub = lambda x: f'{x:,.0f}'.replace(',', ' ')  # noqa: E731
    return f'💸 Вчера списано: {rub(sum(sums.values()))} ₽ (' + ', '.join(f'{k.lower()} {rub(v)}' for k, v in sums.items()) + ')'
