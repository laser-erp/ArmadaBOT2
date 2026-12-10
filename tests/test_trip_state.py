"""2.12: заказ за наличные с письмом, отправленным вручную (Ракета №17): карточка и «Печать» не требуют счёт/конверт.
Запуск: python tests/test_trip_state.py"""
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
from utils import trip_state  # noqa: E402

MAIN = [''] * 14 + ['', '', '15000']  # O, P пусто, Q — наличные
CAL = [''] * 7 + [['1', '01.12.2026', 'ООО «Ракета»', '15000', 'по оригиналам 3 б/д', '01.12.2026', '', '', '', 'Срок идёт',
                   '3', '27', "'80204028171018", '', '01.12.2026 → mail (фото, 2 шт.)']]
import gs.gs as g  # noqa: E402
import gs.sheets as sh  # noqa: E402
from gs import pay_calendar as pc  # noqa: E402
g.find_id = lambda tid: 27
g._book = lambda: None
sh.main = lambda b: types.SimpleNamespace(row_values=lambda row: MAIN)
pc._ws = lambda: types.SimpleNamespace(get_all_values=lambda: CAL)
st = trip_state.state(17)
assert st['cash'] and st['track'] == '80204028171018' and st['sent'] == '01.12.2026', st
text = '\n'.join(trip_state.lines(st, {}, {}))
assert 'наличными' in text and '80204028171018' in text and 'Срок идёт' in text and 'не выставлен' not in text, text

from handlers.admin import print_pack  # noqa: E402
import utils.pochta_otpravka as po  # noqa: E402
po.ready = lambda: False
import utils.bank_store as bs  # noqa: E402
bs.load = lambda n: {}
print_pack._doc = lambda t: {}
pdfs, lack = print_pack.parts(17)
assert not pdfs and all(x.startswith('ℹ️') for x in lack) and any('80204028171018' in x for x in lack), lack
print('OK')
