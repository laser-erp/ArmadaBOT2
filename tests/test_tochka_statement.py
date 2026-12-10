"""1.12: выписка Точки не готова за отведённое время — не бросаем, в следующий раз забираем ту же (без сети)."""
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.modules.setdefault('config', types.SimpleNamespace())
from utils import tochka  # noqa: E402

calls, status = [], ['Pending']
tochka.time = types.SimpleNamespace(sleep=lambda s: None)


def fake(method, url, json=None, **kw):
    calls.append(method)
    if method == 'POST':
        return {'Data': {'Statement': {'statementId': 'S1'}}}
    return {'Data': {'Statement': [{'status': status[0], 'Transaction': [{'id': 1}]}]}}


tochka._call = fake
pending = {}
try:
    tochka.statement('A', '2026-11-27', '2026-12-01', wait=6, pending=pending)
    raise SystemExit('должно было не дождаться')
except TimeoutError:
    pass
assert pending == {'sid': 'S1', 'start': '2026-11-27', 'end': '2026-12-01'} and calls.count('POST') == 1
status[0] = 'Ready'
assert tochka.statement('A', '2026-11-27', '2026-12-01', pending=pending) == [{'id': 1}]
assert calls.count('POST') == 1 and pending == {}  # ту же выписку забрали, новую не заказывали
print('OK')
