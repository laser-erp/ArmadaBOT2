"""11.12: «На загрузке» из старого сообщения больше не начинает заказ заново.
Случай: водитель жал кнопку полтора часа, она каждый раз просила одометр — казалось, что не работает.
Запуск: python tests/test_loading_guard.py"""
import asyncio
import os
import sys
import types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[], token='', GS_table='', GS_macros='', TOCHKA_JWT='x')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)

from handlers.user import start  # noqa: E402


class Track:
    def __init__(self, i, status='active'):
        self.id = i
        self.status = status


class DB:
    def __init__(self, tracks):
        self.tracks = tracks


class Msg:
    def __init__(self):
        self.sent = []

    async def answer(self, text, **kw):
        self.sent.append((text, kw))


class Query:
    def __init__(self, uid=5803525583):
        self.from_user = types.SimpleNamespace(id=uid)
        self.message = Msg()
        self.bot = None


class _Proxy:
    def __init__(self, st):
        self._st = st

    async def __aenter__(self):
        return self._st._data

    async def __aexit__(self, *a):
        return False


class State:
    def __init__(self, st=None, data=None):
        self._st, self._data = st, data or {}

    async def get_state(self):
        return self._st

    async def get_data(self):
        return dict(self._data)

    def proxy(self):
        return _Proxy(self)


async def fake_menu(uid, db):
    return 'МЕНЮ'


import utils.db_query as dq  # noqa: E402


async def fake_tracks(db, uid):
    return db.tracks


dq.get_all_tracks_by_user_id = fake_tracks
start.choose_menu = fake_menu
start.trip_status = types.SimpleNamespace(set_loading=lambda uid: None)
called = {'create': 0}


def fake_create():
    async def _c(*a, **kw):
        called['create'] += 1
    return _c


# 1. заказ уже идёт — нового не создаём, показываем, что нажимать
import handlers.user.new_order as new_order  # noqa: E402
new_order.create_order = fake_create()
q, st = Query(), State()
asyncio.run(start.loading(q, st, DB([Track(24)])))
text, kw = q.message.sent[0]
assert 'Заказ №24 уже создан' in text and 'Загрузился' in text, text
assert kw.get('reply_markup') == 'МЕНЮ'
assert called['create'] == 0

# 2. бот уже ждёт одометр — напоминаем цифру, а не спрашиваем заново
q2 = Query()
asyncio.run(start.loading(q2, State('wait_mileage_order', {'car_number': 'М277НО198'}), DB([Track(23, 'payment')])))
t2 = q2.message.sent[0][0]
assert 'Жду цифру одометра' in t2 and 'М277НО198' in t2, t2
assert called['create'] == 0

# 3. 15.12: одометр уже введён (ждём маршрут), а заявка есть → «На загрузке» берёт маршрут из заявки и создаёт заказ
import handlers.user.zayavka_link as zlink  # noqa: E402
import handlers.user.order_save as osave  # noqa: E402
zlink.current_for = lambda uid: ('20261214-182824-250', 'Юнтолово, Автобусная 5 → Металлострой, 5к48')
saved = {}


async def fake_save(message, state, db, route, user_id=None):
    saved['route'] = route
    saved['zv'] = (await state.get_data()).get('order_zv')
    saved['user_id'] = user_id


osave.save_order = fake_save
q3 = Query()
asyncio.run(start.loading(q3, State('mileage_to_track', {'car_number': 'М277НО198', 'mileage': '285367', 'count': '1'}),
                           DB([Track(23, 'payment')])))
t3 = q3.message.sent[0][0]
assert 'Маршрут из заявки' in t3 and 'Металлострой' in t3, t3
assert saved.get('zv') == '20261214-182824-250' and 'Металлострой' in saved.get('route', ''), saved
assert saved.get('user_id') == q3.from_user.id, saved  # 16.12: uid водителя, а не query.message.from_user (бот)
# 4. то же, но заявки нет → напоминаем ввести маршрут, одометр заново не спрашиваем
zlink.current_for = lambda uid: (None, None)
saved.clear()
q4 = Query()
asyncio.run(start.loading(q4, State('mileage_to_track', {'car_number': 'М277НО198', 'mileage': '285367', 'count': '1'}),
                           DB([Track(23, 'payment')])))
t4 = q4.message.sent[0][0]
assert 'Введите маршрут' in t4 and 'одометр' not in t4.lower(), t4
assert not saved, saved

print('ok: повторное «На загрузке» не создаёт второй заказ и не спрашивает одометр заново; '
      'из шага «введите маршрут» — подставляет маршрут из заявки (или напоминает ввести)')
