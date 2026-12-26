"""26.12: бот создаёт счёт/акт через АРМАДУ (POST /finance/tochka/bill), даты ставит Армада.
Если Армада недоступна — прежний прямой вызов Точки (с датами по тому же правилу). Без сети.
Запуск: python tests/test_armada_docs.py"""
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(DATABASE_URL='postgresql+asyncpg://u:p@localhost/x', GS_macros='', GS_table='', admin=[1],
                    bot_api='1:A', employees=[], host='', name='', password='', port='', token='', user='',
                    TOCHKA_JWT='x')
sys.modules['config'] = cfg
try:
    import gspread  # noqa: E402
except ImportError:
    gspread = types.ModuleType('gspread')
    sys.modules['gspread'] = gspread
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import armada_docs, armada_sync, bank_docs, bank_store, doc_dates, tochka  # noqa: E402
import utils.act_armada_sync as act_sync  # noqa: E402
import utils.pay_cal as pay_cal  # noqa: E402

bank_store.BASE = tempfile.mkdtemp()
bank_store._to_sheet = lambda *a: None
bank_store.save_client = lambda *a, **k: None
bank_store.save('state', {'account': 'A', 'code': 'C', 'doc_no': 95})
pay_cal.push = lambda *a, **k: None
act_sync.mark_tracks = lambda *a, **k: None
ORDER = {'id': 'o-32', 'sequentialNumber': 32, 'customerId': 'c-art', 'customer': "ООО 'Артдекор'",
         'customerInn': '7814717600', 'ownCompanyId': 'c-arm', 'ownCompanyName': 'ООО «Армада»',
         'vehicleAt': '2026-12-24T09:00:00.000Z', 'closedAt': '2026-12-24T17:48:00+03:00', 'route': None}
INFO = {'key': 'k32', 'track_id': '32', 'customer': "ООО 'Артдекор'", 'inn': '7814717600', 'amount': 15000,
        'route': 'А → Б', 'load_date': '24.12.2026', 'unload_date': '24.12.2026', 'car': 'М277НО 198',
        'driver': 'Наволоцкий Е.Н.', 'number': 'Б/Н', 'number_date': '', 'hint': '', 'req': {}, 'body': 'Борт'}
INFOS = {'k32': INFO, 'k33': {**INFO, 'key': 'k33'}}
bank_docs.gather = lambda k: dict(INFOS[k])
DIRECT = []
tochka.create_bill = lambda *a, **k: DIRECT.append('bill') or 'D-B'
tochka.create_act = lambda *a, **k: DIRECT.append('act') or 'D-A'


class FakeArmada:
    def __init__(self, invs=(), fail=None):
        self.invs = [dict(x) for x in invs]
        self.fail = fail
        self.calls = []

    def install(self):
        armada_sync.cfg = lambda: {'enabled': True}
        armada_sync.space_id = lambda: 'SP'
        armada_sync._call = self.call

    def call(self, method, path, body=None):
        self.calls.append((method, path, body))
        if self.fail and self.fail in (method, path):
            raise RuntimeError('armada_unavailable')
        if method == 'GET' and path == '/spaces/SP/invoices':
            return {'invoices': [dict(i) for i in self.invs]}
        if method == 'POST' and path == '/spaces/SP/invoices':
            inv = dict(body['invoice'])
            self.invs.append(inv)
            return {'invoiceId': inv['id'], 'invoice': inv}
        if method == 'PATCH' and path.startswith('/invoices/'):
            inv = dict(body['invoice'])
            self.invs = [inv if i['id'] == inv['id'] else i for i in self.invs]
            return {'invoice': inv}
        if method == 'POST' and path == '/finance/tochka/bill':
            inv = next(i for i in self.invs if i['id'] == body['invoiceId'])
            kind, num = body['kind'], str(inv.get('number') or '')
            bill = inv.get('tochkaBillId') or ('B-' + num if kind in ('bill', 'both') else '')
            act = inv.get('tochkaActId') or ('A-' + num if kind in ('act', 'both') else '')
            inv['tochkaBillId'], inv['tochkaActId'] = bill, act
            return {'billId': bill, 'actId': act, 'number': num, 'kind': kind, 'ok': True,
                    'invoiceDate': '2026-12-24', 'actDate': '2026-12-24'}
        raise AssertionError((method, path))

    def paths(self):
        return [(m, p) for m, p, _ in self.calls]


doc_dates.order = lambda tid: ORDER
direct_keys = lambda: list(DIRECT)

# 1) счёта в Армаде нет: создаём с номером бота, затем Армада создаёт счёт и акт с датами
fake = FakeArmada()
fake.install()
saved = bank_docs.create('k32', 'both', '0')
assert saved['bill'] == 'B-96' and saved['act'] == 'A-96' and saved['bill_no'] == '96', saved
assert direct_keys() == [], DIRECT
post_inv = next(b for m, p, b in fake.calls if m == 'POST' and p == '/spaces/SP/invoices')
inv = post_inv['invoice']
assert inv['number'] == '96' and inv['orderId'] == 'o-32' and inv['amount'] == 15000, inv
assert inv['invoiceDate'] == '2026-12-24' and inv['spaceId'] == 'SP', inv
bill_calls = [b for m, p, b in fake.calls if m == 'POST' and p == '/finance/tochka/bill']
assert bill_calls == [{'spaceId': 'SP', 'invoiceId': inv['id'], 'kind': 'both'}], bill_calls
assert 'date' not in str(inv), inv
# 2) счёт уже есть с bill: создаём только акт, счёт не дублируем
fake = FakeArmada([{'id': 'inv-96', 'number': '96', 'orderId': 'o-32', 'spaceId': 'SP', 'tochkaBillId': 'B-96'}])
fake.install()
bank_docs.create('k33', 'both', '0')
assert DIRECT == []
assert not any(m == 'POST' and p == '/spaces/SP/invoices' for m, p, _ in fake.calls), fake.paths()
bill_calls = [b for m, p, b in fake.calls if m == 'POST' and p == '/finance/tochka/bill']
assert bill_calls == [{'spaceId': 'SP', 'invoiceId': 'inv-96', 'kind': 'act'}], bill_calls
# 3) оба документа уже есть — в Точку не идём
fake = FakeArmada([{'id': 'inv-96', 'number': '96', 'orderId': 'o-32', 'spaceId': 'SP',
                    'tochkaBillId': 'B-96', 'tochkaActId': 'A-96'}])
fake.install()
res = armada_docs.issue('both', INFO, ORDER, '96', 15000)
assert res and res['billId'] == 'B-96' and res['actId'] == 'A-96', res
assert fake.paths() == [('GET', '/spaces/SP/invoices')], fake.paths()
# 4) номер в Армаде не ботовский, документов ещё нет — поправляем на номер бота
fake = FakeArmada([{'id': 'inv-x', 'number': '32', 'orderId': 'o-32', 'spaceId': 'SP'}])
fake.install()
res = armada_docs.issue('bill', INFO, ORDER, '96', 15000)
assert res and res['billId'] == 'B-96' and res['number'] == '96', res
patch = next(b for m, p, b in fake.calls if m == 'PATCH')
assert patch['invoice']['number'] == '96', patch
# 5) Армада недоступна — откат на прямой Точка-API с датами
fake = FakeArmada(fail='/spaces/SP/invoices')
fake.install()
DIRECT.clear()
PAYLOADS = []
tochka.create_bill = lambda acc, code, side, bill: DIRECT.append('bill') or PAYLOADS.append(bill) or 'D-B'
tochka.create_act = lambda acc, code, side, act, parent=None: DIRECT.append('act') or PAYLOADS.append(act) or 'D-A'
saved = bank_docs.create('k33', 'both', '0')
assert DIRECT == ['bill', 'act'], DIRECT
assert saved['bill'] == 'D-B' and saved['act'] == 'D-A', saved
assert PAYLOADS[0]['date'] == '2026-12-24' and PAYLOADS[1]['date'] == '2026-12-24', PAYLOADS
assert doc_dates.order_bill({}) == ''
# 6) нет заказа / выключена Армада — запасной путь
assert armada_docs.issue('both', INFO, {}, '96', 15000) is None
armada_sync.cfg = lambda: {'enabled': False}
assert armada_docs.issue('both', INFO, ORDER, '96', 15000) is None
print('OK')
