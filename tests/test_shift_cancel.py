"""7.12: смена открыта по ошибке — без пробега, путевой лист аннулирован. Без сети. Запуск: python tests/test_shift_cancel.py"""
import asyncio
import os
import sys
import tempfile
import types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='')
sys.modules['config'] = cfg
from utils import bank_store, trip_status  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
trip_status._save = lambda: None
from utils import shift_cancel as sc, waybill  # noqa: E402

waybill.next_no()  # № 1 — прошлый лист
no, _ = waybill.make('М277НО198', 'Наволоцкий Е.Н.', uid=5)  # № 2 — нечаянно
assert no == 2 and sc.can_self_cancel(5)
assert sc.void_waybill(5, 'по ошибке') == 2
assert (bank_store.load('waybill_no') or {})['n'] == 1 and str(5) not in (bank_store.load('waybill_day') or {})
assert waybill.next_no() == 2  # номер снова свободен
no, _ = waybill.make('М277НО198', 'Наволоцкий Е.Н.', uid=5)  # № 3
waybill.next_no()  # № 4 — кто-то выписал после
assert sc.void_waybill(5, 'по ошибке') == 3 and '3' in bank_store.load('waybill_void')
trip_status._status[6] = 'departed'
assert not sc.can_self_cancel(6)
import utils.db_query as dq  # noqa: E402
CALLS = []


async def upd(db, uid, st):
    CALLS.append((uid, st))
dq.update_status = upd


class St:
    async def finish(self):
        CALLS.append('finish')
dp = types.SimpleNamespace(current_state=lambda chat, user: St())
waybill.make('М277НО198', 'Х', uid=6)
assert asyncio.run(sc.cancel(None, dp, 6, 'админ')) and CALLS == [(6, False), 'finish'] and trip_status.get(6) is None
print('OK')
