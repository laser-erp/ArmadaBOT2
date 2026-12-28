"""28.12: отметки в /v видны боту — шаги заказа из Армады, без сети.
Запуск: PYTHONPATH=/tmp/pylibs:. python3 tests/test_armada_order_pull.py"""
import datetime
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[], employees=0, token='', GS_table='', GS_macros='', TOCHKA_JWT='x')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_store, trip_status  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
trip_status.FILE = os.path.join(tempfile.mkdtemp(), 'ts.json')
trip_status._status.clear()
from utils import armada_sync as A, armada_order_pull as P, armada_order_text as T  # noqa: E402
from utils import unload_facts as uf, unload_sync as US, unload_text as UT  # noqa: E402
from keyboard.key_user import main_menu_close_order  # noqa: E402

TID, OID, UID = 33, 'ord-33', 7
ORDER = {
    'id': OID, 'status': 'in_progress', 'departAt': '2026-12-28T10:37:00+03:00',
    'departOdometer': 286156, 'startOdometer': 286156, 'arrivedAt': '2026-12-28T09:50:00+03:00',
    'loadedDepartAt': '2026-12-28T11:05:00+03:00', 'loadedAt': '2026-12-28T11:05:00+03:00',
    'endAt': '2026-12-28T12:00:00+03:00', 'endOdometer': 286210,
    'etrnDriverNep': {'unloadAt': '2026-12-28T12:30:00+03:00'},
}


def reset(order, enabled=True):
    P._cache.clear()
    P._fail.clear()
    bank_store.save('armada_sync', {'enabled': enabled, 'orders': {str(TID): OID}})
    A._get_order = lambda oid: order if oid == OID else {}


def test_mapping():
    st = P.normalize(ORDER)
    assert st['departed'] and st['at_loading'] and st['loaded'] and st['unload_arrived'] and st['cargo_handed']
    assert not st['closed'] and not st['cancelled']
    assert P.normalize({'status': 'closed', 'closedAt': '2026-12-28T13:00:00+03:00'})['closed']
    assert P.normalize({'status': 'cancelled', 'cancelledAt': '2026-12-28T13:00:00+03:00'})['cancelled']
    assert P.normalize({'startOdometer': 286156})['at_loading'] is True
    assert P.normalize({'departOdometer': 286156})['departed'] is True
    assert P.normalize({'etrn': {'etrnDriverNep': {'unloadAt': '2026-12-28T12:30:00+03:00'}}})['cargo_handed']
    legs = {'etrns': [{'etrnDriverNep': {'unloadAt': 'a'}}, {'etrnDriverNep': {'unloadAt': 'b'}}]}
    assert P.normalize(legs)['cargo_handed']
    half = {'etrns': [{'etrnDriverNep': {'unloadAt': 'a'}}, {'etrnDriverNep': {}}]}
    assert not P.normalize(half)['cargo_handed']
    print('OK: поля Армады → шаги')


def test_steps():
    order = dict(ORDER)
    order.pop('etrnDriverNep')  # пока только «Прибыл на выгрузку»
    reset(order)
    trip_status.reset(UID)
    bank_store.save('unload_facts', {})
    assert uf.next_step(TID) == 'arrive'
    st = P.order(TID, force=True)
    assert P.next_step(TID, 'arrive', st) == 'unload_start'  # /v: прибыл на выгрузку → не просим
    kb = main_menu_close_order(loaded=True, step=P.next_step(TID, 'arrive', st))
    assert [b.callback_data for row in kb.inline_keyboard for b in row] == ['unload_start', 'order_info']
    assert P.loaded_done(TID, False, 'arrive', st) is True
    assert P.loaded_done(TID, False, 'loaded', st) is False  # кругосвет: ждём «Загрузился» точки

    uf.mark(TID, 'unload_start', datetime.datetime(2026, 12, 28, 12, 10))
    assert P.next_step(TID, None, st) == 'depart'  # локальный «Выгружают» + прибытие из /v

    reset(ORDER)  # «Груз сдал» в /v → бот сразу даёт закрыть
    st = P.order(TID, force=True)
    assert P.next_step(TID, None, st) == 'close' and 'Груз сдал' in T.hint('close', st)

    reset(dict(ORDER, closedAt='2026-12-28T13:00:00+03:00', status='closed'))
    st = P.order(TID, force=True)
    assert P.next_step(TID, None, st) == 'close'
    assert 'закрыт' in T.hint('close', st).lower() and 'Закрыть заказ' in T.hint('close', st)
    reset(dict(ORDER, cancelledAt='2026-12-28T13:00:00+03:00', status='cancelled'))
    st = P.order(TID, force=True)
    assert P.next_step(TID, None, st) == 'close' and 'отменён' in T.hint('close', st).lower()
    order = dict(ORDER)
    order.pop('etrnDriverNep')
    order.update(status='in_progress', endOdometer=None, endAt='')
    reset(order)
    st = P.order(TID, force=True)
    assert P.next_step(TID, 'arrive', st) == 'arrive'
    print('OK: шаги из Армады → next_step')


def test_messages():
    st = P.normalize(ORDER)
    h = T.hint('unload_start', st)
    assert 'Прибытие на выгрузку уже отмечено' in h and '12:00' in h and '12.28' not in h
    assert 'Выгружают' in h and 'Когда приедете' not in h
    assert T.hint('unload_start', {}) == UT.next_hint('unload_start')
    line = T.status_line(st)
    assert 'Прибыл на выгрузку' in line and 'Груз сдал' in line and 'Загрузился' in line
    print('OK: сообщения/подсказки')


def test_pure_bot_and_error():
    reset({}, enabled=True)  # заказ есть в Армаде, но полей рейса нет
    trip_status.reset(UID)
    bank_store.save('unload_facts', {})
    assert uf.next_step(TID) == 'arrive' and P.next_step(TID) == 'arrive'
    assert P.loaded_done(TID, False, 'arrive', {}) is False
    reset({}, enabled=False)  # чисто бот-заказ / связка выключена
    assert P.order(TID) == {} and P.next_step(TID) == 'arrive'
    # ошибка сети не ломает старый флоу
    bank_store.save('armada_sync', {'enabled': True, 'orders': {str(TID): OID}})
    P._cache.clear(); P._fail.clear()
    def boom(oid):
        raise RuntimeError('нет связи')
    A._get_order = boom
    assert P.order(TID, force=True) == {}
    assert P.next_step(TID) == 'arrive'
    print('OK: чисто бот-заказ и ошибка API — как раньше')


def test_guard():
    order = dict(ORDER)
    order.pop('etrnDriverNep')
    reset(order)
    trip_status.reset(UID)
    trip_status.set_loaded(UID)
    bank_store.save('unload_facts', {})
    step, text = US.guard(TID, 'arrive', UID)
    assert step == 'unload_start' and 'Прибытие на выгрузку уже отмечено' in text and 'Выгружают' in text
    assert 'Когда приедете' not in text
    assert US.not_ready_step(UID, TID) == 'unload_start'
    reset(dict(ORDER, closedAt='2026-12-28T13:00:00+03:00', status='closed'))
    assert US.not_ready_step(UID, TID) is None  # заказ уже закрыт в /v — бот даёт закрыть
    print('OK: защита шагов и «Закрыть заказ» с учётом Армады')


test_mapping()
test_steps()
test_messages()
test_pure_bot_and_error()
test_guard()
print('OK: Армада → бот — отметки в /v учтены, старый флоу сохранён')
