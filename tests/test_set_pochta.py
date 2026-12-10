"""1.12: deploy/set_pochta.put — строка в config.py заменяется/дописывается, остальное не трогается."""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'deploy'))
from set_pochta import put  # noqa: E402

t = "token = 'x'\nPOCHTA_LOGIN = None\n"
t = put(put(t, 'POCHTA_LOGIN', 'abc'), 'POCHTA_PASSWORD', 'p\\a"ss')
assert t.startswith("token = 'x'\n") and "POCHTA_LOGIN = 'abc'" in t and t.count('POCHTA_LOGIN') == 1, t
ns = {}
exec(t, ns)
assert ns['POCHTA_PASSWORD'] == 'p\\a"ss' and ns['token'] == 'x'
print('OK')
