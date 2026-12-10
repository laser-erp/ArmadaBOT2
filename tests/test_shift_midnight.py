"""2.12: смена через полночь — ЕТО вчера, закрытие сегодня: бот всё равно спрашивает остаток топлива.
Запуск: python tests/test_shift_midnight.py"""
import datetime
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
from gs.eto_fuel import this_shift  # noqa: E402
now = datetime.datetime(2026, 12, 2, 9, 0)
assert this_shift('02.12.2026', now) and this_shift('01.12.2026', now)
assert not this_shift('30.11.2026', now) and not this_shift('03.12.2026', now) and not this_shift('', now)
print('OK')
