"""11.12: 📎 «К заказу» — заявку на 10 000 привязываем к заказу вместо прежней на 11 000.
Печать пакетом и счёт/акт берут главную заявку (zayavka_queue.for_track).
Запуск: python tests/test_zayavka_link.py"""
import asyncio
import json
import os
import sys
import tempfile
import types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='', TOCHKA_JWT='x')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)

from utils import zayavka_store as store  # noqa: E402
store.BASE = tempfile.mkdtemp()
from utils import zayavka_queue as zq  # noqa: E402
from handlers.admin import zayavka_link_cmd as zl  # noqa: E402

OLD, NEW = '20261211-104012-365', '20261211-164146-669'
for zid, price, track in ((OLD, '11000', '24'), (NEW, '10000', None)):
    os.makedirs(store.path(zid), exist_ok=True)
    json.dump({'fields': {'customer': 'ИП Мирончук Константин Олегович', 'price': price, 'nds': 'без НДС'},
               'track_id': track}, open(store.path(zid, 'meta.json'), 'w', encoding='utf-8'), ensure_ascii=False)

assert (zq.for_track(24)[0]) == OLD, zq.for_track(24)[0]


class Msg:
    def __init__(self):
        self.sent = []

    async def answer(self, text, **kw):
        self.sent.append((text, kw))


class Q:
    data = 'zvp_go_24'
    def __init__(self):
        self.message = Msg()
        self.from_user = types.SimpleNamespace(id=1)


class State:
    async def get_data(self):
        return {'zv': NEW}


q = Q()
asyncio.run(zl.go(q, State()))
assert store.load(NEW)['track_id'] == '24', store.load(NEW)
assert store.load(OLD)['track_id'] is None, store.load(OLD)
assert zq.for_track(24)[0] == NEW, zq.for_track(24)
assert '10 000' not in q.message.sent[0][0], 'текст не про суммы'  # просто проверили, что ответ есть
assert 'привязана к заказу №24' in q.message.sent[0][0], q.message.sent[0][0]

# старая заявка не удалена — лежит на месте, просто без заказа
assert os.path.isdir(store.path(OLD)) and store.load(OLD)['fields']['price'] == '11000'

# повторное нажатие «К заказу» со старой заявкой возвращает её главной
q2 = Q()


class State2:
    async def get_data(self):
        return {'zv': OLD}


asyncio.run(zl.go(q2, State2()))
assert zq.for_track(24)[0] == OLD and store.load(NEW)['track_id'] is None
print('ok: заявка меняется у заказа одной кнопкой, прежняя остаётся в истории')
