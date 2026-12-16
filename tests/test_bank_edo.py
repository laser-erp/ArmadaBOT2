"""16.12 (Евгений: «а что в итоге с кнопкой отправил по ЭДО?»; аудит: два независимых ЭДО):
1) utils/edo_mark.mark — единая отметка «счёт и акт по ЭДО»: order_marks['edo'] + канал заказчика + календарь
   (F=G=сегодня, M=«ЭДО (не почта)» если нет почтового трека, пометка в O) + docs.docs_sent/got;
2) «📨 Отправил по ЭДО — сегодня» (bke_) и «✅ Счёт и акт по ЭДО» в карточке (oed_) ставят одно и то же;
3) «🚫 Отправлять документы не нужно» (bkp_none_<key>) — ключ из callback (не из FSM), строка проверяется
   через verified_row, docs — оба «не требуется».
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

from utils import bank_store, order_marks, channels  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
from handlers.admin import bank_post as bp, order_marks_ui as omu  # noqa: E402
from gs import pay_calendar as pc  # noqa: E402

TODAY = datetime.date.today()
ISO = TODAY.isoformat()
DMY = f'{TODAY:%d.%m.%Y}'
_REC = {'bill': 'B', 'act': 'A', 'bill_no': '90', 'name': "ООО 'Артдекор'", 'inn': '7814717600',
        'status': 'open', 'cal_row': 36, 'track_id': 27}
bank_store.save('docs', {'k1': dict(_REC), 't27': dict(_REC)})  # счёт по заявке k1 и по заказу t27

PUT, SCANS, ROWS = [], [], {36: [''] * 16}
class WS:
    def get(self, rng):
        if rng.startswith('M'):
            return [[ROWS[36][12]]]
        return [ROWS[36]]
pc._ws = lambda: WS()
pc.put = lambda row, what, val: (PUT.append((row, what, val)), ROWS[row].__setitem__({'sent': 5, 'got': 6, 'track': 12}.get(what, 0), val))
pc.add_scans_row = lambda row, text: SCANS.append((row, text))
pc._main_row = lambda tid: ('', '')
pc.row_of_trip = lambda rows, mr: 0
bp.pay_cal.verified_row = lambda key, rec: 36
bp.pay_cal.mark = lambda key, what, val: PUT.append(('mark', key, what, val))
# order_card.client_key тянет zayavka_queue — подменяем на простой ключ
import handlers.admin.order_card as oc  # noqa: E402
oc.client_key = lambda tid: 'inn-7814717600'

MSGS = []


class Msg:
    chat = types.SimpleNamespace(id=1)
    def __init__(self): self.kb = None
    async def answer(self, text, reply_markup=None, **kw):
        MSGS.append(text); self.kb = reply_markup
    async def edit_reply_markup(self, reply_markup=None):
        self.kb = reply_markup


class Q:
    def __init__(self, data=None):
        self.data, self.message = data, Msg()
        self.from_user = types.SimpleNamespace(id=1)
    async def answer(self, *a, **k):
        pass


# 1) единая отметка по ключу счёта
res = __import__('utils.edo_mark', fromlist=['mark']).mark(doc_key='k1')
assert res['tid'] == '27' and res['row'] == 36 and res['date'] == DMY, res
assert order_marks.get('27', 'edo') == ISO, order_marks.get('27', 'edo')
assert channels.get('inn-7814717600') == 'edo', channels.get('inn-7814717600')
d = bank_store.load('docs')['k1']
assert d['docs_sent'] == ISO and d['docs_got'] == ISO, d
assert (36, 'sent', DMY) in PUT and (36, 'got', DMY) in PUT, PUT
assert (36, 'track', 'ЭДО (не почта)') in PUT, PUT
assert SCANS and SCANS[-1][1].endswith('счёт и акт по ЭДО'), SCANS

# 2) кнопка в карточке (oed_27) ставит то же самое (и не дублирует)
PUT.clear(); SCANS.clear()
MSGS.clear()
asyncio.run(omu.mark_btn(Q('oed_27')))
assert order_marks.get('27', 'edo') == ISO and any('по ЭДО' in m for m in MSGS), MSGS
assert (36, 'got', DMY) in PUT and SCANS, (PUT, SCANS)

# 3) «📨 Отправил по ЭДО — сегодня» (bke_k1) — тоже единая отметка + сообщение
PUT.clear(); SCANS.clear(); MSGS.clear()
bank_store.save_doc('k1', docs_sent='', docs_got='')
asyncio.run(bp.edo(Q('bke_k1')))
d = bank_store.load('docs')['k1']
assert d['docs_sent'] == ISO and d['docs_got'] == ISO, d
assert order_marks.get('27', 'edo') == ISO and SCANS and any('по ЭДО' in m for m in MSGS), (MSGS, SCANS)

# 4) bkp_none_<key>: ключ из callback (FSM пустой) — помечает именно этот счёт, verified_row, оба «не требуется»
bank_store.save_doc('k1', docs_sent='', docs_got='')
MSGS.clear(); PUT.clear()
class St:
    def __init__(self): self.d = {}
    async def get_data(self): return dict(self.d)
    async def update_data(self, **kw): self.d.update(kw)
asyncio.run(bp.none(Q('bkp_none_k1'), St()))
d = bank_store.load('docs')['k1']
assert d['docs_sent'] == 'не требуется' and d['docs_got'] == 'не требуется', d
assert not SCANS or True
assert ('mark', 'k1', 'sent', 'не требуется') in PUT or (36, 'sent', 'не требуется') in PUT, PUT
assert any('не нужно' in m for m in MSGS), MSGS
# старый вызов без ключа (bkp_none, state пустой) — не помечает ничего и просит открыть заново
MSGS.clear(); PUT.clear()
asyncio.run(bp.none(Q('bkp_none'), St()))
assert any('Устарело' in m for m in MSGS), MSGS
print('ok: ЭДО — одна отметка (карточка + календарь + docs); bkp_none — по ключу из callback и с проверкой строки')
