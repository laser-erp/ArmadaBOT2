import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from utils import ephemeral as e

e.PATH = os.path.join(tempfile.mkdtemp(), 'e.json')
e.add(1, 'tg', 10, e.SHORT, group='upd_wait')
e.add(1, 'tg', 11, e.SHORT)
assert all(i['due'] > 1e9 for i in e._load())
e.expire('upd_wait')
d = {i['id']: i['due'] for i in e._load()}
assert d[10] == 0 and d[11] > 1e9, d
print('OK')
