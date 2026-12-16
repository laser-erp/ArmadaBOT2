"""16.12 (аудит 1.2–1.3): смена ↔ активный заказ, закрытие смены без заказов/со вчерашним заказом, повторное
«Открыть смену» без нового путевого листа, «Назад» по query.from_user, админское закрытие смены.
Без сети/сервера. Запуск: python tests/test_driver_audit_shift.py"""
import asyncio
import datetime
import importlib.util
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

from utils import bank_store, trip_status  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
trip_status.FILE = os.path.join(tempfile.mkdtemp(), 'ts.json')
trip_status._status = {}

import utils.db_query as dq  # noqa: E402
import utils.service as svc  # noqa: E402
from handlers.user import shift, shift_fuel, start as start_mod, waybill_send  # noqa: E402
from utils import shift_cancel as sc  # noqa: E402

REAL_ACTIVE_ORDER = sc.active_order
REAL_CANCEL = sc.cancel
REAL_FINISH = shift.finish_close_shift
UID, ADMIN = 7, 1
TODAY = datetime.datetime.now().strftime('%d.%m.%Y')
MENU = 'MENU'
SENT_ADMIN = []


class Track:
    def __init__(self, tid, status='active', uid=UID, time=None, mileage='283000'):
        self.id, self.status, self.user_id = tid, status, uid
        self.time = time or TODAY
        self.mileage = mileage
        self.track, self.customer = 'Головнина 11 → Ольгинская 2', 'ООО Тест'


class Msg:
    def __init__(self, uid=UID):
        self.from_user = types.SimpleNamespace(id=uid)
        self.chat = types.SimpleNamespace(id=uid)
        self.sent = []

    async def answer(self, text, **kw):
        self.sent.append((text, kw))
        return None

    async def answer_photo(self, *a, **kw):
        self.sent.append(('photo', kw))


class Query:
    def __init__(self, uid=UID, data=''):
        self.from_user = types.SimpleNamespace(id=uid)
        self.message = Msg(uid)
        self.bot = Bot()
        self.data = data


class Bot:
    def __init__(self):
        self.sent = []

    async def send_message(self, chat_id, text, **kw):
        self.sent.append((chat_id, text, kw))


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

    async def reset_state(self, with_data=False):
        self.finished = True
        self._st = None

    def proxy(self):
        return _Proxy(self)


async def fake_menu(uid, db):
    return MENU


def run(coro):
    return asyncio.run(coro)


def _ret(value):
    async def _f(db, uid):
        return value
    return _f


def cbs(markup):
    return [b.callback_data for row in markup.inline_keyboard for b in row]


shift.choose_menu = fake_menu
shift_fuel.choose_menu = fake_menu
svc.choose_menu = fake_menu
waybill_send.existing = lambda *a, **k: None  # переопределим ниже


async def tracks_empty(db, uid):
    return []


async def tracks_active(db, uid):
    return [Track(24)]


dq.get_all_tracks_by_user_id = tracks_active

# --- 1.2: busy()/can_self_cancel() учитывают активный заказ в БД, даже если trip_status уже сброшен ---
trip_status.reset(UID)
assert run(trip_status.busy(None, UID)) is True  # заказ active, trip_status пуст
assert sc.can_self_cancel(UID, active=False) is True  # без флага — по trip_status можно
assert sc.can_self_cancel(UID) is True
assert run(sc.can_self_cancel_db(None, UID)) is False
trip_status.set_loading(UID)
dq.get_all_tracks_by_user_id = tracks_empty
assert run(trip_status.busy(None, UID)) is True  # шаг «На загрузке»
trip_status.reset(UID)
assert run(trip_status.busy(None, UID)) is False
assert run(sc.can_self_cancel_db(None, UID)) is True
dq.get_all_tracks_by_user_id = tracks_active

# --- 1.2: /smena при активном заказе не предлагает закрыть смену ---
shift.choose_menu = fake_menu
m = Msg()
run(shift.smena_cmd(m, State(), None))
assert 'Идёт заказ' in m.sent[-1][0] and 'Закрыть смену?' not in m.sent[-1][0], m.sent
# шаг заказа без активного заказа в БД — тоже нельзя
dq.get_all_tracks_by_user_id = tracks_empty
trip_status.set_loading(UID)
m = Msg()
run(shift.smena_cmd(m, State(), None))
assert 'Идёт заказ' in m.sent[-1][0], m.sent
trip_status.reset(UID)


async def rider_open(db, uid):
    return types.SimpleNamespace(status=True, username='Иван')


async def rider_closed(db, uid):
    return types.SimpleNamespace(status=False, username='Иван')


shift.get_rider_by_user_id = rider_open
m = Msg()
run(shift.smena_cmd(m, State(), None))
assert 'Закрыть смену?' in m.sent[-1][0] and 'close_shift' in cbs(m.sent[-1][1]['reply_markup']), m.sent
shift.get_rider_by_user_id = rider_closed
m = Msg()
run(shift.smena_cmd(m, State(), None))
assert 'Смена уже закрыта' in m.sent[-1][0], m.sent

# --- 1.2: старые кнопки «Закрыть смену»/«Да» и «Заправляли?» при активном заказе ---
dq.get_all_tracks_by_user_id = tracks_active
q = Query()
run(shift.ask_close_shift(q, State(), None))
assert 'Идёт заказ' in q.message.sent[-1][0] and 'Вы уверены' not in q.message.sent[-1][0], q.message.sent
q = Query()
run(shift_fuel.close_shift(q, State(), None))
assert 'Идёт заказ' in q.message.sent[-1][0] and 'Заправляли' not in q.message.sent[-1][0], q.message.sent
q, st = Query(), State()
run(shift_fuel.shift_fuel_no(q, st, None))
assert 'Идёт заказ' in q.message.sent[-1][0] and st._st is None, (q.message.sent, st._st)

# --- 1.2: res_close_shift при активном заказе не закрывает смену и сбрасывает шаг ---
UPD, WB, FIN = [], [], []


async def fake_update(db, uid, st):
    UPD.append((uid, st))


async def fake_waybill_close(message, mileage):
    WB.append(mileage)


async def fake_finish(message, state, db, bot, fact_text):
    FIN.append(fact_text)


shift.update_status = fake_update
shift.waybill_close = fake_waybill_close
shift.finish_close_shift = fake_finish
shift.get_all_tracks_by_user_id = tracks_active
import utils.odometer as odometer  # noqa: E402
ODOCALLS = []


async def fake_checked(message, state, prev):
    ODOCALLS.append(prev)
    return 283100


odometer.checked = fake_checked
odometer.today_prev = lambda uid, tracks: 283000
st = State('wait_close_shift')
m = Msg()
m.text = '283100'
run(shift.res_close_shift(m, st, None, Bot()))
assert st.finished and 'Идёт заказ' in m.sent[-1][0], (st.finished, m.sent)
assert not UPD and not WB and not FIN and not ODOCALLS, (UPD, WB, FIN, ODOCALLS)

# --- 1.3: закрытие смены без сегодняшних заказов: не падаем на zip(*[]), вчерашний заказ не трогаем ---
OLD = Track(23, status='unpay', time='01.01.2020', mileage='282000')
shift.get_all_tracks_by_user_id = _ret([OLD])
ZERO, CELLS, REFUEL, FUEL = [], [], [], []


async def _noop(*a, **k):
    return None


shift.write_zero_mileage = lambda tid, km: ZERO.append((tid, km))
import gs.gs as gsmod  # noqa: E402
gsmod.write_order_cells = lambda tid, cells: CELLS.append((tid, cells))
import handlers.user.refuel_full as rf  # noqa: E402
rf.save_refuel = _noop
import gs.fuel_balance as fb  # noqa: E402
fb.expected_fuel = lambda tid, end: (FUEL.append((tid, end)) or None)
dq.get_all_tracks_by_user_id = tracks_empty  # trip_status.busy — активных нет
UPD.clear()
WB.clear()
FIN.clear()
st = State('wait_close_shift')
m = Msg()
m.text = '283100'
run(shift.res_close_shift(m, st, None, Bot()))
assert UPD == [(UID, False)] and WB == [283100] and FIN == [None], (UPD, WB, FIN)
assert ZERO == [] and CELLS == [] and FUEL == [], (ZERO, CELLS, FUEL)
assert trip_status.get(UID) is None  # шаг сброшен

# --- 1.3: есть вчерашний и сегодняшний заказ: L/AE пишем только в сегодняшний ---
NEW = Track(24, status='unpay', mileage='283000')
shift.get_all_tracks_by_user_id = _ret([OLD, NEW])
ZERO.clear()
CELLS.clear()
UPD.clear()
WB.clear()
FIN.clear()
st = State('wait_close_shift')
m = Msg()
m.text = '283100'
run(shift.res_close_shift(m, st, None, Bot()))
assert ZERO == [('24', 100)] and CELLS and CELLS[0][0] == 24 and CELLS[0][1] == {'AE': 283100}, (ZERO, CELLS)
assert all(tid != 23 for tid, _ in ZERO) and UPD == [(UID, False)] and WB == [283100], (ZERO, UPD, WB)

# --- 1.2 (повторное «Открыть смену»): не плодит путевой лист; не-водитель не открывает ---
OPENED, EXISTING, FORSHIFT = [], [], []
shift.update_status = fake_update


async def _update_rec(db, uid, st):
    OPENED.append((uid, st))


shift.update_status = _update_rec


async def fake_existing(message, uid):
    EXISTING.append(uid)


async def fake_for_shift(message, uid, name):
    FORSHIFT.append((uid, name))


waybill_send.existing = fake_existing
shift.waybill_for = fake_for_shift
shift.choose_menu = fake_menu

# не-водитель
shift.get_rider_by_user_id = _ret(None)
q = Query()
run(shift.open_shift(q, State(), None, Bot()))
assert not OPENED and not FORSHIFT and 'не зарегистрированы' in q.message.sent[-1][0], (OPENED, q.message.sent)
# смена уже открыта — старой кнопкой: меню + тот же лист, без нового номера/уведомлений
shift.get_rider_by_user_id = rider_open
q = Query()
bot = Bot()
run(shift.open_shift(q, State(), None, bot))
assert not OPENED and not FORSHIFT and EXISTING == [UID], (OPENED, FORSHIFT, EXISTING)
assert 'Смена уже открыта' in q.message.sent[-1][0] and not bot.sent
# смена закрыта — открываем: один лист, уведомление админам (кроме себя), приветствие с меню
shift.get_rider_by_user_id = rider_closed
q = Query()
bot = Bot()
run(shift.open_shift(q, State(), None, bot))
assert OPENED == [(UID, True)] and FORSHIFT == [(UID, 'Иван')] and 'Смена открыта' in q.message.sent[-1][0]
assert sorted(a for a, _, _ in bot.sent) == [1, 2] and 'Открыл смену Иван' in bot.sent[0][1], bot.sent

# --- 1.2: «Назад» под подтверждением — меню по query.from_user, а не по query.message.from_user (бот, id=0) ---
MENU_UID = []
start_mod.choose_menu = lambda uid, db: _menu_rec(uid)


async def _menu_rec(uid):
    MENU_UID.append(uid)
    return MENU


q = Query(UID)
q.message.from_user = types.SimpleNamespace(id=0)  # в MAX у query.message.from_user — бот
st = State('wait_close_shift')
run(start_mod.back_menu_callback(q, st, None))
assert MENU_UID == [UID] and st.finished and q.message.sent[-1][0] == 'photo', (MENU_UID, st.finished, q.message.sent)

# --- 1.2: админское «Закрыть смену водителя» (shc_pick/shc_a_) не трогает смены с активным заказом ---
spec = importlib.util.spec_from_file_location('admin_shift_cancel', os.path.join(ROOT, 'handlers', 'admin', 'shift_cancel.py'))
asc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(asc)
asc.config = types.SimpleNamespace(admin=[ADMIN])
CANCEL = []


async def fake_cancel(db, dp, uid, why):
    CANCEL.append((uid, why))
    return 9


sc.cancel = fake_cancel
dq.get_rider_by_user_id = _ret(types.SimpleNamespace(status=True, username='Иван'))
sc.active_order = _ret(True)
q = Query(UID)
run(asc.me(q, None))
assert 'Идёт заказ' in q.message.sent[-1][0] and not CANCEL, (q.message.sent, CANCEL)
# водитель уже выехал (активного заказа нет, но шаг departed) — сам отменить нельзя
sc.active_order = _ret(False)
trip_status.set_departed(UID)
q = Query(UID)
run(asc.me(q, None))
assert 'уже выехали' in q.message.sent[-1][0] and not CANCEL, (q.message.sent, CANCEL)
trip_status.reset(UID)
# админ по кнопке: при активном заказе — отказ
sc.active_order = _ret(True)
q = Query(ADMIN, f'shc_a_{UID}')
run(asc.by_admin(q, None))
assert 'активный заказ' in q.message.sent[-1][0] and not CANCEL, (q.message.sent, CANCEL)
# shc_pick: водитель с активным заказом в список не попадает
async def fake_users(db):
    return [types.SimpleNamespace(user_id=7, username='Занят', status=True),
            types.SimpleNamespace(user_id=8, username='Свободен', status=True)]
dq.get_users = fake_users
async def _active_only_7(db, uid):
    return uid == 7
sc.active_order = _active_only_7
q = Query(ADMIN)
run(asc.pick(q, None))
kb = q.message.sent[-1][1]['reply_markup']
assert cbs(kb) == [f'shc_a_8', 'menu_close'] and 'Занят' in q.message.sent[-1][0], (cbs(kb), q.message.sent)
sc.active_order = _ret(True)
q = Query(ADMIN)
run(asc.pick(q, None))
assert 'нельзя' in q.message.sent[-1][0], q.message.sent

# --- 1.2: sc.cancel сама не закрывает смену при активном заказе ---
dq.get_all_tracks_by_user_id = tracks_active
dq.update_status = fake_update
UPD.clear()
sc.active_order = REAL_ACTIVE_ORDER  # active_order импортирует get_all_tracks_by_user_id из dq (уже подменён)
sc.cancel = REAL_CANCEL
assert run(sc.cancel(object(), None, UID, 'админ')) is False and not UPD, (UPD,)

# --- 1.2/4: закрытие смены кнопкой «топливо по датчику» (tank_level передаёт query.message: from_user — бот) ---
# uid берём из chat.id, иначе «Смена закрыта»/уведомление админам ушли бы на id бота
MENU_FIN = []


async def spy_menu(uid, db):
    MENU_FIN.append(uid)
    return MENU


shift.choose_menu = spy_menu
shift.get_rider_by_user_id = rider_open
shift.finish_close_shift = REAL_FINISH
import gs.day_total as day_total  # noqa: E402
day_total.add_today = lambda: None
_pkg = types.ModuleType('handlers.admin')
_pkg.__path__ = []
sys.modules.setdefault('handlers.admin', _pkg)
_dv = types.ModuleType('handlers.admin.day_view')


async def _no_report(bot, db=None, day=None):
    return False


_dv.finish_shift_report = _no_report
sys.modules['handlers.admin.day_view'] = _dv
m = Msg(UID)
m.from_user = types.SimpleNamespace(id=0)  # query.message.from_user — бот
bot = Bot()
st = State('wait_fuel_fact')
run(shift.finish_close_shift(m, st, None, bot, 'Топливо: ок'))
assert MENU_FIN == [UID] and st.finished and 'Смена закрыта' in m.sent[-1][0], (MENU_FIN, st.finished, m.sent)
assert sorted(a for a, _, _ in bot.sent) == [1, 2] and 'Закрыл смену Иван' in bot.sent[0][1], bot.sent

print('OK: смена↔активный заказ (busy/смена/Да/админ), пустой и вчерашний заказ при закрытии, повтор «Открыть смену», «Назад»')
