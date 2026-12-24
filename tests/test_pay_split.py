"""2.12: один платёж за несколько рейсов — по номерам счетов в назначении, по сумме (один вариант),
иначе — вопрос админу. Без сети. Запуск: python tests/test_pay_split.py"""
import os
import sys
import tempfile
import types
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_store, pay_split  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
ROWS = [[''] * 10 for _ in range(7)] + [
    ['1', '24.11.2026', 'ООО «АТП-15 Логистика»', '6 000 ₽', 'По оригиналам', '', '', '', ''],
    ['2', '25.11.2026', 'ООО АТП-15 ЛОГИСТИКА', '7 000 ₽', 'Счёт №78; 1–2 б.д.', '', '', '', ''],
    ['1', '30.11.2026', 'ИП Мирончук', '9 000 ₽', 'Счёт №79', '', '', '', ''],
    ['1', '01.12.2026', 'ИП Мирончук Константин Олегович', '10 000 ₽', 'Счёт №80', '', '', '', ''],
    ['1', '02.12.2026', 'ИП Мирончук', '10 000 ₽', 'Счёт №81', '', '', '', '']]
PAID = []
from gs import pay_calendar as pc  # noqa: E402
pc._ws = lambda: types.SimpleNamespace(get_all_values=lambda: ROWS)
pc.put = lambda row, what, val: PAID.append((row, val))
T = lambda i, amt, name, purpose='': {'id': i, 'amount': amt, 'date': '2026-12-03T10:00', 'name': name, 'inn': '', 'purpose': purpose}  # noqa: E731
out = pay_split.run([T('a', '13000.00', 'ООО "АТП-15 ЛОГИСТИКА"')], set())
assert sorted(PAID) == [(8, '2026-12-03'), (9, '2026-12-03')] and 'одним платежом' in out[0], (PAID, out)
PAID.clear()
out = pay_split.run([T('b', '19000.00', 'ИП Мирончук Константин Олегович', 'Оплата по сч. №79, 80')], set())
assert sorted(PAID) == [(10, '2026-12-03'), (11, '2026-12-03')], PAID  # по номерам счетов, хотя 9+10 и 10+... есть варианты
PAID.clear()
out = pay_split.run([T('c', '19000.00', 'ИП Мирончук', 'Оплата за перевозки')], set())
assert PAID == [] and out == [] and not bank_store.load('pay_pick')['c']['sent'], bank_store.load('pay_pick')  # 2 варианта
assert pay_split.run([T('c', '19000.00', 'ИП Мирончук')], set()) == []  # второй раз не спрашиваем

# 16.12: Мирончук 31 000 ₽ — в назначении счета №80 (10 000), №84 (12 000) и №83 (9 000, уже оплачен 10.12)
ROWS.extend([
    ['1', '03.12.2026', 'ИП Мирончук Константин Олегович', '9 000 ₽', 'Счёт №83', '03.12.2026', '', '', '10.12.2026', 'Оплачено'],
    ['1', '04.12.2026', 'ИП Мирончук Константин Олегович', '12 000 ₽', 'Счёт №84', '03.12.2026', '', '', '', ''],
    ['1', '07.12.2026', 'ИП Мирончук Константин Олегович', '9 800 ₽', 'Счёт №85', '07.12.2026', '', '', '', ''],
    ['1', '08.12.2026', 'ИП Мирончук Константин Олегович', '7 200 ₽', 'Счёт №86', '08.12.2026', '', '', '', ''],
    ['1', '11.12.2026', 'ИП Мирончук Константин Олегович', '10 000 ₽', 'Счёт №88', '12.12.2026', '', '', '', ''],
    ['1', '14.12.2026', 'ИП Мирончук Константин Олегович', '10 000 ₽', 'Счёт №89', '16.12.2026', '', '', '', ''],
])
MIR_PURPOSE = 'Оплата транспортных услуг по СПб, счет №80 от 30.11.26, №84 от 05.12.26, №83 от 03.12.26 без НДС'
PAID.clear(); bank_store.save('pay_pick', {})
out = pay_split.run([T('m', '31000.00', 'Индивидуальный предприниматель Мирончук Константин Олегович', MIR_PURPOSE)], set())
assert sorted(PAID) == [(11, '2026-12-03'), (14, '2026-12-03')], PAID  # №80 (01.12, 10 000) + №84 (04.12, 12 000)
assert out and '№83' in out[0] and '31 000' in out[0] and 'сошлось' in out[0], out
assert (bank_store.load('pay_pick') or {}).get('m', {}).get('done') is True
# сумма с назначением не сходится (25 000 вместо 31 000) — сами не отмечаем, а подсказываем (💡) и спрашиваем
PAID.clear(); bank_store.save('pay_pick', {})
out = pay_split.run([T('n', '25000.00', 'ИП Мирончук Константин Олегович', MIR_PURPOSE)], set())
assert PAID == [] and out == [], (PAID, out)
p = bank_store.load('pay_pick')['n']
assert p['sent'] is False and 'По назначению похоже' in p['note'] and any(r.get('suggest') for r in p['rows']), p
assert not any(r.get('suggest') for r in p['rows'] if r['row'] in (15, 16, 17, 18)), p['rows']

# 16.12: номера счетов — только от «счёт/сч.»; «договор №12» / «заявка №45» — не счета; «Счет» без ё тоже понимаем
from utils.pay_split import bills_in, bill_of
assert bills_in('Оплата по договору № 12 от 01.12.2026') == set(), bills_in('Оплата по договору № 12 от 01.12.2026')
assert bills_in('Оплата по заявке № 45') == set()
assert bills_in('Оплата по счёту №81 (договор №15)') == {'81'}, bills_in('Оплата по счёту №81 (договор №15)')
assert bills_in('Оплата по счёту №80 от 30.11.26, №84 от 05.12.26, №83 от 03.12.26 без НДС') == {'80', '84', '83'}
assert bills_in('Оплата по сч. №79, 80') == {'79', '80'}
assert bills_in('Оплата по счетам 79 и 80') == {'79', '80'}
assert bill_of('Счет №81; 1 б.д.') == '81' and bill_of('Счёт №81') == '81' and bill_of('Заявка №5') == ''

# повторная оплата: все счета из назначения уже оплачены, сумма сходится → не спрашиваем, помечаем разобранным
PAID.clear(); bank_store.save('pay_pick', {})
for _rn in (11, 14, 13):
    ROWS[_rn - 1][8] = '2026-12-16'
out = pay_split.run([T('r', '31000.00', 'ИП Мирончук Константин Олегович', MIR_PURPOSE)], set())
assert PAID == [] and out and 'повторную оплату' in out[0], (PAID, out)
assert (bank_store.load('pay_pick') or {}).get('r', {}).get('done') is True
ROWS[12][8] = '10.12.2026'  # вернуть №83 (строка 13) как было
print('OK')

# 24.12: Мирончук 37 000 ₽ — «счет №85 от 07.12.26, 86 от 08.12.26, 88 от 11.12.26, 89 от 15.12.26»
assert pay_split.bills_in('Оплата транспортных услуг по СПб, счет №85 от 07.12.26, 86 от 08.12.26, '
                          '88 от 11.12.26, 89 от 15.12.26 без НДС') == {'85', '86', '88', '89'}, \
    pay_split.bills_in('Оплата транспортных услуг по СПб, счет №85 от 07.12.26, 86 от 08.12.26, 88 от 11.12.26, 89 от 15.12.26 без НДС')
print('ok: pay_split')
