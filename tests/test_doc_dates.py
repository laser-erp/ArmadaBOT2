"""Даты счёта/акта (Евгений 26.12): счёт — дата заявки, акт — дата окончания перевозки. Без сети.
Запуск: python tests/test_doc_dates.py"""
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(DATABASE_URL='postgresql+asyncpg://u:p@localhost/x', GS_macros='', GS_table='', admin=[1],
                    bot_api='1:A', employees=[], host='', name='', password='', port='', token='', user='',
                    TOCHKA_JWT='test.jwt')
sys.modules['config'] = cfg
try:  # на ПК gspread может не быть — тесту он не нужен, только заглушка
    import gspread  # noqa: E402
except ImportError:
    gspread = types.ModuleType('gspread')
    sys.modules['gspread'] = gspread
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_docs, bank_store, doc_dates, tochka  # noqa: E402
import utils.act_armada_sync as act_sync  # noqa: E402
import utils.pay_cal as pay_cal  # noqa: E402

bank_store.BASE = tempfile.mkdtemp()
bank_store._to_sheet = lambda *a: None
bank_store.save('state', {'account': 'A', 'code': 'C', 'doc_no': 95})
pay_cal.push = lambda *a, **k: None
act_sync.mark_tracks = lambda *a, **k: None

# разбор дат и порядок источников — как в АРМАДЕ (agent-23)
assert doc_dates.day('2026-12-24') == '2026-12-24'
assert doc_dates.day('24.12.2026') == '2026-12-24'
assert doc_dates.day('2026-12-24T09:00:00.000Z') == '2026-12-24'
assert doc_dates.day('2026-12-23T22:00:00.000Z') == '2026-12-24'  # метка времени — по МСК
assert doc_dates.day('') == '' and doc_dates.day(None) == ''
assert doc_dates.order_bill({'date': '2026-12-23', 'vehicleAt': '2026-12-24T09:00:00Z'}) == '2026-12-23'
assert doc_dates.order_bill({'date': None, 'vehicleAt': '2026-12-24T09:00:00.000Z'}) == '2026-12-24'
assert doc_dates.order_bill({'createdAt': '2026-12-25T00:30:00+03:00'}) == '2026-12-25'
assert doc_dates.order_bill({}) == ''
assert doc_dates.order_act({'closedAt': '2026-12-24T17:48:00+03:00', 'unloadAt': '2026-12-25'}) == '2026-12-24'
assert doc_dates.order_act({'unloadAt': '2026-12-25'}) == '2026-12-25'
assert doc_dates.order_act({'routePoints': [{'doneAt': '2026-12-24T12:00:00Z'},
                                           {'doneAt': '2026-12-24T14:40:00+03:00'}]}) == '2026-12-24'
assert doc_dates.order_act({}) == ''

def info(key, **kw):
    d = {'key': key, 'track_id': '', 'customer': 'ООО Тест', 'inn': '', 'amount': 15000, 'route': 'А → Б',
         'load_date': '24.12.2026', 'unload_date': '24.12.2026', 'car': 'М1', 'driver': 'Иванов',
         'number': 'Б/Н', 'number_date': '', 'hint': '', 'req': {}, 'body': 'Борт'}
    d.update(kw)
    return d

INFOS, SENT = {}, {}
bank_docs.gather = lambda k: dict(INFOS[k])
tochka.create_bill = lambda acc, code, side, bill: SENT.setdefault('bill', bill) and 'B-1'
tochka.create_act = lambda acc, code, side, act, parent=None: SENT.setdefault('act', act) and 'A-1'


def make(key, kind, order=None, **kw):
    INFOS[key] = info(key, **kw)
    doc_dates.order = lambda tid: order or {}
    SENT.clear()
    bank_docs.create(key, kind, '0')
    return dict(SENT)


# счёт — дата заявки (vehicleAt из заказа), акт — дата окончания (closedAt); день тот же — ок
sent = make('k1', 'both', {'date': None, 'vehicleAt': '2026-12-24T09:00:00.000Z',
                           'closedAt': '2026-12-24T17:48:00+03:00', 'unloadAt': '2026-12-25'},
            track_id='32', load_date='24.12.2026', unload_date='24.12.2026')
assert sent['bill']['date'] == '2026-12-24' and sent['act']['date'] == '2026-12-24', sent
# дата заявки и дата окончания разные — каждая в свой документ
sent = make('k2', 'both', {'date': '2026-12-23', 'closedAt': '2026-12-25T10:00:00+03:00'},
            track_id='33', load_date='24.12.2026', unload_date='24.12.2026')
assert sent['bill']['date'] == '2026-12-23' and sent['act']['date'] == '2026-12-25', sent
# только счёт / только акт — дата передаётся в свой документ
sent = make('k3', 'bill', {'date': '2026-12-24'})
assert sent['bill']['date'] == '2026-12-24' and 'act' not in sent, sent
sent = make('k4', 'act', {'closedAt': '2026-12-24T17:48:00+03:00'})
assert sent['act']['date'] == '2026-12-24' and 'bill' not in sent, sent
# заказ недоступен: запасной путь — дата заявки / факты бота
sent = make('k5', 'both', None, load_date='24.12.2026', unload_date='24.12.2026')
assert sent['bill']['date'] == '2026-12-24' and sent['act']['date'] == '2026-12-24', sent
bank_store.save('unload_facts', {'77': {'depart_date': '2026-12-25'}})
sent = make('k6', 'act', None, track_id='77', load_date='23.12.2026', unload_date='24.12.2026')
assert sent['act']['date'] == '2026-12-25', sent
bank_store.save('trip_times', {'78': {'finish': '2026-12-26T17:00'}})
sent = make('k7', 'act', None, track_id='78', load_date='23.12.2026', unload_date='')
assert sent['act']['date'] == '2026-12-26', sent
sent = make('k8', 'act', None, load_date='22.12.2026', unload_date='')
assert sent['act']['date'] == '2026-12-22', sent
# данных нет — поле date не передаём (Точка поставит сегодняшнюю, как раньше)
sent = make('k9', 'both', None, load_date='', unload_date='')
assert 'date' not in sent['bill'] and 'date' not in sent['act'], sent
print('OK')
