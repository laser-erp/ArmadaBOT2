"""16.12 (аудит 1.4): старые кнопки/шаги — «Завершить заказ» не угадывает заказ, «Без фото»/«Продолжаю рейс» не
закрывают/не меняют чужой/закрытый заказ, «Загрузился» без заказа и «Выехал» при идущем заказе, старая кнопка не
стирает вводимые замечания/одометр. Без сети/сервера. Запуск: python tests/test_driver_audit_buttons.py"""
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

from utils import bank_store, trip_status  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
trip_status.FILE = os.path.join(tempfile.mkdtemp(), 'ts.json')
trip_status._status = {}
os.chdir(tempfile.mkdtemp())  # files/<id>/ — во временной папке

import utils.db_query as dq  # noqa: E402
import utils.service as svc  # noqa: E402
from utils import unload_facts as uf  # noqa: E402
from handlers.user import (tracking, close_order, loaded, unload, unload_guard,  # noqa: E402
                           start as start_mod)
import handlers.user.zayavka_link as zlink  # noqa: E402
import handlers.user.zayavka_next as znext  # noqa: E402

UID = 7
MENU = types.SimpleNamespace(inline_keyboard=[])  # loaded.loaded вставляет в меню кнопку «Документы не дали»
REAL_ORDER_END = tracking.order_end
SENT = []
BOT_SENT, UPD, DOCS, STATUS, CANCEL = [], [], [], [], []


class Track:
    def __init__(self, tid, status='active', uid=UID, time='16.12.2026', mileage='283000'):
        self.id, self.status, self.user_id = tid, status, uid
        self.time, self.mileage = time, mileage
        self.track, self.customer = 'Головнина 11 → Ольгинская 2', 'ООО Тест'


class Msg:
    def __init__(self, uid=UID):
        self.from_user = types.SimpleNamespace(id=uid)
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
    def __init__(self, uid=UID, data=''):
        self.from_user = types.SimpleNamespace(id=uid)
        self.message = Msg(uid)
        self.bot = Bot()
        self.data = data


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

    async def update_data(self, **kw):
        self._data.update(kw)

    def proxy(self):
        return _Proxy(self)


def run(coro):
    return asyncio.run(coro)


def ret(value):
    async def _f(*a, **k):
        return value
    return _f


async def fake_menu(uid, db):
    return MENU


def cbs(markup):
    return [b.callback_data for row in markup.inline_keyboard for b in row]


# --- общие заглушки ---
svc.send_message = lambda uid, text, keyboard=None: SENT.append((uid, text, keyboard))
svc.choose_menu = fake_menu
tracking.choose_menu = fake_menu
tracking.update_tracking_status = lambda db, tid, st: _rec(STATUS, (tid, st))
tracking.write_document = lambda tid, doc: DOCS.append((tid, doc))
tracking.get_rider_by_user_id = ret(types.SimpleNamespace(username='Иван'))
unload_guard.choose_menu = fake_menu
unload.choose_menu = fake_menu
close_order.choose_menu = fake_menu
start_mod.choose_menu = fake_menu
loaded.order_fields = ret({'unload': 'Ольгинская дорога 2', 'unload_contact': 'Инна'})


async def _rec(lst, item):
    lst.append(item)
    return None


# активные/закрытые/чужие заказы
ACT = Track(901)
OLD = Track(900, status='unpay')
FOREIGN = Track(902, uid=999)
BY_ID = {t.id: t for t in (ACT, OLD, FOREIGN)}
ACTIVE = {'tracks': [ACT]}


async def tracks_by_user(db, uid):
    out = ACTIVE['tracks'] if uid == UID else []
    if uid == 999:
        out = [FOREIGN]
    return list(out)


async def track_by_id(db, tid):
    return BY_ID[int(tid)]


dq.get_all_tracks_by_user_id = tracks_by_user
dq.get_all_tracks_by_id = track_by_id
dq.get_rider_by_user_id = ret(types.SimpleNamespace(username='Иван'))
tracking.get_all_tracks_by_user_id = tracks_by_user
tracking.get_all_tracks_by_id = track_by_id
close_order.get_all_tracks_by_id = track_by_id


def mark_all(tid):
    d = datetime.datetime(2026, 12, 16, 14, 0)
    for code in ('arrive', 'unload_start', 'depart'):
        uf.mark(tid, code, d)
    uf.set_condition(tid, 'ok')
    uf.set_remarks(tid, '')


def reset_facts():
    bank_store.save('unload_facts', {})


# ============ A. block_close: чужой/закрытый заказ — отказ, а не пропуск в старый поток ============
reset_facts()
mark_all(900)  # даже если у закрытого заказа все шаги пройдены — он закрыт
for tid in ('900', '902'):
    q, st = Query(), State('wait_document', {'track_id': tid})
    assert run(unload_guard.block_close(q, None, st, track_id=tid)) is True
    assert 'уже закрыт' in q.message.sent[-1][0] and not st.finished, (tid, q.message.sent, st.finished)
# активный заказ 901 ещё не «Загрузился» → подсказка
q, st = Query(), State()
assert run(unload_guard.block_close(q, None, st, track_id='901')) is True
assert 'Закрыть заказ пока нельзя' in q.message.sent[-1][0] and not st.finished, q.message.sent
# все шаги выгрузки пройдены → закрывать можно (и это не отказ)
mark_all(901)
q, st = Query(), State()
assert run(unload_guard.block_close(q, None, st, track_id='901')) is False and not q.message.sent

# ============ B. unload._begin: в отказе состояние НЕ сбрасывается (введённые замечания/одометр целы) ============
reset_facts()
st = State('wait_unload_remarks', {'unload_track': 901, 'remark_draft': 'царапина'})
q = Query()
assert run(unload._begin(q, None, st, 'remarks')) is None
assert not st.finished and st._data.get('remark_draft') == 'царапина', (st.finished, st._data)
assert 'Пока рано' in q.message.sent[-1][0], q.message.sent
# шаг совпал → состояние сбрасывается, как и раньше
mark_all(900)
uf.set_remarks(900, '')  # remarks ещё не пройден
for c in ('arrive', 'unload_start', 'depart'):
    uf.mark(900, c, datetime.datetime(2026, 12, 16, 14, 0))
uf.set_condition(900, 'ok')
q = Query()
# у 900 шаг remarks — но он закрыт; проверим на активном 901
uf.mark(901, 'arrive', datetime.datetime(2026, 12, 16, 14, 0))
uf.mark(901, 'unload_start', datetime.datetime(2026, 12, 16, 14, 1))
uf.mark(901, 'depart', datetime.datetime(2026, 12, 16, 14, 2))
uf.set_condition(901, 'ok')
st = State('wait_unload_remarks', {'unload_track': 901})
q = Query()
assert run(unload._begin(q, None, st, 'remarks')) is not None and st.finished

# ============ C. document_no/document_yes: привязаны к заказу, старые/чужие не закрывают ============
reset_facts()
mark_all(901)
mark_all(900)
CANCEL.clear()


async def fake_order_end(query, state, db, bot, track_id=None):
    CANCEL.append(('order_end', str(track_id)))


tracking.order_end = fake_order_end
old_order_end = fake_order_end

# старая «Без фото» от закрытого/чужого заказа
for cb, tid in (('document_no_900', 900), ('document_no_902', 902)):
    q = Query(UID, cb)
    STATUS.clear()
    run(tracking.document(q, State('ask_document', {'track_id': str(tid)}), None))
    assert 'уже закрыт' in q.message.sent[-1][0] and not STATUS, (cb, q.message.sent, STATUS)
# старая кнопка без номера заказа и не в шаге документов — не закрывает текущий заказ
q = Query(UID, 'document_no')
STATUS.clear()
run(tracking.document(q, State('wait_mileage_order', {'track_id': '901'}), None))
assert 'Кнопка устарела' in q.message.sent[-1][0] and not STATUS, q.message.sent
# «Без фото» по активному готовому заказу (своему) — закрывает
q = Query(UID, 'document_no_901')
STATUS.clear()
DOCS.clear()
SENT.clear()
znext.order_closed = ret(None)
q.bot = Bot()
run(tracking.document(q, State('ask_document', {'track_id': '901'}), None))
assert STATUS == [(901, 'unpay')] and DOCS == [('901', 'Нет')], (STATUS, DOCS)
assert any('закончил' in t for _, t, _ in SENT) and any('завершён' in t for _, t, _ in SENT), SENT
assert 'Отправлено' in q.message.sent[-1][0]
# если фото уже приложены — «Без фото» не пишет «Нет», а закрывает как с документами (order_end)
os.makedirs('files/901', exist_ok=True)
open('files/901/photo.jpg', 'wb').write(b'x')
CANCEL.clear()
STATUS.clear()
q = Query(UID, 'document_no_901')
run(tracking.document(q, State('wait_document', {'track_id': '901'}), None))
assert CANCEL == [('order_end', '901')] and not STATUS, (CANCEL, STATUS)
# «Прикрепить фото» по своему активному заказу: шаг wait_document и track_id в состоянии
q = Query(UID, 'document_yes_901')
st = State('ask_document', {'track_id': '901'})
run(tracking.document(q, st, None))
assert st._st == 'wait_document' and st._data.get('track_id') == '901' and 'Загрузите прикрепление' in q.message.sent[-1][0]
# старая «Прикрепить фото» без номера, но в шаге документов — по состоянию
q = Query(UID, 'document_yes')
st = State('ask_document', {'track_id': '901'})
run(tracking.document(q, st, None))
assert st._st == 'wait_document' and st._data.get('track_id') == '901'
tracking.order_end = REAL_ORDER_END
tracking.create_folder = lambda tid: 'FOLDER'  # Диск в тесте не нужен
tracking.upload_file = lambda path, fid: None
if os.path.exists('files/901/photo.jpg'):
    os.remove('files/901/photo.jpg')  # чтобы «Завершить заказ» не отправлял файлы админам

# ============ D. order_end: не угадывает заказ, не закрывает закрытый/чужой ============
# старая кнопка «Завершить заказ» (end_order без номера) в шаге ввода одометра — не закрывает заказ в обход
STATUS.clear()
q = Query(UID, 'end_order')
st = State('wait_mileage_order', {'track_id': '901'})
q.bot = Bot()
run(tracking.order_end(q, st, None, q.bot))
assert 'Кнопка устарела' in q.message.sent[-1][0] and not STATUS and not st.finished, (q.message.sent, STATUS)
# явный закрытый/чужой заказ
for cb in ('end_order_900', 'end_order_902'):
    STATUS.clear()
    q = Query(UID, cb)
    q.bot = Bot()
    run(tracking.order_end(q, State('wait_document', {'track_id': '900'}), None, q.bot))
    assert 'уже закрыт' in q.message.sent[-1][0] and not STATUS, (cb, q.message.sent, STATUS)
# явный свой активный заказ (все шаги пройдены) — закрывается
STATUS.clear()
DOCS.clear()
SENT.clear()
CANCEL.clear()
import utils.order_marks as om  # noqa: E402
om.get = lambda tid, key: True
znext.order_closed = ret(None)
q = Query(UID, 'end_order_901')
q.bot = Bot()
st = State('wait_document', {'track_id': '901'})
run(tracking.order_end(q, st, None, q.bot))
assert st.finished and STATUS == [(901, 'unpay')] and DOCS and 'мы закончили' in q.message.sent[-1][0], (st.finished, STATUS, DOCS, q.message.sent)
assert any('закончил' in t for _, t, _ in SENT), SENT

# ============ E. update_track/edit_track: закрытый/чужой маршрут не меняется ============
EDIT = []
close_order.track_edit = lambda tid, text: EDIT.append(('edit', tid, text))
close_order.update_track_by_marshrut = lambda db, tid, text: _rec(EDIT, ('db', tid, text))
for cb in ('yes_track_900', 'yes_track_902'):
    q = Query(UID, cb)
    st = State()
    run(close_order.update_track(q, st, None))
    assert 'не меняю' in q.message.sent[-1][0] and st._st is None, (cb, q.message.sent)
q = Query(UID, 'yes_track_901')
st = State()
run(close_order.update_track(q, st, None))
assert st._st == 'edit_track' and st._data.get('id') == '901', (st._st, st._data)
# edit_track по закрытому заказу не пишет
m = Msg()
m.text = 'продолжаю'
EDIT.clear()
run(close_order.edit_track(m, State('edit_track', {'id': '900'}), None))
assert 'не меняю' in m.sent[-1][0] and not EDIT, (m.sent, EDIT)
run(close_order.edit_track(m, State('edit_track', {'id': '901'}), None))
assert EDIT and EDIT[0][0] == 'edit' and EDIT[1][1] == 901, EDIT

# ============ F. loaded: без активного заказа — «Открытого заказа нет», статус не меняем ============
reset_facts()
trip_status.reset(UID)
ACTIVE['tracks'] = []
q = Query()
q.bot = Bot()
run(loaded.loaded(q, None))
assert 'Открытого заказа нет' in q.message.sent[-1][0] and trip_status.get(UID) is None and not q.bot.sent, (q.message.sent, trip_status.get(UID), q.bot.sent)
# идёт выгрузка: старая «Загрузился» не откатывает статус и не шлёт админам
ACTIVE['tracks'] = [ACT]
uf.mark(901, 'arrive', datetime.datetime(2026, 12, 16, 14, 0))
trip_status.set_unload(UID)
q = Query()
q.bot = Bot()
run(loaded.loaded(q, None))
assert 'уже отмечен' in q.message.sent[-1][0] and trip_status.get(UID) == 'unload' and not q.bot.sent, (q.message.sent, trip_status.get(UID), q.bot.sent)
# обычный «Загрузился»: статус loaded, админам один раз
NEW = Track(903)
ACTIVE['tracks'] = [NEW]
BY_ID[903] = NEW
trip_status.reset(UID)
reset_facts()
q = Query()
q.bot = Bot()
run(loaded.loaded(q, None))
assert trip_status.get(UID) == 'loaded' and len(q.bot.sent) == 2 and all('загрузился' in t for _, t, _ in q.bot.sent), (trip_status.get(UID), q.bot.sent)
q2 = Query()
q2.bot = Bot()
run(loaded.loaded(q2, None))
assert trip_status.get(UID) == 'loaded' and not q2.bot.sent  # повтор — без дублей
ACTIVE['tracks'] = [ACT]

# ============ G. departed: смена открыта, заказ уже идёт — не откатываем, админам без дублей ============
start_mod.get_rider_by_user_id = ret(types.SimpleNamespace(status=True, username='Иван'))
start_mod.eto_ok = ret(True)
zlink.departed_info = lambda uid: ('📋 Заказ: Ольгинская 2', ' · заказ 16.12 13:00')
reset_facts()
trip_status.reset(UID)
# смена закрыта — «Выехал» не отмечаем
start_mod.get_rider_by_user_id = ret(types.SimpleNamespace(status=False, username='Иван'))
q = Query()
q.bot = Bot()
run(start_mod.departed(q, State(), None))
assert 'Сначала откройте смену' in q.message.sent[-1][0] and trip_status.get(UID) is None and not q.bot.sent
start_mod.get_rider_by_user_id = ret(types.SimpleNamespace(status=True, username='Иван'))
# активный заказ уже «Загрузился» — старый «Выехал» не откатывает статус в departed
trip_status.set_loaded(UID)
q = Query()
q.bot = Bot()
run(start_mod.departed(q, State(), None))
assert 'уже идёт' in q.message.sent[-1][0] and trip_status.get(UID) == 'loaded' and not q.bot.sent, (q.message.sent, trip_status.get(UID), q.bot.sent)
# нормальный «Выехал»: статус departed, админам один раз; повтор — без дубля
ACTIVE['tracks'] = []
trip_status.reset(UID)
q = Query()
q.bot = Bot()
run(start_mod.departed(q, State(), None))
assert trip_status.get(UID) == 'departed' and len(q.bot.sent) == 2 and all('едет на загрузку' in t for _, t, _ in q.bot.sent), (trip_status.get(UID), q.bot.sent)
q2 = Query()
q2.bot = Bot()
run(start_mod.departed(q2, State(), None))
assert trip_status.get(UID) == 'departed' and not q2.bot.sent, q2.bot.sent

print('OK: старые кнопки/шаги не закрывают чужой/закрытый заказ и не стирают ввод; «Загрузился»/«Выехал» без откатов и дублей')
