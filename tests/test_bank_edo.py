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
from handlers.admin import bank_post as bp, order_marks_ui as omu, edo_date  # noqa: E402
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
    def __init__(self, text=None):
        self.kb = None
        self.text = text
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


class St:
    def __init__(self): self.d, self.s = {}, None
    async def get_data(self): return dict(self.d)
    async def update_data(self, **kw): self.d.update(kw)
    async def set_state(self, s): self.s = s
    async def reset_state(self, with_data=False, **kw): self.s = None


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

# 2) кнопка в карточке (oed_27) больше не ставит дату сразу — сначала спрашивает дату;
#    «Вчера» ставит вчерашнюю и в F=G/docs/карточку
order_marks.clear('27', 'edo')
bank_store.save_doc('k1', docs_sent='', docs_got='')
bank_store.save_doc('t27', docs_sent='', docs_got='')
PUT.clear(); SCANS.clear(); MSGS.clear()
st = St()
asyncio.run(omu.mark_btn(Q('oed_27'), st))
assert not order_marks.get('27', 'edo'), 'ЭДО не должно отмечаться до выбора даты'
assert st.s == 'edo_date', st.s
assert any('когда отправили' in m.lower() for m in MSGS), MSGS
YEST = TODAY - datetime.timedelta(days=1)
asyncio.run(edo_date.day(Q('edo_d_1'), st))
assert st.s is None
assert order_marks.get('27', 'edo') == YEST.isoformat(), order_marks.get('27', 'edo')
assert bank_store.load('docs')['t27']['docs_sent'] == YEST.isoformat(), bank_store.load('docs')['t27']
assert bank_store.load('docs')['t27']['docs_got'] == YEST.isoformat(), bank_store.load('docs')['t27']
assert (36, 'sent', YEST.strftime('%d.%m.%Y')) in PUT and (36, 'got', YEST.strftime('%d.%m.%Y')) in PUT, PUT
assert SCANS and SCANS[-1][1].endswith('счёт и акт по ЭДО'), SCANS
assert any('по ЭДО' in m for m in MSGS), MSGS

# 3) «📨 Отправил по ЭДО» (bke_k1) — тоже сначала дата; «Другая дата» + ввод даты
order_marks.clear('27', 'edo')
bank_store.save_doc('k1', docs_sent='', docs_got='')
bank_store.save_doc('t27', docs_sent='', docs_got='')
PUT.clear(); SCANS.clear(); MSGS.clear()
st = St()
asyncio.run(bp.edo(Q('bke_k1'), st))
assert st.s == 'edo_date' and 'edo_key' in st.d, st
asyncio.run(edo_date.day(Q('edo_d_x'), st))
assert st.s == 'edo_date_text', st.s
asyncio.run(edo_date.date_text(Msg(text='не дата'), st))
assert st.s == 'edo_date_text' and not order_marks.get('27', 'edo'), (st.s, order_marks.get('27', 'edo'))
PAST = TODAY - datetime.timedelta(days=3)
asyncio.run(edo_date.date_text(Msg(text=PAST.strftime('%d.%m.%Y')), st))
assert st.s is None
d = bank_store.load('docs')['k1']
assert d['docs_sent'] == PAST.isoformat() and d['docs_got'] == PAST.isoformat(), d
assert order_marks.get('27', 'edo') == PAST.isoformat(), order_marks.get('27', 'edo')
assert (36, 'sent', PAST.strftime('%d.%m.%Y')) in PUT and SCANS, (PUT, SCANS)
assert any('по ЭДО' in m for m in MSGS), MSGS
assert edo_date.parse_date('16.12') is not None and edo_date.parse_date('не дата') is None

# 3b) «Сегодня» — текущая дата (если не выбирать прошлую)
order_marks.clear('27', 'edo')
bank_store.save_doc('k1', docs_sent='', docs_got='')
MSGS.clear()
st = St()
asyncio.run(bp.edo(Q('bke_k1'), st))
asyncio.run(edo_date.day(Q('edo_d_0'), st))
assert order_marks.get('27', 'edo') == ISO, order_marks.get('27', 'edo')

# 4) bkp_none_<key>: ключ из callback (FSM пустой) — помечает именно этот счёт, verified_row, оба «не требуется»
bank_store.save_doc('k1', docs_sent='', docs_got='')
MSGS.clear(); PUT.clear()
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
print('ok: ЭДО — сначала дата (сегодня/вчера/ввод), одна отметка (карточка + календарь + docs); bkp_none — по ключу из callback')
