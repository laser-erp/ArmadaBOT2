"""15.12: подтверждение времени разгрузки — «✅ Верно», ±30/15 мин, «✏️ Поправить» вводом времени, уведомление
админам о поправке; загрузка/окончание (utils/trip_times) работают как раньше. Запуск: python tests/test_unload_time.py"""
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
from utils import bank_store  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
from utils import trip_times as tt, unload_facts as uf  # noqa: E402
from handlers.user import trip_time, unload  # noqa: E402

D = datetime.datetime
NOTICES = []


async def fake_notify(bot, text):
    NOTICES.append(text)


async def fake_name(db, uid):
    return 'Иван'


unload.notify = fake_notify
unload.rider_name = fake_name


class Msg:
    def __init__(self):
        self.sent = []

    async def answer(self, text, **kw):
        self.sent.append((text, kw))
        return self

    async def edit_text(self, text, **kw):
        self.sent.append((text, kw))
        return self


class Query:
    def __init__(self, data):
        self.data = data
        self.from_user = types.SimpleNamespace(id=7)
        self.message = Msg()
        self.bot = types.SimpleNamespace()


class InMsg:
    def __init__(self, text):
        self.text = text
        self.from_user = types.SimpleNamespace(id=7)
        self.bot = types.SimpleNamespace()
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


def run(coro):
    return asyncio.run(coro)


def cbs(m):
    return [b.callback_data for row in m.inline_keyboard for b in row]



def test_unload_time():
    bank_store.BASE = tempfile.mkdtemp()
    NOTICES.clear()
    unload.notify = fake_notify
    unload.rider_name = fake_name
    # 1. кнопки: у времени выгрузки есть «Поправить», у загрузки/окончания — как раньше
    m = trip_time.markup('24', 'u_arrive')
    assert cbs(m)[:5] == ['tt_ua_24_ok', 'tt_ua_24_-30', 'tt_ua_24_-15', 'tt_ua_24_15', 'tt_ua_24_30']
    assert cbs(m)[-1] == 'tt_ua_24_edit' and cbs(m)[-1:] == ['tt_ua_24_edit']
    assert cbs(trip_time.markup('u7', 'arrive')) == ['tt_a_u7_ok', 'tt_a_u7_-30', 'tt_a_u7_-15', 'tt_a_u7_15', 'tt_a_u7_30']
    assert cbs(trip_time.markup('20', 'finish')) == ['tt_f_20_ok', 'tt_f_20_-30', 'tt_f_20_-15', 'tt_f_20_15', 'tt_f_20_30']

    # 2. ±минуты: время выгрузки сдвигается, дата тоже; админам — уведомление о поправке
    uf.mark(24, 'arrive', D(2026, 12, 15, 14, 20))
    assert '15.12.2026 14:20' in trip_time.text('24', 'u_arrive')
    q = Query('tt_ua_24_-30')
    run(trip_time.press(q, State(), None))
    assert uf.get(24)['arrive_time'] == '13:50' and uf.get(24)['arrive_date'] == '2026-12-15'
    assert '13:50' in q.message.sent[-1][0] and 'tt_ua_24_edit' in cbs(q.message.sent[-1][1]['reply_markup'])
    assert len(NOTICES) == 1 and 'время поправлено' in NOTICES[0] and '13:50' in NOTICES[0]
    q = Query('tt_ua_24_30')
    run(trip_time.press(q, State(), None))
    assert uf.get(24)['arrive_time'] == '14:20' and '14:20' in NOTICES[-1]
    q = Query('tt_ua_24_ok')
    run(trip_time.press(q, State(), None))
    assert q.message.sent[-1][0].endswith('✅') and '14:20' in q.message.sent[-1][0]
    assert len(NOTICES) == 2  # «Верно» — не поправка, лишнего сообщения нет

    # 3. «✏️ Поправить»: ввод времени вручную (14:20 / 15.12 14:20 / 15.12.2026 14:20)
    st = State()
    q = Query('tt_ua_24_edit')
    run(trip_time.press(q, st, None))
    assert st._st == trip_time.EDIT_STATE and st._data == {'unload_ref': '24', 'unload_which': 'u_arrive'}
    assert 'напишите время' in q.message.sent[-1][0].lower()
    msg = InMsg('не время')
    run(trip_time.edit_time(msg, st, None))
    assert 'Не понял время' in msg.sent[-1][0] and st._st == trip_time.EDIT_STATE  # ждём дальше
    msg = InMsg('14.12 23:45')
    run(trip_time.edit_time(msg, st, None))
    assert st._st is None and uf.get(24)['arrive_date'] == '2026-12-14' and uf.get(24)['arrive_time'] == '23:45'
    assert '14.12.2026 23:45' in msg.sent[-1][0] and 'время поправлено' in NOTICES[-1] and '23:45' in NOTICES[-1]
    msg = InMsg('15.12 14:20')
    run(trip_time.edit_time(msg, st, None))  # шаг уже закончен — ничего не пишем
    assert uf.get(24)['arrive_time'] == '23:45'

    # 4. загрузка/окончание (trip_times) — по-старому, без «Поправить» и без уведомлений
    ref = tt.arrive(7, D(2026, 12, 15, 9, 55))
    assert ref == 'u7'
    q = Query('tt_a_u7_-15')
    run(trip_time.press(q, State(), None))
    assert tt.get('u7')['arrive'] == '2026-12-15T09:40' and '09:40' in q.message.sent[-1][0]
    q = Query('tt_a_u7_ok')
    run(trip_time.press(q, State(), None))
    assert q.message.sent[-1][0].endswith('✅')
    ref = tt.finish(7, 20, D(2026, 12, 15, 17, 40))
    q = Query('tt_f_20_ok')
    run(trip_time.press(q, State(), None))
    assert q.message.sent[-1][0].endswith('✅') and tt.get(20)['finish'] == '2026-12-15T17:40'
    assert len(NOTICES) == 3  # новых поправок по загрузке/окончанию нет

    print('OK: подтверждение и поправка времени разгрузки, ручной ввод, старые tt_ для загрузки/окончания')


if __name__ == '__main__':
    test_unload_time()
