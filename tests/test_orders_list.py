"""1.12: «📦 Заказы» — список последних заказов и карточка с кнопками. Без сети и базы.
Запуск: python tests/test_orders_list.py"""
import asyncio
import os
import sys
import types
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from handlers.admin import orders_list as ol  # noqa: E402
from utils import zayavka_queue as zq, bank_store, bank_docs  # noqa: E402
from utils import pochta_otpravka as po  # noqa: E402
import utils.db_query as dq  # noqa: E402

T = lambda i, st='unpay', d='01.12.2026', ts='': types.SimpleNamespace(id=i, time=d, status=st, track='СПб → Колпино', customer='', time_start=ts)  # noqa: E731
TR = [T(10, d='24.11.2026'), T(16, ts='01.12.2026 09:29'), T(17, ts='01.12.2026 12:37'), T(18, 'active', '30.11.2026', '30.11.2026 15:00')]


async def all_tracks(db):
    return TR


async def by_id(db, i):
    return next(t for t in TR if t.id == i)
dq.get_all_tracks, dq.get_all_tracks_by_id = all_tracks, by_id
zq.for_track = lambda tid, driver=False: (None, {'fields': {'customer': 'ООО «Ракета»'}} if tid == 17 else None)
zq.customer_name = lambda f: f.get('customer', '')
bank_store.load = lambda n: {bank_docs.key_for(track_id=17): {'bill': 'B', 'bill_no': 81, 'act': 'A'}}
po.ready = lambda: True
po.letter = lambda n: {'track': '80204028171018'} if n == 'armada-17' else {}

import handlers.admin.orders_ahead as oa  # noqa: E402
oa.sheet_names = lambda: {'10': 'Общество с ограниченной ответственностью «ТДК»'}
oa.ahead = lambda now=None: [('z1', {'fields': {'date': '02.12.2026', 'time': '11:00', 'customer': 'ООО «ГЕОТЕХНОЛОГИЯ СПБ»'}})]
zq.when = lambda m: '02.12.2026 11:00'
OUT = []


class Msg:
    def get_args(self):
        return '17'

    async def answer(self, text, reply_markup=None):
        OUT.append((text, reply_markup))

    async def edit_text(self, text, reply_markup=None):
        OUT.append(('EDIT', text, reply_markup))


asyncio.run(ol.show_list(Msg(), None))
text, m = OUT[-1]
data = [b.callback_data for row in m.inline_keyboard for b in row]
# 7.12: сверху «🔎 Фильтр» и «🔙 Назад», затем «❗ Требуют действий», дальше заказы (по 8)
assert data[:7] == ['zf', 'menu_close', 'zl_0_1', 'oz_z1', 'oc_16', 'oc_17', 'oc_18'], data  # дни по убыванию, ранние сверху
assert '🚚 в пути' in text
labels = [b.text for row in m.inline_keyboard for b in row][3:]
assert 'Ракета' in labels[2] and '01.12 ·' in labels[2] and 'ГЕОТЕХ' in labels[0] and '02.12' in labels[0], labels

asyncio.run(ol.card_cmd(Msg(), None))
text, m = OUT[-1]
assert 'Заказ №17' in text and 'Ракета' in text and '№81 и акт' in text and '80204028171018' in text, text
data = [b.callback_data for row in m.inline_keyboard for b in row]
assert 'conorder_17' in data and 'oed_17' in data and 'oeo_17' in data and 'pl_17' in data and data[-1] == 'orders_back', data
from keyboard.key_admin import admin_menu  # noqa: E402
assert 'orders_list' in [b.callback_data for row in admin_menu().inline_keyboard for b in row]
print('OK')
assert any('№10' in x and 'ООО «ТДК»' in x for x in labels), labels  # старый заказ — заказчик из основной таблицы
asyncio.run(ol.card_btn(types.SimpleNamespace(message=Msg(), data='oc_17'), None))
assert OUT[-1][0] == 'EDIT' and 'Заказ №17' in OUT[-1][1], OUT[-1]
assert OUT[-1][2].inline_keyboard[-1][0].callback_data == 'orders_back'


async def _nodata():
    return {}
asyncio.run(ol.back_btn(types.SimpleNamespace(message=Msg()), None, types.SimpleNamespace(get_data=_nodata)))
assert OUT[-1][0] == 'EDIT' and OUT[-1][1].startswith('📦 Заказы'), OUT[-1]
print('OK back')

# 2.12: 🔎 фильтр — ноябрь, машина, водитель
from handlers.admin import orders_filter as of  # noqa: E402
oa.sheet_cars = lambda: {'10': 'М277НО198', '16': 'М277НО198', '17': 'В001ОР78', '18': 'М277НО198'}
TR.append(T(19, d='20.11.2026'))
TR[-1].user_id = 7
for t in TR:
    t.user_id = getattr(t, 'user_id', 5)
asyncio.run(ol.show_list(Msg(), None, edit=True, flt={'m': '202611', 'c': 'м277но198'}))
data = [b.callback_data for row in OUT[-1][2].inline_keyboard for b in row]
assert data[0] == 'zf' and 'oc_10' in data and 'oc_18' in data and 'oc_16' not in data and 'oc_19' not in data, data
assert 'ноябрь 2026 · м277но198 — 2' in OUT[-1][1], OUT[-1][1]
assert ol.who_short('ИП Мирончук Константин Олегович') == 'ИП Мирончук'
asyncio.run(ol.show_list(Msg(), None, edit=True, flt={'d': 7, 'dn': 'Петров'}))
data = [b.callback_data for row in OUT[-1][2].inline_keyboard for b in row]
assert [d for d in data if d.startswith('oc_')] == ['oc_19'], data


class St:
    def __init__(self):
        self.d = {}

    async def get_data(self):
        return self.d

    async def update_data(self, **kw):
        self.d.update(kw)


st = St()
q = types.SimpleNamespace(message=Msg(), data='zfm_202611')
asyncio.run(of.chosen(q, st))
assert st.d['zkf'] == {'m': '202611'} and OUT[-1][1] == '🔎 Фильтр заказов', (st.d, OUT[-1])
asyncio.run(of.chosen(types.SimpleNamespace(message=Msg(), data='zfm_'), st))
assert st.d['zkf'] == {}, st.d
print('OK filter')
