import asyncio, sys, types
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
cfg = types.ModuleType('config'); cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros=''); sys.modules['config'] = cfg
import gspread; gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from handlers.admin import pochta_letter as pl
from handlers.admin import letter_envelope as le
from utils import pochta_otpravka as po
po.ready = lambda: True
po.normalize = lambda a: {}
po.extra = lambda a, b: {}
po.pretty = lambda x: 'адрес'
pl.who = lambda tid: ('ИП Мирончук', '780000000000', 'адрес')
async def opened_for(tid, inn):
    return ({'bill_no': '85', 'track': '80204028171056', 'sent': '2026-12-07', 'tids': ['21']}, {'bill_no': '86'})
le.opened_for = opened_for
import utils.pochta_group as pg
pg.siblings = lambda tid, name: []
out = []
class M:
    async def answer(self, text, reply_markup=None):
        out.append((text, reply_markup))
asyncio.run(pl.offer(M(), '22'))
rows = [[b.text for b in row] for row in out[0][1].inline_keyboard]
assert rows[0][0].startswith('📎 Положить в конверт с №85'), rows            # главное действие — положить в тот же конверт
assert rows[1] == ['Всё равно оформить новое письмо'] and rows[-1] == ['🚫 Отмена'], rows
assert not any('✅ Оформить' in t for r in rows for t in r)                    # обычной «Оформить» рядом нет
print('ok')
