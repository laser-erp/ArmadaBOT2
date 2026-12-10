"""1.12: один счёт и акт на два рейса — две позиции, общая сумма, второй заказ ссылается на тот же счёт. Без сети.
Запуск: python tests/test_bank_group.py"""
import os
import sys
import tempfile
import types
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='', TOCHKA_JWT='x')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_docs, bank_store, tochka, pay_cal  # noqa: E402

bank_store.BASE = tempfile.mkdtemp(); bank_store._to_sheet = lambda *a: None
bank_store.save('state', {'account': 'A', 'code': 'C', 'doc_no': 81})
INFO = {'t16': {'track_id': '16', 'amount': 8400, 'load_date': '01.12.2026'},
        't18': {'track_id': '18', 'amount': 9000, 'load_date': '02.12.2026'}}
bank_docs.gather = lambda k: {'key': k, 'customer': 'ООО «ГЕОТЕХНОЛОГИЯ СПБ»', 'inn': '7807039055', 'route': 'А → Б',
                              'unload_date': '', 'car': 'М277НО198', 'driver': 'Наволоцкий Е.Н.', 'number': '', 'number_date': '',
                              'hint': '5 б/д по оригиналам', 'req': {}, 'body': 'Борт', **INFO[k]}
SENT = {}
tochka.create_bill = lambda acc, code, side, bill: SENT.setdefault('bill', bill) and 'B-1'
tochka.create_act = lambda acc, code, side, act, parent=None: SENT.setdefault('act', act) and 'A-1'
PUSH, MERGE = [], []
pay_cal.push = lambda key, *a, **k: PUSH.append(key)
pay_cal.merge_trips = lambda t: MERGE.append(t)
import utils.pay_cal as pc  # noqa: E402
pc.merge_trips = pay_cal.merge_trips
doc = bank_docs.create('t16', 'both', '0', None, ('t18',))
assert len(SENT['bill']['Positions']) == 2 and SENT['bill']['totalAmount'] == 17400.0, SENT['bill']
assert len(SENT['act']['Positions']) == 2 and doc['amount'] == 17400.0 and doc['group'] == ['t16', 't18']
assert doc['cond'].startswith('2 рейса: №16 (01.12, 8 400 ₽), №18 (02.12, 9 000 ₽)'), doc['cond']
d18 = bank_store.load('docs')['t18']
assert d18['bill'] == 'B-1' and d18['group_of'] == 't16' and d18['amount'] == 9000
assert PUSH == ['t16'] and MERGE == [['18']], (PUSH, MERGE)
print('OK')
