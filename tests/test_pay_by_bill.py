"""7.12: два одинаковых счёта у заказчика — платёж «по счёту № 82» достаётся счёту №82, а не первому. Без сети.
Запуск: python tests/test_pay_by_bill.py"""
import os
import sys
import tempfile
import types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='', TOCHKA_JWT='x')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_store, pay_match  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
import gs.pay_calendar as pc  # noqa: E402
import gs.sheets as sheets  # noqa: E402
import gs.gs as gsmod  # noqa: E402

pc.FIRST = 8
ROWS = [[]] * 7 + [
    ['1', '02.12.2026', 'ООО «ГЕОТЕХНОЛОГИЯ СПБ»', '8 400 ₽', 'Условия оплаты', '03.12.2026', '', '', '', '', '', '817'],   # №81, строка 8
    ['', '02.12.2026', 'ООО «ГЕОТЕХНОЛОГИЯ СПБ»', '8 400 ₽', 'Счёт №82; Условия', '', '', '', '', '', '', '']]            # №82, строка 9
Z = [''] * 820
Z[816] = '16'
sheets.main = lambda book: types.SimpleNamespace(col_values=lambda n: Z)
gsmod._book = lambda: None
bank_store.save('docs', {'t16': {'bill_no': '81', 'track_id': '16'}, 'zv18': {'bill_no': '82', 'track_id': 18}})
rb = pay_match.row_bills(ROWS)
assert rb == {8: '81', 9: '82'}, rb
rows = [(8, 'ООО «ГЕОТЕХНОЛОГИЯ СПБ»', '8 400 ₽'), (9, 'ООО «ГЕОТЕХНОЛОГИЯ СПБ»', '8 400 ₽')]
tx82 = {'id': 'a', 'amount': 8400.0, 'inn': '7807039055', 'name': 'ООО "ГЕОТЕХНОЛОГИЯ СПБ"', 'purpose': 'Оплата по счету № 82 от 02.12.2026', 'date': '2026-12-07'}
tx81 = dict(tx82, purpose='Оплата по счету № 81 от 01.12.2026')
assert pay_match.match(rows, [tx82])[0][0] == 8  # без учёта счёта — первая строка (старое поведение)
first = pay_match.by_bill_first(rows, [tx82], rb)
assert pay_match.match(first, [tx82])[0][0] == 9, first  # с учётом — №82
first = pay_match.by_bill_first(rows, [tx81], rb)
assert pay_match.match(first, [tx81])[0][0] == 8
# уже закрытая строка №81 (I = дата платежа) «съедает» поступление — №82 остаётся неоплаченным
paid81 = [list(r) for r in ROWS]
paid81[7][8] = '07.12.2026'
assert pay_match.unsettled(paid81, [tx81]) == [] and pay_match.unsettled(ROWS, [tx81]) == [tx81]
assert pay_match.unsettled(paid81, [tx81, dict(tx81, id='b')]) == [dict(tx81, id='b')]  # второй платёж — ещё не учтён
# bank_jobs.check: тот же приём для записей счетов
from utils.pay_split import bills_in  # noqa: E402
docs = {'t16': {'bill_no': '81'}, 'zv18': {'bill_no': '82'}}
same = list(docs)
same.sort(key=lambda k: str(docs[k].get('bill_no')) not in bills_in(tx82['purpose']))
assert same == ['zv18', 't16']
print('OK')
