"""3.12: 🗂 последние заявки — список и карточка с «✍️ Подписать» там, где нажали. Без сети.
Запуск: python tests/test_zayavka_recent.py"""
import asyncio
import os
import sys
import tempfile
import types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import zayavka_store as store  # noqa: E402

store.BASE = tempfile.mkdtemp()
from handlers.admin import zayavka_recent as zr  # noqa: E402

for zid, meta in (('20261201-1', {'fields': {'customer': 'ООО «Геотехнология»', 'load': 'СПб', 'date': '01.12.2026'}}),
                  ('20261202-1', {'fields': {'load': 'Колпино'}, 'replaced_by': 'x'}),
                  ('20261203-1', {'fields': {}}),
                  ('20261203-2', {'fields': {'customer': 'Ракета', 'load': 'Мга'}, 'track_id': 'T1', 'signed': '/s.pdf'})):
    os.makedirs(store.path(zid))
    store.save(zid, **meta)
assert [z for z, _ in zr.recent()] == ['20261203-2', '20261201-1'], zr.recent()
assert zr.label(store.load('20261203-2')).startswith('✍️ №T1 · — · Ракета')  # номер заказа — в начале (8.12)
assert zr.label({'track_id': 21, 'fields': {'date': '07.12.2026', 'customer': 'ИП Мирончук Константин Олегович', 'load': 'Большевиков пр-кт'}}) == '№21 · 07.12 · ИП Мирончук · Большевиков пр'
# 8.12: у заказа/заявки несколько записей — только последняя; список в тексте, на кнопках номера
for zid, meta in (('20261204-1', {'fields': {'load': 'д. Екатериновка'}, 'track_id': 17}),
                  ('20261204-2', {'fields': {'customer': 'ООО «Ракета, 119530»', 'inn': '9713019667', 'price': 7500, 'date': '01.12.2026', 'load': 'Куйвозовское с.п. дер.Екатериновка'}}),
                  ('20261204-3', {'fields': {'customer': 'ООО «Ракета»', 'inn': '9713019667', 'price': 7500, 'date': '01.12.2026', 'load': 'Куйвозовское с.п. дер.Екатериновка', 'unload': 'СПб'}, 'track_id': 17, 'signed': '/s.pdf'})):
    os.makedirs(store.path(zid))
    store.save(zid, **meta)
ids = [z for z, _ in zr.recent(20)]
assert '20261204-3' in ids and '20261204-1' not in ids and '20261204-2' not in ids, ids  # дубли №17 скрыты
assert zr.line(store.load('20261204-3')).startswith('✍️ №17 · 01.12 · ') and 'Куйвозовское' in zr.line(store.load('20261204-3'))
SENT, DATA = [], {}


class Msg:
    async def answer(self, text, reply_markup=None):
        SENT.append((text, reply_markup))


class State:
    async def update_data(self, **kw):
        DATA.update(kw)


async def nothing(*a, **k):
    pass


q = types.SimpleNamespace(data='zvl_20261201-1', message=Msg(), answer=nothing)
import utils.db_query as dq  # noqa: E402


async def users(db):
    return [types.SimpleNamespace(username='Женя', user_id=7)]
dq.get_users = users
asyncio.run(zr.open_card(q, State(), None))
text, m = SENT[-1]
datas = [b.callback_data for row in m.inline_keyboard for b in row]
assert 'Геотехнология' in text and DATA['zv'] == '20261201-1'
assert datas[0] == 'zv_r_7~20261201-1' and 'zv_sign~20261201-1' in datas and 'bk_z~20261201-1' in datas, datas
q.data = 'zvl_20261203-2'
asyncio.run(zr.open_card(q, State(), None))
datas = [b.callback_data for row in SENT[-1][1].inline_keyboard for b in row]
assert not any(d.startswith('zv_r_') for d in datas) and 'zv_sign~20261203-2' in datas, datas
print('OK')
asyncio.run(zr.show_list(Msg()))
text, m = SENT[-1]
assert '№17' in text and [b.callback_data for b in m.inline_keyboard[0]][0].startswith('zvl_') and len(m.inline_keyboard[0]) <= 3
assert m.inline_keyboard[-1][0].callback_data == 'menu_close'
print('OK list')
