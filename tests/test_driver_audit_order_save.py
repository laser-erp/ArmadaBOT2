"""16.12 (аудит 1.5): настоящий save_order с query.message (from_user = бот, в MAX id=0) — заказ создаётся по uid
водителя; «На загрузке» сначала проверяет смену/ЕТО/машину и только потом ставит «на загрузке»/время, а уведомление
админам шлёт один раз order_save. Без сети/сервера. Запуск: python tests/test_driver_audit_order_save.py"""
import asyncio
import datetime
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1, 2], employees=0, token='', GS_table='', GS_macros='', TOCHKA_JWT='x')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)

from utils import bank_store, trip_status, trip_times  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
trip_status.FILE = os.path.join(tempfile.mkdtemp(), 'ts.json')
trip_status._status = {}

import utils.db_query as dq  # noqa: E402
import utils.service as svc  # noqa: E402
from handlers.user import order_save, start as start_mod, new_order, trip_time  # noqa: E402
import handlers.user.zayavka_link as zlink  # noqa: E402
from utils import eto_today  # noqa: E402

UID = 7
TODAY = datetime.datetime.now().strftime('%d.%m.%Y')
SENT = []
ADD, WG, RESET, MENU_UID, TRACKS_UID = [], [], [], [], []
BOT_SENT = []


class Track:
    def __init__(self, tid, mileage='285100', uid=UID, time=None):
        self.id, self.user_id, self.time = tid, uid, time or TODAY
        self.mileage, self.status = mileage, 'active'


class Msg:
    """query.message: from_user — бот (в MAX id=0), chat.id — водитель."""

    def __init__(self, uid=UID):
        self.from_user = types.SimpleNamespace(id=0)
        self.chat = types.SimpleNamespace(id=uid)
        self.sent = []
        self.text = None

    async def answer(self, text, **kw):
        self.sent.append((text, kw))
        return None


class Bot:
    def __init__(self):
        self.sent = []

    async def send_message(self, chat_id, text, **kw):
        self.sent.append((chat_id, text, kw))


class Query:
    def __init__(self, uid=UID):
        self.from_user = types.SimpleNamespace(id=uid)
        self.message = Msg(uid)
        self.bot = Bot()
        self.data = ''


class _Proxy:
    def __init__(self, st):
        self._st = st

    async def __aenter__(self):
        return self._st._data

    async def __aexit__(self, *a):
        return False


class State:
    def __init__(self, st=None, data=None):
        self._st = st
        self._data = data or {}
        self.finished = False

    async def get_state(self):
        return self._st

    async def get_data(self):
        return dict(self._data)

    async def set_state(self, st):
        self._st = st

    async def finish(self):
        self.finished = True
        self._st, self._data = None, {}

    def proxy(self):
        return _Proxy(self)


def run(coro):
    return asyncio.run(coro)


def ret(value):
    async def _f(*a, **k):
        return value
    return _f


async def fake_menu(uid, db):
    MENU_UID.append(uid)
    return 'MENU'


async def add_track(db, args):
    ADD.append(dict(args))
    return True, 27


async def tracks_by_user(db, uid):
    TRACKS_UID.append(uid)
    return TRACKS_LIST


TRACKS_LIST = []

# --- заглушки save_order ---
svc.send_message = lambda uid, text, keyboard=None: SENT.append((uid, text, keyboard))
order_save.add_track = add_track
order_save.find_eto = lambda car: '285000'
order_save.write_google = lambda args: WG.append(dict(args))
order_save.get_all_tracks_by_user_id = tracks_by_user
order_save.get_rider_by_user_id = ret(types.SimpleNamespace(username='Наволоцкий Е.Н.'))
order_save.choose_menu = fake_menu
trip_status.reset = lambda uid: RESET.append(uid)
zlink.link_order = ret(None)


def admin_texts():
    return [t for _, t, _ in SENT]


# ============ 1.5: реальный save_order из callback (query.message: from_user = бот id=0, chat.id = водитель) ============
trip_times.arrive(UID, when=datetime.datetime(2026, 12, 16, 13, 2))
st = State(data={'mileage': '285200', 'count': '1', 'car_number': 'М277НО198', 'order_zv': None})
m = Msg(UID)  # from_user.id = 0 (бот), chat.id = 7 (водитель)
run(order_save.save_order(m, st, None, 'Головнина 11 → Ольгинская 2', user_id=UID))
assert ADD and ADD[-1]['user_id'] == UID and ADD[-1]['track'] == 'Головнина 11 → Ольгинская 2', ADD
assert ADD[-1]['zero_mileage'] == 200 and ADD[-1]['count'] == '1' and ADD[-1]['rider'] == 'Наволоцкий Е.Н.', ADD[-1]
assert WG[-1]['id'] == 27 and RESET == [UID] and MENU_UID == [UID], (WG, RESET, MENU_UID)
assert st.finished and 'Номер заказа - 27' in m.sent[-1][0], m.sent
# админам — одно уведомление «на загрузке — создан заказ» с прибытием
assert sorted(a for a, _, _ in SENT) == [1, 2], SENT
assert all('на загрузке — создан заказ №27' in t and '(прибытие 13:02)' in t for t in admin_texts()), admin_texts()
assert not any(t.strip() == '🚚 Водитель на загрузке' for t in admin_texts())

# ============ 1.5: второй рейс — прежний заказ берём по uid водителя (не по from_user бота) ============
ADD.clear()
WG.clear()
RESET.clear()
TRACKS_UID.clear()
SENT.clear()
TRACKS_LIST = [Track(27, mileage='285100')]
m2 = Msg(UID)
st2 = State(data={'mileage': '285200', 'count': '2', 'car_number': 'М277НО198', 'order_zv': None})
run(order_save.save_order(m2, st2, None, 'Головнина 11 → Ольгинская 2', user_id=UID))
assert TRACKS_UID == [UID] and ADD[-1]['user_id'] == UID and ADD[-1]['zero_mileage'] == 100, (TRACKS_UID, ADD)
assert 'Номер заказа - 27' in m2.sent[-1][0], m2.sent

# ============ 1.5: без user_id берём chat.id (в личке это водитель), а не from_user бота ============
ADD.clear()
WG.clear()
TRACKS_UID.clear()
TRACKS_LIST = [Track(27, mileage='285100')]
m3 = Msg(UID)  # from_user.id = 0, chat.id = 7
st3 = State(data={'mileage': '285200', 'count': '2', 'car_number': 'М277НО198', 'order_zv': None})
run(order_save.save_order(m3, st3, None, 'Маршрут'))
assert TRACKS_UID == [UID] and ADD[-1]['user_id'] == UID and ADD[-1]['zero_mileage'] == 100, (TRACKS_UID, ADD)

# ============ 1.4 («На загрузке»): сначала смена/ЕТО/машина, потом статус/время/уведомления ============
LOADING, ARRIVE, ASK = [], [], []


async def fake_tracks_empty(db, uid):
    return []


dq.get_all_tracks_by_user_id = fake_tracks_empty
start_mod.choose_menu = fake_menu
start_mod.trip_status = types.SimpleNamespace(get=lambda uid: None, UNLOAD=(),
                                              set_loading=lambda uid: LOADING.append(uid))
trip_times.arrive = lambda uid, when=None: (ARRIVE.append(uid) or f'u{uid}')
trip_times.planned = lambda *a, **k: None
trip_time.ask = lambda message, ref, which: _ask(message, ref, which, ASK)


async def _ask(message, ref, which, bag):
    bag.append((ref, which))
    await message.answer(f'🕘 Прибытие на загрузку: {ref} — верно?')


new_order.choose_menu = fake_menu
CARS = [types.SimpleNamespace(id=1, number='М277НО198', eto=False)]


async def fake_cars(db):
    return CARS


new_order.get_all_car = fake_cars


def rider(status):
    return ret(types.SimpleNamespace(status=status, username='Наволоцкий Е.Н.'))


# 1) смена закрыта → «Сначала откройте смену»; статус «на загрузке»/время/админы не тронуты
new_order.get_rider_by_user_id = rider(False)
q = Query(UID)
run(start_mod.loading(q, State(), None))
assert 'Сначала откройте смену' in q.message.sent[-1][0], q.message.sent
assert not LOADING and not ARRIVE and not ASK and not q.bot.sent, (LOADING, ARRIVE, ASK, q.bot.sent)

# 2) смена открыта, но ЕТО не пройдено (провал) → заказ не начинаем, статус/время/админы не тронуты
new_order.get_rider_by_user_id = rider(True)
eto_today.mark(UID, False)
q = Query(UID)
run(start_mod.loading(q, State(), None))
assert 'неисправность' in q.message.sent[-1][0], q.message.sent
assert not LOADING and not ARRIVE and not ASK and not q.bot.sent, (LOADING, ARRIVE, ASK, q.bot.sent)

# 3) всё готово: ЕТО водителя пройдено (машина без отметки — прошёл на другой) → просим одометр, ставим «на загрузке»,
#    фиксируем время и спрашиваем подтверждение; админам из «На загрузке» ничего (уведомит order_save)
eto_today.mark(UID, True)
q = Query(UID)
st = State()
run(start_mod.loading(q, st, None))
assert st._st == 'wait_mileage_order', st._st
assert LOADING == [UID] and ARRIVE == [UID] and ASK == [(f'u{UID}', 'arrive')], (LOADING, ARRIVE, ASK)
assert not q.bot.sent, q.bot.sent  # loading больше не шлёт «на загрузке» админам
assert any('одометра' in t for t, _ in q.message.sent) and any('Прибытие на загрузку' in t for t, _ in q.message.sent)

# ============ 1.5: «На загрузке» из шага «введите маршрут» передаёт user_id в save_order (а не query.message) ============
SAVED = {}


async def fake_save(message, state, db, route, user_id=None):
    SAVED.update(route=route, user_id=user_id, data=await state.get_data())


order_save.save_order = fake_save
zlink.current_for = lambda uid: ('z1', 'Юнтолово — Металлострой')
q = Query(UID)
run(start_mod.loading(q, State('mileage_to_track', {'car_number': 'М277НО198', 'mileage': '285367', 'count': '1'}), None))
assert SAVED.get('user_id') == UID and SAVED.get('data', {}).get('order_zv') == 'z1' and 'Металлострой' in SAVED.get('route', ''), SAVED

print('OK: save_order берёт uid водителя (query.message не ломает заказ); «На загрузке» сначала проверяет смену/ЕТО, уведомление — одно')
