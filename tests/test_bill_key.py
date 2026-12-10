"""Счёт, выставленный до привязки заявки (ключ «t16»), находится по номеру заказа. Запуск: python tests/test_bill_key.py"""
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_docs, bank_store, zayavka_queue as zq  # noqa: E402
DOCS = {'t16': {'bill': 'b1'}, 'zv18': {'bill': 'b2'}}
bank_store.load = lambda name: DOCS if name == 'docs' else {}
zq.for_track = lambda t, driver=False: ({16: 'zv16', 18: 'zv18', 19: 'zv19'}[int(t)], {})
assert bank_docs.key_for(track_id=16) == 't16'
assert bank_docs.key_for(track_id=18) == 'zv18'
assert bank_docs.key_for(track_id=19) == 'zv19'  # ни там, ни там — как раньше, по заявке
print('OK')
