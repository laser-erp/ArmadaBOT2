"""2.12: итог обновления — админу в MAX, если он сейчас там; иначе — в Telegram. Без сети.
Запуск: python tests/test_deploy_say.py"""
import os
import sys
import tempfile
import types
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[555, 777], bot_api='X')
sys.modules['config'] = cfg
sys.path.insert(0, os.path.join(ROOT, 'deploy'))
import say  # noqa: E402
from maxbot import api, store  # noqa: E402
TMP = tempfile.mkdtemp()
api.PATH, store.PATH = os.path.join(TMP, 'm.json'), os.path.join(TMP, 'ids.json')
api.save(token='T')
store._data = None
store.link(42, store.new_code(555))
store.seen(42, 900)
MAXS, TGS = [], []
say.to_max = lambda t, text: MAXS.append((t['max_user'], text))
say.requests.post = lambda url, data=None, timeout=None: TGS.append((data['chat_id'], data['text']))
say.main('✅ Бот обновлён')
assert MAXS == [(42, '✅ Бот обновлён')] and TGS == [(777, '✅ Бот обновлён')], (MAXS, TGS)
print('OK')
