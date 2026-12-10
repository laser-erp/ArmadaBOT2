"""7.12: «Бот обновлён» — туда, где человек сейчас (MAX), и с конкретным вопросом. Запуск: python tests/test_broadcast_max.py"""
import os
import sys
import types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='', DATABASE_URL='sqlite+aiosqlite://', bot_api='x')
sys.modules['config'] = cfg
from utils import broadcast as b  # noqa: E402

assert b.waiting_text('wait_mileage_order').startswith('✅ Бот обновился. Он ждёт от вас одометр на погрузке')
assert b.waiting_text('Some:wait_close_shift').count('конечный пробег') == 1
assert b.waiting_text('zv_add') == b.WAITING
from maxbot import api, store  # noqa: E402
SENT = []


async def send(u, c, text, atts=()):
    SENT.append((u, text, atts))
api.send, api.token = send, lambda: 'T'
store.target = lambda chat: {'max_user': 42, 'chat_id': None} if chat == 5 else None
assert b._to_max(5, 'привет', '{"inline_keyboard": [[{"text": "ЕТО", "callback_data": "eto"}]]}')
assert SENT[0][0] == 42 and SENT[0][2][0]['type'] == 'inline_keyboard'
assert not b._to_max(6, 'x', None)
print('OK')
