"""«🚫 Документы на погрузке не дали» — текст письма (handlers/user/no_docs). Запуск: python tests/test_no_docs.py"""
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import types  # noqa: E402
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from handlers.user.no_docs import letter, BTN  # noqa: E402

subj, text = letter({'date': '01.12.2026', 'load': 'Головнина 11', 'unload': 'Ольгинская дорога 2'},
                    datetime.datetime(2026, 12, 1, 9, 40), 3)
assert subj == 'Документы на погрузке не выданы — заявка от 01.12.2026', subj
assert 'Головнина 11 → Ольгинская дорога 2' in text and '01.12.2026 в 09:40' in text and '(3 шт.)' in text, text
assert 'возмещает заказчик' in text
_, t2 = letter({}, datetime.datetime(2026, 12, 2, 8, 5), 1)
assert 'от 02.12.2026 (по заявке)' in t2, t2
assert BTN.callback_data == 'nodocs'
print('OK')
