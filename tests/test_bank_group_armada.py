"""30.12: порядок проверки по Армаде (Евгений): счёт (tochkaBillId/Number) → аванс контрагента →
оплачен ли счёт из аванса → «отправить на почту» только если счёт есть и не оплачен из аванса.
Заказ 32 со счётом/авансом → others() не возвращает; заказ без счёта → возвращает;
«уже выставлено» в меню/кнопке — без второго счёта; Армада недоступна → локальный docs.bill. Без сети.
Запуск: python tests/test_bank_group_armada.py"""
import asyncio
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(DATABASE_URL='postgresql+asyncpg://u:p@localhost/x', GS_macros='', GS_table='', admin=[1],
                    bot_api='123:ABC', employees=[], host='', name='', password='', port='', token='', user='',
                    TOCHKA_JWT='x')
sys.modules['config'] = cfg
try:
    import gspread
except ImportError:
    gspread = types.ModuleType('gspread')
    sys.modules['gspread'] = gspread
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import armada_bills, armada_sync, armada_track_map, bank_bill_view, bank_docs, bank_store  # noqa: E402
from utils import trip_state, tochka, zayavka_queue as zq, zayavka_store  # noqa: E402

zayavka_store.BASE = tempfile.mkdtemp(); bank_store.BASE = tempfile.mkdtemp()
bank_store._to_sheet = lambda *a: None
tochka.enabled = lambda: True
trip_state.state = lambda track_id: {'cash': False}
INN, CUST = '7814717600', 'ООО «АртДекор»'


def info(key):
    t = str(key)[1:]
    return {'key': key, 'track_id': t, 'customer': CUST, 'inn': INN, 'amount': 15000,
            'route': 'А → Б', 'load_date': '24.12.2026', 'unload_date': '24.12.2026', 'car': 'М277НО 198',
            'driver': 'Наволоцкий Е.Н.', 'number': 'Б/Н', 'number_date': '', 'hint': '', 'req': {}, 'body': 'Борт'}


bank_docs.gather = lambda key: info(key)
bank_docs.key_for = lambda zid=None, track_id=None: f't{track_id}'
bank_docs.text_line = lambda i: 'Транспортные услуги'
zq._all = lambda: [(f'z{t}', {'track_id': t, 'fields': {'inn': INN}}) for t in ('30', '32', '33', '34', '35')]
zq.full = lambda m: True


class FakeArmada:
    def __init__(self, invs=(), advs=(), fail=None):
        self.invs, self.advs, self.fail = [dict(x) for x in invs], list(advs), fail
        self.calls = []

    def install(self):
        armada_sync.cfg = lambda: {'enabled': True, 'url': 'https://armada.test'}
        armada_sync.space_id = lambda: 'SP'
        armada_sync._call = self.call
        armada_track_map.mapped = lambda t: f'o-{t}'

    def call(self, method, path, body=None):
        self.calls.append((method, path))
        if self.fail and self.fail in path:
            raise RuntimeError('armada_unavailable')
        if method == 'GET' and path == '/spaces/SP/invoices':
            return {'invoices': [dict(i) for i in self.invs]}
        if method == 'GET' and path.startswith('/payments/advances'):
            return {'advances': [dict(a) for a in self.advs]}
        raise AssertionError((method, path))


def inv(n, o, bill=True, act=False, amount=15000, status='issued'):
    d = {'id': f'inv-{n}', 'number': str(n), 'orderId': f'o-{o}', 'amount': amount,
         'customerId': 'c-1', 'customerName': CUST, 'tochkaBillStatus': status}
    if bill:
        d.update(tochkaBillId=f'B-{n}', tochkaBillNumber=str(n))
    if act:
        d.update(tochkaActId=f'A-{n}', tochkaActNumber=str(n))
    return d


ADV = [{'advanceId': 'adv-1', 'clientId': 'c-1', 'clientName': CUST, 'amountKop': 2000000,
        'allocations': [{'orderId': 'o-32', 'amountKop': 1500000}]}]
INVS = [inv(94, 30, act=True, amount=10000), inv(96, 32, act=True, status='paid'), inv(97, 33),
        inv(98, 35, bill=False, amount=10000)]

# 1) states/for_track: счёт 32 в Точке + оплачен из аванса; у 33 счёт есть, но не оплачен из аванса;
#    у контрагента аванс в Армаде есть (clientAdvanceKop), у 34 счёта нет
fake = FakeArmada(INVS, ADV)
fake.install()
st32 = armada_bills.for_track('32', advance=True, client={'name': CUST})
st33 = armada_bills.for_track('33', advance=True, client={'name': CUST})
assert st32['bill']['tochkaBillNumber'] == '96' and st32['paidFromAdvance'] is True, st32
assert st33['bill']['tochkaBillNumber'] == '97' and st33['paidFromAdvance'] is False, st33
assert st32['clientAdvanceKop'] == 2000000 and st33['clientAdvanceKop'] == 2000000, (st32, st33)
got = armada_bills.states(['30', '32', '33', '34', '35'], advance=True, clients={t: {'name': CUST} for t in ('30', '32', '33', '34', '35')})
assert got['34']['bill'] is None and got['34']['clientAdvanceKop'] == 2000000, got['34']

# 2) others(): счёт по Армаде — 30/32/33 не в списке (у 30/32/33 есть счёт); 34 (без счёта) и 35 (счёт не в Точке) — в списке
from handlers.admin.bank_group import others  # noqa: E402
fake = FakeArmada(INVS, ADV); fake.install()
assert others('t30') == [('t34', '34'), ('t35', '35')], others('t30')
assert [p for m, p in fake.calls if p == '/spaces/SP/invoices'] == ['/spaces/SP/invoices']

# 3) Армада недоступна — откат на локальный docs.bill
bank_store.save('docs', {'t32': {'bill': 'B-96', 'bill_no': '96'}})
fake = FakeArmada(fail='/invoices')
fake.install()
assert others('t30') == [('t33', '33'), ('t34', '34'), ('t35', '35')], others('t30')
bank_store.save('docs', {})


class M:
    def __init__(self):
        self.sent = []

    async def answer(self, text, reply_markup=None, **kw):
        cbs = [b.callback_data for r in reply_markup.inline_keyboard for b in r] if reply_markup else []
        self.sent.append((text, cbs))


class Q:
    from_user = types.SimpleNamespace(id=1)

    def __init__(self, data):
        self.data, self.message = data, M()


class S:
    async def update_data(self, **kw):
        raise AssertionError('второй счёт создаваться не должен')

    async def get_data(self):
        return {}


from handlers.admin import bank_docs as h  # noqa: E402

# 4) 32: счёт 96 в Армаде, оплачен из аванса → «выставлен», «оплачен из аванса» (информационно),
#    почту предложить можно (оплата отправку не блокирует — Евгений 30.12); второго счёта нет
fake = FakeArmada(INVS, ADV)
fake.install()
m = M(); asyncio.run(h.menu(m, 't32'))
text, cbs = m.sent[-1]
assert '✅ Счёт №96 выставлен' in text and '✅ Акт создан' in text and '💳 Оплачен из аванса' in text, (text, cbs)
assert not any(c.startswith(('bk_b_', 'bk_a_', 'bk_2_')) for c in cbs) and 'bkm_t32' in cbs, cbs
q = Q('bk_b_t32'); asyncio.run(h.choose(q, S()))
assert 'уже выставлено: счёт №96 и акт' in q.message.sent[0][0], q.message.sent

# 5) 33: счёт 97 есть, но НЕ оплачен из аванса (аванс у контрагента есть) → почту предлагаем, второго счёта нет
m = M(); asyncio.run(h.menu(m, 't33'))
text, cbs = m.sent[-1]
assert '✅ Счёт №97 выставлен' in text and 'Оплачен из аванса' not in text, text
assert 'bkm_t33' in cbs and 'bk_a_t33' in cbs and not any(c.startswith(('bk_b_', 'bk_2_')) for c in cbs), cbs
q = Q('bk_b_t33'); asyncio.run(h.choose(q, S()))
assert 'уже выставлено: счёт №97' in q.message.sent[0][0], q.message.sent

# 6) локальный docs есть, но счёт оплачен из аванса → «оплачен из аванса» и почта по-прежнему доступна
bank_store.save('docs', {'t30': {'bill': 'B-94', 'bill_no': '94', 'act': 'A-94', 'name': CUST, 'inn': INN}})
adv30 = [{'advanceId': 'adv-2', 'clientId': 'c-1', 'clientName': CUST, 'amountKop': 1000000,
          'allocations': [{'orderId': 'o-30', 'amountKop': 1000000}]}]
fake = FakeArmada([inv(94, 30, act=True, amount=10000)], adv30)
fake.install()
m = M(); asyncio.run(h.menu(m, 't30'))
text, cbs = m.sent[-1]
assert '💳 Оплачен из аванса' in text and 'bkm_t30' in cbs, (text, cbs)

# 7) счёта в Армаде и локально нет → меню по-прежнему предлагает «Счёт»
bank_store.save('docs', {})
fake = FakeArmada(INVS, ADV)
fake.install()
m = M(); asyncio.run(h.menu(m, 't34'))
text, cbs = m.sent[-1]
assert 'bk_b_t34' in cbs and '✅ Счёт' not in text, (text, cbs)

# 8) doc для письма: локально пусто → счёт/акт/номер/имя из Армады, локальный docs не меняется
d = bank_bill_view.doc_for('t32')
assert d['bill'] == 'B-96' and d['bill_no'] == '96' and d['act'] == 'A-96' and d['name'] == CUST, d
assert not (bank_store.load('docs') or {}).get('t32'), bank_store.load('docs')
print('OK')
