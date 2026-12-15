"""15.12: шаги факта разгрузки в меню и у водителя — строгий порядок, повторные/старые кнопки, «Закрыть заказ»
только после всех шагов, уведомления админам, выбор меню. Без сети/сервера. Запуск: python tests/test_unload_flow.py"""
import asyncio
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
# aiogram/sqlalchemy есть — иначе тест не запустится (как остальные тесты обработчиков)
from utils import bank_store, trip_status  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
trip_status.FILE = os.path.join(tempfile.mkdtemp(), 'ts.json')
trip_status._status = {}

import utils.db_query as dq  # noqa: E402
import utils.service as svc  # noqa: E402
from handlers.user import loaded as loaded_mod, unload, unload_guard  # noqa: E402
from handlers.user import trip_time  # noqa: E402
from utils import unload_facts as uf, unload_text as ut  # noqa: E402
from keyboard.key_user import main_menu_close_order  # noqa: E402

D = datetime.datetime
TID, UID = 24, 7
MENU = types.SimpleNamespace(inline_keyboard=[])
ASKS, NOTICES = [], []


class Track:
    def __init__(self, tid=TID, status='active'):
        self.id, self.status = tid, status
        self.track, self.time, self.customer = 'Головнина 11 → Ольгинская 2', '15.12.2026', 'ИП Мирончук'


class Msg:
    def __init__(self):
        self.sent = []

    async def answer(self, text, **kw):
        self.sent.append((text, kw))
        return self

    async def edit_text(self, text, **kw):
        self.sent.append((text, kw))
        return self


class Bot:
    def __init__(self):
        self.sent = []

    async def send_message(self, chat_id, text, **kw):
        self.sent.append((chat_id, text))


class Query:
    def __init__(self, data='', uid=UID):
        self.data = data
        self.from_user = types.SimpleNamespace(id=uid)
        self.message = Msg()
        self.bot = Bot()


class MsgIn:
    def __init__(self, text, uid=UID):
        self.text = text
        self.from_user = types.SimpleNamespace(id=uid)
        self.bot = Bot()
        self.sent = []

    async def answer(self, text, **kw):
        self.sent.append((text, kw))
        return self


class State:
    def __init__(self):
        self._st, self._data = None, {}

    async def finish(self):
        self._st, self._data = None, {}

    async def set_state(self, st):
        self._st = st

    async def update_data(self, **kw):
        self._data.update(kw)

    async def get_data(self):
        return dict(self._data)


async def fake_menu(uid, db):
    return MENU


async def fake_track(db, uid):
    return db.track


async def fake_ask(message, ref, which):
    ASKS.append((str(ref), which))


async def fake_notify(bot, text):
    NOTICES.append(text)


async def fake_name(db, uid):
    return 'Иван'


async def fake_order_fields(uid, track):
    return {'unload': 'Ольгинская дорога 2', 'unload_contact': 'Инна'}


async def fake_rider(db, uid):
    return types.SimpleNamespace(username='Иван')


async def fake_tracks(db, uid):
    return [db.track]


async def fake_cars(db):
    return []


async def fake_current(uid, now):
    return (None, None)


loaded_mod._track = fake_track
loaded_mod.order_fields = fake_order_fields
unload.choose_menu = fake_menu
unload.notify = fake_notify
unload.rider_name = fake_name
unload._meta = lambda track: {'route': 'Головнина 11 → Ольгинская 2', 'order_date': '15.12.2026',
                              'customer': 'ИП Мирончук'}
unload_guard.choose_menu = fake_menu
trip_time.ask = fake_ask
REAL_CHOOSE_MENU = svc.choose_menu
svc.choose_menu = fake_menu
dq.get_rider_by_user_id = fake_rider
dq.get_all_tracks_by_user_id = fake_tracks
dq.get_all_car = fake_cars
import utils.zayavka_queue as zq  # noqa: E402
zq.current = lambda uid, now: (None, None)

DB = types.SimpleNamespace(track=Track())
TIMES = [D(2026, 12, 15, 14, 20), D(2026, 12, 15, 14, 35), D(2026, 12, 15, 15, 40), D(2026, 12, 15, 16, 0),
         D(2026, 12, 15, 16, 10), D(2026, 12, 15, 17, 0)]
_CLOCK = {'i': 0}


def _now(when=None):
    if when:
        return when
    val = TIMES[_CLOCK['i'] % len(TIMES)]
    _CLOCK['i'] += 1
    return val


uf._now = _now


def cbs(markup):
    return [b.callback_data for row in markup.inline_keyboard for b in row]


def run(coro):
    return asyncio.run(coro)



def test_unload_flow():
    bank_store.BASE = tempfile.mkdtemp()
    trip_status.FILE = os.path.join(tempfile.mkdtemp(), 'ts.json')
    trip_status._status.clear()
    _CLOCK['i'] = 0
    ASKS.clear()
    NOTICES.clear()
    MENU.inline_keyboard.clear()
    loaded_mod._track = fake_track
    loaded_mod.order_fields = fake_order_fields
    unload.choose_menu = fake_menu
    unload.notify = fake_notify
    unload.rider_name = fake_name
    unload._meta = lambda track: {'route': 'Головнина 11 → Ольгинская 2', 'order_date': '15.12.2026',
                                  'customer': 'ИП Мирончук'}
    unload_guard.choose_menu = fake_menu
    trip_time.ask = fake_ask
    svc.choose_menu = fake_menu
    svc.get_all_tracks_by_user_id = fake_tracks
    svc.get_all_car = fake_cars
    zq.current = lambda uid, now: (None, None)
    # 1. меню: до «Загрузился» — «Загрузился»; после — только следующий шаг; в конце — «Закрыть заказ»
    assert cbs(main_menu_close_order(loaded=False)) == ['loaded', 'order_info']
    assert cbs(main_menu_close_order(loaded=True)) == ['cancel_order', 'order_info']  # старый вызов — как раньше
    for code, label, cb in uf.STEPS:
        m = main_menu_close_order(loaded=True, step=code)
        assert cbs(m) == [cb, 'order_info'] and m.inline_keyboard[0][0].text == label, (code, cbs(m))
    assert cbs(main_menu_close_order(loaded=True, step='close')) == ['cancel_order', 'order_info']

    # 2. до «Загрузился»: шаги выгрузки и закрытие не запускаются
    trip_status.reset(UID)
    q = Query()
    run(unload.arrive(q, DB, State()))
    assert 'Загрузился' in q.message.sent[0][0] and not uf.get(TID) and not ASKS
    q = Query()
    assert run(unload_guard.block_close(q, DB, State(), track_id=str(TID))) is True
    assert 'Загрузился' in q.message.sent[0][0] and q.message.sent[0][1]['reply_markup'] is MENU

    # 3. «Загрузился» → прибыл на выгрузку: время, подтверждение, уведомление, следующий шаг в меню
    trip_status.set_loaded(UID)
    q = Query()
    run(unload.arrive(q, DB, State()))
    assert ASKS[-1] == (str(TID), 'u_arrive')
    assert uf.get(TID)['arrive_date'] == '2026-12-15' and uf.get(TID)['arrive_time'] == '14:20'
    assert uf.get(TID)['driver_id'] == UID and uf.get(TID)['route'] == 'Головнина 11 → Ольгинская 2'
    assert trip_status.get(UID) == 'unload'
    assert NOTICES[-1] == ut.notice_arrive('Иван', Track())
    assert 'Выгружают' in q.message.sent[-1][0] and q.message.sent[-1][1]['reply_markup'] is MENU

    # 4. повторное нажатие «Прибыл» — не застревать, подсказать «Выгружают», время не переписать
    old = uf.get(TID)['arrive_time']
    q = Query()
    run(unload.arrive(q, DB, State()))
    assert 'уже отмечен' in q.message.sent[0][0] and 'Выгружают' in q.message.sent[0][0]
    assert uf.get(TID)['arrive_time'] == old and len(ASKS) == 1 and len(NOTICES) == 1

    # 5. рано нажали «Состояние груза» — подсказка, что сначала «Выгружают»
    q = Query()
    run(unload.cargo_ask(q, DB, State()))
    assert 'Пока рано' in q.message.sent[0][0] and 'Выгружают' in q.message.sent[0][0]

    # 6. «Закрыть заказ» раньше шагов выгрузки — нельзя: подсказка + меню, состояние шага не меняется
    q = Query()
    assert run(unload_guard.block_close(q, DB, State(), track_id=str(TID))) is True
    assert 'Закрыть заказ пока нельзя' in q.message.sent[0][0] and 'Выгружают' in q.message.sent[0][0]
    assert q.message.sent[0][1]['reply_markup'] is MENU and uf.next_step(TID) == 'unload_start'

    # 7. «Выгружают» → «Убытие» → «Состояние груза» → замечания → «Закрыть заказ»
    q = Query()
    run(unload.unload_start(q, DB, State()))
    assert ASKS[-1] == (str(TID), 'u_start') and uf.get(TID)['unload_start_time'] == '14:35'
    assert trip_status.get(UID) == 'unloading' and NOTICES[-1] == ut.notice_start('Иван', Track())
    assert 'Убытие' in q.message.sent[-1][0]
    q = Query()
    run(unload.depart(q, DB, State()))
    assert ASKS[-1] == (str(TID), 'u_depart') and uf.get(TID)['depart_time'] == '15:40'
    assert trip_status.get(UID) == 'unload_departed' and NOTICES[-1] == ut.notice_depart('Иван', Track())
    assert 'Состояние груза' in q.message.sent[-1][0]

    q = Query()
    run(unload.cargo_ask(q, DB, State()))
    kb = q.message.sent[-1][1]['reply_markup']
    assert cbs(kb) == ['uc_ok', 'uc_damaged', 'uc_partial', 'uc_rejected']
    assert [b.text for row in kb.inline_keyboard for b in row] == ['Без повреждений', 'Повреждён',
                                                                  'Частично повреждён', 'Не принят']
    q = Query('uc_partial')
    run(unload.cargo_set(q, DB, State()))
    assert uf.get(TID)['cargo_condition'] == 'Частично повреждён' and trip_status.get(UID) == 'cargo'
    assert NOTICES[-1] == ut.notice_condition('Иван', Track())
    assert 'Замечания' in q.message.sent[-1][0] and q.message.sent[-1][1]['reply_markup'] is MENU
    q = Query('uc_ok')  # повтор уже пройденного шага — выбор не меняется
    run(unload.cargo_set(q, DB, State()))
    assert 'уже отмечен' in q.message.sent[0][0] and uf.get(TID)['cargo_condition'] == 'Частично повреждён'

    st = State()
    q = Query()
    run(unload.remarks_ask(q, DB, st))
    assert st._st == unload.REMARKS_STATE and st._data.get('unload_track') == TID
    assert cbs(q.message.sent[-1][1]['reply_markup']) == ['unload_remarks_none']
    msg = MsgIn('  Царапина\nна двери  ')
    run(unload.remarks_text(msg, st, DB))
    assert uf.get(TID)['remarks'] == 'Царапина на двери' and uf.next_step(TID) == 'close'
    assert trip_status.get(UID) == 'unload_done' and st._st is None
    assert NOTICES[-1] == ut.notice_final('Иван', Track()) and 'Замечания: Царапина на двери' in NOTICES[-1]
    assert 'Закрыть заказ' in msg.sent[-1][0] and msg.sent[-1][1]['reply_markup'] is MENU

    # 8. после всех шагов закрытие разрешено (защита не мешает)
    q = Query()
    assert run(unload_guard.block_close(q, DB, State(), track_id=str(TID))) is False and not q.message.sent

    # 9. «Нет замечаний» кнопкой (отдельный заказ): remarks = «Нет замечаний»
    T2 = Track(50)
    DB2 = types.SimpleNamespace(track=T2)
    trip_status.reset(UID)
    trip_status.set_loaded(UID)
    run(unload.arrive(Query(), DB2, State()))
    run(unload.unload_start(Query(), DB2, State()))
    run(unload.depart(Query(), DB2, State()))
    run(unload.cargo_set(Query('uc_ok'), DB2, State()))
    st = State()
    run(unload.remarks_ask(Query(), DB2, st))
    run(unload.remarks_none(Query('unload_remarks_none'), DB2, st))
    assert uf.get(50)['remarks'] == 'Нет замечаний' and uf.next_step(50) == 'close' and st._st is None
    assert 'Замечания: Нет замечаний' in NOTICES[-1]

    # 10. «Загрузился» из старого сообщения: пока шаги выгрузки идут — подсказка, статус не сбрасывается
    T3 = Track(60)
    DB3 = types.SimpleNamespace(track=T3)
    trip_status.reset(UID)
    trip_status.set_loaded(UID)
    q3 = Query()
    run(loaded_mod.loaded(q3, DB3))
    assert 'Прибыл на выгрузку' in q3.message.sent[-1][0]  # адрес выгрузки + подсказка
    uf.mark(60, 'arrive', D(2026, 12, 15, 16, 0))
    trip_status.set_unload(UID)
    q3 = Query()
    run(loaded_mod.loaded(q3, DB3))
    assert '«📦 Загрузился» уже отмечен' in q3.message.sent[-1][0] and 'Выгружают' in q3.message.sent[-1][0]
    assert trip_status.get(UID) == 'unload' and not ASKS[-1][0] == '60'

    # 11. choose_menu показывает только следующий шаг (и «Закрыть заказ» в конце)
    class FakeRider:
        status = True


    async def fake_rider2(db, uid):
        return FakeRider()


    svc.get_rider_by_user_id = fake_rider2
    svc.get_all_tracks_by_user_id = fake_tracks
    svc.get_all_car = fake_cars
    track = Track(70)
    DB4 = types.SimpleNamespace(track=track, track_obj=None)
    trip_status.reset(UID)
    assert cbs(run(REAL_CHOOSE_MENU(UID, DB4))) == ['loaded', 'order_info']
    trip_status.set_loaded(UID)
    assert cbs(run(REAL_CHOOSE_MENU(UID, DB4))) == ['unload_arrive', 'order_info']
    uf.mark(70, 'arrive', D(2026, 12, 15, 10, 0))
    assert cbs(run(REAL_CHOOSE_MENU(UID, DB4))) == ['unload_start', 'order_info']
    uf.mark(70, 'unload_start', D(2026, 12, 15, 10, 10))
    uf.mark(70, 'depart', D(2026, 12, 15, 11, 0))
    assert cbs(run(REAL_CHOOSE_MENU(UID, DB4))) == ['unload_cargo', 'order_info']
    uf.set_condition(70, 'ok')
    assert cbs(run(REAL_CHOOSE_MENU(UID, DB4))) == ['unload_remarks', 'order_info']
    uf.set_remarks(70, '')
    assert cbs(run(REAL_CHOOSE_MENU(UID, DB4))) == ['cancel_order', 'order_info']

    print('OK: шаги разгрузки идут по порядку, старые кнопки подсказывают следующий шаг, закрытие — после всех шагов')


if __name__ == '__main__':
    test_unload_flow()
