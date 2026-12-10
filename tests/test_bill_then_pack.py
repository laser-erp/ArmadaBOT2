import os
import sys

import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from handlers.admin.bill_then_pack import order_tid  # noqa: E402

assert order_tid('t22') == '22' and order_tid('t7') == '7'           # счёт по заказу → пакет
assert order_tid('20261204-190003-282') is None                       # счёт по заявке (предоплата) — как раньше
assert order_tid('tx') is None and order_tid('') is None
print('ok')
