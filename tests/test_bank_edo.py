"""16.12 (Евгений: «а что в итоге с кнопкой отправил по ЭДО?»): кнопка «📨 Отправил по ЭДО — сегодня» —
одним нажатием: счёт и акт отправлены и получены сегодня по ЭДО; в календаре F=G=сегодня, M=«ЭДО (не почта)»,
пометка в O; в docs — docs_sent/docs_got; из «Документы: отправили / получили» уходит.
Запуск: python tests/test_bank_edo.py"""
import asyncio
import datetime
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='', TOCHKA_JWT='x')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)

from utils import bank_store  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
from handlers.admin import bank_post as bp, bank_choose as bc  # noqa: E402
from gs import pay_calendar as pc  # noqa: E402

TODAY = datetime.date.today()
ISO = TODAY.isoformat()
bank_store.save('docs', {'k1': {'bill': 'B', 'act': 'A', 'bill_no': '90', 'name': "ООО 'Артдекор'", 'inn': '7814717600',
                                'status': 'open', 'cal_row': 36, 'track_id': 27}})

PUT, SET, SCANS = [], [], []
pc._ws = lambda: types.SimpleNamespace(get=lambda rng: [['']])
pc.put = lambda row, what, val: PUT.append((row, what, val))
pc.add_scans_row = lambda row, text: SCANS.append((row, text))
pc.clear_trip = lambda t: None
bp.pay_cal.verified_row = lambda key, rec: 36
def _fake_mark(key, what, val):
    SET.append((key, what, val))
    field = {'sent': 'docs_sent', 'got': 'docs_got', 'track': 'track', 'post': 'post_cost'}[what]
    bank_store.save_doc(key, **{field: val})


bp.pay_cal.mark = _fake_mark

MSGS = []


class Msg:
    chat = types.SimpleNamespace(id=1)

    async def answer(self, text, reply_markup=None, **kw):
        MSGS.append((text, reply_markup))

    async def edit_reply_markup(self, reply_markup=None):
        pass


class Q:
    def __init__(self, data=None):
        self.data, self.message = data, Msg()

    async def answer(self, *a, **k):
        pass


# 1) «📨 Отправил по ЭДО — сегодня»: F=G=сегодня, M=«ЭДО (не почта)», O — пометка, docs_sent/got
asyncio.run(bp.edo(Q('bke_k1')))
assert sorted(SET) == sorted([('k1', 'sent', ISO), ('k1', 'got', ISO)]), SET
assert (36, 'track', 'ЭДО (не почта)') in PUT, PUT
assert SCANS and SCANS[0][0] == 36 and 'по ЭДО' in SCANS[0][1], SCANS
d = bank_store.load('docs')['k1']
assert d['docs_sent'] == ISO and d['docs_got'] == ISO, d
assert any('по ЭДО' in t and '№90' in t and 'Артдекор' in t for t, _ in MSGS), MSGS
# из «Документы: отправили / получили» ушёл
assert all(k != 'k1' for k, _ in bp.waiting()), bp.waiting()

# 2) в выборе даты (bkp_k_) есть кнопка «📨 Отправил по ЭДО — сегодня»
st = types.SimpleNamespace(d={}, get_data=lambda: {}, update_data=lambda **kw: None)


async def _g(): return {}
st.get_data = _g
st.update_data = _g
MSGS.clear()
saved = (bank_store.load('docs') or {}).get('k1', {})
bank_store.save_doc('k1', docs_sent='', docs_got='')
asyncio.run(bp.pick(Q('bkp_k_k1'), st))
cbs = [b.callback_data for r in MSGS[-1][1].inline_keyboard for b in r]
assert 'bke_k1' in cbs, cbs
bank_store.save_doc('k1', docs_sent=ISO, docs_got=ISO)

# 3) на экране «Отправить письмом» — кнопка ЭДО и пометка, что документы уже отмечены
bank_store.save('docs', {'k2': {'bill': 'B', 'act': 'A', 'bill_no': '91', 'name': "ООО 'Ромашка'", 'track_id': 91,
                                'docs_sent': ISO, 'docs_got': ISO}})
st2 = types.SimpleNamespace(d={}, get_data=_g, update_data=_g)
MSGS.clear()
import handlers.admin.bank_sel as bsel  # noqa: E402
bsel.driver_files = lambda doc: []
asyncio.run(bc.screen(Msg(), 'k2', st2))
text, kb = MSGS[-1]
assert 'уже отмечены' in text and 'отправлены' in text and 'получены' in text, text
cbs = [b.callback_data for r in kb.inline_keyboard for b in r]
assert 'bke_k2' in cbs and 'bkp_k_k2' in cbs, cbs
print('ok: «📨 Отправил по ЭДО — сегодня» — одной кнопкой F=G=сегодня, «ЭДО (не почта)», пометка; из списка уходит')
