"""16.12 (аудит 1.1): ЕТО — провал не ставит машине «пройдено», повторное ЕТО работает, источник «ЕТО пройдено» —
по водителю (eto_today), а не по любой машине парка; машину пускаем, если водитель прошёл ЕТО сегодня.
Без сети/сервера. Запуск: python tests/test_driver_audit_eto.py"""
import asyncio
import datetime
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], employees=0, token='', GS_table='', GS_macros='', TOCHKA_JWT='x')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)

from utils import bank_store, eto_today, trip_status  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
trip_status.FILE = os.path.join(tempfile.mkdtemp(), 'ts.json')
trip_status._status = {}

import utils.db_query as dq  # noqa: E402
import utils.service as svc  # noqa: E402
from handlers.user import eto, eto_check, new_order, start  # noqa: E402

REAL_CHOOSE_MENU = svc.choose_menu


class _Ctx:
    async def __aenter__(self):
        return object()

    async def __aexit__(self, *a):
        return False


class _Proxy:
    def __init__(self, st):
        self._st = st

    async def __aenter__(self):
        return self._st._data

    async def __aexit__(self, *a):
        return False


class State:
    def __init__(self, data=None, st=None):
        self._data = data or {}
        self._st = st
        self.finished = False

    async def get_data(self):
        return dict(self._data)

    async def get_state(self):
        return self._st

    async def finish(self):
        self.finished = True
        self._data = {}
        self._st = None

    async def set_state(self, st):
        self._st = st

    def proxy(self):
        return _Proxy(self)


class Msg:
    def __init__(self, uid=7):
        self.from_user = types.SimpleNamespace(id=uid)
        self.chat = types.SimpleNamespace(id=uid)
        self.sent = []

    async def answer(self, text, **kw):
        self.sent.append((text, kw))
        return None

    async def answer_photo(self, *a, **kw):
        self.sent.append(('photo', kw))


class Query:
    def __init__(self, uid=7, data=''):
        self.from_user = types.SimpleNamespace(id=uid)
        self.message = Msg(uid)
        self.bot = None
        self.data = data


class Bot(dict):
    def __init__(self):
        super().__init__(session_factory=lambda: _Ctx())


def run(coro):
    return asyncio.run(coro)


# --- общие заглушки: без сети и без Google ---
SENT = []


def fake_send(user_id, text, keyboard=None):
    SENT.append((user_id, text, keyboard))


svc.send_message = fake_send


MENU_STATES = []


async def fake_menu(uid, db):
    MENU_STATES.append(eto_today.state(uid))
    return 'MENU'


CARS_UPD = []


async def fake_update_cars(db, car_id, status):
    CARS_UPD.append((car_id, status))


async def fake_rider(db, uid):
    return types.SimpleNamespace(username='Наволоцкий Е.Н.')


async def fake_where_to(message, uid, markup):
    return False


dq.update_cars_status = fake_update_cars
dq.get_rider_by_user_id = fake_rider
svc.choose_menu = fake_menu
eto.choose_menu = fake_menu
eto._where_to = fake_where_to
import gs.gs as gsmod  # noqa: E402

gsmod.write_eto = lambda args: None

# --- 1.1: провал контроля: машина НЕ «ЕТО пройдено», последняя машина/лист не как успешные; повтор работает ---
UID, CAR_ID, CAR = 7, 2, 'М277НО198'
bank_store.save('waybill_day', {str(UID): {'no': 5, 'car': 'О535МВ198', 'driver': 'Наволоцкий Е.Н.',
                                           'issued': datetime.datetime(2026, 12, 16, 7, 0).isoformat()}})
args = {'car_number': CAR, 'car_id': CAR_ID, 'mileage': '283100', 'gas': '3/4', 'user_id': UID,
        'maslo': '3', 'oil': '2', 'water': 'Середина', 'gur': 'Середина', 'time': '16.12.2026'}
st = State({'eto_args': dict(args)})
msg = Msg(UID)
run(eto_check.finish(msg, UID, st, False, Bot(), 'не горит стоп-сигнал'))
assert CARS_UPD[-1] == (CAR_ID, False), CARS_UPD  # главное: не True
assert eto_today.state(UID) is False and st.finished
assert MENU_STATES[-1] is False, MENU_STATES  # меню сразу с «не пройдено»
assert str(UID) not in (bank_store.load('last_car') or {}), 'при провале last_car не пишем'
wb = (bank_store.load('waybill_day') or {})[str(UID)]
assert 'не разрешён' in wb['control'] and 'разрешён' not in wb['control'].replace('не разрешён', '')
assert wb['car'] == 'О535МВ198'  # при провале машину в листе не меняем
assert any('контроль не пройден' in t for _, t, _ in SENT), SENT

# после провала то же ЕТО можно пройти заново (car.eto=False), а не «уже пройдено»
car = types.SimpleNamespace(eto=False, number=CAR, id=CAR_ID)
async def fake_car(db, cid):
    return car
eto.get_car_by_id = fake_car
q = Query(UID, f'careto_{CAR_ID}')
st2 = State()
run(eto.eto_step_1(q, None, st2))
assert st2._st == 'wait_mileage' and 'Введите показания' in q.message.sent[-1][0], (st2._st, q.message.sent)
assert 'уже пройдено' not in q.message.sent[-1][0]

# успешное перепрохождение: машина «пройдено», last_car и путевой лист перезаписаны (в т.ч. машина)
st = State({'eto_args': dict(args)})
msg = Msg(UID)
run(eto_check.finish(msg, UID, st, True, Bot()))
assert CARS_UPD[-1] == (CAR_ID, True)
assert eto_today.state(UID) is True
assert MENU_STATES[-1] is True, MENU_STATES  # меню сразу с «пройдено» (кнопка «Выехал»)
assert (bank_store.load('last_car') or {})[str(UID)] == CAR
wb = (bank_store.load('waybill_day') or {})[str(UID)]
assert wb['car'] == CAR and wb['out_odo'] == '283100' and wb['fuel'] == '3/4'
assert 'выпуск на линию разрешён' in wb['control'] and 'не разрешён' not in wb['control']
assert any('Пройдено ЕТО' in t for _, t, _ in SENT), SENT
# а на уже пройденной машине — «уже пройдено»
car.eto = True
q = Query(UID, f'careto_{CAR_ID}')
st3 = State()
run(eto.eto_step_1(q, None, st3))
assert 'уже пройдено' in q.message.sent[-1][0], q.message.sent


# --- 1.1: «Выехал» (eto_ok) — по водителю, а не по любой машине парка ---
async def cars_eto_true(db):
    return [types.SimpleNamespace(eto=True)]
dq.get_all_car = cars_eto_true
eto_today.mark(UID, False)  # водитель провалил, хотя в парке есть машина с eto=True
q = Query(UID)
assert run(start.eto_ok(q, None)) is False and 'неисправность' in q.message.sent[-1][0]
eto_today.mark(UID, True)
q = Query(UID)
assert run(start.eto_ok(q, None)) is True
# записей eto_today нет — миграционный fallback на отметку машин
bank_store.save('eto_day', {})
q = Query(999)  # у водителя 999 записи нет
assert run(start.eto_ok(q, None)) is True
# 16.12: у другого водителя запись за сегодня есть, а у 999 нет — по чужой машине не выезжаем
eto_today.mark(UID, True)
q = Query(999)
assert run(start.eto_ok(q, None)) is False and 'ЕТО не пройдено' in q.message.sent[-1][0]
assert 'неисправность' not in q.message.sent[-1][0]


# --- 1.1: меню «Выехал»/«ЕТО» — по водителю ---
RIDER = types.SimpleNamespace(status=True, username='Наволоцкий Е.Н.')


async def rider_ok(db, uid):
    return RIDER


svc.get_rider_by_user_id = rider_ok
async def no_tracks(db, uid):
    return []
svc.get_all_tracks_by_user_id = no_tracks
import utils.zayavka_queue as zq  # noqa: E402
zq.current = lambda uid, now: (None, None)


def cbs(markup):
    return [b.callback_data for row in markup.inline_keyboard for b in row]


async def cars_eto_false(db):
    return [types.SimpleNamespace(eto=False)]
svc.get_all_car = cars_eto_false
eto_today.mark(UID, False)
assert cbs(run(REAL_CHOOSE_MENU(UID, None))) == ['eto', 'ask_close_shift']  # не «Выехал»: ЕТО не пройдено
eto_today.mark(UID, True)
assert cbs(run(REAL_CHOOSE_MENU(UID, None))) == ['departed', 'ask_close_shift']
bank_store.save('eto_day', {})  # записей нет: fallback на отметку машин
assert cbs(run(REAL_CHOOSE_MENU(UID, None))) == ['eto', 'ask_close_shift']
svc.get_all_car = cars_eto_true
assert cbs(run(REAL_CHOOSE_MENU(UID, None))) == ['departed', 'ask_close_shift']
# у другого водителя запись за сегодня есть, а у 888 нет — меню «ЕТО», а не «Выехал» по чужой машине
eto_today.mark(UID, True)
assert cbs(run(REAL_CHOOSE_MENU(888, None))) == ['eto', 'ask_close_shift']


# --- 1.1: «На загрузке»/выбор машины — ЕТО по водителю ---
CARS = [types.SimpleNamespace(id=1, number='А111АА198', eto=False),
        types.SimpleNamespace(id=2, number='Б222ББ198', eto=False)]
new_order.choose_menu = fake_menu
async def ncars(db):
    return CARS[:1]  # в парке одна машина — «На загрузке» сразу просит одометр
async def ncar(db, cid):
    return CARS[0] if int(cid) == 1 else CARS[1]
new_order.get_all_car = ncars
new_order.get_car_by_id = ncar
new_order.get_rider_by_user_id = rider_ok

# водитель прошёл ЕТО сегодня на другой машине (car.eto у обеих False) → машину пускаем
eto_today.mark(UID, True)
st = State()
q = Query(UID)
assert run(new_order.create_order(q, None, st)) is True
assert st._st == 'wait_mileage_order' and 'А111АА198' in q.message.sent[-1][0] and 'одометра' in q.message.sent[-1][0], q.message.sent
# прошёл ЕТО на конкретной машине — «На загрузке» подставляет её, даже если в парке две
bank_store.save('last_car', {str(UID): 'А111АА198'})
async def ncars2(db):
    return CARS
new_order.get_all_car = ncars2
st = State()
q = Query(UID)
assert run(new_order.create_order(q, None, st)) is True
assert st._st == 'wait_mileage_order' and 'А111АА198' in q.message.sent[-1][0], q.message.sent
new_order.get_all_car = ncars
# сегодня провал — не пускаем, даже если машина помечена eto (другой водитель прошёл)
CARS[0].eto = True
eto_today.mark(UID, False)
st = State()
q = Query(UID)
assert run(new_order.create_order(q, None, st)) is False
assert st._st is None and 'неисправность' in q.message.sent[-1][0], q.message.sent
# записей eto_today нет — как раньше, по отметке машины
bank_store.save('eto_day', {})
CARS[0].eto = False
st = State()
q = Query(UID)
assert run(new_order.create_order(q, None, st)) is False and 'Сначала пройдите ЕТО' in q.message.sent[-1][0]
CARS[0].eto = True
st = State()
q = Query(UID)
assert run(new_order.create_order(q, None, st)) is True and st._st == 'wait_mileage_order'

# choose_car: водитель прошёл сегодня — пускаем даже машину без отметки; провал — блокируем даже отмеченную
CARS[0].eto = False
eto_today.mark(UID, True)
st = State()
q = Query(UID, 'car_1')
run(new_order.choose_car(q, st, None))
assert st._st == 'wait_mileage_order' and 'А111АА198' in q.message.sent[-1][0], q.message.sent
CARS[0].eto = True
eto_today.mark(UID, False)
st = State()
q = Query(UID, 'car_1')
run(new_order.choose_car(q, st, None))
assert st._st is None and 'неисправность' in q.message.sent[-1][0], q.message.sent
bank_store.save('eto_day', {})
st = State()
q = Query(UID, 'car_1')
run(new_order.choose_car(q, st, None))  # записей нет — по car.eto (True) пускаем
assert st._st == 'wait_mileage_order'

# 16.12: у другого водителя запись за сегодня есть, а у 888 нет — машину не даём, даже если car.eto=True
eto_today.mark(UID, True)
CARS[0].eto = True
st = State()
q = Query(888)
assert run(new_order.create_order(q, None, st)) is False and st._st is None
assert 'ЕТО не пройдено' in q.message.sent[-1][0] and 'неисправность' not in q.message.sent[-1][0], q.message.sent
q = Query(888, 'car_1')
st = State()
run(new_order.choose_car(q, st, None))
assert st._st is None and 'Пройдите ЕТО' in q.message.sent[-1][0], q.message.sent
# 16.12: car.eto=True (машину прошёл другой водитель) не мешает 888 пройти своё ЕТО на ней
q = Query(888, f'careto_{CAR_ID}')
st = State()
run(eto.eto_step_1(q, None, st))
assert st._st == 'wait_mileage' and 'уже пройдено' not in q.message.sent[-1][0], q.message.sent

# 16.12 п.6: недоступный админ не рвёт уведомление остальным (общий хелпер notify/notify_async)
GOT = []


def bad_send(user_id, text, keyboard=None):
    if user_id == 1:
        raise RuntimeError('админ недоступен')
    GOT.append((user_id, text))


svc.send_message = bad_send
svc.notify([1, 2], 'тест')
assert GOT == [(2, 'тест')], GOT
svc.send_message = fake_send


class BadBot:
    def __init__(self):
        self.sent = []

    async def send_message(self, user_id, text, **kw):
        if user_id == 1:
            raise RuntimeError('недоступен')
        self.sent.append((user_id, text))


bb = BadBot()
run(svc.notify_async(bb, [1, 2], 'тест2'))
assert bb.sent == [(2, 'тест2')], bb.sent

print('OK: провал ЕТО не ставит «пройдено» и перепроходится; источник ЕТО — водитель (меню, Выехал, заказ/машина)')
